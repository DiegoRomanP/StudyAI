import { useState } from "react";
import { ArrowRight, Check } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { getApiErrorMessage } from "../api/errors";
import type { ProductDTO } from "../api/types";
import { AsyncState } from "../components/AsyncState";
import { PublicLayout } from "../components/PublicLayout";
import { Alert, Badge, Button, ButtonLink, Card, Skeleton } from "../components/ui";
import { useAppConfig } from "../hooks/useAppConfig";
import { useAuth } from "../hooks/useAuth";
import { formatPrice, useCheckout, useProducts } from "../hooks/useBilling";
import { createIdempotencyKey } from "../lib/idempotency";
import { supabase } from "../lib/supabase";

function perks(product: ProductDTO) {
  if (product.kind === "pass") {
    return [
      `${product.credits} créditos durante ${product.pass_days ?? 30} días`,
      "Metas ilimitadas y más documentos",
      "Los créditos del pase no se acumulan",
    ];
  }
  return [`${product.credits} créditos`, "No vencen nunca", "1 crédito = 1 plan nuevo o 1 repaso con IA"];
}

function ProductCard({ product, busy, onBuy }: { product: ProductDTO; busy: boolean; onBuy: () => void }) {
  return (
    <Card className="flex flex-col gap-4">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-display text-xl font-bold text-text-primary">{product.name}</h2>
          {product.kind === "pass" && <Badge color="brand">Pase mensual</Badge>}
        </div>
        <p className="font-display text-3xl font-bold text-text-primary">{formatPrice(product.price_cents)}</p>
        <p className="text-xs text-text-muted">IGV incluido · pago único</p>
      </div>
      <ul className="flex-1 space-y-2 text-sm text-text-muted">
        {perks(product).map((perk) => (
          <li key={perk} className="flex items-start gap-2">
            <Check aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-action" />
            {perk}
          </li>
        ))}
      </ul>
      <Button type="button" variant="secondary" disabled={busy} onClick={onBuy}>
        {busy ? "Abriendo el pago…" : "Comprar"}
      </Button>
    </Card>
  );
}

/** `/precios`: public. Buying needs a session; the payment happens on the gateway's page. */
export function PricingPage() {
  const { hasLogin, billingEnabled, signupBonusCredits, isPending: isConfigPending } = useAppConfig();
  const products = useProducts(billingEnabled);
  const checkout = useCheckout();
  const { session } = useAuth();
  const navigate = useNavigate();
  const [buying, setBuying] = useState<string | null>(null);

  function buy(code: string) {
    if (supabase && hasLogin && !session) {
      navigate("/login?next=/precios");
      return;
    }
    setBuying(code);
    checkout.mutate(
      // A fresh key per click: a double click while busy is blocked by the disabled button.
      { productCode: code, idempotencyKey: createIdempotencyKey() },
      {
        onSuccess: ({ checkout_url }) => window.location.assign(checkout_url),
        onError: () => setBuying(null),
      },
    );
  }

  if (isConfigPending) {
    return (
      <PublicLayout title="Precios">
        <div className="space-y-8 pt-4">
          <div className="max-w-2xl space-y-3">
            <Skeleton height={40} width="60%" />
            <Skeleton height={48} width="90%" />
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} height={256} />
            ))}
          </div>
        </div>
      </PublicLayout>
    );
  }

  if (!billingEnabled) {
    return (
      <PublicLayout title="Beta gratuita">
        <div className="space-y-8 pt-4">
          <div className="max-w-2xl space-y-3">
            <h1 className="font-display text-3xl font-bold text-text-primary sm:text-4xl">
              Beta gratuita — {signupBonusCredits} {signupBonusCredits === 1 ? "crédito incluido" : "créditos incluidos"}
            </h1>
            <p className="text-text-muted">
              Durante la beta gratuita no necesitas pagar ni agregar tarjeta. Tu cuenta incluye {signupBonusCredits}{" "}
              {signupBonusCredits === 1 ? "crédito gratis" : "créditos gratis"} para crear planes o repasos con IA; si una
              generación falla, te devolvemos el crédito.
            </p>
          </div>
          <Card className="max-w-2xl space-y-5">
            <div className="space-y-2">
              <h2 className="font-display text-xl font-bold text-text-primary">Qué incluye tu cuenta</h2>
              <p className="text-sm text-text-muted">Las compras están desactivadas temporalmente durante la beta.</p>
            </div>
            <ul className="space-y-2.5 text-sm text-text-muted">
              {[
                `${signupBonusCredits} ${signupBonusCredits === 1 ? "crédito" : "créditos"} incluidos al registrarte`,
                "1 crédito = 1 plan nuevo o 1 repaso con IA",
                "Subir material, crear metas y rendir tests es ilimitado y no gasta créditos",
                "Si una generación con IA falla, recuperas el crédito automáticamente",
              ].map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <Check aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-action" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <ButtonLink to="/inicio">
                Empezar a estudiar
                <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </ButtonLink>
            </div>
          </Card>
        </div>
      </PublicLayout>
    );
  }

  return (
    <PublicLayout title="Precios">
      <div className="space-y-8 pt-4">
        <div className="max-w-2xl space-y-3">
          <h1 className="font-display text-3xl font-bold text-text-primary sm:text-4xl">Paga solo por lo que usas</h1>
          <p className="text-text-muted">
            Cada plan nuevo o repaso con IA usa 1 crédito; subir material, crear metas y rendir tests no gasta nada. Tu cuenta
            empieza con {signupBonusCredits} {signupBonusCredits === 1 ? "crédito gratis" : "créditos gratis"} y, si una generación falla, te devolvemos el crédito.
          </p>
        </div>
        {checkout.isError && <Alert tone="error">{getApiErrorMessage(checkout.error, "No se pudo iniciar el pago. Inténtalo de nuevo.")}</Alert>}
        <AsyncState
          data={products.data}
          isLoading={products.isPending}
          isError={products.isError}
          isFetching={products.isFetching}
          onRetry={() => void products.refetch()}
          loadingLabel="Cargando precios"
          loading={
            <div className="grid gap-4 md:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} height={256} />
              ))}
            </div>
          }
          isEmpty={(list) => list.length === 0}
          empty={<p className="text-text-muted">Todavía no hay paquetes a la venta.</p>}
          initialErrorMessage="No se pudieron cargar los precios."
        >
          {(list) => (
            <div className="grid gap-4 md:grid-cols-3">
              {list.map((product) => (
                <ProductCard key={product.code} product={product} busy={buying !== null} onBuy={() => buy(product.code)} />
              ))}
            </div>
          )}
        </AsyncState>
        <p className="text-sm text-text-muted">
          Pagas con Yape o tarjeta a través de Mercado Pago. Puedes pedir la devolución de los créditos no usados dentro de los 7
          días de la compra.
        </p>
      </div>
    </PublicLayout>
  );
}
