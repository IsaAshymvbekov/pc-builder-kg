"""What a visitor should see first: strong current parts, not the cheapest leftovers.

`standing()` orders products inside one category. The numbers are ordering keys only and are never shown.
None means "we cannot tell": such products follow the known ones.
"""
import re

from app.recommendation.performance import cpu_index, gpu_index

# Old cards that shops still sell. Good enough to order a list, not good enough to recommend.
_OLD_GPU = {
    "GT 210": 1, "GT 610": 1, "GT 710": 2, "GT 720": 2, "GT 730": 3, "GT 740": 5, "GT 1030": 10, "GTX 750": 12,
    "GTX 750 TI": 15, "GTX 960": 25, "GTX 970": 38, "GTX 1050": 21, "GTX 1050 TI": 27, "GTX 1060": 43,
    "GTX 1070": 58, "GTX 1080": 72, "GTX 1080 TI": 92, "GTX 1630": 20, "RTX 2070 SUPER": 92, "RTX 2080": 98,
    "RTX 2080 SUPER": 103, "RTX 2080 TI": 118, "RTX 3080 TI": 178, "RTX 3090 TI": 195, "R5 230": 1, "R7 240": 3,
    "R7 350": 9, "RX 550": 13, "RX 560": 21, "RX 570": 42, "RX 580": 48, "RX 590": 53, "RX 5500 XT": 55,
    "RX 5600 XT": 80, "RX 5700": 86, "RX 5700 XT": 96, "RX 6700": 112, "RX 6900 XT": 190, "RX 6950 XT": 202,
    "ARC A310": 25, "ARC A380": 38,
}
# Order in a mixed list such as search results.
MIX = ("gpu", "cpu", "motherboard", "ram", "ssd", "psu", "cooler", "case", "monitor", "fan", "hdd", "peripheral")
STANDING_KEYS = ("gpu_chip", "vram_gb", "socket", "chipset", "m2_slots", "memory_type", "module_format", "capacity_gb",
                 "speed_mhz", "interface", "read_speed", "efficiency_rating", "wattage", "tdp_rating", "refresh_rate")
_CHIP = re.compile(r"\b(RTX|GTX|GT|RX|R[57]|ARC)\s?([AB]?\d{3,4})\s?(TI\s?SUPER|TI|SUPER|XTX|XT|GRE)?\b", re.I)
_SOCKET = {"AM5": 4, "LGA1851": 4, "LGA1700": 3, "AM4": 2, "LGA1200": 1}
_CERTIFICATE = {"titanium": 6, "platinum": 5, "gold": 4, "silver": 3, "bronze": 2}
SERVER_RAM = re.compile(r"\b(ECC|REG|RDIMM|LRDIMM)\b", re.I)


def chip_of(name: str, specs: dict) -> str:
    raw = specs.get("gpu_chip") or name
    m = _CHIP.search(raw) or _CHIP.search(name)
    if not m:
        return raw.upper().strip()
    return " ".join(x.upper() for x in (m[1], m[2], re.sub(r"\s+", " ", re.sub(r"(?i)tisuper", "ti super", m[3] or "")))
                    if x)


def _n(specs, key, cap=float("inf")) -> float:
    return min(float(specs.get(key) or 0), cap)


def standing(category: str, name: str, specs: dict) -> float | None:
    if category == "gpu":
        chip = chip_of(name, specs)
        found = gpu_index(chip, specs.get("vram_gb")) or _OLD_GPU.get(chip)
        return found and found + _n(specs, "vram_gb", 32) / 100  # 16 GB above 8 GB of the same chip
    if category == "cpu":
        found = cpu_index(name)
        return found and found[0] + found[1] * 0.1
    if category == "motherboard":
        chipset = specs.get("chipset") or ""
        if not specs.get("socket") or not chipset:
            return None
        level = {"X": 3, "Z": 3, "B": 2}.get(chipset[0], 1) + (0.5 if chipset.endswith("E") else 0)
        fresh = _n({"n": re.sub(r"\D", "", chipset)}, "n") / 10_000
        return _SOCKET.get(specs["socket"], 0) * 10 + level + fresh + _n(specs, "m2_slots", 5) / 100
    if category == "ram":
        kind = {"DDR5": 3, "DDR4": 2, "DDR3": 1}.get(specs.get("memory_type"))
        if not kind:
            return None
        if specs.get("module_format") == "SO-DIMM" or SERVER_RAM.search(name):
            return kind / 100
        return kind * 100 + _n(specs, "capacity_gb", 64) + _n(specs, "speed_mhz") / 1000
    if category == "ssd":
        if not specs.get("interface"):
            return None
        return ((specs["interface"] == "NVMe") * 20_000 + _n(specs, "read_speed", 15_000)
                + _n(specs, "capacity_gb", 4000) / 2)
    if category == "psu":
        grade = next((v for k, v in _CERTIFICATE.items() if k in str(specs.get("efficiency_rating")).lower()), 0)
        return specs.get("wattage") and _n(specs, "wattage", 1200) + grade * 60
    key = {"cooler": "tdp_rating", "hdd": "capacity_gb", "monitor": "refresh_rate"}.get(category)
    return float(specs[key]) if key and specs.get(key) else None
