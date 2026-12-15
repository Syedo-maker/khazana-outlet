"""Three prices per piece: original, selling and an optional offer.

``retail_price_per_piece_pkr`` stays and is the original price. New:
``selling_price_per_piece_pkr`` (required), ``discounted_price_per_piece_pkr``
and ``offer_ends_at`` (both optional). ``lot_price_pkr`` becomes derived:
selling price times pieces, held by a constraint.

Existing lots get the selling price buyers were already charged per piece,
the lot price divided by the pieces and rounded up, which is what
``order_service`` used. The lot total is then recomputed from it, so it can
rise by less than one rupee per piece. Orders keep their own snapshot of what
was paid and are not touched. ADR 0008.

Revision ID: 0022
Revises: 0021
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("lots") as batch:
        batch.add_column(sa.Column("selling_price_per_piece_pkr", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("discounted_price_per_piece_pkr", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("offer_ends_at", sa.DateTime(timezone=True), nullable=True))

    # Integer division rounding up, the same in PostgreSQL and SQLite.
    op.execute(
        "UPDATE lots SET selling_price_per_piece_pkr = "
        "(lot_price_pkr + total_pieces - 1) / total_pieces"
    )
    op.execute("UPDATE lots SET lot_price_pkr = selling_price_per_piece_pkr * total_pieces")
    if op.get_bind().dialect.name == "postgresql":
        # The updates leave deferred trigger events queued, and PostgreSQL will
        # not alter a table with events pending in the same transaction.
        op.execute("SET CONSTRAINTS ALL IMMEDIATE")

    with op.batch_alter_table("lots") as batch:
        batch.alter_column("selling_price_per_piece_pkr", nullable=False)
        batch.create_check_constraint(
            op.f("ck_lots_selling_within_original"),
            "selling_price_per_piece_pkr > 0 "
            "and selling_price_per_piece_pkr <= retail_price_per_piece_pkr",
        )
        batch.create_check_constraint(
            op.f("ck_lots_offer_below_selling"),
            "discounted_price_per_piece_pkr is null or (discounted_price_per_piece_pkr > 0 "
            "and discounted_price_per_piece_pkr < selling_price_per_piece_pkr)",
        )
        batch.create_check_constraint(
            op.f("ck_lots_lot_price_is_selling_times_pieces"),
            "lot_price_pkr = selling_price_per_piece_pkr * total_pieces",
        )


def downgrade() -> None:
    with op.batch_alter_table("lots") as batch:
        batch.drop_constraint(op.f("ck_lots_lot_price_is_selling_times_pieces"), type_="check")
        batch.drop_constraint(op.f("ck_lots_offer_below_selling"), type_="check")
        batch.drop_constraint(op.f("ck_lots_selling_within_original"), type_="check")
        batch.drop_column("offer_ends_at")
        batch.drop_column("discounted_price_per_piece_pkr")
        batch.drop_column("selling_price_per_piece_pkr")
