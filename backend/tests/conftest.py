import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://pcb:pcb@localhost:5432/pcb_test")
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.integrations.base import RawListing  # noqa: E402
from app.integrations.manual.adapter import ManualAdapter  # noqa: E402
from app.models import Base, Store, User  # noqa: E402
from app.services.sync import SyncService  # noqa: E402

assert get_engine().url.database.endswith("_test"), "tests wipe the database: refuse anything but *_test"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with get_engine().begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")  # the real migrations, not create_all


@pytest.fixture
def db():
    with get_engine().begin() as c:
        c.execute(text(f"TRUNCATE {', '.join(t.name for t in Base.metadata.sorted_tables)} CASCADE"))
    with get_sessionmaker()() as session:
        yield session


class Rows(ManualAdapter):
    """A shop that says exactly what the test wants."""

    def __init__(self, rows, fail=None):
        super().__init__()
        self.rows, self.fail = rows, fail

    def fetch_products(self):
        yield from self.rows
        if self.fail:
            raise self.fail


@pytest.fixture
def shop(db):
    def make(slug="alpha", **kw):
        s = Store(slug=slug, name=slug.title(), status="active", **{"integration_type": "manual", **{k: kw.pop(k) for k in list(kw) if k == "integration_type"}},
                  **{"fresh_hours": 6, "stale_hours": 24, "integration_config": {}, **kw})
        db.add(s)
        db.commit()
        return s
    return make


@pytest.fixture
def sync(db):
    def run(store, rows, fail=None, **kw):
        return SyncService(db).run(store, Rows(rows, fail), **kw)
    return run


def gpu(ext="1", price="30000", **kw):
    base = dict(external_id=ext, title="Видеокарта MSI GeForce RTX 4060 VENTUS 2X BLACK 8G OC", price=price,
                category="gpu", brand="MSI", mpn="912-V516-012", availability="в наличии",
                specs={"gpu_chip": "RTX 4060", "vram_gb": "8 ГБ", "length_mm": "199 мм"})
    return RawListing(**{**base, **kw})


@pytest.fixture
def client(db):
    with TestClient(__import__("app.main", fromlist=["app"]).app) as c:
        yield c


@pytest.fixture
def admin_client(client, db):
    db.add(User(email="a@b.kg", password_hash=hash_password("correct-horse-battery"), role="admin"))
    db.commit()
    assert client.post("/api/v1/auth/login",
                       json={"email": "A@b.kg", "password": "correct-horse-battery"}).status_code == 200
    return client
