# Carga Lista · la bomba arranca cuando el banco confirma

Prepago de gasolina con CoDi® a través de la API de pey. El cliente escanea la calcomanía de la bomba, elige combustible y monto, recibe la solicitud de cobro en la app de su banco y, cuando el banco confirma, la bomba se libera sola por los litros pagados.

- **Carpeta:** `proyectos/g10-carga-lista` · **Pila:** `G10CargaLista` · **Parámetros SSM:** `/g10-carga-lista/...`
- **Local:** `python dev.py --simulador` → http://127.0.0.1:8310/demo (PIN del panel en el simulador: 2580)
- **Pruebas:** `python -m unittest discover -s tests` → 53 pruebas, sin red (pey falso).

## 1. Descripción para la postulación

Hacienda anunció a fines de noviembre de 2026 la migración a pagos digitales en las gasolineras. Para muchas estaciones eso significa comprar terminales, pagar comisiones y dejar fuera a quien no trae tarjeta. **Carga Lista** cobra la carga con CoDi®, que ya vive en la app de los bancos, y amarra el cobro a la bomba: **la manguera solo se libera cuando el banco confirma el pago**.

Cómo funciona:

1. **El cliente escanea la bomba.** La calcomanía abre `/b/<bomba>`. Elige Magna, Premium o Diésel y el monto (“lléneme con $500”); ve los litros estimados.
2. **La estación manda el cobro con la API de pey.** `POST /codi/pn` envía la solicitud CoDi® al celular del cliente por el monto exacto, con vigencia de 6 minutos y `metadata` con el despacho y la bomba. Para quien no tiene datos, la pantalla de la bomba muestra un QR CoDi® por el monto exacto (`POST /codi/qr` con `generateImage`); si alguien lo paga dos veces, el segundo pago queda como alerta para devolverlo.
3. **El banco confirma.** pey avisa con el webhook `codi.pn.payment_received` / `codi.qr.payment_received`; se verifica la firma Standard Webhooks y se descarta el `webhook-id` repetido. Si el webhook tarda, la estación consulta `GET /transaction/{id}` (o `GET /transaction/codi/qr/{id}`) cada minuto y cada vez que el cliente vuelve de la app del banco.
4. **La bomba despacha.** Una escritura condicional en DynamoDB libera la bomba **una sola vez**, aunque el webhook y la consulta lleguen al mismo tiempo. Mientras un pedido espera pago, la bomba queda apartada para ese pedido; si el cobro vence, se desaparta sola.

Lo que no se pierde: un pago que llega después de que el pedido venció o se canceló, un QR pagado dos veces o el sobrante cuando el tanque se llena antes de los litros pagados quedan como **alertas para el despachador** en el panel (liberar la bomba o registrar la devolución). La API de pey no hace devoluciones, así que el sistema las hace visibles en vez de esconderlas.

El panel del gerente muestra las bombas en vivo, lo cobrado con CoDi® en el día, el tiempo del cobro a la bomba liberada, las ventas por combustible y una bitácora con la llamada a pey que provocó cada cambio. El controlador de una bomba física se conecta a `GET /api/controlador/<n>` (¿está autorizada y cuántos litros?) y `POST /api/controlador/<n>/fin` (litros servidos) con una llave HMAC por bomba.

**Uso de la API de pey:** `POST /codi/pn`, `POST /codi/qr`, webhook firmado (`codi.pn.payment_received`, `codi.qr.payment_received`), `GET /transaction/{id}` y `GET /transaction/codi/qr/{id}`. El dinero llega a la cuenta de la API key de la estación. Sin la API key configurada la estación **no cobra** (no hay pagos simulados en la versión publicada).

## 2. Instrucciones de prueba para el jurado

URL pública: la salida `Url` del despliegue (ver §5).

1. Abre **`/demo`**: a la izquierda la pantalla de la bomba, al centro el celular del cliente y a la derecha las llamadas a pey en vivo.
2. En el celular elige un combustible y el botón **“Prueba del jurado: $1”**, escribe tu celular (el registrado en tu app del banco con CoDi®) y toca **Pagar**. En la bitácora aparece `POST /codi/pn`.
3. Abre la notificación CoDi® en la app de tu banco y autoriza **$1**. En segundos la bitácora muestra el webhook firmado, el celular cambia a **“¡Pago confirmado!”** y la pantalla de la bomba empieza a contar litros. El recibo muestra la clave de rastreo y cuántos segundos tardó el banco.
4. Opción QR: en la pantalla de la bomba toca **“¿Sin datos en el celular? Paga con QR CoDi aquí”**, elige $1 y escanea el QR con la app de tu banco.
5. Panel: **`/panel`**. Con la demo del jurado activa y sin PIN propio, el PIN de prueba aparece en la pantalla de entrada; si la estación configuró su PIN, va en la postulación. Ahí puedes cobrar desde el despachador, cancelar, detener un despacho (“tanque lleno”) y ver las alertas.

Casos que puedes provocar: pide en una bomba ocupada (te lo dice y te avisa cuando se libera); deja vencer la solicitud (la bomba se desaparta sola); cancela y luego autoriza la solicitud en tu banco (el pago aparece como “pago tardío” en el panel, con botón para liberar la bomba).

Nota: la manguera es virtual (la demo simula el caudal); el cobro, la confirmación y la liberación son reales.

## 3. Guion del video (1 a 2 min)

1. (0:00) Problema: migración a pagos digitales en gasolineras; terminales, comisiones, clientes sin tarjeta y capturas falsas.
2. (0:15) El cliente escanea la bomba 1, elige Magna y $1 de prueba, escribe su celular. Corte a la bitácora: `POST /codi/pn`.
3. (0:35) La notificación CoDi® en la app del banco; autoriza.
4. (0:45) Webhook firmado → “¡Pago confirmado!” en el celular y la bomba contando litros. Recibo con clave de rastreo y segundos de confirmación.
5. (1:05) Pantalla de la bomba con QR CoDi® para quien no tiene datos.
6. (1:15) Panel: ventas del día, tiempo promedio, alertas (pago tardío, tanque lleno) y la llamada a pey detrás de cada evento.
7. (1:35) Cierre: AWS (Lambda, API Gateway, DynamoDB, CDK) + API de pey; “la bomba solo se libera con el pago confirmado por el banco”.

## 4. Componentes previos y de terceros

- `app/peycore/` y `infra/pila_base.py`: núcleo propio compartido por los proyectos de este repositorio (cliente de pey, webhooks firmados, almacén DynamoDB/JSON, enrutador HTTP para Lambda).
- `app/static/vendor/qrcode-generator-1.4.4.js`: qrcode-generator 1.4.4 de Kazuhiko Arase, licencia MIT (solo dibuja el QR de la calcomanía; el QR CoDi lo genera pey).
- Sin otras dependencias: Python estándar + `boto3` (incluido en Lambda). Sin CDN.
- Precios por litro de ejemplo (se configuran en `infra/app.py`).

## 5. Despliegue

Desde AWS CloudShell (us-east-2), con el repositorio en `~/proyectos`:

```bash
bash desplegar.sh g10-carga-lista          # crea la pila G10CargaLista y muestra la Url
bash g10-carga-lista/infra/configurar-carga.sh   # API key de pey, secreto del webhook y PIN del panel (los escribe una persona)
```

En el portal de pey registra el webhook `https://<Url>/webhooks/pey` (eventos de CoDi) y usa su secreto en el paso anterior. La Lambda toma las claves nuevas en menos de un minuto: `GET /api/salud` debe responder `"peyConfigurado": true`.

Variables (en `infra/app.py`): `ESTACION_NOMBRE`, `BOMBAS`, `PRODUCTOS`, `MONTO_MINIMO` (1 para el jurado; una estación real usaría 50), `MONTO_MAXIMO`, `MONTOS_RAPIDOS`, `PRUEBA_JURADO` (botón de $1 y bitácora pública en `/demo`), `REENVIAR_WEBHOOK`.

**Una API key compartida, un solo webhook.** pey admite un webhook por API key. En el hackatón, Carga Lista y Catálogo Directo usan la misma key de prueba: el webhook apunta a Carga Lista y `app/reenvio.py` reenvía intacto (mismo cuerpo, mismos headers `webhook-*`) cada evento con firma válida que no era de un cobro de la estación a las URLs de `REENVIAR_WEBHOOK`. Cada destino verifica la firma con el mismo secreto y descarta repetidos; un evento repetido no se reenvía, así no hay ciclos. Si el reenvío falla, el destino confirma con su consulta de respaldo.

## 6. Pendientes y riesgos conocidos

- **Manguera virtual:** el despacho se simula por tiempo (2 L/s, entre 8 y 45 s). La integración con hardware real va por `/api/controlador/<n>`; no se probó con un controlador físico.
- **Devoluciones:** la API de pey no devuelve dinero. Los saldos a favor, pagos tardíos y repetidos quedan como alertas para que el despachador devuelva por fuera (SPEI o efectivo) y lo registre.
- **Una solicitud push no se puede retirar:** si el cliente cancela y luego autoriza, el pago llega como “pago tardío”.
- **Prueba real:** no hay sandbox en pey; la prueba con dinero la hace una persona con su propia API key ($1 o menos).
- **Demo pública:** con `PRUEBA_JURADO=1` la bitácora (celular enmascarado) es pública en `/demo` y el PIN de prueba se muestra si no hay PIN propio. En una estación real se apaga y la bitácora queda solo en el panel.
