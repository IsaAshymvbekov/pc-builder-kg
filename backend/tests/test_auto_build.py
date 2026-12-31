"""Shop-like stock: real models, prices close to what G-SHOP and Delta showed in December 2026."""
import time
from decimal import Decimal

import pytest

from app.compatibility.engine import Component, Context, evaluate
from app.integrations.base import RawListing
from app.recommendation.optimizer import Optimizer, Option, Wish
from app.recommendation.performance import CPU, GPU, cpu_index, gpu_index
from app.recommendation.standing import chip_of, standing
from app.services import showcase
from app.services.auto_build import clear_cache

URL = "/api/v1/auto-build/generate"


def stock():
    def row(cat, title, price, **specs):
        rows.append(RawListing(external_id=f"{cat}{len(rows)}", title=title, price=str(price), category=cat,
                               availability="in_stock", url="https://shop.kg/x", specs={k: str(v) for k, v in specs.items()}))
    rows: list[RawListing] = []
    for name, price, igpu, tdp in (("AMD Ryzen 5 5600", 9400, "нет", 65), ("AMD Ryzen 5 7600", 15500, "да", 65),
                                   ("AMD Ryzen 7 7800X3D", 38000, "да", 120), ("Intel Core i5-12400F Tray", 11620, "нет", 65),
                                   ("Intel Core i5-12400 Tray", 13500, "да", 65), ("Intel Core i7-14700K", 41000, "да", 125)):
        row("cpu", name, price, integrated_graphics=igpu, tdp=tdp, **({} if "AMD" in name else {"max_power": tdp + 60}))
    for name, price, ddr, slots in (("MSI PRO B550M-A", 9000, "DDR4", 4), ("MSI PRO H610M-E D4", 6420, "DDR4", 2),
                                    ("ASUS PRIME B760M-A", 12800, "DDR5", 4), ("ASUS PRIME A620M-K", 9500, "DDR5", 2),
                                    ("MSI PRO B650M-P", 13500, "DDR5", 4)):
        row("motherboard", name, price, memory_type=ddr, memory_slots=slots, m2_slots=2, form_factor="mATX", sata_ports=4,
            max_memory_gb=128, max_memory_speed=6400, eps_8pin=1)
    for name, price, n in (("Kingston Fury DDR4 16GB 3200MHz", 7000, 1), ("Kingston Fury DDR4 2x16GB 3200MHz", 14500, 2),
                           ("Kingston Fury DDR5 16GB 5600MHz", 12000, 1), ("Kingston Fury DDR5 2x16GB 6000MHz", 25000, 2),
                           ("Samsung DDR4 32GB ECC REG 3200MHz", 3000, 1), ("Kingston SO-DIMM DDR5 16GB 5600MHz", 900, 1)):
        row("ram", name, price, modules_count=n)
    for name, price, length, w in (("MSI GeForce RTX 3050 6GB", 24000, 190, 70), ("MSI GeForce RTX 5060 8GB", 54000, 248, 145),
                                   ("Palit GeForce RTX 5070 12GB", 95000, 302, 250), ("Sapphire RX 7600 8GB", 41000, 240, 165),
                                   ("MSI GeForce GT 710 2GB", 5000, 150, 20)):
        row("gpu", name, price, length_mm=length, board_power=w, pcie_8pin=1, pcie_16pin=0)
    row("ssd", "Kingston NV3 1TB NVMe", 12000, capacity_gb="1 ТБ")
    row("ssd", "Kingston NV3 500GB NVMe", 7500, capacity_gb=500)
    for name, price, w in (("DeepCool PF500 500W", 4000, 500), ("DeepCool PK750D 750W", 7800, 750)):
        row("psu", name, price, wattage=w, efficiency_rating="80+ Bronze", form_factor="ATX", eps_8pin=1, pcie_8pin=2, pcie_16pin=0)
    row("psu", "Aerocool 700W", 3700, wattage=700)
    row("case", "DeepCool CC360", 5000, motherboard_form_factors="mATX", max_gpu_length_mm=320, max_cooler_height_mm=165, psu_form_factors="ATX")
    row("case", "Montech Tiny Box", 1500, motherboard_form_factors="Mini-ITX", max_gpu_length_mm=180, max_cooler_height_mm=60)
    row("cooler", "DeepCool AG400", 2500, cooler_type="воздушный", supported_sockets="AM4,AM5,LGA1700", height_mm=150, tdp_rating=220)
    return rows


@pytest.fixture
def market(client, shop, sync):
    clear_cache()
    showcase.clear_cache()
    run = sync(shop(integration_config={"trusted_names": True}), stock())
    assert not run.sent_to_review
    yield client
    clear_cache()


def ask(client, budget, **kw):
    r = client.post(URL, json={"budget_kgs": budget, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def names(plan):
    return {x["product"]["category"]: x["product"]["name"] for x in plan["evaluation"]["lines"]}


def test_three_plans_within_budget(market):
    r = ask(market, 130000)
    assert [p["style"] for p in r["plans"]] == ["economy", "balanced", "maximum"]
    for p, share in zip(r["plans"], (0.75, 0.9, 1), strict=True):
        total = float(p["evaluation"]["total_kgs"])
        assert total <= 130000 * share and p["evaluation"]["unpriced"] == 0
        assert total == sum(float(x["line_total_kgs"]) for x in p["evaluation"]["lines"])
        assert p["evaluation"]["compatibility"]["status"] != "incompatible"
        assert not p["evaluation"]["compatibility"]["missing_categories"]
        assert len(p["parts"]) == len(p["evaluation"]["lines"]) and all(x["reason"].endswith(".") for x in p["parts"])
    assert "RTX 5060" in names(r["plans"][-1])["gpu"]


@pytest.mark.parametrize("budget", [70000, 85000, 100000, 125000, 160000, 200000, 400000])
@pytest.mark.parametrize("purpose", ["gaming", "competitive", "workstation", "programming", "ai", "office"])
def test_never_over_budget_never_incompatible(market, budget, purpose):
    r = ask(market, budget, purpose=purpose)
    for p in r["plans"]:
        assert float(p["evaluation"]["total_kgs"]) <= budget
        assert p["evaluation"]["compatibility"]["status"] != "incompatible"
        assert "Tiny" not in names(p)["case"] and "ECC" not in names(p)["ram"] and "SO-DIMM" not in names(p)["ram"]
        assert "GT 710" not in names(p).get("gpu", "")


def test_more_money_is_never_worse(market):
    gpu = lambda b: gpu_index(names(ask(market, b)["plans"][-1])["gpu"].split("GeForce ")[-1].rsplit(" ", 1)[0].replace("Sapphire ", ""), 6 if "6GB" in names(ask(market, b)["plans"][-1])["gpu"] else 8)  # noqa: E731
    ranks = [gpu(b) for b in (80000, 110000, 130000, 200000)]
    assert ranks == sorted(ranks) and ranks[-1] > ranks[0]


def test_too_little_money_is_explained(market):
    r = ask(market, 30000)
    assert not r["plans"] and "не получится" in r["problem"]
    closest = float(r["closest"]["evaluation"]["total_kgs"])
    assert closest > 30000 and any("Не хватает" in a for a in r["advice"])
    # The advice is honest: with that much money the build does appear.
    assert ask(market, closest)["plans"]


def test_advice_about_a_bit_more_money(market):
    r = ask(market, 85000)
    assert any("Если добавить" in a for a in r["advice"])


def test_preferences(market):
    assert names(ask(market, 150000, cpu_brand="Intel")["plans"][-1])["cpu"].startswith("Intel")
    assert "RX 7600" in names(ask(market, 150000, gpu_brand="AMD")["plans"][-1])["gpu"]
    up = ask(market, 150000, upgradable=True)["plans"][-1]
    assert "7600" in names(up)["cpu"] or "7800X3D" in names(up)["cpu"]
    none = ask(market, 150000, gpu_brand="Intel")
    assert not none["plans"] and "видеокарты" in none["problem"] and none["advice"]


def test_office_needs_no_card_but_needs_a_picture(market):
    for p in ask(market, 70000, purpose="office")["plans"]:
        assert "gpu" not in names(p) and names(p)["cpu"] in ("AMD Ryzen 5 7600", "Intel Core i5-12400 Tray")


def test_expensive_card_gets_a_certified_power_supply(market):
    for p in ask(market, 200000)["plans"]:
        assert "DeepCool" in names(p)["psu"]


def test_strong_machine_has_no_weak_spots(market):
    """RTX 5070 or 7800X3D with one memory stick, 500 GB and the plainest board is a mistake, not a saving."""
    for budget in (200000, 230000, 260000):
        for p in ask(market, budget)["plans"]:
            n = names(p)
            if "5070" in n["gpu"] or "7800X3D" in n["cpu"]:
                ram = next(x for x in p["parts"] if x["product_id"] == next(
                    y["product"]["id"] for y in p["evaluation"]["lines"] if y["product"]["category"] == "ram"))
                assert ram["quantity"] == 2 or "2x" in n["ram"]
                assert "1 ТБ" in n["ssd"] and "A620" not in n["motherboard"] and "H610" not in n["motherboard"]


def test_front_window_shows_the_strongest(market):
    r = market.get("/api/v1/auto-build/showcase").json()
    assert ["5070" in r["gpus"][0]["name"], "7800X3D" in r["cpus"][0]["name"]] == [True, True]
    assert not any("GT 710" in p["name"] for p in r["gpus"][:3])
    totals = [float(b["plan"]["evaluation"]["total_kgs"]) for b in r["builds"]]
    assert totals and totals == sorted(totals, reverse=True)
    for b in r["builds"]:
        assert b["plan"]["evaluation"]["compatibility"]["status"] != "incompatible"
        assert b["budget_kgs"] is None or float(b["plan"]["evaluation"]["total_kgs"]) <= float(b["budget_kgs"])


def test_front_window_without_goods(client):
    clear_cache()
    showcase.clear_cache()
    assert client.get("/api/v1/auto-build/showcase").json() == {"builds": [], "gpus": [], "cpus": []}
    showcase.clear_cache()


def test_catalogue_starts_with_the_strongest(market):
    def got(**kw):
        return [p["name"] for p in market.get("/api/v1/products", params=kw).json()["items"]]
    gpus = got(category="gpu")
    assert "5070" in gpus[0] and "GT 710" in gpus[-1]
    assert got(category="gpu", page_size=2, page=2) == gpus[2:4]
    assert "GT 710" in got(category="gpu", sort="price_asc")[0]
    assert "PK750D" in got(category="psu")[0] and "1 ТБ" in got(category="ssd")[0]
    assert "ECC" not in got(category="ram")[0] and "SO-DIMM" not in got(category="ram")[0]
    assert [c for c in ("5070", "7800X3D") if any(c in n for n in got()[:2])] == ["5070", "7800X3D"]


@pytest.mark.parametrize("name,chip", [
    ("GIGABYTE GEFORCE RTX5070TI WINDFORCE", "RTX 5070 TI"), ("Palit RTX 4070 Ti SUPER", "RTX 4070 TI SUPER"),
    ("ASUS GT720 1GB", "GT 720"), ("Sapphire RX 7900 XTX Nitro", "RX 7900 XTX"), ("Intel Arc B580", "ARC B580"),
    ("MSI GTX 1050Ti 4GB", "GTX 1050 TI")])
def test_chip_from_shop_titles(name, chip):
    assert chip_of(name, {}) == chip and standing("gpu", name, {})


def test_cooler_is_added_unless_the_box_has_one(market):
    assert all("cooler" in names(p) for p in ask(market, 130000)["plans"])


def test_one_store_only(market, shop, sync):
    sync(shop("beta", integration_config={"trusted_names": True}), [RawListing(
        external_id="b1", title="AMD Ryzen 5 5600", price="5000", category="cpu", availability="in_stock")])
    clear_cache()
    assert any(x["offer"]["store_slug"] == "beta" for p in ask(market, 130000, cpu_brand="AMD")["plans"] for x in p["evaluation"]["lines"])
    for p in ask(market, 130000, store_slug="alpha")["plans"]:
        assert {x["offer"]["store_slug"] for x in p["evaluation"]["lines"]} == {"alpha"} and all(x["pinned"] for x in p["evaluation"]["lines"])
    r = ask(market, 130000, store_slug="beta")
    assert not r["plans"] and "Попробуйте искать во всех магазинах." in r["advice"]
    assert market.post(URL, json={"budget_kgs": 130000, "store_slug": "nope"}).status_code == 404


def test_empty_catalogue_and_bad_input(client):
    clear_cache()
    assert "нет подходящих товаров" in ask(client, 100000)["problem"]
    for bad in ({"budget_kgs": 10}, {"budget_kgs": -1}, {"budget_kgs": 100000, "purpose": "x"}, {}):
        assert client.post(URL, json=bad).status_code == 422
    clear_cache()


@pytest.mark.parametrize("name,known", [
    ("AMD Ryzen 5 7600 BOX", True), ("AMD Ryzen 7 7800X3D", True), ("Intel Core i5-12400F Tray", True),
    ("Intel Core i5-14600KF", True), ("Intel Core Ultra 7 265KF", True), ("Intel Core i5-14600", False),
    ("Intel Xeon E5-2680", False), ("AMD Ryzen 5 PRO 4650G", False)])
def test_cpu_lookup(name, known):
    assert (cpu_index(name) is not None) == known


def test_standings_are_sane():
    assert all(a > 0 and w > 0 for a, w in GPU.values()) and all(min(v) > 0 for v in CPU.values())
    for line in (["RTX 3060", "RTX 4060", "RTX 5060"], ["RTX 5060", "RTX 5060 Ti", "RTX 5070", "RTX 5070 Ti", "RTX 5080", "RTX 5090"]):
        ranks = [gpu_index(c) for c in line]
        assert ranks == sorted(ranks)
    assert gpu_index("RTX 3050", 6) < gpu_index("RTX 3050", 8) and gpu_index("CMP 70HX") is None


def test_fast_enough_for_a_full_market():
    """About as many parts as three shops have together."""
    def many(cat, n, make):
        return [Option(Component(f"{cat}{i}", cat, *make(i)), Decimal(3000 + i * 137 % 90000), "o") for i in range(n)]
    cpus, chips = [f"AMD Ryzen 5 {m}" for m in CPU if m[0].isdigit()], list(GPU)
    pool = {
        "cpu": many("cpu", 90, lambda i: (cpus[i % len(cpus)], {"socket": "AM5", "series": "Ryzen 7000", "memory_types": ["DDR5"], "tdp": 65})),
        "gpu": many("gpu", 180, lambda i: ("G", {"gpu_chip": chips[i % len(chips)], "vram_gb": 8, "gpu_vendor": "NVIDIA", "length_mm": 200 + i % 120})),
        "motherboard": many("motherboard", 350, lambda i: ("M", {"socket": "AM5", "chipset": "B650", "memory_type": "DDR5", "memory_slots": 4, "form_factor": "Micro-ATX"})),
        "ram": many("ram", 250, lambda i: ("R", {"memory_type": "DDR5", "capacity_gb": 16, "modules_count": 1, "speed_mhz": 5600})),
        "ssd": many("ssd", 270, lambda i: ("S", {"capacity_gb": 1000, "interface": "NVMe", "form_factor": "M.2"})),
        "psu": many("psu", 300, lambda i: ("P", {"wattage": 400 + i % 10 * 100, "efficiency_rating": "80+"})),
        "case": many("case", 290, lambda i: ("C", {"motherboard_form_factors": ["Micro-ATX"], "max_gpu_length_mm": 250 + i % 150})),
        "cooler": many("cooler", 350, lambda i: ("K", {"cooler_type": "air", "supported_sockets": ["AM5"], "tdp_rating": 200, "height_mm": 150}))}
    start = time.perf_counter()
    result = Optimizer(pool, Wish(Decimal(150000))).solve(lambda items: evaluate(Context(items)))
    assert result.plans and time.perf_counter() - start < 3


def test_used_parts_only_when_asked(market, shop, sync):
    used = [RawListing(external_id=f"u{i}", title=t, price=str(p), category="gpu", availability="in_stock", condition="used", brand=b,
                       specs={"length_mm": "242"}) for i, (t, p, b) in enumerate((
                           ("Palit GeForce RTX 5070 12GB", 60000, "Palit"), ("MSI GeForce RTX 3060 12GB", 17000, "MSI")))]
    sync(shop("beta", integration_config={"trusted_names": True}), used)
    clear_cache()
    new = ask(market, 75000)["plans"][-1]
    assert all(x["offer"]["condition"] == "new" for x in new["evaluation"]["lines"])
    best = ask(market, 75000, used=True)["plans"][-1]
    card = next(x for x in best["evaluation"]["lines"] if x["product"]["category"] == "gpu")
    assert "3060" in card["product"]["name"] and card["offer"]["condition"] == "used" and card["pinned"]
    assert float(best["evaluation"]["total_kgs"]) <= 75000
    assert any("б/у" in p["reason"] for p in best["parts"])
    # The catalogue price stays the price of a new one.
    item = next(p for p in market.get("/api/v1/products?category=gpu").json()["items"] if "5070" in p["name"])
    assert item["best_offer"]["condition"] == "new" and item["best_offer"]["price_kgs"] == "95000.00"


def test_fans_are_added_only_when_the_case_is_known_to_lack_them(market, shop, sync):
    for p in ask(market, 130000)["plans"]:
        assert "fan" not in names(p)
        assert "магазин не указал" in next(x["reason"] for x in p["parts"] if "корпус" in x["reason"])
    rows = [RawListing(external_id="k", title="Zalman Bare Case", price="3000", category="case", brand="Zalman", availability="in_stock",
                       specs={"motherboard_form_factors": "ATX,Micro-ATX", "max_gpu_length_mm": "350", "max_cooler_height_mm": "170", "psu_form_factors": "ATX",
                              "fans_included": "0", "fan_slots_120": "6"}),
            RawListing(external_id="f", title="DEXP DX120 Fan", price="250", category="fan", brand="DEXP", availability="in_stock", specs={"size_mm": "120", "connector": "3 pin"}),
            RawListing(external_id="m", title="Ardor CL12 Molex", price="199", category="fan", brand="Ardor Gaming", availability="in_stock", specs={"size_mm": "120", "connector": "Molex"})]
    sync(shop("beta", integration_config={"trusted_names": True}), rows)
    clear_cache()
    plan = ask(market, 130000)["plans"][-1]
    assert names(plan)["case"] == "Zalman Bare Case" and "DX120" in names(plan)["fan"]
    fan = next(x for x in plan["evaluation"]["lines"] if x["product"]["category"] == "fan")
    assert fan["quantity"] >= 2 and float(plan["evaluation"]["total_kgs"]) <= 130000
    assert not [f for f in plan["evaluation"]["compatibility"]["findings"] if f["rule"] == "case_airflow" and f["status"] != "compatible"]
