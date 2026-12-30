"""The front window: the strongest builds and parts that can be bought right now."""
import time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Product
from app.recommendation.standing import chip_of, standing
from app.repositories.catalog import CatalogRepository
from app.schemas.auto import AutoBuildIn, Showcase, ShowcaseBuild
from app.services import presenter
from app.services.auto_build import AutoBuildService

# title, budget (None: whatever it takes), resolution to balance the parts for
BUILDS = (("Максимальная", None, "4k"), ("Мощная", 250_000, "1440p"), ("Оптимальная", 130_000, "1080p"))
_TTL = 300
_cache: dict[str, tuple[float, Showcase]] = {}


def clear_cache() -> None:
    _cache.clear()


class ShowcaseService:
    def __init__(self, db: Session):
        self.db, self.repo, self.auto = db, CatalogRepository(db), AutoBuildService(db)

    def get(self) -> Showcase:
        key = str(self.db.get_bind().url)
        cached = _cache.get(key)
        if cached and time.monotonic() - cached[0] < _TTL:
            return cached[1]
        out = Showcase(builds=self._builds(), gpus=self._top("gpu"), cpus=self._top("cpu"))
        _cache[key] = (time.monotonic(), out)
        return out

    def _builds(self) -> list[ShowcaseBuild]:
        out, seen = [], set()
        for title, budget, resolution in BUILDS:
            plans = self.auto.generate(AutoBuildIn(budget_kgs=Decimal(budget or 5_000_000), purpose="gaming",
                                                   resolution=resolution)).plans
            plan = next((p for p in reversed(plans)), None)
            parts = plan and tuple(sorted((str(p.product_id), p.quantity) for p in plan.parts))
            if not plan or parts in seen:
                continue
            seen.add(parts)
            out.append(ShowcaseBuild(title=title, budget_kgs=budget, resolution=resolution, plan=plan))
        return out

    def _top(self, category: str, count: int = 4):
        """The strongest models, one product per model: four RTX 5090 in a row tell the visitor nothing."""
        best: dict[str, tuple[float, object]] = {}
        for o in self.auto.offers(category):  # cheapest first
            specs = o.part.specs
            name = chip_of(o.part.name, specs) if category == "gpu" else o.part.name
            score = standing(category, o.part.name, specs)
            if score and (name not in best or score > best[name][0]):
                best[name] = (score, o.part.id)
        ids = [i for _, i in sorted(best.values(), key=lambda x: -x[0])[:count]]
        found = {str(p.id): p for p in self.db.scalars(
            select(Product).options(selectinload(Product.specs)).where(Product.id.in_(ids)))}
        return presenter.cards(self.repo, [found[str(i)] for i in ids if str(i) in found])
