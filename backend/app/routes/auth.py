from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.errors import AppError
from app.models import User
from app.schemas import EvalTokenIn, LoginIn, ProfileOut, ProfileUpdateIn, SignupIn, TokenOut
from app.security.auth import current_user, issue_token
from app.services import users

router = APIRouter(prefix="/api", tags=["auth"])


def profile_out(user: User) -> ProfileOut:
    return ProfileOut(
        id=user.id, email=user.email, name=user.name, diet=user.diet, allergens=user.allergens,
        unverified_allergens=user.unverified_allergens, city=user.city, budget_paise=user.default_budget_paise,
        address_text=user.address_text, lat=user.lat, lng=user.lng,
    )


@router.post("/auth/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, session: Session = Depends(get_session)):
    user = users.create_user(
        session, email=body.email, password=body.password, diet=body.diet, allergens=body.allergens, city=body.city,
        budget_rupees=body.budget, name=body.name, address_text=body.address_text, lat=body.lat, lng=body.lng,
    )
    token = issue_token(session, user)
    session.commit()
    return {"token": token}


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, session: Session = Depends(get_session)):
    return {"token": users.login(session, body.email, body.password)}


@router.get("/me", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user)):
    return profile_out(user)


@router.patch("/me", response_model=ProfileOut)
def update_profile(body: ProfileUpdateIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    return profile_out(users.update_profile(session, user, body.model_dump(exclude_unset=True)))


@router.post("/eval/token", response_model=TokenOut)
def eval_token(body: EvalTokenIn, session: Session = Depends(get_session)):
    """Creates a fresh user with the given profile and returns a bearer token that also works on /mcp."""
    if not settings.eval_token_enabled:
        raise AppError("NOT_FOUND", "Not found.", 404)
    return {"token": users.create_eval_user(session, diet=body.diet, allergens=body.allergens, city=body.city, budget_rupees=body.budget)}
