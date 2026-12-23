"""Textos del aviso de lectura (AN-1)."""

from decimal import Decimal as D

import pytest

from scandalo_ocr.avisos import aviso_de_lectura
from scandalo_ocr.controles import Comprobante, Item


def comprobante(tipo="FACTURA", total=D(10), numero="MM-002154", proveedor="Mayorista", dudosos=()):
    items = [Item("x", None, None, None, None, d) for d in dudosos]
    return Comprobante(tipo, proveedor, None, None, numero, None, total, None, items)


@pytest.mark.parametrize(
    ("c", "severidad", "titulo", "mensaje"),
    [
        (
            comprobante(dudosos=(False, True, False, False)),
            "INFO",
            "Factura MM-002154 lista para revisar",
            "Mayorista. 4 ítems leídos, 1 dudoso.",
        ),
        (
            comprobante(total=None, dudosos=(True,)),
            "WARNING",
            "Factura MM-002154 lista para revisar",
            "Mayorista. No se pudo leer el total: revisala antes de confirmar.",
        ),
        (
            comprobante("REMITO", None, None, None, (True, True)),
            "INFO",
            "Remito listo para revisar",
            "2 ítems leídos, 2 dudosos.",
        ),
        (
            comprobante(numero=None, proveedor="Carnes S.A."),
            "INFO",
            "Factura lista para revisar",
            "Carnes S.A. No se leyó ningún ítem.",
        ),
    ],
)
def test_aviso_de_lectura(c, severidad, titulo, mensaje):
    a = aviso_de_lectura(c)
    assert (a.severidad, a.titulo, a.mensaje) == (severidad, titulo, mensaje)


def test_el_titulo_entra_en_la_columna():
    assert len(aviso_de_lectura(comprobante(numero="9" * 200)).titulo) == 120
