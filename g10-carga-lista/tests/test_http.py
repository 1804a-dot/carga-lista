"""Validaciones de entrada, panel del gerente (PIN), controlador de la bomba y saldo a favor."""

from helpers import TEL, Base, estacion


class TestValidaciones(Base):
    def test_bomba_inexistente(self):
        for n in ("0", "5", "x", "1.5", "-1", "99999999999999999999"):
            st, r = self.http("GET", f"/api/bomba/{n}")
            self.assertEqual(st, 404, (n, r))

    def test_montos(self):
        for monto in (0, -5, 0.5, 3000.01, "abc", True, None, [], {"a": 1}, "nan", "inf", 1e309):
            st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": monto, "telefono": TEL})
            self.assertEqual(st, 400, (monto, r))
        self.assertEqual(self.pey.llamadas, [])
        self.assertEqual(self.bomba()["estado"], "libre")

    def test_monto_como_texto(self):
        r = self.pedir(monto="$1,000")
        self.assertEqual(r["despacho"]["monto"], 1000.0)

    def test_producto(self):
        for p in ("gas", "", None, 5, ["magna"]):
            st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": p, "monto": 200, "telefono": TEL})
            self.assertEqual(st, 400, (p, r))

    def test_celulares(self):
        for tel in ("55000000", "155 0000 00041", "5500000000123", "abc", "", None, "５５００００００01"):
            st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": tel})
            self.assertEqual(st, 400, (tel, r))
        self.assertEqual(self.pey.llamadas, [])
        r = self.pedir(telefono="+52 55 0000 0004")
        self.assertEqual(r["despacho"]["tel4"], "0004")

    def test_metodo(self):
        st, r = self.http("POST", "/api/bomba/1/pedido", {"producto": "magna", "monto": 200, "telefono": TEL, "metodo": "link"})
        self.assertEqual(st, 400)

    def test_cuerpo_raro(self):
        st, _ = self.http("POST", "/api/bomba/1/pedido", "no es json")
        self.assertEqual(st, 400)
        st, _ = self.http("POST", "/api/bomba/1/pedido", [1, 2])
        self.assertEqual(st, 400)
        st, _ = self.http("POST", "/api/bomba/1/pedido", {"producto": {"x": 1}, "monto": 200, "telefono": TEL})
        self.assertEqual(st, 400)

    def test_freno_por_celular(self):
        for i in range(3):
            self.pedir(n=i + 1)
            r = self.estacion_cancelar(i + 1)
        st, r = self.http("POST", "/api/bomba/4/pedido", {"producto": "magna", "monto": 200, "telefono": TEL})
        self.assertEqual(st, 429)
        self.assertIn("celular", r["error"])

    def estacion_cancelar(self, n):
        b = estacion.vista_bomba(n)
        return estacion.cancelar(n, b["despacho"]["id"], "despachador")

    def test_pedido_id_raro(self):
        for pid in ("x" * 300, "..%2F..", "%00"):
            st, _ = self.http("GET", f"/api/bomba/1/pedido/{pid}?llave=x")
            self.assertEqual(st, 404)


class TestPanel(Base):
    def test_panel_exige_sesion(self):
        st, _ = self.http("GET", "/api/panel")
        self.assertEqual(st, 401)
        st, _ = self.http("GET", "/api/panel", headers={"authorization": "Bearer 99999999999.abc"})
        self.assertEqual(st, 401)

    def test_pin_con_candado(self):
        for i in range(7):
            st, r = self.http("POST", "/api/panel/login", {"pin": "0000"})
            self.assertEqual(st, 401)
        self.assertIn("Te queda 1 intento.", r["error"])
        st, r = self.http("POST", "/api/panel/login", {"pin": "0000"})
        self.assertEqual(st, 429)
        self.assertIn("10 min", r["error"])
        st, r = self.http("POST", "/api/panel/login", {"pin": "4826"})
        self.assertEqual(st, 429)
        self.reloj.avanzar(601)
        self.login()

    def test_pin_tipos_raros(self):
        for pin in (None, True, [], {"a": 1}, 4826.0):
            st, _ = self.http("POST", "/api/panel/login", {"pin": pin})
            self.assertEqual(st, 401, pin)

    def test_resumen_del_dia(self):
        h = self.login()
        r1 = self.pedir(n=1, monto=500)
        self.reloj.avanzar(8)
        self.pagar(r1)
        r2 = self.pedir(n=2, monto=300, producto="diesel", metodo="qr", telefono=None)
        self.reloj.avanzar(4)
        self.pagar(r2, txid="01QRX")
        self.pedir(n=3, monto=200, telefono="5500000009")
        st, p = self.http("GET", "/api/panel", headers=h)
        self.assertEqual(st, 200, p)
        self.assertEqual(p["ventas"], 800.0)
        self.assertEqual(p["pagos"], 2)
        self.assertEqual(p["push"], 1)
        self.assertEqual(p["qr"], 1)
        self.assertEqual(p["tiempoPromedio"], 6)
        self.assertEqual(p["porProducto"]["diesel"]["monto"], 300.0)
        self.assertEqual(len(p["bombasVivo"]), 4)
        self.assertTrue(p["webhookUltimo"])
        self.assertTrue(p["webhookConfigurado"])

    def test_despachador_cobra_desde_el_panel(self):
        h = self.login()
        st, r = self.http("POST", "/api/panel/bomba/2/pedido", {"producto": "premium", "monto": 400, "telefono": TEL}, h)
        self.assertEqual(st, 201, r)
        self.assertEqual(estacion.despacho(r["pedido"])["origen"], "despachador")
        st, x = self.http("POST", "/api/panel/bomba/2/cancelar", {"despacho": r["pedido"]}, h)
        self.assertEqual(st, 200, x)
        self.assertEqual(x["estado"], "libre")

    def test_tanque_lleno_deja_saldo_a_favor(self):
        h = self.login()
        r = self.pedir(monto=500)
        self.pagar(r)
        d = self.estado(r)
        self.reloj.avanzar((d["finEstimado"] - d["liberadoEn"]) / 2)
        st, b = self.http("POST", "/api/panel/bomba/1/detener", {"despacho": r["pedido"]}, h)
        self.assertEqual(st, 200, b)
        self.assertEqual(b["estado"], "libre")
        (a,) = self.alertas("saldo_favor")
        self.assertGreater(a["monto"], 200)
        self.assertLess(a["monto"], 300)
        st, _ = self.http("POST", "/api/panel/bomba/1/detener", {"despacho": r["pedido"]}, h)
        self.assertEqual(st, 409)


class TestControlador(Base):
    def test_controlador_con_llave(self):
        h = self.login()
        st, k = self.http("GET", "/api/panel/controlador/1", headers=h)
        self.assertEqual(st, 200)
        st, _ = self.http("GET", "/api/controlador/1")
        self.assertEqual(st, 401)
        st, _ = self.http("GET", "/api/controlador/1", headers={"x-controlador": "llave-falsa"})
        self.assertEqual(st, 401)
        st, _ = self.http("GET", "/api/controlador/2", headers={"x-controlador": k["llave"]})
        self.assertEqual(st, 401)
        hc = {"x-controlador": k["llave"]}
        st, c = self.http("GET", "/api/controlador/1", headers=hc)
        self.assertEqual((st, c["autorizado"]), (200, False))
        r = self.pedir(monto=200)
        st, c = self.http("GET", "/api/controlador/1", headers=hc)
        self.assertFalse(c["autorizado"])  # sin pago no hay litros
        self.pagar(r)
        st, c = self.http("GET", "/api/controlador/1", headers=hc)
        self.assertTrue(c["autorizado"])
        self.assertEqual(c["litros"], round(200 / 24.29, 2))
        st, b = self.http("POST", "/api/controlador/1/fin", {"despacho": r["pedido"], "litros": c["litros"]}, hc)
        self.assertEqual(st, 200, b)
        self.assertEqual(self.alertas("saldo_favor"), [])
        st, c = self.http("GET", "/api/controlador/1", headers=hc)
        self.assertFalse(c["autorizado"])

    def test_litros_raros(self):
        h = self.login()
        r = self.pedir(monto=200)
        self.pagar(r)
        for litros in (-1, "x", True, float("nan")):
            st, _ = self.http("POST", "/api/controlador/1/fin", {"despacho": r["pedido"], "litros": litros}, h)
            self.assertEqual(st, 400, litros)
        st, b = self.http("POST", "/api/controlador/1/fin", {"despacho": r["pedido"], "litros": 999}, h)
        self.assertEqual(st, 200)  # se recorta a lo pagado
        self.assertEqual(self.alertas("saldo_favor"), [])


class TestCalcomaniaYConfig(Base):
    def test_calcomania(self):
        st, r = self.http("GET", "/api/calcomania/3")
        self.assertEqual(st, 200)
        self.assertTrue(r["url"].endswith("/b/3"))

    def test_config(self):
        st, c = self.http("GET", "/api/config")
        self.assertEqual(st, 200)
        self.assertTrue(c["peyConfigurado"])
        self.assertEqual(c["bombas"], 4)
        self.assertEqual([p["clave"] for p in c["productos"]], ["magna", "premium", "diesel"])

    def test_paginas(self):
        for ruta in ("/", "/b/1", "/bomba/2", "/panel", "/demo", "/calcomania/1"):
            st, html = self.http("GET", ruta)
            self.assertEqual(st, 200, ruta)
            self.assertIn("<html", html)

    def test_tarea_sondear(self):
        r = self.pedir()
        c = self.cobro_de(r)
        self.pey.tx[c["transactionId"]] = {"id": c["transactionId"], "status": "PAID", "metadata": {"trackingKey": "RKS"}}
        out = handler_tarea()
        self.assertEqual(out["ok"], True)
        self.assertEqual(self.bomba()["estado"], "despachando")


def handler_tarea():
    import handler
    return handler.handler({"tarea": "sondear"})
