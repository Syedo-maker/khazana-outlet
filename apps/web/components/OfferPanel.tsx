"use client";

import { useState, type FormEvent } from "react";

import { ActionError } from "@/components/Feedback";
import { PriceTag } from "@/components/PriceTag";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Field, TextInput } from "@/components/ui/Field";
import type { LotDetail } from "@/lib/api";
import { pkr } from "@/lib/format";
import { useAction } from "@/lib/hooks";
import { type Locale, t } from "@/lib/i18n";
import { market } from "@/lib/market";

/** An ISO time as the browser's local "YYYY-MM-DDTHH:mm" for a datetime input. */
function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const when = new Date(iso);
  const local = new Date(when.getTime() - when.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

/**
 * The brand's offer on one lot: a discounted price below the selling price,
 * with an optional end. Changing it never costs the lot its approval, so a
 * live lot stays live.
 */
export function OfferPanel({
  lot,
  token,
  locale,
  onChanged,
}: {
  lot: LotDetail;
  token: string;
  locale: Locale;
  onChanged: () => Promise<void>;
}) {
  const action = useAction();
  // An offer past its end date is gone for buyers, so it does not fill the form.
  const running = lot.offer_active && lot.discounted_price_per_piece_pkr;
  const [price, setPrice] = useState(running ? String(lot.discounted_price_per_piece_pkr) : "");
  const [ends, setEnds] = useState(running ? toLocalInput(lot.offer_ends_at) : "");
  const offer = Number(price);
  const percent =
    offer > 0 ? Math.round((1 - offer / lot.retail_price_per_piece_pkr) * 100) : null;

  const save = (event: FormEvent) => {
    event.preventDefault();
    void action.run(async () => {
      await market.updateLot(token, lot.id, {
        discounted_price_per_piece_pkr: offer,
        offer_ends_at: ends ? new Date(ends).toISOString() : null,
      });
      await onChanged();
    });
  };
  const end = () =>
    void action.run(async () => {
      await market.updateLot(token, lot.id, { discounted_price_per_piece_pkr: null });
      setPrice("");
      setEnds("");
      await onChanged();
    });

  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle as="h2">{t(locale, "offer.title")}</CardTitle>
      </CardHeader>
      <CardBody>
        <PriceTag lot={lot} locale={locale} />
        <p className="mb-3 mt-3 text-sm text-ink-soft">{t(locale, "offer.body")}</p>
        <form className="grid max-w-xl gap-x-4 sm:grid-cols-2" onSubmit={save}>
          <Field
            label={t(locale, "price.discounted")}
            htmlFor="offer-price"
            hint={t(locale, "price.discountedHint", {
              amount: pkr(lot.selling_price_per_piece_pkr),
            })}
          >
            <TextInput
              id="offer-price"
              hasHint
              type="number"
              inputMode="numeric"
              min={1}
              max={lot.selling_price_per_piece_pkr - 1}
              step={1}
              required
              value={price}
              onChange={(event) => setPrice(event.target.value)}
            />
          </Field>
          <Field label={t(locale, "price.offerEnds")} htmlFor="offer-ends">
            <TextInput
              id="offer-ends"
              type="datetime-local"
              value={ends}
              onChange={(event) => setEnds(event.target.value)}
            />
          </Field>
          {percent !== null && percent > 0 ? (
            <p className="text-sm sm:col-span-2" role="status">
              {t(locale, "price.offerPreview", {
                percent,
                amount: pkr(offer * lot.available_pieces),
              })}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2 sm:col-span-2">
            <Button type="submit" loading={action.busy}>
              {t(locale, "offer.save")}
            </Button>
            {running ? (
              <Button type="button" variant="secondary" disabled={action.busy} onClick={end}>
                {t(locale, "offer.end")}
              </Button>
            ) : null}
          </div>
          <div className="sm:col-span-2">
            <ActionError message={action.error} />
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
