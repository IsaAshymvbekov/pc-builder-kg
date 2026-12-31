"""Turning messy store text into comparable identity keys."""
import re

BRANDS = {
    "AMD": ["amd"], "Intel": ["intel"], "NVIDIA": ["nvidia"], "ASUS": ["asus"], "MSI": ["msi"],
    "Gigabyte": ["gigabyte", "aorus"], "ASRock": ["asrock"], "Palit": ["palit"], "Zotac": ["zotac"],
    "Sapphire": ["sapphire"], "PowerColor": ["powercolor"], "XFX": ["xfx"], "Inno3D": ["inno3d"],
    "Gainward": ["gainward"], "Colorful": ["colorful"], "Biostar": ["biostar"],
    "Kingston": ["kingston", "hyperx"], "G.Skill": ["g.skill", "gskill", "g-skill"],
    "Corsair": ["corsair"], "Crucial": ["crucial"], "ADATA": ["adata", "xpg"],
    "TeamGroup": ["teamgroup", "team group", "t-force"], "Patriot": ["patriot"], "Netac": ["netac"],
    "Samsung": ["samsung"], "WD": ["western digital", "wd"], "Seagate": ["seagate"], "Toshiba": ["toshiba"],
    "Apacer": ["apacer"], "be quiet!": ["be quiet!", "be quiet", "bequiet"], "Seasonic": ["seasonic"],
    "DeepCool": ["deepcool", "deep cool"], "Cooler Master": ["cooler master", "coolermaster"],
    "Thermaltake": ["thermaltake"], "Chieftec": ["chieftec"], "AeroCool": ["aerocool"],
    "Zalman": ["zalman"], "Arctic": ["arctic"], "Noctua": ["noctua"], "NZXT": ["nzxt"],
    "Fractal Design": ["fractal design", "fractal"], "Lian Li": ["lian li", "lian-li"],
    "ID-Cooling": ["id-cooling", "id cooling"], "Thermalright": ["thermalright"], "FSP": ["fsp"],
    "Montech": ["montech"], "GameMax": ["gamemax"], "1stPlayer": ["1stplayer"], "PCCooler": ["pccooler", "pc cooler"],
    "Hikvision": ["hikvision", "hiksemi"], "Sigma": ["sigma"], "Aeromax": ["aeromax"], "KFA2": ["kfa2"],
    "Galax": ["galax"], "Maxsun": ["maxsun"], "Ardor Gaming": ["ardor gaming", "ardor"], "DEXP": ["dexp"],
    "Lexar": ["lexar"], "KIOXIA": ["kioxia"], "Jungle Leopard": ["jungle leopard"], "Xilence": ["xilence"],
    "Delux": ["delux"], "Zeppelin": ["zeppelin"], "Puskill": ["puskill"], "Jump": ["jump"], "PNY": ["pny"],
    "SOYO": ["soyo"], "TwinMOS": ["twinmos"], "AGI": ["agi"], "V-Color": ["v-color"], "KingSpec": ["kingspec"],
    "SK Hynix": ["sk hynix", "hynix"], "Micron": ["micron"], "Union Memory": ["union memory"], "Phison": ["phison"],
    "SCY": ["scy"], "BIWIN": ["biwin"], "Acer": ["acer"], "Abacus": ["abacus"], "AirDisk": ["airdisk"],
    "HP": ["hp", "hpe"], "Dell": ["dell"], "Synology": ["synology"], "HuntKey": ["huntkey"],
    "Darkflash": ["darkflash"], "XG": ["xg", "x-game"], "ZTO": ["zto"], "Winstar": ["winstar"],
    "Snowman": ["snowman"], "Ocypus": ["ocypus"], "Indilinx": ["indilinx"], "Cougar": ["cougar"], "AOC": ["aoc"],
    "GiNZZU": ["ginzzu"], "Addlink": ["addlink"],
}
# How some shops fill the "brand" field. Not used to search or shorten names: FURY and XPG belong there.
_FIELD = {"gamerstorm (deepcool)": "DeepCool", "gamerstorm": "DeepCool", "xpg (adata)": "ADATA",
          "kingston fury": "Kingston"}
_LINES = {"xpg", "aorus", "hyperx"}  # product lines that point to the maker but stay in the name
_ALIASES = sorted(((a, b) for b, al in BRANDS.items() for a in al), key=lambda x: -len(x[0]))

_KIND = (
    r"видеокарта|процессор|материнская плата|системная плата|оперативная память|модуль памяти|"
    r"блок питания|корпус|кулер|накопитель|твердотельный|жесткий диск|жёсткий диск|вентилятор|"
    r"система охлаждения|для процессора|для пк|graphics card|video card|vga card|processor|motherboard|"
    r"система жидкостного охлаждения|cpu water cooler|cpu cooler|ssd диск")
_KIND_RE = re.compile(rf"\b({_KIND})\b", re.I)
_NOISE = re.compile(rf"\b({_KIND}|geforce|radeon|nvidia|новый|new|"
                    r"alder lake|raptor lake|comet lake|rocket lake|arrow lake)\b", re.I)
_OEM = re.compile(r"\b(oem|tray)\b", re.I)
# Tokens that make two near-identical names different products.
_VARIANT = {"ti", "super", "xt", "xtx", "gre", "oc", "box", "oem", "wifi", "ax", "d4", "d5", "ddr4", "ddr5",
            "white", "black", "pro", "max", "plus", "elite", "gaming", "rgb", "argb", "v2", "v3", "ii", "iii"}


def canonical_brand(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    low = raw.strip().lower()
    if low in _FIELD:
        return _FIELD[low]
    for alias, brand in _ALIASES:
        if low == alias:
            return brand
    return raw.strip()[:80]


def detect_brand(title: str) -> str | None:
    """First known brand in the title. Board partner beats the chip vendor (MSI ... AMD Radeon)."""
    low = f" {title.lower()} "
    hits = []
    for alias, brand in _ALIASES:
        m = re.search(rf"(?<![\w]){re.escape(alias)}(?![\w])", low)
        if m:
            hits.append((brand in ("AMD", "Intel", "NVIDIA"), m.start(), brand))
    return min(hits)[2] if hits else None


def strip_brand(text: str, brand: str) -> str:
    """'Процессор AMD Ryzen 5 7600' -> 'Ryzen 5 7600'"""
    for alias in sorted([*BRANDS.get(brand, []), brand.lower()], key=len, reverse=True):
        if alias not in _LINES:
            text = re.sub(rf"(?<![\w]){re.escape(alias)}(?![\w])", " ", text, count=1, flags=re.I)
    return re.sub(r"\s+", " ", _KIND_RE.sub(" ", text)).strip(" ,-–—")


def tokens(text: str) -> list[str]:
    s = _OEM.sub("oem", _NOISE.sub(" ", text.lower().replace("ё", "е")))
    s = re.sub(r"wi-?fi", "wifi", s)
    s = re.sub(r"(\d+)\s*(gb|гб|g)\b", r"\1gb", s)
    s = re.sub(r"(\d+)\s*(tb|тб)\b", r"\1tb", s)
    return re.findall(r"[a-zа-я0-9]+", s)


def model_key(model: str) -> str:
    return "".join(tokens(model))[:240]


def normalized_name(brand: str, model: str) -> str:
    return " ".join([brand.lower(), *tokens(model)])[:320]


def normalize_mpn(raw: str | None) -> str | None:
    s = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    return s[:80] if len(s) >= 5 else None


def normalize_gtin(raw: str | None) -> str | None:
    """Digits with a valid GS1 check digit, or None. Stores often put their own codes here."""
    d = re.sub(r"\D", "", raw or "")
    if len(d) not in (8, 12, 13, 14) or not int(d):
        return None
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(d[:-1])))
    return d.zfill(14) if (10 - total % 10) % 10 == int(d[-1]) else None


def variant_conflicts(a: str, b: str) -> set[str]:
    """Meaningful tokens present in only one of two names: any number, or a known suffix."""
    ta, tb = set(tokens(a)), set(tokens(b))
    return {t for t in ta ^ tb if t in _VARIANT or any(c.isdigit() for c in t)}


def cpu_series(model: str) -> str | None:
    m = model.lower()
    if x := re.search(r"ultra\s*[3579]\s*(?:processor\s*)?(\d)\d{2}", m):
        return f"Core Ultra {x[1]}00" + (" Plus" if re.search(r"\d{3}[a-z]*\s*plus", m) else "")
    if x := re.search(r"\bi[3579][\s-]*(\d{4,5})", m):
        return f"Core {x[1][:-3]}"
    if x := re.search(r"ryzen\s*(?:[3579]|tr\w*)?\s*(?:pro\s*)?(\d)\d{3}(ge?\b)?", m):
        old_apu = "G" if x[2] and x[1] in "23" else ""  # 3400G is not a relative of 3600
        return None if "threadripper" in m else f"Ryzen {x[1]}000{old_apu}"
    return None


_TRANSLIT = dict(zip("абвгдеёзийклмнопрстуфыэ", "abvgdeezijklmnoprstufye", strict=True)) | {
    "ж": "zh", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ь": "", "ю": "yu", "я": "ya"}


def slugify(text: str) -> str:
    s = "".join(_TRANSLIT.get(c, c) for c in text.lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:240] or "item"
