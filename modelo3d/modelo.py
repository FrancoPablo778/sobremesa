"""Genera `app/static/cafeteria/local.glb`: el local vacío y un modelo de mesa por cada tamaño.

Las mesas no vienen acomodadas: su lugar está en la base de datos y la página las coloca.
Usa las piezas de Aforo, el add-on de Blender. Para regenerarlo, con Aforo descomprimido:

    uv run --no-project --python 3.13 --with bpy python modelo3d/modelo.py RUTA/aforo-codigo
"""

import math
import random
import sys
from pathlib import Path

import bpy

sys.path.insert(0, sys.argv[1])
from aforo import distribucion, mallas, materiales  # noqa: E402

SALIDA = Path(__file__).parents[1] / "app/static/cafeteria/local.glb"
# Estas medidas se repiten en `app/floor.py` y en `escena.js`.
ANCHO, FONDO, ALTO, PUERTA, BARRA = 7.4, 8.0, 3.0, 3.7, 4.0
MAX_LUGARES = 12

bpy.ops.wm.read_factory_settings(use_empty=True)
materiales.FIJOS["deck"] = ("#D8A06C", 0.75, 0.0)
materiales.FIJOS["junta"] = ("#8F5F3B", 0.9, 0.0)
materiales.aplicar_estilo("MENTA")


def poner(nombre, malla, lugar=(0, 0, 0), giro=0.0, padre=None):
    objeto = bpy.data.objects.new(nombre, malla)
    objeto.location, objeto.rotation_euler, objeto.parent = lugar, (0, 0, giro), padre
    bpy.context.scene.collection.objects.link(objeto)
    return objeto


def pieza(nombre, construir):
    t = mallas.Taller()
    construir(t)
    return t.terminar(nombre)


# --- Mesas: las sillas y las tazas comparten malla, así el archivo pesa poco ---------------


def floreros(t, lugares):
    azar = random.Random(4)
    for x in lugares:
        with t.en(x, 0, mallas.ALTO_MESA):
            t.torno([(0.025, 0), (0.035, 0.03), (0.018, 0.08), (0.022, 0.095)], "detalle", 16)
            for k in range(5):
                with t.en(0, 0, 0.085):
                    t.hoja(k * 1.26 + azar.random(), 0.06, 0.09, 0.03, pasos=4)


def redonda(t):
    alto = mallas.ALTO_MESA - 0.035
    canto = [(0.33, 0), (0.345, 0.008), (0.35, 0.02), (0.345, 0.032), (0.33, 0.035)]
    t.torno(canto, "cubierta", lados=48, z=alto)
    pie = [(0.22, 0), (0.22, 0.015), (0.05, 0.05), (0.03, 0.09), (0.03, 0.68), (0.12, 0.705)]
    t.torno(pie, "base", lados=28)
    floreros(t, [0])


def larga(t, largo):
    t.caja((0, 0, mallas.ALTO_MESA - 0.0175), (largo, 0.72, 0.035), "cubierta", bisel=0.008)
    for x in (-1, 1):
        for y in (-1, 1):
            arriba = (x * (largo / 2 - 0.15), y * 0.24, 0.71)
            t.barrote((x * (largo / 2 - 0.08), y * 0.30, 0), arriba, 0.021, "base")
    floreros(t, [0] if largo < 1.8 else [-largo / 4, largo / 4])


def banco(t):
    for k in range(4):
        a, b = math.pi / 4 + k * math.pi / 2, math.pi / 4 + (k + 1) * math.pi / 2
        ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
        t.barrote((0.21 * ca, 0.21 * sa, 0), (0.13 * ca, 0.13 * sa, 0.72), 0.014, "patas")
        t.barrote((0.18 * ca, 0.18 * sa, 0.25), (0.18 * cb, 0.18 * sb, 0.25), 0.009, "patas", 8)
    asiento = [(0.15, 0.705), (0.185, 0.715), (0.19, 0.735), (0.18, 0.75), (0.12, 0.755)]
    t.torno(asiento, "silla", 28)


silla = pieza("silla", mallas._silla)
taza = pieza("taza", lambda t: mallas._taza(t, 0, 0, 0))


def modelo_de_mesa(lugares):
    padre = poner(f"mesa{lugares}", None)
    if lugares == 1:
        poner("banco", pieza("banco", banco), padre=padre)
        return
    por_lado = math.ceil(lugares / 2)
    # Mismas medidas que `medidas()` en escena.js.
    largo = 1.2 if por_lado == 2 else por_lado * 0.62
    cubierta = redonda if lugares == 2 else lambda t: larga(t, largo)
    poner("cubierta", pieza(f"cubierta{lugares}", cubierta), padre=padre)
    azar = random.Random(lugares)
    for k in range(lugares):
        lado, puesto = (-1, 1)[k % 2], k // 2
        cuantas = lugares // 2 if lado == 1 else por_lado
        x = (puesto - (cuantas - 1) / 2) * 0.61
        giro = (0 if lado < 0 else math.pi) + azar.uniform(-0.14, 0.14)
        poner("silla", silla, (x, lado * (0.50 + azar.uniform(-0.05, 0.05)), 0), giro, padre)
        if azar.random() < 0.75:
            poner("taza", taza, (x, lado * 0.2, mallas.ALTO_MESA), padre=padre)


# --- El local ------------------------------------------------------------------------------


def barra_ventana():
    t = mallas.Taller()
    t.caja((0.21, 2.5, 1.025), (0.40, 4.7, 0.05), "cubierta", 0.01)
    for y in (0.4, 1.75, 3.25, 4.6):
        t.caja((0.17, y, 0.92), (0.30, 0.04, 0.16), "base")
    return t.terminar("barra ventana")


def terraza():
    t = mallas.Taller()
    x0, x1, y0, y1 = -0.14, ANCHO + 0.14, -3.7, -0.15
    t.caja(((x0 + x1) / 2, (y0 + y1) / 2, -0.09), (x1 - x0, y1 - y0, 0.10), "junta")
    n = 24
    paso = (y1 - y0) / n
    for k in range(n):
        t.caja(((x0 + x1) / 2, y0 + paso * (k + 0.5), -0.03), (x1 - x0, paso - 0.014, 0.03), "deck")
    t.caja((PUERTA, -0.55, -0.005), (0.95, 0.6, 0.02), "friso", 0.004)
    azar = random.Random(8)

    def jardinera(cx, cy, largo, vertical):
        with t.en(cx, cy, -0.015, math.pi / 2 if vertical else 0):
            t.caja((0, 0, 0.17), (largo, 0.30, 0.34), "base", 0.012)
            t.caja((0, 0, 0.335), (largo - 0.06, 0.24, 0.02), "cafe")
            for _ in range(int(largo * 26)):
                with t.en(
                    azar.uniform(-0.5, 0.5) * (largo - 0.12), azar.uniform(-0.08, 0.08), 0.33
                ):
                    t.hoja(
                        azar.uniform(0, 6.28),
                        azar.uniform(0.08, 0.20),
                        azar.uniform(0.14, 0.34),
                        0.07,
                        pasos=3,
                    )

    jardinera(1.45, y0 + 0.17, 3.1, False)
    jardinera(5.95, y0 + 0.17, 3.1, False)
    # Postes y guirnalda de focos.
    postes = [
        (x0 + 0.1, y0 + 0.42),
        (x1 - 0.1, y0 + 0.42),
        (x0 + 0.1, y1 - 0.12),
        (x1 - 0.1, y1 - 0.12),
    ]
    for x, y in postes:
        t.barrote((x, y, 0), (x, y, 2.5), 0.022, "base")
    for a, b in ((0, 1), (0, 2), (1, 3)):
        (ax, ay), (bx, by) = postes[a], postes[b]
        largo = math.hypot(bx - ax, by - ay)
        m = round(largo / 0.42)

        def punto(u, a=(ax, ay), b=(bx, by), largo=largo):
            x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
            return (x, y, 2.48 - 0.2 * largo * u * (1 - u))  # La guirnalda cuelga al centro.

        for k in range(m):
            t.barrote(punto(k / m), punto((k + 1) / m), 0.006, "negro", 5)
            if k:
                x, y, z = punto(k / m)
                t.torno(
                    [(0.012, -0.10), (0.034, -0.075), (0.034, -0.05), (0.012, -0.02)],
                    "foco",
                    10,
                    x,
                    y,
                    z,
                )
    return t.terminar("terraza")


fin = FONDO - distribucion.FONDO_BARRA
poner("Piso", mallas.piso(ANCHO, FONDO))
poner("Muros", mallas.muros(ANCHO, FONDO, ALTO, PUERTA, distribucion.ANCHO_PUERTA, fin))
poner("Mostrador", mallas.barra(BARRA, ALTO), (0, FONDO, 0))
poner("Ventana", barra_ventana())
poner("Terraza", terraza())
planta = mallas.planta()
for k, (x, y) in enumerate(((PUERTA - 0.78, -0.5), (PUERTA + 0.78, -0.5), (4.55, 7.6))):
    poner("Planta", planta, (x, y, 0), k)
lampara = mallas.lampara(1.05)
for k in range(3):
    poner("Lampara", lampara, (BARRA * (k + 0.5) / 3, fin + 0.36, 1.95))
for lugares in range(1, MAX_LUGARES + 1):
    modelo_de_mesa(lugares)

SALIDA.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(
    filepath=str(SALIDA), export_format="GLB", export_texcoords=False, export_yup=True
)
print(f"{SALIDA}: {SALIDA.stat().st_size / 1e6:.2f} MB")
