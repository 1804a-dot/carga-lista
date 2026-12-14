/* Pagina del cliente: la abre la calcomania de la bomba (/b/<n>). Pedido -> solicitud CoDi al celular -> bomba liberada. */
'use strict';

const N = numBombaDeRuta();
const CLAVE = 'cargalista:b' + N;
const app = $('#app');
let CFG = null;
let sel = { producto: 'magna', monto: null };
let sondeo = null;
let vistaActual = '';
let ultimoEstado = '';

function guardarPedido(p) { try { localStorage.setItem(CLAVE, JSON.stringify({ ...p, t: Date.now() })); } catch (e) { /* modo privado */ } }
function leerPedido() {
  try {
    const p = JSON.parse(localStorage.getItem(CLAVE) || 'null');
    return p && Date.now() - p.t < 3 * 3600 * 1000 ? p : null;
  } catch (e) { return null; }
}
function olvidarPedido() { try { localStorage.removeItem(CLAVE); } catch (e) { /* nada */ } }

function parar() { clearTimeout(sondeo); sondeo = null; }

function pintar(vista, ...nodos) {
  vistaActual = vista;
  vaciar(app).append(...nodos.filter(Boolean));
  const h = app.querySelector('h2, h1');
  if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
  window.scrollTo(0, 0);
}

function producto(clave) { return (CFG.productos || []).find(p => p.clave === clave) || CFG.productos[0]; }

// ------------------------------------------------------------------ inicio

async function iniciar() {
  vaciar($('#titulo')).append(iconoBomba(30), 'Bomba ' + N);
  document.title = `Bomba ${N} · pagar la carga`;
  try {
    CFG = await api('/api/config');
  } catch (e) {
    return pintar('error', el('div', { class: 'aviso aviso-rojo', text: e.message }),
      el('button', { class: 'btn btn-ancho', onclick: () => location.reload(), text: 'Reintentar' }));
  }
  $('#estacion').textContent = CFG.estacion;
  if (N > CFG.bombas || N < 1) {
    return pintar('error', el('h2', { text: 'Esa bomba no existe' }), el('p', { text: `Esta estación tiene ${CFG.bombas} bombas. Escanea la calcomanía de la bomba donde estás.` }));
  }
  const p = leerPedido();
  if (p) return seguir(p);
  vistaElegir();
}

// ------------------------------------------------------------------ 1. elegir producto, monto y celular

function vistaElegir(aviso) {
  parar();
  if (!CFG.peyConfigurado) {
    return pintar('sin-pey', el('h2', { text: 'Esta estación todavía no cobra con CoDi' }),
      el('div', { class: 'aviso aviso-ambar', text: 'Falta configurar su API key de pey. Mientras tanto, paga con el despachador.' }));
  }
  const montoOtro = el('input', { type: 'text', id: 'otro', inputmode: 'decimal', maxlength: 8, placeholder: 'Ej. 450', autocomplete: 'off',
    'aria-describedby': 'rango' });
  const tel = el('input', { type: 'tel', id: 'tel', inputmode: 'tel', maxlength: 20, autocomplete: 'tel-national', placeholder: '55 0000 0000',
    'aria-describedby': 'tel-ayuda tel-error', required: true });
  const telErr = el('div', { class: 'error-campo', id: 'tel-error', role: 'alert' });
  const resumen = el('div', { class: 'resumen-litros', 'aria-live': 'polite' });
  const pagar = el('button', { class: 'btn btn-verde btn-ancho', type: 'submit', text: 'Elige un monto' });
  pagar.disabled = true;

  const botonesProd = (CFG.productos || []).map(p => {
    const b = el('button', { type: 'button', class: 'producto', 'aria-pressed': String(p.clave === sel.producto),
      onclick: () => { sel.producto = p.clave; botonesProd.forEach(x => x.setAttribute('aria-pressed', String(x === b))); actualizar(); } },
    el('span', { class: 'franja', style: { background: p.color } }), el('b', { text: p.nombre }), el('small', { text: pesos(p.precio, true) + '/L' }));
    return b;
  });

  const rapidos = (CFG.montosRapidos || []).map(m => el('button', { type: 'button', class: 'monto', 'aria-pressed': String(sel.monto === m),
    'data-monto': m, onclick: () => { sel.monto = m; montoOtro.value = ''; marcarMontos(); actualizar(); } }, pesos(m), el('small', { 'data-l': m })));
  if (CFG.pruebaJurado) {
    rapidos.push(el('button', { type: 'button', class: 'monto monto-prueba', 'aria-pressed': String(sel.monto === 1), 'data-monto': 1,
      onclick: () => { sel.monto = 1; montoOtro.value = ''; marcarMontos(); actualizar(); } }, 'Prueba del jurado: $1', el('small', { 'data-l': 1 })));
  }
  function marcarMontos() { rapidos.forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.monto) === sel.monto))); }

  montoOtro.addEventListener('input', () => {
    const v = Number(montoOtro.value.replace(/[$,\s]/g, ''));
    sel.monto = montoOtro.value.trim() && isFinite(v) ? Math.round(v * 100) / 100 : null;
    marcarMontos(); actualizar();
  });
  tel.addEventListener('input', () => { telErr.textContent = ''; actualizar(); });
  tel.addEventListener('change', () => { const d = celular10(tel.value); if (d.length === 10) tel.value = telFmt(d); });
  try { const t = localStorage.getItem('cargalista:tel'); if (t) tel.value = telFmt(t); } catch (e) { /* nada */ }

  function montoValido() { return sel.monto !== null && sel.monto >= CFG.montoMinimo && sel.monto <= CFG.montoMaximo; }
  function actualizar() {
    const p = producto(sel.producto);
    rapidos.forEach(b => { const s = b.querySelector('small'); s.textContent = '≈ ' + litros(Number(s.dataset.l) / p.precio); });
    vaciar(resumen);
    if (sel.monto === null) resumen.append('Elige cuánto quieres cargar.');
    else if (!montoValido()) resumen.append(el('span', { class: 'error-campo', text: `El monto va de ${pesos(CFG.montoMinimo)} a ${pesos(CFG.montoMaximo)}.` }));
    else resumen.append('Te servimos ', el('b', { text: '≈ ' + litros(sel.monto / p.precio) }), ` de ${p.nombre} por `, el('b', { text: pesos(sel.monto) }), '.');
    pagar.disabled = !montoValido();
    pagar.textContent = montoValido() ? `Pagar ${pesos(sel.monto)} con CoDi®` : 'Elige un monto';
  }

  const form = el('form', { novalidate: true, onsubmit: async (ev) => {
    ev.preventDefault();
    const d = celular10(tel.value);
    if (d.length !== 10) { telErr.textContent = 'Escribe tu celular de 10 dígitos (el de tu app del banco).'; tel.focus(); return; }
    if (!montoValido()) return;
    pagar.disabled = true; pagar.textContent = 'Mandando la solicitud a tu banco…';
    try {
      const r = await api(`/api/bomba/${N}/pedido`, { body: { producto: sel.producto, monto: sel.monto, telefono: d, metodo: 'push' } });
      try { localStorage.setItem('cargalista:tel', d); } catch (e) { /* nada */ }
      const p = { pedido: r.pedido, llave: r.llave };
      guardarPedido(p);
      vistaEsperando(r.despacho, p);
      seguir(p);
    } catch (e) {
      pagar.disabled = false; actualizar();
      if (e.status === 409) return vistaOcupada(e.message);
      toast(e.message, 'error');
      if (e.status === 400 && /celular|número/i.test(e.message)) { telErr.textContent = e.message; tel.focus(); }
    }
  } },
    aviso ? el('div', { class: 'aviso aviso-ambar', role: 'status', text: aviso }) : null,
    el('section', { class: 'seccion' }, el('h2', { text: '1. ¿Qué combustible?' }), el('div', { class: 'productos', role: 'group', 'aria-label': 'Combustible' }, botonesProd)),
    el('section', { class: 'seccion' }, el('h2', { text: '2. ¿Cuánto cargas?' }),
      el('div', { class: 'montos', role: 'group', 'aria-label': 'Monto' }, rapidos),
      el('div', { style: { marginTop: '.7em' } }, el('label', { for: 'otro', text: 'Otro monto (pesos)' }), montoOtro,
        el('div', { class: 'ayuda', id: 'rango', text: `De ${pesos(CFG.montoMinimo)} a ${pesos(CFG.montoMaximo)}.` })),
      resumen),
    el('section', { class: 'seccion' }, el('h2', { text: '3. Tu celular' }),
      el('label', { for: 'tel', text: 'Celular de tu app del banco' }), tel,
      el('div', { class: 'ayuda', id: 'tel-ayuda', text: 'Ahí te llega la solicitud de cobro CoDi®. No guardamos tu número completo.' }), telErr),
    el('div', { class: 'seccion' }, pagar),
    el('p', { class: 'letra-chica', text: 'La bomba se libera en cuanto tu banco confirma el pago. Si no lo autorizas, la solicitud vence en 6 minutos y no se te cobra nada.' }));
  pintar('elegir', el('h2', { class: 'sr-only', text: `Pagar la carga en la bomba ${N}` }), form);
  actualizar();
}

// ------------------------------------------------------------------ 2. esperando al banco

function vistaEsperando(d, p) {
  const cobro = d.cobro || {};
  const vence = cobro.vence || (d.creado + CFG.vigencia);
  const cuenta = el('span', { class: 'cuenta' });
  const simulado = cobro.modo === 'demo';
  const pintarCuenta = () => {
    const ahora = Date.now() / 1000 + (window.__desfase || 0);
    cuenta.textContent = mmss(vence - ahora);
  };
  pintarCuenta();
  const reloj = setInterval(() => { if (vistaActual !== 'esperando') return clearInterval(reloj); pintarCuenta(); }, 1000);
  const cancelar = el('button', { class: 'btn btn-peligro btn-ancho', type: 'button', text: 'Cancelar pedido', onclick: async () => {
    cancelar.disabled = true;
    try {
      await api(`/api/bomba/${N}/pedido/${p.pedido}/cancelar`, { body: { llave: p.llave } });
      olvidarPedido(); parar();
      vistaElegir('Cancelaste el pedido. Si tu banco todavía muestra la solicitud, recházala o ignórala.');
    } catch (e) { cancelar.disabled = false; toast(e.message, 'error'); }
  } });
  pintar('esperando',
    el('div', { class: 'centro' },
      el('div', { class: 'telefono-anim', 'aria-hidden': 'true' }, iconoTel()),
      el('h2', { text: 'Abre la app de tu banco' }),
      el('p', { class: 'muted' }, 'Te mandamos una solicitud de cobro CoDi® al celular ', el('b', { text: '••' + (d.tel4 || '') }), '.'),
      el('div', { class: 'grande', text: pesos(d.monto) }),
      el('p', { text: `${d.productoNombre} · ≈ ${litros(d.litros)} · Bomba ${d.bomba}` }),
      el('p', null, el('span', { class: 'chip chip-ambar' }, el('span', { class: 'punto vivo' }), 'Esperando a tu banco'), ' ', el('span', { class: 'muted' }, 'vence en ', cuenta))),
    simulado ? el('div', { class: 'aviso aviso-ambar' }, el('b', { text: 'Simulador local: ' }), 'no es un cobro real. ',
      el('button', { class: 'btn btn-ambar btn-chico', type: 'button', text: 'Simular autorización del banco', onclick: async (ev) => {
        ev.target.disabled = true;
        try { await api(`/api/simulador/${N}/${p.pedido}/pagar`, { body: {} }); seguir(p); } catch (e) { toast(e.message, 'error'); ev.target.disabled = false; }
      } })) : null,
    el('div', { class: 'aviso aviso-verde', text: 'Cuando tu banco confirme, la bomba arranca sola. No tienes que enseñar ninguna captura.' }),
    el('details', { class: 'letra-chica' }, el('summary', { text: '¿No te llegó la notificación?' }),
      el('p', { text: 'Revisa que tengas CoDi® activo en la app de tu banco y que el número sea el registrado ahí. También puedes buscar la solicitud dentro de la app, en la sección CoDi®.' })),
    cancelar);
  anunciar(`Solicitud enviada por ${pesos(d.monto)}. Abre la app de tu banco para autorizar.`);
}

function iconoTel() {
  return el('svg:svg', { viewBox: '0 0 32 32', width: 44, height: 44, 'aria-hidden': 'true' },
    el('svg:rect', { x: 9, y: 3, width: 14, height: 26, rx: 3, fill: 'none', stroke: '#15212b', 'stroke-width': 2.2 }),
    el('svg:circle', { cx: 16, cy: 25, r: 1.4, fill: '#15212b' }),
    el('svg:path', { d: 'M12.5 13.5l2.5 2.5 4.5-5', fill: 'none', stroke: '#12784a', 'stroke-width': 2.4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
}

// ------------------------------------------------------------------ 3. bomba liberada / despachando

let enCurso = null;  // despacho que se esta animando (los litros se interpolan con el reloj del servidor)

function servidosAhora(d) {
  if (!d.finEstimado || !d.liberadoEn) return d.servidos || 0;
  const ahora = Date.now() / 1000 + (window.__desfase || 0);
  return Math.min(1, Math.max(0, (ahora - d.liberadoEn) / Math.max(1, d.finEstimado - d.liberadoEn))) * d.litros;
}

function animarLitros() {
  if (vistaActual !== 'despachando' || !enCurso) return;
  const s = servidosAhora(enCurso);
  const l = $('#l-servidos'), p = $('#p-servidos'), b = $('#barra-l');
  if (l) l.textContent = litros(s);
  if (p) p.textContent = pesos(s * enCurso.precio, true);
  if (b) b.style.width = (enCurso.litros ? Math.min(100, s / enCurso.litros * 100) : 0) + '%';
  requestAnimationFrame(animarLitros);
}

function vistaDespachando(d) {
  enCurso = d;
  const pct = d.litros ? Math.min(100, servidosAhora(d) / d.litros * 100) : 0;
  if (vistaActual === 'despachando') return;
  pintar('despachando',
    el('div', { class: 'centro' },
      el('div', { class: 'paso-ok', 'aria-hidden': 'true' }, el('svg:svg', { viewBox: '0 0 24 24', width: 46, height: 46 },
        el('svg:path', { d: 'M5 12.5l4.5 4.5L19 7.5', fill: 'none', stroke: '#fff', 'stroke-width': 3, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }))),
      el('h2', { text: '¡Pago confirmado!' }),
      el('p', null, 'Descuelga la manguera de ', el('b', { text: d.productoNombre }), ` en la bomba ${d.bomba}.`)),
    el('div', { class: 'lcd', role: 'group', 'aria-label': 'Despacho en curso' },
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Litros' }), el('span', { class: 'num', id: 'l-servidos', text: litros(d.servidos || 0) })),
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Importe' }), el('span', { class: 'num', id: 'p-servidos', text: pesos((d.servidos || 0) * d.precio, true) })),
      el('div', { class: 'barra-litros' }, el('span', { id: 'barra-l', style: { width: pct + '%' } }))),
    reciboDe(d, false));
  anunciar(`Pago confirmado. Descuelga la manguera de ${d.productoNombre}.`);
  requestAnimationFrame(animarLitros);
}

function reciboDe(d, final) {
  const filas = [
    ['Combustible', d.productoNombre], ['Precio', pesos(d.precio, true) + '/L'],
    ['Pagado', pesos(d.monto, true)], ['Litros pagados', litros(d.litros)],
  ];
  if (final) filas.push(['Litros servidos', litros(d.servidos || 0)]);
  if (d.tiempoPago !== null && d.tiempoPago !== undefined) filas.push(['Tu banco confirmó en', d.tiempoPago + ' s']);
  if (d.pagadoEn) filas.push(['Hora del pago', hora(d.pagadoEn)]);
  filas.push(['Clave de rastreo', d.rastreo || '—']);
  return el('div', { class: 'recibo' }, el('dl', null, filas.map(([k, v]) => [el('dt', { text: k }), el('dd', { text: v })])));
}

function vistaListo(d) {
  const falta = Math.round(((d.litros || 0) - (d.servidos || 0)) * d.precio * 100) / 100;
  pintar('listo',
    el('div', { class: 'centro' }, el('h2', { text: 'Carga completa' }),
      el('div', { class: 'grande', text: litros(d.servidos || d.litros) }), el('p', { class: 'muted', text: `de ${d.productoNombre} · Bomba ${d.bomba}` })),
    falta >= 1 ? el('div', { class: 'aviso aviso-ambar', text: `La bomba se detuvo antes (tanque lleno). Tienes ${pesos(falta, true)} a favor: el despachador ya lo tiene en su panel para devolvértelo.` }) : null,
    reciboDe(d, true),
    el('div', { class: 'seccion' }, el('button', { class: 'btn btn-ancho', type: 'button', text: 'Hacer otra carga', onclick: () => { olvidarPedido(); vistaElegir(); } })));
  anunciar('Carga completa.');
}

function vistaFin(d) {
  const textos = {
    vencido: ['Tu banco no confirmó a tiempo', 'La solicitud venció y no se te cobró nada. Si sí la autorizaste, no te preocupes: el pago no se pierde, avísale al despachador.'],
    cancelado: ['Pedido cancelado', 'No se te cobró nada. Si tu banco todavía muestra la solicitud, recházala.'],
    pagado_sin_despacho: ['Tu pago llegó tarde, pero no se pierde', 'El pedido ya estaba cancelado o vencido cuando tu banco confirmó. El despachador puede liberar la bomba o devolverte el dinero: muéstrale la clave de rastreo.'],
    devuelto: ['Devolución registrada', 'La estación registró la devolución de tu pago.'],
    error: ['No pudimos mandar la solicitud', 'Inténtalo de nuevo en unos segundos.'],
  };
  const [titulo, texto] = textos[d.estado] || ['Pedido cerrado', ''];
  pintar('fin', el('h2', { text: titulo }), el('p', { text: texto }),
    d.rastreo ? reciboDe(d, false) : null,
    el('div', { class: 'seccion' }, el('button', { class: 'btn btn-verde btn-ancho', type: 'button', text: 'Hacer un pedido nuevo', onclick: () => { olvidarPedido(); vistaElegir(); } })));
}

function vistaOcupada(mensaje) {
  parar();
  const reintento = el('button', { class: 'btn btn-claro btn-ancho', type: 'button', text: 'Revisar otra vez', onclick: () => vistaElegirSiLibre() });
  pintar('ocupada', el('h2', { text: `La bomba ${N} está ocupada` }),
    el('p', { text: mensaje || 'Hay otro pedido en curso en esta bomba.' }),
    el('p', { class: 'muted', text: 'Te avisamos aquí en cuanto se desocupe.' }), reintento);
  const mirar = async () => {
    if (vistaActual !== 'ocupada') return;
    try { const b = await api(`/api/bomba/${N}`); if (b.estado === 'libre') return vistaElegir('La bomba ya está libre.'); } catch (e) { /* reintenta */ }
    sondeo = setTimeout(mirar, 3000);
  };
  sondeo = setTimeout(mirar, 3000);
}

async function vistaElegirSiLibre() {
  try { const b = await api(`/api/bomba/${N}`); if (b.estado === 'libre') return vistaElegir(); toast('Sigue ocupada.'); } catch (e) { toast(e.message, 'error'); }
}

// ------------------------------------------------------------------ seguimiento del pedido

async function seguir(p) {
  parar();
  let r;
  try {
    r = await api(`/api/bomba/${N}/pedido/${encodeURIComponent(p.pedido)}?llave=${encodeURIComponent(p.llave)}`);
  } catch (e) {
    if (e.status === 404) { olvidarPedido(); return vistaElegir(); }
    sondeo = setTimeout(() => seguir(p), 4000);
    return;
  }
  window.__desfase = r.ahora - Date.now() / 1000;
  const d = r.despacho;
  if (d.estado === 'esperando_pago') { if (vistaActual !== 'esperando') vistaEsperando(d, p); }
  else if (d.estado === 'liberado') vistaDespachando(d);
  else if (d.estado === 'terminado') { if (vistaActual !== 'listo') vistaListo(d); }
  else if (ultimoEstado !== d.estado || vistaActual !== 'fin') vistaFin(d);
  ultimoEstado = d.estado;
  if (d.estado === 'esperando_pago' || d.estado === 'liberado') sondeo = setTimeout(() => seguir(p), d.estado === 'liberado' ? 1000 : 2000);
}

document.addEventListener('visibilitychange', () => {
  // Al volver de la app del banco se consulta de inmediato (no hay que esperar al siguiente sondeo).
  if (document.visibilityState === 'visible') { const p = leerPedido(); if (p && (vistaActual === 'esperando' || vistaActual === 'despachando')) seguir(p); }
});

iniciar();
