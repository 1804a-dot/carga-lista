"""Reenvio del webhook a otros proyectos que comparten la API key (pey admite un solo webhook por key)."""

import json
import os
from unittest import mock

from helpers import TEL, Base

import reenvio

DESTINO = "https://otro-proyecto.example/webhooks/pey"


class Respuesta:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestReenvio(Base):
    def setUp(self):
        super().setUp()
        self.enviados = []

        def falso_urlopen(req, timeout=None):
            self.enviados.append((req.full_url, req.data, {k.lower(): v for k, v in req.header_items()}))
            return Respuesta()

        for p in (mock.patch.dict(os.environ, {"REENVIAR_WEBHOOK": f"{DESTINO}, http://inseguro.example/x, "}),
                  mock.patch("urllib.request.urlopen", falso_urlopen)):
            p.start()
            self.parches.append(p)

    def evento_ajeno(self):
        return {"type": "codi.pn.payment_received", "amount": 1, "transactionId": "01AJENO",
                "metadata": {"trackingKey": "RK9", "externalMetadata": {"cobroId": "cobro-de-otro-proyecto"}}}

    def test_reenvia_intacto_lo_que_no_es_de_la_estacion(self):
        cuerpo = json.dumps(self.evento_ajeno())
        st, r = self.webhook(cuerpo, wid="msg_ajeno")
        self.assertEqual((st, r.get("sinCobro")), (200, True))
        ((url, datos, headers),) = self.enviados  # el http:// se ignora
        self.assertEqual(url, DESTINO)
        self.assertEqual(datos.decode(), cuerpo)
        self.assertEqual(headers["webhook-id"], "msg_ajeno")
        self.assertIn("webhook-signature", headers)
        self.assertIn("webhook-timestamp", headers)

    def test_no_reenvia_repetidos_ni_firmas_malas(self):
        cuerpo = json.dumps(self.evento_ajeno())
        self.webhook(cuerpo, wid="msg_x")
        self.webhook(cuerpo, wid="msg_x")
        self.webhook(cuerpo, firma_valida=False)
        self.assertEqual(len(self.enviados), 1)

    def test_no_reenvia_cobros_propios(self):
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 201, r)
        self.pagar(r)
        self.assertEqual(self.enviados, [])

    def test_destino_caido_no_rompe_el_webhook(self):
        def caido(req, timeout=None):
            raise TimeoutError("sin respuesta")

        with mock.patch("urllib.request.urlopen", caido):
            st, _ = self.webhook(json.dumps(self.evento_ajeno()))
        self.assertEqual(st, 200)

    def test_sin_destinos(self):
        with mock.patch.dict(os.environ, {"REENVIAR_WEBHOOK": ""}):
            self.assertEqual(reenvio.reenviar({}, "{}"), {})
