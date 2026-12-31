"""Compatibility rules. Pure functions: components in, findings out, no database.

A rule that lacks a fact returns `unknown` and names the fact. It never returns `compatible`.
Order of severity for the overall verdict: incompatible > unknown > warning > compatible.
"""
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from app.catalog.registry import REQUIRED_CATEGORIES, SPEC_INDEX
from app.compatibility.platforms import platform_status, series_of

COMPATIBLE, WARNING, INCOMPATIBLE, UNKNOWN = "compatible", "warning", "incompatible", "unknown"
RANK = {COMPATIBLE: 0, WARNING: 1, UNKNOWN: 2, INCOMPATIBLE: 3}


@dataclass(frozen=True)
class Component:
    id: str
    category: str
    name: str
    specs: dict
    quantity: int = 1

    def get(self, key):
        return self.specs.get(key)


@dataclass(frozen=True)
class CpuSupport:
    """A row of the board maker's CPU list."""

    supported: bool
    min_bios: str | None = None


@dataclass
class Finding:
    rule: str
    status: str
    severity: str  # critical | major | info. Info never changes the overall verdict.
    title: str
    explanation: str
    affected: list[str]
    suggestion: str | None = None
    missing: list[str] = field(default_factory=list)


@dataclass
class Report:
    status: str
    findings: list[Finding]
    missing_categories: list[str]
    power: dict | None


@dataclass
class Context:
    items: list[Component]
    cpu_support: CpuSupport | None = None

    def all(self, category: str) -> list[Component]:
        return [i for i in self.items if i.category == category]

    def one(self, category: str) -> Component | None:
        found = self.all(category)
        return found[0] if found else None


Rule = Callable[[Context], Iterable[Finding]]
RULES: list[Rule] = []


def rule(fn: Rule) -> Rule:
    RULES.append(fn)
    return fn


def unknown(rule_id, title, severity, *needs: tuple[Component, str]) -> Finding | None:
    """Finding for absent facts, or None when every fact is present."""
    gaps = [(c, k) for c, k in needs if c.get(k) is None]
    if not gaps:
        return None
    parts = [f"{SPEC_INDEX[c.category][k].label.lower()} ({c.name})" for c, k in gaps]
    return Finding(rule_id, UNKNOWN, severity, title, "Нет данных: " + "; ".join(parts) + ".",
                   sorted({c.id for c, _ in needs}), "Сверьте эту характеристику на сайте производителя.",
                   [f"{c.category}.{k}" for c, k in gaps])


# --- CPU and motherboard -------------------------------------------------------------------------

@rule
def cpu_socket(ctx):
    cpu, mb = ctx.one("cpu"), ctx.one("motherboard")
    if not (cpu and mb):
        return
    rid, title = "cpu_motherboard_socket", "Сокет процессора и платы"
    if u := unknown(rid, title, "critical", (cpu, "socket"), (mb, "socket")):
        yield u
        return
    ids, a, b = [cpu.id, mb.id], cpu.get("socket"), mb.get("socket")
    if a != b:
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Процессор — {a}, плата — {b}.", ids,
                      f"Выберите плату с сокетом {a} или процессор под {b}.")
    else:
        yield Finding(rid, COMPATIBLE, "critical", title, f"Оба {a}.", ids)


@rule
def cpu_chipset_bios(ctx):
    cpu, mb = ctx.one("cpu"), ctx.one("motherboard")
    if not (cpu and mb):
        return
    if cpu.get("socket") and mb.get("socket") and cpu.get("socket") != mb.get("socket"):
        return  # already incompatible; a second verdict would only add noise
    rid, title, ids = "cpu_motherboard_bios", "Поддержка процессора платой и BIOS", [cpu.id, mb.id]
    flash = (" Плата умеет обновлять BIOS без процессора." if mb.get("bios_flashback")
             else " Попросите магазин обновить BIOS перед покупкой.")
    if s := ctx.cpu_support:
        if not s.supported:
            yield Finding(rid, INCOMPATIBLE, "critical", title,
                          "Производитель платы не включил этот процессор в список поддержки.", ids,
                          "Выберите другую плату.")
        elif s.min_bios:
            yield Finding(rid, WARNING, "critical", title, f"Нужен BIOS версии {s.min_bios} или новее.", ids,
                          "Уточните версию BIOS у продавца." + flash)
        else:
            yield Finding(rid, COMPATIBLE, "critical", title, "Процессор есть в списке поддержки платы.", ids)
        return
    if u := unknown(rid, title, "critical", (cpu, "series"), (mb, "chipset"), (mb, "socket")):
        yield u
        return
    series, chipset = series_of(cpu.name, cpu.specs), mb.get("chipset")
    status = platform_status(mb.get("socket"), chipset, series)
    if status == "native":
        yield Finding(rid, COMPATIBLE, "critical", title, f"Чипсет {chipset} поддерживает {series} "
                      "без обновления BIOS.", ids)
    elif status == "bios_update":
        yield Finding(rid, WARNING, "critical", title, f"Чипсет {chipset} вышел раньше, чем {series}: плата со "
                      "старым BIOS не запустится.", ids, "Уточните версию BIOS у продавца." + flash)
    elif status == "unsupported":
        yield Finding(rid, INCOMPATIBLE, "critical", title,
                      f"Чипсет {chipset} не поддерживает {series}, хотя сокет совпадает.", ids,
                      "Выберите плату на другом чипсете.")
    else:
        yield Finding(rid, UNKNOWN, "critical", title,
                      f"Для пары {chipset} и {series} поддержка зависит от платы.", ids,
                      "Проверьте список CPU Support на сайте производителя платы.",
                      ["motherboard.cpu_support_list"])


@rule
def display_output(ctx):
    cpu = ctx.one("cpu")
    if not cpu or ctx.one("gpu"):
        return
    rid, title = "display_output", "Вывод изображения"
    if u := unknown(rid, title, "critical", (cpu, "integrated_graphics")):
        yield u
    elif not cpu.get("integrated_graphics"):
        yield Finding(rid, INCOMPATIBLE, "critical", title, "В процессоре нет графики, а видеокарта не выбрана.",
                      [cpu.id], "Добавьте видеокарту или возьмите процессор со встроенной графикой.")
    else:
        yield Finding(rid, COMPATIBLE, "critical", title, "Работает встроенная графика процессора.", [cpu.id])


# --- Memory --------------------------------------------------------------------------------------

@rule
def memory_type(ctx):
    mb, cpu = ctx.one("motherboard"), ctx.one("cpu")
    for ram in ctx.all("ram"):
        if mb:
            rid, title, ids = "ram_motherboard_type", "Тип памяти и плата", [ram.id, mb.id]
            if u := unknown(rid, title, "critical", (ram, "memory_type"), (mb, "memory_type")):
                yield u
            elif ram.get("memory_type") != mb.get("memory_type"):
                yield Finding(rid, INCOMPATIBLE, "critical", title,
                              f"Память {ram.get('memory_type')}, плата рассчитана на {mb.get('memory_type')}.",
                              ids, f"Выберите память {mb.get('memory_type')}.")
            else:
                yield Finding(rid, COMPATIBLE, "critical", title, f"Обе стороны — {mb.get('memory_type')}.", ids)
        if cpu and ram.get("memory_type") and cpu.get("memory_types") \
                and ram.get("memory_type") not in cpu.get("memory_types"):
            yield Finding("ram_cpu_type", INCOMPATIBLE, "critical", "Тип памяти и процессор",
                          f"Процессор работает с {', '.join(cpu.get('memory_types'))}, "
                          f"а память — {ram.get('memory_type')}.",
                          [ram.id, cpu.id], "Выберите память, которую поддерживает процессор.")
        if ram.get("module_format") == "SO-DIMM":
            yield Finding("ram_format", INCOMPATIBLE, "critical", "Формат модулей",
                          "Это память для ноутбуков (SO-DIMM), в обычную плату она не встанет.", [ram.id],
                          "Выберите модули DIMM.")


@rule
def memory_slots(ctx):
    mb, rams = ctx.one("motherboard"), ctx.all("ram")
    if not (mb and rams):
        return
    ids = [mb.id, *(r.id for r in rams)]
    rid, title = "ram_slots", "Слоты памяти"
    if u := unknown(rid, title, "critical", (mb, "memory_slots"), *((r, "modules_count") for r in rams)):
        yield u
    else:
        used, slots = sum(r.get("modules_count") * r.quantity for r in rams), mb.get("memory_slots")
        if used > slots:
            yield Finding(rid, INCOMPATIBLE, "critical", title, f"Модулей {used}, слотов {slots}.", ids,
                          "Возьмите меньше модулей большего объёма.")
        elif used == 1:
            yield Finding(rid, WARNING, "major", title, "Один модуль работает в одноканальном режиме.", ids,
                          "Комплект из двух модулей того же объёма будет быстрее.")
        else:
            yield Finding(rid, COMPATIBLE, "critical", title, f"Занято {used} из {slots}.", ids)
    if len(rams) > 1 or any(r.quantity > 1 for r in rams):
        yield Finding("ram_mixed_kits", WARNING, "major", "Несколько комплектов памяти",
                      "Модули из разных комплектов не проверялись вместе и могут не взять заявленную частоту.",
                      ids, "Надёжнее один комплект нужного объёма.")


@rule
def memory_capacity(ctx):
    mb, rams = ctx.one("motherboard"), ctx.all("ram")
    if not (mb and rams):
        return
    ids, rid, title = [mb.id, *(r.id for r in rams)], "ram_capacity", "Объём памяти"
    if u := unknown(rid, title, "major", (mb, "max_memory_gb"), *((r, "capacity_gb") for r in rams)):
        yield u
        return
    total, limit = sum(r.get("capacity_gb") * r.quantity for r in rams), mb.get("max_memory_gb")
    if total > limit:
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Выбрано {total} ГБ, плата поддерживает {limit} ГБ.",
                      ids, "Уменьшите объём памяти.")
    else:
        yield Finding(rid, COMPATIBLE, "major", title, f"{total} ГБ при максимуме {limit} ГБ.", ids)


@rule
def memory_speed(ctx):
    mb = ctx.one("motherboard")
    for ram in ctx.all("ram") if mb else ():
        rid, title, ids = "ram_speed", "Частота памяти", [ram.id, mb.id]
        if u := unknown(rid, title, "major", (ram, "speed_mhz"), (mb, "max_memory_speed")):
            yield u
        elif ram.get("speed_mhz") > mb.get("max_memory_speed"):
            yield Finding(rid, WARNING, "major", title, f"Память {ram.get('speed_mhz')} МТ/с, плата — до "
                          f"{mb.get('max_memory_speed')} МТ/с. Память будет работать медленнее.", ids,
                          "За лишнюю частоту можно не переплачивать.")
        else:
            yield Finding(rid, COMPATIBLE, "major", title, f"{ram.get('speed_mhz')} МТ/с поддерживается "
                          "(через профиль XMP/EXPO).", ids)


# --- Case ----------------------------------------------------------------------------------------

@rule
def board_in_case(ctx):
    mb, case = ctx.one("motherboard"), ctx.one("case")
    if not (mb and case):
        return
    rid, title, ids = "motherboard_case", "Плата в корпусе", [mb.id, case.id]
    if u := unknown(rid, title, "critical", (mb, "form_factor"), (case, "motherboard_form_factors")):
        yield u
    elif mb.get("form_factor") not in case.get("motherboard_form_factors"):
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Плата {mb.get('form_factor')}, корпус принимает "
                      f"{', '.join(case.get('motherboard_form_factors'))}.", ids, "Выберите другой корпус.")
    else:
        yield Finding(rid, COMPATIBLE, "critical", title, f"Формат {mb.get('form_factor')} поддерживается.", ids)


def _fit(rid, title, severity, part, part_key, case, case_key, what, tight_mm):
    if u := unknown(rid, title, severity, (part, part_key), (case, case_key)):
        return u
    size, room, ids = part.get(part_key), case.get(case_key), [part.id, case.id]
    if size > room:
        return Finding(rid, INCOMPATIBLE, "critical", title, f"{what} {size} мм, в корпусе {room} мм.", ids,
                       f"Нужен запас не меньше {size} мм.")
    if room - size < tight_mm:
        return Finding(rid, WARNING, severity, title, f"{what} {size} мм из {room} мм: зазор всего "
                       f"{room - size:g} мм.", ids, "Проверьте, не мешают ли вентиляторы и кабели.")
    return Finding(rid, COMPATIBLE, severity, title, f"{what} {size} мм из {room} мм.", ids)


@rule
def gpu_in_case(ctx):
    gpu, case = ctx.one("gpu"), ctx.one("case")
    if not (gpu and case):
        return
    yield _fit("gpu_case_length", "Длина видеокарты", "critical", gpu, "length_mm", case, "max_gpu_length_mm",
               "Длина", 10)
    # Few case makers publish this, so its absence is reported without spoiling the verdict.
    yield _fit("gpu_case_thickness", "Толщина видеокарты", "info", gpu, "thickness_mm", case,
               "max_gpu_thickness_mm", "Толщина", 3)


@rule
def cooler_in_case(ctx):
    cooler, case = ctx.one("cooler"), ctx.one("case")
    if not (cooler and case):
        return
    if u := unknown("cooler_type", "Тип охлаждения", "critical", (cooler, "cooler_type")):
        yield u
    elif cooler.get("cooler_type") == "air":
        yield _fit("cooler_case_height", "Высота кулера", "critical", cooler, "height_mm", case,
                   "max_cooler_height_mm", "Высота", 3)
    else:
        rid, title, ids = "radiator_case", "Радиатор в корпусе", [cooler.id, case.id]
        if u := unknown(rid, title, "critical", (cooler, "radiator_size"), (case, "supported_radiators")):
            yield u
        elif cooler.get("radiator_size") not in case.get("supported_radiators"):
            yield Finding(rid, INCOMPATIBLE, "critical", title,
                          f"Радиатор {cooler.get('radiator_size')} мм, корпус принимает "
                          f"{', '.join(case.get('supported_radiators'))}.", ids, "Выберите другой размер радиатора.")
        else:
            yield Finding(rid, COMPATIBLE, "critical", title,
                          f"Место под {cooler.get('radiator_size')} мм есть.", ids,
                          "Проверьте толщину радиатора вместе с вентиляторами.")


# --- Cooling -------------------------------------------------------------------------------------

@rule
def cooler_for_cpu(ctx):
    cpu, cooler = ctx.one("cpu"), ctx.one("cooler")
    if not cpu:
        return
    if not cooler:
        rid, title = "cooler_present", "Охлаждение процессора"
        if u := unknown(rid, title, "major", (cpu, "boxed_cooler")):
            yield u
        elif cpu.get("boxed_cooler"):
            yield Finding(rid, COMPATIBLE, "major", title, "Кулер идёт в комплекте с процессором.", [cpu.id])
        else:
            yield Finding(rid, INCOMPATIBLE, "critical", title, "В комплекте процессора нет кулера.", [cpu.id],
                          "Добавьте кулер.")
        return
    ids = [cpu.id, cooler.id]
    rid, title = "cooler_socket", "Крепление кулера"
    if u := unknown(rid, title, "critical", (cpu, "socket"), (cooler, "supported_sockets")):
        yield u
    elif cpu.get("socket") not in cooler.get("supported_sockets"):
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Крепления под {cpu.get('socket')} нет.", ids,
                      f"Выберите кулер с поддержкой {cpu.get('socket')}.")
    else:
        yield Finding(rid, COMPATIBLE, "critical", title, f"Крепление под {cpu.get('socket')} есть.", ids)
    rid, title, power = "cooler_capacity", "Запас охлаждения", _cpu_power(cpu)
    if power is None or cooler.get("tdp_rating") is None:
        yield unknown(rid, title, "major", *([(cpu, "max_power")] if power is None else []),
                      (cooler, "tdp_rating"))
    elif cooler.get("tdp_rating") < power:
        yield Finding(rid, WARNING, "major", title, f"Процессор потребляет до {power} Вт, кулер рассчитан на "
                      f"{cooler.get('tdp_rating')} Вт.", ids, "Под полной нагрузкой частоты могут снижаться.")
    else:
        yield Finding(rid, COMPATIBLE, "major", title, f"Кулер на {cooler.get('tdp_rating')} Вт, процессору нужно "
                      f"до {power} Вт.", ids)


# --- Power ---------------------------------------------------------------------------------------

def _cpu_power(cpu: Component) -> int | None:
    """Real peak draw. TDP is a cooling class, so it is not accepted as a substitute, with one
    exception: AMD defines the AM4/AM5 socket power limit as 1.35 x TDP."""
    if cpu.get("max_power") is not None:
        return cpu.get("max_power")
    if cpu.get("tdp") is not None and cpu.get("socket") in ("AM4", "AM5"):
        return math.ceil(cpu.get("tdp") * 1.35)
    return None


def estimate_power(ctx: Context) -> dict | None:
    cpu, gpu = ctx.one("cpu"), ctx.one("gpu")
    if not cpu:
        return None
    cpu_w, gpu_w = _cpu_power(cpu), gpu.get("board_power") if gpu else 0
    if cpu_w is None or gpu_w is None:
        return None
    modules = sum((r.get("modules_count") or 2) * r.quantity for r in ctx.all("ram"))
    parts = {"cpu": cpu_w, "gpu": gpu_w, "motherboard": 50, "ram": modules * 5,
             "storage": 8 * sum(d.quantity for d in ctx.all("ssd")) + 10 * sum(
                 d.quantity for d in ctx.all("hdd")),
             "fans": 3 * (3 + fan_count(ctx))}
    load = sum(parts.values())
    # 25% headroom for ageing and quiet running; GPU spikes of about 1.5x must also fit.
    need = max(load * 1.25, load + gpu_w * 0.5)
    recommended = math.ceil(need / 50) * 50
    vendor = gpu.get("recommended_psu") if gpu else None
    return {"load_w": round(load), "recommended_w": max(recommended, vendor or 0),
            "vendor_recommended_w": vendor, "parts": parts}


@rule
def psu_power(ctx):
    psu, cpu, gpu = ctx.one("psu"), ctx.one("cpu"), ctx.one("gpu")
    if not (psu and cpu):
        return
    rid, title = "psu_wattage", "Мощность блока питания"
    ids = [c.id for c in (psu, cpu, gpu) if c]
    needs = [(psu, "wattage")]
    if _cpu_power(cpu) is None:
        needs.append((cpu, "max_power"))
    if gpu:
        needs.append((gpu, "board_power"))
    if u := unknown(rid, title, "critical", *needs):
        yield u
        return
    p, watts = estimate_power(ctx), psu.get("wattage")
    if watts < p["load_w"] * 1.05:
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Пиковая нагрузка около {p['load_w']} Вт, блок выдаёт "
                      f"{watts} Вт.", ids, f"Нужен блок от {p['recommended_w']} Вт.")
    elif watts < p["recommended_w"]:
        yield Finding(rid, WARNING, "critical", title, f"Нагрузка около {p['load_w']} Вт, рекомендуем от "
                      f"{p['recommended_w']} Вт, выбран {watts} Вт.", ids, "Возьмите блок с запасом.")
    else:
        yield Finding(rid, COMPATIBLE, "critical", title, f"Нагрузка около {p['load_w']} Вт, блок {watts} Вт.", ids)


@rule
def psu_gpu_plugs(ctx):
    psu, gpu = ctx.one("psu"), ctx.one("gpu")
    if not (psu and gpu):
        return
    rid, title, ids = "psu_gpu_connectors", "Питание видеокарты", [psu.id, gpu.id]
    if u := unknown(rid, title, "critical", (gpu, "pcie_8pin"), (gpu, "pcie_16pin"), (psu, "pcie_8pin")):
        yield u
        return
    need8, need16, have8 = gpu.get("pcie_8pin"), gpu.get("pcie_16pin"), psu.get("pcie_8pin")
    if need8 > have8:
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Видеокарте нужно разъёмов 8-pin: {need8}, "
                      f"у блока: {have8}.", ids, "Не используйте переходники с SATA и Molex: выберите другой блок.")
        return
    if need16:
        if u := unknown(rid, title, "critical", (psu, "pcie_16pin")):
            yield u
            return
        if psu.get("pcie_16pin") < need16:
            enough = have8 - need8 >= 2 * need16
            yield Finding(rid, WARNING if enough else INCOMPATIBLE, "critical", title,
                          "У блока нет родного разъёма 16-pin." + (
                              " Понадобится переходник из комплекта видеокарты." if enough else
                              " Свободных 8-pin для переходника тоже не хватает."), ids,
                          "Лучше взять блок ATX 3.x с кабелем 16-pin.")
            return
    yield Finding(rid, COMPATIBLE, "critical", title, "Нужные разъёмы есть." if need8 or need16 else
                  "Дополнительное питание не требуется.", ids)


@rule
def psu_cpu_plugs(ctx):
    psu, mb = ctx.one("psu"), ctx.one("motherboard")
    if not (psu and mb):
        return
    rid, title, ids = "psu_cpu_connectors", "Питание процессора", [psu.id, mb.id]
    if u := unknown(rid, title, "major", (psu, "eps_8pin"), (mb, "eps_8pin")):
        yield u
    elif psu.get("eps_8pin") < 1 <= mb.get("eps_8pin"):
        yield Finding(rid, INCOMPATIBLE, "critical", title, "У блока нет разъёма 8-pin для процессора.", ids,
                      "Выберите другой блок питания.")
    elif psu.get("eps_8pin") < mb.get("eps_8pin"):
        yield Finding(rid, WARNING, "major", title, f"На плате разъёмов 8-pin: {mb.get('eps_8pin')}, у блока: "
                      f"{psu.get('eps_8pin')}.", ids, "Для мощного процессора подключите все разъёмы.")
    else:
        yield Finding(rid, COMPATIBLE, "major", title, "Разъёмов достаточно.", ids)


@rule
def psu_in_case(ctx):
    psu, case = ctx.one("psu"), ctx.one("case")
    if not (psu and case):
        return
    rid, title, ids = "psu_case", "Блок питания в корпусе", [psu.id, case.id]
    if u := unknown(rid, title, "major", (psu, "form_factor"), (case, "psu_form_factors")):
        yield u
    elif psu.get("form_factor") not in case.get("psu_form_factors"):
        yield Finding(rid, INCOMPATIBLE, "critical", title, f"Блок {psu.get('form_factor')}, корпус принимает "
                      f"{', '.join(case.get('psu_form_factors'))}.", ids, "Выберите блок другого формата.")
    else:
        yield Finding(rid, COMPATIBLE, "major", title, f"Формат {psu.get('form_factor')} подходит.", ids)


# --- Storage -------------------------------------------------------------------------------------

@rule
def storage(ctx):
    mb, ssds, hdds = ctx.one("motherboard"), ctx.all("ssd"), ctx.all("hdd")
    if not mb or not (ssds or hdds):
        return
    for d in ssds:
        if u := unknown("storage_interface", "Подключение накопителя", "critical", (d, "form_factor"),
                        (d, "interface")):
            yield u
    known = [d for d in ssds if d.get("form_factor") and d.get("interface")]
    m2 = [d for d in known if d.get("form_factor") == "M.2"]
    sata = [d for d in known if d.get("form_factor") != "M.2" and d.get("interface") == "SATA"] + hdds
    for d in known:
        if d.get("form_factor") != "M.2" and d.get("interface") != "SATA":
            yield Finding("storage_interface", UNKNOWN, "critical", "Подключение накопителя",
                          f"{d.name}: накопителю {d.get('form_factor')} с {d.get('interface')} нужен особый разъём.",
                          [d.id, mb.id], "Уточните, есть ли он на плате.")
    if m2:
        rid, title, ids = "storage_m2", "Слоты M.2", [mb.id, *(d.id for d in m2)]
        count, m2_sata = sum(d.quantity for d in m2), [d for d in m2 if d.get("interface") == "SATA"]
        if u := unknown(rid, title, "critical", (mb, "m2_slots")):
            yield u
        elif count > mb.get("m2_slots"):
            yield Finding(rid, INCOMPATIBLE, "critical", title, f"Накопителей M.2: {count}, слотов: "
                          f"{mb.get('m2_slots')}.", ids, "Уберите накопитель или выберите другую плату.")
        else:
            yield Finding(rid, COMPATIBLE, "critical", title, f"Занято {count} из {mb.get('m2_slots')}.", ids)
        if m2_sata:
            rid, title, ids = "storage_m2_sata", "M.2 с интерфейсом SATA", [mb.id, *(d.id for d in m2_sata)]
            if u := unknown(rid, title, "critical", (mb, "m2_sata_slots")):
                yield u
            elif sum(d.quantity for d in m2_sata) > mb.get("m2_sata_slots"):
                yield Finding(rid, INCOMPATIBLE, "critical", title,
                              "Накопитель работает по SATA, а слоты M.2 на плате только NVMe.", ids,
                              "Выберите M.2 NVMe.")
            else:
                yield Finding(rid, COMPATIBLE, "critical", title, "Слот с поддержкой SATA есть.", ids)
    if sata:
        rid, title, ids = "storage_sata", "Порты SATA", [mb.id, *(d.id for d in sata)]
        count = sum(d.quantity for d in sata)
        if u := unknown(rid, title, "critical", (mb, "sata_ports")):
            yield u
        elif count > mb.get("sata_ports"):
            yield Finding(rid, INCOMPATIBLE, "critical", title, f"Накопителей SATA: {count}, портов: "
                          f"{mb.get('sata_ports')}.", ids, "Уберите накопитель или выберите другую плату.")
        else:
            yield Finding(rid, COMPATIBLE, "critical", title, f"Занято {count} из {mb.get('sata_ports')}.", ids)
        if m2:
            yield Finding("storage_lane_sharing", WARNING, "info", "Общие линии M.2 и SATA",
                          "На части плат занятый слот M.2 отключает некоторые порты SATA.", ids,
                          "Посмотрите таблицу портов в руководстве к плате.")


FAN_WORDS = {1: "один вентилятор", 2: "два вентилятора", 3: "три вентилятора"}


def fan_count(ctx: Context) -> int:
    """Fans come in sets too. A set of unstated size holds at least two."""
    return sum(f.quantity * int(f.get("pack_count") or (2 if "комплект" in f.name.lower() else 1))
               for f in ctx.all("fan"))


def fans_needed(ctx: Context) -> int:
    """A rule of thumb for airflow: one to push the air out, two for a gaming card, three for a hot machine."""
    power = estimate_power(ctx)
    if not power:
        return 2 if ctx.one("gpu") else 1
    return 1 if power["load_w"] < 200 else 2 if power["load_w"] < 400 else 3


@rule
def case_airflow(ctx):
    case = ctx.one("case")
    if not case or not ctx.one("cpu"):
        return
    fans, rid, title = ctx.all("fan"), "case_airflow", "Продувка корпуса"
    added, given, need = fan_count(ctx), case.get("fans_included"), fans_needed(ctx)
    ids, places = [case.id, *(f.id for f in fans)], case.get("fan_slots_120")
    if places is not None and fans and all(f.get("size_mm") == 120 for f in fans) and added > places:
        yield Finding(rid, WARNING, "major", title,
                      f"Вентиляторов 120 мм: {added}, а мест под них в корпусе {places:g}.", ids, "Уберите лишние.")
    elif added + (given or 0) >= need:
        yield Finding(rid, COMPATIBLE, "info", title, f"Вентиляторов хватает: {added + (given or 0):g}.", ids)
    elif given is None:
        # A guess about the box contents must not spoil the verdict, but the person should look.
        yield Finding(rid, UNKNOWN, "info", title, "Магазин не указал, есть ли в корпусе вентиляторы.", ids,
                      f"Этой сборке нужно хотя бы {FAN_WORDS[need]}. Посмотрите на фото корпуса и добавьте, "
                      f"если их нет.")
    else:
        lack = need - added - given
        has = f"В корпусе вентиляторов: {given:g}" if given else "В корпусе нет вентиляторов"
        yield Finding(rid, WARNING, "major", title, f"{has}, этой сборке нужно хотя бы {FAN_WORDS[need]}.", ids,
                      f"Добавьте {FAN_WORDS.get(lack, lack)} 120 мм.")


# --- Entry point ---------------------------------------------------------------------------------

def evaluate(ctx: Context) -> Report:
    findings = [f for r in RULES for f in r(ctx) if f]
    decisive = [f.status for f in findings if f.severity != "info"]
    present = {i.category for i in ctx.items}
    missing = [c for c in REQUIRED_CATEGORIES if c not in present]
    if not present & {"ssd", "hdd"}:
        missing.append("ssd")
    # Nothing checked is not the same as everything fine.
    status = max(decisive, key=RANK.get) if decisive else UNKNOWN
    # Advice comes after everything that shapes the verdict and before what is fine.
    findings.sort(key=lambda f: -(min(RANK[f.status], 0.5) if f.severity == "info" else RANK[f.status]))
    return Report(status, findings, missing, estimate_power(ctx))
