import { Coins } from "lucide-react";
import { Link } from "react-router-dom";

import { useCredits } from "../../hooks/useCredits";
import { Alert, ButtonLink } from "../ui";

export function CreditNotice({
  id,
  onlyEmpty = false,
  inSettings = false,
}: {
  id?: string;
  onlyEmpty?: boolean;
  inSettings?: boolean;
}) {
  const { total, source, outOfCredits } = useCredits();
  if (total === undefined || source === undefined) return null;
  const amount = `${total} ${total === 1 ? "crédito" : "créditos"}`;

  if (outOfCredits) {
    return (
      <Alert id={id} tone="warning" title="IA incluida: 0 créditos">
        <p>
          {inSettings
            ? "Guarda, prueba y activa tu clave en un proveedor de abajo para seguir usando la IA."
            : "Conecta tu clave para seguir usando la IA, sin límite de créditos."}
        </p>
        {!inSettings && (
          <div>
            <ButtonLink to="/settings" variant="secondary">
              Conectar mi clave
            </ButtonLink>
          </div>
        )}
      </Alert>
    );
  }

  if (onlyEmpty || (source !== "USER" && total === 0)) return null;

  return (
    <div id={id} className="space-y-1 rounded-surface border border-line bg-surface-subtle/50 p-3 text-sm">
      <p className="flex items-start gap-2 font-medium text-text-primary">
        <Coins aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
        {source === "USER"
          ? `Usas tu clave: no gastas créditos. Te quedan ${amount} de IA incluida.`
          : `IA incluida: ${amount}; conecta tu clave para seguir sin gastar créditos.`}
      </p>
      {source !== "USER" && (
        <>
          <p className="text-text-muted">
            Cada plan o refuerzo con IA gasta 1 crédito y se devuelve si falla. El asistente y la corrección no
            gastan, pero necesitan al menos 1.
          </p>
          {!inSettings && (
            <Link to="/settings" className="inline-flex min-h-11 items-center font-medium text-action hover:underline">
              Conectar mi clave
            </Link>
          )}
        </>
      )}
    </div>
  );
}
