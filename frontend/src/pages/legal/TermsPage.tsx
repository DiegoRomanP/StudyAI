import { Link } from "react-router-dom";

import { LegalDocument } from "./LegalDocument";

const LINK = "font-semibold text-action hover:text-action-hover";

export function TermsPage() {
  return (
    <LegalDocument title="Términos y condiciones">
      <section>
        <h2>1. Quiénes somos</h2>
        <p>
          StudyInFlow (studyinflow.app) es una plataforma educativa en línea que genera planes de estudio con inteligencia artificial a
          partir del material que subes. Es operada desde Perú por <strong>[responsable del proyecto pendiente]</strong>. Para cualquier
          consulta escríbenos a <strong>[correo de contacto pendiente]</strong> o a través de nuestro{" "}
          <Link to="/reclamaciones" className={LINK}>formulario de contacto</Link>.
        </p>
      </section>
      <section>
        <h2>2. Cuenta y edad mínima</h2>
        <p>
          Necesitas una cuenta con un correo válido y tener al menos 14 años; si eres menor de 18, usa el servicio con autorización
          de tu madre, padre o tutor. Eres responsable de mantener segura tu contraseña y de la actividad realizada desde tu cuenta.
        </p>
      </section>
      <section>
        <h2>3. Uso de tu propia clave de API (BYOK)</h2>
        <p>
          Para generar planes, resúmenes, pruebas y respuestas del asistente en StudyInFlow debes conectar tu propia clave de API
          (<strong>Bring Your Own Key — BYOK</strong>) de uno de los cinco proveedores compatibles: <strong>Anthropic</strong>,{" "}
          <strong>OpenAI</strong>, <strong>Google Gemini</strong>, <strong>DeepSeek</strong> o <strong>xAI</strong>.
        </p>
        <ul>
          <li>
            <strong>Relación directa con tu proveedor:</strong> el uso de la API se rige por el contrato y las tarifas vigentes entre tú
            y el proveedor que elijas. Cualquier consumo o cargo generado por tu clave se factura directamente en tu cuenta con dicho
            proveedor; StudyInFlow no revende tokens ni cobra comisiones por tu uso de la API.
          </li>
          <li>
            <strong>Límites de gasto:</strong> te recomendamos configurar límites de gasto mensual o alertas de consumo directamente en el
            panel de tu proveedor antes de usar tu clave para evitar cargos inesperados.
          </li>
          <li>
            <strong>Cifrado en reposo:</strong> tu clave de API se almacena cifrada en nuestra base de datos mediante cifrado simétrico{" "}
            <strong>Fernet</strong> y nunca se muestra ni se devuelve en texto plano al navegador.
          </li>
          <li>
            <strong>Control y revocación:</strong> puedes desactivar, reemplazar o eliminar tu clave desde la configuración de StudyInFlow
            en cualquier momento, así como revocarla directamente desde el panel de tu proveedor.
          </li>
        </ul>
      </section>
      <section>
        <h2>4. Gratuidad, donaciones y sostenibilidad</h2>
        <ul>
          <li>
            <strong>Plataforma principal gratuita:</strong> el acceso a las funciones principales de StudyInFlow (subir material, crear
            metas, generar planes con tu propia API key y practicar con repasos) es gratuito, sujeto únicamente a límites razonables de
            capacidad para proteger la estabilidad del servicio.
          </li>
          <li>
            <strong>Donaciones voluntarias:</strong> si deseas apoyar el proyecto, puedes realizar aportes voluntarios a través de enlaces
            externos a plataformas de terceros. Las donaciones son opcionales, no desbloquean funciones exclusivas ni constituyen una
            compraventa o suscripción con StudyInFlow.
          </li>
          <li>
            <strong>Publicidad contextual futura:</strong> para sostener la infraestructura gratuita, StudyInFlow podrá mostrar anuncios
            contextuales y no intrusivos de forma opcional (opt-in) en áreas generales de la aplicación, nunca dentro de sesiones activas
            de estudio ni utilizando tus documentos para segmentación publicitaria.
          </li>
        </ul>
      </section>
      <section>
        <h2>5. Tu material</h2>
        <p>
          Los documentos que subes siguen siendo tuyos. Nos das permiso para procesarlos únicamente para prestarte el servicio (extraer
          el texto y enviarlo al proveedor de IA que hayas conectado para generar tu plan y tus pruebas). Debes tener derecho a usar ese
          material; no subas contenido ajeno protegido sin autorización ni datos personales de terceros.
        </p>
      </section>
      <section>
        <h2>6. Uso aceptable</h2>
        <ul>
          <li>No intentes acceder a cuentas ajenas, saltarte los límites del servicio ni automatizar el uso de forma abusiva.</li>
          <li>No uses el servicio para contenido ilegal, que incite al odio o que vulnere derechos de otras personas.</li>
          <li>Podemos suspender una cuenta que incumpla estas reglas, avisándote del motivo.</li>
        </ul>
      </section>
      <section>
        <h2>7. Contenido generado por IA</h2>
        <p>
          Los planes, resúmenes y preguntas se generan automáticamente mediante el proveedor de IA que elijas y pueden contener errores.
          Úsalos como apoyo al estudio y contrástalos con tu material y tus docentes; no garantizamos un resultado en ningún examen.
        </p>
      </section>
      <section>
        <h2>8. Disponibilidad y cambios</h2>
        <p>
          Trabajamos para que el servicio esté disponible, pero puede haber interrupciones por mantenimiento o fallos de terceros,
          incluidos los proveedores de IA que conectes. Si cambiamos estos términos te avisaremos por correo o en la app antes de que
          entren en vigor.
        </p>
      </section>
      <section>
        <h2>9. Contacto y ley aplicable</h2>
        <p>
          Estos términos se rigen por las leyes del Perú. Si tienes dudas o deseas reportar un problema técnico, puedes escribirnos en
          nuestro <Link to="/reclamaciones" className={LINK}>formulario de contacto</Link>. El tratamiento de tus datos se explica en la{" "}
          <Link to="/privacidad" className={LINK}>política de privacidad</Link>.
        </p>
      </section>
    </LegalDocument>
  );
}
