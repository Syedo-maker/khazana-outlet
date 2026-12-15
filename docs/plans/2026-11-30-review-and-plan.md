# Khazana Outlet: end to end review and phased plan

Written 2026-11-30 and reviewed by the repository owner the same day; the
decisions are recorded at the end. Phases 1 to 4 are approved to start, one
pull request into `develop` each, with a report and a go ahead between phases. The review findings come from reading the code, running the
whole test suite, and visiting every page of the running production stack
(staging settings) as each role.

## Skills used, and for what

| Skill | Used for |
| --- | --- |
| find-skill | Searched for skills covering the request. Design, deployment, accessibility, video and schema skills were already installed. Two gaps searched online, see "Skills not installed" below |
| ui-ux-pro-max | Design system direction (`--design-system`), UX rules (touch targets, forms, RTL), and the pre delivery checklist used in Part A |
| frontend-ui-engineering | Accessibility (WCAG 2.1 AA) checklist, component architecture rules, "AI aesthetic" checks used to judge the theme |
| vibe-ship | Audit mode on the existing Dockerfiles, compose files and workflows (`scripts/audit.py`), and the deployment shape for Part E |
| database-schema-designer | Schema design for brand categories, the three price model and the stock adjustment log (constraints, indexes, RLS, migrations) |
| demo-video | Method for Part F: Playwright recording, injected captions, frame checks before delivery |
| security-review | Not run as a separate pass here: the 2026-11-28 scans (ZAP, Trivy, pip-audit, npm audit, gitleaks) are recent. Each phase below ends with a security review of its own diff |

**Skills you named that are not installed:**

- **"Product engineering"**: no such skill is installed. The closest installed
  ones are frontend-ui-engineering (UI engineering) and database-schema-designer
  (data model). A community "product-engineering" skill exists on claudskills.com
  (author devantler-tech) and a "product-capability" skill on skills.sh
  (affaan-m/everything-claude-code). Neither is vetted. See decision 12.
- **A dedicated testing skill**: none installed. Candidates found:
  Jeffallan/claude-skills "playwright-expert" and testdino-hq "playwright-skill".
  Not vetted or installed. demo-video already carries a Playwright method, and
  the project's own Playwright setup is solid, so this plan does not depend on
  either.

**One deliberate departure from a skill's output:** ui-ux-pro-max's generator
proposed a purple palette with Playfair Display as the body font. The project
already has a deliberate, contrast checked token set (deep green and warm
amber, 8px maximum radius, semantic names), and Playfair has no Urdu glyphs and
reads poorly at small sizes on phones. The plan keeps the existing palette and
extends it rather than replacing it. frontend-ui-engineering flags purple
palettes as the generic "AI look", which agrees.

---

## Part A: what the review found

### Does it work end to end?

Yes, for the paths that exist. Evidence:

- 1,010 API tests pass with 90% line coverage, PostgreSQL only tests pass, offline AI evals pass,
  and the browser money paths pass for both settlement modes against the
  production stack through HTTPS (2026-11-28 and again today).
- A crawl of 228 page views (every page, three roles plus public pages, three
  languages, desktop 1280 px and phone 390 px) found **no horizontal scroll,
  no wrong text direction, no page errors**, and no raw translation keys except
  audit action codes. Screenshots are kept for Phase 6.

What the flows are missing is mostly product capability, not breakage:

| Flow | State |
| --- | --- |
| Reseller: invite link, join, business profile, verification, browse, order (cash on delivery), confirm, dispute | Works. Browser test covers order to confirmation only |
| Brand: invite link, register brand, verification documents, create lot, manifest, photos, approve, ship with own courier, delivered, commission invoice | Works. Browser test covers ship to commission only; listing and approval have API tests only |
| Admin: invites, verification, listings, disputes, commission invoices, settings, audit | Works. No browser tests |
| Stock change after listing (sold elsewhere) | **Not possible on a live lot.** Any change to pieces or the manifest sends the lot back to draft and needs approval again (`catalog_service._require_editable`) |
| Brand's own categories | **Do not exist.** Brands pick from the platform's taxonomy, which only an admin can change |
| A sale price or offer separate from the normal price | **Does not exist.** Two prices only: retail per piece and a lot total |
| Getting a new sign in link after the 30 day session ends | Needs the admin to make one by hand; there is no "send me a new link" request |
| Waiting list | Not deployed. `landing/index.html` is not served by anything, and its form posts to a placeholder Formspree address |

### Findings, by severity

Severity: **High** means a user or the business is affected now; **Medium**
means quality or trust; **Low** means polish.

| # | Finding | Where | Severity | Fixed in |
| --- | --- | --- | --- | --- |
| A1 | A live lot's stock cannot be corrected without losing its approval | `services/catalog_service.py` (`_require_editable`, `MATERIAL_FIELDS`) | High | Phase 2 |
| A2 | No brand owned categories; brands depend on the admin taxonomy | `models/catalog.py` `Category`, `app/lots/new` | High (supervisor requirement) | Phase 3 |
| A3 | Price model has retail and lot total only; no selling price per piece, no offer price | `models/catalog.py` `Lot`, `order_service.price_purchase` | High (supervisor requirement) | Phase 1 |
| A4 | The two Add Product fields the supervisor asked to remove do not exist in this code: there is no barcode anywhere, and no per product haggling floor. The only floor is the brand wide "Bargaining floor, percent off retail" on the dashboard | `app/dashboard`, `components/AgentSettings.tsx` | Decision needed | Phase 4, decision 1 |
| A5 | The public home page is one heading and a Sign in button; there is no landing page in the deployed app | `app/page.tsx` | High (first impression) | Phase 7 |
| A6 | `landing/index.html` copies the colour tokens by hand and has drifted: its `--ink-faint` is the old low contrast `#6e7d76` the app replaced with `#5b6862` | `landing/index.html` line 15 | Medium | Phase 7 |
| A7 | The landing page promises "your money held until you confirm", which is false in the pilot (cash on delivery to the brand); it is English only | `landing/index.html` lines 347, 363, 534 | High (misleading) | Phase 7 |
| A8 | Waiting list form posts to a placeholder Formspree address | `landing/index.html` line 573 | High | Phase 7 |
| A9 | No icon system: one file uses an SVG; every action is text only | `apps/web` | Medium | Phase 6 |
| A10 | Hard coded danger tint `#fdecec` twice; dark mode background hard coded in CSS; no `danger.subtle`, `ok.subtle`, `warn.subtle` tokens | `components/ui/Card.tsx:50`, `components/ui/States.tsx:62`, `app/globals.css` | Low | Phase 6 |
| A11 | 19 raw `<input>`, `<select>`, `<button>` elements bypass the shared components (checkboxes, file pickers, a few selects) | `app/catalog`, `app/dashboard`, `app/lots/[id]`, `app/sizes`, `app/join`, `app/mixed-lot` | Low | Phase 6 |
| A12 | axe: content outside landmarks on 37 pages (moderate) | `components/AppShell.tsx` (demo banner and skip link outside `main`/`header`) | Medium | Phase 6 |
| A13 | axe: scrollable tables not reachable by keyboard (serious) | `/admin/audit`, `/lots/[id]` manifest, `/sizes` | Medium | Phase 6 |
| A14 | axe: heading levels skipped | `/admin/review`, `/cart`, `/forecast`, `/invoices` | Low | Phase 6 |
| A15 | Touch targets under 44 px on phones: inline links in lists (lot titles, order codes, amounts) and footer links; 38 page views affected | `/lots`, `/catalog`, `/orders`, `/admin/payments`, `/admin/payouts`, footer | Medium | Phase 6 |
| A16 | Urdu renders in a generic serif fallback on Windows and desktop browsers: the Nastaliq font is named but never loaded (Android usually has it) | `tailwind.config.ts` `fontFamily.urdu` | Medium | Phase 6, decision 7 |
| A17 | Admin pages ignore the language setting (English only by design) | `components/admin/AdminPage.tsx` | Low, unless admins need Urdu | Decision 8 |
| A18 | Phone catalogue shows the whole filter form above the results, a long scroll before any stock | `app/catalog/page.tsx` | Medium | Phase 6 |
| A19 | Catalogue result cards showed empty photo boxes in a full page capture; may be lazy loading rather than a bug | `components/LotCard.tsx`, `AuthedImage.tsx` | To verify | Phase 6 |
| A20 | Audit log shows raw action codes (`order.shipped`) | `app/admin/audit` | Low | Phase 6 |
| A21 | `/admin/audit` takes 3 to 6 s to load | `api/routers/admin.py` audit query | Low | Phase 5 (measure), Phase 6 |
| A22 | Redis runs in every environment and nothing uses it; the `redis` Python package is never imported | `docker-compose*.yml`, `pyproject.toml` | Low (cost on Azure) | Phase 8 |
| A23 | `faker` dev dependency unused | `apps/api/pyproject.toml` | Low | Phase 5 |
| A24 | Local `node_modules` has Next 15.5.27; the lockfile pins 15.5.29 (images are correct) | developer machine | Low | Phase 5 (`npm ci`) |
| A25 | Release workflow has no image scan of its own (CI scans the repository) | `.github/workflows/release.yml` | Low | Phase 8 |
| A26 | Web types are written by hand in `lib/market.ts` and `lib/api.ts`; nothing checks them against the API, so they can drift | `apps/web/lib` | Medium | Phase 5 |
| A27 | The walkthrough video shows the old platform payment flow, with no visible cursor or click marks, English only | `e2e/walkthrough.mjs` | Medium | Phase 9 |
| A28 | The supervisor's "Toys and toys" concern: today categories are chosen from a list, so free typing duplicates cannot happen, but brands cannot add their own | `app/lots/new` | Covered by A2 | Phase 3 |

### Dependencies

| Package | Installed | Latest | Note |
| --- | --- | --- | --- |
| next, eslint-config-next | 15.5.29 (lockfile) | 16.4.6 | 16 is a major release; stay on 15.5 for now, upgrade as its own task |
| react, react-dom | 19.3.0 | 19.3.1 | Patch, take it |
| tailwindcss | 3.4.19 | 4.3.5 | Major rewrite of configuration; not worth it during the design work |
| typescript | 5.9.3 | 7.0.2 | Major; later |
| eslint | 9.39.5 | 10.16.0 | Major; later |
| @playwright/test | 1.58.2 | 1.65.1 | Take it in Phase 5 (newer browsers, fixes) |
| Python runtime packages | | | All at most a patch behind (SQLAlchemy 2.1.4 to 2.1.9, psycopg 3.3.6 to 3.3.9, uvicorn, httpx, anthropic). Take them in Phase 5 |
| ruff 0.16.10, mypy 2.4.0 | pinned | 0.17.6, 2.4.1 | Pinned on purpose (CLAUDE.md); upgrade with a reformat commit |
| redis (Python) | 8.1.0 | | Unused, remove |
| faker | | | Unused, remove |

Vulnerabilities: none open. The production images have no fixable high or
critical advisories after the 2026-11-28 fixes; `npm audit` and `pip-audit`
are clean.

vibe-ship audit: 2 "critical", both false positives (the development database
password in `docker-compose.yml` and test only values in CI); the exposed
database port is the development 55432; one real gap (A25).

### Test coverage today

API line coverage is 90% (13,069 statements, 1,276 not run by pytest). The
lowest figures are expected and not gaps: the AI eval suites (45 to 68%) run
in CI's separate eval job, not under pytest, and `db.py` and the vector paths
in `ai/embeddings.py` (59 to 69%) run in the PostgreSQL only tests. The real
gaps are `ai/features/brand_assistant.py` (67%) and
`ai/features/listing_from_photos.py` (73%), whose failure branches have no
tests. The web app has no unit or coverage measurement; it is tested only
through the browser money paths. Phase 5 covers both.

### UI and theme against the design system

The theme is deliberate and mostly consistent: semantic tokens only, one type
scale, 8 px maximum radius, focus ring on everything, reduced motion respected,
contrast measured. Every place that does not match is in A6, A9 to A16, A18 and
A20 above. Empty and error states exist on every list page (`EmptyState`,
`ActionError`, `Loaded`); they are text only, with no icon or next step on some
pages, which Phase 6 adds.

---

## The phases

Ordered so the risky model changes (prices, stock, categories) land first,
behind tests written first, and visual work comes after the model is stable.
Each phase is its own feature branch and pull request into `develop`, with the
CLAUDE.md gates (tests first, `dev.ps1 check`, pre push gate, no em dashes, no
AI attribution).

Effort is in working days for one engineer, including tests and docs.

### Phase 1: The price model (three prices per product)

**Goal.** Every product has an original price, a selling price and an optional
discounted price, per piece, as whole rupees, validated
`discounted < selling <= original`, with the discount shown automatically, and
every money path (orders, bargaining, markdowns, search, AI pricing, invoices)
reading one rule for "what does this cost now".

**Exact changes.**

- `lots`: rename `retail_price_per_piece_pkr` to `original_price_per_piece_pkr`;
  add `selling_price_per_piece_pkr` (required) and
  `discounted_price_per_piece_pkr` (nullable) with optional `offer_ends_at`.
  `lot_price_pkr` becomes derived (selling per piece times pieces) and stops
  being entered.
- Database checks: all prices `> 0`; `selling <= original`;
  `discounted is null or discounted < selling`. The brand policy band
  (`min_discount_percent`, `max_discount_percent`) is checked in the service
  against selling versus original, as today.
- One function, `effective_price_per_piece(lot, now)`, returns the discounted
  price while an offer is active, otherwise the selling price. Orders, quotes,
  cart, search sort and the AI assistant tools use only this.
- Discount percent is computed, never stored:
  `round((original - effective) / original * 100)`.
- **Markdowns** write the discounted price, never the selling price, inside the
  existing markdown floor (percent off original) and step. A markdown that would
  reach the selling price is skipped. The brand's own selling price stays the
  reference point.
- **Bargaining** starts from the effective price; the floor stays the brand
  policy row (percent off original), clamped to never exceed the effective price.
  ADR 0001's four conditions are unchanged; ADR 0001 gets a short amendment
  naming the new reference price. New ADR 0008 records the price model.
- Orders keep their snapshot (`unit_price_pkr`); old orders are untouched.
- Migration 0022 backfills: original from retail; selling from the per piece
  price existing orders already use (`ceil(lot_price / total_pieces)`);
  discounted empty. The rounding adjustment stays only for lots created before
  the migration.
- Web: product form gets the three prices with a live discount and margin
  preview; product cards show original struck through, the effective price, the
  discount badge, and "Offer ends ..." when set. Three languages.
- Generated TypeScript types from `docs/openapi.json` (pulled forward from
  Phase 5 because this phase changes API shapes).

**Files.** `models/catalog.py`, migration 0022, `services/catalog_service.py`,
`order_service.py`, `markdown_service.py`, `bargaining_service.py`,
`search_service.py`, `ai/features/pricing.py`, `ai/tools/*`, routers
`catalog.py` and `orders.py`, `seed.py`, `apps/web/app/lots/*`,
`components/LotCard.tsx`, `app/catalog/*`, `lib/market.ts`, i18n,
`docs/decisions/0001` and new `0008`, `docs/api-reference.md`.

**Skills.** database-schema-designer, frontend-ui-engineering.

**Tests that prove it.** Constraint tests (every invalid combination refused by
the database, not only the service); property tests that the order total,
bargaining clamp and markdown clamp never cross the three price rule
(extending `test_money_properties.py`); migration up, down, up on PostgreSQL and
SQLite with real seeded rows; order pricing uses the effective price before and
after an offer ends; the browser money paths updated.

**Risks.** Touches every money path; a mistake here charges the wrong price.
Mitigated by the property tests and by keeping order snapshots. Seed and eval
fixtures need regenerating (offline fixtures depend on prompt values that
include prices; the pricing eval needs one live re-record, about USD 0.10).

**Effort.** 5 to 6 days.

### Phase 2: Editing products after listing, including stock

**Goal.** A brand can correct stock and details on a live product without
losing approval when the change cannot surprise a buyer, every stock change is
logged with who, when, old value, new value and reason, and the manifest rules
still hold.

**Exact changes.**

- New `stock_adjustments` table, append only (database trigger refuses update
  and delete, as `order_events` does), brand scoped with RLS: lot, manifest line,
  size, colour, old pieces, new pieces, change, reason (`sold_elsewhere`,
  `damaged`, `count_correction`, `returned_to_stock`, `other`), note, user,
  time. Plus the existing audit log entry.
- `POST /lots/{id}/stock-adjustments`: the brand chooses which sizes and colours
  change, because the manifest must still add up to the total. A total only edit
  on a lot with a manifest is refused with "choose which sizes and colours".
  The example: 11 pieces, 4 sold on WhatsApp, the brand lowers the right lines by
  4 and the lot shows 7.
- Rules, enforced under a row lock on the lot:
  - New total can never go below pieces reserved by open orders.
  - **Decreases** keep the approval (fewer pieces at the same per piece price
    cannot mislead a buyer). **Increases** need approval again (decision 3).
  - Minimum order is lowered automatically if it would exceed the new total, and
    the brand is told.
  - The lot total price follows automatically, because Phase 1 made the per
    piece price the stored value.
  - Reducing to zero ends the listing as "sold out" (withdrawn with reason), not
    a database violation.
  - Carts, pools and open negotiations that ask for more than remains are
    trimmed or closed, and the buyer sees why.
- Non stock edits on a live lot: title, description, season and photos stay
  material (re approval); prices follow Phase 1 rules (a new offer price is not
  material; raising the selling price is).
- Web: an "Adjust stock" panel on the product page with a reason picker and the
  history table; three languages.

**Files.** `models/catalog.py`, migration 0023, `services/catalog_service.py`,
new `services/stock_service.py`, `order_service.py`, `pool_service.py`,
`bargaining_service.py`, `routers/catalog.py`, `apps/web/app/lots/[id]`,
new `components/StockPanel.tsx`, i18n, `docs/database-schema.md`.

**Skills.** database-schema-designer.

**Tests.** The 11 to 7 example end to end over HTTP; below reserved refused;
concurrent adjustment and checkout cannot oversell (PostgreSQL test with two
sessions); append only trigger refuses updates; RLS hides other brands' history;
a browser test of the panel.

**Risks.** Overselling under concurrency (mitigated by the lot row lock already
used by checkout). Decision 3 changes the rules.

**Effort.** 4 days.

### Phase 3: Categories as the brand's own section

**Goal.** Brands manage their own categories in a Categories section, pick one
from a list when adding a product, can never create "Toys" and "toys" as two,
and can rename and archive; buyer search and the AI keep using the platform
taxonomy.

**Exact changes.**

- New `brand_categories`: brand, name, `name_key` (lower case, trimmed, inner
  spaces collapsed, Unicode normalised so Urdu names compare correctly), the
  platform category it maps to, archived at. Unique `(brand_id, name_key)`
  across live and archived rows, so renaming to an archived name offers
  "restore it" instead of making a twin. RLS and a brand index.
- **Mapping to the platform taxonomy.** Each brand category maps to exactly one
  platform leaf category, chosen when it is created (with an AI suggestion the
  brand confirms, inside the existing gateway and budget). `lots.category_id`
  stays and is set from the mapping, so search filters, recommendations,
  forecasts and the AI `{category_list}` all keep reading the platform taxonomy
  unchanged. Changing a mapping re points that brand's products in one
  transaction and reindexes them.
- Archive: allowed at once if no live, draft or pending products use it;
  otherwise the brand must choose a destination category, and the products move
  in the same transaction, logged.
- Rename changes the display name only; it never touches the mapping.
- Migration 0024 creates one brand category per platform category each brand
  already uses, named after it, so existing products keep working.
- Web: a "Categories" navigation item for brands (list, add, rename, archive
  with a move dialog); the product form shows only the brand's live categories,
  with "Add a category" inline. Admin sees each brand's mappings.

**Files.** `models/catalog.py` or new `models/brand_category.py`, migration
0024, new `services/category_service.py`, `catalog_service.py`,
`search_index.py`, new router, `app/categories/*`, `app/lots/new`,
`app/lots/[id]`, `components/AppShell.tsx`, i18n.

**Skills.** database-schema-designer, frontend-ui-engineering.

**Tests.** Case, space and Unicode duplicates refused (`Toys`, ` toys `,
`TOYS`); archive with products requires a destination and moves them; search by
platform category still finds products from mapped brand categories; the AI
listing prompt still receives the platform list; RLS isolation.

**Risks.** Search and recommendation regressions if the mapping is wrong
(mitigated by keeping `lots.category_id`).

**Effort.** 4 days.

### Phase 4: Add Product form cleanup

**Goal.** Act on the supervisor's removal request correctly, given that the two
fields do not exist in this form (A4).

**Exact changes, depending on decision 1.**

- **Barcode:** nothing to remove. Nothing in the API, the AI manifest schema
  (size, colour, pieces only), the CSV import or the database uses a barcode.
  Recommend confirming with the supervisor which screen they saw.
- **"Lowest price you will accept when haggling":** the only such setting is the
  brand wide bargaining floor in policy, which ADR 0001 requires: with no floor,
  the bot has no room and bargaining is off. Options:
  1. **Keep it in brand settings, off the product form (recommended).** It is
     already off the product form; label it clearly in Settings. No ADR change.
  2. Remove it, and let bargaining go no lower than the discounted price from
     Phase 1 (or the selling price when there is no offer). ADR 0001 is amended:
     the floor becomes the brand's own offer price, which is still a brand set
     value and still clamped in code.
  3. Remove bargaining entirely.
- Markdowns, manifest extraction and the CSV import are unaffected either way
  (checked: none of them reads a barcode or a per product floor).
- The form is rebuilt on the Phase 1 to 3 model: category from the brand's list,
  three prices with live discount, pieces, minimum order, city, season,
  description, then the existing manifest and photos steps.

**Files.** `app/lots/new`, `components/AgentSettings.tsx`, possibly
`bargaining_service.py` and ADR 0001.

**Tests.** Form submits create valid products; if option 2, property tests that
the bot never goes below the offer price.

**Effort.** 1 to 2 days.

### Phase 5: Tests for the whole project, and contracts

**Goal.** Every workflow is proven end to end through the real web app and API
to a correct final state, the web app and the API cannot drift, and coverage is
reported with every untested area named.

**Exact changes.**

- Browser suite (Playwright, phone and desktop, run against the production
  stack in CI), one spec per workflow, each asserting the final database state
  through the API:
  invite and join; brand registration and verification; categories; listing with
  three prices; approval; search; order (cash on delivery); manual tracking;
  delivered and refused; confirmation; commission invoice issued and paid; stock
  adjustments; bargaining (inside the band); price cuts (markdown offer);
  donations (redirections to partners); fraud and risk review; brand reports and
  admin reports; the AI manual paths with AI off.
- A small test data API in non production builds only (`/test/reset`,
  `/test/seed-scenario`), refused by the production guard, so specs do not depend
  on each other or on seed luck (today the platform brand can run out of lots
  after a few runs).
- **Contracts.** Generate TypeScript types from `docs/openapi.json` with
  `openapi-typescript` into `apps/web/lib/api-types.ts`; `market.ts` uses them;
  CI fails if the generated file is out of date or the web app does not type
  check against it. The existing OpenAPI fingerprint test stays on the API side.
- Coverage: API by `pytest-cov` (line and branch) published as a CI artifact,
  with a floor of 90% that may only rise, and the eval suites measured in the
  eval job so the number is honest; tests for the failure branches of the brand
  assistant and photo to listing features; web by Playwright coverage of the pages the suite visits; a
  written list of what stays untested and why.
- Housekeeping: remove `faker`, take the patch upgrades, `npm ci` locally,
  Playwright 1.65.

**Files.** `e2e/tests/*`, new `e2e/fixtures`, `apps/api/src/khazana/api/routers/testing.py`
(non production), `apps/web/lib/api-types.ts`, `.github/workflows/ci.yml`,
`docs/development.md`.

**Skills.** demo-video (Playwright method), frontend-ui-engineering.

**Expected untested, and why:** live AI calls (covered by offline evals and
recorded live runs; live in CI costs money), real SMS, WhatsApp, payment and
courier providers (switched off; sandboxes are tested), email delivery through a
real SMTP server (tested with a fake server), Oracle and Azure infrastructure
(covered by the smoke tests in Phase 8, run by hand).

**Risks.** Browser suites get flaky; mitigated by the test data API, one
scenario per spec and no shared state.

**Effort.** 6 to 8 days.

### Phase 6: One design system, applied everywhere

**Goal.** Landing, login and every dashboard share one set of tokens and
components, defined once; the accessibility findings are fixed.

**Exact changes.**

- Tokens move to one source, `apps/web/design/tokens.css` (CSS custom
  properties), read by Tailwind and by the landing page; adds `danger.subtle`,
  `ok.subtle`, `warn.subtle`, dark mode surfaces, spacing and shadow tokens.
  Removes `#fdecec` and the hard coded dark background (A10).
- Icons: Lucide (MIT, tree shaken, SVG, about 1 KB per icon) for actions,
  navigation and empty states; every icon only button gets a label (A9).
- Components added: `Checkbox`, `FileInput`, `IconButton`, `Badge` variants,
  `Table` with keyboard focusable scroll region (A11, A13).
- Fixes: landmarks (A12), heading order (A14), 44 px touch targets for list
  links and footer (A15), Urdu font loading (A16, decision 7), phone catalogue
  filters in a sheet behind a "Filters" button (A18), photo lazy loading checked
  (A19), human readable audit actions (A20).
- A "design" page in non production builds that renders every component in all
  three languages, for review and for screenshot tests.

**Files.** `apps/web/tailwind.config.ts`, `app/globals.css`, new
`design/tokens.css`, `components/ui/*`, `components/AppShell.tsx`, pages listed
in A11 to A20.

**Skills.** ui-ux-pro-max, frontend-ui-engineering.

**Tests.** axe in the browser suite with zero serious or critical violations on
every page in English and Urdu; screenshot comparisons of the design page in
three languages and two widths; the crawl repeated (no overflow, correct
direction, touch targets).

**Risks.** Visual regressions across 40 pages; mitigated by screenshot tests.

**Effort.** 5 days.

### Phase 7: Landing page, waiting list, login and sign up

**Goal.** A distinctive public landing page that explains Khazana Outlet to
brands and to resellers in three languages, a waiting list that works for free,
and login and sign up pages in the same design.

**Exact changes.**

- The landing page moves into the Next.js app at `/` (statically rendered, so it
  is fast on a phone), replacing `landing/index.html` and the current one line
  home page. Signed in users still go to their own start page.
- Content, true to the pilot (A7): two clear paths (I am a brand, I run a shop),
  how a sale works with cash on delivery to the brand, brand protection (private,
  unbranded, region lock), what it costs a brand (commission only), the beta and
  invite only status, questions brands ask first. No stock photography: real
  product views from the app (unbranded sample lots), a manifest example and an
  approval screen, which is the honest proof a template cannot fake.
- Design direction (ui-ux-pro-max, kept to the existing palette): a trade
  ledger feel rather than a discount site; deep green with amber used sparingly
  for the one primary action; type led layout; one subtle reveal on scroll that
  respects reduced motion; Urdu as a first class layout, not a translation
  pasted in.
- **Waiting list, free:** a `POST /waitlist` endpoint into a new `waitlist`
  table (name, business, city, role, WhatsApp number, consent, time), with a
  honeypot field and a per address rate limit; an admin "Waiting list" page with
  CSV export and a one click "Create invite" that turns an entry into an invite
  link. No third party form service, no account, nothing to pay. New entries
  raise one alert email a day through the existing alert system.
- **Login and sign up:** login restyled to the landing design. "Sign up" in an
  invite only beta is "Request access", which is the waiting list form with the
  role preselected; after an admin invites the person, the existing join page
  completes sign up. Add "Send me a new sign in link" on the login page, which
  records a request the admin sees (closes the 30 day session gap).

**Files.** `app/page.tsx`, new `app/(marketing)/*`, `app/login`, `app/join`,
new `app/request-access`, `app/admin/waitlist`, API `routers/waitlist.py`,
migration 0025, `landing/` removed or kept as an archive, i18n, `docs/`.

**Skills.** ui-ux-pro-max (landing structure, typography, motion), frontend-ui-engineering.

**Tests.** Waiting list submit, duplicate, honeypot and rate limit tests; admin
export and invite creation; the landing page in three languages at four widths
(375, 768, 1024, 1440) with axe; Lighthouse performance budget on a throttled
phone profile.

**Risks.** Spam on a public form (honeypot, rate limit, no email sent to the
submitter).

**Effort.** 5 days.

### Phase 8: Azure deployment

**Goal.** The cheapest Azure setup that runs the stack reliably on GitHub
Student Pack credit, in its own `deploy/azure/` folder, without changing the
existing compose setup, plus PowerShell smoke tests.

**Recommendation: one small virtual machine with Docker Compose, plus Azure's
managed PostgreSQL, plus Blob storage for backups.**

| Resource | Size | Monthly cost estimate (East US list prices) |
| --- | --- | --- |
| Virtual machine | B2pts v2 (ARM, 2 vCPU, 1 GiB) | USD 0: listed as always free, 750 hours a month, on Azure for Students |
| OS disk | 64 GB Premium SSD (P6) | USD 0 for 12 months (free tier), then about USD 10 |
| Public IPv4, static | Standard | about USD 3.65 |
| PostgreSQL flexible server | Burstable B1ms, 32 GB, with the `vector` extension allowed | USD 0 for 12 months (750 hours free), then about USD 12.41 compute plus about USD 3.70 storage |
| Blob storage | Hot LRS, backups and uploads copy | USD 0 for 12 months (5 GB), then cents |
| Outbound data | first 100 GB | USD 0 |
| **Total** | | **about USD 4 a month for the first 12 months, about USD 30 after** |

The USD 100 student credit covers the first year with room to spare. Prices
are list prices found 2026-11-30 and must be checked in the Azure pricing
calculator for the chosen region before deploying.

Why this and not the others:

- **1 GiB is tight and has to be proven:** the measured peak was 650 MB with
  PostgreSQL inside; without PostgreSQL and Redis (A22) the app containers
  peaked at about 470 MB with two API workers (API 259, scheduler 90, web 77,
  Caddy 43), and one worker saves roughly 100 MB more. Phase 8 measures this on the
  real VM and adds a 2 GB swap file. If it does not fit, the fallback is
  **B2als v2 (2 vCPU, 4 GiB) at about USD 27 a month**, which the credit covers
  for about three months.
- Container Apps: free grant is 180,000 vCPU seconds a month, enough for about
  50 hours of one full vCPU; three always on apps (API, web, scheduler) would
  cost roughly USD 15 to 30 a month and need the scheduler rewritten as jobs.
- App Service: a B1 plan is about USD 13 a month per plan, and the scheduler and
  Caddy do not fit its model.
- The images are already multi architecture, so the ARM VM needs no build
  changes.

**Exact changes (all in `deploy/azure/`).**

- `README.md`: step by step, from the student subscription to a live HTTPS URL,
  with the cost table and what to watch.
- `provision.ps1`: Azure CLI, idempotent: resource group, network security group
  (80 and 443 open, 22 only from your IP), VM with cloud init, static IP,
  PostgreSQL flexible server with `azure.extensions=VECTOR` and SSL required,
  firewall rule for the VM only, storage account and container, and a budget
  alert at USD 5 and USD 20.
- `cloud-init.yaml`: Docker, swap, the repository, firewall.
- `docker-compose.azure.yml`: an override that removes the `db` and `redis`
  services and points `DATABASE_URL` at Azure PostgreSQL with `sslmode=require`;
  everything else is the existing production file.
- `backup-to-blob.sh`: nightly `pg_dump` from Azure PostgreSQL plus the uploads
  volume, copied to Blob with `azcopy` and a managed identity (no keys on disk).
  Azure PostgreSQL also keeps its own 7 day backups.
- A `job_runs` table and `GET /admin/ops/status` (last run and result per
  scheduled job, newest backup age), needed for the scheduler smoke test.
- `smoke.ps1` (Windows PowerShell 5.1): checks, each printing pass or fail:
  HTTPS and certificate validity and expiry; `/api/health` and `/api/ready`;
  `/api/features` shows the pilot settings; sign in with a link made on the
  server through `az vm run-command`; create a listing for a dedicated smoke
  brand, approve it, place one cash on delivery order as the smoke reseller,
  ship, deliver, confirm, then clean up; scheduler jobs ran within their
  interval; newest backup in Blob is under 26 hours old.
- Remove Redis from the compose files (A22); add a Trivy scan to the release
  workflow (A25).

**Skills.** vibe-ship (deployment shape, hardening checklist, audit after
generation). The azure-prepare and azure-deploy skills are for the Azure
Developer CLI (`azd`) path, which this plan does not use because a single VM is
cheaper; they are an option if decision 10 chooses Container Apps.

**Tests.** `smoke.ps1` itself, run against the deployed server; vibe-ship
audit clean on the new files; the existing CI still green (the override does
not touch the base compose file).

**Risks.** Azure for Students limits which regions and VM sizes you can create;
B2pts v2 may not be offered in your allowed regions (fallback above). The
burstable PostgreSQL can be throttled under sustained load (fine for a pilot).

**Effort.** 4 days, plus your time for the steps that need your account.

### Phase 9: Walkthrough videos with click indicators

**Goal.** Six short videos a complete beginner can follow, in English and Urdu.

**Exact changes.**

- A recording harness (`e2e/walkthrough/`), based on the demo-video method:
  - Playwright videos never show the system pointer, so the harness draws its own:
    a cursor that glides to each target, a ripple and a short arrow on click, and
    a highlight ring on the element.
  - Every step: caption "what you pressed" then "what opened", for example
    "Add Product pressed, the product form opens", then a 1.5 s pause.
  - Captions come from one script file in English and Urdu (Urdu right to left,
    Nastaliq font), so both versions are the same flow.
- Flows: adding a category; adding a product with three prices; editing stock;
  placing an order; approving a lot; reading reports.
- Each video is also a passing test with assertions; converted to mp4 with the
  ffmpeg container image (ffmpeg is not installed locally); frames are extracted
  and checked before delivery; files named
  `YYYY-MM-DD-NN-khazana-<flow>-<en|ur>.mp4`.

**Files.** `e2e/walkthrough/*`, `docs/walkthroughs.md`.

**Skills.** demo-video.

**Tests.** Each recording run passes its assertions; frame checks confirm the
cursor, ripple, arrow and caption are visible on every step.

**Risks.** Recording depends on the features of Phases 1 to 7, so it runs last.

**Effort.** 3 days.

### Summary

| Phase | What | Effort | Depends on |
| --- | --- | --- | --- |
| 1 | Three price model, ADR 0008, generated types | 5 to 6 days | |
| 2 | Stock edits after listing, audit log | 4 days | 1 |
| 3 | Brand categories and mapping | 4 days | |
| 4 | Add Product form cleanup | 1 to 2 days | 1, 3, decision 1 |
| 5 | Whole project tests, contracts, coverage | 6 to 8 days | 1 to 4 |
| 6 | One design system, accessibility fixes | 5 days | |
| 7 | Landing page, waiting list, login and sign up | 5 days | 6 |
| 8 | Azure deployment and smoke tests | 4 days | can run in parallel after 5 |
| 9 | Walkthrough videos | 3 days | 1 to 7 |

About 37 to 41 working days in total.

---

## Decisions I need from you

1. **The two fields to remove.** Neither exists in the Add Product form. Barcode
   exists nowhere; the haggling limit is a brand wide setting on the dashboard.
   Which of Phase 4's options: keep the floor in brand settings (recommended),
   replace it with the offer price, or remove bargaining? And can you confirm
   with your supervisor which screen they saw?
2. **Price unit.** Three prices per piece (recommended: matches how shops think
   and keeps the lot total derived), or per lot?
3. **Stock increases on a live product.** Allowed without re approval, or
   (recommended) decreases only without re approval and increases re approved?
4. **Discounted price expiry.** Optional end date on offers (recommended), or
   offers that last until the brand removes them?
5. **Markdowns.** Write the discounted price and leave the selling price alone
   (recommended), or keep changing the selling price as today?
6. **Category mapping.** Brand confirms an AI suggested platform category when
   creating a category (recommended), or picks it by hand with no suggestion?
7. **Urdu font.** Self host Noto Nastaliq Urdu (looks right, about 300 to 500 KB
   per weight, one download) or Noto Naskh Arabic (lighter, about 100 KB, less
   traditional)?
8. **Admin language.** Keep the admin panel English only, or translate it too
   (adds about 2 days to Phase 6)?
9. **Landing page domain.** Same host as the app (`/`, recommended), or a
   separate domain later?
10. **Azure shape.** One VM plus managed PostgreSQL (recommended, about USD 4 a
    month for a year), or Container Apps (about USD 15 to 30 a month, less to
    manage)?
11. **Azure region.** Which regions your student subscription allows (the
    portal shows them); UAE North or Central India are closest if allowed.
12. **Unvetted skills.** Do you want me to vet and install a community
    "product engineering" or Playwright testing skill, or continue with the
    installed ones?
13. **Which phases to start,** and whether Phase 3 (categories) and Phase 6
    (design system) may run in parallel with Phases 1 and 2.

## Decisions, 2026-11-30

Recorded from the owner's review. These override any recommendation above that
differs.

1. **The two fields.** Keep the bargaining floor in brand settings. Remove
   nothing from the Add Product form. The owner will confirm with the
   supervisor which screen they saw. Phase 4 therefore only rebuilds the form on
   the new model; ADR 0001 is not changed for the floor.
2. **Prices per piece.**
3. **Stock on a live lot** may go down without re approval; any increase needs
   re approval.
4. **Offers** get an optional end date.
5. **Automatic price cuts** set only the discounted price, never the selling
   price.
6. **Categories.** AI suggests the platform category and the brand confirms. If
   the AI cap is reached or the call fails, the brand picks by hand.
7. **Urdu font.** Noto Nastaliq Urdu, subset, loaded only on Urdu pages, with
   `font-display: swap`.
8. **The admin panel** stays English only.
9. **The landing page** is at `/`, on the same host as the app.
10. **Azure.** One machine. Remove the unused Redis service. Phase 8 must prove
    the stack fits in 1 GiB; if it does not, stop and ask before choosing a paid
    machine. Oracle Always Free is the fallback.
11. **Region.** Not yet given; needed before Phase 8.
12. **Skills.** No community skills; continue with the installed ones.
13. **Order of work.** This plan is committed first. Then Phases 1 to 4 in order,
    one pull request into `develop` per phase, a report of what changed and the
    test results after each, and a go ahead before the next. No merge to `main`
    and no release tag.
