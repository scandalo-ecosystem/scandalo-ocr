"""El monitor: cuentas, envases, formatos y dudas (ID-2, PC-6)."""

from datetime import date
from decimal import Decimal as D

import pytest

from scandalo_ocr.asistente import CartaLeida, ItemLeido, Leido
from scandalo_ocr.controles import controlar, controlar_carta, formato_cuit

HOY = date(2026, 12, 22)
CUIT = "30-71234567-1"


def factura(items, **cambios):
    datos = {
        "tipo": "FACTURA",
        "proveedor": "Molino",
        "cuit": CUIT,
        "numero": "0001-1",
        "fecha": "2026-12-15",
        "total": D(24500),
    }
    return controlar(Leido(items=items, **(datos | cambios)), HOY)


def item(**cambios):
    datos = {
        "descripcion": "HARINA 000 X 25 KG",
        "cantidad": D(1),
        "unidad": "UNIDAD",
        "contenido": D(25),
        "unidad_contenido": "KG",
        "precio_unitario": D(24500),
        "subtotal": D(24500),
    }
    return ItemLeido(**(datos | cambios))


def valores(i):
    return i.cantidad, i.unidad, i.precio_unitario, i.subtotal, i.dudoso


def test_el_envase_pasa_a_kilos():
    c = factura([item()])
    assert valores(c.items[0]) == (D("25.000"), "KG", D("980.00"), D("24500.00"), False)
    assert c.dudas == []


@pytest.mark.parametrize(
    ("cambios", "esperado"),
    [
        # 24 latas de 400 g: 9,6 kg
        (
            {"cantidad": D(24), "contenido": D(400), "unidad_contenido": "G"}
            | {"precio_unitario": D("1290.75"), "subtotal": D(30978)},
            (D("9.600"), "KG", D("3226.88"), D("30978.00"), False),
        ),
        # Suelto, por gramo
        (
            {"cantidad": D(500), "unidad": "G", "contenido": None, "unidad_contenido": None}
            | {"precio_unitario": D("8.40"), "subtotal": D(4200)},
            (D("0.500"), "KG", D("8400.00"), D("4200.00"), False),
        ),
        # Falta el precio: sale del subtotal
        (
            {"cantidad": D(2), "contenido": None, "precio_unitario": None, "subtotal": D(300)},
            (D("2.000"), "UNIDAD", D("150.00"), D("300.00"), False),
        ),
        # Falta el subtotal: sale del precio
        (
            {"cantidad": D(2), "contenido": None, "precio_unitario": D(150), "subtotal": None},
            (D("2.000"), "UNIDAD", D("150.00"), D("300.00"), False),
        ),
    ],
)
def test_unidades_y_precios(cambios, esperado):
    assert valores(factura([item(**cambios)]).items[0]) == esperado


@pytest.mark.parametrize(
    "cambios",
    [
        {"subtotal": D(24900)},
        {"cantidad": None},
        {"cantidad": D(0)},
        {"unidad": None},
        {"descripcion": None},
        {"precio_unitario": None, "subtotal": None},
        # La columna dice kg y la descripción «x 25 kg»: no se sabe qué son
        {"unidad": "KG"},
    ],
)
def test_items_dudosos(cambios):
    assert factura([item(**cambios)]).items[0].dudoso


def test_un_precio_tapado_es_dudoso_si_los_demas_se_leyeron():
    """Un sello sobre el precio: la cantidad mal leída no tiene cuenta que la delate."""
    tapado = item(precio_unitario=None)
    corrido = item(subtotal=None)  # La IA tomó el importe como si fuera el precio.
    assert [i.dudoso for i in factura([item(), tapado]).items] == [False, True]
    assert [i.dudoso for i in factura([item(), corrido]).items] == [False, True]
    # Un comprobante con una sola columna de importes no trae ninguno.
    assert [i.dudoso for i in factura([tapado, tapado]).items] == [False, False]


def test_envase_de_un_kilo_no_es_ambiguo():
    assert not factura([item(unidad="KG", contenido=D(1))]).items[0].dudoso


def test_factura_a_cierra_con_los_impuestos_y_guarda_el_precio_sin_iva():
    c = factura([item()], impuestos=D(5145), total=D(29645))
    assert "total" not in c.dudas
    assert c.items[0].precio_unitario == D("980.00")


def test_factura_b_cierra_aunque_informe_el_iva_contenido():
    assert "total" not in factura([item()], impuestos=D("4252.07")).dudas


@pytest.mark.parametrize(
    ("numero", "dudoso"),
    [("0021-00P06910", True), ("0021-00006916", False), ("MM-002154", False), ("A0001-12", False)],
)
def test_una_letra_entre_los_digitos_del_numero(numero, dudoso):
    assert ("numero" in factura([item()], numero=numero).dudas) == dudoso


def test_total_que_no_cierra():
    assert factura([item()], total=D(30000)).dudas == ["total"]


def test_datos_que_faltan_quedan_como_duda():
    c = controlar(Leido(tipo="FACTURA"), HOY)
    assert c.dudas == ["proveedor", "cuit", "numero", "fecha", "items", "total"]


def test_remito_sin_precios_no_es_dudoso():
    c = factura([item(precio_unitario=None, subtotal=None)], tipo="REMITO", total=None)
    assert c.dudas == []
    assert valores(c.items[0]) == (D("25.000"), "KG", None, None, False)


@pytest.mark.parametrize("fecha", ["2026-12-23", "2025-12-21", "15/12/2026", None])
def test_fecha_dudosa(fecha):
    assert factura([item()], fecha=fecha).dudas == ["fecha"]


def test_textos_largos_se_recortan_y_montos_imposibles_no_se_guardan():
    c = factura(
        [item(descripcion="x" * 300)], proveedor="p" * 200, numero="9" * 40, total=D(10**20)
    )
    assert (len(c.items[0].descripcion), len(c.proveedor), len(c.numero)) == (200, 150, 30)
    assert c.total is None


@pytest.mark.parametrize(
    ("leido", "esperado"),
    [
        ("30712345671", CUIT),
        ("30-71234567-1", CUIT),
        ("30-71234567-2", None),
        ("00-00000000-0", None),
        (None, None),
    ],
)
def test_cuit(leido, esperado):
    assert formato_cuit(leido) == esperado


def test_el_cuit_mal_leido_se_muestra_pero_queda_en_duda():
    c = factura([item()], cuit="30-71234567-2")
    assert (c.cuit, c.cuit_leido, c.dudas) == (None, "30-71234567-2", ["cuit"])


def carta(texto, *platos):
    leida = CartaLeida.model_validate({"secciones": [{"categoria": "OTROS", "platos": platos}]})
    return controlar_carta(leida, texto)


@pytest.mark.parametrize(
    ("texto", "precio", "dudoso"),
    [
        ("Flan $4.500", 4500, False),
        ("Flan 4500", 4500, False),
        ("Flan 4.500,00", 4500, False),
        ("Flan 4500.50", "4500.5", False),
        ("Flan 1.234.500,75", "1234500.75", False),
        ("Flan 4.500", 5400, True),
        ("Flan", 0, True),
        ("Flan", None, True),
    ],
)
def test_el_precio_de_la_carta_tiene_que_estar_en_el_papel(texto, precio, dudoso):
    """PC-6"""
    (p,) = carta(texto, ["Flan", precio])
    assert p.dudoso == dudoso
    assert p.precio == (D(str(precio)) if precio else None)


def test_nombres_de_la_carta():
    platos = carta(
        "Té 100", ["Té", 100], ["  TE ", 100], ["Café\nchico", 100], ["", 100], [None, 1]
    )
    assert [(p.nombre, p.dudoso) for p in platos] == [
        ("Té", True),
        ("TE", True),
        ("Café chico", False),
    ]
    assert len(carta("1", *[[f"Plato {i}", 1] for i in range(250)])) == 200
