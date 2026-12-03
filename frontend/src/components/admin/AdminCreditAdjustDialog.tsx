import { useEffect, useId, useState, type FormEvent } from "react";

import { getApiErrorMessage } from "../../api/errors";
import type { AdminUserRowDTO } from "../../api/types";
import { useAdjustAdminCredits } from "../../hooks/useAdmin";
import { Dialog } from "../Dialog";
import { Alert, Button, Input, Textarea } from "../ui";

export function AdminCreditAdjustDialog({
  user,
  open,
  onClose,
}: {
  user: AdminUserRowDTO | null;
  open: boolean;
  onClose: () => void;
}) {
  const [deltaInput, setDeltaInput] = useState("10");
  const [note, setNote] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const adjustMutation = useAdjustAdminCredits();
  const reasonId = useId();

  useEffect(() => {
    if (!open || !user) return;
    setDeltaInput("10");
    setNote("");
    setIdempotencyKey(crypto.randomUUID());
    adjustMutation.reset();
  }, [open, user?.id]);

  if (!user) return null;

  const trimmedDelta = deltaInput.trim();
  const parsedDelta = trimmedDelta === "" ? NaN : Number(trimmedDelta);
  const isDeltaValid = Number.isInteger(parsedDelta) && parsedDelta !== 0;
  const currentBalance = user.credit_balance;
  const resultingBalance = isDeltaValid ? currentBalance + parsedDelta : currentBalance;
  const isNegativeBalance = isDeltaValid && resultingBalance < 0;
  const trimmedNote = note.trim();
  const isNoteValid = trimmedNote.length >= 3 && trimmedNote.length <= 255;

  let disabledReason: string | null = null;
  if (!isDeltaValid) {
    disabledReason = "Ingresa un número entero distinto de cero.";
  } else if (isNegativeBalance) {
    disabledReason = "El saldo resultante no puede ser negativo.";
  } else if (!isNoteValid) {
    disabledReason = "El motivo debe tener entre 3 y 255 caracteres.";
  }

  const canSubmit = disabledReason === null && !adjustMutation.isPending;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || !canSubmit) return;
    const key = idempotencyKey || crypto.randomUUID();
    try {
      await adjustMutation.mutateAsync({
        userId: user.id,
        body: {
          delta: parsedDelta,
          note: trimmedNote,
          idempotency_key: key,
        },
      });
      onClose();
    } catch {
      setIdempotencyKey(crypto.randomUUID());
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Ajustar créditos"
      description={`Usuario: ${user.email} (ID ${user.id})`}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="rounded-control border border-line bg-surface-subtle p-3 text-sm tabular-nums">
          <p className="text-text-muted">Vista previa de saldo</p>
          <p className="mt-1 font-display text-lg font-semibold text-text-primary">
            {currentBalance} →{" "}
            <span className={isNegativeBalance ? "text-state-error" : "text-state-success"}>
              {resultingBalance}
            </span>
          </p>
        </div>

        <Input
          id="admin-credit-delta"
          type="number"
          step={1}
          label="Ajuste de créditos"
          hint="Positivo para abonar, negativo para descontar."
          value={deltaInput}
          onChange={(event) => setDeltaInput(event.target.value)}
          error={isNegativeBalance ? "El saldo resultante no puede ser negativo." : undefined}
        />

        <Textarea
          id="admin-credit-note"
          label="Motivo del ajuste"
          placeholder="Ej. Compensación por error en generación de plan"
          rows={3}
          maxLength={255}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          hint={`${trimmedNote.length}/255 caracteres (mínimo 3).`}
        />

        {adjustMutation.isError && (
          <Alert tone="error">
            <p>{getApiErrorMessage(adjustMutation.error, "No se pudo ajustar los créditos.")}</p>
          </Alert>
        )}

        {disabledReason && (
          <p id={reasonId} className="text-sm text-text-muted">
            {disabledReason}
          </p>
        )}

        <div className="flex flex-col gap-2 sm:flex-row-reverse">
          <button
            type="submit"
            disabled={!canSubmit}
            aria-describedby={disabledReason ? reasonId : undefined}
            className="inline-flex min-h-11 min-w-11 flex-1 items-center justify-center rounded-full bg-action-fill px-5 py-3 text-sm font-semibold text-text-on-action transition-colors duration-micro hover:bg-action-hover disabled:cursor-not-allowed disabled:border disabled:border-control disabled:bg-surface-disabled disabled:text-text-muted motion-reduce:transition-none"
          >
            {adjustMutation.isPending ? "Guardando ajuste…" : "Confirmar ajuste"}
          </button>
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
