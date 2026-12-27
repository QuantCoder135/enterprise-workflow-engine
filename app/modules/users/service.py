"""User registration services."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.audit.service import record_event
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate


class DuplicateEmailError(Exception):
    """Raised when an email address is already registered."""


def register_user(db: Session, payload: UserCreate) -> User:
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise DuplicateEmailError
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    record_event(
        db, action="user.registered", entity_type="user", entity_id=user.id, actor_id=user.id
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateEmailError from exc
    db.refresh(user)
    return user
