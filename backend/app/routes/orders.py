from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.schemas import OrderOut, OrderPage, PlaceOrderIn, PreviewOut
from app.security.auth import current_user
from app.services import orders

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=PreviewOut)
def preview_order(user: User = Depends(current_user), session: Session = Depends(get_session)):
    return orders.preview(session, user)


@router.post("", response_model=OrderOut, status_code=201)
def place_order(
    body: PlaceOrderIn,
    idempotency_key: str | None = Header(None, max_length=100),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return orders.place(session, user, body.confirmation_id, idempotency_key=idempotency_key,
                        reconfirm_total_paise=body.reconfirm_total_paise)


@router.get("", response_model=OrderPage)
def list_orders(
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
    user: User = Depends(current_user), session: Session = Depends(get_session),
):
    return orders.list_orders(session, user, limit, offset)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    return orders.get_order(session, user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    return orders.cancel_order(session, user, order_id)
