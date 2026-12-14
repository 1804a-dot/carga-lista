# Carga Lista

Prepago de gasolina con CoDi®: la bomba arranca cuando el banco confirma.

Proyecto para el Hackatón pey + CoDi® 2026. Carga Lista no es un producto oficial de pey ni de Banxico; usa la API pública de pey.

## Ligas

- **Demo en AWS:** https://j323mtkfjf.execute-api.us-east-2.amazonaws.com (recorrido guiado para el jurado: https://j323mtkfjf.execute-api.us-east-2.amazonaws.com/demo)
- **Video explicativo (90 s), el mismo archivo en los dos lados:**
  - En el repo: https://github.com/1804a-dot/carga-lista/blob/main/g10-carga-lista/brag-output/brag.mp4
  - En Drive: https://drive.google.com/file/d/1l9livxQE5_DIeR2EERLWigR1kRSriZ2x/view
- **Carpeta de Drive** (video, póster, este README y el texto para compartir): https://drive.google.com/drive/folders/1tKhG0NQGt4DEqntYjbpdOrcBjvChJSBH
- **Repo** (privado): https://github.com/1804a-dot/carga-lista
- **Código, pruebas y documentación completa:** https://github.com/1804a-dot/carga-lista/blob/main/g10-carga-lista/README.md

## Estado de la entrega

- Desplegado en AWS (us-east-2) con Lambda, API Gateway, DynamoDB y SSM.
- Los cobros son reales con la API de pey: `POST /codi/pn` y confirmación consultando a pey cada 2 a 3 segundos (el webhook firmado es opcional).
- Mientras no se guarde la API key de pey en SSM, la demo en la nube está en modo demo: se recorren todas las pantallas y avisan que la estación todavía no puede cobrar. El cobro completo se ve en el video y en el simulador local.
- Para activar los cobros: `bash g10-carga-lista/infra/configurar-carga.sh` en CloudShell (pide la key sin mostrarla y la guarda en SSM). Las reglas del hackatón piden una credencial por proyecto.

## Texto para compartir

Les presento Carga Lista: la bomba arranca cuando el banco confirma. Prepago de gasolina con CoDi® y la API de pey: sin terminal, sin efectivo y sin "ya te transferí, mira la captura".

## Probar en local

```
cd g10-carga-lista
python dev.py --simulador
```

Abre http://127.0.0.1:8310/demo. El simulador imita a pey y al banco, con datos ficticios.

## Desplegar en AWS (CloudShell, us-east-2)

```
python empaquetar.py paquete.zip g10-carga-lista
# En CloudShell: Acciones > Cargar archivo, y luego
mkdir -p ~/proyectos && cd ~/proyectos && unzip -oq ~/paquete.zip && bash desplegar.sh g10-carga-lista
```

La API key de pey nunca va en el repo: se guarda en SSM con `g10-carga-lista/infra/configurar-carga.sh`.

## Créditos del video

- Hecho con brag (versión completa) y HyperFrames; la composición editable está en https://github.com/1804a-dot/carga-lista/tree/main/g10-carga-lista/brag-output/composition
- Música: "Happy Beats / Business Moves" vol. 12, Sascha Ende, ende.app (CC BY 4.0).
- Efectos de sonido: Kenney (CC0).
- Capturas: simulador local del proyecto con datos ficticios.
