import { Badge } from "@/components/ui/Card";
import { dateTime, pkr } from "@/lib/format";
import { type Locale, t } from "@/lib/i18n";

/** The price fields every lot carries, buyer or brand view alike. */
export type Priced = {
  retail_price_per_piece_pkr: number;
  selling_price_per_piece_pkr: number;
  discounted_price_per_piece_pkr?: number | null;
  offer_ends_at?: string | null;
  effective_price_per_piece_pkr: number;
  offer_active: boolean;
  discount_percent: number;
};

/**
 * A lot's price the way brands show it: the original struck through, the
 * price a buyer pays now, the discount worked out by the server, and the
 * offer and its end when one is running (ADR 0008).
 *
 * The struck through price is announced as the original price, because a
 * screen reader reads a line through as nothing at all.
 */
export function PriceTag({
  lot,
  locale,
  size = "md",
}: {
  lot: Priced;
  locale: Locale;
  size?: "md" | "lg";
}) {
  const reduced = lot.effective_price_per_piece_pkr < lot.retail_price_per_piece_pkr;
  return (
    <div>
      <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span className={size === "lg" ? "text-2xl font-semibold" : "text-base font-semibold"}>
          {pkr(lot.effective_price_per_piece_pkr)}
        </span>
        <span className="text-sm text-ink-soft">{t(locale, "catalog.perPiece")}</span>
        {reduced ? (
          <span className="text-sm text-ink-faint">
            <span className="sr-only">{t(locale, "price.original")}: </span>
            <s>{pkr(lot.retail_price_per_piece_pkr)}</s>
          </span>
        ) : null}
        {reduced ? (
          <span className="text-sm font-semibold text-ok">
            {t(locale, "catalog.percentOff", { percent: Math.round(lot.discount_percent) })}
          </span>
        ) : null}
      </p>
      {lot.offer_active ? (
        <p className="mt-1 flex flex-wrap items-center gap-2 text-xs">
          <Badge tone="accent">{t(locale, "price.offer")}</Badge>
          <span className="text-ink-soft">
            {t(locale, "price.normally", { amount: pkr(lot.selling_price_per_piece_pkr) })}
            {lot.offer_ends_at
              ? ` · ${t(locale, "price.until", { date: dateTime(lot.offer_ends_at) })}`
              : ""}
          </span>
        </p>
      ) : null}
    </div>
  );
}
