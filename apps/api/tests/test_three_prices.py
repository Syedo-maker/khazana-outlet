"""Three prices per piece: original, selling and an optional discounted price.

The way brands show a price: the original retail price struck through, the
normal selling price on Khazana Outlet, and sometimes an offer below it. The
rule is `discounted < selling <= original`, in whole rupees, enforced by the
database as well as the service. Everything that charges or compares money
reads one price, the effective price: the discounted price while its offer
runs, otherwise the selling price. ADR 0008.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from catalog_helpers import BASE_LOT, make_live
from commerce_helpers import auth, live_lot, make_courier, make_reseller, policy_for, whole_order
from khazana.core.errors import ValidationFailed
from khazana.models import AuditLog, Lot
from khazana.models import base as models_base
from khazana.models.enums import ConditionGrade, LotStatus, PaymentMethod, UserRole, Visibility
from khazana.services import (
    approval_service,
    bargaining_service,
    catalog_service,
    markdown_service,
)
from khazana.services.search_service import SearchFilters, Viewer, search

SOON = datetime.now(UTC) + timedelta(days=3)
AFTER_THE_OFFER = SOON + timedelta(days=1)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[datetime], None]:
    """Freeze the application clock at a chosen moment.

    Modules import `utcnow` by name, so each loaded khazana module that holds
    the real one gets the frozen one, the search SQL and the model included.
    """
    real = models_base.utcnow
    frozen_at: list[datetime] = []

    def frozen() -> datetime:
        return frozen_at[-1] if frozen_at else real()

    for name, module in list(sys.modules.items()):
        if name.startswith("khazana") and getattr(module, "utcnow", None) is real:
            monkeypatch.setattr(module, "utcnow", frozen)
    return frozen_at.append


@pytest.fixture
def seller(db: Session, two_brands):  # type: ignore[no-untyped-def]
    (brand, owner), _ = two_brands
    make_courier(db)
    return brand, owner


def _create(db: Session, seller, category, **prices: object) -> Lot:  # type: ignore[no-untyped-def]
    brand, owner = seller
    data = {**BASE_LOT, "category_id": category.id, **prices}
    lot = catalog_service.create_lot(db, brand_id=brand.id, actor=owner, data=data)
    db.commit()
    return lot


class TestTheDatabaseHoldsTheRule:
    def _lot(self, seller, category, **prices: object) -> Lot:  # type: ignore[no-untyped-def]
        brand, owner = seller
        values = {
            "lot_code": "LOT-TEST1",
            "brand_id": brand.id,
            "category_id": category.id,
            "title": "Direct row",
            "condition_grade": ConditionGrade.A,
            "total_pieces": 10,
            "retail_price_per_piece_pkr": 1000,
            "selling_price_per_piece_pkr": 400,
            "min_order_pieces": 1,
            "stock_city": "Lahore",
            "visibility": Visibility.PRIVATE,
            "created_by_user_id": owner.id,
        }
        values.update(prices)
        return Lot(**values)

    def test_a_valid_row_is_accepted(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        """The control for the refusals below: they fail on the price rule only."""
        db.add(self._lot(seller, category, discounted_price_per_piece_pkr=350))
        db.flush()

    @pytest.mark.parametrize(
        "prices",
        [
            {"selling_price_per_piece_pkr": 1001},
            {"selling_price_per_piece_pkr": 0},
            {"discounted_price_per_piece_pkr": 400},
            {"discounted_price_per_piece_pkr": 450},
            {"discounted_price_per_piece_pkr": 0},
        ],
    )
    def test_a_row_that_breaks_the_rule_is_refused(
        self, db: Session, seller, category, prices: dict[str, int]
    ) -> None:  # type: ignore[no-untyped-def]
        db.add(self._lot(seller, category, **prices))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

    def test_the_lot_total_is_always_selling_times_pieces(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        lot = self._lot(seller, category)
        db.add(lot)
        db.flush()
        assert lot.lot_price_pkr == 4000
        lot.total_pieces = 7
        db.flush()
        assert lot.lot_price_pkr == 2800


class TestTheServiceExplains:
    def test_selling_above_the_original_is_refused(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(ValidationFailed, match="original price"):
            _create(db, seller, category, selling_price_per_piece_pkr=1200)

    def test_an_offer_must_be_below_the_selling_price(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(ValidationFailed, match="below the selling price"):
            _create(db, seller, category, discounted_price_per_piece_pkr=300)

    def test_an_offer_cannot_go_past_the_brands_deepest_discount(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        # The brand's band stops at 85 percent off, which is 150 a piece.
        with pytest.raises(ValidationFailed, match="85 percent"):
            _create(db, seller, category, discounted_price_per_piece_pkr=140)

    def test_an_offer_that_already_ended_is_refused(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(ValidationFailed, match="future"):
            _create(
                db,
                seller,
                category,
                discounted_price_per_piece_pkr=250,
                offer_ends_at=datetime.now(UTC) - timedelta(hours=1),
            )

    def test_an_end_date_needs_an_offer(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(ValidationFailed, match="discounted price"):
            _create(db, seller, category, offer_ends_at=SOON)

    def test_the_old_lot_total_is_accepted_only_when_it_divides_exactly(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        data = {k: v for k, v in BASE_LOT.items() if k != "selling_price_per_piece_pkr"}
        brand, owner = seller
        lot = catalog_service.create_lot(
            db,
            brand_id=brand.id,
            actor=owner,
            data={**data, "category_id": category.id, "lot_price_pkr": 30_000},
        )
        assert lot.selling_price_per_piece_pkr == 300
        with pytest.raises(ValidationFailed, match="selling price per piece"):
            catalog_service.create_lot(
                db,
                brand_id=brand.id,
                actor=owner,
                data={**data, "category_id": category.id, "lot_price_pkr": 30_001},
            )


class TestTheEffectivePrice:
    def test_an_offer_is_the_price_while_it_runs(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        lot = _create(db, seller, category, discounted_price_per_piece_pkr=250, offer_ends_at=SOON)
        assert lot.offer_active is True
        assert lot.effective_price_per_piece_pkr == 250
        assert lot.discount_percent == 75
        assert lot.selling_discount_percent == 70

    def test_after_the_offer_ends_the_selling_price_is_back(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        lot = _create(db, seller, category, discounted_price_per_piece_pkr=250, offer_ends_at=SOON)
        lot.offer_ends_at = datetime.now(UTC) - timedelta(minutes=1)
        assert lot.offer_active is False
        assert lot.effective_price_per_piece_pkr == 300

    def test_an_order_is_charged_the_effective_price(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        lot = live_lot(db, brand, owner, category.id, discounted_price_per_piece_pkr=250)
        order = whole_order(db, make_reseller(db), lot, method=PaymentMethod.JAZZCASH)
        assert order.unit_price_pkr == 250
        assert order.subtotal_pkr == 250 * order.pieces
        assert order.rounding_adjustment_pkr == 0

    def test_without_an_offer_the_order_pays_the_selling_price(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        lot = live_lot(db, brand, owner, category.id)
        order = whole_order(db, make_reseller(db), lot, method=PaymentMethod.JAZZCASH)
        assert order.unit_price_pkr == 300
        assert order.subtotal_pkr == 30_000


class TestWhatCostsTheApproval:
    def test_an_offer_on_a_live_lot_keeps_it_live(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        _, owner = seller
        lot = make_live(db, _create(db, seller, category))
        catalog_service.update_lot(
            db,
            lot=lot,
            actor=owner,
            changes={"discounted_price_per_piece_pkr": 260, "offer_ends_at": SOON},
        )
        assert LotStatus(lot.status) == LotStatus.LIVE
        catalog_service.update_lot(
            db, lot=lot, actor=owner, changes={"discounted_price_per_piece_pkr": None}
        )
        assert lot.offer_active is False and LotStatus(lot.status) == LotStatus.LIVE

    def test_a_new_selling_price_needs_approval_again(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        _, owner = seller
        lot = _create(db, seller, category)
        lot.status = LotStatus.APPROVED
        lot.approved_at = datetime.now(UTC)
        db.commit()
        catalog_service.update_lot(
            db, lot=lot, actor=owner, changes={"selling_price_per_piece_pkr": 280}
        )
        assert LotStatus(lot.status) == LotStatus.DRAFT
        assert lot.lot_price_pkr == 28_000


class TestPriceCuts:
    def test_a_markdown_sets_the_offer_and_never_the_selling_price(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        policy = policy_for(db, brand)
        policy.allow_auto_markdown = True
        policy.markdown_step_percent = Decimal(5)
        policy.markdown_floor_percent = Decimal(80)
        db.commit()
        lot = live_lot(db, brand, owner, category.id)
        lot.approved_at = datetime.now(UTC) - timedelta(days=30)
        db.commit()

        def model(*args: object, **kwargs: object) -> object:
            from types import SimpleNamespace

            from khazana.ai.schemas import MarkdownDecision

            return SimpleNamespace(output=MarkdownDecision(reduce_by_percent=5, reason="Slow"))

        import khazana.services.markdown_service as module

        original_run = module.run_feature
        module.run_feature = model  # type: ignore[assignment]
        try:
            [result] = markdown_service.run(db)
        finally:
            module.run_feature = original_run  # type: ignore[assignment]
        assert lot.selling_price_per_piece_pkr == 300, "the brand's own price is untouched"
        assert lot.lot_price_pkr == 30_000
        assert lot.discounted_price_per_piece_pkr == 250
        assert result.after_percent == 75

    def test_bargaining_starts_from_the_offer(self, db: Session, seller, category) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        policy = policy_for(db, brand)
        policy.allow_bargaining = True
        policy.bargain_floor_percent = Decimal(80)
        db.commit()
        lot = live_lot(db, brand, owner, category.id, discounted_price_per_piece_pkr=260)

        def model(*args: object, **kwargs: object) -> object:
            from types import SimpleNamespace

            from khazana.ai.schemas import BargainReply

            return SimpleNamespace(
                output=BargainReply(counter_price_per_piece_pkr=255, message="255", language="en")
            )

        import khazana.services.bargaining_service as module

        original_run = module.run_feature
        module.run_feature = model  # type: ignore[assignment]
        try:
            negotiation = bargaining_service.start(
                db, buyer=make_reseller(db), lot_id=lot.id, message="kam karo", offer=None
            )
        finally:
            module.run_feature = original_run  # type: ignore[assignment]
        assert negotiation.list_price_pkr == 260
        assert negotiation.floor_price_pkr == 200
        assert negotiation.asking_price_pkr <= 260


class TestSearch:
    def test_buyers_sort_and_filter_by_the_price_they_will_pay(
        self, db: Session, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        plain = live_lot(db, brand, owner, category.id, offset=1, selling_price_per_piece_pkr=280)
        offered = live_lot(
            db, brand, owner, category.id, offset=2, discounted_price_per_piece_pkr=250
        )
        viewer = Viewer(role=UserRole.RESELLER, verified=True, city="Multan")
        cheap_first = search(db, filters=SearchFilters(sort="price_low"), viewer=viewer)
        ids = [lot.id for lot in cheap_first.lots]
        assert ids.index(offered.id) < ids.index(plain.id)
        under = search(db, filters=SearchFilters(max_price_per_piece_pkr=260), viewer=viewer)
        assert [lot.id for lot in under.lots] == [offered.id]


class TestOverHttp:
    def test_a_brand_creates_a_lot_with_three_prices(
        self, client: TestClient, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        response = client.post(
            "/lots",
            json={
                "brand_id": brand.id,
                "title": "Winter shawls, mixed colours",
                "category_id": category.id,
                "condition_grade": "A",
                "total_pieces": 100,
                "retail_price_per_piece_pkr": 1000,
                "selling_price_per_piece_pkr": 300,
                "discounted_price_per_piece_pkr": 250,
                "offer_ends_at": SOON.isoformat(),
                "min_order_pieces": 10,
                "stock_city": "Lahore",
            },
            headers=auth(owner),
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["selling_price_per_piece_pkr"] == 300
        assert body["discounted_price_per_piece_pkr"] == 250
        assert body["effective_price_per_piece_pkr"] == 250
        assert body["offer_active"] is True
        assert body["discount_percent"] == 75
        assert body["lot_price_pkr"] == 30_000


class TestAfterTheOfferEnds:
    """Past its end date an offer stops applying everywhere, with no job to run.

    The clock is frozen one day after the end date. The stored discounted price
    is still on the row, which is the case that matters: nothing may read it.
    """

    @pytest.fixture
    def ended(self, db: Session, seller, category, clock) -> Lot:  # type: ignore[no-untyped-def]
        brand, owner = seller
        lot = live_lot(
            db, brand, owner, category.id, discounted_price_per_piece_pkr=250, offer_ends_at=SOON
        )
        assert lot.effective_price_per_piece_pkr == 250
        clock(AFTER_THE_OFFER)
        assert lot.discounted_price_per_piece_pkr == 250, "still stored, and ignored"
        return lot

    def test_the_lot_is_back_at_the_selling_price(self, ended: Lot) -> None:
        assert ended.offer_active is False
        assert ended.effective_price_per_piece_pkr == 300
        assert ended.discount_percent == 70

    def test_the_catalogue_and_the_lot_page_show_the_selling_price(
        self, client: TestClient, ended: Lot, seller, db: Session
    ) -> None:  # type: ignore[no-untyped-def]
        _, owner = seller
        buyer = make_reseller(db)
        shown = client.get(f"/catalog/{ended.id}", headers=auth(buyer))
        assert shown.status_code == 200, shown.text
        for body in (
            shown.json()["lot"],
            client.get(f"/lots/{ended.id}", headers=auth(owner)).json(),
        ):
            assert body["offer_active"] is False
            assert body["effective_price_per_piece_pkr"] == 300
            assert body["discount_percent"] == 70

    def test_search_sorts_and_filters_by_the_selling_price(
        self, db: Session, ended: Lot, seller, category
    ) -> None:  # type: ignore[no-untyped-def]
        brand, owner = seller
        cheaper = live_lot(db, brand, owner, category.id, offset=1, selling_price_per_piece_pkr=280)
        viewer = Viewer(role=UserRole.RESELLER, verified=True, city="Multan")
        under = search(db, filters=SearchFilters(max_price_per_piece_pkr=260), viewer=viewer)
        assert under.lots == []
        cheap_first = search(db, filters=SearchFilters(sort="price_low"), viewer=viewer)
        ids = [lot.id for lot in cheap_first.lots]
        assert ids.index(cheaper.id) < ids.index(ended.id)

    def test_an_order_pays_the_selling_price(self, db: Session, ended: Lot) -> None:
        order = whole_order(db, make_reseller(db), ended, method=PaymentMethod.JAZZCASH)
        assert order.unit_price_pkr == 300
        assert order.subtotal_pkr == 30_000

    def test_bargaining_starts_from_the_selling_price(
        self, db: Session, ended: Lot, seller
    ) -> None:  # type: ignore[no-untyped-def]
        brand, _ = seller
        policy = policy_for(db, brand)
        policy.allow_bargaining = True
        policy.bargain_floor_percent = Decimal(80)
        db.commit()

        def model(*args: object, **kwargs: object) -> object:
            from types import SimpleNamespace

            from khazana.ai.schemas import BargainReply

            return SimpleNamespace(
                output=BargainReply(counter_price_per_piece_pkr=290, message="290", language="en")
            )

        import khazana.services.bargaining_service as module

        original_run = module.run_feature
        module.run_feature = model  # type: ignore[assignment]
        try:
            negotiation = bargaining_service.start(
                db, buyer=make_reseller(db), lot_id=ended.id, message="kam karo", offer=None
            )
        finally:
            module.run_feature = original_run  # type: ignore[assignment]
        assert negotiation.list_price_pkr == 300
        assert negotiation.floor_price_pkr == 200

    def test_a_price_cut_starts_from_the_selling_price(
        self, db: Session, ended: Lot, seller
    ) -> None:  # type: ignore[no-untyped-def]
        brand, _ = seller
        policy = policy_for(db, brand)
        policy.allow_auto_markdown = True
        policy.markdown_step_percent = Decimal(5)
        policy.markdown_floor_percent = Decimal(80)
        db.commit()
        ended.approved_at = AFTER_THE_OFFER - timedelta(days=30)
        db.commit()

        def model(*args: object, **kwargs: object) -> object:
            from types import SimpleNamespace

            from khazana.ai.schemas import MarkdownDecision

            return SimpleNamespace(output=MarkdownDecision(reduce_by_percent=5, reason="Slow"))

        import khazana.services.markdown_service as module

        original_run = module.run_feature
        module.run_feature = model  # type: ignore[assignment]
        try:
            [result] = markdown_service.run(db)
        finally:
            module.run_feature = original_run  # type: ignore[assignment]
        assert result.before_percent == 70, "measured from the selling price, not the old offer"
        assert result.after_percent == 75
        assert ended.selling_price_per_piece_pkr == 300
        assert ended.discounted_price_per_piece_pkr == 250
        assert ended.offer_ends_at is None and ended.offer_active is True

    def test_an_ended_offer_does_not_block_the_brands_next_edit(
        self, db: Session, ended: Lot, seller
    ) -> None:  # type: ignore[no-untyped-def]
        _, owner = seller
        # A new selling price is material, so the brand pauses first. 240 is
        # below the old offer of 250, which is what used to be refused.
        brand, _ = seller
        policy_for(db, brand).min_lot_value_pkr = 20_000
        approval_service.pause(db, lot=ended, actor=owner)
        catalog_service.update_lot(
            db, lot=ended, actor=owner, changes={"selling_price_per_piece_pkr": 240}
        )
        assert ended.selling_price_per_piece_pkr == 240
        assert ended.discounted_price_per_piece_pkr is None
        assert ended.offer_ends_at is None
        db.commit()
        record = db.scalars(
            select(AuditLog).where(AuditLog.entity_id == ended.id, AuditLog.action == "lot.updated")
        ).one()
        assert record is not None
        assert record.after is not None
        assert record.after["discounted_price_per_piece_pkr"] == {"from": 250, "to": None}
