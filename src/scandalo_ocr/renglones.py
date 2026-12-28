"""Arma el texto por renglones a partir de palabras sueltas con su posición.

Los extractores devuelven las palabras por bloques y mezclan las columnas de la tabla de ítems. Para
la IA, cada renglón tiene que llevar juntos la descripción, la cantidad y el precio.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from math import atan2, cos, hypot, remainder, sin, tau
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
    lista = _nivelar(lista, alto)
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
    """Gira las posiciones según hacia dónde se lee, aunque la foto esté de costado o al revés."""
    largas = [p for p in palabras if hypot(p.x1 - p.x0, p.y1 - p.y0) > 2 * p.alto]
    if not largas:
        return palabras
    # Cada palabra contra el sentido general: cerca de 180° los ángulos saltan de signo.
    general = atan2(sum(p.y1 - p.y0 for p in largas), sum(p.x1 - p.x0 for p in largas))
    giro = -general - median(
        remainder(atan2(p.y1 - p.y0, p.x1 - p.x0) - general, tau) for p in largas
    )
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


def _nivelar(palabras: list[Palabra], alto: float) -> list[Palabra]:
    """Corrige la inclinación chica que queda, que alcanza para mezclar renglones.

    docTR informa derechas casi todas las palabras de una hoja inclinada 1 o 2 grados. A lo ancho
    de la hoja eso es un renglón entero: la cantidad de un producto iría al siguiente. Acá la
    inclinación sale de cómo suben o bajan las palabras seguidas de una misma frase.
    """
    tramos = [
        (t[-1].x1 - t[0].x0, (_medio(t[-1]) - _medio(t[0])) / (_centro(t[-1]) - _centro(t[0])))
        for t in _frases(palabras, alto)
        if len(t) > 1 and t[-1].x1 - t[0].x0 > 5 * alto
    ]
    if not tramos:
        return palabras
    pendiente = _mediana_pesada(tramos)
    return [
        Palabra(p.texto, p.x0, p.y0 - pendiente * p.x0, p.x1, p.y1 - pendiente * p.x1, p.alto)
        for p in palabras
    ]


def _frases(palabras: list[Palabra], alto: float) -> list[list[Palabra]]:
    """Palabras pegadas una a la otra: no hay duda de que son del mismo renglón."""
    frases: list[list[Palabra]] = []
    for p in sorted(palabras, key=lambda p: p.x0):
        for f in frases:
            hueco = p.x0 - f[-1].x1
            if -alto / 2 < hueco < alto and abs(_medio(p) - _medio(f[-1])) < alto * 0.4:
                f.append(p)
                break
        else:
            frases.append([p])
    return frases


def _medio(p: Palabra) -> float:
    return (p.y0 + p.y1) / 2


def _centro(p: Palabra) -> float:
    return (p.x0 + p.x1) / 2


def _mediana_pesada(pares: list[tuple[float, float]]) -> float:
    """La pendiente del medio, donde una frase larga cuenta más que una corta."""
    pares = sorted(pares, key=lambda par: par[1])
    mitad, suma = sum(peso for peso, _ in pares) / 2, 0.0
    for peso, valor in pares:
        suma += peso
        if suma >= mitad:
            return valor
    return pares[-1][1]


def _unir(renglon: list[Palabra], alto: float) -> str:
    """Un hueco ancho es un cambio de columna."""
    texto = renglon[0].texto.strip()
    for anterior, p in zip(renglon, renglon[1:], strict=False):
        texto += (" | " if p.x0 - anterior.x1 > alto * 1.5 else " ") + p.texto.strip()
    return texto
