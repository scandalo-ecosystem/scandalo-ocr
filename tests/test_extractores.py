"""CP-04.1 y CP-04.2: qué extractor lee cada archivo."""

import io
from types import SimpleNamespace as N

from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from scandalo_ocr.extractores import ExtractorAutomatico, ExtractorImagen, ExtractorPdf

FILAS = [
    ("Descripción", "Cant.", "Subtotal"),
    ("Harina 000 x 25 kg", "4", "74.000,00"),
    ("Aceite de girasol x 5 l", "6", "59.103,00"),
]


def pdf_con_texto(paginas=1):
    salida = io.BytesIO()
    lienzo = Canvas(salida)
    for _ in range(paginas):
        lienzo.drawString(50, 780, "FACTURA A 0003-00012345 DISTRIBUIDORA EJEMPLO")
        for col, x in enumerate((50, 300, 450)):
            for fila, y in zip(FILAS, (700, 680, 660), strict=True):
                lienzo.drawString(x, y, fila[col])
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def imagen(formato="PNG", tamano=(300, 200), **opciones):
    salida = io.BytesIO()
    Image.new("RGB", tamano, "white").save(salida, formato, **opciones)
    return salida.getvalue()


class ModeloFalso:
    """Devuelve lo mismo que docTR y anota el tamaño de cada página."""

    def __init__(self):
        self.tamanos = []
        self.cargas = 0

    def cargar(self):
        self.cargas += 1
        return self

    def __call__(self, paginas):
        self.tamanos.append([p.shape[:2] for p in paginas])
        palabras = [
            N(value="REMITO", geometry=((0.1, 0.1), (0.4, 0.2))),
            N(value="123", geometry=((0.6, 0.1), (0.8, 0.1), (0.8, 0.2), (0.6, 0.2))),
        ]
        return N(pages=[N(blocks=[N(lines=[N(words=palabras)])])])


def automatico():
    modelo = ModeloFalso()
    return ExtractorAutomatico(ExtractorPdf(), ExtractorImagen(modelo.cargar)), modelo


def test_pdf_con_texto_se_lee_con_pdfminer_y_por_renglones():
    extractor, modelo = automatico()

    texto = extractor.extraer(pdf_con_texto())

    assert "Harina 000 x 25 kg | 4 | 74.000,00" in texto.splitlines()
    assert modelo.cargas == 0


def test_imagen_se_lee_con_doctr():
    extractor, modelo = automatico()

    assert extractor.extraer(imagen()).startswith("REMITO")
    assert modelo.tamanos == [[(200, 300)]]


def test_pdf_escaneado_se_lee_con_doctr_de_a_una_pagina():
    extractor, modelo = automatico()

    texto = extractor.extraer(imagen("PDF"))

    assert "REMITO" in texto
    assert len(modelo.tamanos) == 1
    assert max(modelo.tamanos[0][0]) == 2000


def test_la_foto_se_endereza_y_se_achica():
    extractor, modelo = automatico()
    exif = Image.Exif()
    exif[0x0112] = 6  # girada 90 grados

    extractor.extraer(imagen("JPEG", (4000, 3000), exif=exif))

    assert modelo.tamanos == [[(2000, 1500)]]


def test_el_modelo_se_carga_una_sola_vez():
    extractor, modelo = automatico()
    extractor.extraer(imagen())
    extractor.extraer(imagen())
    assert modelo.cargas == 1


def test_lee_hasta_cinco_paginas():
    assert ExtractorPdf().extraer(pdf_con_texto(7)).count("FACTURA") == 5
