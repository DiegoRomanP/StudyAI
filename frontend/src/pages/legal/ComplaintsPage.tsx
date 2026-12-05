import { useState, type FormEvent } from "react";

import { getApiErrorMessage } from "../../api/errors";
import { Alert, Button, Card, Input, Select, Textarea } from "../../components/ui";
import { useSubmitComplaint } from "../../hooks/useContact";
import { parseApiDate } from "../../lib/studyProgress";
import { LegalDocument } from "./LegalDocument";

interface ContactFields {
  name: string;
  email: string;
  kind: "reclamo" | "queja";
  detail: string;
  request: string;
}

const EMPTY: ContactFields = {
  name: "",
  email: "",
  kind: "reclamo",
  detail: "",
  request: "",
};

export function ComplaintsPage() {
  const [fields, setFields] = useState<ContactFields>(EMPTY);
  const submit = useSubmitComplaint();
  const set = (key: keyof ContactFields) => (event: { target: { value: string } }) =>
    setFields((f) => ({ ...f, [key]: event.target.value }));

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    submit.mutate({
      name: fields.name.trim(),
      document_id: "N/A",
      address: "N/A",
      phone: "N/A",
      email: fields.email.trim(),
      kind: fields.kind,
      amount_cents: null,
      detail: fields.detail.trim(),
      request: fields.request.trim(),
    });
  }

  if (submit.data) {
    const date = parseApiDate(submit.data.created_at)?.toLocaleString("es-PE", { dateStyle: "long", timeStyle: "short" });
    return (
      <LegalDocument title="Contacto y reporte de problemas">
        <Alert tone="success" title="Recibimos tu mensaje">
          <p>
            Código de seguimiento: <strong>{submit.data.code}</strong>
          </p>
          {date && <p>Fecha: {date}</p>}
          <p>Guarda este código como referencia. Te responderemos al correo que indicaste.</p>
        </Alert>
      </LegalDocument>
    );
  }

  return (
    <LegalDocument title="Contacto y reporte de problemas">
      <p>
        ¿Tienes dudas sobre el funcionamiento de StudyInFlow, encontraste un error técnico o deseas enviarnos una sugerencia?
        Completa este formulario y te responderemos al correo electrónico que indiques.
      </p>
      <Card>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              id="contact-name"
              label="Nombre"
              autoComplete="name"
              required
              maxLength={120}
              value={fields.name}
              onChange={set("name")}
            />
            <Input
              id="contact-email"
              label="Correo electrónico"
              type="email"
              autoComplete="email"
              required
              maxLength={254}
              value={fields.email}
              onChange={set("email")}
            />
          </div>
          <Select id="contact-kind" label="Motivo" value={fields.kind} onChange={set("kind")}>
            <option value="reclamo">Reportar un problema</option>
            <option value="queja">Consulta o sugerencia</option>
          </Select>
          <Textarea
            id="contact-detail"
            label="Detalle"
            hint="Describe qué ocurrió o cuál es tu consulta."
            required
            rows={4}
            maxLength={5000}
            value={fields.detail}
            onChange={set("detail")}
          />
          <Textarea
            id="contact-request"
            label="Respuesta o solución esperada"
            hint="Cuéntanos cómo podemos ayudarte."
            required
            rows={3}
            maxLength={2000}
            value={fields.request}
            onChange={set("request")}
          />
          {submit.isError && (
            <Alert tone="error">{getApiErrorMessage(submit.error, "No se pudo enviar tu mensaje. Inténtalo de nuevo.")}</Alert>
          )}
          <Button type="submit" disabled={submit.isPending}>
            {submit.isPending ? "Enviando…" : "Enviar mensaje"}
          </Button>
        </form>
      </Card>
    </LegalDocument>
  );
}
