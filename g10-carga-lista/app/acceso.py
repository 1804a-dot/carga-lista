"""Acceso del gerente / despachador (PIN -> sesion firmada sin estado) y del controlador de cada bomba (llave HMAC).

- PIN: variable PIN_GERENTE (local) o parametro SSM (PIN_GERENTE_PARAM). Sin PIN configurado el panel queda cerrado,
  salvo en el simulador local (python dev.py --simulador), donde el PIN de prueba 2580 se muestra en pantalla.
- Controlador: el hardware de la bomba (o su pantalla) usa /api/controlador/<n> con la llave que da el panel.
"""

import base64
import hashlib
import hmac
import time

from peycore.http import HttpError

import estacion
import util

DURACION_S = 12 * 3600
MAX_INTENTOS = 8
VENTANA_S = 600
PIN_SIMULADOR = "2580"


def _pin_prueba_activo():
    # Simulador local y demo del jurado (PRUEBA_JURADO=1): PIN de prueba visible mientras no haya uno propio en SSM.
    return estacion.simulador_local() or estacion.prueba_jurado()


def pin_configurado():
    return util.param("PIN_GERENTE") or (PIN_SIMULADOR if _pin_prueba_activo() else "")


def pin_visible():
    return PIN_SIMULADOR if _pin_prueba_activo() and not util.param("PIN_GERENTE") else None


def _firma(clave, texto):
    mac = hmac.new(clave, texto.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def _clave_sesion(pin):
    return hashlib.sha256(("cargalista-sesion|" + pin + "|" + util.secreto_servidor()).encode("utf-8")).digest()


def emitir_token(pin, ahora=None):
    exp = int(ahora or time.time()) + DURACION_S
    return f"{exp}.{_firma(_clave_sesion(pin), str(exp))}"


def token_valido(token, ahora=None):
    pin = pin_configurado()
    if not pin or not isinstance(token, str) or "." not in token or len(token) > 200 or not token.isascii():
        return False
    exp, firma = token.split(".", 1)
    if not exp.isdigit() or len(exp) > 12 or int(exp) < (ahora or time.time()):
        return False
    return hmac.compare_digest(firma, _firma(_clave_sesion(pin), exp))


def iniciar_sesion(pin, ip=""):
    esperado = pin_configurado()
    if not esperado:
        raise HttpError(503, "El panel aún no tiene un PIN configurado (infra/configurar-carga.sh).")
    db = util.db()
    llave = f"INTENTOS#{ip or 'local'}"
    ahora = int(time.time())
    reg = db.get(llave, "N") or {"n": 0}
    if int(reg.get("n", 0)) >= MAX_INTENTOS and int(reg.get("ttl") or 0) > ahora:
        minutos = max(1, -(-(int(reg.get("ttl") or 0) - ahora) // 60))
        raise HttpError(429, f"Demasiados intentos. Espera {minutos} min y vuelve a probar.")
    if not isinstance(pin, (str, int)) or isinstance(pin, bool) or not hmac.compare_digest(str(pin).encode(), esperado.encode()):
        n = (int(reg.get("n", 0)) if int(reg.get("ttl") or 0) > ahora else 0) + 1
        db.put({"pk": llave, "sk": "N", "n": n, "ttl": ahora + VENTANA_S})
        restan = MAX_INTENTOS - n
        if restan <= 0:
            raise HttpError(429, f"PIN incorrecto. Por seguridad, espera {max(1, VENTANA_S // 60)} min antes de volver a probar.")
        aviso = "" if restan > 3 else (" Te queda 1 intento." if restan == 1 else f" Te quedan {restan} intentos.")
        raise HttpError(401, "PIN incorrecto." + aviso)
    db.borrar(llave, "N")
    return emitir_token(esperado)


def _bearer(req):
    cab = req.headers.get("authorization", "")
    return cab[7:].strip() if cab.lower().startswith("bearer ") else ""


def exigir_gerente(req):
    if not token_valido(_bearer(req)):
        raise HttpError(401, "Inicia sesión en el panel para continuar.")


def llave_controlador(n):
    return _firma(util.secreto_servidor().encode("utf-8"), f"controlador|{int(n)}")[:22]


def exigir_controlador(req, n):
    k = req.headers.get("x-controlador") or req.query.get("k") or ""
    if isinstance(k, str) and k and k.isascii() and hmac.compare_digest(k, llave_controlador(n)):
        return
    if token_valido(_bearer(req)):
        return
    raise HttpError(401, "Este controlador necesita la llave de la bomba (la da el panel del gerente).")
