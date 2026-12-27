"""Organization services with membership-scoped access."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.audit.service import record_event
from app.modules.memberships.models import Membership, OrganizationRole
from app.modules.organizations.models import Organization
from app.modules.users.models import User


class MemberNotFoundError(Exception):
    """The requested user does not exist."""


class MembershipExistsError(Exception):
    """The user already belongs to the organization."""


def create_organization(db: Session, user: User, name: str) -> Organization:
    organization = Organization(name=name.strip())
    db.add(organization)
    db.flush()
    db.add(
        Membership(organization_id=organization.id, user_id=user.id, role=OrganizationRole.OWNER)
    )
    record_event(
        db,
        action="organization.created",
        entity_type="organization",
        entity_id=organization.id,
        organization_id=organization.id,
        actor_id=user.id,
    )
    db.commit()
    db.refresh(organization)
    return organization


def list_organizations(db: Session, user: User) -> list[Organization]:
    return list(
        db.scalars(
            select(Organization)
            .join(Membership, Membership.organization_id == Organization.id)
            .where(Membership.user_id == user.id)
            .order_by(Organization.created_at)
        ).all()
    )


def add_member(
    db: Session, actor: User, organization_id: uuid.UUID, email: str, role: OrganizationRole
) -> Membership:
    membership = db.scalar(
        select(Membership)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            Membership.organization_id == organization_id,
            Membership.user_id == actor.id,
            Membership.role.in_([OrganizationRole.OWNER, OrganizationRole.ADMIN]),
        )
    )
    if membership is None:
        raise PermissionError
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        raise MemberNotFoundError
    new_membership = Membership(organization_id=organization_id, user_id=user.id, role=role)
    db.add(new_membership)
    db.flush()
    record_event(
        db,
        action="membership.created",
        entity_type="membership",
        entity_id=new_membership.id,
        organization_id=organization_id,
        actor_id=actor.id,
        metadata={"role": role.value},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MembershipExistsError from exc
    db.refresh(new_membership)
    return new_membership
