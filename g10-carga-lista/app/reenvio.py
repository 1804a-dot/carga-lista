"""Reenvio del webhook de pey a otros proyectos que usan la misma API key.

pey admite un solo webhook por API key. Cuando varios proyectos comparten la key (como en el hackaton), el webhook apunta
a Carga Lista y aqui se reenvia, sin tocarlo, a las URLs de REENVIAR_WEBHOOK (https, separadas por coma). El cuerpo y
los headers webhook-id / webhook-timestamp / webhook-signature viajan intactos: cada destino verifica la firma con el
mismo secreto, descarta los webhook-id repetidos y responde 200 a los cobros que no son suyos.

Solo se reenvia un evento con firma valida, nuevo (no repetido) y que no era de un cobro de esta estacion.
"""

import logging
import threading
import urllib.error
import urllib.request

from peycore import config

log = logging.getLogger("carga.reenvio")
HEADERS = ("webhook-id", "webhook-timestamp", "webhook-signature")
TIMEOUT_S = 4
MAX_DESTINOS = 5


def destinos():
    texto = config.get("REENVIAR_WEBHOOK") or ""
    return [u.strip() for u in texto.split(",") if u.strip().startswith("https://")][:MAX_DESTINOS]


def _enviar(url, datos, headers, resultados):
    req = urllib.request.Request(url, data=datos, method="POST", headers={
        "content-type": "application/json", "user-agent": "carga-lista-reenvio/1",
        **{h: headers[h] for h in HEADERS if headers.get(h)}})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 (solo https configurado)
            resultados[url] = r.status
    except urllib.error.HTTPError as e:
        resultados[url] = e.code
    except Exception as e:  # red, timeout: el destino tiene su consulta de respaldo
        resultados[url] = type(e).__name__


def reenviar(headers, cuerpo):
    """Reenvia en paralelo y espera como maximo TIMEOUT_S. Devuelve {url: status o error}."""
    urls = destinos()
    if not urls:
        return {}
    datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
    resultados = {}
    hilos = [threading.Thread(target=_enviar, args=(u, datos, headers, resultados), daemon=True) for u in urls]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(TIMEOUT_S + 1)
    for u in urls:
        st = resultados.get(u, "sin respuesta")
        if st != 200:
            log.warning("reenvio del webhook a %s: %s", u, st)
    return resultados
