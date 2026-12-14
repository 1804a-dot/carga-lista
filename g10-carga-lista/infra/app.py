#!/usr/bin/env python3
"""CDK de Carga Lista (g10-carga-lista): API Gateway HTTP + una Lambda Python 3.13 + DynamoDB (tabla unica)
+ tarea programada {"tarea": "sondear"} cada minuto. La base es pila_base.py (copia sin cambios del nucleo).

No hay modo demo con pagos simulados: sin la API key de pey en SSM la estacion no cobra (lo dice en pantalla).
"""

import json
import os
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_iam as iam

from pila_base import PilaProyecto

PROYECTO = "g10-carga-lista"
PARAMETROS = {
    "PIN_GERENTE_PARAM": f"/{PROYECTO}/pin-gerente",   # PIN del panel del gerente (infra/configurar-carga.sh)
}

app = cdk.App()
pila = PilaProyecto(
    app,
    "G10CargaLista",
    proyecto=PROYECTO,
    codigo=Path(__file__).resolve().parent.parent / "app",
    variables={
        "ESTACION_NOMBRE": "Estación Jacarandas",
        "BOMBAS": "4",
        # Precios de referencia por litro (se cambian aqui o con la variable PRODUCTOS sin tocar codigo).
        "PRODUCTOS": json.dumps([
            {"clave": "magna", "nombre": "Magna", "precio": 24.29, "color": "#1d8f4e"},
            {"clave": "premium", "nombre": "Premium", "precio": 25.79, "color": "#c4402d"},
            {"clave": "diesel", "nombre": "Diésel", "precio": 26.39, "color": "#2b3236"},
        ], ensure_ascii=False),
        # Hackaton: el jurado prueba con montos chicos ($1 en adelante). Una estacion real usaria $50 a $3,000.
        "MONTO_MINIMO": os.environ.get("G10_MONTO_MINIMO", "1"),
        "MONTO_MAXIMO": "3000",
        "MONTOS_RAPIDOS": json.dumps([200, 300, 500, 1000]),
        "PRUEBA_JURADO": os.environ.get("G10_PRUEBA_JURADO", "1"),
        # pey admite un solo webhook por API key. Si la key se comparte, el webhook apunta aqui y lo que no es de la
        # estacion se reenvia intacto a estas URLs (https, separadas por coma). Ver app/reenvio.py.
        "REENVIAR_WEBHOOK": os.environ.get("G10_REENVIAR_WEBHOOK",
                                           "https://0ne4rsfbe1.execute-api.us-east-2.amazonaws.com/webhooks/pey"),  # G11
        **PARAMETROS,
    },
)
pila.funcion.add_to_role_policy(
    iam.PolicyStatement(
        actions=["ssm:GetParameter"],
        resources=[f"arn:aws:ssm:{pila.region}:{pila.account}:parameter{p}" for p in PARAMETROS.values()],
    )
)
cdk.CfnOutput(pila, "ParametroPinGerente", value=PARAMETROS["PIN_GERENTE_PARAM"])
app.synth()
