"""Isolated demo data for UI work. Brands (except CPUs), shops and prices are invented.

Runs through the real import pipeline. Everything is flagged is_demo: the site shows a banner, demo
offers never match real products, and `clear-demo` removes all of it. Refused in production.
"""
import random
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select, update

from app.core.config import get_settings
from app.integrations.base import RawListing
from app.integrations.manual.adapter import ManualAdapter
from app.models import BuildItem, Order, ParserRun, PriceHistory, Product, ProductOffer, Store
from app.services.offers import OfferService
from app.services.sync import SyncService

SHOPS = [("demo-a", "Демо-магазин А"), ("demo-b", "Демо-магазин Б"), ("demo-v", "Демо-магазин В")]


def _cpu(model, socket, c, t, base, boost, tdp, igpu, mem, cooler, price, power=None):
    s = dict(socket=socket, cores=c, threads=t, base_clock=base, boost_clock=boost, tdp=tdp,
             integrated_graphics=igpu, memory_types=mem, boxed_cooler=cooler)
    if power:
        s["max_power"] = power
    return "cpu", model.split()[0], model.split(" ", 1)[1], s, price


def _gpu(brand, chip, name, vendor, vram, mem, length, thick, power, psu, p8, p16, price):
    s = dict(gpu_chip=chip, gpu_vendor=vendor, vram_gb=vram, memory_type=mem, length_mm=length, board_power=power,
             recommended_psu=psu, pcie_8pin=p8, pcie_16pin=p16)
    if thick:
        s["thickness_mm"] = thick
    return "gpu", brand, f"{chip} {name}", s, price


def _mb(brand, model, socket, chipset, ff, mem, slots, maxgb, speed, m2, m2s, sata, eps, flash, price):
    return "motherboard", brand, model, dict(
        socket=socket, chipset=chipset, form_factor=ff, memory_type=mem, memory_slots=slots, max_memory_gb=maxgb,
        max_memory_speed=speed, m2_slots=m2, m2_sata_slots=m2s, sata_ports=sata, eps_8pin=eps,
        bios_flashback=flash), price


def _ram(brand, model, mem, cap, n, speed, cl, price):
    return "ram", brand, model, dict(memory_type=mem, module_format="DIMM", capacity_gb=cap, modules_count=n,
                                     speed_mhz=speed, latency=cl), price


def _psu(brand, model, w, eff, mod, eps, p8, p16, price, ff="ATX"):
    return "psu", brand, model, dict(wattage=w, efficiency_rating=eff, form_factor=ff, modularity=mod, eps_8pin=eps,
                                     pcie_8pin=p8, pcie_16pin=p16), price


def _case(brand, model, ffs, gpu, cooler, rads, price, psu="ATX"):
    s = dict(motherboard_form_factors=ffs, psu_form_factors=psu, max_gpu_length_mm=gpu, supported_radiators=rads)
    if cooler:
        s["max_cooler_height_mm"] = cooler
    return "case", brand, model, s, price


AM = "AM4,AM5"
INTEL = "LGA1700,LGA1851,LGA1200"
ITEMS = [
    _cpu("AMD Ryzen 5 5600", "AM4", 6, 12, 3.5, 4.4, 65, False, "DDR4", True, 9400),
    _cpu("AMD Ryzen 7 5700X", "AM4", 8, 16, 3.4, 4.6, 65, False, "DDR4", False, 14200),
    _cpu("AMD Ryzen 5 7600", "AM5", 6, 12, 3.8, 5.1, 65, True, "DDR5", True, 17900),
    _cpu("AMD Ryzen 7 7800X3D", "AM5", 8, 16, 4.2, 5.0, 120, True, "DDR5", False, 38500),
    _cpu("AMD Ryzen 7 9700X", "AM5", 8, 16, 3.8, 5.5, 65, True, "DDR5", False, 30900),
    _cpu("Intel Core i5-12400F", "LGA1700", 6, 12, 2.5, 4.4, 65, False, "DDR4,DDR5", True, 11300, 117),
    _cpu("Intel Core i5-14600K", "LGA1700", 14, 20, 3.5, 5.3, 125, True, "DDR4,DDR5", False, 24600, 181),
    _gpu("Tulpar", "RTX 4060", "Dual 8GB", "NVIDIA", 8, "GDDR6", 240, 42, 115, 550, 1, 0, 32900),
    _gpu("Barsbek", "RTX 4060", "Compact 8GB", "NVIDIA", 8, "GDDR6", 200, 40, 115, 550, 1, 0, 31500),
    _gpu("Tulpar", "RTX 4070 SUPER", "Triple 12GB", "NVIDIA", 12, "GDDR6X", 308, 52, 220, 650, 0, 1, 63900),
    _gpu("Barsbek", "RX 7600", "Dual 8GB", "AMD", 8, "GDDR6", 250, 44, 165, 550, 1, 0, 27800),
    _gpu("Barsbek", "RX 7800 XT", "Triple 16GB", "AMD", 16, "GDDR6", 320, None, 263, 700, 2, 0, 52400),
    _mb("Ala-Too", "B550M Plus", "AM4", "B550", "mATX", "DDR4", 4, 128, 4400, 2, 1, 4, 1, True, 9800),
    _mb("Ala-Too", "B650M WiFi", "AM5", "B650", "mATX", "DDR5", 4, 192, 6400, 2, 0, 4, 1, True, 14900),
    _mb("Kumtor", "X870 Pro", "AM5", "X870", "ATX", "DDR5", 4, 192, 8000, 4, 0, 4, 2, True, 29800),
    _mb("Kumtor", "B760M DDR4", "LGA1700", "B760", "mATX", "DDR4", 2, 64, 3200, 2, 1, 4, 1, False, 9900),
    _mb("Kumtor", "Z790 Prime DDR5", "LGA1700", "Z790", "ATX", "DDR5", 4, 192, 7200, 4, 1, 6, 2, True, 25400),
    _ram("Suusar", "Steppe DDR4 16GB 2x8 3200", "DDR4", 16, 2, 3200, 16, 3400),
    _ram("Suusar", "Steppe DDR4 32GB 2x16 3600", "DDR4", 32, 2, 3600, 18, 6300),
    _ram("Suusar", "Peak DDR5 32GB 2x16 6000", "DDR5", 32, 2, 6000, 30, 10900),
    _ram("Suusar", "Peak DDR5 16GB 1x16 5600", "DDR5", 16, 1, 5600, 40, 5200),
    ("ssd", "Naryn", "N1 NVMe 1TB", dict(form_factor="M.2", interface="NVMe", capacity_gb="1000", read_speed=5000,
                                         write_speed=4200), 6900),
    ("ssd", "Naryn", "N1 NVMe 2TB", dict(form_factor="M.2", interface="NVMe", capacity_gb="2000", read_speed=5000,
                                         write_speed=4400), 12400),
    ("ssd", "Naryn", "S1 SATA 480GB", dict(form_factor="2.5", interface="SATA", capacity_gb="480", read_speed=540,
                                           write_speed=480), 3100),
    ("hdd", "Naryn", "Archive 2TB", dict(form_factor="3.5", interface="SATA", capacity_gb="2000", rpm=7200), 6200),
    _psu("Toktogul", "Bronze 550", 550, "80+ Bronze", "Немодульный", 1, 2, 0, 4600),
    _psu("Toktogul", "Gold 750", 750, "80+ Gold", "Модульный", 2, 4, 1, 9900),
    _psu("Toktogul", "Gold 850", 850, "80+ Gold", "Модульный", 2, 4, 1, 12300),
    _case("Boz Ui", "Air Mesh", "ATX,mATX,Mini-ITX", 360, 170, "240,280,360", 6900),
    _case("Boz Ui", "Cube M", "mATX,Mini-ITX", 290, 160, "240", 4900),
    _case("Boz Ui", "Slim 200", "mATX,Mini-ITX", 230, None, "120", 3900),
    ("cooler", "Sary-Chelek", "Tower 120", dict(cooler_type="air", supported_sockets=f"{AM},{INTEL}", height_mm=155,
                                                tdp_rating=180), 2600),
    ("cooler", "Sary-Chelek", "Tower 140 Dual", dict(cooler_type="air", supported_sockets=f"{AM},{INTEL}",
                                                     height_mm=165, tdp_rating=250), 5400),
    ("cooler", "Sary-Chelek", "Liquid 240", dict(cooler_type="liquid", supported_sockets=f"{AM},{INTEL}",
                                                 radiator_size=240, tdp_rating=280), 9800),
    ("fan", "Sary-Chelek", "Breeze 120", dict(size_mm=120, connector="4-pin PWM"), 700),
    ("monitor", "Sary-Chelek", "View 24", dict(diagonal=23.8, resolution="1920x1080", refresh_rate=100,
                                                  panel="IPS"), 9200),
    ("monitor", "Sary-Chelek", "View 27 QHD", dict(diagonal=27, resolution="2560x1440", refresh_rate=180,
                                                  panel="IPS"), 19800),
]


def _listings(shop: int, rnd: random.Random):
    for n, (category, brand, model, specs, price) in enumerate(ITEMS):
        if shop and rnd.random() < 0.3:
            continue
        yield RawListing(
            external_id=f"{shop}-{n:03}", title=f"{brand} {model}", brand=brand, model=model, category=category,
            mpn=f"DEMO-{n:04}", price=str(round(price * (1 + rnd.uniform(-0.04, 0.09)) / 50) * 50),
            availability="in_stock" if rnd.random() > 0.08 else "out_of_stock",
            specs={k: str(v) for k, v in specs.items()} if not shop else {})
    if shop == 1:  # no maker's code and an incomplete name: must wait for a human
        yield RawListing(external_id="1-x1", title="Видеокарта Tulpar RTX 4060 8GB", brand="Tulpar", category="gpu",
                         price="33100", availability="in_stock")


class _Demo(ManualAdapter):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows

    def fetch_products(self):
        return iter(self.rows)


def seed(db):
    if get_settings().is_production:
        sys.exit("Демо-данные запрещены в production")
    clear(db)
    rnd, now = random.Random(7), datetime.now(UTC)
    for i, (slug, name) in enumerate(SHOPS):
        store = Store(slug=slug, name=name, status="active", integration_type="manual", integration_config={},
                      is_demo=True, fresh_hours=24, stale_hours=24 * 30)
        db.add(store)
        db.commit()
        SyncService(db).run(store, _Demo(list(_listings(i, rnd))), source="demo")
        for offer in db.scalars(select(ProductOffer).where(ProductOffer.store_id == store.id)):
            price = offer.price_kgs
            for days in sorted(rnd.sample(range(4, 88), rnd.randint(2, 5))):
                price = (price * Decimal(str(1 + rnd.uniform(-0.04, 0.05))) / 50).quantize(Decimal(1)) * 50
                db.add(PriceHistory(offer_id=offer.id, price_kgs=price, availability_status="in_stock",
                                    recorded_at=now - timedelta(days=days)))
        db.execute(update(ProductOffer).where(ProductOffer.store_id == store.id)
                   .values(last_checked_at=now - timedelta(hours=[1, 5, 40][i])))
        db.commit()
    # Fill gaps left by shops that had no stock, so every demo slot can be chosen.
    offers = OfferService(db)
    for offer in db.scalars(select(ProductOffer).join(Store).where(Store.slug == SHOPS[0][0])):
        offers.record_state(offer, offer.price_kgs, "in_stock", now)
    db.commit()
    print("Демо-данные загружены")


def clear(db):
    stores = select(Store.id).where(Store.is_demo)
    products = select(Product.id).where(Product.is_demo)
    opts = {"synchronize_session": False}
    db.execute(delete(BuildItem).where(BuildItem.product_id.in_(products)), execution_options=opts)
    db.execute(delete(ProductOffer).where(ProductOffer.store_id.in_(stores)), execution_options=opts)
    db.execute(delete(ParserRun).where(ParserRun.store_id.in_(stores)), execution_options=opts)
    db.execute(delete(Order).where(Order.store_id.in_(stores)), execution_options=opts)
    db.execute(delete(Product).where(Product.is_demo), execution_options=opts)
    db.execute(delete(Store).where(Store.is_demo), execution_options=opts)
    db.commit()
