import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.catalog import identity as idn
from app.catalog.registry import CATEGORIES, SPEC_INDEX, normalize_value
from app.core.errors import Conflict, Invalid, NotFound
from app.models import (
    BuildItem,
    CpuMotherboardSupport,
    MatchCandidate,
    Product,
    ProductOffer,
    ProductSpecification,
)

SOURCE_RANK = {"demo": 0, "store": 1, "manual": 2, "manufacturer": 3}


class ProductService:
    def __init__(self, db: Session):
        self.db = db

    def get_live(self, product_id: uuid.UUID, *, lock: bool = False) -> Product:
        q = select(Product).where(Product.id == product_id, Product.merged_into_id.is_(None))
        product = self.db.scalar(q.with_for_update() if lock else q)
        if not product:
            raise NotFound("Товар не найден")
        return product

    def create(self, *, category: str, brand: str, model: str, mpn=None, gtin=None, image_url=None,
               specs: dict | None = None, source: str = "store", is_demo: bool = False) -> Product:
        if category not in CATEGORIES:
            raise Invalid("Неизвестная категория")
        product = Product(
            category=category, brand=brand, model=model, slug=self._slug(f"{brand} {model}"),
            normalized_name=idn.normalized_name(brand, model), model_key=idn.model_key(model),
            manufacturer_part_number=mpn, mpn_normalized=idn.normalize_mpn(mpn),
            gtin=idn.normalize_gtin(gtin), image_url=image_url, is_demo=is_demo)
        self.db.add(product)
        self.db.flush()
        self.set_specs(product, specs or {}, source)
        return product

    def _slug(self, text: str) -> str:
        base = idn.slugify(text)
        taken = self.db.scalar(select(func.count()).select_from(Product).where(Product.slug == base))
        return f"{base}-{uuid.uuid4().hex[:6]}" if taken else base

    def set_specs(self, product: Product, specs: dict, source: str, source_url: str | None = None) -> list[str]:
        """Write facts. A weaker source never overwrites a stronger one. None deletes (manual only)."""
        index = SPEC_INDEX[product.category]
        existing = {s.key: s for s in product.specs}
        changed = []
        for key, raw in specs.items():
            if key not in index:
                raise Invalid(f"Характеристика «{key}» не относится к категории")
            row = existing.get(key)
            if raw is None:
                if row and SOURCE_RANK[source] >= SOURCE_RANK["manual"]:
                    product.specs.remove(row)
                    changed.append(key)
                continue
            if row and SOURCE_RANK[row.source] > SOURCE_RANK[source]:
                continue
            try:
                value = normalize_value(index[key], raw)
            except ValueError as e:
                raise Invalid(str(e)) from e
            if row and row.value == value and row.source == source:
                continue
            if not row:
                row = ProductSpecification(key=key)
                product.specs.append(row)
            row.value_text = row.value_num = row.value_bool = row.value_list = None
            setattr(row, f"value_{index[key].kind}", value)
            row.source, row.source_url = source, source_url
            changed.append(key)
        self.db.flush()
        return changed

    def merge(self, source_id: uuid.UUID, target_id: uuid.UUID) -> Product:
        """Fold a duplicate into the product we keep. Offers, builds and history follow."""
        if source_id == target_id:
            raise Invalid("Нельзя объединить товар с самим собой")
        # Lock in a fixed order so two opposite merges cannot deadlock or form a cycle.
        locked = {i: self.get_live(i, lock=True) for i in sorted((source_id, target_id))}
        source, target = locked[source_id], locked[target_id]
        if source.category != target.category or source.is_demo != target.is_demo:
            raise Conflict("Товары относятся к разным категориям")
        self.db.execute(update(ProductOffer).where(ProductOffer.product_id == source.id)
                        .values(product_id=target.id))
        self.db.execute(update(Product).where(Product.merged_into_id == source.id)
                        .values(merged_into_id=target.id))
        self.db.execute(delete(MatchCandidate).where(MatchCandidate.product_id == source.id))
        self._move_builds(source.id, target.id)
        self._move_support(source.id, target.id)
        known = {s.key for s in target.specs}
        self.set_specs(target, {s.key: s.value for s in source.specs if s.key not in known}, "store")
        gtin, mpn, mpn_n = source.gtin, source.manufacturer_part_number, source.mpn_normalized
        source.merged_into_id = target.id
        self.db.flush()  # frees the unique codes held by the duplicate
        target.gtin = target.gtin or gtin
        if not target.mpn_normalized:
            target.manufacturer_part_number, target.mpn_normalized = mpn, mpn_n
        target.image_url = target.image_url or source.image_url
        self.db.flush()
        return target

    def _move_builds(self, source_id, target_id):
        both = select(BuildItem.build_id).where(BuildItem.product_id == target_id)
        for item in self.db.scalars(select(BuildItem).where(BuildItem.product_id == source_id,
                                                            BuildItem.build_id.in_(both))):
            twin = self.db.scalar(select(BuildItem).where(BuildItem.build_id == item.build_id,
                                                          BuildItem.product_id == target_id))
            twin.quantity = min(16, twin.quantity + item.quantity)
            self.db.delete(item)
        self.db.flush()
        self.db.execute(update(BuildItem).where(BuildItem.product_id == source_id).values(product_id=target_id))

    def _move_support(self, source_id, target_id):
        t = CpuMotherboardSupport
        for mine, other in ((t.cpu_id, t.motherboard_id), (t.motherboard_id, t.cpu_id)):
            taken = select(other).where(mine == target_id)
            self.db.execute(delete(t).where(mine == source_id, other.in_(taken))
                            .execution_options(synchronize_session=False))
            self.db.execute(update(t).where(mine == source_id).values({mine: target_id})
                            .execution_options(synchronize_session=False))


