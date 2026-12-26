from sqlalchemy.orm import Session

from app.models import AdminAuditLog, User


def audit(db: Session, user: User | None, action: str, entity_type: str, entity_id, **details) -> None:
    db.add(AdminAuditLog(user_id=user.id if user else None, action=action, entity_type=entity_type,
                         entity_id=str(entity_id), details=details))
