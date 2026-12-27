"""Organization routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.organizations.schemas import (
    MemberCreate,
    MembershipRead,
    OrganizationCreate,
    OrganizationRead,
)
from app.modules.organizations.service import (
    MemberNotFoundError,
    MembershipExistsError,
    add_member,
    create_organization,
    list_organizations,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
def create(payload: OrganizationCreate, user: CurrentUser, db: Session = Depends(get_db)):
    return create_organization(db, user, payload.name)


@router.get("", response_model=list[OrganizationRead])
def listing(user: CurrentUser, db: Session = Depends(get_db)):
    return list_organizations(db, user)


@router.post("/{organization_id}/members", response_model=MembershipRead, status_code=201)
def add_organization_member(
    organization_id: uuid.UUID,
    payload: MemberCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    try:
        return add_member(db, user, organization_id, payload.email, payload.role)
    except PermissionError:
        raise HTTPException(status_code=404, detail="Organization not found") from None
    except MemberNotFoundError:
        raise HTTPException(status_code=404, detail="User not found") from None
    except MembershipExistsError:
        raise HTTPException(status_code=409, detail="User is already a member") from None
