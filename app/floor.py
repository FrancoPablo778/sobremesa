"""El plano del local en metros, para saber dónde va cada mesa en la vista 3D.

La `x` se mide desde el muro de las ventanas y la `y` desde la entrada hacia la barra; la terraza
queda del otro lado de la entrada, con `y` negativa. Son las medidas de `modelo3d/modelo.py`.
"""

from typing import NamedTuple

WIDTH = 7.4
FRONT, BACK = -3.7, 8.0


class Spot(NamedTuple):
    x: float
    y: float
    turned: bool


def parse_spot(x: str, y: str, turned: bool) -> Spot | None:
    """Lee lo que escribió la persona. Vacío quiere decir "fuera del plano" y devuelve None."""
    x, y = x.strip().replace(",", "."), y.strip().replace(",", ".")
    if not x and not y:
        return None
    spot = Spot(round(float(x), 2), round(float(y), 2), turned)  # ValueError si no son números.
    # "nan" también es un número para Python; esta comparación lo descarta.
    if not (0 <= spot.x <= WIDTH and FRONT <= spot.y <= BACK):
        raise ValueError("fuera del local")
    return spot
