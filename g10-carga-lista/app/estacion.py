"""Carga Lista: la bomba se libera cuando el banco confirma el pago CoDi.

Flujo (prepago, el de todos los dias: "lleneme con $500"):
  1. El cliente escanea la calcomania de la bomba (o el despachador captura el pedido) y elige producto y monto.
  2. Se aparta la bomba (escritura condicional: un solo pedido activo por bomba) y se crea el cobro CoDi en pey:
     solicitud push al celular del cliente (POST /codi/pn) o QR en la pantalla de la bomba (POST /codi/qr).
  3. El banco confirma: webhook firmado de pey (o consulta de respaldo GET /transaction/...). SOLO entonces la bomba
     se libera (otra escritura condicional: se libera una sola vez) y empieza a despachar los litros pagados.
  4. Si el cobro vence o se cancela, la bomba se desaparta sola. Si el pago llega tarde, no se pierde: queda una
     alerta para el despachador ("liberar ahora" si el cliente sigue ahi, o devolverlo).

Llaves en la tabla:
  BOMBA#<n> / B                 estado de la bomba: libre | esperando_pago | despachando (+ despacho activo)
  DESP#<id> / D                 el despacho (pedido) con su cobro
  DIA#<fecha> / D#<ts>-<id>     indice de despachos del dia (para el panel del gerente)
  FEED / <ts>-<rand>            eventos con la llamada a pey que los provoco (panel y demo)
  ALERTAS / <ts>-<rand>         pagos que llegaron sin despacho (tarde o repetidos)
"""

import json
import logging
import secrets
import unicodedata

from peycore import cobros, config, pey
from peycore.http import HttpError

import util

log = logging.getLogger("carga")

VIGENCIA_S = 360            # minimo de pey para push y QR
FRENO_TEL = (3, 600)        # solicitudes push por celular cada 10 min
FRENO_BOMBA = (8, 600)      # pedidos por bomba cada 10 min
MAX_CAS = 8

PRODUCTOS_DEFECTO = [
    {"clave": "magna", "nombre": "Magna", "precio": 24.29, "color": "#1d8f4e"},
    {"clave": "premium", "nombre": "Premium", "precio": 25.79, "color": "#c4402d"},
    {"clave": "diesel", "nombre": "Diésel", "precio": 26.39, "color": "#2b3236"},
]


# ----------------------------------------------------------------------------- configuracion

def _json_env(nombre, defecto):
    texto = config.get(nombre)
    if not texto:
        return defecto
    try:
        return json.loads(texto)
    except ValueError:
        log.warning("%s no es JSON valido; se usa el valor por defecto", nombre)
        return defecto


def productos():
    salida = []
    for p in _json_env("PRODUCTOS", PRODUCTOS_DEFECTO):
        try:
            salida.append({"clave": str(p["clave"]), "nombre": str(p["nombre"]), "precio": round(float(p["precio"]), 4),
                           "color": str(p.get("color") or "#1d8f4e")})
        except (KeyError, TypeError, ValueError):
            continue
    return salida or PRODUCTOS_DEFECTO


def num_bombas():
    try:
        return max(1, min(12, int(config.get("BOMBAS", "4"))))
    except ValueError:
        return 4


def monto_minimo():
    return float(config.get("MONTO_MINIMO", "50") or 50)


def monto_maximo():
    return float(config.get("MONTO_MAXIMO", "3000") or 3000)


def montos_rapidos():
    return [m for m in _json_env("MONTOS_RAPIDOS", [200, 300, 500, 1000]) if isinstance(m, (int, float))][:6]


def prueba_jurado():
    return config.get("PRUEBA_JURADO") == "1"


def caudal_lps():
    """Litros por segundo del simulador de la bomba (el dinero es real; la manguera, en la demo, no)."""
    try:
        return max(0.2, float(config.get("CAUDAL_LPS", "2")))
    except ValueError:
        return 2.0


def nombre_estacion():
    return config.get("ESTACION_NOMBRE", "Estación Jacarandas")


def simulador_local():
    """Solo `python dev.py --simulador` (nunca en AWS): cobros simulados para probar la interfaz sin dinero."""
    return config.get("SIMULADOR_LOCAL") == "1" and config.modo() == "demo" and not config.get("TABLE_NAME")


def configurada():
    """La estacion publicada solo cobra de verdad: sin API key de pey no se crea ningun cobro."""
    return config.modo() == "real" or simulador_local()


def config_publica():
    return {"estacion": nombre_estacion(), "bombas": num_bombas(), "productos": productos(),
            "montoMinimo": monto_minimo(), "montoMaximo": monto_maximo(), "montosRapidos": montos_rapidos(),
            "pruebaJurado": prueba_jurado(), "peyConfigurado": configurada(), "simulador": simulador_local(),
            "vigencia": VIGENCIA_S, "ahora": util.ahora()}


def _producto(clave):
    p = next((x for x in productos() if x["clave"] == str(clave or "")), None)
    if not p:
        raise ValueError("Elige Magna, Premium o Diésel.")
    return p


def _num_bomba(n):
    try:
        n = int(str(n))
    except (TypeError, ValueError):
        raise HttpError(404, "Esa bomba no existe en esta estación.") from None
    if not 1 <= n <= num_bombas():
        raise HttpError(404, "Esa bomba no existe en esta estación.")
    return n


def _ascii(texto):
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")


# ----------------------------------------------------------------------------- feed y alertas

def feed(tipo, texto, api=None, **extra):
    t = util.ahora()
    item = {"pk": "FEED", "sk": f"{t:012d}-{secrets.token_hex(3)}", "tipo": tipo, "texto": texto, "ts": t,
            "ttl": t + 3 * 86400}
    if api:
        item["api"] = api
    item.update({k: v for k, v in extra.items() if v is not None})
    util.db().put(item)


def eventos(limite=30):
    filas = util.db().consultar("FEED")
    return [{k: v for k, v in e.items() if k not in ("pk", "sk", "ttl")} for e in reversed(filas[-limite:])]


def alerta(tipo, texto, **extra):
    t = util.ahora()
    aid = f"{t:012d}-{secrets.token_hex(3)}"
    item = {"pk": "ALERTAS", "sk": aid, "tipo": tipo, "texto": texto, "estado": "abierta", "creado": t,
            "ttl": t + 30 * 86400}
    item.update({k: v for k, v in extra.items() if v is not None})
    util.db().put(item)
    return aid


def alertas():
    return [{**{k: v for k, v in a.items() if k not in ("pk", "ttl")}, "id": a["sk"]}
            for a in reversed(util.db().consultar("ALERTAS"))]


# ----------------------------------------------------------------------------- bombas y despachos

def _bomba(n):
    pk = f"BOMBA#{n}"
    b = util.db().get(pk, "B")
    if b is None:
        util.db().put_si_no_existe({"pk": pk, "sk": "B", "bomba": n, "estado": "libre", "despacho": "", "version": 0})
        b = util.db().get(pk, "B")
    return b


def despacho(did):
    return util.db().get(f"DESP#{did}", "D") if did else None


def _actualizar_despacho(did, cambios, estados):
    return util.db().actualizar_si(f"DESP#{did}", "D", cambios, {"estado": list(estados)})


def _soltar_bomba(n, did, **extra):
    """Desaparta la bomba solo si sigue apartada por ESE despacho."""
    cambios = {"estado": "libre", "despacho": "", **extra}
    return util.db().actualizar_si(f"BOMBA#{n}", "B", cambios, {"despacho": did})


def _duracion_s(litros):
    return int(min(45, max(8, round(float(litros) / caudal_lps()))))


def pedir(n, producto, monto, telefono=None, metodo="push", origen="cliente", url_base=""):
    """Aparta la bomba y crea el cobro CoDi real en pey. Devuelve el estado publico de la bomba."""
    n = _num_bomba(n)
    if not configurada():
        raise HttpError(503, "Esta estación todavía no tiene configurada su API key de pey: no se puede cobrar.")
    p = _producto(producto)
    if isinstance(monto, bool) or not isinstance(monto, (int, float, str)):
        raise ValueError("Escribe el monto en pesos.")
    try:
        monto = round(float(str(monto).replace(",", "").replace("$", "").strip()), 2)
    except ValueError:
        raise ValueError("Escribe el monto en pesos.") from None
    if monto != monto:  # NaN
        raise ValueError("Escribe el monto en pesos.")
    if monto < monto_minimo() or monto > monto_maximo():
        raise ValueError(f"El monto va de {util.pesos_txt(monto_minimo())} a {util.pesos_txt(monto_maximo())}.")
    metodo = metodo if metodo in ("push", "qr") else None
    if not metodo:
        raise ValueError("El cobro se manda al celular (push) o con QR en la bomba.")
    tel = util.celular_10(telefono) if metodo == "push" else ""
    if metodo == "push" and len(tel) != 10:
        raise ValueError("Escribe tu celular de 10 dígitos (el de tu app del banco).")
    if not util.freno(f"BOMBA#{n}", *FRENO_BOMBA):
        raise HttpError(429, "Muchos pedidos seguidos en esta bomba. Espera un minuto.")
    if metodo == "push" and not util.freno(f"TEL#{tel}", *FRENO_TEL):
        raise HttpError(429, "Ya mandamos varias solicitudes a ese celular. Revisa tu app del banco o usa el QR.")

    refrescar_bomba(n)
    t = util.ahora()
    did = util.nuevo_id(5)
    litros = round(monto / p["precio"], 2)
    b = _bomba(n)
    r = util.db().actualizar_si(f"BOMBA#{n}", "B", {"estado": "esperando_pago", "despacho": did, "desde": t,
                                                     "version": int(b.get("version", 0)) + 1}, {"estado": "libre"})
    if r is None:
        actual = despacho(_bomba(n).get("despacho"))
        quien = "esperando un pago" if actual and actual["estado"] == "esperando_pago" else "despachando"
        raise HttpError(409, f"La bomba {n} está {quien}. Espera a que termine o usa otra bomba.", bomba=vista_bomba(n))
    d = {"pk": f"DESP#{did}", "sk": "D", "id": did, "bomba": n, "producto": p["clave"], "productoNombre": p["nombre"],
         "precio": p["precio"], "monto": monto, "litros": litros, "metodo": metodo, "tel4": tel[-4:] if tel else "",
         "estado": "esperando_pago", "origen": origen if origen in ("cliente", "despachador", "bomba") else "cliente",
         "llave": secrets.token_urlsafe(12), "creado": t, "fecha": util.fecha_de(t), "ttl": t + 90 * 86400}
    util.db().put(d)
    util.db().put({"pk": f"DIA#{d['fecha']}", "sk": f"D#{t:012d}-{did}", "despacho": did, "ttl": t + 90 * 86400})
    concepto = _ascii(f"Bomba {n} {p['nombre']} {litros:g} L")[:40]
    try:
        c = cobros.crear(ref=f"despacho-{did}", monto=monto, concepto=concepto, metodo=metodo, telefono=tel,
                         vigencia=VIGENCIA_S, tipo="despacho", meta={"despacho": did, "bomba": n},
                         datos={"despacho": did, "bomba": n})
    except pey.PeyError as e:
        log.warning("pey rechazo el cobro del despacho %s: %s (%s)", did, e, e.request_id)
        _actualizar_despacho(did, {"estado": "error", "error": str(e)[:200]}, ["esperando_pago"])
        _soltar_bomba(n, did)
        if e.status == 429:
            raise HttpError(503, "El servicio de pagos está saturado. Intenta en unos segundos.") from None
        if e.status and 400 <= e.status < 500:
            raise HttpError(400, "El banco no aceptó la solicitud. Revisa el número o usa el QR.") from None
        raise HttpError(502, "No pudimos contactar al servicio de pagos. Inténtalo de nuevo.") from None
    except Exception:
        _actualizar_despacho(did, {"estado": "error"}, ["esperando_pago"])
        _soltar_bomba(n, did)
        raise
    util.db().actualizar_si(f"DESP#{did}", "D", {"cobro": c["id"]})
    if metodo == "push":
        api = {"metodo": "POST", "ruta": "/codi/pn", "cuerpo": {"amount": monto, "phoneNumber": "••••••" + tel[-4:],
               "concept": concepto, "numRef": c["numRef"], "expiration": VIGENCIA_S,
               "metadata": {"cobroId": c["id"], "despacho": did, "bomba": str(n)}},
               "respuesta": {"transactionId": c.get("transactionId"), "codiId": c.get("codiId")}}
        texto = f"Bomba {n}: solicitud de cobro CoDi por {util.pesos_txt(monto)} al celular ••{tel[-4:]} ({p['nombre']}, {litros:g} L)"
    else:
        api = {"metodo": "POST", "ruta": "/codi/qr", "cuerpo": {"amount": monto, "concept": concepto, "numRef": c["numRef"],
               "expiration": VIGENCIA_S, "generateImage": True, "metadata": {"cobroId": c["id"], "despacho": did}},
               "respuesta": {"id": c.get("codiQrId")}}
        texto = f"Bomba {n}: QR CoDi por {util.pesos_txt(monto)} en la pantalla ({p['nombre']}, {litros:g} L)"
    feed("cobro", texto, api=api, bomba=n, despacho=did, monto=monto)
    # La llave solo la recibe quien hizo el pedido: con ella sigue y cancela SU pedido (la pantalla de la bomba es publica).
    return {**vista_bomba(n), "pedido": did, "llave": d["llave"]}


def refrescar_bomba(n):
    """Transiciones perezosas: cobro vencido -> bomba libre; despacho terminado -> bomba libre."""
    b = _bomba(n)
    did = b.get("despacho")
    if not did:
        return b
    d = despacho(did)
    if d is None:
        _soltar_bomba(n, did)
        return _bomba(n)
    t = util.ahora()
    if b["estado"] == "esperando_pago" and d["estado"] == "esperando_pago":
        c = cobros.refrescar(d.get("cobro")) if d.get("cobro") else None
        if c and c["estado"] == "pagado":
            return _bomba(n)  # el efecto del pago ya libero (o liberara) la bomba
        if c is None and t - int(d["creado"]) > 60 or c and c["estado"] in ("vencido", "cancelado"):
            if _actualizar_despacho(did, {"estado": "vencido", "cerrado": t}, ["esperando_pago"]):
                _soltar_bomba(n, did)
                feed("vencido", f"Bomba {n}: el cobro de {util.pesos_txt(d['monto'])} venció sin pago. La bomba quedó libre.",
                     bomba=n, despacho=did)
    elif b["estado"] == "despachando" and d["estado"] == "liberado" and t >= int(d.get("finEstimado") or 0):
        if _actualizar_despacho(did, {"estado": "terminado", "terminadoEn": int(d["finEstimado"]), "servidos": d["litros"]},
                                ["liberado"]):
            _soltar_bomba(n, did, ultimo=did)
            feed("terminado", f"Bomba {n}: despacho terminado · {d['litros']:g} L de {d['productoNombre']} "
                              f"({util.pesos_txt(d['monto'])}). Bomba libre.", bomba=n, despacho=did)
    elif d["estado"] not in ("esperando_pago", "liberado"):
        _soltar_bomba(n, did)
    return _bomba(n)


def _exigir_llave(d, llave):
    if not isinstance(llave, str) or not llave or not secrets.compare_digest(llave.encode(), str(d.get("llave", "")).encode()):
        raise HttpError(404, "No encontramos ese pedido en esta bomba.")


def cancelar(n, did, quien="cliente", llave=None):
    """Cancela un pedido que espera pago. El cobro NO se cancela en pey (una solicitud push no se puede retirar):
    si el cliente lo paga despues, el pago no se pierde: queda una alerta para liberar la bomba o devolverlo."""
    n = _num_bomba(n)
    d = despacho(did) if isinstance(did, str) and len(did) <= 40 else None
    if not d or int(d["bomba"]) != n:
        raise HttpError(404, "No encontramos ese pedido en esta bomba.")
    if quien != "despachador":
        _exigir_llave(d, llave)
    if not _actualizar_despacho(did, {"estado": "cancelado", "cerrado": util.ahora(), "canceladoPor": quien}, ["esperando_pago"]):
        d = despacho(did)
        if d["estado"] in ("liberado", "terminado"):
            raise HttpError(409, "Ese pedido ya se pagó: la bomba está despachando.")
        raise HttpError(409, "Ese pedido ya no está esperando pago.")
    _soltar_bomba(n, did)
    feed("cancelado", f"Bomba {n}: pedido de {util.pesos_txt(d['monto'])} cancelado por el {quien}. Bomba libre.",
         bomba=n, despacho=did)
    return vista_bomba(n)


def _liberar(d, c, t, tardio=False):
    """Pone la bomba a despachar los litros pagados. Una sola vez por despacho."""
    n = int(d["bomba"])
    fin = t + _duracion_s(d["litros"])
    cambios = {"estado": "liberado", "pagadoEn": int(c.get("pagado") or t), "liberadoEn": t, "finEstimado": fin,
               "rastreo": c.get("rastreo") or "", "confirmadoPor": c.get("confirmadoPor") or "",
               "tiempoPago": max(0, int(c.get("pagado") or t) - int(d["creado"]))}
    ocupar = {"estado": "despachando", "despacho": d["id"], "desde": t}
    if tardio:
        # Pago que llego tarde: primero se toma la bomba (solo si esta libre) y despues el despacho.
        cambios["liberadoTarde"] = True
        if util.db().actualizar_si(f"BOMBA#{n}", "B", ocupar, {"estado": "libre"}) is None:
            return False
        if _actualizar_despacho(d["id"], cambios, ["pagado_sin_despacho"]) is None:
            _soltar_bomba(n, d["id"])
            return False
        return True
    # Pago a tiempo: la bomba ya estaba apartada por este despacho.
    if _actualizar_despacho(d["id"], cambios, ["esperando_pago"]) is None:
        return False
    util.db().actualizar_si(f"BOMBA#{n}", "B", ocupar, {"despacho": d["id"]})
    return True


@cobros.al_pagar
def _al_pagar(c):
    if c.get("tipo") != "despacho":
        return
    datos = c.get("datos") or {}
    d = despacho(datos.get("despacho"))
    if d is None:
        alerta("sin_despacho", f"Llegó un pago de {util.pesos_txt(c['monto'])} sin despacho asociado (clave {c.get('rastreo') or '-'}). "
                               "Revísalo en tu estado de cuenta.", monto=c["monto"], cobro=c["id"])
        return
    t = util.ahora()
    n = int(d["bomba"])
    via = {"webhook": {"metodo": "WEBHOOK", "ruta": "POST /webhooks/pey",
                       "evento": "codi.pn.payment_received" if c["metodo"] == "push" else "codi.qr.payment_received",
                       "nota": "Firma Standard Webhooks verificada; webhook-id deduplicado."},
           "consulta": {"metodo": "GET", "ruta": f"/transaction/{c.get('transactionId') or '{id}'}" if c["metodo"] == "push"
                        else f"/transaction/codi/qr/{c.get('codiQrId') or '{id}'}", "respuesta": {"status": "PAID"},
                        "nota": "Consulta de respaldo con la API key (por si el webhook tarda)."}}.get(c.get("confirmadoPor"))
    if d["estado"] == "esperando_pago" and _liberar(d, c, t):
        d = despacho(d["id"])
        feed("pago", f"Bomba {n}: el banco confirmó {util.pesos_txt(d['monto'])} en {d['tiempoPago']} s "
                     f"(clave {d['rastreo'] or '-'}). Bomba liberada: {d['litros']:g} L de {d['productoNombre']}.",
             api=via, bomba=n, despacho=d["id"], monto=d["monto"])
        return
    d = despacho(d["id"])
    if d["estado"] in ("vencido", "cancelado"):
        if _actualizar_despacho(d["id"], {"estado": "pagado_sin_despacho", "pagadoEn": int(c.get("pagado") or t),
                                          "rastreo": c.get("rastreo") or "", "confirmadoPor": c.get("confirmadoPor") or "",
                                          "tiempoPago": max(0, int(c.get("pagado") or t) - int(d["creado"]))},
                                ["vencido", "cancelado"]):
            alerta("pago_tardio", f"Bomba {n}: llegó el pago de {util.pesos_txt(d['monto'])} de un pedido que ya estaba "
                                  f"{'cancelado' if d['estado'] == 'cancelado' else 'vencido'} (clave {c.get('rastreo') or '-'}). "
                                  "Si el cliente sigue ahí, libera la bomba; si no, devuélvelo.",
                   monto=d["monto"], bomba=n, despacho=d["id"])
            feed("pago_tardio", f"Bomba {n}: pago tardío de {util.pesos_txt(d['monto'])}: quedó una alerta para el despachador.",
                 api=via, bomba=n, despacho=d["id"], monto=d["monto"])


def pago_repetido(c, transaction_id, monto, rastreo=None):
    """Un QR CoDi se puede pagar dos veces mientras no venza: el segundo pago no despacha dos veces, se avisa."""
    d = despacho((c.get("datos") or {}).get("despacho"))
    clave = f"DUP#{transaction_id}"
    if not util.db().put_si_no_existe({"pk": clave, "sk": "X", "ttl": util.ahora() + 30 * 86400}):
        return False
    alerta("duplicado", f"Pago repetido de {util.pesos_txt(monto)} en la bomba {d['bomba'] if d else '?'} "
                        f"(clave {rastreo or '-'}): el despacho ya estaba pagado. Devuélvelo.",
           monto=monto, despacho=d["id"] if d else None, bomba=d["bomba"] if d else None)
    feed("duplicado", f"Pago repetido de {util.pesos_txt(monto)}: no se despacha dos veces; quedó por devolver.",
         bomba=d["bomba"] if d else None, monto=monto)
    return True


def atender_alerta(aid, accion):
    a = util.db().get("ALERTAS", aid)
    if not a:
        raise HttpError(404, "No encontramos esa alerta.")
    if a["estado"] != "abierta":
        raise HttpError(409, "Esa alerta ya se atendió.")
    if accion == "liberar":
        if a.get("tipo") != "pago_tardio":
            raise ValueError("Solo un pago tardío puede liberar la bomba.")
        d = despacho(a.get("despacho"))
        if not d or d["estado"] != "pagado_sin_despacho":
            raise HttpError(409, "Ese pago ya se atendió.")
        n = int(d["bomba"])
        refrescar_bomba(n)
        c = cobros.obtener(d.get("cobro")) or {}
        if not _liberar(d, {**c, "pagado": d.get("pagadoEn"), "rastreo": d.get("rastreo"),
                            "confirmadoPor": d.get("confirmadoPor")}, util.ahora(), tardio=True):
            raise HttpError(409, f"La bomba {n} está ocupada. Espera a que se desocupe y vuelve a intentar.")
        nuevo = "atendida"
        feed("liberado_tarde", f"Bomba {n}: el despachador liberó el pago tardío de {util.pesos_txt(d['monto'])}.", bomba=n, despacho=d["id"])
    elif accion == "devuelto":
        nuevo = "devuelta"
        if a.get("despacho"):
            _actualizar_despacho(a["despacho"], {"estado": "devuelto"}, ["pagado_sin_despacho"])
        feed("devuelto", f"Se registró la devolución de {util.pesos_txt(a.get('monto') or 0)}.")
    else:
        raise ValueError("Acción no válida.")
    r = util.db().actualizar_si("ALERTAS", aid, {"estado": nuevo, "resuelta": util.ahora()}, {"estado": "abierta"})
    if r is None:
        raise HttpError(409, "Esa alerta ya se atendió.")
    return {**{k: v for k, v in r.items() if k not in ("pk", "ttl")}, "id": aid}


# ----------------------------------------------------------------------------- vistas publicas

def _despacho_publico(d, t):
    if not d:
        return None
    servidos = d.get("servidos")
    if d["estado"] == "liberado":
        total = max(1, int(d["finEstimado"]) - int(d["liberadoEn"]))
        servidos = round(min(1.0, max(0.0, (t - int(d["liberadoEn"])) / total)) * float(d["litros"]), 2)
    c = cobros.obtener(d.get("cobro")) if d.get("cobro") else None
    return {"id": d["id"], "bomba": d["bomba"], "producto": d["producto"], "productoNombre": d["productoNombre"],
            "precio": d["precio"], "monto": d["monto"], "litros": d["litros"], "metodo": d["metodo"], "tel4": d.get("tel4"),
            "estado": d["estado"], "creado": d["creado"], "pagadoEn": d.get("pagadoEn"), "liberadoEn": d.get("liberadoEn"),
            "finEstimado": d.get("finEstimado"), "servidos": servidos, "rastreo": d.get("rastreo"),
            "tiempoPago": d.get("tiempoPago"), "confirmadoPor": d.get("confirmadoPor"),
            "cobro": cobros.publico(c) if c else None}


def vista_bomba(n, refrescar=True):
    n = _num_bomba(n)
    b = refrescar_bomba(n) if refrescar else _bomba(n)
    t = util.ahora()
    activo = despacho(b.get("despacho"))
    ultimo = despacho(b.get("ultimo")) if not activo else None
    return {"bomba": n, "estado": b["estado"], "despacho": _despacho_publico(activo, t),
            "ultimo": _despacho_publico(ultimo, t) if ultimo and t - int(ultimo.get("terminadoEn") or 0) < 90 else None,
            "ahora": t}


def vista_estacion():
    return {"estacion": nombre_estacion(), "bombas": [vista_bomba(n) for n in range(1, num_bombas() + 1)],
            "alertas": [a for a in alertas() if a["estado"] == "abierta"][:10], "feed": eventos(25),
            "peyConfigurado": configurada(), "ahora": util.ahora()}


def seguir_despacho(n, did, llave):
    """Lo que consulta la pagina del cliente cada 2 s: su pedido (aunque la bomba ya este libre)."""
    n = _num_bomba(n)
    d = despacho(did) if isinstance(did, str) and len(did) <= 40 else None
    if not d or int(d["bomba"]) != n:
        raise HttpError(404, "No encontramos ese pedido.")
    _exigir_llave(d, llave)
    refrescar_bomba(n)
    d = despacho(did)
    if d["estado"] == "esperando_pago" and d.get("cobro"):
        cobros.refrescar(d["cobro"])
        refrescar_bomba(n)
        d = despacho(did)
    return {"despacho": _despacho_publico(d, util.ahora()), "ahora": util.ahora()}


# ----------------------------------------------------------------------------- panel del gerente

def resumen(fecha=None):
    fecha = fecha or util.hoy()
    filas = util.db().consultar(f"DIA#{fecha}")
    ds = [d for d in (despacho(f.get("despacho")) for f in filas) if d]
    pagados = [d for d in ds if d.get("pagadoEn")]
    servidos = [d for d in ds if d["estado"] in ("liberado", "terminado")]

    def vendidos(d):  # lo que salio si ya termino (tanque lleno = menos); lo pagado si sigue en curso
        return float(d.get("servidos") if d["estado"] == "terminado" and d.get("servidos") is not None else d["litros"])
    por_producto = {}
    for p in productos():
        xs = [d for d in pagados if d["producto"] == p["clave"]]
        por_producto[p["clave"]] = {"nombre": p["nombre"], "color": p["color"], "n": len(xs),
                                    "monto": round(sum(float(d["monto"]) for d in xs), 2),
                                    "litros": round(sum(vendidos(d) for d in xs if d in servidos), 2)}
    por_bomba = []
    for n in range(1, num_bombas() + 1):
        xs = [d for d in pagados if int(d["bomba"]) == n]
        por_bomba.append({"bomba": n, "n": len(xs), "monto": round(sum(float(d["monto"]) for d in xs), 2)})
    tiempos = [int(d["tiempoPago"]) for d in pagados if d.get("tiempoPago") is not None]
    abiertas = [a for a in alertas() if a["estado"] == "abierta"]
    return {"fecha": fecha, "estacion": nombre_estacion(), "peyConfigurado": configurada(),
            "ventas": round(sum(float(d["monto"]) for d in pagados), 2), "pagos": len(pagados),
            "litros": round(sum(vendidos(d) for d in servidos), 2),
            "tiempoPromedio": round(sum(tiempos) / len(tiempos)) if tiempos else None,
            "push": sum(1 for d in pagados if d["metodo"] == "push"), "qr": sum(1 for d in pagados if d["metodo"] == "qr"),
            "vencidos": sum(1 for d in ds if d["estado"] == "vencido"),
            "cancelados": sum(1 for d in ds if d["estado"] == "cancelado"),
            "porProducto": por_producto, "porBomba": por_bomba,
            "despachos": [_despacho_publico(d, util.ahora()) for d in sorted(ds, key=lambda x: -int(x["creado"]))[:40]],
            "alertas": abiertas, "alertasRecientes": alertas()[:15], "feed": eventos(30), "ahora": util.ahora()}


# ----------------------------------------------------------------------------- controlador de la bomba (hardware)

def controlador(n):
    """Lo que consulta el controlador fisico de la bomba (o el simulador): si esta autorizada y cuantos litros."""
    v = vista_bomba(n)
    d = v["despacho"]
    ok = bool(d) and v["estado"] == "despachando" and d["estado"] == "liberado"
    return {"bomba": v["bomba"], "autorizado": ok, "despacho": d["id"] if ok else None,
            "producto": d["producto"] if ok else None, "litros": d["litros"] if ok else 0,
            "monto": d["monto"] if ok else 0, "ahora": v["ahora"]}


def terminar(n, did, litros=None, quien="controlador"):
    """El controlador (o el despachador) reporta que la manguera se colgo. Si salieron menos litros de los pagados
    (tanque lleno), queda una alerta con el saldo a favor del cliente: pey no hace devoluciones por API."""
    n = _num_bomba(n)
    d = despacho(did) if isinstance(did, str) and len(did) <= 40 else None
    if not d or int(d["bomba"]) != n:
        raise HttpError(404, "No encontramos ese despacho en esta bomba.")
    if d["estado"] != "liberado":
        raise HttpError(409, "Ese despacho ya terminó." if d["estado"] == "terminado" else "Ese despacho no está en curso.")
    t = util.ahora()
    if litros is None:
        litros = _despacho_publico(d, t)["servidos"]
    if isinstance(litros, bool) or not isinstance(litros, (int, float)) or litros != litros or litros < 0:
        raise ValueError("Litros servidos no válidos.")
    litros = round(min(float(litros), float(d["litros"])), 2)
    if _actualizar_despacho(did, {"estado": "terminado", "terminadoEn": t, "servidos": litros,
                                  "detenidoPor": quien}, ["liberado"]) is None:
        raise HttpError(409, "Ese despacho ya terminó.")
    _soltar_bomba(n, did, ultimo=did)
    faltan = round(float(d["litros"]) - litros, 2)
    if faltan >= 0.05:
        saldo = round(faltan * float(d["precio"]), 2)
        util.db().actualizar_si(f"DESP#{did}", "D", {"saldoFavor": saldo})
        alerta("saldo_favor", f"Bomba {n}: se pagaron {d['litros']:g} L y salieron {litros:g} L (tanque lleno). "
                              f"Devuelve {util.pesos_txt(saldo)} al cliente (clave {d.get('rastreo') or '-'}).",
               monto=saldo, bomba=n, despacho=did)
        feed("saldo_favor", f"Bomba {n}: se detuvo en {litros:g} L de {d['litros']:g} L. Saldo a favor del cliente: "
                            f"{util.pesos_txt(saldo)}.", bomba=n, despacho=did, monto=saldo)
    else:
        feed("terminado", f"Bomba {n}: despacho terminado · {litros:g} L de {d['productoNombre']} "
                          f"({util.pesos_txt(d['monto'])}). Bomba libre.", bomba=n, despacho=did)
    return vista_bomba(n)
