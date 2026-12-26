import secrets

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Restaurant, User
from app.config import settings
from app.security.auth import DUMMY_HASH, hash_password, issue_token, verify_password
from app.services import safety


def resolve_city(session: Session, raw: str) -> str:
    cities = session.scalars(select(Restaurant.city).distinct()).all()
    for city in cities:
        if city.lower() == raw.strip().lower():
            return city
    raise AppError("UNKNOWN_CITY", f"We do not deliver in '{raw}'.", 422, {"supported_cities": sorted(cities)})


def city_centre(session: Session, city: str) -> tuple[float, float]:
    """Default delivery point when the user gave no coordinates: the centre of the city's restaurants."""
    lat, lng = session.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == city)
    ).one()
    return float(lat), float(lng)


def _profile_fields(session: Session, diet: str, allergens: list[str], city: str) -> dict:
    diet_norm = safety.normalize_diet(diet)
    if diet_norm is None:
        raise AppError("INVALID_DIET", "diet must be one of veg, jain, eggetarian, nonveg.", 422)
    canonical, unverified = safety.normalize_allergens(allergens)
    return {
        "diet": diet_norm,
        "allergens": canonical,
        "unverified_allergens": unverified,
        "city": resolve_city(session, city),
    }


def create_user(
    session: Session, *, email: str, password: str, diet: str, allergens: list[str], city: str,
    budget_rupees: int | None = None, name: str = "", address_text: str = "",
    lat: float | None = None, lng: float | None = None,
) -> User:
    fields = _profile_fields(session, diet, allergens, city)
    if (lat is None) != (lng is None):
        raise AppError("INVALID_LOCATION", "Provide both lat and lng, or neither.", 422)
    if lat is None:
        lat, lng = city_centre(session, fields["city"])
    user = User(
        email=email.strip().lower(), password_hash=hash_password(password), name=name,
        default_budget_paise=None if budget_rupees is None else budget_rupees * 100,
        address_text=address_text or f"{fields['city']} (city centre)", lat=lat, lng=lng, **fields,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    return user


def create_eval_user(session: Session, *, diet: str, allergens: list[str], city: str, budget_rupees: int | None) -> str:
    """Fresh throwaway user for automated tests; returns a bearer token."""
    user = create_user(
        session, email=f"eval-{secrets.token_hex(8)}@eval.twiggy.local", password=secrets.token_urlsafe(24),
        diet=diet, allergens=allergens, city=city, budget_rupees=budget_rupees, name="Eval User",
    )
    token = issue_token(session, user, settings.eval_token_ttl_seconds)
    session.commit()
    return token


def login(session: Session, email: str, password: str) -> str:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    # Same error and same work for unknown email and wrong password.
    password_ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
    if user is None or not password_ok:
        raise AppError("INVALID_CREDENTIALS", "Email or password is incorrect.", 401)
    token = issue_token(session, user)
    session.commit()
    return token


def update_profile(session: Session, user: User, changes: dict) -> User:
    if "diet" in changes or "allergens" in changes or "city" in changes:
        fields = _profile_fields(
            session, changes.get("diet", user.diet),
            changes["allergens"] if "allergens" in changes else user.allergens + user.unverified_allergens,
            changes.get("city", user.city),
        )
        for key, value in fields.items():
            setattr(user, key, value)
        if "city" in changes and "lat" not in changes:
            user.lat, user.lng = city_centre(session, user.city)
    for key in ("name", "address_text", "lat", "lng"):
        if key in changes:
            setattr(user, key, changes[key])
    if "budget" in changes:
        user.default_budget_paise = None if changes["budget"] is None else changes["budget"] * 100
    session.commit()
    return user
