import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.catalog.registry import BUILD_CATEGORIES, MULTIPLE_CATEGORIES
from app.compatibility.engine import RANK, Component, Context, CpuSupport, evaluate
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.security import hash_token, new_token, token_matches
from app.integrations.registry import ADAPTERS
from app.models import Build, BuildItem, CpuMotherboardSupport, Product
from app.repositories.catalog import CatalogRepository, is_buyable, is_valid
from app.schemas.public import (
    BuildIn,
    BuildItemIn,
    BuildLine,
    BuildOut,
    CandidateVerdict,
    CompatibilityOut,
    Evaluation,
    StoreTotal,
)
from app.services import presenter


@dataclass
class _Line:
    product: Product
    quantity: int
    offer_id: uuid.UUID | None
    saved_price: Decimal | None = None


class CompatibilityService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def component(p: Product, quantity: int = 1) -> Component:
        return Component(str(p.id), p.category, p.name, {s.key: s.value for s in p.specs}, quantity)

    def _support(self, pairs) -> dict[tuple[str, str], CpuSupport]:
        if not pairs:
            return {}
        t = CpuMotherboardSupport
        rows = self.db.scalars(select(t).where(t.cpu_id.in_({uuid.UUID(c) for c, _ in pairs}),
                                               t.motherboard_id.in_({uuid.UUID(m) for _, m in pairs})))
        return {(str(r.cpu_id), str(r.motherboard_id)): CpuSupport(r.supported, r.min_bios_version) for r in rows}

    @staticmethod
    def _pair(items):
        ids = {i.category: i.id for i in items if i.category in ("cpu", "motherboard")}
        return (ids["cpu"], ids["motherboard"]) if len(ids) == 2 else None

    def check(self, items: list[Component]):
        pair = self._pair(items)
        return evaluate(Context(items, self._support([pair]).get(pair) if pair else None))

    def candidates(self, items: list[Component], category: str, options: list[Component]):
        """How each option would sit in the current build. Only findings that involve it count."""
        rest = items if category in MULTIPLE_CATEGORIES else [i for i in items if i.category != category]
        setups = {o.id: [*(i for i in rest if i.id != o.id), o] for o in options}
        support = self._support([p for s in setups.values() if (p := self._pair(s))])
        out = {}
        for oid, setup in setups.items():
            report = evaluate(Context(setup, support.get(self._pair(setup))))
            mine = [f for f in report.findings if oid in f.affected and f.severity != "info"
                    and (len(f.affected) > 1 or f.rule == "ram_format")]
            status = max((f.status for f in mine), key=RANK.get, default="not_checked")
            out[oid] = CandidateVerdict(status=status, reasons=[
                f.explanation for f in mine if f.status == status and status != "compatible"][:3])
        return out


class BuildService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CatalogRepository(db)
        self.compat = CompatibilityService(db)

    def _lines(self, items: list[BuildItemIn]) -> list[_Line]:
        products = self.repo.get_many([i.product_id for i in items])
        lines: dict[uuid.UUID, _Line] = {}
        for i in items:
            p = products.get(i.product_id)
            if not p:
                raise NotFound("Один из товаров сборки не найден")
            if p.category not in BUILD_CATEGORIES:
                raise Invalid(f"{p.name}: эта категория не входит в сборку")
            if p.id in lines:  # duplicates, or two products that were merged since
                lines[p.id].quantity = min(16, lines[p.id].quantity + i.quantity)
            else:
                lines[p.id] = _Line(p, i.quantity, i.offer_id)
        single = defaultdict(int)
        for line in lines.values():
            if line.product.category not in MULTIPLE_CATEGORIES:
                single[line.product.category] += line.quantity
        if any(n > 1 for n in single.values()):
            raise Invalid("Процессор, плата, видеокарта, блок питания, корпус и кулер — по одному на сборку")
        return list(lines.values())

    def _evaluate(self, lines: list[_Line], computers: int = 1) -> Evaluation:
        products = [x.product for x in lines]
        offers = self.repo.offers_for([p.id for p in products])
        cards = {c.id: c for c in presenter.cards(self.repo, products)}
        out, total, per_store, chosen = [], Decimal(0), defaultdict(dict), defaultdict(list)
        for line in lines:
            valid = [o for o in offers.get(line.product.id, []) if is_valid(o)]
            # A used part gets into a build only by an explicit choice, never as "the cheapest".
            pinned = next((o for o in offers.get(line.product.id, []) if o.id == line.offer_id and is_buyable(o)), None)
            offer = pinned or (valid[0] if valid else None)
            if offer:
                chosen[offer.store].append((offer.external_product_id, line.quantity * computers))
            line_total = offer.price_kgs * line.quantity if offer else None
            total += line_total or 0
            for o in valid:
                per_store[o.store].setdefault(line.product.id, (o, line.quantity))
            out.append(BuildLine(
                product=cards[line.product.id], quantity=line.quantity,
                offer=presenter.offer_out(offer) if offer else None, pinned=pinned is not None,
                pin_lost=line.offer_id is not None and pinned is None, line_total_kgs=line_total,
                saved_price_kgs=line.saved_price))
        report = self.compat.check([self.compat.component(x.product, x.quantity) for x in lines])
        return Evaluation(
            lines=out, total_kgs=total, unpriced=sum(x.offer is None for x in out),
            store_totals=self._store_totals(per_store, computers),
            carts={s.slug: url for s, items in chosen.items() if (url := self._cart(s, items))},
            compatibility=CompatibilityOut.model_validate(asdict(report)))

    @staticmethod
    def _cart(store, items) -> str | None:
        adapter = ADAPTERS.get(store.integration_type)
        return adapter.cart_url(items) if adapter else None

    @classmethod
    def _store_totals(cls, per_store, computers: int) -> list[StoreTotal]:
        totals = [StoreTotal(store_slug=store.slug, store_name=store.name, covered=len(found),
                             total_kgs=sum(o.price_kgs * n for o, n in found.values()),
                             cart_url=cls._cart(store, [(o.external_product_id, n * computers)
                                                        for o, n in found.values()]),
                             offers={product: o.id for product, (o, _) in found.items()})
                  for store, found in per_store.items()]
        return sorted(totals, key=lambda s: (-s.covered, s.total_kgs))

    def evaluate_items(self, items: list[BuildItemIn], computers: int = 1) -> Evaluation:
        return self._evaluate(self._lines(items), computers)

    def evaluate_candidates(self, items, category, candidate_ids):
        chosen = [self.compat.component(x.product, x.quantity) for x in self._lines(items)]
        found = self.repo.get_many(candidate_ids)
        options = [self.compat.component(p) for p in found.values() if p.category == category]
        return self.compat.candidates(chosen, category, options)

    # --- persistence ---

    def _apply(self, build: Build, data: BuildIn):
        if not data.items:
            raise Invalid("Добавьте в сборку хотя бы один компонент")
        lines = self._lines(data.items)
        ev = self._evaluate(lines)
        build.title = data.title.strip() or "Моя сборка"
        build.purpose, build.budget_kgs = data.purpose, data.budget_kgs
        build.total_price_kgs = ev.total_kgs
        build.items.clear()
        self.db.flush()
        for line, result in zip(lines, ev.lines, strict=True):
            build.items.append(BuildItem(
                product_id=line.product.id, category=line.product.category, quantity=line.quantity,
                offer_id=result.offer.id if result.pinned else None,
                selected_price_kgs=result.offer.price_kgs if result.offer else None))

    def create(self, data: BuildIn) -> tuple[Build, str]:
        token = new_token()
        build = Build(share_token=new_token(), edit_token_hash=hash_token(token), title=data.title,
                      total_price_kgs=0)
        self.db.add(build)
        self._apply(build, data)
        self.db.commit()
        return build, token

    def _owned(self, build_id, token: str | None) -> Build:
        build = self.db.get(Build, build_id)
        if not build:
            raise NotFound("Сборка не найдена")
        if not token or not token_matches(token, build.edit_token_hash):
            raise Forbidden("Нет прав на изменение этой сборки")
        return build

    def update(self, build_id, token, data: BuildIn) -> Build:
        build = self._owned(build_id, token)
        self._apply(build, data)
        self.db.commit()
        return build

    def delete(self, build_id, token) -> None:
        self.db.delete(self._owned(build_id, token))
        self.db.commit()

    def get_owned(self, build_id, token) -> BuildOut:
        return self._present(self._owned(build_id, token))

    def get_shared(self, share_token: str) -> BuildOut:
        build = self.db.scalar(select(Build).options(selectinload(Build.items))
                               .where(Build.share_token == share_token))
        if not build:
            raise NotFound("Сборка не найдена: ссылка неверна или сборку удалили")
        return self._present(build)

    def _present(self, build: Build) -> BuildOut:
        products = self.repo.get_many([i.product_id for i in build.items])
        order = {c: n for n, c in enumerate(BUILD_CATEGORIES)}
        lines = [_Line(products[i.product_id], i.quantity, i.offer_id, i.selected_price_kgs)
                 for i in sorted(build.items, key=lambda i: (order.get(i.category, 99), str(i.id)))]
        return BuildOut(
            id=build.id, title=build.title, purpose=build.purpose, budget_kgs=build.budget_kgs,
            share_token=build.share_token, saved_total_kgs=build.total_price_kgs, created_at=build.created_at,
            updated_at=build.updated_at, evaluation=self._evaluate(lines))
