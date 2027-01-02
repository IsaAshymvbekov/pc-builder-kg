"""Facts a shop writes into the product name. Used only to fill gaps left by proper fields.

Strict on purpose: a pattern that can mean two things yields nothing.
"""
import re

_KINDS = (  # the earliest word names the thing: "кулер для процессора" is a cooler, a "кабель" for one is nothing
    (None, r"кабел|переходник|адаптер|термопаст|креплен|подставк|кронштейн|ноутбук|laptop|sata cable|riser"),
    ("monitor", r"монитор|\bmonitor\b"),
    ("cooler", r"кулер|жидкостн|водян|охлажден\w* процессор|cpu cooler|water cool|\bсжо\b"),
    ("fan", r"вентилятор|\bfan\b"),
    ("gpu", r"видеокарт|vga card|graphics card|geforce|radeon rx"),
    ("motherboard", r"материнск|системная плата|motherboard|\bmb\b"),
    ("ram", r"оперативн|модул\w* памяти|\bdimm\b|\bddr[345]\b"),
    ("ssd", r"\bssd\b|твердотельн|nvme"),
    ("hdd", r"\bhdd\b|ж[её]стк\w+ диск"),
    ("psu", r"блок\w* питания|power supply|\bpsu\b"),
    ("case", r"корпус|computer case|\bcase\b"),
    ("cpu", r"процессор|\bcpu\b|ryzen \d|core i[3579]|core ultra"),
)
_MPN_NOISE = re.compile(r"BIT|MHZ|GHZ|DDR|PCI|RPM|LGA|USB|SATA|HDMI|ATX")


def guess_category(text: str) -> str | None:
    low = text.lower()
    hits = [(m.start(), n) for n, (_, pattern) in enumerate(_KINDS) if (m := re.search(pattern, low))]
    return _KINDS[min(hits)[1]][0] if hits else None


def not_a_part(title: str) -> bool:
    """Adapters and the like that shops keep on the shelves with real parts."""
    return bool(re.match(r"\W*(?:переходник|адаптер|кабел|аксессуар|кронштейн|салазк|riser)", title, re.I))


def is_case_fan(title: str) -> bool:
    return bool(re.search(r"кулер для корпуса|case cooler|cooler for (?:psu|case)", title, re.I))


def mpn_from_title(title: str) -> str | None:
    """'... 3DP+HDMI (ZT-B50600F2-10M)' -> 'ZT-B50600F2-10M'"""
    for inner in reversed(re.findall(r"[(\[]\s*([^()\[\]\s]{8,40})\s*[)\]]", title)):
        code = inner.upper()
        if re.fullmatch(r"[A-Z0-9][A-Z0-9\-/.#]+", code) and len(re.findall(r"\d", code)) >= 3 \
                and len(re.findall(r"[A-Z]", code)) >= 2 and not _MPN_NOISE.search(code):
            return code
    # Some names end with a bare code: "... HDMI GIGABYTE GV-N5070WF3OC-12GD"
    last = (title.split() or [""])[-1].upper()
    if re.fullmatch(r"[A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)+", last) and len(last) >= 10 \
            and len(re.findall(r"\d", last)) >= 3 and not _MPN_NOISE.search(last):
        return last
    return None


_LOOKALIKE = str.maketrans("АВЕКМНОРСТХаеорсух", "ABEKMHOPCTXaeopcyx")


def fix_mixed_script(text: str) -> str:
    """Shops type "СOLORFUL" with a Russian С. Words mixing both alphabets are turned into Latin."""
    return re.sub(r"\w+", lambda m: m[0].translate(_LOOKALIKE)
                  if re.search(r"[A-Za-z]", m[0]) and re.search(r"[А-Яа-я]", m[0]) else m[0], text)


def short_model(title: str) -> str:
    """Drop bracketed spec lists and part numbers: they are data, not the name."""
    out = re.sub(r"\s*\[[^\]]*\]", "", title)
    out = re.sub(r"\(([^()]*)\([^()]*\)", r"(\1", out)  # brackets inside brackets
    out = re.sub(r"\s*\((?:[^()]*[,/][^()]*|[A-Z0-9\-]{8,})\)?", "", out)
    return re.sub(r"\s+", " ", out).strip(" ,") or title


def plugs(text: str | None) -> dict[str, str]:
    """Extra power of a graphics card. Wording about "most models" is about a family, not this card."""
    t = (text or "").lower()
    if not t or re.search(r"большинств|част|зависит|или", t):
        return {}
    if t.startswith(("не требует", "нет", "none")):
        return {"pcie_8pin": "0", "pcie_16pin": "0"}
    big = len(re.findall(r"16[\s\-]*pin|12vhpwr|12v-2x6", re.sub(r"\([^)]*\)", "", t)))
    small = sum(int(n or 1) for n in re.findall(r"(?:(\d)\s*[x×*]\s*)?\b[68][\s\-]*pin", t))
    return {"pcie_8pin": str(small), "pcie_16pin": "1" if big else "0"} if big or small else {}


def sockets(text: str) -> str | None:
    found = set()
    for run in re.findall(r"LGA[\s\-]*((?:\d{3,4}[xX]?[\s/,\-]*)+)", text, re.I):
        found |= {"LGA1151" if n.lower() == "115x" else f"LGA{n}" for n in re.findall(r"\d{4}|115[xX]", run)}
    found |= {f"AM{n}" for n in re.findall(r"AM([345])\b", text)}
    for a, b in re.findall(r"AM(\d)/(\d)\b", text):
        found |= {f"AM{a}", f"AM{b}"}
    return ",".join(sorted(found)) or None


def facts_from_title(category: str | None, title: str) -> dict[str, str]:
    t, out = title.replace("\u00a0", " "), {}

    def put(key, pattern, group=1, flags=re.I):
        if m := re.search(pattern, t, flags):
            out[key] = m[group]

    size = r"(\d+(?:[.,]\d)?\s*(?:TB|ТБ|GB|ГБ))\b"
    if category == "gpu":
        put("gpu_chip", r"\b((?:RTX|GTX|GT|RX)\s?\d{3,4}(?:\s?(?:Ti\s?SUPER|Ti|SUPER|XTX|XT|GRE))?|Arc\s[AB]\d{3})\b")
        if chip := out.get("gpu_chip"):
            chip = re.sub(r"^(RTX|GTX|GT|RX)\s?(\d+)\s?", r"\1 \2 ", chip, flags=re.I).strip().upper()
            out["gpu_chip"] = chip.replace("TI", "Ti").replace("ARC", "Arc")
            out["gpu_vendor"] = "AMD" if chip.startswith("RX") else "Intel" if chip.startswith("ARC") else "NVIDIA"
        put("vram_gb", r"\b(\d{1,2})\s?(?:GB|ГБ|G)\b(?!\s*bps)")
        put("memory_type", r"\b(GDDR\dX?)\b")
    elif category == "motherboard":
        if m := re.search(r"\b([ABHXZ]\d{3}E?)([MI]?)(?=[A-Z]{0,2}\b)", t, re.I):
            out["chipset"] = m[1].upper()
            if m[2]:
                out["form_factor"] = "Micro-ATX" if m[2].upper() == "M" else "Mini-ITX"
        put("form_factor", r"\b(E-ATX|m-?ATX|Micro-ATX|Mini-ITX)\b")
        put("memory_type", r"\b(DDR[45])\b")
        if "memory_type" not in out and (m := re.search(r"\bD([45])\b", t)):
            out["memory_type"] = f"DDR{m[1]}"
    elif category == "ram":
        put("memory_type", r"\b(DDR[345])\b")
        put("speed_mhz", r"\b(\d{4,5})\s?(?:MHz|МГц|MT/s)")
        put("latency", r"\bCL\s?(\d{2})\b")
        if m := re.search(r"\b(\d)\s?[x×*хХ]\s?(\d{1,3})\s?(?:GB|ГБ|G)?\b", t, re.I):
            out["modules_count"], out["capacity_gb"] = m[1], str(int(m[1]) * int(m[2]))
        else:
            put("capacity_gb", size)
        out["module_format"] = "SO-DIMM" if re.search(r"so-?dimm|ноутбук", t, re.I) else "DIMM"
    elif category == "cpu":
        if re.search(r"\b(tray|oem)\b", t, re.I):
            out |= {"packaging": "OEM", "boxed_cooler": "нет"}
        elif re.search(r"\bbox\b", t, re.I):
            out["packaging"] = "BOX"
        if re.search(r"\b(?:i[3579]-?\d{4,5}|ultra\s\d\s\d{3})K?F\b", t, re.I):
            out["integrated_graphics"] = "нет"  # Intel's F suffix means exactly this
    elif category in ("ssd", "hdd"):
        put("capacity_gb", size)
        if category == "hdd":
            put("rpm", r"\b(\d{4,5})\s?(?:rpm|об)")
        elif re.search(r"nvme|pci-?e", t, re.I):
            out |= {"interface": "NVMe", "form_factor": "M.2"}
        elif re.search(r"\bM\.?2\b", t):
            out["form_factor"] = "M.2"
        elif re.search(r"2[.,]5", t):
            out |= {"form_factor": "2.5", "interface": "SATA"}
    elif category == "psu":
        put("wattage", r"\b(\d{3,4})\s?(?:W|Вт)\b")
        put("efficiency_rating", r"(80\s?(?:\+|plus)(?:\s?(?:white|bronze|silver|gold|platinum|titanium))?)")
    elif category == "cooler":
        liquid = re.search(r"жидкост|водян|water cool|\bсжо\b|liquid", t, re.I)
        out["cooler_type"] = "жидкостный" if liquid else "воздушный"
        if liquid:
            put("radiator_size", r"(?<!\d)(120|240|280|360|420)(?!\d|\s?mm|\s?мм)")
        put("tdp_rating", r"TDP\s?(?:\d{2,3}-)?(\d{2,3})\s?W")
        if s := sockets(t):
            out["supported_sockets"] = s
    elif category == "monitor":
        put("diagonal", r"(?<![\d.,])([1-5]\d(?:[.,]\d{1,2})?)\s*(?:\"|″|”|''|-?\s?inch|дюйм)")
        put("resolution", r"(?<!\d)(\d{4}\s?[xх×*]\s?\d{3,4})(?!\d)")
        if "resolution" not in out and re.search(r"\b1080p\b", t, re.I):
            out["resolution"] = "1920x1080"
        put("refresh_rate", r"\b(\d{2,3})\s?(?:Hz|Гц)")
        put("panel", r"\b(?:Fast\s?|QD-)?(OLED|IPS|VA|TN)\b")
    elif category == "case" and re.search(r"без вентилятор", t, re.I):
        out["fans_included"] = "0"
    elif category == "fan":
        put("size_mm", r"\b(80|92|120|140|200)\s?(?:mm|мм)")
        put("pack_count", r"\b([2-9])\s?(?:in|в)\s?1\b")
    return out
