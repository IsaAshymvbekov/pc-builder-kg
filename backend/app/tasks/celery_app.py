import logging
import uuid
from datetime import UTC, datetime, timedelta

from celery import Celery
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.session import get_sessionmaker
from app.integrations.registry import UNSCHEDULED, build_adapter
from app.models import ParserRun, Store
from app.services.sync import SyncService
from app.services.tidy import tidy

log = logging.getLogger(__name__)
celery = Celery("pcb", broker=get_settings().redis_url)
celery.conf.update(
    task_ignore_result=True, task_acks_late=True, worker_prefetch_multiplier=1, timezone="Asia/Bishkek",
    broker_connection_retry_on_startup=True, broker_transport_options={"visibility_timeout": 6 * 3600},
    beat_schedule={"dispatch-due-stores": {"task": "app.tasks.dispatch_due", "schedule": 300.0}})


def due_stores(db, now: datetime | None = None) -> list[Store]:
    """Stores whose interval has passed since the last ATTEMPT, so a broken source is not hammered."""
    now = now or datetime.now(UTC)
    out = []
    for store in db.scalars(select(Store).where(Store.status.in_(("active", "error")),
                                                Store.integration_type.not_in(UNSCHEDULED))):
        last = db.scalar(select(ParserRun.started_at).where(
            ParserRun.store_id == store.id, ParserRun.source.in_(("schedule", "admin")))
            .order_by(ParserRun.started_at.desc()).limit(1))
        if not last or last + timedelta(minutes=store.sync_interval_minutes) <= now:
            out.append(store)
    return out


@celery.task(name="app.tasks.dispatch_due")
def dispatch_due():
    with get_sessionmaker()() as db:
        for store in due_stores(db):
            sync_store.delay(str(store.id))


@celery.task(name="app.tasks.sync_store")
def sync_store(store_id: str, source: str = "schedule"):
    with get_sessionmaker()() as db:
        store = db.get(Store, uuid.UUID(store_id))
        if not store or store.status == "disabled":
            return
        if source == "schedule" and store not in due_stores(db):
            return  # queued several times while a long walk kept the worker busy
        try:
            run = SyncService(db).run(
                store, build_adapter(store.integration_type, store.integration_config), source=source)
        except Conflict:
            log.info("sync skipped store=%s: already running", store.slug)
            return
        if run.sent_to_review:
            tidy(db)
        # Failure shows up as a status; recovery clears it. Offers simply age into "stale".
        if run.status == "failed" and store.status == "active":
            store.status, store.status_note = "error", run.note or "Все строки источника с ошибками"
        elif run.status != "failed" and store.status == "error":
            store.status, store.status_note = "active", None
        db.commit()
