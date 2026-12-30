"""Rough standing of chips relative to each other. NOT benchmark results and never shown as numbers.

Written from general knowledge of public reviews, to order parts when choosing a build. Scales: graphics,
RTX 4060 = 100; processors, Ryzen 5 5600 = 100 separately for games and for multithreaded work.
A chip that is absent is not recommended at all: better a shorter list than a guess.
"""
import re

# chip: (standing, board power of the reference design in watts)
GPU: dict[str, tuple[int, int]] = {
    "GTX 1650": (36, 75), "GTX 1660": (53, 120), "GTX 1660 SUPER": (57, 125), "GTX 1660 Ti": (57, 120),
    "RTX 2060": (68, 160), "RTX 2060 SUPER": (77, 175), "RTX 2070": (80, 175), "RTX 3050": (52, 130),
    "RTX 3060": (85, 170), "RTX 3060 Ti": (110, 200), "RTX 3070": (125, 220), "RTX 3070 Ti": (133, 290),
    "RTX 3080": (163, 320), "RTX 3090": (180, 350), "RTX 4060": (100, 115), "RTX 4060 Ti": (122, 160),
    "RTX 4070": (160, 200), "RTX 4070 SUPER": (184, 220), "RTX 4070 Ti": (195, 285),
    "RTX 4070 Ti SUPER": (210, 285), "RTX 4080": (245, 320), "RTX 4080 SUPER": (248, 320), "RTX 4090": (310, 450),
    "RTX 5050": (88, 130), "RTX 5060": (118, 145), "RTX 5060 Ti": (140, 180), "RTX 5070": (190, 250),
    "RTX 5070 Ti": (235, 300), "RTX 5080": (268, 360), "RTX 5090": (380, 575), "RX 6400": (35, 53),
    "RX 6500 XT": (45, 107), "RX 6600": (88, 132), "RX 6600 XT": (100, 160), "RX 6650 XT": (103, 180),
    "RX 6700 XT": (125, 230), "RX 6750 XT": (132, 250), "RX 6800": (155, 250), "RX 6800 XT": (178, 300),
    "RX 7600": (105, 165), "RX 7600 XT": (112, 190), "RX 7700 XT": (155, 245), "RX 7800 XT": (185, 263),
    "RX 7900 GRE": (200, 260), "RX 7900 XT": (235, 315), "RX 7900 XTX": (275, 355), "RX 9060 XT": (140, 160),
    "RX 9070": (200, 220), "RX 9070 XT": (230, 304), "Arc A580": (78, 185), "Arc A750": (88, 225),
    "Arc A770": (95, 225), "Arc B570": (100, 150), "Arc B580": (115, 190),
}
_GPU = {k.upper(): v for k, v in GPU.items()}

# model: (games, multithreaded work)
CPU: dict[str, tuple[int, int]] = {
    "3200G": (55, 38), "4100": (68, 50), "3600": (82, 80), "4500": (72, 75), "5500": (90, 90), "5600": (100, 98),
    "5600X": (102, 100), "5600G": (85, 92), "5600GT": (87, 94), "5700X": (102, 125), "5700G": (90, 120),
    "5800X": (106, 130), "5700X3D": (122, 118), "5800X3D": (130, 125), "5900X": (108, 185), "5950X": (109, 225),
    "7500F": (118, 128), "7600": (120, 130), "7600X": (123, 135), "7700": (124, 175), "7700X": (126, 178),
    "7800X3D": (160, 165), "7900": (126, 250), "7900X": (128, 260), "7950X": (130, 340), "7950X3D": (158, 330),
    "8400F": (95, 110), "8500G": (88, 110), "8600G": (100, 120), "8700F": (102, 150), "8700G": (104, 155),
    "9600X": (130, 145), "9700X": (135, 190), "9800X3D": (175, 205), "9900X": (137, 290), "9950X": (139, 380),
    "I3-10100": (72, 52), "I3-10105": (73, 53), "I5-10400": (80, 70), "I5-11400": (90, 82), "I3-12100": (95, 70),
    "I5-12400": (107, 105), "I5-12600K": (118, 150), "I7-12700": (118, 190), "I7-12700K": (122, 195),
    "I9-12900K": (126, 230), "I3-13100": (97, 73), "I5-13400": (110, 138), "I5-13600K": (130, 205),
    "I7-13700": (128, 245), "I7-13700K": (136, 260), "I9-13900K": (142, 330), "I3-14100": (99, 76),
    "I5-14400": (112, 142), "I5-14600K": (132, 210), "I7-14700": (132, 285), "I7-14700K": (140, 300),
    "I9-14900K": (144, 335), "ULTRA 225": (118, 165), "ULTRA 245K": (126, 215), "ULTRA 265K": (134, 310),
    "ULTRA 285K": (136, 350),
}


def gpu_index(chip: str | None, vram_gb=None) -> int | None:
    found = _GPU.get((chip or "").upper().strip())
    if not found:
        return None
    # The 6 GB card shares the name but is a slower chip.
    return 42 if chip.upper() == "RTX 3050" and vram_gb == 6 else found[0]


def gpu_power(chip: str | None) -> int | None:
    found = _GPU.get((chip or "").upper().strip())
    return found[1] if found else None


def cpu_index(name: str) -> tuple[int, int] | None:
    n = name.upper()
    if m := re.search(r"\b(I[3579])[\s-]?(\d{5})(K?)[FST]*\b", n):
        return CPU.get(f"{m[1]}-{m[2]}{m[3]}")
    if m := re.search(r"ULTRA\s?[3579]\s?(\d{3})(K?)F?\b", n):
        return CPU.get(f"ULTRA {m[1]}{m[2]}")
    if (m := re.search(r"RYZEN\s?[3579]\s?(?:PRO\s?)?(\d{4}(?:X3D|GT|XT|X|G|F)?)\b", n)) and "PRO" not in n:
        return CPU.get(m[1])
    return None
