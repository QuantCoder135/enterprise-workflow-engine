"""Authentication routes."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import LoginRequest, TokenResponse
from app.modules.auth.service import authenticate_user
from app.modules.users.schemas import UserCreate, UserRead
from app.modules.users.service import DuplicateEmailError, register_user

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db=Depends(get_db)):
    try:
        return register_user(db, payload)
    except DuplicateEmailError:
        raise HTTPException(status_code=409, detail="Email is already registered") from None


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db=Depends(get_db)):
    token = authenticate_user(db, str(payload.email), payload.password)
    if token is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser):
    return user
