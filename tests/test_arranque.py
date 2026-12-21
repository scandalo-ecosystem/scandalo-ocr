"""Arranque del servidor con el puerto que asigna Render."""

import uvicorn

import scandalo_ocr


def test_main_usa_el_puerto_de_la_variable_port(monkeypatch):
    llamadas = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: llamadas.append(kwargs))
    monkeypatch.setenv("PORT", "9123")

    scandalo_ocr.main()

    assert llamadas == [{"host": "0.0.0.0", "port": 9123}]


def test_main_usa_8000_si_no_hay_port(monkeypatch):
    llamadas = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: llamadas.append(kwargs))
    monkeypatch.delenv("PORT", raising=False)

    scandalo_ocr.main()

    assert llamadas[0]["port"] == 8000
