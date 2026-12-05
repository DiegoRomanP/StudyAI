import { LegalDocument } from "./LegalDocument";

const PROCESSORS = [
  {
    name: "Amazon Web Services (AWS Lightsail)",
    purpose: "Servidor que procesa tus documentos y planes y guarda registros técnicos",
    place: "Brasil (São Paulo)",
  },
  { name: "Supabase", purpose: "Cuentas, inicio de sesión y base de datos", place: "Brasil (São Paulo)" },
  { name: "Cloudflare", purpose: "Alojamiento y proxy de la web, y almacenamiento de tus documentos (R2)", place: "Red global" },
  { name: "Resend", purpose: "Envío de correos (confirmación de cuenta y recuperación de contraseña)", place: "EE. UU. / Global" },
  {
    name: "Google",
    purpose: "IA incluida (Gemini) con los créditos gratuitos, inicio de sesión con Google si lo eliges y fuentes tipográficas de la web",
    place: "EE. UU. / Global",
  },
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
          El responsable del tratamiento de tus datos es <strong>Diego Osvaldo Roman Palomino</strong>, conforme a la Ley
          N.º 29733, Ley de Protección de Datos Personales, y su reglamento. Contacto: <strong>diegoromanwork@gmail.com</strong>.
        </p>
        <p>
          El servicio es solo para personas de 18 años o más. Si crees que un menor de edad creó una cuenta, escríbenos y la
          eliminaremos.
        </p>
      </section>
      <section>
        <h2>2. Qué datos recogemos</h2>
        <ul>
          <li>Datos de cuenta: correo electrónico y, si entras con Google, tu nombre e identificador de Google.</li>
          <li>Clave de API (BYOK): la clave del proveedor de IA que decidas conectar, guardada cifrada en reposo con Fernet.</li>
          <li>Material de estudio: los documentos que subes y el texto que extraemos de ellos.</li>
          <li>Uso del servicio: metas, planes, respuestas a los tests, progreso de estudio y mensajes con el asistente.</li>
          <li>Consumo de IA: créditos usados, proveedor, modelo, cantidad de tokens y errores de cada llamada.</li>
          <li>Formulario de contacto: tu nombre, correo y el contenido del mensaje.</li>
          <li>
            Datos técnicos: tu dirección IP, que usamos en memoria para limitar abusos y no guardamos en la base de datos, y los
            registros técnicos del servidor (IP, petición, resultado y errores).
          </li>
          <li>En tu navegador guardamos la sesión iniciada, borradores de tests y preferencias de la guía.</li>
        </ul>
      </section>
      <section>
        <h2>3. Para qué los usamos</h2>
        <ul>
          <li>Prestarte el servicio: procesar tu material y generar tus planes, tests y repasos con la IA incluida o con el proveedor que elijas.</li>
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
          Para las funciones de IA, tu material se envía <strong>exclusivamente al proveedor de IA que corresponda</strong>: el que
          hayas conectado con tu propia API key (Anthropic, OpenAI, Google, DeepSeek o xAI) o, si usas los créditos gratuitos (10 por
          usuario registrado), Google Gemini con una clave del servidor. Además, estos proveedores tratan datos para los fines
          indicados:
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
          La infraestructura principal está en Brasil, y los proveedores de IA y de correo pueden procesar datos en Estados Unidos y
          otras jurisdicciones según sus propias políticas. Al usar el servicio consientes estas transferencias fuera del Perú.
        </p>
        <p>
          <strong>IA incluida (Gemini):</strong> la clave del servidor es del nivel de pago de la API de Gemini. Según las condiciones
          de ese nivel, Google no usa lo que envías ni las respuestas para mejorar sus productos; los registra durante un tiempo
          limitado para detectar abusos e incumplimientos de su política de uso y atender obligaciones legales, y puede almacenarlos
          de forma transitoria o en caché en cualquier país donde tenga instalaciones.
        </p>
        <p>
          <strong>Si usas tu propia clave de Gemini:</strong> con tu propia clave del nivel gratuito de Google Gemini, Google puede usar
          lo que envías y las respuestas para mejorar sus productos y entrenar sus modelos, y revisores humanos pueden leerlo; no subas
          información sensible, confidencial ni personal.
        </p>
      </section>
      <section>
        <h2>6. Cuánto tiempo los guardamos</h2>
        <ul>
          <li>Guardamos los datos de tu cuenta y de estudio mientras tengas la cuenta, salvo lo que borres como se indica a continuación.</li>
          <li>
            Eliminar un documento borra su archivo original, el texto indexado y sus figuras; los planes ya generados con él se
            conservan. Si el almacenamiento falla en ese momento, puede quedar una copia residual que puedes pedirnos eliminar.
          </li>
          <li>
            Eliminar un plan borra sus temas, sesiones, materiales, tests, respuestas, repasos y conversaciones con el asistente.
          </li>
          <li>
            Eliminar una meta solo la oculta: su título, descripción, fecha y planes se conservan en nuestra base de datos. Puedes
            eliminar cada plan por separado; la meta se borra definitivamente al eliminar tu cuenta.
          </li>
          <li>Los registros de consumo de IA y de créditos se conservan mientras tengas la cuenta, aunque borres un plan.</li>
          <li>Si eliminas tu clave de API desde la configuración, se borra de forma inmediata de nuestra base de datos.</li>
          <li>
            Los registros técnicos del servidor todavía no tienen un plazo fijo en días: permanecen hasta que una actualización
            reemplaza el componente del servidor que los genera.
          </li>
          <li>Las copias de seguridad que hacemos antes de cambios en la base de datos se eliminan en un máximo de 30 días.</li>
        </ul>
        <p>
          <strong>Eliminar tu cuenta:</strong> aún no hay un botón para hacerlo. Pídelo a <strong>diegoromanwork@gmail.com</strong>{" "}
          desde el correo de tu cuenta y, en un máximo de 10 días hábiles, borraremos tu cuenta, tu material, tus planes y los demás
          datos asociados. Las copias de seguridad y los registros técnicos siguen los plazos anteriores, y lo ya enviado a un
          proveedor de IA se rige por su política.
        </p>
      </section>
      <section>
        <h2>7. Tus derechos (ARCO)</h2>
        <p>
          Puedes pedir acceso, rectificación, cancelación u oposición al tratamiento de tus datos escribiendo a{" "}
          <strong>diegoromanwork@gmail.com</strong>. Responderemos en los plazos del reglamento de la Ley 29733: hasta 8 días hábiles
          para información, 20 para acceso y 10 para rectificación, cancelación u oposición. Si no estás conforme, puedes acudir a la
          Autoridad Nacional de Protección de Datos Personales.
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
      <section>
        <h2>9. Cambios previstos en la infraestructura</h2>
        <p>
          Tenemos previsto migrar el servidor de AWS Lightsail (Brasil) a <strong>AWS Lambda</strong> (previsiblemente en EE. UU.),
          con Cloudflare como proxy de la API. Actualizaremos esta política, incluida la ubicación y los registros técnicos, cuando se
          haga el cambio.
        </p>
      </section>
    </LegalDocument>
  );
}
