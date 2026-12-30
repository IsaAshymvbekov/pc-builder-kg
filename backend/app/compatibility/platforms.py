"""Chipset x CPU generation. Socket equality alone proves nothing: Z270 and Z390 are both LGA1151.

native      - supported by every shipped BIOS
bios_update - supported, but a board from old stock may not boot until it is flashed
unsupported - the vendor does not support it
A pair absent from the table is UNKNOWN. That is deliberate for cases where it depends on the board
maker (Ryzen 5000 on A320, Ryzen 1000 on B450): only the board's own support list can answer.

Checked on 2026-12-31 against the makers' pages:
  amd.com/en/products/processors/chipsets/am4.html and am5.html
  intel.com support articles 000025694 (300 series), 000056574 and 000058324 (400 and 500), 000092149 and
  000092294 (600 and 700); Core Ultra 200S Plus: BIOS lists of ASRock and ASUS for the 800 series
"Ryzen 3000G" is 3200G and 3400G: an older core than the rest of the 3000 series, with support of its own.
"""
from app.catalog.identity import cpu_series

_T: dict[str, dict[tuple[str, ...], dict[str, tuple[str, ...]]]] = {
    "AM4": {
        ("A520", "B550"): {"native": ("Ryzen 3000",), "bios_update": ("Ryzen 4000", "Ryzen 5000"),
                           "unsupported": ("Ryzen 1000", "Ryzen 2000", "Ryzen 2000G", "Ryzen 3000G")},
        ("X570",): {"native": ("Ryzen 2000", "Ryzen 3000", "Ryzen 3000G"),
                    "bios_update": ("Ryzen 4000", "Ryzen 5000"), "unsupported": ("Ryzen 1000", "Ryzen 2000G")},
        ("X470",): {"native": ("Ryzen 1000", "Ryzen 2000", "Ryzen 2000G"),
                    "bios_update": ("Ryzen 3000", "Ryzen 3000G", "Ryzen 4000", "Ryzen 5000")},
        ("B450",): {"native": ("Ryzen 2000",),
                    "bios_update": ("Ryzen 3000", "Ryzen 3000G", "Ryzen 4000", "Ryzen 5000")},
        ("A320", "B350", "X370"): {"native": ("Ryzen 1000",),
                                   "bios_update": ("Ryzen 2000", "Ryzen 2000G", "Ryzen 3000G")},
    },
    "AM5": {
        ("A620", "B650", "B650E", "X670", "X670E"): {"native": ("Ryzen 7000",),
                                                     "bios_update": ("Ryzen 8000", "Ryzen 9000")},
        ("B840", "B850", "X870", "X870E"): {"native": ("Ryzen 7000", "Ryzen 8000", "Ryzen 9000")},
    },
    "LGA1151": {
        ("H110", "B150", "H170", "Z170"): {"native": ("Core 6",), "bios_update": ("Core 7",),
                                           "unsupported": ("Core 8", "Core 9")},
        ("B250", "H270", "Z270"): {"native": ("Core 6", "Core 7"), "unsupported": ("Core 8", "Core 9")},
        ("H310", "B360", "H370", "Z370"): {"native": ("Core 8",), "bios_update": ("Core 9",),
                                           "unsupported": ("Core 6", "Core 7")},
        ("B365", "Z390"): {"native": ("Core 8", "Core 9"), "unsupported": ("Core 6", "Core 7")},
    },
    "LGA1200": {
        ("H410", "B460"): {"native": ("Core 10",), "unsupported": ("Core 11",)},
        ("H470", "Z490"): {"native": ("Core 10",), "bios_update": ("Core 11",)},
        ("H510", "B560", "H570", "Z590"): {"native": ("Core 10", "Core 11")},
    },
    "LGA1700": {
        ("H610", "B660", "H670", "Z690"): {"native": ("Core 12",), "bios_update": ("Core 13", "Core 14")},
        ("B760", "H770", "Z790"): {"native": ("Core 12", "Core 13"), "bios_update": ("Core 14",)},
    },
    "LGA1851": {("H810", "B860", "Z890"): {"native": ("Core Ultra 200",),
                                          "bios_update": ("Core Ultra 200 Plus",)}},
}
PLATFORM: dict[tuple[str, str, str], str] = {
    (socket, chipset, series): status
    for socket, groups in _T.items() for chipsets, by_status in groups.items() for chipset in chipsets
    for status, all_series in by_status.items() for series in all_series}


def series_of(name: str, specs: dict) -> str | None:
    """Read from the name first: products saved earlier may carry a coarser value."""
    return cpu_series(name) or specs.get("series")


def platform_status(socket: str, chipset: str, series: str) -> str | None:
    return PLATFORM.get((socket, chipset, series))


# Facts that follow from the platform itself. Shops rarely spell them out.
_DDR = {"AM4": ["DDR4"], "AM5": ["DDR5"], "LGA1851": ["DDR5"], "LGA1200": ["DDR4"], "LGA1700": ["DDR4", "DDR5"]}
_CHIPSET_SOCKET = {chipset: socket for socket, groups in _T.items() for chipsets in groups for chipset in chipsets}
_SERIES_SOCKET = {"Ryzen 7000": "AM5", "Ryzen 8000": "AM5", "Ryzen 9000": "AM5", "Core Ultra 200": "LGA1851",
                  "Core Ultra 200 Plus": "LGA1851", "Ryzen 2000G": "AM4", "Ryzen 3000G": "AM4",
                  **{f"Ryzen {n}000": "AM4" for n in range(1, 6)}, **{f"Core {n}": "LGA1700" for n in (12, 13, 14)},
                  **{f"Core {n}": "LGA1200" for n in (10, 11)}, **{f"Core {n}": "LGA1151" for n in (6, 7, 8, 9)}}


def platform_facts(category: str | None, specs: dict) -> dict:
    """Socket from chipset or generation; memory type only where the platform leaves no choice."""
    if category == "cpu":
        socket = specs.get("socket") or _SERIES_SOCKET.get(specs.get("series", ""))
        out = {"socket": socket, "memory_types": _DDR.get(socket or "")}
    elif category == "motherboard":
        socket = specs.get("socket") or _CHIPSET_SOCKET.get(specs.get("chipset", ""))
        ddr = _DDR.get(socket or "", [])
        out = {"socket": socket, "memory_type": ddr[0] if len(ddr) == 1 else None}
    else:
        return {}
    return {k: v for k, v in out.items() if v}
