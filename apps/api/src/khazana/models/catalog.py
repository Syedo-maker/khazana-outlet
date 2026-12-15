"""Categories, lots, manifests, defects, photographs and the approval trail.

The manifest is the heart of this schema. Buyers trust or reject a lot on the
accuracy of its manifest, so the size and colour breakdown is a set of rows
with a hard rule: the sum of the lines must equal the stated total pieces.

That rule is enforced in three places on purpose, because each one catches a
different class of mistake:

1. The API layer, so a brand gets a clear error message.
2. A database trigger, added in the initial migration, so a background job or
   a direct SQL fix cannot leave a lot inconsistent.
3. A test, so neither of the above can be removed quietly.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKey, as_utc, utcnow
from .enums import (
    ApprovalAction,
    ConditionGrade,
    LotStatus,
    PhotoKind,
    PhotoProtectionStatus,
    Visibility,
)

if TYPE_CHECKING:
    from .brand import Brand


class Category(UUIDPrimaryKey, TimestampMixin, Base):
    """Two level taxonomy. Also the fixed list the AI classifier must map into.

    The AI never invents a category. The photo to listing feature is given
    this table in its prompt and must return one of these slugs, which is why
    the taxonomy lives in the database rather than in a prompt string.
    """

    __tablename__ = "categories"

    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), default=None
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    # Categories with a shelf life need an expiry date on the lot. Cosmetics
    # is the obvious case, and the category scoring model flags it as a risk.
    requires_expiry: Mapped[bool] = mapped_column(nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    children: Mapped[list[Category]] = relationship()

    __table_args__ = (Index("ix_categories_parent", "parent_id"),)


class Lot(UUIDPrimaryKey, TimestampMixin, SoftDeleteMixin, Base):
    """A quantity of one product offered as a single unit of sale."""

    __tablename__ = "lots"
    __mapper_args__ = {"version_id_col": None}  # replaced below

    lot_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    season: Mapped[str | None] = mapped_column(String(40), default=None)
    condition_grade: Mapped[ConditionGrade] = mapped_column(nullable=False)

    total_pieces: Mapped[int] = mapped_column(Integer, nullable=False)
    # Pieces held by orders that have not been cancelled or refunded. Changed
    # only under a row lock, so the same stock cannot be sold twice.
    reserved_pieces: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Three prices per piece, the way brands show them (ADR 0008):
    # the original retail price, shown struck through; the selling price, the
    # normal price on Khazana Outlet; and an optional discounted price for an
    # offer, with an optional end. The rule discounted < selling <= original is
    # a database constraint. `retail_price_per_piece_pkr` is the original price.
    retail_price_per_piece_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    selling_price_per_piece_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    discounted_price_per_piece_pkr: Mapped[int | None] = mapped_column(Integer, default=None)
    offer_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # The whole lot at the selling price. Derived, never entered: kept equal to
    # selling price times pieces before every write (see the listener below)
    # and by a constraint, so existing readers of a lot total stay consistent.
    lot_price_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    min_order_pieces: Mapped[int] = mapped_column(Integer, nullable=False)

    stock_city: Mapped[str] = mapped_column(String(80), nullable=False)
    weight_kg: Mapped[float | None] = mapped_column(Numeric(8, 2), default=None)
    cartons: Mapped[int | None] = mapped_column(Integer, default=None)
    expiry_date: Mapped[date | None] = mapped_column(Date, default=None)
    available_until: Mapped[date | None] = mapped_column(Date, default=None)

    status: Mapped[LotStatus] = mapped_column(nullable=False, default=LotStatus.DRAFT)
    # Per lot switches for the two value band agents. Null inherits the
    # brand's setting; False refuses even when the brand allows it.
    bargaining_enabled: Mapped[bool | None] = mapped_column(Boolean, default=None)
    auto_markdown_enabled: Mapped[bool | None] = mapped_column(Boolean, default=None)
    last_markdown_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    visibility: Mapped[Visibility] = mapped_column(nullable=False)

    # Set when the brand approves. Null means it has never been live, and the
    # listing cannot be served to a buyer. The roadmap makes this mandatory.
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), default=None
    )

    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    brand: Mapped[Brand] = relationship(back_populates="lots")
    manifest_lines: Mapped[list[ManifestLine]] = relationship(
        back_populates="lot", cascade="all, delete-orphan"
    )
    defects: Mapped[list[LotDefect]] = relationship(
        back_populates="lot", cascade="all, delete-orphan"
    )
    photos: Mapped[list[LotPhoto]] = relationship(
        back_populates="lot", cascade="all, delete-orphan", order_by="LotPhoto.sort_order"
    )
    excluded_cities: Mapped[list[LotExcludedCity]] = relationship(
        back_populates="lot", cascade="all, delete-orphan"
    )
    approvals: Mapped[list[ListingApproval]] = relationship(
        back_populates="lot", cascade="all, delete-orphan", order_by="ListingApproval.created_at"
    )

    # Derived values are computed rather than stored, so they cannot drift.
    @property
    def offer_active(self) -> bool:
        if self.discounted_price_per_piece_pkr is None:
            return False
        ends = self.offer_ends_at
        return ends is None or as_utc(ends) > utcnow()

    @property
    def effective_price_per_piece_pkr(self) -> int:
        """What one piece costs right now: the offer while it runs, otherwise
        the selling price. Every charge and comparison reads this."""
        if self.offer_active:
            assert self.discounted_price_per_piece_pkr is not None
            return self.discounted_price_per_piece_pkr
        return self.selling_price_per_piece_pkr

    @property
    def price_per_piece_pkr(self) -> float:
        return float(self.effective_price_per_piece_pkr)

    @property
    def discount_percent(self) -> float:
        """Off the original price, at the price a buyer pays now."""
        return percent_off(self.retail_price_per_piece_pkr, self.effective_price_per_piece_pkr)

    @property
    def selling_discount_percent(self) -> float:
        return percent_off(self.retail_price_per_piece_pkr, self.selling_price_per_piece_pkr)

    @property
    def available_pieces(self) -> int:
        return self.total_pieces - self.reserved_pieces

    @property
    def manifest_total(self) -> int:
        return sum(line.pieces for line in self.manifest_lines)

    @property
    def is_manifest_balanced(self) -> bool:
        """The rule buyers care about most. See the module docstring."""
        return self.manifest_total == self.total_pieces

    @property
    def is_publicly_visible(self) -> bool:
        return self.status == LotStatus.LIVE and self.approved_at is not None

    __table_args__ = (
        CheckConstraint("total_pieces > 0", name="total_pieces_positive"),
        CheckConstraint(
            "reserved_pieces >= 0 and reserved_pieces <= total_pieces",
            name="reserved_within_lot",
        ),
        CheckConstraint("lot_price_pkr > 0", name="lot_price_positive"),
        CheckConstraint("retail_price_per_piece_pkr > 0", name="retail_price_positive"),
        CheckConstraint(
            "selling_price_per_piece_pkr > 0 "
            "and selling_price_per_piece_pkr <= retail_price_per_piece_pkr",
            name="selling_within_original",
        ),
        CheckConstraint(
            "discounted_price_per_piece_pkr is null or (discounted_price_per_piece_pkr > 0 "
            "and discounted_price_per_piece_pkr < selling_price_per_piece_pkr)",
            name="offer_below_selling",
        ),
        CheckConstraint(
            "lot_price_pkr = selling_price_per_piece_pkr * total_pieces",
            name="lot_price_is_selling_times_pieces",
        ),
        CheckConstraint(
            "min_order_pieces > 0 and min_order_pieces <= total_pieces",
            name="min_order_within_lot",
        ),
        CheckConstraint(
            "lot_price_pkr <= retail_price_per_piece_pkr * total_pieces",
            name="lot_price_not_above_retail",
        ),
        CheckConstraint("condition_grade in ('A', 'B', 'C')", name="grade_valid"),
        CheckConstraint(
            "visibility in ('public', 'private', 'unbranded')", name="visibility_valid"
        ),
        # A lot can only be live if it has been approved. This is the brand
        # protection promise expressed as a database constraint.
        CheckConstraint(
            "status <> 'live' or approved_at is not null",
            name="live_requires_approval",
        ),
        Index("ix_lots_brand_status", "brand_id", "status"),
        Index("ix_lots_browse", "status", "visibility", "category_id"),
        Index("ix_lots_city", "stock_city"),
    )


Lot.__mapper_args__ = {"version_id_col": Lot.__table__.c.version}


class ManifestLine(UUIDPrimaryKey, TimestampMixin, Base):
    """One size and colour combination inside a lot.

    ``brand_id`` is denormalised here deliberately, so a tenant isolation
    policy or query never needs to join through ``lots``.
    """

    __tablename__ = "manifest_lines"

    lot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lots.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    size: Mapped[str] = mapped_column(String(32), nullable=False)
    color: Mapped[str] = mapped_column(String(48), nullable=False)
    pieces: Mapped[int] = mapped_column(Integer, nullable=False)

    lot: Mapped[Lot] = relationship(back_populates="manifest_lines")

    __table_args__ = (
        UniqueConstraint("lot_id", "size", "color", name="one_line_per_size_colour"),
        CheckConstraint("pieces > 0", name="pieces_positive"),
        Index("ix_manifest_lot", "lot_id"),
    )


class LotDefect(UUIDPrimaryKey, TimestampMixin, Base):
    """An itemised defect. Required for grade C, allowed on any grade.

    Honesty here is a commercial feature, not a legal formality: an
    unmentioned defect found by a buyer loses that buyer permanently.
    """

    __tablename__ = "lot_defects"

    lot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lots.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    issue: Mapped[str] = mapped_column(String(255), nullable=False)
    pieces_affected: Mapped[int] = mapped_column(Integer, nullable=False)
    photo_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("lot_photos.id", ondelete="SET NULL"), default=None
    )

    lot: Mapped[Lot] = relationship(back_populates="defects")

    __table_args__ = (
        CheckConstraint("pieces_affected > 0", name="defect_pieces_positive"),
        Index("ix_defects_lot", "lot_id"),
    )


class LotPhoto(UUIDPrimaryKey, TimestampMixin, Base):
    """A photograph, and the source of truth for the AI listing feature.

    ``bytes_stored`` and the dimensions are recorded because image tokens
    dominate the cost of the photo to listing call. Without these numbers you
    cannot tell whether the compression step is working.
    """

    __tablename__ = "lot_photos"

    lot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lots.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    kind: Mapped[PhotoKind] = mapped_column(nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, default=None)
    height: Mapped[int | None] = mapped_column(Integer, default=None)
    bytes_stored: Mapped[int | None] = mapped_column(Integer, default=None)
    # True once the compressed, model ready derivative has been generated.
    is_optimised: Mapped[bool] = mapped_column(nullable=False, default=False)
    # SHA-256 of the bytes as uploaded, so the same photograph submitted twice
    # is caught before it is stored. Brands re-upload constantly when a phone
    # upload looks like it failed, and every duplicate otherwise gets paid for
    # twice: once in storage and again in vision tokens.
    checksum: Mapped[str | None] = mapped_column(String(64), default=None)

    # Unbranded listings only. The original stays in `file_key` for the brand,
    # and a buyer is served `blurred_file_key` once the brand has reviewed it.
    protection_status: Mapped[PhotoProtectionStatus] = mapped_column(
        nullable=False, default=PhotoProtectionStatus.PENDING
    )
    blurred_file_key: Mapped[str | None] = mapped_column(String(500), default=None)
    # What was found or chosen, so the review screen can show why.
    protection_detail: Mapped[dict[str, object] | None] = mapped_column(default=None)
    protection_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    protection_reviewed_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), default=None
    )

    lot: Mapped[Lot] = relationship(back_populates="photos")

    __table_args__ = (
        CheckConstraint(
            "protection_status in ('pending', 'clear', 'blurred', 'needs_review', 'failed')",
            name="protection_status_valid",
        ),
        Index("ix_photos_lot_order", "lot_id", "sort_order"),
        # Not unique across the table. The same product shot legitimately
        # appears on two lots of the same garment in different sizes, and the
        # duplicate check is per lot.
        Index("ix_photos_lot_checksum", "lot_id", "checksum"),
    )


class SavedSearch(UUIDPrimaryKey, TimestampMixin, Base):
    """A buyer's search, kept so new matching stock is easy to find again."""

    __tablename__ = "saved_searches"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    filters: Mapped[dict[str, object]] = mapped_column(nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    __table_args__ = (UniqueConstraint("user_id", "name", name="one_saved_search_name_per_user"),)


class LotExcludedCity(UUIDPrimaryKey, TimestampMixin, Base):
    """Per lot region lock, overriding the brand default."""

    __tablename__ = "lot_excluded_cities"

    lot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lots.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    city: Mapped[str] = mapped_column(String(80), nullable=False)

    lot: Mapped[Lot] = relationship(back_populates="excluded_cities")

    __table_args__ = (UniqueConstraint("lot_id", "city", name="one_exclusion_per_city_per_lot"),)


class ListingApproval(UUIDPrimaryKey, TimestampMixin, Base):
    """Append only record of every approval decision on a lot.

    This table is never updated and never deleted. It is the evidence a brand
    is promised: who approved what, when, and at which protection level. The
    initial migration adds a trigger that blocks UPDATE and DELETE, because an
    audit trail that can be edited is not an audit trail.
    """

    __tablename__ = "listing_approvals"

    lot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lots.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[ApprovalAction] = mapped_column(nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_role: Mapped[str] = mapped_column(String(16), nullable=False)
    visibility_at_action: Mapped[Visibility] = mapped_column(nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), default=None)
    # The exact listing payload at the moment of approval, so a later edit
    # cannot change what the brand actually agreed to.
    snapshot: Mapped[dict[str, object] | None] = mapped_column(default=None)

    lot: Mapped[Lot] = relationship(back_populates="approvals")

    __table_args__ = (Index("ix_approvals_lot_created", "lot_id", "created_at"),)


def percent_off(original: int, price: int) -> float:
    """How far below the original a price is, as a percentage to two places."""
    if original <= 0:
        return 0.0
    return round((1 - price / original) * 100, 2)


@event.listens_for(Lot, "before_insert")
@event.listens_for(Lot, "before_update")
def _derive_lot_price(_mapper: object, _connection: object, lot: Lot) -> None:
    """Keep the lot total equal to selling price times pieces on every write."""
    if lot.selling_price_per_piece_pkr is not None and lot.total_pieces is not None:
        lot.lot_price_pkr = lot.selling_price_per_piece_pkr * lot.total_pieces
