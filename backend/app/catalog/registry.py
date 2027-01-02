"""Single source of truth for categories and technical specifications.

Validation, import, facets, the admin form and compatibility rules all read this file, so a new
characteristic is added once.
"""
import re
from dataclasses import dataclass

CATEGORIES: dict[str, str] = {
    "cpu": "Процессоры", "gpu": "Видеокарты", "motherboard": "Материнские платы",
    "ram": "Оперативная память", "ssd": "SSD", "hdd": "Жёсткие диски", "psu": "Блоки питания",
    "case": "Корпуса", "cooler": "Охлаждение процессора", "fan": "Вентиляторы",
    "monitor": "Мониторы", "peripheral": "Периферия",
}
BUILD_CATEGORIES = ("cpu", "motherboard", "ram", "gpu", "ssd", "hdd", "psu", "case", "cooler", "fan", "monitor")
REQUIRED_CATEGORIES = ("cpu", "motherboard", "ram", "psu", "case")
MULTIPLE_CATEGORIES = ("ram", "ssd", "hdd", "fan", "monitor")  # several different products allowed


@dataclass(frozen=True)
class Spec:
    key: str
    kind: str  # num | text | bool | list
    label: str
    unit: str = ""
    filterable: bool = False
    critical: bool = False  # needed by compatibility rules


def _s(key, kind, label, unit="", f=False, c=False):
    return Spec(key, kind, label, unit, f, c)


SPECS: dict[str, tuple[Spec, ...]] = {
    "cpu": (
        _s("socket", "text", "Сокет", f=True, c=True),
        _s("series", "text", "Поколение", f=True, c=True),
        _s("cores", "num", "Ядра", f=True),
        _s("threads", "num", "Потоки"),
        _s("base_clock", "num", "Базовая частота", "ГГц"),
        _s("boost_clock", "num", "Частота Boost", "ГГц"),
        _s("tdp", "num", "TDP", "Вт", c=True),
        _s("max_power", "num", "Макс. потребление (PPT/MTP)", "Вт", c=True),
        _s("integrated_graphics", "bool", "Встроенная графика", f=True, c=True),
        _s("memory_types", "list", "Поддержка памяти", c=True),
        _s("boxed_cooler", "bool", "Кулер в комплекте", f=True, c=True),
        _s("packaging", "text", "Комплектация", f=True),
    ),
    "gpu": (
        _s("gpu_chip", "text", "Графический чип", f=True),
        _s("gpu_vendor", "text", "Производитель чипа", f=True),
        _s("vram_gb", "num", "Видеопамять", "ГБ", f=True),
        _s("memory_type", "text", "Тип памяти", f=True),
        _s("length_mm", "num", "Длина", "мм", f=True, c=True),
        _s("thickness_mm", "num", "Толщина", "мм", c=True),
        _s("board_power", "num", "Потребление платы", "Вт", c=True),
        _s("recommended_psu", "num", "Рекомендуемый БП", "Вт", c=True),
        _s("pcie_8pin", "num", "Разъёмы 6/8-pin", "шт.", c=True),
        _s("pcie_16pin", "num", "Разъёмы 16-pin", "шт.", c=True),
    ),
    "motherboard": (
        _s("socket", "text", "Сокет", f=True, c=True),
        _s("chipset", "text", "Чипсет", f=True, c=True),
        _s("form_factor", "text", "Форм-фактор", f=True, c=True),
        _s("memory_type", "text", "Тип памяти", f=True, c=True),
        _s("memory_slots", "num", "Слоты памяти", "шт.", f=True, c=True),
        _s("max_memory_gb", "num", "Макс. память", "ГБ", c=True),
        _s("max_memory_speed", "num", "Макс. частота памяти", "МТ/с", c=True),
        _s("m2_slots", "num", "Слоты M.2", "шт.", f=True, c=True),
        _s("m2_sata_slots", "num", "Из них с M.2 SATA", "шт.", c=True),
        _s("sata_ports", "num", "Порты SATA", "шт.", c=True),
        _s("eps_8pin", "num", "Питание CPU 8-pin", "шт.", c=True),
        _s("bios_flashback", "bool", "Прошивка BIOS без процессора", f=True),
        _s("bios_version", "text", "Версия BIOS"),
    ),
    "ram": (
        _s("memory_type", "text", "Тип памяти", f=True, c=True),
        _s("module_format", "text", "Формат", c=True),
        _s("capacity_gb", "num", "Объём комплекта", "ГБ", f=True, c=True),
        _s("modules_count", "num", "Модулей в комплекте", "шт.", f=True, c=True),
        _s("speed_mhz", "num", "Частота", "МТ/с", f=True, c=True),
        _s("latency", "num", "CAS Latency"),
    ),
    "ssd": (
        _s("form_factor", "text", "Форм-фактор", f=True, c=True),
        _s("interface", "text", "Интерфейс", f=True, c=True),
        _s("capacity_gb", "num", "Объём", "ГБ", f=True),
        _s("read_speed", "num", "Чтение", "МБ/с"),
        _s("write_speed", "num", "Запись", "МБ/с"),
    ),
    "hdd": (
        _s("form_factor", "text", "Форм-фактор", f=True),
        _s("interface", "text", "Интерфейс", c=True),
        _s("capacity_gb", "num", "Объём", "ГБ", f=True),
        _s("rpm", "num", "Скорость вращения", "об/мин", f=True),
    ),
    "psu": (
        _s("wattage", "num", "Мощность", "Вт", f=True, c=True),
        _s("efficiency_rating", "text", "Сертификат", f=True),
        _s("form_factor", "text", "Форм-фактор", f=True, c=True),
        _s("modularity", "text", "Модульность", f=True),
        _s("eps_8pin", "num", "Питание CPU 8-pin (4+4)", "шт.", c=True),
        _s("pcie_8pin", "num", "PCIe 8-pin (6+2)", "шт.", c=True),
        _s("pcie_16pin", "num", "PCIe 16-pin", "шт.", c=True),
    ),
    "case": (
        _s("motherboard_form_factors", "list", "Форматы плат", f=True, c=True),
        _s("psu_form_factors", "list", "Форматы БП", c=True),
        _s("max_gpu_length_mm", "num", "Макс. длина видеокарты", "мм", f=True, c=True),
        _s("max_gpu_thickness_mm", "num", "Макс. толщина видеокарты", "мм", c=True),
        _s("max_cooler_height_mm", "num", "Макс. высота кулера", "мм", f=True, c=True),
        _s("supported_radiators", "list", "Радиаторы СЖО", c=True),
        _s("fans_included", "num", "Вентиляторов в комплекте", "шт.", f=True),
        _s("fan_slots_120", "num", "Мест под 120 мм", "шт."),
    ),
    "cooler": (
        _s("cooler_type", "text", "Тип", f=True, c=True),
        _s("supported_sockets", "list", "Сокеты", f=True, c=True),
        _s("height_mm", "num", "Высота", "мм", f=True, c=True),
        _s("radiator_size", "text", "Радиатор", f=True, c=True),
        _s("tdp_rating", "num", "Рассеиваемая мощность", "Вт", c=True),
    ),
    "fan": (_s("size_mm", "num", "Размер", "мм", f=True), _s("connector", "text", "Разъём", f=True),
            _s("pack_count", "num", "Штук в наборе", "шт.")),
    "monitor": (_s("diagonal", "num", "Диагональ", "″", f=True), _s("resolution", "text", "Разрешение", f=True),
                _s("refresh_rate", "num", "Частота", "Гц", f=True), _s("panel", "text", "Матрица", f=True)),
    "peripheral": (_s("type", "text", "Тип", f=True),),
}
SPEC_INDEX = {cat: {s.key: s for s in specs} for cat, specs in SPECS.items()}

_FORM = {"ATX": "ATX", "MICROATX": "Micro-ATX", "MATX": "Micro-ATX", "UATX": "Micro-ATX",
         "MINIITX": "Mini-ITX", "MITX": "Mini-ITX", "ITX": "Mini-ITX", "EATX": "E-ATX",
         "SFX": "SFX", "SFXL": "SFX-L", "TFX": "TFX"}
_TRUE = {"да", "есть", "yes", "true", "1", "+"}
_FALSE = {"нет", "no", "false", "0", "-", "отсутствует"}


def _canon_text(key: str, raw: str) -> str:
    s = re.sub(r"\s+", " ", raw).strip()
    compact = re.sub(r"[\s\-_]", "", s).upper()
    if key == "socket":
        c = re.sub(r"^(SOCKET|СОКЕТ|INTEL|AMD)+", "", compact)
        if re.fullmatch(r"\d{4}(V2)?", c):
            c = "LGA" + c
        return re.sub(r"\(.*", "", c).removesuffix("V2")
    if key == "chipset" and (m := re.search(r"\b([ABHQWXZ]\d{2,3}E?)A?\b", s.upper())):
        return m[1]
    if key == "form_factor":
        if compact in _FORM:
            return _FORM[compact]
        if compact.startswith("M.2") or compact == "M2":
            return "M.2"
        if compact.startswith("2.5") or compact.startswith("2,5"):
            return "2.5"
        if compact.startswith("3.5") or compact.startswith("3,5"):
            return "3.5"
    if key == "memory_type" and (m := re.search(r"G?DDR\dX?", compact)):
        return m[0]
    if key == "module_format":
        return "SO-DIMM" if "SO" in compact else "DIMM"
    if key == "interface":
        if "NVME" in compact or "PCI" in compact:
            return "NVMe"
        if "SATA" in compact:
            return "SATA"
    if key == "cooler_type":
        return "liquid" if re.search(r"СЖО|ЖИДК|ВОДЯН|LIQUID|AIO", compact) else "air"
    if key == "resolution" and (m := re.search(r"(\d{3,4})\s*[xх×*]\s*(\d{3,4})", s, re.I)):
        return f"{m[1]}×{m[2]}"
    if key == "panel" and (m := re.search(r"OLED|IPS|VA|TN", compact)):  # "Fast IPS", "QD-OLED"
        return m[0]
    if key == "radiator_size" and (m := re.search(r"\d{3}", compact)):
        return m[0]
    return s


_LIST_ITEM = {"memory_types": "memory_type", "supported_sockets": "socket",
              "motherboard_form_factors": "form_factor", "psu_form_factors": "form_factor",
              "supported_radiators": "radiator_size"}


def normalize_value(spec: Spec, raw):
    """Return a canonical value, or raise ValueError. Never guesses."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ValueError(f"{spec.label}: пустое значение")
    if spec.kind == "num":
        if isinstance(raw, bool):
            raise ValueError(f"{spec.label}: ожидается число")
        m = re.search(r"\d+(?:[.,]\d+)?", re.sub(r"(?<=\d)\s(?=\d{3}\b)", "", str(raw)))
        if not m:
            raise ValueError(f"{spec.label}: «{raw}» не число")
        n = float(m[0].replace(",", "."))
        if spec.key == "capacity_gb" and re.search(r"\d\s*(тб|tb)", str(raw), re.I):
            n *= 1000
        return int(n) if n.is_integer() else n
    if spec.kind == "bool":
        if isinstance(raw, bool):
            return raw
        s = str(raw).strip().lower()
        if s in _TRUE:
            return True
        if s in _FALSE:
            return False
        raise ValueError(f"{spec.label}: «{raw}» — ожидается да/нет")
    if spec.kind == "list":
        parts = raw if isinstance(raw, list) else re.split(r"[,;/|]", str(raw))
        key = _LIST_ITEM.get(spec.key, spec.key)
        values = sorted({_canon_text(key, str(p)) for p in parts if str(p).strip()})
        if not values:
            raise ValueError(f"{spec.label}: пустой список")
        return values
    return _canon_text(spec.key, str(raw))[:200]
