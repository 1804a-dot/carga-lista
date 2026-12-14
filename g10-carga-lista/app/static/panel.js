/* Panel del gerente / despachador: bombas en vivo, alertas (pago tardio, repetido, saldo a favor), cobro desde el
   panel, ventas del dia y la bitacora de llamadas a la API de pey. */
'use strict';

const app = $('#app');
let CFG = null;
let token = sessionStorage.getItem('cargalista:token') || '';
let sondeo = null;
let firmaFeed = '';
let vistos = new Set();
let abiertos = new Set();

const auth = () => ({ authorization: 'Bearer ' + token });

function salir(mensaje) {
  token = ''; sessionStorage.removeItem('cargalista:token'); clearTimeout(sondeo);
  $('#salir').classList.add('oculto');
  vistaLogin(mensaje);
}

async function llamar(ruta, cuerpo) {
  try {
    return await api(ruta, { headers: auth(), ...(cuerpo !== undefined ? { body: cuerpo } : {}) });
  } catch (e) {
    if (e.status === 401) salir('Tu sesión terminó. Vuelve a entrar.');
    throw e;
  }
}

// ------------------------------------------------------------------ login

function vistaLogin(mensaje) {
  const pin = el('input', { type: 'password', id: 'pin', inputmode: 'numeric', autocomplete: 'current-password', maxlength: 8, required: true,
    'aria-describedby': 'pin-error' });
  const err = el('div', { class: 'error-campo', id: 'pin-error', role: 'alert', text: mensaje || '' });
  const boton = el('button', { class: 'btn btn-ancho', type: 'submit', text: 'Entrar' });
  vaciar(app).append(el('form', { class: 'tarjeta login', onsubmit: async (ev) => {
    ev.preventDefault(); err.textContent = ''; boton.disabled = true;
    try {
      const r = await api('/api/panel/login', { body: { pin: pin.value } });
      token = r.token; sessionStorage.setItem('cargalista:token', token);
      $('#salir').classList.remove('oculto');
      cargar();
    } catch (e) { err.textContent = e.message; pin.select(); boton.disabled = false; }
  } },
  el('h1', { style: { fontSize: '1.4rem' }, text: 'Panel del gerente' }),
  el('p', { class: 'muted', text: 'Bombas en vivo, pagos confirmados por el banco y alertas para el despachador.' }),
  CFG && CFG.pinSimulador ? el('div', { class: 'aviso aviso-ambar' }, 'Simulador local · PIN de prueba: ', el('b', { text: CFG.pinSimulador })) : null,
  el('label', { for: 'pin', text: 'PIN' }), pin, err, el('div', { style: { marginTop: '.8em' } }, boton)));
  pin.focus();
}

// ------------------------------------------------------------------ panel

async function cargar() {
  clearTimeout(sondeo);
  let r;
  try { r = await llamar('/api/panel'); } catch (e) {
    if (e.status !== 401) { toast(e.message, 'error'); sondeo = setTimeout(cargar, 5000); }
    return;
  }
  pintar(r);
  sondeo = setTimeout(cargar, 2500);
}

function kpi(valor, etiqueta) { return el('div', { class: 'kpi' }, el('div', { class: 'v', text: valor }), el('div', { class: 'e', text: etiqueta })); }

function tarjetaBomba(b) {
  const d = b.despacho;
  let det, acciones = [];
  if (b.estado === 'libre') {
    det = b.ultimo ? `Último: ${litros(b.ultimo.servidos || b.ultimo.litros)} de ${b.ultimo.productoNombre}` : 'Lista para cobrar';
    acciones.push(el('button', { class: 'btn btn-verde btn-chico', type: 'button', text: 'Cobrar aquí', 'data-k': 'b' + b.bomba + 'c', onclick: () => dialogoCobro(b.bomba) }));
  } else if (b.estado === 'esperando_pago' && d) {
    det = `${pesos(d.monto)} · ${d.productoNombre} · ${d.metodo === 'qr' ? 'QR en pantalla' : 'push a ••' + d.tel4}`;
    acciones.push(el('button', { class: 'btn btn-peligro btn-chico', type: 'button', text: 'Cancelar', 'data-k': 'b' + b.bomba + 'x', onclick: (ev) => accion(ev, `/api/panel/bomba/${b.bomba}/cancelar`, { despacho: d.id }, 'Pedido cancelado.') }));
  } else if (b.estado === 'despachando' && d) {
    det = `${litros(d.servidos)} de ${litros(d.litros)} · ${d.productoNombre} · pagó ${pesos(d.monto)}`;
    acciones.push(el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: 'Detener (tanque lleno)', 'data-k': 'b' + b.bomba + 'd', onclick: (ev) => accion(ev, `/api/panel/bomba/${b.bomba}/detener`, { despacho: d.id }, 'Despacho detenido. Si sobró dinero, quedó como saldo a favor.') }));
  }
  const clases = { libre: 'chip-verde', esperando_pago: 'chip-ambar', despachando: '' };
  return el('article', { class: 'bomba ' + b.estado },
    el('h3', null, iconoBomba(20), `Bomba ${b.bomba}`, el('span', { class: 'chip ' + (clases[b.estado] || ''), style: { marginLeft: 'auto' } }, ESTADOS[b.estado] || b.estado)),
    el('div', { class: 'det', text: det || '' }),
    el('div', { class: 'fila-btns' }, acciones,
      el('a', { class: 'btn btn-claro btn-chico', href: `/bomba/${b.bomba}`, target: '_blank', rel: 'noopener', text: 'Pantalla' })));
}

async function accion(ev, ruta, cuerpo, ok) {
  const b = ev.currentTarget; b.disabled = true;
  try { await llamar(ruta, cuerpo); toast(ok); cargar(); } catch (e) { if (e.status !== 401) toast(e.message, 'error'); b.disabled = false; }
}

function tarjetaAlerta(a) {
  const botones = [];
  if (a.tipo === 'pago_tardio') botones.push(el('button', { class: 'btn btn-verde btn-chico', type: 'button', text: 'Liberar la bomba',
    onclick: (ev) => accion(ev, `/api/panel/alertas/${encodeURIComponent(a.id)}/liberar`, {}, 'Bomba liberada con el pago tardío.') }));
  botones.push(el('button', { class: 'btn btn-claro btn-chico', type: 'button', text: 'Ya lo devolví',
    onclick: (ev) => accion(ev, `/api/panel/alertas/${encodeURIComponent(a.id)}/devuelto`, {}, 'Devolución registrada.') }));
  const etiquetas = { pago_tardio: 'Pago tardío', duplicado: 'Pago repetido', saldo_favor: 'Saldo a favor', sin_despacho: 'Pago sin pedido' };
  return el('div', { class: 'alerta' + (a.tipo === 'duplicado' ? ' rojo' : '') },
    el('b', { text: (etiquetas[a.tipo] || 'Alerta') + ' · ' + pesos(a.monto || 0, true) }), el('span', { class: 'muted', text: ' · ' + hora(a.creado) }),
    el('div', { text: a.texto }), el('div', { class: 'fila-btns' }, botones));
}

function itemFeed(e) {
  const clave = e.ts + e.texto;
  const nuevo = vistos.size > 0 && !vistos.has(clave);
  vistos.add(clave);
  const api_ = e.api;
  return el('li', { class: nuevo ? 'nuevo' : '' },
    el('div', { class: 'cuando', text: hora(e.ts) }),
    el('div', null, api_ ? el('span', { class: 'metodo-api' + (api_.metodo === 'WEBHOOK' ? ' wh' : ''), text: api_.metodo + ' ' + api_.ruta }) : null, e.texto),
    api_ ? el('details', { 'data-k': clave, open: abiertos.has(clave) }, el('summary', { text: 'Ver la llamada' }), el('pre', { text: JSON.stringify(api_, null, 2) })) : null);
}

function pintar(r) {
  const f = JSON.stringify({ ...r, ahora: 0 });
  if (f === firmaFeed) return;
  firmaFeed = f;
  abiertos = new Set($$('details[open]', app).map(d => d.dataset.k));
  const act = document.activeElement;
  const foco = act && app.contains(act) && act.dataset ? act.dataset.k : null;
  $('#estacion').textContent = r.estacion;
  const wh = $('#wh');
  vaciar(wh).append(r.webhookConfigurado
    ? el('span', { class: 'chip chip-verde' }, el('span', { class: 'punto' }), r.webhookUltimo ? 'Webhook de pey · último ' + hora(r.webhookUltimo) : 'Webhook de pey listo')
    : el('span', { class: 'chip chip-ambar', text: 'Webhook sin secreto: se confirma por consulta' }));
  const total = Math.max(1, ...Object.values(r.porProducto).map(p => p.monto));
  const nodos = [
    !r.peyConfigurado ? el('div', { class: 'aviso aviso-rojo', text: 'La estación no tiene API key de pey: no puede cobrar. Configúrala con infra/configurar-carga.sh.' }) : null,
    r.pinSimulador ? el('div', { class: 'aviso aviso-ambar', text: 'Simulador local: los cobros no son reales.' }) : null,
    el('div', { class: 'kpis' },
      kpi(pesos(r.ventas), 'Cobrado hoy con CoDi®'), kpi(String(r.pagos), `Pagos · ${r.push} push / ${r.qr} QR`),
      kpi(litros(r.litros), 'Litros vendidos'), kpi(r.tiempoPromedio === null ? '—' : r.tiempoPromedio + ' s', 'Del cobro a la bomba liberada')),
    el('div', { class: 'bombas' }, r.bombasVivo.map(tarjetaBomba)),
    el('div', { class: 'cols' },
      el('div', null,
        el('section', { class: 'bloque' }, el('h2', null, 'Alertas para el despachador ', el('span', { class: 'chip ' + (r.alertas.length ? 'chip-ambar' : 'chip-verde'), text: String(r.alertas.length) })),
          r.alertas.length ? r.alertas.map(tarjetaAlerta) : el('p', { class: 'muted', text: 'Sin pendientes. Aquí aparecen los pagos que llegan tarde, los repetidos y los saldos a favor (tanque lleno).' })),
        el('section', { class: 'bloque' }, el('h2', { text: 'Despachos de hoy' }),
          r.despachos.length ? el('div', { class: 'tabla-env' }, el('table', null,
            el('thead', null, el('tr', null, ['Hora', 'Bomba', 'Producto', 'Monto', 'Litros', 'Vía', 'Banco', 'Estado'].map(t => el('th', { scope: 'col', text: t })))),
            el('tbody', null, r.despachos.map(d => el('tr', null,
              el('td', { text: hora(d.creado) }), el('td', { text: String(d.bomba) }), el('td', { text: d.productoNombre }),
              el('td', { class: 'num', text: pesos(d.monto, true) }), el('td', { class: 'num', text: litros(d.servidos ?? 0) }),
              el('td', { text: d.metodo === 'qr' ? 'QR' : 'Push' }), el('td', { text: d.tiempoPago !== null && d.tiempoPago !== undefined ? d.tiempoPago + ' s' : '—' }),
              el('td', { text: ({ esperando_pago: 'Esperando', liberado: 'Despachando', terminado: 'Terminado', vencido: 'Venció', cancelado: 'Cancelado', pagado_sin_despacho: 'Pago tardío', devuelto: 'Devuelto', error: 'Error' })[d.estado] || d.estado }))))))
            : el('p', { class: 'muted', text: 'Todavía no hay despachos hoy.' })),
        el('section', { class: 'bloque' }, el('h2', { text: 'Ventas por combustible' }),
          el('div', { class: 'barras' }, Object.values(r.porProducto).map(p => el('div', { class: 'b' },
            el('span', { text: p.nombre }), el('div', { class: 'pista' }, el('span', { style: { width: (p.monto / total * 100) + '%', background: p.color } })),
            el('span', { class: 'cifra', style: { textAlign: 'right' }, text: pesos(p.monto) })))))),
      el('section', { class: 'bloque' }, el('h2', { text: 'Bitácora de la API de pey' }),
        el('p', { class: 'muted', style: { fontSize: '.88rem' }, text: 'Cada cobro, confirmación y liberación, con la llamada que lo provocó.' }),
        el('ul', { class: 'feed' }, r.feed.map(itemFeed)))),
  ];
  vaciar(app).append(...nodos.filter(Boolean));
  if (foco) { const x = app.querySelector(`[data-k="${CSS.escape(foco)}"]`); if (x) x.focus({ preventScroll: true }); }
}

// ------------------------------------------------------------------ cobro desde el panel

function dialogoCobro(n) {
  const dlg = el('dialog', { class: 'cobrar', 'aria-labelledby': 'dlg-t' });
  const origen = document.activeElement;
  const cerrar = () => { if (dlg.open) dlg.close(); dlg.remove(); if (origen && origen.focus) origen.focus(); };
  const prod = el('select', { id: 'c-prod' }, CFG.productos.map(p => el('option', { value: p.clave, text: `${p.nombre} · ${pesos(p.precio, true)}/L` })));
  const monto = el('input', { type: 'text', id: 'c-monto', inputmode: 'decimal', maxlength: 8, required: true, placeholder: '500' });
  const metodo = el('select', { id: 'c-metodo' }, el('option', { value: 'push', text: 'Solicitud al celular del cliente (push)' }), el('option', { value: 'qr', text: 'QR CoDi en la pantalla de la bomba' }));
  const tel = el('input', { type: 'tel', id: 'c-tel', inputmode: 'tel', maxlength: 20, placeholder: '55 0000 0000' });
  const err = el('div', { class: 'error-campo', role: 'alert' });
  const caja = el('div', { id: 'c-caja-tel' }, el('label', { for: 'c-tel', text: 'Celular del cliente' }), tel);
  metodo.addEventListener('change', () => caja.classList.toggle('oculto', metodo.value === 'qr'));
  const enviar = el('button', { class: 'btn btn-verde', type: 'submit', text: 'Mandar cobro' });
  dlg.append(el('form', { method: 'dialog', onsubmit: async (ev) => {
    ev.preventDefault(); err.textContent = ''; enviar.disabled = true;
    try {
      await llamar(`/api/panel/bomba/${n}/pedido`, { producto: prod.value, monto: monto.value, metodo: metodo.value, telefono: celular10(tel.value) });
      toast(metodo.value === 'qr' ? `QR CoDi en la pantalla de la bomba ${n}.` : `Solicitud CoDi enviada para la bomba ${n}.`);
      cerrar(); cargar();
    } catch (e) { err.textContent = e.message; enviar.disabled = false; }
  } },
  el('h2', { id: 'dlg-t', style: { fontSize: '1.2rem' }, text: `Cobrar en la bomba ${n}` }),
  el('label', { for: 'c-prod', text: 'Combustible' }), prod,
  el('label', { for: 'c-monto', style: { marginTop: '.7em' }, text: 'Monto (pesos)' }), monto,
  el('label', { for: 'c-metodo', style: { marginTop: '.7em' }, text: 'Cómo paga' }), metodo,
  el('div', { style: { marginTop: '.7em' } }, caja), err,
  el('div', { class: 'fila-btns', style: { marginTop: '1em' } }, enviar, el('button', { class: 'btn btn-claro', type: 'button', text: 'Cancelar', onclick: cerrar }))));
  dlg.addEventListener('cancel', (ev) => { ev.preventDefault(); cerrar(); });
  document.body.append(dlg);
  dlg.showModal();
  monto.focus();
}

// ------------------------------------------------------------------ inicio

(async function iniciar() {
  $('#logo').append(iconoBomba(24));
  $('#salir').addEventListener('click', () => salir());
  try { CFG = await api('/api/config'); } catch (e) { CFG = { productos: [] }; }
  if (token) { $('#salir').classList.remove('oculto'); cargar(); } else vistaLogin();
})();
