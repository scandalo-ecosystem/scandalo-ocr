from math import cos, radians, sin

import pytest

from scandalo_ocr.renglones import Palabra, armar


def tabla(grados=0.0):
    c, s = cos(radians(grados)), sin(radians(grados))
    palabras = []
    for i, fila in enumerate([("Harina", "4", "74.000"), ("Aceite", "6", "59.103")]):
        for x, texto in zip((0, 400, 700), fila, strict=True):
            y, fin = 100 + i * 40, x + 90
            palabras.append(
                Palabra(texto, x * c - y * s, x * s + y * c, fin * c - y * s, fin * s + y * c, 20)
            )
    # Los extractores entregan columna por columna.
    return sorted(palabras, key=lambda p: p.texto)


def test_junta_las_columnas_de_cada_renglon():
    assert armar(tabla()) == "Harina | 4 | 74.000\nAceite | 6 | 59.103"


def test_endereza_una_foto_inclinada():
    assert armar(tabla(6)) == armar(tabla())
    assert armar(tabla(-6)) == armar(tabla())


@pytest.mark.parametrize("grados", [45, 90, 92, 178, 180, 182, 270, 268])
def test_endereza_una_foto_de_costado_o_al_reves(grados):
    assert armar(tabla(grados)) == armar(tabla())


def test_palabras_vecinas_van_con_un_espacio():
    assert (
        armar([Palabra("Sal", 0, 0, 50, 0, 20), Palabra("fina", 58, 1, 100, 1, 20)]) == "Sal fina"
    )


def test_sin_palabras():
    assert armar([Palabra("  ", 0, 0, 1, 0, 1)]) == ""


def hoja_apenas_inclinada(pendiente, perspectiva=0.0):
    """Como la informa docTR: cada palabra derecha, aunque la hoja no lo esté."""
    filas = [(320, "RESTAURANTE", "DE", "PRUEBA", "FICTICIA")]
    filas += [
        (500 + i * 32, *f)
        for i, f in enumerate(
            [("PAPA", "50"), ("CEBOLLA", "20"), ("TOMATE", "18"), ("LIMON", "16")]
        )
    ]
    palabras = []
    for y, *textos in filas:
        lugares = [300 + 130 * n for n in range(4)] if len(textos) == 4 else [300, 1100]
        for x, texto in zip(lugares, textos, strict=True):
            alto = y + (pendiente + perspectiva * (y - 400) / 1000) * (x + 60)
            palabras.append(Palabra(texto, x, alto, x + 120, alto, 25))
    return palabras


@pytest.mark.parametrize("pendiente", [-0.05, -0.03, -0.015, 0, 0.015, 0.03, 0.05])
@pytest.mark.parametrize("perspectiva", [-0.03, 0, 0.03])
def test_la_cantidad_no_pasa_al_producto_de_abajo(pendiente, perspectiva):
    assert armar(hoja_apenas_inclinada(pendiente, perspectiva)) == (
        "RESTAURANTE DE PRUEBA FICTICIA\nPAPA | 50\nCEBOLLA | 20\nTOMATE | 18\nLIMON | 16"
    )
