"""Carga Lista: prepago CoDi en la gasolinera. La bomba se libera cuando el banco confirma el pago.

Una sola Lambda sirve la API, el webhook de pey, las paginas (portada, pagina del cliente que abre la calcomania de la
bomba, pantalla de la bomba, panel del gerente, calcomania imprimible y demo en vivo) y la tarea programada "sondear".
"""

import json
import logging
import time
from pathlib import Path
from urllib.parse import unquote

from peycore import cobros, config, http
from peycore.http import HttpError, respuesta

import acceso
import estacion
import reenvio
import util

log = logging.getLogger("carga")
ESTATICOS = Path(__file__).resolve().parent / "static"

app = http.App(estaticos=ESTATICOS)
for _ruta, _archivo in (("/b/{n}", "cliente.html"), ("/bomba/{n}", "bomba.html"), ("/panel", "panel.html"),
                        ("/calcomania/{n}", "calcomania.html"), ("/demo", "demo.html")):
    app.pagina(_ruta, _archivo)

_limpio_en = 0


def _claves_al_dia():
    """config cachea tambien los parametros SSM vacios: se olvidan cada minuto para que la API key, el secreto del
    webhook o el PIN que alguien acaba de configurar se tomen sin redesplegar (peycore no se edita)."""
    global _limpio_en
    ahora = time.time()
    if ahora - _limpio_en < 60:
        return
    _limpio_en = ahora
    for k in [k for k, v in config._cache.items() if not v]:
        config._cache.pop(k, None)


def _gerente(req):
    _claves_al_dia()
    acceso.exigir_gerente(req)


def _bomba(req):
    _claves_al_dia()
    return estacion._num_bomba(req.params["n"])


def _texto(d, campo, maximo=80):
    v = d.get(campo)
    if v is None:
        return None
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise ValueError(f"Dato no válido: {campo}.")
    return str(v)[:maximo]


# ------------------------------------------------------------------ portada, salud y configuracion

@app.get("/api/salud")
def salud(req):
    _claves_al_dia()
    return {"ok": True, "modo": config.modo(), "peyConfigurado": estacion.configurada()}


@app.get("/api/config")
def configuracion(req):
    _claves_al_dia()
    return {**estacion.config_publica(), "pinSimulador": acceso.pin_visible()}


@app.post("/webhooks/pey")
def webhook_pey(req):
    _claves_al_dia()
    st, r = cobros.procesar_webhook(req.headers, req.cuerpo)
    if st == 200:
        util.db().put({"pk": "WEBHOOK", "sk": "ULTIMO", "ts": util.ahora()})
        # Un QR CoDi se puede pagar dos veces mientras no vence: el segundo pago se detecta aqui.
        if r.get("cobro") and r.get("cambio") is False:
            try:
                ev = json.loads(req.cuerpo)
                c = cobros.obtener(r["cobro"])
                tx = ev.get("transactionId")
                if c and tx and c.get("transactionId") and tx != c["transactionId"]:
                    estacion.pago_repetido(c, tx, ev.get("amount") or c["monto"], (ev.get("metadata") or {}).get("trackingKey"))
            except (ValueError, KeyError, TypeError):
                log.warning("no se pudo revisar un pago repetido")
        # La API key se comparte con otros proyectos y pey admite un solo webhook: lo que no es de esta estacion se
        # reenvia intacto (misma firma). Un evento repetido no se reenvia, asi no hay ciclos.
        if not r.get("cobro") and not r.get("repetido"):
            reenvio.reenviar(req.headers, req.cuerpo)
    return respuesta(st, r)


# ------------------------------------------------------------------ cliente (calcomania de la bomba) y pantalla

@app.get("/api/bomba/{n}")
def bomba(req):
    return estacion.vista_bomba(_bomba(req))


@app.post("/api/bomba/{n}/pedido")
def bomba_pedido(req):
    n = _bomba(req)
    d = req.json()
    metodo = d.get("metodo", "push")
    origen = "bomba" if metodo == "qr" else "cliente"
    r = estacion.pedir(n, _texto(d, "producto"), d.get("monto"), _texto(d, "telefono", 30), metodo, origen)
    return respuesta(201, r)


@app.get("/api/bomba/{n}/pedido/{id}")
def bomba_pedido_estado(req):
    n = _bomba(req)
    return estacion.seguir_despacho(n, req.params["id"], req.query.get("llave") or req.headers.get("x-llave"))


@app.post("/api/bomba/{n}/pedido/{id}/cancelar")
def bomba_pedido_cancelar(req):
    n = _bomba(req)
    d = req.json()
    return estacion.cancelar(n, req.params["id"], "cliente", d.get("llave") or req.headers.get("x-llave"))


@app.get("/api/calcomania/{n}")
def calcomania(req):
    n = _bomba(req)
    return {"bomba": n, "url": f"{req.origen}/b/{n}", "estacion": estacion.nombre_estacion(),
            "productos": estacion.productos()}


@app.get("/api/demo/feed")
def demo_feed(req):
    """Para la pantalla /demo del jurado (PRUEBA_JURADO=1): las llamadas a pey de la estacion, sin datos personales
    (el celular va enmascarado). En una estacion real esta ruta no existe y el feed solo se ve en el panel."""
    _claves_al_dia()
    if not estacion.prueba_jurado() and not estacion.simulador_local():
        raise HttpError(404, "No encontrado")
    return {"feed": estacion.eventos(20), "peyConfigurado": estacion.configurada(), "ahora": util.ahora()}


# ------------------------------------------------------------------ controlador fisico de la bomba

@app.get("/api/controlador/{n}")
def controlador(req):
    n = _bomba(req)
    acceso.exigir_controlador(req, n)
    return estacion.controlador(n)


@app.post("/api/controlador/{n}/fin")
def controlador_fin(req):
    n = _bomba(req)
    acceso.exigir_controlador(req, n)
    d = req.json()
    return estacion.terminar(n, d.get("despacho"), d.get("litros"), "controlador")


# ------------------------------------------------------------------ panel del gerente / despachador

@app.post("/api/panel/login")
def panel_login(req):
    _claves_al_dia()
    return {"token": acceso.iniciar_sesion(req.json().get("pin"), req.ip)}


@app.get("/api/panel")
def panel(req):
    _gerente(req)
    r = estacion.resumen(req.query.get("fecha") or None)
    r["bombasVivo"] = [estacion.vista_bomba(n) for n in range(1, estacion.num_bombas() + 1)]
    ultimo = util.db().get("WEBHOOK", "ULTIMO")
    r["webhookUltimo"] = ultimo["ts"] if ultimo else None
    r["webhookConfigurado"] = bool(config.pey_webhook_secret())
    r["pinSimulador"] = acceso.pin_visible()
    return r


@app.get("/api/panel/controlador/{n}")
def panel_llave_controlador(req):
    _gerente(req)
    n = estacion._num_bomba(req.params["n"])
    k = acceso.llave_controlador(n)
    return {"bomba": n, "llave": k, "pantalla": f"{req.origen}/bomba/{n}?k={k}",
            "api": f"{req.origen}/api/controlador/{n}"}


@app.post("/api/panel/bomba/{n}/pedido")
def panel_pedido(req):
    _gerente(req)
    n = estacion._num_bomba(req.params["n"])
    d = req.json()
    r = estacion.pedir(n, _texto(d, "producto"), d.get("monto"), _texto(d, "telefono", 30), d.get("metodo", "push"),
                       "despachador")
    return respuesta(201, r)


@app.post("/api/panel/bomba/{n}/cancelar")
def panel_cancelar(req):
    _gerente(req)
    n = estacion._num_bomba(req.params["n"])
    return estacion.cancelar(n, req.json().get("despacho"), "despachador")


@app.post("/api/panel/bomba/{n}/detener")
def panel_detener(req):
    """Tanque lleno: el despachador cuelga la manguera antes de los litros pagados. Queda el saldo a favor."""
    _gerente(req)
    n = estacion._num_bomba(req.params["n"])
    return estacion.terminar(n, req.json().get("despacho"), None, "despachador")


@app.post("/api/panel/alertas/{id}/{accion}")
def panel_alerta(req):
    _gerente(req)
    return estacion.atender_alerta(unquote(req.params["id"])[:40], req.params["accion"])


# ------------------------------------------------------------------ simulador local (nunca en AWS)

@app.post("/api/simulador/{n}/{id}/pagar")
def simulador_pagar(req):
    """Solo `python dev.py --simulador`: el "banco" autoriza el cobro simulado. En AWS esta ruta responde 404."""
    if not estacion.simulador_local():
        raise HttpError(404, "No encontrado")
    n = _bomba(req)
    d = estacion.despacho(req.params["id"])
    if not d or int(d["bomba"]) != n or not d.get("cobro"):
        raise HttpError(404, "No encontramos ese pedido.")
    cobros.simular_pago(d["cobro"])
    return estacion.vista_bomba(n)


# ------------------------------------------------------------------ tarea programada (cada minuto)

@app.tarea("sondear")
def sondear():
    """Respaldo del webhook (consulta a pey los cobros pendientes), efectos pendientes y bombas que terminaron."""
    _claves_al_dia()
    revisados = cobros.sondear()
    for n in range(1, estacion.num_bombas() + 1):
        estacion.refrescar_bomba(n)
    return {"cobros": revisados}


handler = app.handler
