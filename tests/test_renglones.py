from math import cos, radians, sin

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


def test_palabras_vecinas_van_con_un_espacio():
    assert (
        armar([Palabra("Sal", 0, 0, 50, 0, 20), Palabra("fina", 58, 1, 100, 1, 20)]) == "Sal fina"
    )


def test_sin_palabras():
    assert armar([Palabra("  ", 0, 0, 1, 0, 1)]) == ""
