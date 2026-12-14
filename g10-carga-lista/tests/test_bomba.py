"""El flujo central: pedido -> cobro CoDi real (pey falso) -> confirmacion del banco -> bomba liberada -> terminado."""

from helpers import TEL, Base, cobros, estacion, pey

from peycore.http import HttpError  # noqa: F401  (se usa en otros modulos de prueba)


class TestPedidoPush(Base):
    def test_cuerpo_del_push_a_pey(self):
        r = self.pedir(monto=500, telefono="+52 1 55 0000 0001")
        self.assertEqual(r["estado"], "esperando_pago")
        (m, ruta, cuerpo), = self.pey.rutas("/codi/pn")
        self.assertEqual(cuerpo["phoneNumber"], TEL)
        self.assertEqual(cuerpo["amount"], 500.0)
        self.assertEqual(cuerpo["expiration"], 360)
        self.assertRegex(cuerpo["numRef"], r"^\d{1,7}$")
        self.assertTrue(cuerpo["concept"].isascii() and len(cuerpo["concept"]) <= 40, cuerpo["concept"])
        self.assertIn("Bomba 1", cuerpo["concept"])
        self.assertEqual(cuerpo["metadata"]["despacho"], r["pedido"])
        self.assertEqual(cuerpo["metadata"]["bomba"], "1")
        d = r["despacho"]
        self.assertEqual(d["litros"], round(500 / 24.29, 2))
        self.assertEqual(d["tel4"], "0001")
        self.assertNotIn("llave", d)

    def test_la_bomba_no_se_libera_sin_pago(self):
        r = self.pedir()
        self.reloj.avanzar(30)
        self.assertEqual(self.bomba()["estado"], "esperando_pago")
        self.assertEqual(self.estado(r)["estado"], "esperando_pago")

    def test_webhook_libera_la_bomba(self):
        r = self.pedir(monto=300)
        self.reloj.avanzar(12)
        w = self.pagar(r)
        self.assertTrue(w["cambio"])
        b = self.bomba()
        self.assertEqual(b["estado"], "despachando")
        d = self.estado(r)
        self.assertEqual(d["estado"], "liberado")
        self.assertEqual(d["tiempoPago"], 12)
        self.assertEqual(d["rastreo"], "RK123456789")
        self.assertEqual(d["confirmadoPor"], "webhook")
        tipos = [e["tipo"] for e in estacion.eventos()]
        self.assertIn("pago", tipos)

    def test_webhook_repetido_no_libera_dos_veces(self):
        r = self.pedir()
        ev = self.evento(self.cobro_de(r))
        st1, w1 = self.webhook(ev, wid="msg_fijo")
        st2, w2 = self.webhook(ev, wid="msg_fijo")
        st3, w3 = self.webhook(ev)  # mismo pago, otro webhook-id
        self.assertEqual((st1, st2, st3), (200, 200, 200))
        self.assertTrue(w1["cambio"])
        self.assertTrue(w2.get("repetido"))
        self.assertFalse(w3["cambio"])
        self.assertEqual(len([e for e in estacion.eventos() if e["tipo"] == "pago"]), 1)
        self.assertEqual(self.alertas("duplicado"), [])

    def test_firma_invalida_no_libera(self):
        r = self.pedir()
        st, _ = self.webhook(self.evento(self.cobro_de(r)), firma_valida=False)
        self.assertEqual(st, 401)
        self.assertEqual(self.bomba()["estado"], "esperando_pago")

    def test_consulta_de_respaldo_libera_sin_webhook(self):
        r = self.pedir()
        c = self.cobro_de(r)
        self.pey.tx[c["transactionId"]] = {"id": c["transactionId"], "status": "PAID", "datePaid": int(self.reloj.t) + 5,
                                           "metadata": {"trackingKey": "RKCONSULTA"}}
        self.reloj.avanzar(5)
        d = self.estado(r)
        self.assertEqual(d["estado"], "liberado")
        self.assertEqual(d["confirmadoPor"], "consulta")
        self.assertEqual(d["rastreo"], "RKCONSULTA")

    def test_despacho_termina_y_la_bomba_queda_libre(self):
        r = self.pedir(monto=100)
        self.pagar(r)
        self.reloj.avanzar(60)
        b = self.bomba()
        self.assertEqual(b["estado"], "libre")
        self.assertEqual(b["ultimo"]["estado"], "terminado")
        self.assertEqual(b["ultimo"]["servidos"], b["ultimo"]["litros"])
        self.assertEqual(self.estado(r)["estado"], "terminado")

    def test_progreso_de_litros(self):
        r = self.pedir(monto=500)
        self.pagar(r)
        d0 = self.estado(r)
        self.reloj.avanzar((d0["finEstimado"] - d0["liberadoEn"]) / 2)
        d = self.estado(r)
        self.assertAlmostEqual(d["servidos"], d["litros"] / 2, delta=0.6)


class TestBombaOcupada(Base):
    def test_segundo_pedido_en_la_misma_bomba(self):
        self.pedir(n=2)
        st, r = self.http("POST", "/api/bomba/2/pedido", {"producto": "magna", "monto": 200, "telefono": "5500000002"})
        self.assertEqual(st, 409)
        self.assertIn("esperando un pago", r["error"])
        self.assertEqual(len(self.pey.rutas("/codi/pn")), 1)

    def test_pedidos_simultaneos_un_solo_cobro(self):
        def uno(i):
            return lambda: estacion.pedir(3, "magna", 200, f"55000000{i:02d}")
        res = self.en_paralelo([uno(i) for i in range(6)])
        ok = [x for x in res if x[0]]
        self.assertEqual(len(ok), 1, res)
        self.assertEqual(len(self.pey.rutas("/codi/pn")), 1)
        for exito, e in res:
            if not exito:
                self.assertEqual(getattr(e, "status", None), 409, e)

    def test_otra_bomba_si_se_puede(self):
        self.pedir(n=1)
        self.pedir(n=2, telefono="5500000002")
        self.assertEqual(len(self.pey.rutas("/codi/pn")), 2)


class TestVencimientoYCancelacion(Base):
    def test_cobro_vencido_libera_la_bomba(self):
        r = self.pedir()
        self.reloj.avanzar(361)
        self.assertEqual(self.bomba()["estado"], "libre")
        self.assertEqual(self.estado(r)["estado"], "vencido")
        self.pedir(telefono="5500000002")  # la bomba ya acepta otro pedido

    def test_pago_tardio_no_se_pierde(self):
        r = self.pedir(monto=250)
        self.reloj.avanzar(361)
        self.bomba()  # vence
        self.pagar(r)
        d = self.estado(r)
        self.assertEqual(d["estado"], "pagado_sin_despacho")
        (a,) = self.alertas("pago_tardio")
        self.assertEqual(a["monto"], 250.0)
        self.assertEqual(self.bomba()["estado"], "libre")
        h = self.login()
        st, x = self.http("POST", f"/api/panel/alertas/{a['id']}/liberar", {}, h)
        self.assertEqual(st, 200, x)
        self.assertEqual(self.bomba()["estado"], "despachando")
        self.assertEqual(self.estado(r)["estado"], "liberado")
        st, x = self.http("POST", f"/api/panel/alertas/{a['id']}/liberar", {}, h)
        self.assertEqual(st, 409)

    def test_pago_tardio_con_bomba_ocupada(self):
        r = self.pedir(monto=250)
        self.reloj.avanzar(361)
        self.bomba()
        otro = self.pedir(telefono="5500000003")
        self.pagar(r)
        (a,) = self.alertas("pago_tardio")
        h = self.login()
        st, x = self.http("POST", f"/api/panel/alertas/{a['id']}/liberar", {}, h)
        self.assertEqual(st, 409)
        self.assertIn("ocupada", x["error"])
        self.assertEqual(self.estado(r)["estado"], "pagado_sin_despacho")
        self.assertEqual(self.bomba()["despacho"]["id"], otro["pedido"])
        st, x = self.http("POST", f"/api/panel/alertas/{a['id']}/devuelto", {}, h)
        self.assertEqual(st, 200, x)
        self.assertEqual(self.estado(r)["estado"], "devuelto")

    def test_cliente_cancela_con_su_llave(self):
        r = self.pedir()
        st, x = self.http("POST", f"/api/bomba/1/pedido/{r['pedido']}/cancelar", {"llave": "otra"})
        self.assertEqual(st, 404)
        st, x = self.http("POST", f"/api/bomba/1/pedido/{r['pedido']}/cancelar", {"llave": r["llave"]})
        self.assertEqual(st, 200, x)
        self.assertEqual(x["estado"], "libre")
        st, x = self.http("POST", f"/api/bomba/1/pedido/{r['pedido']}/cancelar", {"llave": r["llave"]})
        self.assertEqual(st, 409)
        # Si de todos modos lo paga, queda la alerta (pey no retira una solicitud push).
        self.pagar(r)
        self.assertEqual(len(self.alertas("pago_tardio")), 1)

    def test_no_se_cancela_un_pedido_pagado(self):
        r = self.pedir()
        self.pagar(r)
        st, x = self.http("POST", f"/api/bomba/1/pedido/{r['pedido']}/cancelar", {"llave": r["llave"]})
        self.assertEqual(st, 409)
        self.assertIn("ya se pagó", x["error"])

    def test_seguir_pedido_exige_llave(self):
        r = self.pedir()
        st, _ = self.http("GET", f"/api/bomba/1/pedido/{r['pedido']}")
        self.assertEqual(st, 404)
        st, _ = self.http("GET", f"/api/bomba/2/pedido/{r['pedido']}?llave={r['llave']}")
        self.assertEqual(st, 404)


class TestQr(Base):
    def test_qr_en_la_pantalla(self):
        r = self.pedir(metodo="qr", telefono=None)
        (m, ruta, cuerpo), = self.pey.rutas("/codi/qr")
        self.assertEqual(cuerpo["expiration"], 360)
        self.assertTrue(cuerpo["generateImage"])
        self.assertNotIn("phoneNumber", cuerpo)
        b = self.bomba()
        self.assertTrue(b["despacho"]["cobro"]["qrImagen"].startswith("data:image/png;base64,"))
        self.pagar(r, txid="01QRPAGO1")
        self.assertEqual(self.bomba()["estado"], "despachando")

    def test_qr_pagado_dos_veces(self):
        r = self.pedir(metodo="qr", telefono=None)
        self.pagar(r, txid="01QRPAGO1")
        self.pagar(r, txid="01QRPAGO2", rastreo="RKSEGUNDO")
        (a,) = self.alertas("duplicado")
        self.assertIn("Devuélvelo", a["texto"])
        self.pagar(r, txid="01QRPAGO2", rastreo="RKSEGUNDO")  # el mismo segundo pago otra vez: una sola alerta
        self.assertEqual(len(self.alertas("duplicado")), 1)


class TestErroresDePey(Base):
    def test_pey_rechaza_el_numero(self):
        self.pey.falla["/codi/pn"] = pey.PeyError("phoneNumber invalido", status=400, tipo="VALIDATION_ERROR")
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 400)
        self.assertIn("banco no aceptó", r["error"])
        self.assertEqual(self.bomba()["estado"], "libre")

    def test_pey_no_responde(self):
        self.pey.falla["/codi/pn"] = pey.PeyError("timeout", status=503, tipo="RED")
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 502)
        self.assertEqual(self.bomba()["estado"], "libre")
        del self.pey.falla["/codi/pn"]
        self.pedir()

    def test_pey_saturado(self):
        self.pey.falla["/codi/pn"] = pey.PeyError("rate", status=429, tipo="RATE_LIMIT")
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 503)
        self.assertEqual(self.bomba()["estado"], "libre")


class TestSinApiKey(Base):
    real = False

    def test_sin_llave_no_cobra(self):
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 503)
        self.assertIn("API key", r["error"])
        st, c = self.http("GET", "/api/config")
        self.assertFalse(c["peyConfigurado"])
        self.assertFalse(c["simulador"])
        self.assertIsNone(c["pinSimulador"])

    def test_simulador_no_existe_fuera_de_dev(self):
        st, _ = self.http("POST", "/api/simulador/1/abc/pagar", {})
        self.assertEqual(st, 404)

    def test_simulador_no_se_activa_en_aws(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"SIMULADOR_LOCAL": "1", "TABLE_NAME": "tabla-aws"}):
            self.assertFalse(estacion.simulador_local())


class TestSimuladorLocal(Base):
    real = False

    def setUp(self):
        super().setUp()
        import os
        from unittest import mock
        self.p = mock.patch.dict(os.environ, {"SIMULADOR_LOCAL": "1"})
        self.p.start()

    def tearDown(self):
        self.p.stop()
        super().tearDown()

    def test_flujo_simulado(self):
        r = self.pedir()
        self.assertEqual(r["despacho"]["cobro"]["modo"], "demo")
        st, b = self.http("POST", f"/api/simulador/1/{r['pedido']}/pagar", {})
        self.assertEqual(st, 200, b)
        self.assertEqual(b["estado"], "despachando")
        self.assertEqual(self.pey.llamadas, [])
        st, c = self.http("GET", "/api/config")
        self.assertTrue(c["simulador"])
        self.assertIsNone(c["pinSimulador"])  # con PIN_GERENTE definido no se muestra


class TestCobroIdempotente(Base):
    def test_el_efecto_corre_una_vez_aunque_llegue_por_dos_vias(self):
        r = self.pedir()
        c = self.cobro_de(r)
        self.pey.tx[c["transactionId"]] = {"id": c["transactionId"], "status": "PAID", "metadata": {"trackingKey": "RK1"}}
        res = self.en_paralelo([lambda: self.webhook(self.evento(c)), lambda: cobros.consultar_pey(cobros.obtener(c["id"]), True)])
        self.assertTrue(all(x[0] for x in res), res)
        self.assertEqual(len([e for e in estacion.eventos() if e["tipo"] == "pago"]), 1)
        self.assertEqual(self.bomba()["estado"], "despachando")
