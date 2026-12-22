"""Arma el texto por renglones a partir de palabras sueltas con su posición.

Los extractores devuelven las palabras por bloques y mezclan las columnas de la tabla de ítems. Para
la IA, cada renglón tiene que llevar juntos la descripción, la cantidad y el precio.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from math import atan2, cos, sin
from statistics import median


@dataclass(frozen=True)
class Palabra:
    """Extremos izquierdo y derecho del centro de la palabra, con «y» hacia abajo."""

    texto: str
    x0: float
    y0: float
    x1: float
    y1: float
    alto: float


def armar(palabras: Iterable[Palabra]) -> str:
    lista = [p for p in palabras if p.texto.strip()]
    if not lista:
        return ""
    lista = _enderezar(lista)
    alto = median(p.alto for p in lista)
    renglones: list[list[Palabra]] = []
    # De izquierda a derecha, cada palabra sigue al renglón cuyo final le queda más cerca en altura:
    # así acompaña la inclinación que deja la perspectiva de la foto.
    for p in sorted(lista, key=lambda p: p.x0):
        cercano = min(
            (r for r in renglones if r[-1].x1 <= p.x0 + alto),
            key=lambda r: abs(r[-1].y1 - p.y0),
            default=None,
        )
        if cercano and abs(cercano[-1].y1 - p.y0) < alto * 0.8:
            cercano.append(p)
        else:
            renglones.append([p])
    renglones.sort(key=lambda r: r[0].y0)
    return "\n".join(_unir(r, alto) for r in renglones)


def _enderezar(palabras: list[Palabra]) -> list[Palabra]:
    """Gira las posiciones según la inclinación más común de las palabras largas."""
    largas = [p for p in palabras if p.x1 - p.x0 > 2 * p.alto]
    if not largas:
        return palabras
    giro = -median(atan2(p.y1 - p.y0, p.x1 - p.x0) for p in largas)
    c, s = cos(giro), sin(giro)
    return [
        Palabra(
            p.texto,
            p.x0 * c - p.y0 * s,
            p.x0 * s + p.y0 * c,
            p.x1 * c - p.y1 * s,
            p.x1 * s + p.y1 * c,
            p.alto,
        )
        for p in palabras
    ]


def _unir(renglon: list[Palabra], alto: float) -> str:
    """Un hueco ancho es un cambio de columna."""
    texto = renglon[0].texto.strip()
    for anterior, p in zip(renglon, renglon[1:], strict=False):
        texto += (" | " if p.x0 - anterior.x1 > alto * 1.5 else " ") + p.texto.strip()
    return texto
