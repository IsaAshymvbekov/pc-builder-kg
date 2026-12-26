"""Chipset x CPU generation. Socket equality alone proves nothing: Z270 and Z390 are both LGA1151.

native      - supported by every shipped BIOS
bios_update - supported, but a board from old stock may not boot until it is flashed
unsupported - the vendor does not support it
A pair absent from the table is UNKNOWN. That is deliberate for cases where it depends on the board
maker (Ryzen 5000 on A320, 11th gen on B460): only the board's own support list can answer.
"""
_T: dict[str, dict[tuple[str, ...], dict[str, tuple[str, ...]]]] = {
    "AM4": {
        ("A520",): {"native": ("Ryzen 3000",), "bios_update": ("Ryzen 4000", "Ryzen 5000"),
                    "unsupported": ("Ryzen 1000", "Ryzen 2000")},
        ("B550",): {"native": ("Ryzen 3000",), "bios_update": ("Ryzen 4000", "Ryzen 5000"),
                    "unsupported": ("Ryzen 1000", "Ryzen 2000")},
        ("X570",): {"native": ("Ryzen 2000", "Ryzen 3000"), "bios_update": ("Ryzen 4000", "Ryzen 5000"),
                    "unsupported": ("Ryzen 1000",)},
        ("B450", "X470"): {"native": ("Ryzen 1000", "Ryzen 2000"),
                           "bios_update": ("Ryzen 3000", "Ryzen 4000", "Ryzen 5000")},
        ("A320", "B350", "X370"): {"native": ("Ryzen 1000",), "bios_update": ("Ryzen 2000",)},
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
        ("H410", "B460"): {"native": ("Core 10",)},
        ("H470", "Z490"): {"native": ("Core 10",), "bios_update": ("Core 11",)},
        ("H510", "B560", "H570", "Z590"): {"native": ("Core 10", "Core 11")},
    },
    "LGA1700": {
        ("H610", "B660", "H670", "Z690"): {"native": ("Core 12",), "bios_update": ("Core 13", "Core 14")},
        ("B760", "H770", "Z790"): {"native": ("Core 12", "Core 13"), "bios_update": ("Core 14",)},
    },
    "LGA1851": {("H810", "B860", "Z890"): {"native": ("Core Ultra 200",)}},
}
PLATFORM: dict[tuple[str, str, str], str] = {
    (socket, chipset, series): status
    for socket, groups in _T.items() for chipsets, by_status in groups.items() for chipset in chipsets
    for status, all_series in by_status.items() for series in all_series}


def platform_status(socket: str, chipset: str, series: str) -> str | None:
    return PLATFORM.get((socket, chipset, series))
