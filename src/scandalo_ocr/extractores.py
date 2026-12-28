"""Texto de un archivo: pdfminer.six si el PDF lo trae, docTR si es una imagen (ID-2)."""

import io
import logging
from collections.abc import Callable, Iterator
from math import dist
from typing import Any, Protocol

import pypdfium2
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTTextLine
from PIL import Image, ImageOps

from scandalo_ocr.giros import enderezar
from scandalo_ocr.renglones import Palabra, armar

log = logging.getLogger(__name__)

PAGINAS_MAXIMAS = 5
LADO_MAXIMO = 2000
"""Con más píxeles docTR tarda más y no lee mejor (medición del 2026-12-21)."""
LETRAS_POR_PAGINA = 50
"""Menos que esto en un PDF es un sello o un pie: el resto es una imagen."""


class ExtractorTexto(Protocol):
    def extraer(self, archivo: bytes) -> str: ...


class ExtractorPdf:
    """PDF con texto. Devuelve vacío si es un escaneo."""

    def extraer(self, archivo: bytes) -> str:
        paginas = []
        for pagina in extract_pages(io.BytesIO(archivo), maxpages=PAGINAS_MAXIMAS):
            paginas.append(
                armar(
                    Palabra(
                        linea.get_text(),
                        linea.x0,
                        pagina.height - (linea.y0 + linea.y1) / 2,
                        linea.x1,
                        pagina.height - (linea.y0 + linea.y1) / 2,
                        linea.height,
                    )
                    for linea in _lineas(pagina)
                )
            )
        texto = "\n\n".join(paginas)
        letras = sum(c.isalnum() for c in texto)
        return texto if letras >= LETRAS_POR_PAGINA * max(len(paginas), 1) else ""


def _lineas(elemento: Any) -> Iterator[LTTextLine]:
    if isinstance(elemento, LTTextLine):
        yield elemento
    elif not isinstance(elemento, LTChar) and hasattr(elemento, "__iter__"):
        for hijo in elemento:
            yield from _lineas(hijo)


def cargar_doctr() -> Callable[[list[Any]], Any]:
    """Los modelos elegidos en la prueba técnica. Tarda unos segundos y ocupa cerca de 1 GB."""
    import torch
    from doctr.models import ocr_predictor
    from doctr.models._utils import rectify_crops, rectify_loc_preds

    # Con más hilos compiten por la única CPU y tarda el triple.
    torch.set_num_threads(1)
    modelo = ocr_predictor(
        "fast_base", "crnn_mobilenet_v3_small", pretrained=True, assume_straight_pages=False
    )

    def rectificar(recortes: list[Any], cajas: list[Any]) -> tuple[Any, Any, Any]:
        giros = [
            enderezar(c, [p.shape[:2] for p in r], modelo.crop_orientation_predictor(r)[0])
            for r, c in zip(recortes, cajas, strict=True)
        ]
        return (
            [rectify_crops(r, g) for r, g in zip(recortes, giros, strict=True)],
            [rectify_loc_preds(c, g) if g else c for c, g in zip(cajas, giros, strict=True)],
            [(giro, 1.0) for hoja in giros for giro in hoja],
        )

    # docTR no deja configurar este paso; si cambia de nombre, tiene que fallar acá.
    assert callable(modelo._rectify_crops)  # noqa: S101
    modelo._rectify_crops = rectificar

    def leer(paginas: list[Any]) -> Any:
        with torch.inference_mode():
            return modelo(paginas)

    return leer


class ExtractorImagen:
    """Fotos y escaneos. El modelo se carga la primera vez que hace falta."""

    def __init__(self, cargar: Callable[[], Callable[[list[Any]], Any]] = cargar_doctr) -> None:
        self._cargar = cargar
        self._modelo: Callable[[list[Any]], Any] | None = None

    def preparar(self) -> None:
        if self._modelo is None:
            self._modelo = self._cargar()

    def extraer(self, archivo: bytes) -> str:
        import numpy as np

        self.preparar()
        assert self._modelo is not None  # noqa: S101 (lo deja listo «preparar»)
        # De a una página: juntas no entran en 2 GB.
        return "\n\n".join(
            armar(_palabras(self._modelo([np.asarray(imagen)]).pages[0], imagen.size))
            for imagen in _imagenes(archivo)
        )


def _imagenes(archivo: bytes) -> Iterator[Image.Image]:
    if b"%PDF-" not in archivo[:1024]:
        # La foto del celular guarda el giro aparte.
        foto = ImageOps.exif_transpose(Image.open(io.BytesIO(archivo))).convert("RGB")
        foto.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
        yield foto
        return
    documento = pypdfium2.PdfDocument(archivo)
    try:
        for i in range(min(len(documento), PAGINAS_MAXIMAS)):
            pagina = documento[i]
            escala = LADO_MAXIMO / max(pagina.get_size())
            yield pagina.render(scale=escala).to_pil().convert("RGB")
    finally:
        documento.close()


def _palabras(pagina: Any, tamano: tuple[int, int]) -> Iterator[Palabra]:
    ancho, alto = tamano
    for bloque in pagina.blocks:
        for linea in bloque.lines:
            for p in linea.words:
                puntos = [(float(x) * ancho, float(y) * alto) for x, y in p.geometry]
                if len(puntos) == 2:
                    (x0, y0), (x1, y1) = puntos
                    puntos = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                ai, ad, bd, bi = puntos
                yield Palabra(
                    p.value,
                    (ai[0] + bi[0]) / 2,
                    (ai[1] + bi[1]) / 2,
                    (ad[0] + bd[0]) / 2,
                    (ad[1] + bd[1]) / 2,
                    (dist(ai, bi) + dist(ad, bd)) / 2,
                )


class ExtractorAutomatico:
    """Elige la estrategia según el archivo."""

    def __init__(self, pdf: ExtractorTexto, imagen: ExtractorTexto) -> None:
        self._pdf = pdf
        self._imagen = imagen

    def extraer(self, archivo: bytes) -> str:
        if b"%PDF-" in archivo[:1024]:
            texto = self._pdf.extraer(archivo)
            if texto:
                log.info("PDF con texto: pdfminer.six")
                return texto
        log.info("Imagen o PDF escaneado: docTR")
        return self._imagen.extraer(archivo)
