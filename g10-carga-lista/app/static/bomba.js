/* Pantalla de la bomba (/bomba/<n>): QR hacia la pagina del cliente, cobro QR CoDi tactil y despacho en vivo. */
'use strict';

const N = numBombaDeRuta();
const pantalla = $('#pantalla');
const CLAVE_QR = 'cargalista:pantalla' + N;
let CFG = null;
let ultimo = null;          // ultima vista de la bomba
let firma = '';             // para no repintar si nada cambio
let desfase = 0;            // reloj del servidor - reloj local
let tactil = false;         // el cliente esta eligiendo monto en la pantalla
let sel = { producto: 'magna', monto: null };

const ahoraSrv = () => Date.now() / 1000 + desfase;

function chip(estado) {
  const e = $('#estado');
  vaciar(e);
  const clases = { libre: 'e-libre', esperando_pago: 'e-esperando', despachando: 'e-despachando' };
  e.append(el('span', { class: 'estado-chip ' + (clases[estado] || '') }, el('span', { class: 'punto' + (estado !== 'libre' ? ' vivo' : '') }), ESTADOS[estado] || estado));
}

function voz(t) { const v = $('#voz'); if (v.textContent !== t) v.textContent = t; }

function servidosAhora(d) {
  if (d.estado !== 'liberado' || !d.finEstimado) return d.servidos || 0;
  const total = Math.max(1, d.finEstimado - d.liberadoEn);
  return Math.min(1, Math.max(0, (ahoraSrv() - d.liberadoEn) / total)) * d.litros;
}

// ------------------------------------------------------------------ vistas

function vistaLibre(b) {
  const url = location.origin + '/b/' + N;
  const izquierda = el('section', null,
    el('p', { class: 'titular', text: 'Paga aquí con CoDi®' }),
    el('p', { class: 'sub', text: 'Sin efectivo y sin tarjeta: la bomba arranca en cuanto tu banco confirma el pago.' }),
    el('ol', { class: 'pasos' },
      el('li', null, el('b', { class: 'n', text: '1' }), el('span', null, 'Escanea el código con la cámara de tu celular.')),
      el('li', null, el('b', { class: 'n', text: '2' }), el('span', null, 'Elige combustible y monto, y escribe tu celular.')),
      el('li', null, el('b', { class: 'n', text: '3' }), el('span', null, 'Autoriza en la app de tu banco. La bomba se libera sola.'))),
    b.ultimo && ahoraSrv() - (b.ultimo.terminadoEn || 0) < 60 ? el('p', { class: 'simulado', style: { background: '#12392a', color: '#b6f5cf' } },
      `Gracias. Último despacho: ${litros(b.ultimo.servidos || b.ultimo.litros)} de ${b.ultimo.productoNombre} (${pesos(b.ultimo.monto)}).`) : null,
    CFG.peyConfigurado ? el('div', { class: 'fila-btns', style: { marginTop: '1.4em' } },
      el('button', { class: 'btn btn-claro', type: 'button', text: '¿Sin datos en el celular? Paga con QR CoDi aquí', onclick: () => { tactil = true; firma = ''; pintar(ultimo); } })) : null);
  const derecha = el('section', null,
    el('div', { class: 'qr-caja' }, qrSvg(url, 2)),
    el('p', { class: 'qr-pie' }, 'o abre ', el('b', { text: url.replace(/^https?:\/\//, '') })));
  vaciar(pantalla).append(izquierda, derecha);
  voz(`Bomba ${N} libre.`);
}

function vistaTactil() {
  const botones = CFG.productos.map(p => el('button', { type: 'button', class: 'producto', 'aria-pressed': String(p.clave === sel.producto),
    onclick: () => { sel.producto = p.clave; firma = ''; pintar(ultimo); } },
    el('span', { class: 'franja', style: { background: p.color } }), el('b', { text: p.nombre }), el('small', { text: pesos(p.precio, true) + '/L' })));
  const montos = [...(CFG.montosRapidos || [])];
  if (CFG.pruebaJurado) montos.unshift(1);
  const p = CFG.productos.find(x => x.clave === sel.producto);
  const botMontos = montos.map(m => el('button', { type: 'button', class: 'monto', 'aria-pressed': String(sel.monto === m),
    onclick: () => { sel.monto = m; firma = ''; pintar(ultimo); } }, pesos(m), el('small', { text: '≈ ' + litros(m / p.precio) })));
  const generar = el('button', { class: 'btn btn-ambar', type: 'button', text: sel.monto ? `Mostrar QR CoDi por ${pesos(sel.monto)}` : 'Elige un monto', onclick: async () => {
    generar.disabled = true; generar.textContent = 'Generando QR…';
    try {
      const r = await api(`/api/bomba/${N}/pedido`, { body: { producto: sel.producto, monto: sel.monto, metodo: 'qr' } });
      sessionStorage.setItem(CLAVE_QR, JSON.stringify({ pedido: r.pedido, llave: r.llave }));
      tactil = false; sel.monto = null; firma = ''; pintar(r);
    } catch (e) { toast(e.message, 'error'); generar.disabled = false; generar.textContent = `Mostrar QR CoDi por ${pesos(sel.monto)}`; }
  } });
  generar.disabled = !sel.monto;
  vaciar(pantalla).append(
    el('section', null, el('p', { class: 'titular', text: 'Pago con QR CoDi®' }),
      el('p', { class: 'sub', text: 'Elige combustible y monto. Después escanea el QR con la app de tu banco.' }),
      el('div', { class: 'tactil' }, el('div', { class: 'productos', role: 'group', 'aria-label': 'Combustible' }, botones),
        el('div', { class: 'montos', role: 'group', 'aria-label': 'Monto' }, botMontos)),
      el('div', { class: 'fila-btns', style: { marginTop: '1.2em' } }, generar,
        el('button', { class: 'btn btn-claro', type: 'button', text: 'Volver', onclick: () => { tactil = false; sel.monto = null; firma = ''; pintar(ultimo); } }))),
    el('section', null, el('p', { class: 'sub', text: 'El QR que aparece aquí es por el monto exacto de tu carga y vence en 6 minutos. Si se paga dos veces, el despachador ve el segundo pago para devolverlo.' })));
}

function vistaEsperando(b) {
  const d = b.despacho, c = d.cobro || {};
  const propio = (() => { try { return JSON.parse(sessionStorage.getItem(CLAVE_QR) || 'null'); } catch (e) { return null; } })();
  const cancelable = propio && propio.pedido === d.id;
  const cuenta = el('span', { class: 'cifra', id: 'cuenta', text: mmss((c.vence || 0) - ahoraSrv()) });
  const izquierda = el('section', null,
    el('p', { class: 'titular', text: d.metodo === 'qr' ? 'Escanea con la app de tu banco' : 'Autoriza en la app de tu banco' }),
    el('div', { class: 'grande', text: pesos(d.monto) }),
    el('p', { class: 'sub', text: `${d.productoNombre} · ≈ ${litros(d.litros)}` + (d.tel4 ? ` · solicitud al celular ••${d.tel4}` : '') }),
    el('p', { class: 'sub' }, 'Esperando la confirmación del banco · vence en ', cuenta),
    c.modo === 'demo' ? el('div', { class: 'simulado' }, 'Simulador local: no es un cobro real. ',
      el('button', { class: 'btn btn-ambar btn-chico', type: 'button', text: 'Simular pago', onclick: async (ev) => {
        ev.target.disabled = true;
        try { await api(`/api/simulador/${N}/${d.id}/pagar`, { body: {} }); refrescar(); } catch (e) { toast(e.message, 'error'); }
      } })) : null,
    cancelable ? el('div', { class: 'fila-btns', style: { marginTop: '1em' } }, el('button', { class: 'btn btn-peligro', type: 'button', text: 'Cancelar', onclick: async (ev) => {
      ev.target.disabled = true;
      try { await api(`/api/bomba/${N}/pedido/${d.id}/cancelar`, { body: { llave: propio.llave } }); sessionStorage.removeItem(CLAVE_QR); refrescar(); }
      catch (e) { toast(e.message, 'error'); ev.target.disabled = false; }
    } })) : null);
  let derecha;
  if (d.metodo === 'qr') {
    const img = c.qrImagen ? el('img', { src: c.qrImagen, alt: `QR CoDi por ${pesos(d.monto)}` }) : qrSvg(c.qrString || '', 2);
    derecha = el('section', null, el('div', { class: 'qr-caja' }, img), el('p', { class: 'qr-pie', text: 'QR CoDi® por el monto exacto de esta carga.' }));
  } else {
    derecha = el('section', null, el('div', { class: 'lcd' },
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Importe' }), el('span', { class: 'num', text: pesos(d.monto, true) })),
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Litros' }), el('span', { class: 'num', text: litros(d.litros) })),
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Estado' }), el('span', { class: 'num', style: { fontSize: '1.4rem' }, text: 'BLOQUEADA' }))));
  }
  vaciar(pantalla).append(izquierda, derecha);
  voz(`Esperando la confirmación del banco por ${pesos(d.monto)}.`);
}

function vistaDespachando(b) {
  const d = b.despacho;
  vaciar(pantalla).append(
    el('section', null, el('p', { class: 'titular', text: 'Pago confirmado: despachando' }),
      el('p', { class: 'sub', text: `${d.productoNombre} · ${pesos(d.precio, true)}/L` }),
      el('p', { class: 'sub', text: `El banco confirmó en ${d.tiempoPago ?? '—'} s · clave de rastreo ${d.rastreo || '—'}` })),
    el('section', null, el('div', { class: 'lcd', role: 'group', 'aria-label': 'Despacho en curso' },
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Litros' }), el('span', { class: 'num', id: 'litros', text: litros(servidosAhora(d)) })),
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Importe' }), el('span', { class: 'num', id: 'importe', text: pesos(servidosAhora(d) * d.precio, true) })),
      el('div', { class: 'fila' }, el('span', { class: 'etq', text: 'Pagado' }), el('span', { class: 'num', style: { fontSize: '1.6rem' }, text: pesos(d.monto, true) })))));
  voz(`Pago confirmado. Despachando ${d.productoNombre}.`);
}

function sinPey() {
  vaciar(pantalla).append(el('section', null, el('p', { class: 'titular', text: 'Esta bomba todavía no cobra con CoDi®' }),
    el('p', { class: 'sub', text: 'Falta configurar la API key de pey de la estación. Paga con el despachador.' })));
}

function pintar(b) {
  if (!b) return;
  ultimo = b;
  chip(b.estado);
  const d = b.despacho;
  const f = JSON.stringify([b.estado, d && d.id, d && d.estado, tactil, sel, b.ultimo && b.ultimo.id, CFG.peyConfigurado]);
  if (f === firma) return;
  firma = f;
  if (!CFG.peyConfigurado && b.estado === 'libre') return sinPey();
  if (b.estado === 'libre') return tactil ? vistaTactil() : vistaLibre(b);
  tactil = false;
  if (b.estado === 'esperando_pago' && d) return vistaEsperando(b);
  if (b.estado === 'despachando' && d) return vistaDespachando(b);
}

async function refrescar() {
  try {
    const b = await api(`/api/bomba/${N}`);
    desfase = b.ahora - Date.now() / 1000;
    pintar(b);
  } catch (e) { /* la pantalla sigue con lo ultimo */ }
}

function animar() {
  const b = ultimo;
  if (b && b.estado === 'despachando' && b.despacho) {
    const s = servidosAhora(b.despacho);
    const l = $('#litros'), i = $('#importe');
    if (l) l.textContent = litros(s);
    if (i) i.textContent = pesos(s * b.despacho.precio, true);
  }
  if (b && b.estado === 'esperando_pago' && b.despacho && b.despacho.cobro) {
    const c = $('#cuenta'); if (c) c.textContent = mmss(b.despacho.cobro.vence - ahoraSrv());
  }
  requestAnimationFrame(animar);
}

async function iniciar() {
  try { CFG = await api('/api/config'); } catch (e) { vaciar(pantalla).append(el('p', { text: e.message })); setTimeout(iniciar, 5000); return; }
  $('#titulo').append(iconoBomba(28), ` Bomba ${N}`);
  $('#estacion').textContent = CFG.estacion;
  document.title = `Bomba ${N} · ${CFG.estacion}`;
  const pintarReloj = () => { $('#reloj').textContent = new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }); };
  pintarReloj(); setInterval(pintarReloj, 15000);
  await refrescar();
  const ciclo = async () => { await refrescar(); setTimeout(ciclo, ultimo && ultimo.estado === 'libre' ? 2500 : 1500); };
  setTimeout(ciclo, 1500);
  requestAnimationFrame(animar);
}

iniciar();
