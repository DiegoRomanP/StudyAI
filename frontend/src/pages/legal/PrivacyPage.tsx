import { LegalDocument } from "./LegalDocument";

const PROCESSORS = [
  { name: "Supabase", purpose: "Cuentas, inicio de sesión y base de datos", place: "EE. UU." },
  { name: "Cloudflare", purpose: "Alojamiento de la web, proxy de API y almacenamiento de tus documentos", place: "Global (EE. UU. y otros)" },
  { name: "Amazon Web Services (AWS Lambda)", purpose: "Procesamiento serverless bajo demanda de tus documentos y planes", place: "EE. UU." },
  { name: "Resend", purpose: "Envío de correos (confirmación de cuenta y recuperación de contraseña)", place: "EE. UU." },
  {
    name: "Proveedor de IA elegido por ti (Anthropic, OpenAI, Google, DeepSeek o xAI)",
    purpose: "Lectura de tu material con tu propia API key para generar planes, tests y respuestas",
    place: "Según el proveedor elegido (EE. UU. / Global)",
  },
];

export function PrivacyPage() {
  return (
    <LegalDocument title="Política de privacidad">
      <section>
        <h2>1. Responsable</h2>
        <p>
          El responsable del tratamiento de tus datos es <strong>[responsable del proyecto pendiente]</strong>, conforme a la Ley
          N.º 29733, Ley de Protección de Datos Personales, y su reglamento. Contacto: <strong>[correo de contacto pendiente]</strong>.
        </p>
      </section>
      <section>
        <h2>2. Qué datos recogemos</h2>
        <ul>
          <li>Datos de cuenta: correo electrónico y, si entras con Google, tu nombre e identificador de Google.</li>
          <li>Clave de API (BYOK): la clave del proveedor de IA que decidas conectar, guardada cifrada en reposo con Fernet.</li>
          <li>Material de estudio: los documentos que subes y el texto que extraemos de ellos.</li>
          <li>Uso del servicio: metas, planes, respuestas a los tests y progreso de estudio.</li>
          <li>
            Datos técnicos mínimos para la seguridad: tu dirección IP, que usamos temporalmente en memoria para limitar abusos y no
            guardamos en nuestra base de datos. No conservamos registros de ejecución en AWS.
          </li>
        </ul>
      </section>
      <section>
        <h2>3. Para qué los usamos</h2>
        <ul>
          <li>Prestarte el servicio: procesar tu material y generar tus planes, tests y repasos con el proveedor de IA que elijas.</li>
          <li>Gestionar tu cuenta y tus preferencias de proveedor de IA.</li>
          <li>Proteger el servicio frente a abusos y resolver fallos.</li>
          <li>Atender tus consultas, reportes técnicos y solicitudes de derechos.</li>
        </ul>
        <p>
          <strong>Política de publicidad y uso de datos:</strong> cero venta de datos personales y cero uso de tus documentos de estudio
          para segmentación publicitaria ni para entrenar modelos de IA por nuestra parte. Si en el futuro se habilitan anuncios
          contextuales opcionales para sostener el servicio gratuito, se basarán únicamente en el contexto general de la página y nunca
          en tu material ni en tus datos personales.
        </p>
      </section>
      <section>
        <h2>4. Con quién los compartimos (encargados)</h2>
        <p>
          Tu material de estudio se envía <strong>exclusivamente al proveedor de IA que hayas elegido</strong> (Anthropic, OpenAI,
          Google, DeepSeek o xAI) usando tu propia API key. Además, utilizamos estos proveedores de infraestructura que tratan datos
          solo por encargo nuestro y para los fines indicados:
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-text-primary">
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-4 font-semibold">Proveedor</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Para qué</th>
                <th scope="col" className="py-2 font-semibold">Dónde</th>
              </tr>
            </thead>
            <tbody>
              {PROCESSORS.map((p) => (
                <tr key={p.name} className="border-b border-line">
                  <td className="py-2 pr-4 text-text-primary">{p.name}</td>
                  <td className="py-2 pr-4">{p.purpose}</td>
                  <td className="py-2">{p.place}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section>
        <h2>5. Transferencia internacional</h2>
        <p>
          Para generar tus planes, el texto de tu material se envía exclusivamente al proveedor de IA que hayas configurado (Anthropic,
          OpenAI, Google, DeepSeek o xAI), el cual puede procesarlo fuera del Perú, incluido Estados Unidos y otras jurisdicciones según
          su propia política. Varios de los proveedores de infraestructura anteriores también tratan datos fuera del Perú. Al usar el
          servicio consientes estas transferencias, que se realizan con proveedores que ofrecen garantías adecuadas de protección.
        </p>
        <p>
          <strong>Aviso sobre Gemini:</strong> si usas una clave del nivel gratuito de Google Gemini, Google puede usar lo que envías y
          las respuestas para mejorar sus productos y entrenar sus modelos, y revisores humanos pueden leerlo; no subas información
          sensible, confidencial ni personal.
        </p>
      </section>
      <section>
        <h2>6. Cuánto tiempo los guardamos</h2>
        <p>
          Guardamos tus datos mientras tengas la cuenta. Si eliminas tu clave de API desde la configuración, se borra de forma
          inmediata de nuestra base de datos. Si eliminas tu cuenta, borramos tu material, tus planes y cualquier dato asociado en un
          plazo máximo de 30 días.
        </p>
      </section>
      <section>
        <h2>7. Tus derechos (ARCO)</h2>
        <p>
          Puedes pedir acceso, rectificación, cancelación u oposición al tratamiento de tus datos escribiendo a{" "}
          <strong>[correo de contacto pendiente]</strong>. Responderemos en los plazos de la Ley 29733. Si no estás conforme, puedes
          acudir a la Autoridad Nacional de Protección de Datos Personales.
        </p>
      </section>
      <section>
        <h2>8. Seguridad</h2>
        <p>
          Usamos conexiones cifradas, almacenamiento privado y acceso restringido. Las claves de API se almacenan con cifrado{" "}
          <strong>Fernet</strong> en reposo y se eliminan de inmediato cuando las borras. Ningún sistema es infalible: si ocurre un
          incidente que afecte tus datos, te lo comunicaremos.
        </p>
      </section>
    </LegalDocument>
  );
}
