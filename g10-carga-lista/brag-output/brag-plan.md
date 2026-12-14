# Brag Plan: Carga Lista

Invocación: `/brag --full --duration 90 --tone polished` (video explicativo de 1 a 2 minutos para el Hackatón pey + CoDi® 2026, en español).

## What is this app?
Prepago de gasolina con CoDi®: el cliente escanea la calcomanía de la bomba, autoriza el cobro en la app de su banco y la bomba solo se libera cuando el banco confirma el pago (API de pey: `POST /codi/pn`, `POST /codi/qr`, webhook firmado y consulta de respaldo).

## The angle
"La bomba arranca cuando el banco confirma." El video cuenta la migración a pagos digitales en las gasolineras y muestra el flujo real de punta a punta: calcomanía → solicitud CoDi® en el celular → bomba BLOQUEADA → el banco confirma → litros contando → panel del gerente. La promesa es concreta y verificable en pantalla: nada se despacha sin la confirmación del banco.

## Hook (first 2-3 seconds)
Fondo tinta (#15212b). Etiqueta ámbar "Por qué ahora" y la línea de la portada: "Hacienda anunció la migración a pagos digitales en las gasolineras." (palabra por palabra, desenfoque → nítido).

## Key moments (the middle)
- La pantalla de la bomba en "BLOQUEADA" mientras la solicitud CoDi® espera en el celular, con la llamada `POST /codi/pn` real que manda la estación.
- El cambio a "Pago confirmado: despachando": el LCD cuenta 0.00 → 20.58 L y $0 → $500.00 (recreado en HTML con los colores del LCD de la app).
- El QR CoDi® por el monto exacto en la pantalla de la bomba para quien no trae datos.
- El panel del gerente: $2,000 cobrado hoy con CoDi®, 4 pagos, alertas y bitácora de pey.

## Outro / punchline
"Carga Lista — La bomba arranca cuando el banco confirma." Chips de la API de pey, la URL de la demo y la nota de que no es un producto oficial de pey ni de Banxico.

## User flow worth showing
Escanea la calcomanía y elige Magna, $500 y su celular → le llega la solicitud CoDi® y autoriza en su banco → la bomba se libera sola y despacha 20.58 L; recibo con clave de rastreo.

## Tone
- Preset: polished
- Creative direction: película de producto sobria, de estación de servicio de noche: tinta, ámbar y verde LCD.
- Interpretation: pocas escenas por paso, tomas largas de la UI real, títulos que aterrizan y se quedan quietos, música estable y pocos efectos.

## Format: landscape — 1920x1080
## Duration: 90 seconds (explícito: el encargo pide entre 1 y 2 minutos)

## Visual identity (from the project)
- Background: #15212b (tinta) y #f4f2ec (fondo claro), #e9e6de (fondo de la demo)
- Accent: #f2b705 (ámbar); éxito #12784a (verde); LCD #0e1a14 con texto #7dffb0
- Text: #15212b sobre claro, #ffffff sobre tinta; secundario #56636d
- Display font: la app usa system-ui (Segoe UI); en video, Open Sans 800 (la más cercana de las incluidas)
- Body font: Open Sans 400/700; mono: JetBrains Mono (la app usa ui-monospace/Consolas)
- Strongest visual element: el LCD verde de la bomba (Importe / Litros / Estado BLOQUEADA)

## Share copy (draft)
Carga Lista: la bomba arranca cuando el banco confirma. Prepago de gasolina con CoDi® y la API de pey, sin terminal y sin "mira la captura".

## Audio direction
- Role: warm bed con acentos profesionales escasos.
- Music: `happy-beats-business-moves-vol-12-by-ende-dot-app.mp3` (estable y limpia; 117 s, alcanza los 90 s sin loop).
- Music treatment: entra con fade de 0.4 s, volumen 0.30, fade de 2.5 s bajo la tarjeta final.
- Music cue guidance: preset incluido (110 BPM). Strong cues para los momentos grandes: 8.74 s (titular "La bomba arranca…"), 40.38 s ("Pago confirmado"), 76.38 s (logo final). Rejilla de beats ~0.546 s para las líneas del JSON (cada dos beats, porque son texto).
- Audio-reactive treatment: none (tono polished; el LCD y la UI ya se mueven; se documenta como decisión).
- SFX posture: sparse, 6–8 acentos: impacto suave en el reveal, drop en los pasos, campana en el pago confirmado, card-slide en el panel, bong en el logo.
- Audio-coupled moments: líneas del JSON (sin teclado: música encima), cuenta de litros, llegada del panel.
- Restraint rule: nada de tintineos repetidos; nunca más de un efecto por segundo.

## Storyboard

### Scene 1 — Por qué ahora — 7s (0–7)
Fondo tinta. "Por qué ahora" (ámbar) → "Hacienda anunció la migración a pagos digitales en las gasolineras." → gris: "Para muchas estaciones eso significa más terminales, más comisiones y clientes sin tarjeta que se quedan fuera."
Sequential/interaction: palabras con desenfoque escalonado.
Audio intent: la música entra suave. Transition: blur swap → Scene 2.

### Scene 2 — Carga Lista — 7s (7–14)
Ícono de bomba + "Carga Lista". Titular en 8.74 s: "La bomba arranca cuando el banco confirma." ("el banco confirma" en ámbar). Tarjeta LCD de la portada: "Bomba 2 · Magna · Pago confirmado", litros 0 → 2.69 L, importe $0 → $65.27, pie "El banco confirmó en 9 s · webhook firmado de pey · bomba liberada".
Audio: impacto suave en el titular (beat-locked 8.74). Transition: colour flood a claro → Scene 3.

### Scene 3 — 1 · Escanea la bomba — 10s (14–24)
Fondo claro. Izquierda: "1 · Escanea la bomba" y "La calcomanía abre la página de esa bomba. Eliges combustible y monto (“lléneme con $500”)." Derecha: calcomanía real de la bomba 1 y un celular con el formulario real (Magna, $500, 55 0000 0001) que se desplaza hasta "Pagar $500.00 con CoDi®".
Sequential: calcomanía → celular → scroll. Audio: drop en la llegada del celular.

### Scene 4 — 2 · Te llega el cobro — 14s (24–38)
"2 · Te llega el cobro": "La estación manda una solicitud CoDi® a tu celular con la API de pey." Celular real "Abre la app de tu banco · $500 · Esperando a tu banco". Panel de código con la llamada real `POST /codi/pn` (amount 500, phoneNumber ••••••0001, concept "Bomba 1 Magna 20.58 L", expiration 360, metadata). Abajo, la pantalla real de la bomba: LCD "ESTADO BLOQUEADA" con la etiqueta "La bomba sigue bloqueada".
Sequential: líneas del JSON cada ~1.1 s (dos beats). Audio: drop al aparecer el celular.

### Scene 5 — 3 · El banco confirma — 14s (38–52)
"3 · Autorizas en tu banco": "El banco confirma y la estación lo verifica con pey: por webhook firmado o consultando cada 2 a 3 segundos." Chip `POST /webhooks/pey · codi.pn.payment_received · firma verificada`. A los 40.38 s el LCD recreado cambia de BLOQUEADA a "Pago confirmado: despachando" y cuenta 0.00 → 20.58 L y $0.00 → $500.00 con barra. Celular real "¡Pago confirmado!". Pie: "Se libera una sola vez, por los litros pagados." y la nota de la escritura condicional en DynamoDB. A los 49 s el título cambia a "Carga completa: 20.58 L".
Audio: campana en el pago confirmado (beat-locked 40.38).

### Scene 6 — ¿Sin datos? — 10s (52–62)
"¿Sin datos en el celular?": "QR CoDi® por el monto exacto en la pantalla de la bomba." Pantalla real de la bomba: selector táctil → QR de $300 con un aro ámbar sobre el código y la nota "Si alguien lo paga dos veces, el despachador ve el segundo pago para devolverlo." Chip `POST /codi/qr · generateImage`.
Audio: drop al aparecer el QR.

### Scene 7 — Panel del gerente — 14s (62–76)
"Panel del gerente": "Bombas, alertas, ventas y bitácora de pey." Panel real (datos ficticios): KPIs $2,000 / 4 pagos / 78.33 L / 4 s; paneo a "Despachos de hoy". Notas: "Un pago que llega tarde o repetido no se pierde: queda como alerta para el despachador." y "Si el tanque se llena antes, el saldo a favor queda en el panel."
Audio: card-slide cuando entra el panel.

### Scene 8 — Cierre — 14s (76–90)
Fondo tinta. Logo en 76.38 s, "La bomba arranca cuando el banco confirma." Chips: `POST /codi/pn`, `POST /codi/qr`, `Webhook firmado`, `GET /transaction/{id}`, `AWS Lambda + DynamoDB`. "En la nube: j323mtkfjf.execute-api.us-east-2.amazonaws.com" (sin /demo: hasta que se configure la key de pey, la nube no cobra). Letra chica: "Proyecto para el Hackatón pey + CoDi® 2026. Carga Lista no es un producto oficial de pey ni de Banxico; usa la API pública de pey." y "Video grabado con el simulador local y datos ficticios. En la nube, Carga Lista solo cobra con la API real de pey."
Audio: bong en el logo; la música baja en los últimos 2.5 s.

**Music mood for this video:** steady, clean, upbeat-corporate.
**Audio summary:** una cama estable de principio a fin, con un impacto en el reveal, una campana en el pago confirmado y un bong en el logo.

## Notas de datos
Todas las capturas vienen del simulador local con datos ficticios (celulares 55 0000 000X, clave de rastreo DEMO). Se taparon el aviso del simulador y la URL local de la calcomanía; el video lo dice en la letra chica final.
