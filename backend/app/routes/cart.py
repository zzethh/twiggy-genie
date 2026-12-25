from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.schemas import CartAddIn, CartOut, CartQuantityIn
from app.security.auth import current_user
from app.services import cart as cart_service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartOut)
def view_cart(user: User = Depends(current_user), session: Session = Depends(get_session)):
    return cart_service.cart_view(session, user)


@router.post("/items", response_model=CartOut)
def add_item(body: CartAddIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    cart_service.add_item(session, user, body.dish_id, body.quantity)
    return cart_service.cart_view(session, user)


@router.patch("/items/{dish_id}", response_model=CartOut)
def set_quantity(dish_id: str, body: CartQuantityIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    cart_service.set_quantity(session, user, dish_id, body.quantity)
    return cart_service.cart_view(session, user)


@router.delete("/items/{dish_id}", response_model=CartOut)
def remove_item(dish_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    cart_service.remove_item(session, user, dish_id)
    return cart_service.cart_view(session, user)


@router.delete("", response_model=CartOut)
def clear_cart(user: User = Depends(current_user), session: Session = Depends(get_session)):
    cart_service.clear(session, user)
    return cart_service.cart_view(session, user)
