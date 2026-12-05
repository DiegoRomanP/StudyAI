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
          partir del material que subes. Es operada desde Perú por <strong>Diego Osvaldo Roman Palomino</strong>. Para cualquier
          consulta escríbenos a <strong>diegoromanwork@gmail.com</strong> o a través de nuestro{" "}
          <Link to="/reclamaciones" className={LINK}>formulario de contacto</Link>.
        </p>
      </section>
      <section>
        <h2>2. Cuenta y edad mínima</h2>
        <p>
          Necesitas una cuenta con un correo válido y tener al menos 18 años. El servicio no está dirigido a menores de edad y podemos
          eliminar las cuentas que no cumplan este requisito. Eres responsable de mantener segura tu contraseña y de la actividad
          realizada desde tu cuenta.
        </p>
        <p>
          Para eliminar tu cuenta, escribe a <strong>diegoromanwork@gmail.com</strong> desde el correo registrado. La eliminamos en un
          plazo máximo de 10 días hábiles, como detalla la política de privacidad.
        </p>
      </section>
      <section>
        <h2>3. Uso de tu propia clave de API (BYOK)</h2>
        <p>
          Cuando no uses la IA incluida, o quieras seguir tras agotar tus créditos, puedes conectar tu propia clave de API
          (<strong>Bring Your Own Key — BYOK</strong>) de uno de los cinco proveedores compatibles: <strong>Anthropic</strong>,{" "}
          <strong>OpenAI</strong>, <strong>Google Gemini</strong>, <strong>DeepSeek</strong> o <strong>xAI</strong>. Mientras tengas una clave verificada y activa, se usa tu clave y no gastas
          créditos.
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
        <h2>4. IA incluida: créditos gratuitos</h2>
        <ul>
          <li>
            Cada usuario registrado recibe <strong>10 créditos gratuitos</strong> para usar la IA incluida, que funciona con{" "}
            <strong>Google Gemini</strong> y una clave del servicio, sin que conectes la tuya.
          </li>
          <li>
            Generar un plan con la IA incluida gasta 1 crédito, que se devuelve si la generación falla. Otras funciones de IA
            (refuerzos, asistente y corrección de respuestas abiertas) pueden gastar créditos o tener límites de uso.
          </li>
          <li>
            Los créditos no se venden ni se compran, no tienen valor en dinero y no se canjean ni se transfieren. Al agotarse, la IA
            requiere tu propia clave. No crees cuentas múltiples para obtener más créditos.
          </li>
        </ul>
      </section>
      <section>
        <h2>5. Gratuidad, donaciones y sostenibilidad</h2>
        <ul>
          <li>
            <strong>Plataforma principal gratuita:</strong> el acceso a las funciones principales de StudyInFlow (subir material, crear
            metas, generar planes con la IA incluida o con tu propia API key y practicar con repasos) es gratuito, sujeto únicamente a límites razonables de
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
        <h2>6. Tu material</h2>
        <p>
          Los documentos que subes siguen siendo tuyos. Nos das permiso para procesarlos únicamente para prestarte el servicio (extraer
          el texto y enviarlo a Google Gemini, si usas la IA incluida, o al proveedor de IA que hayas conectado). Debes tener derecho a usar ese
          material; no subas contenido ajeno protegido sin autorización ni datos personales de terceros.
        </p>
      </section>
      <section>
        <h2>7. Uso aceptable</h2>
        <ul>
          <li>No intentes acceder a cuentas ajenas, saltarte los límites del servicio ni automatizar el uso de forma abusiva.</li>
          <li>No uses el servicio para contenido ilegal, que incite al odio o que vulnere derechos de otras personas.</li>
          <li>Podemos suspender una cuenta que incumpla estas reglas, avisándote del motivo.</li>
        </ul>
      </section>
      <section>
        <h2>8. Contenido generado por IA</h2>
        <p>
          Los planes, resúmenes y preguntas se generan automáticamente mediante la IA incluida o el proveedor que elijas y pueden contener errores.
          Úsalos como apoyo al estudio y contrástalos con tu material y tus docentes; no garantizamos un resultado en ningún examen.
        </p>
      </section>
      <section>
        <h2>9. Disponibilidad y cambios</h2>
        <p>
          Trabajamos para que el servicio esté disponible, pero puede haber interrupciones por mantenimiento o fallos de terceros,
          incluidos los proveedores de IA. Si cambiamos estos términos, publicaremos la nueva versión en esta página con su fecha de
          actualización; te recomendamos revisarla periódicamente.
        </p>
      </section>
      <section>
        <h2>10. Contacto y ley aplicable</h2>
        <p>
          Estos términos se rigen por las leyes del Perú. Si tienes dudas o deseas reportar un problema técnico, puedes escribirnos en
          nuestro <Link to="/reclamaciones" className={LINK}>formulario de contacto</Link>. El tratamiento de tus datos se explica en la{" "}
          <Link to="/privacidad" className={LINK}>política de privacidad</Link>.
        </p>
      </section>
    </LegalDocument>
  );
}
