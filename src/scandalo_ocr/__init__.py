"""Servicio de procesamiento OCR de Scandalo (lectura de comprobantes y menús)."""


def main() -> None:
    """Arranca el servidor web en el puerto de la variable PORT (Render) o 8000."""
    import os

    import uvicorn

    uvicorn.run("scandalo_ocr.app:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
