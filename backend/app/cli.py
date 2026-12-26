"""python -m app.cli seed-stores | create-admin EMAIL | seed-demo | clear-demo"""
import getpass
import os
import sys

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.integrations.registry import ADAPTERS
from app.models import Store, User

STORES = [("enter", "Enter.kg", "https://enter.kg", 72, 24), ("kivano", "Kivano", "https://www.kivano.kg", 24, 6),
          ("itline", "ITLine", None, 24, 6)]


def seed_stores(db):
    for slug, name, url, stale, fresh in STORES:
        if not db.scalar(select(Store).where(Store.slug == slug)):
            db.add(Store(slug=slug, name=name, website_url=url, integration_type=slug, integration_config={},
                         status="pending_verification", status_note=ADAPTERS[slug].reason,
                         stale_hours=stale, fresh_hours=fresh))
    db.commit()


def create_admin(db, email: str):
    from app.core.security import hash_password
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Пароль (от 12 символов): ")
    if len(password) < 12:
        sys.exit("Пароль короче 12 символов")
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
        elif args[0] == "create-admin" and len(args) == 2:
            create_admin(db, args[1])
        elif args[0] in ("seed-demo", "clear-demo"):
            from app import demo
            (demo.seed if args[0] == "seed-demo" else demo.clear)(db)
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
