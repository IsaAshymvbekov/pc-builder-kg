"""Choosing a build for a budget. Pure: options in, plans out, no database and no shop names.

1. For every processor and graphics card, take the cheapest parts that satisfy both.
2. Price the result, estimate how it does the job, keep what fits the budget.
3. The caller's `check` runs the real compatibility rules; an incompatible plan is never returned.

A solver (OR-Tools) could replace `plans()` without touching the rest.
"""
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal

from app.catalog.sameness import NO_BRAND
from app.compatibility.engine import Component, Context, Report, estimate_power, fans_needed
from app.compatibility.platforms import platform_status, series_of
from app.recommendation.performance import cpu_index, gpu_index, gpu_power

PURPOSES = ("gaming", "competitive", "workstation", "programming", "ai", "office")
NEEDS_GPU = ("gaming", "competitive", "ai")
# How strong a card a 100-point processor can keep busy: higher resolution shifts work to the card.
CPU_REACH = {"1080p": 1.6, "1440p": 2.3, "4k": 3.5}
RAM_GB = {"gaming": (16, 32), "competitive": (16, 32), "workstation": (32, 64), "programming": (16, 32),
          "ai": (32, 64), "office": (8, 16)}
SSD_GB = {"gaming": (480, 960), "competitive": (480, 960), "workstation": (480, 960), "programming": (480, 960),
          "ai": (960, 1900), "office": (240, 480)}
LONG_LIVED = ("AM5", "LGA1851")
MINIMUM_SHARE = {"economy": Decimal("0.75"), "balanced": Decimal("0.90"), "maximum": Decimal(1)}


@dataclass(frozen=True)
class Option:
    """One product at the price a visitor would pay."""

    part: Component
    price: Decimal
    offer_id: str
    index: tuple[int, int] | int | None = None
    used: bool = False

    def get(self, key):
        return self.part.get(key)


@dataclass(frozen=True)
class Wish:
    budget: Decimal
    purpose: str = "gaming"
    resolution: str = "1080p"
    cpu_brand: str | None = None
    gpu_brand: str | None = None
    upgradable: bool = False
    extra: Decimal = Decimal(0)  # spent outside the PC (a monitor) but inside the same budget


@dataclass
class Plan:
    items: dict[str, tuple[Option, int]]
    price: Decimal
    power: float   # how well it does the job, comparable only within one request
    score: float = 0.0
    report: Report | None = None
    roomy: bool = False


@dataclass
class Result:
    plans: dict[str, Plan] = field(default_factory=dict)
    closest: Plan | None = None
    better: Plan | None = None
    missing: list[str] = field(default_factory=list)


def _cheapest(options: Iterable[Option], weight: Callable[[Option], float] = lambda o: 1.0) -> Option | None:
    return min(options, key=lambda o: (float(o.price) * weight(o), o.part.id), default=None)


def rate(wish: Wish, cpu: Option, gpu: Option | None) -> float:
    games, threads = cpu.index
    card = gpu.index if gpu else 0
    if wish.purpose in ("gaming", "competitive"):
        reach = games * CPU_REACH[wish.resolution] * (0.7 if wish.purpose == "competitive" else 1)
        return (reach ** -4 + card ** -4) ** -0.25  # the weaker side decides
    if wish.purpose == "ai":
        memory = float(gpu.get("vram_gb") or 6)
        return (card * 0.4 + memory * 12) * (1 if gpu.get("gpu_vendor") == "NVIDIA" else 0.6) + threads * 0.1
    if wish.purpose == "workstation":
        return threads * 0.75 + card * 0.35
    if wish.purpose == "programming":
        return threads + min(card, 60) * 0.1
    return min(threads, 90) + min(card, 20) * 0.1  # office work stops noticing beyond this


class Optimizer:
    def __init__(self, pool: dict[str, list[Option]], wish: Wish):
        self.wish = wish
        brand = lambda o, want: not want or o.part.name.lower().startswith(want.lower())  # noqa: E731
        self.cpus = self._best_offers(
            replace(o, index=i) for o in pool.get("cpu", ())
            if brand(o, wish.cpu_brand) and o.get("socket") and o.get("series") and (i := cpu_index(o.part.name)))
        self.gpus = self._best_offers(
            (replace(o, index=i) for o in pool.get("gpu", ())
             if (not wish.gpu_brand or (o.get("gpu_vendor") or "").lower() == wish.gpu_brand.lower())
             and (i := gpu_index(o.get("gpu_chip"), o.get("vram_gb")))),
            key=lambda o: (o.get("gpu_chip"), o.get("vram_gb")), keep=2)
        self.boards = [o for o in pool.get("motherboard", ())
                       if o.get("socket") and o.get("chipset") and o.get("memory_type")]
        self.rams = [o for o in pool.get("ram", ()) if o.get("memory_type") and o.get("capacity_gb")
                     and o.get("module_format") != "SO-DIMM"
                     and not re.search(r"\b(ECC|REG|RDIMM|LRDIMM)\b", o.part.name, re.I)]
        self.ssds = [o for o in pool.get("ssd", ()) if o.get("capacity_gb") and o.get("interface")
                     and o.get("form_factor") in ("M.2", "2.5")]
        self.psus = [o for o in pool.get("psu", ()) if o.get("wattage") and (o.get("form_factor") or "ATX") == "ATX"]
        self.cases, self.coolers = list(pool.get("case", ())), [
            o for o in pool.get("cooler", ()) if o.get("supported_sockets") and o.get("cooler_type") == "air"]
        # A nameless drive or power supply is no place to save, unless there is nothing else.
        for name in ("rams", "ssds", "psus", "cases", "coolers", "boards"):
            named = [o for o in getattr(self, name) if not o.part.name.startswith(NO_BRAND)]
            setattr(self, name, named or getattr(self, name))
        self.fans = [o for o in pool.get("fan", ()) if o.get("size_mm") == 120 and not o.part.name.startswith(NO_BRAND)
                     and re.match(r"[34]\s?-?pin", o.get("connector") or "")
                     and not re.search("реверс|комплект", o.part.name, re.I)
                     and (o.get("pack_count") or 1) == 1]
        self._cache: dict = {}

    @staticmethod
    def _best_offers(options, key=lambda o: o.part.name, keep=1) -> list[Option]:
        groups: dict = {}
        for o in sorted(options, key=lambda o: (o.price, o.part.id)):
            groups.setdefault(key(o), []).append(o)
        return [o for g in groups.values() for o in g[:keep]]

    def _memo(self, *key, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    # --- one part at a time ---

    @staticmethod
    def _solid(board: Option) -> bool:
        return board.get("chipset")[0] in "BXZ" and (board.get("memory_slots") or 0) >= 4

    def board(self, cpu: Option, memory: str, roomy: bool, strong: bool = False) -> Option | None:
        def fits(o):
            status = platform_status(o.get("socket"), o.get("chipset"), series_of(cpu.part.name, cpu.part.specs))
            return o.get("socket") == cpu.get("socket") and o.get("memory_type") == memory and status in (
                "native", "bios_update")

        def weight(o):
            series = series_of(cpu.part.name, cpu.part.specs)
            old_bios = platform_status(o.get("socket"), o.get("chipset"), series) == "bios_update"
            return 1.12 if old_bios else 1.0  # worth paying a little to avoid a board that may not start

        options = [o for o in self.boards if fits(o)]
        if roomy:
            better = [o for o in options if self._solid(o)]
            options = better or options
        if strong:  # power delivery: a flagship processor does not belong on the cheapest board
            options = self._worthy(options, float(cpu.price) * 0.35)
        return _cheapest(options, weight)

    @staticmethod
    def serious(cpu: Option, gpu: Option | None) -> bool:
        """A strong machine: here a bare board, one memory stick or a tiny SSD is a mistake, not a saving."""
        return bool(gpu and gpu.index >= 150) or cpu.index[0] >= 125 or cpu.index[1] >= 180

    def ram(self, memory: str, slots: int, roomy: bool) -> tuple[Option, int] | None:
        target, floor = RAM_GB[self.wish.purpose][roomy], 5200 if memory == "DDR5" else 3000
        found = []
        for o in self.rams:
            if o.get("memory_type") != memory:
                continue
            sticks = o.get("modules_count")
            for n in (1, 2) if sticks == 1 else (1,):
                total = o.get("capacity_gb") * n
                if target <= total <= target * 2 and (sticks or 1) * n <= slots:
                    one = (sticks or 1) * n == 1
                    slow = (o.get("speed_mhz") or 0) < floor
                    found.append((float(o.price) * n * (1.3 if one else 1) * (1.1 if slow else 1), o.part.id, o, n))
        return min(found, key=lambda f: f[:2])[2:] if found else None

    def ssd(self, m2_slots, roomy: bool) -> Option | None:
        target = SSD_GB[self.wish.purpose][roomy]
        options = [o for o in self.ssds if o.get("capacity_gb") >= target
                   and (o.get("form_factor") == "2.5" or (o.get("interface") == "NVMe" and m2_slots != 0))]
        return _cheapest(options, lambda o: 1.0 if o.get("interface") == "NVMe" else 1.25)

    def cooler(self, cpu: Option) -> Option | None:
        need = cpu.get("max_power") or (cpu.get("tdp") or 95) * 1.35
        options = [o for o in self.coolers if cpu.get("socket") in o.get("supported_sockets")
                   and (o.get("tdp_rating") or 0) >= need]
        return _cheapest(self._worthy(options, float(cpu.price) * 0.05))

    @staticmethod
    def _worthy(options: list[Option], floor: float) -> list[Option]:
        """Leave out parts too cheap for the machine; if all are, keep the dearest few."""
        return [o for o in options if float(o.price) >= floor] or sorted(options, key=lambda o: o.price)[-3:]

    def psu(self, watts: int, roomy: bool) -> Option | None:
        options = [o for o in self.psus if o.get("wattage") >= watts]
        rated = [o for o in options if o.get("efficiency_rating")]
        if watts >= 750:
            rated = [o for o in rated if re.search("gold|platinum|titanium", o.get("efficiency_rating"), re.I)] or rated
        return _cheapest(rated or options)  # the power supply is the wrong place to save

    def case(self, form, length, height, floor=0) -> Option | None:
        def state(o):  # 0 fits for sure, 1 something is not published, None does not fit
            doubts = 0
            for need, room, ok in (
                    (form, o.get("motherboard_form_factors"), lambda a, b: a in b),
                    (length, o.get("max_gpu_length_mm"), lambda a, b: a + 10 <= b),
                    (height, o.get("max_cooler_height_mm"), lambda a, b: a + 3 <= b)):
                if need == 0:
                    continue
                if need is None or room is None:
                    doubts = 1
                elif not ok(need, room):
                    return None
            return doubts

        options = self._worthy([o for o in self.cases if state(o) is not None], floor)
        return _cheapest(options, lambda o: 1.0 + 0.3 * state(o))

    def watts(self, cpu: Option, gpu: Option | None) -> int:
        cpu_w = cpu.get("max_power") or math.ceil((cpu.get("tdp") or 110) * 1.35)
        parts = [Component("c", "cpu", "", {"max_power": cpu_w}), Component("s", "ssd", "", {})]
        if gpu:
            board = gpu.get("board_power") or math.ceil(gpu_power(gpu.get("gpu_chip")) * 1.1)
            parts.append(Component("g", "gpu", "", {"board_power": board,
                                                    "recommended_psu": gpu.get("recommended_psu")}))
        return estimate_power(Context(parts))["recommended_w"]

    # --- whole builds ---

    def missing(self) -> list[str]:
        needed = {"cpu": self.cpus, "motherboard": self.boards, "ram": self.rams, "ssd": self.ssds, "psu": self.psus,
                  "case": self.cases}
        if self.wish.purpose in NEEDS_GPU:
            needed["gpu"] = self.gpus
        return [c for c, options in needed.items() if not options]

    def plans(self) -> list[Plan]:
        if self.wish.purpose in NEEDS_GPU:
            return self._combine(self.gpus)
        if self.wish.purpose == "workstation":
            return self._combine([*self.gpus, None])
        # Office and code run on built-in graphics; a card is bought only when no processor has any.
        return self._combine([None]) or self._combine(self.gpus)

    def _combine(self, cards: list[Option | None]) -> list[Plan]:
        out = []
        for cpu in self.cpus:
            # "Unknown" is not "included": without a stated boxed cooler one is added.
            cooler = None if cpu.get("boxed_cooler") else self._memo(
                "cooler", cpu.part.id, make=lambda c=cpu: self.cooler(c))
            if cooler is None and not cpu.get("boxed_cooler"):
                continue
            for memory in cpu.get("memory_types") or ():
                for roomy in (False, True):
                    board = self.board(cpu, memory, roomy, cpu.index[1] >= 180 or cpu.index[0] >= 150)
                    if not board:
                        continue
                    slots = board.get("memory_slots") or 2
                    ram = self._memo("ram", memory, slots, roomy,
                                     make=lambda m=memory, s=slots, r=roomy: self.ram(m, s, r))
                    ssd = self._memo("ssd", board.get("m2_slots") == 0, roomy, make=lambda b=board, r=roomy: self.ssd(
                        b.get("m2_slots"), r))
                    if not ram or not ssd:
                        continue
                    for gpu in cards:
                        if gpu is None and cpu.get("integrated_graphics") is not True:
                            continue
                        plan = self._assemble(cpu, board, ram, ssd, gpu, cooler, roomy)
                        if plan:
                            out.append(plan)
        return out

    def _assemble(self, cpu, board, ram, ssd, gpu, cooler, roomy) -> Plan | None:
        watts = self._memo("watts", cpu.part.id, gpu and gpu.part.id, make=lambda: self.watts(cpu, gpu))
        psu = self._memo("psu", watts, roomy, make=lambda: self.psu(watts, roomy))
        fit = (board.get("form_factor"), gpu.get("length_mm") if gpu else 0, cooler.get("height_mm") if cooler else 0)
        # Airflow and room matter in a hot machine, so the case costs at least a few percent of what it holds.
        floor = round(float(cpu.price + (gpu.price if gpu else 0)) * 0.03, -3) if self.serious(cpu, gpu) else 0
        case = self._memo("case", fit, floor, make=lambda: self.case(*fit, floor))
        if not psu or not case:
            return None
        items = {"cpu": (cpu, 1), "motherboard": (board, 1), "ram": ram, "gpu": (gpu, 1), "ssd": (ssd, 1),
                 "psu": (psu, 1), "case": (case, 1), "cooler": (cooler, 1)}
        items = {k: v for k, v in items.items() if v[0]}
        given = case.get("fans_included")
        if given is not None and self.fans:  # an unknown number is left to the person, with a hint
            lack = self._memo("airflow", cpu.part.id, gpu and gpu.part.id, make=lambda: fans_needed(
                Context([o.part for o, _ in items.values()]))) - given
            places = case.get("fan_slots_120")
            lack = int(lack if places is None else min(lack, places))
            if lack > 0:
                items["fan"] = (_cheapest(self.fans), lack)
        roomy = roomy and self._solid(board)
        power = rate(self.wish, cpu, gpu) * (1.05 if roomy else 0.75 if self.serious(cpu, gpu) else 1)
        return Plan(items, sum((o.price * n for o, n in items.values()), Decimal(0)), power, roomy=roomy)

    def solve(self, check: Callable[[list[Component]], Report]) -> Result:
        result = Result(missing=self.missing())
        if result.missing:
            return result
        plans, seen = self.plans(), set()
        if self.wish.upgradable:
            lasting = [p for p in plans if self._lasting(p)]
            if any(p.price + self.wish.extra <= self.wish.budget for p in lasting):
                plans = lasting
        previous: Plan | None = None
        for style, share in MINIMUM_SHARE.items():
            limit = self.wish.budget * share - self.wish.extra
            # Saving matters more in the cheaper styles; the last one only wants the result.
            thrift = {"economy": 0.45, "balanced": 0.2, "maximum": 0.02}[style]
            pool = [p for p in plans if p.price <= limit]
            for p in pool:
                p.score = p.power / float(p.price) ** thrift
            best = self._verified(pool, check)
            if best and self._key(best) in seen and previous:
                # Extra money buys no speed here, so offer what it does buy: a platform with a future, more room.
                spare = [p for p in pool if p.price > previous.price * Decimal("1.03") and self._key(p) not in seen
                         and p.power >= previous.power * 0.97]
                for p in spare:
                    extras = (1.15 if self._lasting(p) else 1) * (1.05 if p.roomy else 1)
                    p.score = p.power * extras / float(p.price) ** 0.1
                best = self._verified(spare, check)
            if best and self._key(best) not in seen:
                seen.add(self._key(best))
                result.plans[style] = previous = best
        if not result.plans:
            for p in plans:
                p.score = -float(p.price)
            result.closest = self._verified(plans, check, by_doubt=False)
        else:
            top = max(result.plans.values(), key=lambda p: p.power)
            room = self.wish.budget - self.wish.extra
            step = [p for p in plans if room < p.price <= room + self.wish.budget * Decimal("0.3")
                    and p.power >= top.power * 1.15]
            for p in step:
                p.score = -float(p.price)
            result.better = self._verified(step, check, by_doubt=False)
        return result

    @staticmethod
    def _key(plan: Plan) -> tuple:
        return tuple(sorted((o.part.id, n) for o, n in plan.items.values()))

    @staticmethod
    def _lasting(plan: Plan) -> bool:
        return plan.items["cpu"][0].get("socket") in LONG_LIVED

    @staticmethod
    def _verified(plans: list[Plan], check, by_doubt=True, tries=60) -> Plan | None:
        """The best plan that the real rules accept; open questions and warnings cost it a little."""
        good = []
        for p in sorted(plans, key=lambda p: -p.score)[:tries]:
            p.report = p.report or check([replace(o.part, quantity=n) for o, n in p.items.values()])
            if p.report.status == "incompatible":
                continue
            if not by_doubt:
                return p
            real = [f for f in p.report.findings if f.severity != "info"]
            doubts = sum(f.status == "unknown" for f in real) + 0.7 * sum(f.status == "warning" for f in real)
            good.append((p.score * 0.985 ** doubts, -float(p.price), p))
        return max(good, key=lambda g: g[:2])[2] if good else None
