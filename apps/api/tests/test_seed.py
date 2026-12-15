"""The demonstration data has to be usable by every role."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from khazana.models import Dispute, Lot, Order, Payout, Shipment
from khazana.models.enums import LotStatus, OrderStatus, Visibility
from khazana.seed import seed
from khazana.services import payment_service, photo_protection_service
from khazana.storage import get_backend


def test_the_seed_builds_a_working_marketplace(db: Session) -> None:
    counts = seed(db)

    assert counts["orders"] > 0
    statuses = {OrderStatus(status) for status in db.scalars(select(Order.status)).all()}
    assert {
        OrderStatus.AWAITING_PAYMENT,
        OrderStatus.SHIPPED,
        OrderStatus.DELIVERED,
        OrderStatus.CONFIRMED,
        OrderStatus.DISPUTED,
    } <= statuses
    assert db.scalar(select(func.count()).select_from(Shipment))
    assert db.scalar(select(func.count()).select_from(Dispute))
    assert db.scalar(select(func.count()).select_from(Payout))
    assert payment_service.reconciliation(db) == []


def test_every_live_unbranded_photo_is_ready_for_buyers(db: Session) -> None:
    seed(db)
    lots = db.scalars(
        select(Lot).where(Lot.status == LotStatus.LIVE, Lot.visibility == Visibility.UNBRANDED)
    ).all()
    assert lots
    for lot in lots:
        shown = photo_protection_service.buyer_photos(lot)
        assert len(shown) == len(lot.photos)
        for photo in shown:
            key = photo_protection_service.buyer_file_key(lot, photo)
            assert key is not None
            assert get_backend().exists(key)


def test_the_seed_shows_cash_on_delivery_paid_to_the_brand(db: Session) -> None:
    from khazana.models import CommissionInvoice, Payment
    from khazana.models.enums import SettlementMode

    seed(db)
    direct = db.scalars(select(Order).where(Order.settlement_mode == SettlementMode.DIRECT)).all()
    assert {OrderStatus(order.status) for order in direct} >= {
        OrderStatus.PREPARING,
        OrderStatus.SHIPPED,
        OrderStatus.DELIVERED,
        OrderStatus.CONFIRMED,
        OrderStatus.CANCELLED,
    }
    ids = [order.id for order in direct]
    assert not db.scalars(select(Payment).where(Payment.order_id.in_(ids))).all()
    assert db.scalar(select(func.count()).select_from(CommissionInvoice)) == 1


def test_a_brand_can_edit_every_seeded_live_lot(db: Session) -> None:
    """The seed must only make lots the service itself would accept.

    A skincare lot without an expiry date, for one, would refuse every edit
    the brand made, an offer included.
    """
    from datetime import date

    from khazana.models import Brand, Category, User
    from khazana.services import catalog_service

    seed(db)
    lots = db.scalars(select(Lot).where(Lot.status == LotStatus.LIVE)).all()
    assert lots
    shelf_life = 0
    for lot in lots:
        category = db.get(Category, lot.category_id)
        assert category is not None
        if category.requires_expiry:
            shelf_life += 1
            assert lot.expiry_date is not None and lot.expiry_date > date.today()
        brand = db.get(Brand, lot.brand_id)
        assert brand is not None
        owner = db.scalar(select(User).where(User.phone == brand.contact_phone))
        assert owner is not None
        catalog_service.update_lot(
            db, lot=lot, actor=owner, changes={"season": lot.season or "All season"}
        )
        assert LotStatus(lot.status) == LotStatus.LIVE
    assert shelf_life, "the seed has a live lot in a category with a shelf life"
