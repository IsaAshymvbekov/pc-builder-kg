"""Requirement 1: one product, many shops, many prices."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

from app.integrations.base import IntegrationError, ListingError
from app.models import Build, ParserError, PriceHistory, Product, ProductOffer
from app.services.offers import OfferService
from app.services.products import ProductService
from tests.conftest import gpu


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_product_has_no_price_or_stock_columns():
    cols = {c.key for c in inspect(Product).columns}
    assert not [c for c in cols if "price" in c or "avail" in c or "store" in c]


def test_same_card_in_three_shops_is_one_product(db, shop, sync, client):
    for slug, price in (("alpha", "31 500"), ("beta", "29 900,00"), ("gamma", "33000")):
        sync(shop(slug), [gpu(price=price)])
    assert count(db, Product) == 1 and count(db, ProductOffer) == 3
    card = client.get("/api/v1/products").json()["items"][0]
    assert card["best_offer"]["store_name"] == "Beta"
    assert card["offer_prices"] == ["29900.00", "31500.00", "33000.00"]


def test_two_cards_on_the_same_chip_stay_apart(db, shop, sync):
    sync(shop(), [gpu("1"), gpu("2", title="ASUS Dual RTX 4060 O8G", brand="ASUS", mpn="90YV0JC0-M0NA00"),
                  gpu("3", title="MSI RTX 4060 GAMING X 8G", mpn="912-V516-006")])
    assert count(db, Product) == 3


def test_offer_cannot_be_matched_without_product(db, shop):
    db.add(ProductOffer(store_id=shop().id, external_product_id="x", raw_title="x", raw_data={}, price_kgs=1,
                        match_status="matched"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_name_only_listing_goes_to_review_not_merge(db, shop, sync, client):
    sync(shop(), [gpu()])
    run = sync(shop("beta"), [gpu(mpn=None, title="MSI RTX 4060 VENTUS 8GB", price="1000")])
    assert run.sent_to_review == 1 and count(db, Product) == 1
    offer = db.scalar(select(ProductOffer).where(ProductOffer.match_status == "needs_review"))
    assert offer.product_id is None and offer.candidates[0].product.brand == "MSI"
    assert client.get("/api/v1/products").json()["items"][0]["best_offer"]["price_kgs"] == "30000.00"


def test_exact_model_without_code_matches(db, shop, sync):
    sync(shop(), [gpu()])
    sync(shop("beta"), [gpu(mpn=None, title="MSI RTX 4060 Ventus 2X Black 8GB OC")])
    assert db.scalars(select(ProductOffer.match_method).order_by(ProductOffer.created_at)).all() == [
        "new_product", "brand_model"]


def test_ti_never_matches_plain(db, shop, sync):
    sync(shop(), [gpu()])
    run = sync(shop("beta"), [gpu(mpn=None, title="MSI RTX 4060 Ti VENTUS 2X BLACK 8G OC",
                                  specs={"gpu_chip": "RTX 4060 Ti"})])
    assert run.sent_to_review == 1


def test_same_code_with_contradicting_specs_is_reviewed(db, shop, sync):
    sync(shop(), [gpu()])
    run = sync(shop("beta"), [gpu(specs={"vram_gb": "16"})])
    assert run.sent_to_review == 1
    offer = db.scalar(select(ProductOffer).where(ProductOffer.match_status == "needs_review"))
    assert "vram_gb" in offer.match_reason


def test_shop_article_is_not_used_for_matching(db, shop, sync):
    sync(shop(), [gpu(sku="100500")])
    sync(shop("beta"), [gpu(sku="100500", title="MSI RTX 4070 GAMING", mpn="912-V513-001",
                            specs={"gpu_chip": "RTX 4070"})])
    assert count(db, Product) == 2


def test_human_decision_survives_next_sync(db, shop, sync):
    sync(shop(), [gpu()])
    beta, row = shop("beta"), dict(mpn=None, title="MSI RTX 4060 VENTUS 8GB")
    sync(beta, [gpu(**row)])
    product = db.scalar(select(Product))
    offer = db.scalar(select(ProductOffer).where(ProductOffer.store_id == beta.id))
    OfferService(db).resolve_match(offer.id, product.id)
    db.commit()
    sync(beta, [gpu(price="28000", **row)])
    db.refresh(offer)
    assert offer.product_id == product.id and offer.price_kgs == 28000


def test_history_only_on_change(db, shop, sync):
    s = shop()
    for price in ("30000", "30000", "29000"):
        sync(s, [gpu(price=price)])
    assert db.scalars(select(PriceHistory.price_kgs).order_by(PriceHistory.recorded_at)).all() == [30000, 29000]


def test_missing_product_needs_three_strikes(db, shop, sync):
    s = shop()
    sync(s, [gpu()])
    for n in range(1, 4):
        sync(s, [])
        o = db.scalar(select(ProductOffer))
        assert (o.missed_checks, o.is_active) == (n, n < 3)
    assert count(db, Product) == 1 and o.availability_status == "out_of_stock"
    sync(s, [gpu()])
    db.refresh(o)
    assert o.is_active and o.missed_checks == 0


def test_source_failure_does_not_count_as_missing(db, shop, sync):
    s = shop()
    sync(s, [gpu()])
    run = sync(s, [], fail=IntegrationError("timeout"))
    o = db.scalar(select(ProductOffer))
    assert run.status == "failed" and o.missed_checks == 0 and o.is_active


def test_mass_disappearance_is_treated_as_breakage(db, shop, sync):
    s = shop()
    rows = [gpu(str(i), mpn=f"CODE-{i:05}", title=f"MSI Card {i}{i}{i}") for i in range(12)]
    sync(s, rows)
    run = sync(s, rows[:2])
    assert "сбой" in run.note
    assert db.scalar(select(func.max(ProductOffer.missed_checks))) == 0


def test_bad_rows_do_not_stop_the_run(db, shop, sync):
    run = sync(shop(), [ListingError("broken"), gpu("1", price="договорная"), gpu("2", currency="USD"), gpu("3")])
    assert (run.status, run.errors_count, run.offers_created) == ("failed", 3, 1) or run.status == "partial"
    assert count(db, ParserError) == 3 and count(db, ProductOffer) == 1


def test_stale_and_used_prices_never_become_the_price(db, shop, sync, client):
    sync(shop(), [gpu(price="30000")])
    old = shop("beta")
    sync(old, [gpu(price="10000")])
    o = db.scalar(select(ProductOffer).where(ProductOffer.store_id == old.id))
    o.last_checked_at = datetime.now(UTC) - timedelta(hours=30)
    db.commit()
    sync(shop("gamma"), [gpu(price="9000", condition="б/у")])
    p = client.get("/api/v1/products").json()["items"][0]
    assert p["best_offer"]["price_kgs"] == "30000.00" and p["offers_total"] == 3
    assert client.get("/api/v1/products?price_max=20000").json()["total"] == 0
    offers = client.get(f"/api/v1/products/{p['slug']}/offers").json()
    assert {x["freshness"] for x in offers if x["store_name"] == "Beta"} == {"stale"}


def test_merge_moves_offers_and_keeps_old_link(db, shop, sync, client):
    sync(shop(), [gpu()])
    sync(shop("beta"), [gpu(mpn="OTHER-CODE-1", title="MSI RTX 4060 V2X", price="29000")])
    a, b = db.scalars(select(Product).order_by(Product.created_at)).all()
    saved = client.post("/api/v1/builds", json={"items": [{"product_id": str(b.id)}]}).json()
    ProductService(db).merge(b.id, a.id)
    db.commit()
    r = client.get(f"/api/v1/products/{b.slug}").json()
    assert r["id"] == str(a.id) and len(r["offers"]) == 2
    shared = client.get(f"/api/v1/builds/shared/{saved['share_token']}").json()
    assert shared["evaluation"]["lines"][0]["product"]["id"] == str(a.id)
    assert count(db, Build) == 1


def test_money_is_exact(db, shop, sync, client):
    sync(shop(), [gpu(price="0,10")])
    p = client.get("/api/v1/products").json()["items"][0]
    assert Decimal(p["best_offer"]["price_kgs"]) == Decimal("0.10")


def test_same_name_with_another_code_is_one_card(db, shop, sync):
    """Makers use several code systems for one card, so an equal name and equal specs decide."""
    from tests.conftest import gpu
    first = sync(shop("one"), [gpu("1", mpn="912-V516-012")])
    second = sync(shop("two"), [gpu("2", mpn="G5060-8V2C"), gpu("3", mpn="G5060-8V2CW", title="MSI GeForce RTX 4060 VENTUS 2X WHITE 8G OC")])
    assert (first.products_created, second.products_created, second.sent_to_review) == (1, 1, 0)


def test_tidy_joins_what_was_stored_apart_and_respects_people(db, shop, sync):
    from app.services.offers import OfferService
    from app.services.tidy import tidy
    from tests.conftest import gpu
    trusted = {"trusted_names": True}
    a, b = shop("one", integration_config=trusted), shop("two", integration_config=trusted)
    cpu = dict(category="cpu", brand="AMD", mpn=None, specs={"socket": "AM5"})
    sync(a, [gpu("1", title="AMD Ryzen 5 7500F", **cpu), gpu("2", title="AMD Ryzen 7 7700", **cpu), gpu("9", title="ASUS GeForce RTX 5060 Dual OC", brand="ASUS", mpn=None, specs={})])
    sync(b, [gpu("3", title="CPU AMD RYZEN 5 7500F (AM5, 6 Cores/12 Threads)", **cpu), gpu("4", title="AMD Ryzen 7 7700", **cpu)])
    assert count(db, Product) == 3  # recognised at once
    offers = OfferService(db)
    three = db.scalar(select(ProductOffer).where(ProductOffer.external_product_id == "3"))
    four = db.scalar(select(ProductOffer).where(ProductOffer.external_product_id == "4"))
    # As older versions of the program left them: a twin under a long name, and an offer in the queue.
    twin = offers.products.create(category="cpu", brand="AMD", model="CPU RYZEN 5 7500F (AM5, 6 Cores/12 Threads)", specs={"socket": "AM5"})
    three.product_id = twin.id
    offers.unlink(four.id)
    db.commit()
    report = tidy(db)
    db.expire_all()
    assert report["merged"] == 1 and three.product.name == "AMD Ryzen 5 7500F"
    assert four.match_status == "needs_review"  # a person separated it, so the program does not argue
    assert tidy(db)["merged"] == 0
    four.match_reason = "Есть похожие товары, точного совпадения нет"
    db.commit()
    assert tidy(db)["resolved"] == 1 and four.product.name == "AMD Ryzen 7 7700"


def test_one_bad_line_does_not_stop_the_rest(db, shop, sync, monkeypatch):
    from app.services.tidy import tidy
    from tests.conftest import gpu
    store = shop("one")
    cpu = dict(category="cpu", brand="AMD", mpn=None, specs={"socket": "AM5"})
    sync(store, [gpu("1", title="AMD Ryzen 5 7500F", **cpu), gpu("2", title="AMD Ryzen 7 7700", **cpu), gpu("3", title="Адаптер для SSD 2242", mpn=None)])
    store.integration_config = {"trusted_names": True}
    db.commit()
    from app.services import offers
    real = offers.OfferService.renormalize

    def broken(self, offer, **kw):
        if offer.external_product_id == "1":
            raise TypeError("неожиданное значение")
        return real(self, offer, **kw)
    monkeypatch.setattr(offers.OfferService, "renormalize", broken)
    report = tidy(db)
    db.expire_all()
    by = {o.external_product_id: o for o in db.scalars(select(ProductOffer))}
    assert (report["resolved"], report["left"]) == (2, 1)
    assert by["2"].match_status == "matched" and by["3"].match_status == "rejected"
    assert by["1"].match_reason == "Не удалось разобрать: TypeError: неожиданное значение"


def test_siblings_with_a_borrowed_code_part_ways(db, shop, sync):
    """DNS gives "Eagle ICE" the code of "Eagle", and sells one processor boxed and loose."""
    from app.services.tidy import tidy
    from tests.conftest import gpu
    trusted = {"trusted_names": True}
    a, b = shop("one", integration_config=trusted), shop("two", integration_config=trusted)
    vga = dict(brand="Gigabyte", mpn="GVN506TEAGLE8", specs={"gpu_chip": "RTX 5060 Ti", "vram_gb": "8"})
    cpu = dict(category="cpu", brand="Intel", specs={"socket": "LGA1851"}, mpn="BX80768225F")
    sync(a, [gpu("1", title="GIGABYTE GeForce RTX 5060 Ti EAGLE OC", **vga), gpu("2", title="GIGABYTE GeForce RTX 5060 Ti EAGLE ICE OC", **vga),
             gpu("3", title="Процессор Intel Core Ultra 5 225F OEM", **cpu), gpu("4", title="Процессор Intel Ultra 5-225F BOX", **cpu)])
    assert count(db, Product) == 4
    sync(b, [gpu("5", title="Gigabyte GeForce RTX 5060 Ti Eagle OC, чёрный", **{**vga, "mpn": None})])
    offers = {o.external_product_id: o for o in db.scalars(select(ProductOffer))}
    assert offers["5"].product_id == offers["1"].product_id
    # As the earlier version stored it: ICE on the card of the plain one.
    offers["2"].product_id, offers["2"].match_method = offers["1"].product_id, "mpn"
    db.commit()
    first, second = tidy(db), tidy(db)
    db.expire_all()
    assert (first["split"], first["resolved"], second["split"]) == (1, 1, 0)
    assert offers["2"].product_id != offers["1"].product_id and "ICE" in offers["2"].product.name
    assert offers["1"].product.name == "Gigabyte GeForce RTX 5060 Ti Eagle OC, чёрный"  # the calmer of two names


def test_queue_with_numbers_in_new_cards(db, shop, sync):
    """A card made a moment ago holds plain numbers, one from the database holds Decimals."""
    from app.services.tidy import tidy
    from tests.conftest import gpu
    store = shop("one")
    ssd = dict(category="ssd", brand="Hikvision", mpn=None)
    sync(store, [gpu(str(i), title=f"SSD HIKVISION HIKSEMI HS-SSD-WAVE({x}) {c}GB", specs={"capacity_gb": str(c)}, **ssd) for i, (x, c) in enumerate((("S", 256), ("P", 256), ("S", 512)))])
    store.integration_config = {"trusted_names": True}
    db.commit()
    assert tidy(db)["left"] == 0
    assert sorted(p.name for p in db.scalars(select(Product))) == ["Hikvision WAVE(P) 256 ГБ", "Hikvision WAVE(S) 256 ГБ", "Hikvision WAVE(S) 512 ГБ"]
