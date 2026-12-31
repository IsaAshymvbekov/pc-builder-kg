"""Real lines from the review queue of 2026-12-31: Enter.kg, G-SHOP, DNS, Delta."""
import pytest

from app.catalog.sameness import essence, same
from app.integrations.base import RawListing
from app.integrations.manual.adapter import ManualAdapter


def item(category, title, brand=None, mpn=None, **specs):
    return ManualAdapter().normalize_product(RawListing(
        external_id="1", title=title, price="1000", category=category, brand=brand, mpn=mpn, specs={k: str(v) for k, v in specs.items()}))


def print_of(category, title, brand=None, mpn=None, **specs):
    n = item(category, title, brand, mpn, **specs)
    return essence(n.category, n.brand, title, n.specs, n.raw.mpn)


def product_of(category, title, brand=None, mpn=None, **specs):
    """As it is stored: under its tidy name."""
    n = item(category, title, brand, mpn, **specs)
    return essence(n.category, n.brand, n.model, n.specs, n.raw.mpn)


SAME = [
    ("cpu", ("CPU Intel Core i3-14100 (LGA1700, 4 Cores/8 Threads, 3.5-4.7GHz, 12MB Cache L3, Raptor Lake-R, TDP 110W)",), ("Intel Core i3-14100",)),
    ("cpu", ("Процессор AMD Ryzen 5 7500F OEM", "AMD", "100-000000597"), ("AMD CPU RYZEN 5 7500F",)),
    ("cpu", ("CPU AMD Ryzen 7 9800X3D (AM5, 8 Cores/16 Threads 4.7–5.2GHz, 96MB Cache-L3, Graphics AMD Radeon2*2200GHz, TDP 120W) Tray",), ("AMD Ryzen 7 9800X3D",)),
    ("gpu", ("MSI GeForce RTX 5070 Ventus 3X OC, серый", "MSI", "G5070-12V3C"), ("Видеокарта MSI GeForce RTX 5070 VENTUS 3X OC [RTX 5070 12G VENTUS 3X OC]", "MSI", "RTX 5070 12G VENTUS 3X OC")),
    ("gpu", ("MSI GeForce RTX 5060 Ti Ventus 2X White Plus 16 ГБ", "MSI", "G506T16V2WP"), ("MSI GeForce RTX 5060 Ti 16G VENTUS 2X WHITE PLUS",)),
    ("motherboard", ("MB LGA1851 GIGABYTE B860M GAMING X WIFI6E,4xDDR5,7xUSB,mATX,2xM.2, 4xSATA, 2PCIe16x, HDMI,DP,WiFi",), ("Gigabyte B860M Gaming X WIFI6E",)),
    ("motherboard", ("ASUS ROG STRIX Z890-H GAMING WIFI (ATX, LGA1851, Intel Z890, 4x DDR5 9066+MHz(OC), 3x PCIe x16)",), ("ASUS ROG STRIX Z890-H GAMING WIFI",)),
    ("ram", ("DDR5 64GB (2x32GB) PC-41600 (5200MHz) KINGSTON FURY BEAST BLACK KF552C40BBK2-64",), ("Kingston FURY Beast Black DDR5 64 ГБ (2x32) 5200 МГц", "Kingston")),
    ("ram", ("Оперативная память DDR4 8GB PC-28800 [3600] Zeppelin", None, None, 3600), ("Zeppelin DDR4 8 ГБ 3600 МГц",)),
    ("ssd", ("ADATA LEGEND 710 256 ГБ", "ADATA", "ALEG-710-256GCS"), ("ADATA M.2 SSD 256GB LEGEND 710",)),
    ("ssd", ("1000 ГБ M.2 NVMe накопитель ADATA XPG MARS 980 PRO [SMAR-980P-1TCI]", "XPG (ADATA)", "SMAR-980P-1TCI"), ("ADATA XPG MARS 980 PRO 1 ТБ", "ADATA", "SMAR-980P-1TCI")),
    ("ssd", ("SSD HIKVISION HS-SSD-C100 120GB TLC 2,5\"\" SATAIII",), ("Hikvision C100 120 ГБ",)),
    ("hdd", ("Hikvision 2TB 5400prm 128MB DS20HKVS-VX1 SATA3",), ("Hikvision DS20HKVS-VX1 2 ТБ",)),
    ("hdd", ("Жесткий диск HDD 10TB, Western Digital Ultrastar DC HA340, 7200rpm, 512MB Cache, SATAIII",), ("WD Ultrastar DC HA340 10 ТБ",)),
    ("psu", ("Блок питания DEEPCOOL GamerStorm PF500X [R-PF500X-HD0B-WGEU] черный", "GamerStorm (DEEPCOOL)", "R-PF500X-HD0B-WGEU"), ("DeepCool GamerStorm PF500X, чёрный",)),
    ("psu", ("MSI MAG A500DN 500W 80 PLUS White, чёрный", "MSI"), ("MSI MAG A500DN",)),
    ("psu", ("PCCOOLER P5-YK650-B1F 650W, чёрный", "PCCooler", "P5-YK650-B1FWBK1-EU"), ("PCCooler 650W P5-YK650-B1F, 80PLUS BRONZE, Active PFC, 135mm Fan",)),
    ("psu", ("Блок питания Cougar BXM 850W [31BX085.0001P] оранжевый, черный", "Cougar", "31BX085.0001P"), ("Cougar BXM 850W, чёрный",)),
    ("case", ("SIGMA SX-C5017, чёрный",), ("Sigma SX-C5017 Black",)), ("case", ("PCCOOLER MA100 MESH, чёрный",), ("PCCooler MA100 MESH BK",)),
    ("cooler", ("Кулер для процессора Ocypus Delta A62 EXS WH [Delta-A62-WH1NNWN00S-GL] белый", "Ocypus"), ("Ocypus Delta A62 EXS, белый",)),
    ("cooler", ("PCCOOLER RZ400 V2, чёрный",), ("PCCooler RZ400 V2",)),
    ("cooler", ("Система охлаждения Thermalright Core Matrix 240 Vision Argb черная", "Thermalright"), ("Thermalright Core Matrix 240 Vision ARGB, чёрный",)),
    ("fan", ("Вентилятор DEXP DX92NFDB черный", "DEXP", None, 92), ("DEXP DX92NFDB 92 мм черный",)),
    ("fan", ("Вентилятор MONTECH AX 140 PWM белый", "Montech", None, 140), ("Montech AX 140 PWM 140 мм белый",)),
]
DIFFERENT = [
    ("cpu", ("Intel Core i5-12400F",), ("Intel Core i5-12400",)), ("cpu", ("AMD Ryzen 7 9800X3D",), ("AMD Ryzen 7 7800X3D",)),
    ("cpu", ("AMD Ryzen 5 7600 BOX",), ("AMD Ryzen 5 7600 OEM",)), ("cpu", ("Intel Core Ultra 7 270K Plus",), ("Intel Core Ultra 7 270K",)),
    ("gpu", ("MSI GeForce RTX 5060 Ventus 2X OC V1, серый",), ("MSI GeForce RTX 5060 8G VENTUS 3X OC PCI-E 5.0",)),
    ("gpu", ("MSI GeForce RTX 5060 8G SHADOW 2X OC",), ("MSI GeForce RTX 5060 8G SHADOW 2X",)),
    ("gpu", ("MSI GeForce RTX 5060 Ti 8 ГБ Ventus 2X OC",), ("MSI GeForce RTX 5060 Ti 16 ГБ Ventus 2X OC",)),
    ("gpu", ("MSI GeForce RTX 5060 Ti Ventus 2X OC",), ("MSI GeForce RTX 5060 Ti 16 ГБ Ventus 2X OC",)),
    ("gpu", ("MSI GeForce RTX 5060 Ti 8 ГБ Ventus 2X OC White Plus",), ("MSI GeForce RTX 5060 Ti 8 ГБ Ventus 2X OC Plus",)),
    ("gpu", ("Palit GeForce RTX 5070 Infinity 3",), ("Palit GeForce RTX 5070 Ti Infinity 3",)),
    ("motherboard", ("MSI PRO B760M-E DDR4",), ("MSI PRO B760M-E DDR5",)), ("motherboard", ("MSI PRO B760M-A WIFI DDR4",), ("MSI PRO B760M-A WIFI mATX",)),
    ("motherboard", ("MSI PRO H610M-S DDR4 II",), ("MSI H610M-S DDR4",)), ("motherboard", ("ASUS PRIME H610M-F D4 R2.0 (mATX, LGA1700)",), ("ASUS PRIME H610M-F D4",)),
    ("ssd", ("SSD HIKSEMI (HIKVISION) HS-SSD-WAVE(S) 256GB TLC",), ("HIKSEMI Wave (P) 256 ГБ",)),
    ("cooler", ("DEEPCOOL AK400 ZERO DARK, чёрный",), ("DEEPCOOL AK400 ZERO DARK+, чёрный",)),
    ("motherboard", ("Gigabyte Z890 A ELITE WIFI7 +",), ("Gigabyte Z890 A Elite WIFI7",)),
    ("ram", ("DDR5 16GB PC-44800 (5600MHz) KINGSTON FURY BEAST RGB EXPO KF556C36BBEA-16",), ("Kingston FURY Beast RGB DDR5 16 ГБ 5600 МГц",)),
    ("ram", ("Оперативная память DDR5 16GB HIKVISION HIKSEMI FUTURE 6000MHz, 288 Pin HSC516U60C2",), ("Hikvision DDR5 16GB HSC516U60C4 6000MHz",)),
    ("ram", ("Kingston FURY Beast Black DDR5 32 ГБ (2x16) 6000 МГц",), ("Kingston FURY Beast Black DDR5 32 ГБ 6000 МГц",)),
    ("ssd", ("INDILINX 240 ГБ SATA", "INDILINX", "IND-S325S"), ("INDILINX 120 ГБ SATA", "INDILINX", "IND-S325S")),
    ("ssd", ("ADATA LEGEND 960 MAX 2 ТБ",), ("ADATA SSD LEGEND 960 2TB",)),
    ("hdd", ("Seagate 2TB 7200rpm 128MB Enterprise ST2000NM0055 SATAII/SATAIII",), ("Seagate Enterprise 2 ТБ",)),
    ("psu", ("MSI PRO A1000PL PCIE5 1000W, чёрный",), ("MSI PRO A850PL PCIE5",)),
    ("case", ("PCCOOLER MA100 MESH, чёрный",), ("PCCooler MA100 MESH WH",)), ("case", ("Корпус SIGMA SX-8029B(Mesh) (ATX, 1xUSB 3.0)",), ("Sigma SX-8025 (БЕЗ ВЕНТИЛЯТОРОВ В КОМПЛЕКТЕ)",)),
    ("cooler", ("Кулер для процессора ID-COOLING SE-224-XTS ARGB черный",), ("ID-Cooling SE-224-XTS ARGB WHITE",)),
    ("cooler", ("DEEPCOOL THETA-9, чёрный",), ("DeepCool THETA-16 PWM",)), ("cooler", ("PCCooler R200, чёрный",), ("PCCooler R200 WH",)),
    ("fan", ("Вентилятор ID-Cooling AM-120-ARGB-W белый",), ("ID-Cooling AM-120-W 120 мм белый",)),
    ("ram", ("Без бренда DDR5 16 ГБ 5600 МГц", "Без бренда"), ("Без бренда DDR5 16 ГБ 5600 МГц", "Без бренда")),
]


def _args(category, row):
    title, brand, mpn, extra = (*row, None, None, None)[:4]
    key = {"ram": "speed_mhz", "fan": "size_mm"}.get(category)
    return (category, title, brand, mpn), {key: extra} if extra else {}


@pytest.mark.parametrize("category,a,b", SAME)
def test_one_thing_under_two_names(category, a, b):
    for x, y in ((a, b), (b, a)):
        (p, kp), (q, kq) = _args(category, x), _args(category, y)
        left, right = print_of(*p, **kp), product_of(*q, **kq)
        assert same(left, right), (left, right)


@pytest.mark.parametrize("category,a,b", DIFFERENT)
def test_siblings_stay_apart(category, a, b):
    for x, y in ((a, b), (b, a)):
        (p, kp), (q, kq) = _args(category, x), _args(category, y)
        assert not same(print_of(*p, **kp), product_of(*q, **kq)), (print_of(*p, **kp), product_of(*q, **kq))


@pytest.mark.parametrize("category,title,brand,name", [
    ("cpu", "CPU Intel Core i3-14100 (LGA1700, 4 Cores/8 Threads, 3.5-4.7GHz, TDP 110W)", None, "Intel Core i3-14100"),
    ("gpu", "Zotac RTX 5080 GAMING GeForce RTX 5080 AMP Extreme INFINITY 16GB GDDR7, Engine clock 2670MHz, 256Bit, 3xDP, HDMI", None, "Zotac GeForce RTX 5080 AMP Extreme INFINITY 16GB"),
    ("motherboard", "MB AM5 GIGABYTE B850 EAGLE WIFI6E,4xDDR5,15xUSB,ATX,2xM.2,4PCIe16x,DP HDMI WiFi", None, "Gigabyte B850 EAGLE WIFI6E"),
    ("ram", "DDR5 64GB (2x32GB) PC-41600 (5200MHz) KINGSTON FURY BEAST BLACK KF552C40BBK2-64", None, "Kingston FURY BEAST BLACK KF552C40BBK2-64 DDR5 64 ГБ (2x32) 5200 МГц"),
    ("ssd", "1000 ГБ M.2 NVMe накопитель ADATA XPG MARS 980 PRO [SMAR-980P-1TCI]", "XPG (ADATA)", "ADATA XPG MARS 980 PRO 1 ТБ"),
    ("hdd", "Hikvision 2TB 5400prm 128MB DS20HKVS-VX1 SATA3", None, "Hikvision DS20HKVS-VX1 2 ТБ"),
    ("cooler", "MSI MAG CORELIQUID A15 360, LGA 1700/1851/AM5/AM4, pump 3400RPM, 3*120mm FAN, TDP 350W", None, "MSI MAG CORELIQUID A15 360"),
    ("cpu", "AMD Ryzen 9 9950X / 4.3-5.7GHz", None, "AMD Ryzen 9 9950X"), ("cpu", "Intel LGA1151v2 Core i3-8100 3.6GHz", None, "Intel Core i3-8100"),
    ("ram", "TeamGroup Delta RGB чёрный DDR5 32 ГБ (2x16) 5600 МГц", None, "TeamGroup Delta RGB DDR5 32 ГБ (2x16) 5600 МГц, чёрный"),
    ("psu", "Блок питания DEEPCOOL GamerStorm PQ1000G WH белый", "GamerStorm (DEEPCOOL)", "DeepCool GamerStorm PQ1000G WH, белый"),
    ("ram", "Оперативная память DDR5 16GB ADDLINK Spider P5 5600MHz, 1.1V, CL46, 288-Pin UDIMM, Desktop, PMIC, Поддержка Intel and AMD Platforms, BLACK", None, "Addlink Spider P5 BLACK DDR5 16 ГБ 5600 МГц"),
    ("hdd", "Toshiba 1 ТБ 3,5\"", None, "Toshiba 1 ТБ"),
    ("case", "Fractal Design Torrent RGB, белый", None, "Fractal Design Torrent RGB, белый"), ("psu", "PCCooler 650W P5-YK650-B1F, 80PLUS BRONZE, Active PFC, 135mm Fan", None, "PCCooler 650W P5-YK650-B1F"),
    ("gpu", "ASUS GeForce RTX 5080 TUF Gaming BTF OC Edition, чёрный", None, "ASUS GeForce RTX 5080 TUF Gaming BTF OC Edition, чёрный")])
def test_readable_names(category, title, brand, name):
    n = item(category, title, brand)
    assert f"{n.brand} {n.model}" == name
