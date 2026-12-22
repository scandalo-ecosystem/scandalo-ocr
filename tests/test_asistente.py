"""Pedido a la IA y respuestas que no sirven (CP-04.4, RNF-06)."""

import json
from decimal import Decimal

import httpx
import pytest

from scandalo_ocr.asistente import TEXTO_MAXIMO, DeepSeekAdapter, IaNoDisponible
from scandalo_ocr.simulado import AsistenteSimulado


def adaptador(responder):
    cliente = httpx.Client(transport=httpx.MockTransport(responder))
    return DeepSeekAdapter(cliente, "https://ia.test", "modelo", "clave-de-prueba")


def contesta(contenido):
    return lambda _: httpx.Response(200, json={"choices": [{"message": {"content": contenido}}]})


def test_manda_solo_las_instrucciones_y_el_texto():
    pedidos = []

    def responder(pedido):
        pedidos.append(pedido)
        return contesta('{"tipo": "OTRO"}')(pedido)

    adaptador(responder).leer_comprobante("MENÚ DEL DÍA " + "x" * TEXTO_MAXIMO)

    cuerpo = json.loads(pedidos[0].content)
    assert str(pedidos[0].url) == "https://ia.test/chat/completions"
    assert [m["role"] for m in cuerpo["messages"]] == ["system", "user"]
    assert cuerpo["messages"][1]["content"].startswith("MENÚ DEL DÍA")
    assert len(cuerpo["messages"][1]["content"]) == TEXTO_MAXIMO
    assert all(isinstance(m["content"], str) for m in cuerpo["messages"])
    assert "clave-de-prueba" not in pedidos[0].content.decode()


def test_lee_los_importes_sin_perder_decimales():
    leido = adaptador(
        contesta('{"tipo":"FACTURA","total":0.1,"cuit":"","items":[{"cantidad":"12.500"}]}')
    ).leer_comprobante("x")
    assert leido.total == Decimal("0.1")
    assert leido.items[0].cantidad == Decimal("12.500")
    assert leido.cuit is None


@pytest.mark.parametrize(
    "contenido",
    [
        "no es json",
        "[]",
        '{"tipo": "PEDIDO"}',
        '{"tipo": "FACTURA", "items": [{"unidad": "CAJA"}]}',
        '{"tipo": "FACTURA", "total": "mil"}',
        None,
    ],
)
def test_respuesta_inservible(contenido):
    with pytest.raises(IaNoDisponible):
        adaptador(contesta(contenido)).leer_comprobante("x")


def test_el_error_no_lleva_los_datos_leidos():
    with pytest.raises(IaNoDisponible) as e:
        adaptador(contesta('{"tipo":"FACTURA","total":"DATO"}')).leer_comprobante("x")
    assert "DATO" not in str(e.value)


@pytest.mark.parametrize("codigo", [401, 402, 429, 503])
def test_la_ia_rechaza_el_pedido(codigo):
    with pytest.raises(IaNoDisponible, match=str(codigo)):
        adaptador(lambda _: httpx.Response(codigo)).leer_comprobante("x")


def test_la_ia_no_contesta():
    def responder(pedido):
        raise httpx.ConnectTimeout("tarde", request=pedido)

    with pytest.raises(IaNoDisponible):
        adaptador(responder).leer_comprobante("x")


@pytest.mark.parametrize(
    ("texto", "tipo", "items"),
    [
        ("FACTURA A N.º 0003-00012345", "FACTURA", 6),
        ("REMITO 0003-00004567", "REMITO", 6),
        ("Factura de otro", "FACTURA", 0),
        ("remito de otro", "REMITO", 0),
        ("Milanesa con papas $ 9.000", "OTRO", 0),
    ],
)
def test_asistente_simulado(texto, tipo, items):
    leido = AsistenteSimulado().leer_comprobante(texto)
    assert (leido.tipo, len(leido.items)) == (tipo, items)
