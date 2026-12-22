"""Aplicación web del servicio OCR.

Solo expone el recurso de estado, que también lo despierta. La lectura corre en un hilo aparte que
consume la cola TAREAS_OCR; sin sus variables, el servicio arranca igual y no toma tareas.
"""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI

from scandalo_ocr.config import Config
from scandalo_ocr.lector import armar

VERSION = version("scandalo-ocr")

log = logging.getLogger("scandalo_ocr")


def leer_cola(config: Config, parar: threading.Event) -> None:
    try:
        lector = armar(config)
    except Exception:
        log.exception("No se pudo preparar la lectura")
        return
    log.info("Leyendo la cola%s", " con la IA simulada" if config.ia_simulada else "")
    lector.correr(parar)


@asynccontextmanager
async def ciclo(_: FastAPI) -> AsyncIterator[None]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx registra cada dirección pedida, con la ruta del archivo.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = Config.leer()
    if faltan := config.faltan():
        log.warning("Sin lectura de comprobantes: faltan %s", ", ".join(faltan))
        yield
        return
    parar = threading.Event()
    hilo = threading.Thread(target=leer_cola, args=(config, parar), name="lector", daemon=True)
    hilo.start()
    yield
    parar.set()
    hilo.join(timeout=25)


app = FastAPI(title="Scandalo OCR", version=VERSION, docs_url=None, redoc_url=None, lifespan=ciclo)


@app.get("/estado")
def estado() -> dict[str, str]:
    """Chequeo de salud para Render: no consulta la base ni carga modelos."""
    return {"servicio": "scandalo-ocr", "version": VERSION, "estado": "ok"}
