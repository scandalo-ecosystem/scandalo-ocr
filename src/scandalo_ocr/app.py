"""Aplicación web del servicio OCR.

Por ahora solo expone el recurso de estado. La cola de TAREAS_OCR, docTR y pdfminer.six
llegan en la iteración 3 (Ingesta de documentos).
"""

from importlib.metadata import version

from fastapi import FastAPI

VERSION = version("scandalo-ocr")

app = FastAPI(title="Scandalo OCR", version=VERSION, docs_url=None, redoc_url=None)


@app.get("/estado")
def estado() -> dict[str, str]:
    """Chequeo de salud para Render: no consulta la base ni carga modelos."""
    return {"servicio": "scandalo-ocr", "version": VERSION, "estado": "ok"}
