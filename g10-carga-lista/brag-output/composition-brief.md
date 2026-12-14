# Hyperframes Composition Brief: Carga Lista

## Objective
Video explicativo de 90 s (estilo brag, tono polished) de Carga Lista para el Hackatón pey + CoDi® 2026.

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080, 30 fps
- Duration: 90 s (el usuario pidió entre 1 y 2 minutos)

## Source Material
- Project root: `proyectos/g10-carga-lista`
- Primary files read: `app/static/index.html`, `carga.css`, `cliente.js`, `bomba.js`, `panel.js`, `app/estacion.py`, `README.md`
- Product name: Carga Lista
- Tagline: "La bomba arranca cuando el banco confirma."
- Key UI to recreate: el LCD de la bomba (Importe / Litros / Estado BLOQUEADA → Pago confirmado: despachando).
- Copy that must appear verbatim:
  - "La bomba arranca cuando el banco confirma."
  - "Hacienda anunció … la migración a pagos digitales en las gasolineras."
  - "La estación manda una solicitud CoDi® a tu celular con la API de pey."
  - "El banco confirma y la estación lo verifica con pey: por webhook firmado o consultando cada 2 a 3 segundos."
  - "Carga Lista no es un producto oficial de pey ni de Banxico; usa la API pública de pey."
- Real screenshots (simulador local, datos ficticios) in `assets/img/`: calcomania, cel-pedido, cel-esperando, cel-pagado, cel-completa, bomba-bloqueada, bomba-tactil, bomba-qr, panel, demo.

## Creative Direction
- Tone preset: polished
- Creative direction: película de producto sobria de estación de servicio de noche.
- Interpretation: tomas largas de la UI real, títulos que aterrizan y se quedan quietos, transiciones con causa (blur swap, colour flood, carry across), pocos efectos.
- Angle / Hook / Outro: ver `brag-plan.md`.
- Avoid: lenguaje SaaS genérico, relleno abstracto, rediseñar la app, anillos de clic, rebotes en UI, títulos que flotan.

## Visual Identity
- Background: #15212b / #f4f2ec / #e9e6de
- Text: #15212b / #ffffff / #56636d
- Accent: #f2b705; éxito #12784a; LCD #0e1a14 + #7dffb0
- Display font: Open Sans 800 (cercana a system-ui de la app)
- Body font: Open Sans 400/700; mono JetBrains Mono
- LOOK: tinta #15212b con ámbar #f2b705 como único acento cálido; LCD #0e1a14/#7dffb0; tarjetas blancas radio 14 px; celular con marco #10171d radio 42 px (el de la demo). BANNED: gradientes lineales a pantalla completa, partículas, ecualizadores, pulsos.

## Storyboard
Ver `brag-plan.md`. Resumen:
1. Por qué ahora — 7s
2. Carga Lista (reveal + LCD de la portada) — 7s
3. 1 · Escanea la bomba (calcomanía + formulario) — 10s
4. 2 · Te llega el cobro (celular + POST /codi/pn + bomba BLOQUEADA) — 14s
5. 3 · El banco confirma (webhook + LCD contando + celular pagado) — 14s
6. ¿Sin datos? (QR CoDi® en la bomba) — 10s
7. Panel del gerente — 14s
8. Cierre — 14s

## Audio
- Audio role: warm bed, acentos escasos.
- Music: `assets/music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3`, volumen 0.30, fade-in 0.4 s, fade-out 2.5 s.
- Music cue guidance: `<brag>/assets/music/cues/happy-beats-business-moves-vol-12-by-ende-dot-app.music-cues.json`; locks en 8.74, 40.38 y 76.38 s.
- Audio-reactive treatment: none (decisión de tono; documentado).
- SFX: `assets/sfx/` — impactSoft_medium_001/004, impactBell_heavy_000, bong_001, drop_001/002, card-slide-1, click2. Volúmenes 0.5–0.7.

## Hyperframes Instructions
Composición en `index.html` con una escena por bloque cronometrado; `check` es la puerta antes de renderizar. Mostrar UI real; todo texto legible; 90 s.
