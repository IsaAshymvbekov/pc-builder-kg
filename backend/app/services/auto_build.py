import time
from collections import defaultdict
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.catalog.registry import CATEGORIES
from app.catalog.sameness import NO_BRAND
from app.core.errors import NotFound
from app.models import Product, ProductOffer, Store
from app.recommendation import monitor as screens
from app.recommendation.optimizer import NEEDS_GPU, Optimizer, Option, Plan, Wish
from app.repositories.catalog import valid_offer
from app.schemas.auto import AutoBuildIn, AutoBuildOut, AutoPart, AutoPlan
from app.schemas.public import BuildItemIn
from app.services.builds import BuildService, CompatibilityService

NAMES = {"economy": ("Экономная", "Не больше 75% бюджета: лучшее, что можно собрать с запасом денег."),
         "balanced": ("Сбалансированная", "До 90% бюджета: ровная сборка без лишних трат."),
         "maximum": ("Максимум", "Лучшее, что укладывается в весь бюджет."),
         "closest": ("Самая дешёвая подходящая", "Дешевле под эти условия из наличия не собрать.")}
JOB = {"gaming": "игр", "competitive": "киберспорта", "workstation": "рабочих программ", "programming": "разработки",
       "ai": "нейросетей", "office": "офиса"}
SCREENS = {"1080p": "Full HD", "1440p": "2K", "4k": "4K"}
USED = " Деталь б/у: проверьте её при покупке и уточните гарантию."
_TTL = 120
_pools: dict[tuple, tuple[float, dict]] = {}


def clear_cache() -> None:
    _pools.clear()


def money(value) -> str:
    return f"{value:,.0f}".replace(",", "\u00a0") + "\u00a0сом"


class AutoBuildService:
    def __init__(self, db: Session):
        self.db = db
        self.compat = CompatibilityService(db)
        self.builds = BuildService(db)

    def _pool(self, store: Store | None, used: bool = False) -> dict[str, list[Option]]:
        key = (str(self.db.get_bind().url), store.id if store else None, used)
        cached = _pools.get(key)
        if cached and time.monotonic() - cached[0] < _TTL:
            return cached[1]
        query = (select(ProductOffer).join(ProductOffer.store).join(ProductOffer.product)
                 .options(contains_eager(ProductOffer.product).selectinload(Product.specs))
                 .where(valid_offer(used)).order_by(ProductOffer.price_kgs, ProductOffer.id))
        if store:
            query = query.where(ProductOffer.store_id == store.id)
        pool, seen = defaultdict(list), set()
        for o in self.db.scalars(query):
            if o.product_id not in seen:  # sorted by price: the first offer is the cheapest
                seen.add(o.product_id)
                pool[o.product.category].append(Option(self.compat.component(o.product), o.price_kgs, str(o.id),
                                                       used=o.condition != "new"))
        _pools[key] = (time.monotonic(), dict(pool))
        return _pools[key][1]

    def offers(self, category: str) -> list[Option]:
        """Everything of one kind that can be bought now, cheapest first."""
        return self._pool(None).get(category, [])

    def generate(self, data: AutoBuildIn) -> AutoBuildOut:
        store = None
        if data.store_slug:
            store = self.db.scalar(select(Store).where(Store.slug == data.store_slug, Store.status == "active"))
            if not store:
                raise NotFound("Магазин не найден")
        wish = Wish(data.budget_kgs, data.purpose, data.resolution, data.cpu_brand, data.gpu_brand, data.upgradable)
        pool, where = self._pool(store, data.used), f" в {store.name}" if store else ""
        named = [o for o in pool.get("monitor", ()) if not o.part.name.startswith(NO_BRAND)]
        screen = screens.choose(named, data.budget_kgs, data.purpose, data.resolution,
                                data.refresh_rate) if data.monitor else None
        if screen:
            wish = replace(wish, extra=screen.price)
        found = Optimizer(pool, wish).solve(self.compat.check)
        out = AutoBuildOut(plans=[self._present(s, p, wish, store, screen) for s, p in found.plans.items()], advice=[])
        if data.monitor and not screen:
            wanted = f" от {data.refresh_rate} Гц" if data.refresh_rate else ""
            out.advice.append(f"Монитора {SCREENS[data.resolution]}{wanted} с известной ценой{where} сейчас нет. "
                              f"{'Попробуйте частоту ниже. ' if wanted else ''}Дальше цена без монитора.")
        if found.missing:
            names = ", ".join(CATEGORIES[c].lower() for c in found.missing)
            out.problem = f"Не из чего собрать{where}: нет подходящих товаров с актуальной ценой ({names})."
            if data.cpu_brand or data.gpu_brand:
                out.advice.append("Попробуйте не ограничивать производителя процессора или видеокарты.")
            if store:
                out.advice.append("Попробуйте искать во всех магазинах.")
        elif not found.plans:
            if found.closest:
                out.closest = self._present("closest", found.closest, wish, store, screen)
                least = found.closest.price + wish.extra
                gap = least - data.budget_kgs
                both = "ПК с монитором" if screen else "ПК"
                out.problem = f"За {money(data.budget_kgs)} собрать {both} для {JOB[data.purpose]}{where} не получится."
                out.advice.append(f"Не хватает примерно {money(gap)}: самая дешёвая подходящая сборка стоит "
                                  f"{money(least)}.")
            else:
                out.problem = f"Совместимую сборку{where} по этим условиям собрать не удалось."
            if data.purpose in NEEDS_GPU:
                out.advice.append("Без отдельной видеокарты выйдет дешевле: выберите «Офис и учёба».")
        elif found.better:
            extra = found.better.price + wish.extra - data.budget_kgs
            part = found.better.items.get("gpu") if data.purpose in NEEDS_GPU else found.better.items["cpu"]
            out.advice.append(f"Если добавить примерно {money(extra)}, сборка станет заметно быстрее: "
                              f"поместится {part[0].part.name}.")
        return out

    def _present(self, style: str, plan: Plan, wish: Wish, store: Store | None,
                 screen: Option | None = None) -> AutoPlan:
        title, summary = NAMES[style]
        bought = {**plan.items, **({"monitor": (screen, 1)} if screen else {})}
        items = [BuildItemIn(product_id=o.part.id, quantity=n, offer_id=o.offer_id if store or o.used else None)
                 for o, n in bought.values()]
        return AutoPlan(
            style=style, title=title, summary=summary, evaluation=self.builds.evaluate_items(items),
            parts=[AutoPart(product_id=o.part.id, offer_id=o.offer_id if store or o.used else None, quantity=n,
                            reason=self._reason(category, o, n, plan, wish) + (USED if o.used else ""))
                   for category, (o, n) in bought.items()])

    @staticmethod
    def _reason(category: str, o: Option, n: int, plan: Plan, wish: Wish) -> str:
        cpu, gpu = plan.items["cpu"][0], plan.items.get("gpu", (None,))[0]
        if category == "cpu":
            text = f"Подходит для {JOB[wish.purpose]}"
            if gpu and wish.purpose in ("gaming", "competitive"):
                text += " и по силам этой видеокарте"
            if o.get("socket") in ("AM5", "LGA1851"):
                text += ". Платформа современная, процессор можно будет заменить на новый"
            return text + "."
        if category == "gpu":
            if wish.purpose == "ai":
                return f"Для нейросетей важнее всего видеопамять: здесь {o.get('vram_gb') or 'неизвестно сколько'} ГБ."
            if wish.purpose in ("gaming", "competitive"):
                return f"Больше всего влияет на игры, поэтому на неё ушло {o.price / plan.price:.0%} цены сборки."
            return "Ускоряет программы, которые умеют работать с видеокартой."
        if category == "motherboard":
            return (f"Самая выгодная плата с сокетом {cpu.get('socket')} и памятью {o.get('memory_type')}"
                    + (", с четырьмя слотами памяти на будущее." if plan.roomy and o.get("memory_slots") == 4 else "."))
        if category == "ram":
            total = o.get("capacity_gb") * n
            return f"{total} ГБ {o.get('memory_type')}: достаточно для {JOB[wish.purpose]}."
        if category == "ssd":
            speed = "Быстрый NVMe" if o.get("interface") == "NVMe" else "SSD"
            return f"{speed} под систему и программы, {o.get('capacity_gb')} ГБ."
        if category == "psu":
            need = plan.report.power["recommended_w"] if plan.report and plan.report.power else None
            return f"{o.get('wattage')} Вт" + (f" при рекомендуемых {need} Вт." if need else
                                                " с запасом по расчётной нагрузке.")
        if category == "cooler":
            return f"В комплекте процессора кулера нет или это не указано. Этот рассчитан на {o.get('tdp_rating')} Вт."
        if category == "monitor":
            return (f"{o.get('diagonal'):g}″, {o.get('resolution')}, {o.get('refresh_rate'):g} Гц: разрешение то, "
                    "под которое подобрана сборка. Цена уже внутри бюджета.")
        if category == "fan":
            return "Чтобы видеокарта и процессор не перегревались: в самом корпусе вентиляторов мало или нет."
        text = "Самый доступный корпус, в который всё помещается по известным размерам."
        if o.get("fans_included") is None:
            text += " Есть ли в нём вентиляторы, магазин не указал: посмотрите на фото."
        elif o.get("fans_included"):
            text += f" Вентиляторов уже в комплекте: {o.get('fans_included')}."
        return text


