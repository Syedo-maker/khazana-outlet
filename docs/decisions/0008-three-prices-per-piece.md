# 0008: Three prices per piece, and one effective price everything reads

- **Status:** accepted
- **Date:** 2026-12-01
- **Decided by:** the repository owner, on review of the 2026-11-30 plan
- **Affects:** lots, orders, search, bargaining, markdowns, the AI tools, the web app
- **Amends:** [0001](0001-ai-value-bands.md) (which price the agents start from)

## Context

A lot had two prices: the retail price per piece and a total for the whole
lot. Brands show prices differently: the original price struck through, the
normal selling price, and sometimes an offer for a while. Shops think per
piece. A lot total that did not divide by the piece count also forced a
rounding adjustment onto whoever bought the last pieces.

## Decision

1. **Three prices, per piece, in whole rupees.**
   `retail_price_per_piece_pkr` is the original price. `selling_price_per_piece_pkr`
   is the normal price on Khazana Outlet and is required.
   `discounted_price_per_piece_pkr` is an optional offer, with an optional
   `offer_ends_at`.
2. **The rule is in the database:** `0 < discounted < selling <= original`.
   The service repeats it to give the brand a sentence instead of a constraint
   error, and checks the brand's discount band: the selling price must sit
   inside it, and an offer may not go past its deepest discount.
3. **One effective price.** While an offer runs, a piece costs the discounted
   price; otherwise the selling price. Orders, quotes, carts, pools, mixed lots,
   search sorting and filters, recommendations, the profit helper and the
   assistant all read this one value. The discount shown to buyers is computed
   from it against the original price, never stored.
   An offer ends by the clock alone: past `offer_ends_at` the effective price
   is the selling price at once, with no job to run. The ended offer stays on
   the row until the brand's next edit of the lot, which clears it and records
   that in the audit trail, so an offer that has ended can never block an edit.
4. **The lot total is derived:** selling price times pieces, kept by a listener
   before every write and by a constraint. Every order is pieces times one
   whole rupee price, so the rounding adjustment ends for new orders. Orders
   keep their own snapshot of what was paid.
5. **Offers are not material.** Setting, changing or ending an offer keeps a
   live lot live. Changing the original or the selling price still costs the
   approval, as changing the lot price did.
6. **Automatic markdowns set only the discounted price,** never the selling
   price, inside the markdown floor and step of ADR 0001, and only below the
   selling price. A markdown offer has no end; the brand can end it.
7. **Bargaining starts from the effective price.** The floor is still the
   brand's policy row (percent off the original); a lot whose floor is at or
   above the effective price is not open to bargaining.

## Migration

Migration 0022 gives every existing lot the selling price buyers were already
charged per piece: the lot price divided by the pieces, rounded up. The lot
total is then recomputed from it, so it can rise by less than one rupee per
piece. No offer is created.

## Consequences

- One place to read a price, so an offer cannot be honoured on one screen and
  missed on another.
- The old lot total input is accepted for a while as a deprecated alias, only
  when it divides exactly by the pieces.
- A markdown no longer changes the brand's own selling price; ending the offer
  returns the lot to it.
