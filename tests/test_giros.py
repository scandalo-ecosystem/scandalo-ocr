"""El sentido de lectura de las palabras de una foto (ID-2)."""

import math

import numpy as np
import pytest

from scandalo_ocr.giros import enderezar

LARGA, CORTA = (20, 120), (20, 22)


def caja(medida: tuple[int, int], angulo: float, arranque: int = 0) -> np.ndarray:
    """Las esquinas de una palabra que se lee hacia «angulo», empezando por cualquiera."""
    alto, ancho = medida
    a = math.radians(angulo)
    giro = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
    esquinas = np.array([[0, 0], [ancho, 0], [ancho, alto], [0, alto]], dtype=float) @ giro
    return np.roll(esquinas, -arranque, axis=0) + 500


def primera_esquina(cajas: list[np.ndarray], giros: list[int]) -> list[list[float]]:
    return [np.roll(c, g, axis=0)[0].round().tolist() for c, g in zip(cajas, giros, strict=True)]


@pytest.mark.parametrize("angulo", [0, 7, -12, 90, 180, 270])
@pytest.mark.parametrize("equivocado", [1, 2, 3])
def test_la_palabra_corta_sigue_a_las_largas(angulo: float, equivocado: int) -> None:
    cajas = [caja(LARGA, angulo), caja(LARGA, angulo), caja(CORTA, angulo), caja(CORTA, angulo, 1)]
    medidas = [LARGA, LARGA, CORTA, CORTA]

    giros = enderezar(np.stack(cajas), medidas, [0, 0, equivocado, 0])

    assert giros == [0, 0, 0, 1]
    assert primera_esquina(cajas, giros) == [[500, 500]] * 4


def test_una_larga_cabeza_abajo_sigue_a_la_mayoria() -> None:
    cajas = np.stack([caja(LARGA, 3) for _ in range(3)])
    assert enderezar(cajas, [LARGA] * 3, [0, 2, 0]) == [0, 0, 0]


def test_el_texto_vertical_del_costado_queda_como_se_leyo() -> None:
    cajas = np.stack([caja(LARGA, 0), caja(LARGA, 0), caja(LARGA, 270)])
    assert enderezar(cajas, [LARGA] * 3, [0, 0, 0]) == [0, 0, 0]


def test_sin_palabras_largas_no_cambia_nada() -> None:
    cajas = np.stack([caja(CORTA, 0), caja(CORTA, 0)])
    assert enderezar(cajas, [CORTA] * 2, [2, 1]) == [2, 1]


def test_una_hoja_vacia_no_falla() -> None:
    assert enderezar(np.zeros((0, 4, 2)), [], []) == []
