"""python -m app.cli seed-stores | tidy | has-admin | create-admin EMAIL | seed-demo | clear-demo"""
import getpass
import os
import sys

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.integrations.registry import ADAPTERS
from app.models import Store, User

PENDING = "pending_verification"
STORES = [
    dict(slug="gshop", name="G-SHOP", website_url="https://gshop.kg", whatsapp="996995777727", status="active",
         integration_config={"trusted_names": True, "delay_seconds": 2}, fresh_hours=24, stale_hours=48),
    dict(slug="delta", name="Delta.kg", website_url="https://www.delta.kg", whatsapp="996557540202", status="active",
         integration_config={"trusted_names": True}, sync_interval_minutes=1440, fresh_hours=26, stale_hours=72),
    dict(slug="enter", name="Enter.kg", website_url="https://enter.kg", whatsapp="996700611300", status="active",
         integration_config={"trusted_names": True}, sync_interval_minutes=1440, fresh_hours=26, stale_hours=72),
    dict(slug="dns", name="DNS", website_url="https://dns-shop.kg", whatsapp="996703556606", status="active",
         integration_config={"trusted_names": True}, sync_interval_minutes=1440, fresh_hours=26, stale_hours=72),
    dict(slug="kivano", name="Kivano", website_url="https://www.kivano.kg", whatsapp="996555960077", status=PENDING,
         integration_config={}, fresh_hours=6, stale_hours=24),
    dict(slug="itline", name="ITLine", website_url=None, whatsapp=None, status=PENDING, integration_config={},
         fresh_hours=6, stale_hours=24),
]


def seed_stores(db):
    for data in STORES:
        store = db.scalar(select(Store).where(Store.slug == data["slug"]))
        if not store:
            db.add(Store(**data, integration_type=data["slug"],
                         status_note=ADAPTERS[data["slug"]].reason if data["status"] == PENDING else None))
            continue
        store.whatsapp = store.whatsapp or data["whatsapp"]
        if store.status == PENDING and data["status"] == "active":  # permission has arrived since
            store.status, store.status_note = "active", None
            store.integration_config = data["integration_config"]
            store.sync_interval_minutes = data["sync_interval_minutes"]
            store.fresh_hours, store.stale_hours = data["fresh_hours"], data["stale_hours"]
    db.commit()


def create_admin(db, email: str):
    from app.core.security import hash_password
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass(
        "Придумайте пароль (от 12 символов, при вводе не виден): ")
    while len(password) < 12:
        if "ADMIN_PASSWORD" in os.environ or not sys.stdin.isatty():
            sys.exit("Пароль короче 12 символов")
        password = getpass.getpass("Слишком короткий, нужно от 12 символов. Ещё раз: ")
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email)) or User(email=email)
    user.password_hash, user.role = hash_password(password), "admin"
    db.add(user)
    db.commit()
    print(f"Администратор {email} готов")


def main():
    args = sys.argv[1:] or [""]
    with get_sessionmaker()() as db:
        if args[0] == "seed-stores":
            seed_stores(db)
        elif args[0] == "tidy":
            from app.services.tidy import tidy
            r = tidy(db)
            print(f"Порядок в каталоге: переименовано {r['renamed']}, объединено {r['merged']}, "
                  f"разделено {r['split']}, "
                  f"разобрано {r['resolved']}, осталось на проверку {r['left']}")
        elif args[0] == "has-admin":
            sys.exit(0 if db.scalar(select(User.id).where(User.role == "admin").limit(1)) else 1)
        elif args[0] == "create-admin" and len(args) == 2:
            create_admin(db, args[1])
        elif args[0] in ("seed-demo", "clear-demo"):
            from app import demo
            (demo.seed if args[0] == "seed-demo" else demo.clear)(db)
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
