"""Genera una factura A y un remito FICTICIOS, limpios y con efecto de foto de celular.

Todos los datos son inventados (CUIT no válidos, razones sociales de ejemplo).
Uso: python generar_muestras.py <carpeta_salida>
"""

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

FUENTES = "C:/Windows/Fonts/"
ANCHO, ALTO = 1654, 2339  # A4 a 200 ppp


def fuente(tam, negrita=False):
    try:
        return ImageFont.truetype(FUENTES + ("arialbd.ttf" if negrita else "arial.ttf"), tam)
    except OSError:
        return ImageFont.load_default(tam)


ITEMS = [
    ("Harina 000 x 25 kg", "4", "kg", 18500.00),
    ("Aceite de girasol x 5 l", "6", "u", 9850.50),
    ("Queso muzzarella", "12,500", "kg", 7420.00),
    ("Tomate perita en lata x 400 g", "24", "u", 1290.75),
    ("Levadura fresca x 500 g", "10", "u", 2150.00),
    ("Sal fina x 1 kg", "5", "u", 780.00),
]


def num(x):
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def cabecera(d, tipo, letra, numero):
    d.rectangle([60, 60, ANCHO - 60, 420], outline="black", width=3)
    d.line([ANCHO // 2, 60, ANCHO // 2, 420], fill="black", width=3)
    d.rectangle([ANCHO // 2 - 60, 60, ANCHO // 2 + 60, 170], fill="white", outline="black", width=3)
    d.text((ANCHO // 2 - 25, 70), letra, font=fuente(80, True), fill="black")
    d.text((90, 90), "DISTRIBUIDORA EJEMPLO S.A.", font=fuente(44, True), fill="black")
    y = 160
    for linea in [
        "Av. Ficticia 1234 - Ciudad Ejemplo",
        "IVA Responsable Inscripto",
        "Tel. (000) 000-0000",
    ]:
        d.text((90, y), linea, font=fuente(30), fill="black")
        y += 45
    x = ANCHO // 2 + 90
    d.text((x, 90), tipo, font=fuente(52, True), fill="black")
    datos = [
        f"N.º {numero}",
        "Fecha: 15/12/2026",
        "CUIT: 30-00000000-0",
        "Ingresos Brutos: 000-000000-0",
        "Inicio de actividades: 01/03/2010",
    ]
    for i, linea in enumerate(datos):
        d.text((x, 170 + i * 45), linea, font=fuente(30), fill="black")
    d.rectangle([60, 440, ANCHO - 60, 600], outline="black", width=2)
    d.text((90, 460), "Señor/es: RESTAURANTE DE PRUEBA S.R.L.", font=fuente(32), fill="black")
    d.text(
        (90, 505), "Domicilio: Calle Inventada 99 - Ciudad Ejemplo", font=fuente(30), fill="black"
    )
    d.text(
        (90, 548),
        "CUIT: 30-11111111-1    IVA Responsable Inscripto    Cond. de venta: Cta. Cte.",
        font=fuente(30),
        fill="black",
    )


def factura():
    img = Image.new("RGB", (ANCHO, ALTO), "white")
    d = ImageDraw.Draw(img)
    cabecera(d, "FACTURA", "A", "0003-00012345")
    cols = [90, 900, 1080, 1230, 1420]
    y = 640
    d.rectangle([60, y, ANCHO - 60, y + 60], fill=(225, 225, 225), outline="black", width=2)
    for c, t in zip(cols, ["Descripción", "Cant.", "U. med.", "P. unit.", "Subtotal"], strict=True):
        d.text((c, y + 12), t, font=fuente(30, True), fill="black")
    y += 80
    neto = 0.0
    for desc, cant, um, pu in ITEMS:
        sub = round(float(cant.replace(",", ".")) * pu, 2)
        neto += sub
        for c, t in zip(cols, [desc, cant, um, num(pu), num(sub)], strict=True):
            d.text((c, y), t, font=fuente(30), fill="black")
        y += 58
    iva = round(neto * 0.21, 2)
    y = 1900
    d.line([60, y - 20, ANCHO - 60, y - 20], fill="black", width=2)
    for etiqueta, valor in [
        ("Subtotal neto gravado", neto),
        ("IVA 21 %", iva),
        ("TOTAL", neto + iva),
    ]:
        negrita = etiqueta == "TOTAL"
        d.text((900, y), etiqueta, font=fuente(36 if negrita else 32, negrita), fill="black")
        tam = 36 if negrita else 32
        d.text((1300, y), "$ " + num(valor), font=fuente(tam, negrita), fill="black")
        y += 60
    d.text(
        (90, 2200),
        "CAE N.º 00000000000000   Vto. CAE: 25/12/2026   (comprobante ficticio)",
        font=fuente(26),
        fill="black",
    )
    return img


def remito():
    img = Image.new("RGB", (ANCHO, ALTO), "white")
    d = ImageDraw.Draw(img)
    cabecera(d, "REMITO", "R", "0003-00004567")
    y = 640
    d.rectangle([60, y, ANCHO - 60, y + 60], fill=(225, 225, 225), outline="black", width=2)
    for c, t in zip([90, 1100, 1350], ["Descripción", "Cantidad", "U. med."], strict=True):
        d.text((c, y + 12), t, font=fuente(30, True), fill="black")
    y += 80
    for desc, cant, um, _ in ITEMS:
        for c, t in zip([90, 1100, 1350], [desc, cant, um], strict=True):
            d.text((c, y), t, font=fuente(30), fill="black")
        y += 58
    d.text(
        (90, 1900),
        "Recibí conforme: ______________________   Aclaración: ______________",
        font=fuente(30),
        fill="black",
    )
    d.text(
        (90, 2200),
        "Documento no válido como factura (comprobante ficticio)",
        font=fuente(26),
        fill="black",
    )
    return img


def como_foto(img, semilla):
    """Simula una foto de celular: fondo, perspectiva, giro, sombra, desenfoque y ruido."""
    rnd = random.Random(semilla)  # noqa: S311 (solo para simular la foto)
    w, h = img.size
    lienzo = Image.new("RGB", (int(w * 1.25), int(h * 1.18)), (110, 85, 60))  # mesa de madera
    lienzo.paste(img, (int(w * 0.12), int(h * 0.08)))
    lienzo = lienzo.rotate(rnd.uniform(-4, 4), resample=Image.BICUBIC, fillcolor=(110, 85, 60))
    W, H = lienzo.size
    m = [rnd.uniform(0, 0.05) for _ in range(8)]
    quad = (
        W * m[0],
        H * m[1],
        W * m[2],
        H * (1 - m[3]),
        W * (1 - m[4]),
        H * (1 - m[5]),
        W * (1 - m[6]),
        H * m[7],
    )
    lienzo = lienzo.transform((W, H), Image.QUAD, quad, resample=Image.BICUBIC)
    sombra = Image.linear_gradient("L").resize((W, H)).point(lambda p: 255 - p * 0.35)
    lienzo = Image.composite(lienzo, Image.new("RGB", (W, H), "black"), sombra)
    lienzo = lienzo.filter(ImageFilter.GaussianBlur(rnd.uniform(0.8, 1.4)))
    lienzo = ImageEnhance.Brightness(lienzo).enhance(rnd.uniform(0.85, 1.0))
    ruido = Image.effect_noise((W, H), 18).convert("RGB")
    lienzo = Image.blend(lienzo, ruido, 0.06)
    return lienzo.resize((3000, int(3000 * H / W)))  # ~12 MP, como un celular


if __name__ == "__main__":
    salida = Path(sys.argv[1] if len(sys.argv) > 1 else "muestras")
    salida.mkdir(parents=True, exist_ok=True)
    for nombre, img, semilla in [("factura-a", factura(), 1), ("remito", remito(), 2)]:
        img.save(salida / f"{nombre}-limpia.png")
        img.save(salida / f"{nombre}.pdf", resolution=200)
        como_foto(img, semilla).save(salida / f"{nombre}-foto.jpg", quality=85)
    print("ok")
