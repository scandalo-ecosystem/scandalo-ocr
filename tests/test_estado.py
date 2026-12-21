"""Recurso de estado que consulta Render antes de dirigir tráfico (Arquitectura 4.2)."""

from fastapi.testclient import TestClient

from scandalo_ocr.app import app


def test_estado_devuelve_servicio_version_y_estado():
    cliente = TestClient(app)

    respuesta = cliente.get("/estado")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["servicio"] == "scandalo-ocr"
    assert cuerpo["estado"] == "ok"
    assert cuerpo["version"]
