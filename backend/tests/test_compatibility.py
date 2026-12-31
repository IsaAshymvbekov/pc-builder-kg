"""Requirement 2: rules are real, and ignorance is never reported as success."""
import pytest

from app.compatibility.engine import Component, Context, CpuSupport, estimate_power, evaluate

BASE = {
    "cpu": dict(socket="AM5", series="Ryzen 7000", tdp=65, max_power=88, integrated_graphics=True,
                memory_types=["DDR5"], boxed_cooler=True),
    "motherboard": dict(socket="AM5", chipset="B650", form_factor="Micro-ATX", memory_type="DDR5", memory_slots=4,
                        max_memory_gb=192, max_memory_speed=6400, m2_slots=2, m2_sata_slots=0, sata_ports=4,
                        eps_8pin=1),
    "ram": dict(memory_type="DDR5", module_format="DIMM", capacity_gb=32, modules_count=2, speed_mhz=6000),
    "gpu": dict(length_mm=240, thickness_mm=42, board_power=115, recommended_psu=550, pcie_8pin=1, pcie_16pin=0),
    "ssd": dict(form_factor="M.2", interface="NVMe"),
    "psu": dict(wattage=650, form_factor="ATX", eps_8pin=2, pcie_8pin=4, pcie_16pin=0),
    "case": dict(motherboard_form_factors=["ATX", "Micro-ATX"], psu_form_factors=["ATX"], max_gpu_length_mm=360,
                 max_gpu_thickness_mm=70, max_cooler_height_mm=165, supported_radiators=["240", "360"]),
    "cooler": dict(cooler_type="air", supported_sockets=["AM5"], height_mm=155, tdp_rating=180),
}


def build(drop=(), extra=(), support=None, qty=None, **over):
    items = [Component(c, c, c, {k: v for k, v in {**s, **over.get(c, {})}.items() if v is not None},
                       (qty or {}).get(c, 1)) for c, s in BASE.items() if c not in drop]
    return Context([*items, *extra], support)


def verdict(ctx, rule):
    found = [f for f in evaluate(ctx).findings if f.rule == rule]
    assert found, f"{rule} did not run"
    return found[0].status


def test_good_build_is_compatible():
    r = evaluate(build())
    assert r.status == "compatible", [f for f in r.findings if f.status != "compatible"]
    assert not r.missing_categories


@pytest.mark.parametrize("over,rule,status", [
    (dict(cpu=dict(socket="AM4")), "cpu_motherboard_socket", "incompatible"),
    (dict(cpu=dict(series="Ryzen 9000")), "cpu_motherboard_bios", "warning"),
    (dict(cpu=dict(socket="LGA1151", series="Core 9"), motherboard=dict(socket="LGA1151", chipset="Z270")),
     "cpu_motherboard_bios", "incompatible"),
    (dict(cpu=dict(socket="AM4", series="Ryzen 5000"), motherboard=dict(socket="AM4", chipset="A320")),
     "cpu_motherboard_bios", "unknown"),
    (dict(ram=dict(memory_type="DDR4")), "ram_motherboard_type", "incompatible"),
    (dict(ram=dict(memory_type="DDR4")), "ram_cpu_type", "incompatible"),
    (dict(ram=dict(module_format="SO-DIMM")), "ram_format", "incompatible"),
    (dict(ram=dict(modules_count=1)), "ram_slots", "warning"),
    (dict(ram=dict(capacity_gb=256)), "ram_capacity", "incompatible"),
    (dict(ram=dict(speed_mhz=8000)), "ram_speed", "warning"),
    (dict(motherboard=dict(form_factor="E-ATX")), "motherboard_case", "incompatible"),
    (dict(gpu=dict(length_mm=361)), "gpu_case_length", "incompatible"),
    (dict(gpu=dict(length_mm=355)), "gpu_case_length", "warning"),
    (dict(gpu=dict(length_mm=350)), "gpu_case_length", "compatible"),
    (dict(cooler=dict(height_mm=170)), "cooler_case_height", "incompatible"),
    (dict(cooler=dict(supported_sockets=["AM4"])), "cooler_socket", "incompatible"),
    (dict(cooler=dict(cooler_type="liquid", radiator_size="420")), "radiator_case", "incompatible"),
    (dict(cooler=dict(tdp_rating=65)), "cooler_capacity", "warning"),
    (dict(psu=dict(wattage=250)), "psu_wattage", "incompatible"),
    (dict(psu=dict(wattage=500)), "psu_wattage", "warning"),
    (dict(gpu=dict(pcie_8pin=5)), "psu_gpu_connectors", "incompatible"),
    (dict(gpu=dict(pcie_8pin=0, pcie_16pin=1)), "psu_gpu_connectors", "warning"),
    (dict(gpu=dict(pcie_8pin=0, pcie_16pin=1), psu=dict(pcie_8pin=1)), "psu_gpu_connectors", "incompatible"),
    (dict(motherboard=dict(eps_8pin=3)), "psu_cpu_connectors", "warning"),
    (dict(psu=dict(form_factor="SFX")), "psu_case", "incompatible"),
    (dict(ssd=dict(interface="SATA")), "storage_m2_sata", "incompatible"),
])
def test_rules(over, rule, status):
    assert verdict(build(**over), rule) == status


CRITICAL = [("cpu", "socket", "cpu_motherboard_socket"), ("cpu", "series", "cpu_motherboard_bios"),
            ("motherboard", "chipset", "cpu_motherboard_bios"), ("ram", "memory_type", "ram_motherboard_type"),
            ("motherboard", "memory_slots", "ram_slots"), ("motherboard", "max_memory_gb", "ram_capacity"),
            ("motherboard", "max_memory_speed", "ram_speed"), ("case", "motherboard_form_factors", "motherboard_case"),
            ("gpu", "length_mm", "gpu_case_length"), ("case", "max_gpu_length_mm", "gpu_case_length"),
            ("case", "max_cooler_height_mm", "cooler_case_height"), ("cooler", "supported_sockets", "cooler_socket"),
            ("cooler", "tdp_rating", "cooler_capacity"), ("cooler", "cooler_type", "cooler_type"),
            ("psu", "wattage", "psu_wattage"), ("gpu", "board_power", "psu_wattage"),
            ("gpu", "pcie_8pin", "psu_gpu_connectors"), ("psu", "eps_8pin", "psu_cpu_connectors"),
            ("case", "psu_form_factors", "psu_case"), ("motherboard", "m2_slots", "storage_m2"),
            ("ssd", "interface", "storage_interface")]


@pytest.mark.parametrize("cat,key,rule", CRITICAL)
def test_missing_fact_is_unknown_everywhere(cat, key, rule):
    ctx = build(**{cat: {key: None}})
    assert verdict(ctx, rule) == "unknown"
    assert evaluate(ctx).status == "unknown"
    assert f"{cat}.{key}" in [m for f in evaluate(ctx).findings for m in f.missing]


def test_missing_thickness_is_shown_but_does_not_decide():
    ctx = build(case=dict(max_gpu_thickness_mm=None))
    assert verdict(ctx, "gpu_case_thickness") == "unknown" and evaluate(ctx).status == "compatible"


def test_board_list_outranks_chipset_table():
    assert verdict(build(support=CpuSupport(False)), "cpu_motherboard_bios") == "incompatible"
    ctx = build(support=CpuSupport(True, "F21"))
    assert verdict(ctx, "cpu_motherboard_bios") == "warning"
    assert "F21" in evaluate(ctx).findings[0].explanation


def test_intel_tdp_is_not_accepted_as_peak_power():
    cpu = dict(socket="LGA1700", series="Core 14", max_power=None, tdp=125)
    assert verdict(build(cpu=cpu, motherboard=dict(socket="LGA1700", chipset="B760")), "psu_wattage") == "unknown"


def test_power_estimate_uses_peak_and_vendor_floor():
    p = estimate_power(build(gpu=dict(board_power=220, recommended_psu=750)))
    assert p["parts"]["cpu"] == 88 and p["recommended_w"] == 750 and p["load_w"] > 88 + 220


def test_no_picture_without_graphics():
    assert verdict(build(drop=["gpu"], cpu=dict(integrated_graphics=False)), "display_output") == "incompatible"
    assert verdict(build(drop=["gpu"]), "display_output") == "compatible"


def test_no_cooler():
    assert verdict(build(drop=["cooler"]), "cooler_present") == "compatible"
    assert verdict(build(drop=["cooler"], cpu=dict(boxed_cooler=False)), "cooler_present") == "incompatible"
    assert verdict(build(drop=["cooler"], cpu=dict(boxed_cooler=None)), "cooler_present") == "unknown"


def test_quantities_count():
    assert verdict(build(qty={"ram": 3}), "ram_slots") == "incompatible"
    assert verdict(build(qty={"ssd": 3}), "storage_m2") == "incompatible"
    hdd = Component("hdd", "hdd", "hdd", {}, 5)
    assert verdict(build(extra=[hdd]), "storage_sata") == "incompatible"


def test_empty_and_partial():
    r = evaluate(Context([]))
    assert r.status == "unknown" and "cpu" in r.missing_categories and "ssd" in r.missing_categories


@pytest.mark.parametrize("cpu,chipset,status", [
    ("AMD Ryzen 5 3400G", "B550", "unsupported"), ("AMD Ryzen 3 3200G", "A520", "unsupported"), ("AMD Ryzen 5 PRO 3400GE", "X570", "native"),
    ("AMD Ryzen 5 3600", "B550", "native"), ("AMD Ryzen 5 2400G", "X570", "unsupported"), ("AMD Ryzen 5 5600G", "B550", "bios_update"),
    ("AMD Ryzen 7 1700", "B450", None), ("AMD Ryzen 5 5600", "A320", None), ("Intel Core i5-11400F", "B460", "unsupported"),
    ("Intel Core i5-11400F", "H470", "bios_update"), ("Intel Core i5-10400F", "H410", "native"),
    ("Intel Core Ultra 7 270K Plus", "B860", "bios_update"), ("Intel Core Ultra 7 265K", "B860", "native"),
    ("AMD Ryzen 5 9600X", "B650", "bios_update"), ("AMD Ryzen 5 9600X", "B850", "native")])
def test_table_matches_the_makers_pages(cpu, chipset, status):
    from app.compatibility.platforms import _CHIPSET_SOCKET, platform_status, series_of
    # The stored series is the old, coarse one on purpose: products already in the database must be judged right.
    assert platform_status(_CHIPSET_SOCKET[chipset], chipset, series_of(cpu, {"series": "Ryzen 3000"})) == status


@pytest.mark.parametrize("given,places,fans,gpu_w,status,severity", [
    (0, 6, 0, 115, "warning", "major"), (None, None, 0, 115, "unknown", "info"), (3, None, 0, 115, "compatible", "info"),
    (0, 6, 2, 115, "compatible", "info"), (None, None, 2, 115, "compatible", "info"), (1, 6, 0, 0, "compatible", "info"),
    (0, 1, 2, 115, "warning", "major"), (2, 6, 0, 360, "warning", "major")])
def test_case_airflow(given, places, fans, gpu_w, status, severity):
    from app.compatibility.engine import Component, Context, evaluate
    spec = {k: v for k, v in (("fans_included", given), ("fan_slots_120", places)) if v is not None}
    items = [Component("c", "cpu", "CPU", {"max_power": 90, "socket": "AM5"}), Component("k", "case", "Case", spec)]
    if gpu_w:
        items.append(Component("g", "gpu", "GPU", {"board_power": gpu_w}))
    if fans:
        items.append(Component("f", "fan", "Fan", {"size_mm": 120}, fans))
    found = next(f for f in evaluate(Context(items)).findings if f.rule == "case_airflow")
    assert (found.status, found.severity) == (status, severity)


def test_a_set_of_fans_counts_every_fan():
    from app.compatibility.engine import Component, Context, fan_count
    fan = lambda name, n=1, **s: Component(name, "fan", name, s, n)  # noqa: E731
    assert fan_count(Context([fan("DeepCool Комплект вентиляторов FD12", pack_count=3), fan("Комплект без числа"), fan("XFAN 120", 2)])) == 7
