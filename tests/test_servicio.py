"""Arranque: configuración, descarga y ciclo del lector."""

import logging
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from scandalo_ocr import app as modulo
from scandalo_ocr import lector
from scandalo_ocr.config import Config
from scandalo_ocr.lector import Almacen, Lector

ENTORNO = {
    "DB_URL": "postgresql://localhost/x",
    "DB_USUARIO": "u",
    "DB_CONTRASENA": "secreto-1",
    "SUPABASE_URL": "https://s.test/",
    "SUPABASE_CLAVE_SECRETA": "secreto-2",
    "DEEPSEEK_API_KEY": "secreto-3",
}


@pytest.fixture
def entorno(monkeypatch):
    for nombre in [*ENTORNO, "ASISTENTE_IA"]:
        monkeypatch.delenv(nombre, raising=False)
    return monkeypatch


def test_config_no_muestra_secretos():
    config = Config.leer(ENTORNO)
    assert config.faltan() == []
    assert config.supabase_url == "https://s.test"
    assert "secreto" not in repr(config)


def test_la_clave_de_la_ia_solo_falta_si_no_es_simulada():
    sin_clave = ENTORNO | {"DEEPSEEK_API_KEY": ""}
    assert Config.leer(sin_clave).faltan() == ["DEEPSEEK_API_KEY"]
    assert Config.leer(sin_clave | {"ASISTENTE_IA": "simulado"}).faltan() == []


def test_sin_variables_responde_estado_y_no_lee(entorno, caplog):
    entorno.setattr(modulo, "armar", lambda _: pytest.fail("no tenía que leer"))
    with caplog.at_level(logging.WARNING), TestClient(modulo.app) as cliente:
        assert cliente.get("/estado").status_code == 200
    assert "faltan DB_URL" in caplog.text


def test_con_variables_lee_la_cola_y_para_al_apagar(entorno):
    for nombre, valor in ENTORNO.items():
        entorno.setenv(nombre, valor)
    corriendo, termino = threading.Event(), threading.Event()

    class Falso:
        def correr(self, parar):
            corriendo.set()
            parar.wait(5)
            termino.set()

    entorno.setattr(modulo, "armar", lambda _: Falso())
    with TestClient(modulo.app) as cliente:
        assert corriendo.wait(5)
        assert cliente.get("/estado").status_code == 200
    assert termino.is_set()


def test_si_no_puede_preparar_la_lectura_lo_registra(entorno, caplog):
    def falla(_):
        raise RuntimeError("sin modelos")

    entorno.setattr(modulo, "armar", falla)
    modulo.leer_cola(Config.leer(ENTORNO), threading.Event())
    assert "No se pudo preparar la lectura" in caplog.text


@pytest.mark.parametrize("ia", ["", "simulado"])
def test_armar_carga_los_modelos_antes_de_leer(monkeypatch, ia):
    cargas = []
    monkeypatch.setattr(lector.ExtractorImagen, "preparar", lambda _: cargas.append(1))
    assert isinstance(lector.armar(Config.leer(ENTORNO | {"ASISTENTE_IA": ia})), Lector)
    assert cargas == [1]


def almacen(respuesta):
    pedidos = []

    def responder(pedido):
        pedidos.append(pedido)
        return respuesta

    cliente = httpx.Client(transport=httpx.MockTransport(responder))
    return Almacen(cliente, "https://s.test", "clave"), pedidos


def test_baja_del_bucket_privado():
    a, pedidos = almacen(httpx.Response(200, content=b"archivo"))
    assert a.bajar("negocio/foto.jpg") == b"archivo"
    assert pedidos[0].url.path == "/storage/v1/object/comprobantes/negocio/foto.jpg"
    assert pedidos[0].headers["apikey"] == "clave"


def test_archivo_que_no_esta_o_es_enorme():
    with pytest.raises(httpx.HTTPStatusError):
        almacen(httpx.Response(404))[0].bajar("x")
    with pytest.raises(ValueError, match="10 MB"):
        almacen(httpx.Response(200, content=b"0" * (lector.ARCHIVO_MAXIMO + 1)))[0].bajar("x")


def test_sigue_probando_si_se_cae_la_base():
    parar = threading.Event()

    class ColaCaida:
        veces = 0
        cerrada = False

        def tomar(self):
            self.veces += 1
            if self.veces == 2:
                parar.set()
            raise ConnectionError

        def cerrar(self):
            self.cerrada = True

    cola = ColaCaida()
    lector_ = Lector(cola, bytes, None, None)
    parar.wait = lambda _: None
    lector_.correr(parar)
    assert (cola.veces, cola.cerrada) == (2, True)


def test_la_fecha_de_hoy_es_la_de_argentina():
    assert lector.hoy_argentina().year >= 2026
