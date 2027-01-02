"""End-to-end check in a real browser against a running stack with demo data.
usage: python e2e/flow.py [base_url] [screenshots_dir]   (ADMIN_EMAIL / ADMIN_PASSWORD for the admin part)"""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
PICKS = [("Процессор", "Ryzen 5 7600"), ("Материнская плата", "B650M"), ("Оперативная память", "2x16 6000"),
         ("Видеокарта", "RTX 4060 Dual"), ("SSD", "N1 1 ТБ"), ("Блок питания", "Gold 750"), ("Корпус", "Air Mesh"),
         ("Кулер", "Tower 120")]


def run(p, name, viewport):
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    page = b.new_page(viewport=viewport, locale="ru-RU")
    problems = []
    page.on("pageerror", lambda e: problems.append(f"pageerror {e}"))
    page.on("console", lambda m: m.type == "error" and "401" not in m.text and problems.append(f"console {m.text}"))
    page.on("dialog", lambda d: d.accept())

    def shot(tag, full=True):
        page.wait_for_load_state("networkidle")
        over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert over <= 0, f"{name}/{tag}: horizontal overflow {over}px"
        # Text painted in the page colour passes every DOM check, so look at the colours themselves.
        hidden = page.evaluate("""() => {
          const lum = c => { const v = document.createElement('canvas').getContext('2d'); v.fillStyle = c; v.fillRect(0,0,1,1);
            const [r,g,b] = [...v.getImageData(0,0,1,1).data].map(x => (x/=255) <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4); return .2126*r+.7152*g+.0722*b };
          const bg = e => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (!/, 0\\)|transparent/.test(c)) return c } return '#11131b' };
          return [...document.querySelectorAll('a,p,h1,h2,h3,li,td,th,dt,dd,span,button')].filter(e => e.offsetParent && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && !e.disabled)
            .filter(e => { const [a,b] = [lum(getComputedStyle(e).color), lum(bg(e))].sort((x,y) => y-x); return (a+.05)/(b+.05) < 4 }).map(e => e.textContent.slice(0,40)) }""")
        assert not hidden, f"{name}/{tag}: low contrast {hidden[:5]}"
        if OUT:
            page.screenshot(path=f"{OUT}/{name}-{tag}.png", full_page=full)

    page.goto(BASE); expect(page.get_by_role("heading", level=1)).to_be_visible(); page.wait_for_load_state("networkidle"); shot("home")
    expect(page.get_by_role("region", name="Готовые сборки").get_by_role("button", name=re.compile("^Открыть в конфигураторе")).first).to_be_visible()
    expect(page.get_by_role("region", name="Топовые видеокарты").get_by_role("listitem").first).to_contain_text("4070 SUPER")
    # Budget first: from the home page to a build in the configurator.
    expect(page.get_by_text("© 2026 PC Builder KG")).to_be_visible()
    page.get_by_label("Сколько готовы потратить?").fill("120000"); page.get_by_role("button", name="Подобрать ПК").click()
    page.wait_for_url("**/auto-build?budget=120000")
    expect(page.get_by_role("button", name=re.compile("^Открыть в конфигураторе")).first).to_be_visible(); shot("auto")
    page.locator("details summary").first.click()
    expect(page.get_by_text(re.compile("^Подходит для игр")).first).to_be_visible()
    page.get_by_text("Офис и учёба").click(); page.get_by_role("button", name="Подобрать", exact=True).click()
    page.wait_for_url("**purpose=office**")
    page.get_by_label("Бюджет").fill("20000"); page.get_by_role("button", name="Подобрать", exact=True).click()
    expect(page.get_by_text(re.compile("не получится"))).to_be_visible(); shot("auto-low")
    # A monitor is paid from the same budget and lands in the configurator.
    page.goto(f"{BASE}/auto-build?budget=150000"); page.get_by_label("Нужен и монитор").check(); page.get_by_label("Чёткость монитора").select_option("1440p"); page.get_by_label("Плавность монитора").select_option("144"); page.get_by_role("button", name="Подобрать", exact=True).click()
    expect(page.get_by_text("Монитор уже в цене").first).to_be_visible(); expect(page.get_by_text("View 27 QHD").first).to_be_visible(); shot("auto-monitor")
    page.goto(f"{BASE}/auto-build?budget=120000")
    page.get_by_role("button", name=re.compile("^Открыть в конфигураторе")).first.click(); page.wait_for_url("**/builder")
    expect(page.get_by_role("button", name=re.compile("^Убрать .*Ryzen|^Убрать .*Core")).first).to_be_visible()
    page.get_by_role("button", name="Начать заново").click()
    page.goto(f"{BASE}/builder")
    for slot, product in PICKS:
        page.get_by_role("link", name=f"Выбрать: {slot}").click()
        page.wait_for_url("**/catalog/**")
        if slot == "Видеокарта":
            shot("picker", full=False)
        page.get_by_role("button", name=re.compile(f"^В сборку: .*{re.escape(product)}")).click()
        page.wait_for_url("**/builder")
        expect(page.get_by_role("link", name=re.compile(re.escape(product)))).to_be_visible()
    expect(page.get_by_text("Есть несовместимые детали")).to_have_count(0)
    shot("builder")
    assert page.locator('.part[data-on="true"]').count() == len(PICKS)
    page.get_by_label("Сколько таких компьютеров").fill("10"); page.get_by_label("Покупаю для компании").check()
    expect(page.locator("#order").get_by_text("10 ×").first).to_be_visible(); shot("company")
    page.get_by_label("Сколько таких компьютеров").fill("1"); page.get_by_label("Покупаю для компании").uncheck()
    page.get_by_role("button", name=re.compile("^В одном магазине")).first.click()
    expect(page.locator("#order h3")).to_have_count(1)
    page.get_by_role("button", name="Где дешевле").click()
    assert page.locator("#order h3").count() > 1
    # An order gets a number, and pressing again keeps it.
    page.locator("#order").get_by_role("button", name="Скопировать заказ").first.click()
    number = page.locator("#order").get_by_text("Номер заказа").first; expect(number).to_be_visible(); code = number.locator("strong").inner_text()
    page.wait_for_timeout(300); page.locator("#order").get_by_role("button", name=re.compile("Скопирова")).first.click(); page.wait_for_timeout(500)
    assert page.locator("#order").get_by_text("Номер заказа").count() == 1 and number.locator("strong").inner_text() == code
    shot("order")
    # A wrong part must turn the verdict red.
    page.goto(f"{BASE}/catalog/motherboard")
    row = page.get_by_role("listitem").filter(has_text="B550M Plus")
    expect(row.get_by_text("Не подходит")).to_be_visible()
    row.get_by_role("button", name=re.compile("^В сборку")).click()
    page.goto(f"{BASE}/builder")
    expect(page.get_by_text("Есть несовместимые детали").first).to_be_visible(); shot("conflict", full=False)
    page.goto(f"{BASE}/catalog/motherboard")
    page.get_by_role("button", name=re.compile("^В сборку: .*B650M")).click()
    # Choose a particular shop's offer, then save, reload, share.
    page.goto(f"{BASE}/builder")
    page.reload()
    page.get_by_role("button", name=re.compile("Все цены")).first.click()
    page.get_by_role("button", name=re.compile("^Взять в")).last.click()
    expect(page.get_by_role("button", name="Всегда брать самую низкую цену")).to_be_visible()
    page.get_by_label("Название сборки").fill("Игровой за 100 тысяч")
    page.get_by_role("button", name="Сохранить и получить ссылку").click()
    link = page.get_by_label("Ссылка на сборку").input_value()
    guest = b.new_context(viewport=viewport).new_page()
    guest.goto(link)
    expect(guest.get_by_role("heading", name="Игровой за 100 тысяч")).to_be_visible()
    expect(guest.get_by_role("button", name="Открыть в конфигураторе")).to_be_visible()
    page.goto(link); expect(page.get_by_role("button", name="Изменить")).to_be_visible(); shot("shared")
    # Catalogue, search, product, compare.
    page.goto(f"{BASE}/catalog/cpu?socket=AM5"); expect(page.get_by_text("3 товара")).to_be_visible(); shot("catalog")
    page.get_by_role("searchbox").fill("4060"); page.keyboard.press("Enter")
    page.wait_for_url("**q=4060"); page.get_by_role("link", name="Tulpar RTX 4060 Dual 8GB").click()
    page.wait_for_url("**/product/**"); expect(page.get_by_role("heading", name="История цены")).to_be_visible()
    page.wait_for_timeout(600); shot("product")
    page.goto(f"{BASE}/catalog/gpu")
    for n in range(3):
        page.get_by_role("button", name=re.compile("^Сравнить")).nth(n).click()
    page.goto(f"{BASE}/compare"); expect(page.get_by_text("Жирным выделены")).to_be_visible(); shot("compare")
    page.goto(f"{BASE}/builds"); page.get_by_role("button", name=re.compile("^Удалить")).click()
    expect(page.get_by_text("Сохранённых сборок нет")).to_be_visible()
    guest.reload(); expect(guest.get_by_text("Сборка не найдена")).to_be_visible()
    if os.environ.get("ADMIN_PASSWORD"):
        page.goto(f"{BASE}/admin")
        page.get_by_label("Почта").fill(os.environ["ADMIN_EMAIL"]); page.get_by_label("Пароль").fill(os.environ["ADMIN_PASSWORD"])
        page.get_by_role("button", name="Войти").click()
        expect(page.get_by_role("heading", name="Управление")).to_be_visible(); shot("admin")
        page.get_by_label("Номер заказа").fill(code); expect(page.get_by_role("heading", name=re.compile("^PCBG"))).to_have_count(1)
        page.get_by_role("tabpanel").locator("form select").select_option("paid"); page.get_by_role("button", name="Сохранить").click()
        expect(page.get_by_role("heading", name=re.compile(f"{code}.*Оплачен"))).to_be_visible(); shot("orders")
        page.get_by_role("tab", name="Статистика").click(); expect(page.get_by_text("Чаще заказывают")).to_be_visible(); shot("stats")
        page.get_by_role("tab", name="На проверку").click(); expect(page.get_by_role("tabpanel").get_by_role("heading").first).to_be_visible(); shot("review")
        # Fill a board's CPU list, and see it reach the public verdict.
        page.get_by_role("tab", name="Товары").click()
        page.get_by_label("Найти товар").fill("B650M WiFi"); page.get_by_role("button", name="Ala-Too B650M WiFi").click()
        page.get_by_label("Найти процессор").fill("9700X"); page.get_by_role("button", name="AMD Ryzen 7 9700X").click()
        page.get_by_label("Минимальная версия BIOS").fill("F7"); page.get_by_label("Страница производителя").last.fill("https://example.com/cpu")
        page.get_by_role("button", name="Сохранить", exact=True).click()
        expect(page.get_by_text("Нужен BIOS F7")).to_be_visible(); shot("board")
    assert not problems, problems
    b.close(); print(name, "ok")


with sync_playwright() as p:
    run(p, "desktop", {"width": 1360, "height": 850})
    run(p, "mobile", {"width": 360, "height": 740})
