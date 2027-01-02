"""Is it the same thing under two names?

Shops write one product as "Ryzen 5 7500F", "CPU AMD RYZEN 5 7500F (AM5, 6 Cores...)" and "Процессор AMD Ryzen 5
7500F OEM". A name is therefore split into: words that name the model, the colour, the maker's code, and technical
values. The values are compared as specs, the noise is dropped, and the words left must be equal.

Anything that could tell two real products apart keeps them apart: a different word, colour, capacity, speed.
"""
import re
from dataclasses import dataclass, field

from app.catalog.identity import BRANDS, normalize_mpn
from app.recommendation.standing import chip_of

NO_BRAND = "Без бренда"
_COLOURS = {
    "black": r"ч[её]рн\w*|black|bk|blk", "white": r"бел(?:ый|ая|ое|ые)|white|wh|snow",
    "grey": r"сер(?:ый|ая|ое)|gr[ae]y",
    "silver": r"серебр\w*|silver", "red": r"красн\w*|red", "blue": r"син(?:ий|яя|ее)|голуб\w*|blue",
    "green": r"зел[её]н\w*|green", "pink": r"розов\w*|pink", "orange": r"оранж\w*|orange", "beige": r"бежев\w*|beige",
    "yellow": r"ж[её]лт\w*|yellow", "purple": r"фиолет\w*|purple"}
_COLOUR = {k: re.compile(rf"(?<![\w]){'(?:' + v + ')'}(?![\w])") for k, v in _COLOURS.items()}
_UNITS = (r"\b\d+(?:[.,]\d+)?\s*(?:gb|гб|tb|тб|mb|мб|mhz|мгц|ghz|ггц|mt/s|вт|w|mm|мм|rpm|prm|об/мин|krpm|bit|бит|pin|"
          r"gbps|cfm|дб)\b")
_COMMON = set("""oem tray box bulk new новый для с и в на for with the of edition original pulled retail
    в комплекте вентиляторов без usb audio panel""".split())
_NOISE = {
    "gpu": "видеокарта vga card graphics geforce radeon nvidia amd intel pci pcie e hdmi dp dvi gddr",
    "motherboard": "материнская системная плата mb motherboard chipset intel amd matx atx mitx micro m mini itx",
    "ram": "оперативная память модуль памяти udimm dimm sodimm so комплект kit xmp hiksemi heatsink w o lv ddr memory",
    "ssd": "ssd накопитель твердотельный внутренний m 2 5 nvme sata sataiii iii sata3 pcie pci e "
           "gen x4 3d nand tlc qlc "
           "hs накопитель диск up to read write чтение запись",
    "hdd": "hdd hard drive жесткий диск внутренний sata sataiii sataii sata3 sata600 iii ii cache dc",
    "psu": "блок питания power supply unit psu active pfc atx ps certified modular",
    "case": "корпус компьютерный case computer atx matx micro mini itx eatx tower",
    "cooler": "кулер система охлаждения жидкостного водяного процессора cpu cooler water сжо pwm",
    "fan": "вентилятор корпусный корпуса case cooler pwm",
    "monitor": "монитор monitor игровой gaming lcd led ips va tn fast screen экран inch дюйм дюйма дюймов",
    "cpu": ""}
_NOISE = {k: set(v.split()) for k, v in _NOISE.items()}
_CODE = re.compile(r"(?<![\w])(?=(?:[a-z0-9\-/]*\d){3})(?=(?:[a-z0-9\-/]*[a-z]){3})[a-z0-9][a-z0-9\-/]{8,}(?![\w])")
# The same chip is sold with different memory, so an unknown size leaves the question open.
_TWO_SIZES = re.compile(r"RTX (?:5060 TI|4060 TI|3060|3050|3080)|RX (?:9060 XT|7600|580)|GT |GTX 1060|ARC A770")


@dataclass
class Essence:
    category: str
    brand: str
    words: frozenset[str]
    colours: frozenset[str] = frozenset()
    codes: frozenset[str] = frozenset()
    specs: dict = field(default_factory=dict)


def credible_code(raw: str | None) -> str | None:
    """Some shops put the model name into the code field: "RTX 5060 8G VENTUS 2X OC" is not a code."""
    raw = (raw or "").strip(" []")
    return raw if raw and " " not in raw and normalize_mpn(raw) else None


def cpu_model(name: str) -> str | None:
    n = re.sub(r"\s+", " ", name.lower())
    for pattern in (r"ryzen (?:threadripper |[3579] )?(?:pro )?\d{3,4}[a-z0-9]*", r"\bi[3579][ -]?\d{3,5}[a-z]*",
                    r"ultra [3579][ -](?:processor )?\d{3}[a-z]*(?: plus)?", r"athlon (?:pro |gold |silver )?\w+",
                    r"(?:pentium|celeron)(?: gold| silver)? ?[a-z]?-?\d{3,4}[a-z]*",
                    r"xeon [\w -]+?\d{3,4}\w*(?: v\d)?"):
        if m := re.search(pattern, n):
            return re.sub(r"[ \-]|processor", "", m[0])
    return None


def essence(category: str, brand: str, name: str, specs: dict, mpn: str | None = None) -> Essence | None:
    """None: too little to say what it is, so it is never "the same" as anything."""
    if not brand or brand == NO_BRAND or category not in _NOISE:
        return None
    if category == "cpu":
        model = cpu_model(name)
        return Essence(category, brand.lower(), frozenset([model]), specs=specs) if model else None
    t = f" {name.lower().replace('ё', 'е').replace(chr(0xa0), ' ')} "
    code = credible_code(mpn)
    codes = {normalize_mpn(code)} if code else set()
    if mpn:
        t = t.replace(mpn.lower().strip(" []"), " ")
    t = re.sub(r"\[[^\]]*\]?", " ", t)
    t = re.sub(r"80\s?(?:\+|plus)\s?(?:white|bronze|silver|gold|platinum|titanium|standard|бронза|золото)?", " ", t)
    # Colours are read from the whole line, before the tail with characteristics is dropped.
    colours = {c for c, pattern in _COLOUR.items() if pattern.search(t)}
    for pattern in _COLOUR.values():
        t = pattern.sub(" ", t)
    if category in ("ram", "ssd", "hdd"):
        t = t.replace("hs-ssd-", " ")
        for m in _CODE.findall(t):
            codes.add(normalize_mpn(m) or m)
        t = _CODE.sub(" ", t)
        t = re.sub(r"\((?![a-z]{1,3}\))[^)]*\)?", " ", t)  # "Wave (S)" and "Wave (P)" are two drives
    else:
        t = re.sub(r"(?<=[a-z0-9])\s?\+(?=[\s,(\[]|$)", " plus ", t)
        t = re.sub(r"\((?:(?=[^)]*[,/:\d]).*|[^)]{16,}\)?)", " ", t)
        t = re.split(r",(?!\d)|(?<!\d),", t)[0]
    for alias in sorted([*BRANDS.get(brand, []), brand.lower()], key=len, reverse=True):
        t = re.sub(rf"(?<![\w]){re.escape(alias)}(?![\w])", " ", t)
    if brand == "DeepCool":
        t = t.replace("gamerstorm", " ")
    if brand == "Zotac" and category == "gpu":
        t = t.replace("gaming", " ")
    t = re.sub(r"wi-?fi\s?(\d)?\s?(e)?\b", lambda m: f" wifi{m[1] or ''}{m[2] or ''} ", t)
    if category == "gpu":
        chip = chip_of(name, specs)
        t = re.sub(re.escape(chip.lower()).replace(r"\ ", r"\s?"), " ", t)
        t = re.sub(r"\b\d{1,2}\s?g(?:b|d\d)?\b|pci-?e?\s*\d\.\d|\bgddr\w+|\b\d\s?x?\s?(?:fan|dp|hdmi)\b", " ", t)
        specs = {**specs, "gpu_chip": chip}
    if category == "motherboard":
        t = re.sub(r"\b(?:ddr|d)[345]\b|\blga\s?\d+|\bam[45]\b|m-?atx|e-?atx|mini-?itx", " ", t)
    if category == "ram":
        t = re.sub(r"\bddr\d\w?\b|\bpc\d?-?\s?\d{4,5}\b|\bcl\s?\d+(?:-\d+)*|\b\d\s?[xх×*]\s?\d+\s?(?:gb|гб)?|\b288\b|"
                   r"\b\d+\s?(?:gb|гб)\s?[xх×*]\s?\d\b|\b\d[.,]\d+\s?v\b", " ", t)
    if category in ("ssd", "hdd"):
        t = re.sub(r"\b22\d\d\b|\bm\.2\b|\b[23][.,]5\b|\bgen\s?\d(?:x\d)?|\b\d\s?x\s?\d\b|sata\w*(?:/sata\w*)*", " ", t)
        t = t.replace("ultra star", "ultrastar")
    if category in ("cooler", "fan"):
        t = re.sub(r"\blga[\s\d/x]+|\bam[45]\b", " ", t)
    if category == "monitor":
        t = re.sub(r"\b\d{2}(?:[.,]\d+)?\s*(?:\"|″|”|''|-?\s?inch|дюйм\w*)|\b\d{4}\s?[xх×*]\s?\d{3,4}\b|"
                   r"\b\d{2,3}\s?(?:hz|гц)|\b\d{4}p\b", " ", t)
    t = re.sub(_UNITS, " ", t)
    if category in ("fan", "psu"):  # "AX 140 PWM 140 мм", "BXM 850W" and "BXM 850"
        for key in ("size_mm", "wattage"):
            if specs.get(key):
                t = re.sub(rf"\b{specs[key]:g}\b" if isinstance(specs[key], (int, float)) else r"$^", " ", t)
    drop = _COMMON | _NOISE[category]
    words = frozenset(w for w in re.findall(r"[a-zа-я0-9]+", t) if w not in drop)
    return Essence(category, brand.lower(), words, frozenset(colours), frozenset(c for c in codes if c), specs)


_MUST_MATCH = {  # stated by both and equal, otherwise it stays an open question
    "gpu": ("gpu_chip",), "ram": ("memory_type", "capacity_gb", "modules_count", "speed_mhz"), "ssd": ("capacity_gb",),
    "hdd": ("capacity_gb",)}
_MAY_NOT_DIFFER = {
    "cpu": ("socket", "packaging"), "gpu": ("vram_gb",), "motherboard": ("socket", "chipset", "memory_type"),
    "ram": ("latency", "module_format"), "ssd": ("interface",), "hdd": ("rpm",), "psu": ("wattage",),
    "cooler": ("cooler_type", "radiator_size"), "fan": ("size_mm",), "monitor": ("resolution", "refresh_rate")}


def _plain(value) -> str:
    """'BOX (без кулера)' and 'BOX' are one packaging."""
    return re.sub(r"\s*\(.*", "", str(value)).strip().lower()


def _colours_agree(a: Essence, b: Essence) -> bool:
    if a.category == "gpu":  # cards are rarely labelled unless they are white
        return ("white" in a.colours) == ("white" in b.colours)
    if a.colours and b.colours:
        return bool(a.colours & b.colours)
    return (a.colours or b.colours or {"black"}) >= {"black"}  # no colour named usually means black


def same(a: Essence | None, b: Essence | None) -> bool:
    if not a or not b or (a.category, a.brand) != (b.category, b.brand) or a.words != b.words:
        return False
    if not _colours_agree(a, b):
        return False
    must, may = _MUST_MATCH.get(a.category, ()), _MAY_NOT_DIFFER.get(a.category, ())
    if a.category == "ram" and a.specs.get("modules_count") is b.specs.get("modules_count") is None:
        must = tuple(k for k in must if k != "modules_count")  # neither shop says, nothing to disagree about
    if any(a.specs.get(k) is None or b.specs.get(k) is None or _plain(a.specs[k]) != _plain(b.specs[k]) for k in must):
        return False
    if any(a.specs.get(k) is not None and b.specs.get(k) is not None and _plain(a.specs[k]) != _plain(b.specs[k])
           for k in may):
        return False
    if a.category == "gpu" and _TWO_SIZES.match(a.specs["gpu_chip"]) and not (
            a.specs.get("vram_gb") and b.specs.get("vram_gb")):
        return False
    if a.category == "motherboard" and "LGA1700" in (a.specs.get("socket"), b.specs.get("socket")) and not (
            a.specs.get("memory_type") and b.specs.get("memory_type")):
        return False  # these boards come in twin DDR4 and DDR5 versions
    if a.category == "monitor":  # one series comes in several sizes: "Redmi Monitor" 24 and 27; 23.8 is sold as 24
        sizes = [e.specs.get("diagonal") for e in (a, b)]
        return bool(a.words) and None not in sizes and abs(float(sizes[0]) - float(sizes[1])) <= 0.5
    if a.category in ("ram", "ssd", "hdd"):
        # Here the code tells versions apart: timings, cache, series.
        if a.codes and b.codes:
            return bool(a.codes & b.codes)
        if a.codes or b.codes:
            return bool(a.words) and a.category != "hdd"
        return bool(a.words) or a.category == "ram"
    return bool(a.words) or a.category == "cpu"


# --- one readable name ---

_LEAD = re.compile(r"^(?:(?:cpu|mb|vga card|vga|case|power supply|power unit|ssd|hdd|корпус|компьютерный корпус|"
                   r"блок питания|процессор|материнская плата|видеокарта|кулер(?: для процессора|"
                   r" для корпуса)?|оперативная память|"
                   r"твердотельный накопитель|накопитель|ж[её]сткий диск|для пк|lga\s?\d+(?:v2)?|am[45]|"
                   r"cooler for (?:psu|case)(?:/case)?|для корпуса)\s+)+", re.I)


_RU_COLOUR = {"ч[её]рн": "чёрный", "бел": "белый", "сер": "серый", "красн": "красный",
              "син": "синий", "розов": "розовый",
              "бежев": "бежевый", "зел[её]н": "зелёный", "оранжев": "оранжевый", "серебрист": "серебристый"}
_RU_COLOUR_WORD = re.compile(rf",?\s+({'|'.join(_RU_COLOUR)})(?:ый|ий|ой|ая|яя|ое)(?![\w])", re.I)


def _colour_last(name: str) -> str:
    """'Delta RGB чёрный DDR5 32 ГБ' -> 'Delta RGB DDR5 32 ГБ, чёрный'."""
    found = _RU_COLOUR_WORD.findall(name)
    if len(found) != 1:
        return name
    colour = next(v for k, v in _RU_COLOUR.items() if re.fullmatch(k, found[0], re.I))
    return f"{_RU_COLOUR_WORD.sub('', name).strip(' ,')}, {colour}"


def _size(gb) -> str:
    return f"{gb / 1000:g} ТБ" if gb >= 1000 and gb % 1000 == 0 else f"{gb:g} ГБ"


def display_model(category: str | None, model: str, specs: dict) -> str:
    """Drop the characteristics some shops glue to the name. A tidy name comes back unchanged."""
    out = _LEAD.sub("", re.sub(r"\s+", " ", model)).strip()
    if category == "monitor":
        inches = r"\d{2}(?:[.,]\d+)?\s*(?:\"|″|”|'')"
        out = re.sub(rf"^(?:{inches}\s*)?(?:игровой\s+)?монитор\s+(?:lcd\s+)?(?:{inches}\s*)?", "", out, flags=re.I)
    if category == "cpu":
        out = re.sub(r"\s*/?\s*\d[.,]\d+(?:\s?[-–]\s?\d[.,]\d+)?\s?GHz.*$", "", out, flags=re.I)
    tail = re.search(r"\s*[,(](?=[^)]*\d).*", out)
    if category not in ("ram", "ssd", "hdd", "peripheral", "monitor", None) and tail and tail.start() >= 4:
        colour = re.search(r",\s*((?:ч[её]рн|бел|сер|красн|син|розов|бежев|зел[её]н|оранж)\w+)\s*$", out)
        out = out[:tail.start()] + (f", {colour[1]}" if colour else "")
    if category == "gpu" and (chip := specs.get("gpu_chip")):
        spelled = re.escape(chip).replace(r"\ ", r"\s?")
        if len(re.findall(spelled, out, re.I)) > 1:  # "RTX 5080 GAMING GeForce RTX 5080 AMP"
            out = re.sub(rf"^{spelled}\s+(?:GAMING\s+)?", "", out, flags=re.I)
        out = re.sub(r"\s+(?:GDDR\w+|PCI-?E \d\.\d|\d+bit)\b.*$", "", out, flags=re.I)
    if category in ("ram", "ssd", "hdd") and specs.get("capacity_gb") and re.search(
            r"PC\d?-?\d{4,5}|\d-?Pin|HS-|\d(?:GB|TB)\b|rpm|Read|накопитель|Cache|\d{4} (?:ГБ|GB)|UDIMM|,", out, re.I):
        words = re.sub(r"\((?![A-Za-z]{1,3}\))[^)]*\)?|\[[^\]]*\]?", " ", out)
        words = re.sub(r"\bHS-?\s?(?:SSD)?-|\b\d[.,]\d+\s?V\b|\bCL\s?\d+(?:-\d+)*\b|\b\d+-?Pin\b|"
                       r"\b(?:Desktop|PMIC|Non-ECC)\b|\bПоддержка\b.*?\bPlatforms\b|"
                       r"\bwith\b[^,]*|\bMade in \w+", " ", words, flags=re.I)
        words = re.split(r"\bRead\b|\bчтение\b", words)[0]
        words = re.sub(r"\b[23][.,]5(?:\"+|\b)", " ", words).replace(",", " ")
        words = re.sub(r"\bPC\d?-?\s?\d{4,5}\b|\b\d+(?:[.,]\d+)?\s?(?:GB|TB|ГБ|ТБ|MB|MHz|МГц|rpm|prm|Pin)\b|"
                       r"\b(?:UDIMM|DIMM|накопитель|NVMe|SATA\w*|PCI-?E|SSD|HDD|Cache|BULK)\b|"
                       r"\bM\.?2\b|\b22\d\d\b|\bGen\s?\d(?:x\d)?|"
                       r"\b[23][.,]5(?:\"+|\b)|\bDDR\d\b|/", " ", words, flags=re.I)
        words = re.sub(r"\s+", " ", words).strip(" -,")
        size = _size(specs["capacity_gb"])
        if category == "ram" and specs.get("memory_type"):
            kit, n = "", specs.get("modules_count")
            if n and n > 1:
                kit = f" ({n:g}x{specs['capacity_gb'] / n:g})"
            speed = f" {specs['speed_mhz']:g} МГц" if specs.get("speed_mhz") else ""
            out = f"{words} {specs['memory_type']} {size}{kit}{speed}".strip()
        else:
            out = f"{words} {size}".strip()
    out = out.strip(" ,-")
    return _colour_last(out) if out else model
