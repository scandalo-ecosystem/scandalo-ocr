"""Arma un lote de comprobantes inventados, fotografiados en malas condiciones (ID-2, RNF-03).

Uso: uv run python pruebas-tecnicas/generar_dificiles.py lote/dificil
Deja las fotos y las planillas que lee «scandalo_ocr.medicion». Usa las tipografías de Windows.
Todo es ficticio: nombres, CUIT, números e importes.
"""

import csv
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LETRAS = Path("C:/Windows/Fonts")
AZAR = np.random.default_rng(2026)


@dataclass
class Papel:
    tipo: str
    proveedor: str
    cuit: str
    numero: str
    fecha: str
    items: list[tuple[str, str, str, str, str, str, str]]
    """Descripción, cantidad, unidad, contenido, unidad del contenido, precio y subtotal."""
    impuestos: str = ""
    total: str = ""
    letra: str = "A"
    codigos: bool = False
    extra: dict[str, str] = field(default_factory=dict)


def plata(centavos: int) -> str:
    entero, resto = divmod(centavos, 100)
    return f"{entero:,}".replace(",", ".") + f",{resto:02d}"


def cuit(base: str) -> str:
    suma = sum(int(d) * p for d, p in zip(base, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2), strict=True))
    digito = 11 - suma % 11
    return f"{base[:2]}-{base[2:]}-{0 if digito == 11 else 9 if digito == 10 else digito}"


def papel(
    tipo: str,
    quien: int,
    numero: str,
    fecha: str,
    renglones: list[tuple[str, str, str, str, str, int]],
    letra: str = "A",
    codigos: bool = False,
) -> Papel:
    """El precio va en centavos; el subtotal y el total salen de la cuenta."""
    proveedores = [
        ("LACTEOS LA LOMA FICTICIA S.R.L.", "3099900001"),
        ("FRIGORIFICO EL EJEMPLO S.A.", "3099900002"),
        ("VERDULERIA DON INVENTO", "2099900003"),
        ("BEBIDAS DEL SUR DE PRUEBA S.A.", "3099900004"),
        ("ALMACEN MAYORISTA IMAGINARIO S.A.", "3099900005"),
        ("PANIFICADOS NINGUNA PARTE S.H.", "3099900006"),
    ]
    items, neto = [], 0
    for descripcion, cantidad, unidad, contenido, de, precio in renglones:
        subtotal = round(float(cantidad.replace(",", ".")) * precio)
        neto += subtotal
        con_precio = tipo == "FACTURA"
        items.append(
            (
                descripcion,
                cantidad,
                unidad,
                contenido,
                de,
                plata(precio) if con_precio else "",
                plata(subtotal) if con_precio else "",
            )
        )
    iva = round(neto * 0.21) if letra == "A" else 0
    nombre, base = proveedores[quien]
    p = Papel(tipo, nombre, cuit(base), numero, fecha, items, letra=letra, codigos=codigos)
    if tipo == "FACTURA":
        p.total = plata(neto + iva)
        p.extra["neto"] = plata(neto)
        p.impuestos = plata(iva) if iva else ""
    return p


LACTEOS = [
    ("QUESO CREMOSO", "8,350", "kg", "", "", 689000),
    ("MUZZARELLA BARRA", "12,600", "kg", "", "", 745050),
    ("CREMA DE LECHE X 5 L", "6", "u", "5", "l", 2196900),
    ("MANTECA X 200 G", "24", "u", "200", "g", 168075),
    ("RICOTA", "9,900", "kg", "", "", 316600),
    ("LECHE ENTERA X 1 L", "96", "u", "1", "l", 119990),
]
CARNES = [
    ("NALGA", "16,890", "kg", "", "", 1190000),
    ("BIFE DE CHORIZO", "9,660", "kg", "", "", 1689900),
    ("CARNE PICADA ESPECIAL", "22,500", "kg", "", "", 799900),
    ("PECHUGA DE POLLO", "18,060", "kg", "", "", 619600),
    ("CHORIZO PARRILLERO", "6,990", "kg", "", "", 866000),
]
VERDURAS = [
    ("PAPA", "50", "kg", "", "", 69000),
    ("CEBOLLA", "20", "kg", "", "", 89000),
    ("TOMATE REDONDO", "18", "kg", "", "", 169000),
    ("LECHUGA CRIOLLA", "6", "kg", "", "", 249000),
    ("MORRON ROJO", "9", "kg", "", "", 399000),
    ("LIMON", "16", "kg", "", "", 119000),
]
BEBIDAS = [
    ("GASEOSA COLA X 2,25 L", "36", "u", "2,25", "l", 289900),
    ("AGUA MINERAL X 500 ML", "96", "u", "500", "ml", 69900),
    ("CERVEZA RUBIA X 1 L", "48", "u", "1", "l", 319900),
    ("VINO MALBEC X 750 ML", "18", "u", "750", "ml", 589600),
]
ALMACEN = [
    ("HARINA 000 X 25 KG", "6", "u", "25", "kg", 1899000),
    ("ACEITE GIRASOL X 5 L", "9", "u", "5", "l", 1169900),
    ("ARROZ LARGO FINO X 1 KG", "20", "u", "1", "kg", 169900),
    ("AZUCAR X 1 KG", "16", "u", "1", "kg", 129900),
    ("SAL FINA X 500 G", "12", "u", "500", "g", 58900),
    ("PURE DE TOMATE X 520 G", "48", "u", "520", "g", 86900),
    ("FIDEOS SPAGHETTI X 500 G", "60", "u", "500", "g", 109600),
]
PAN = [
    ("PAN FRANCES", "15", "kg", "", "", 219000),
    ("PAN RALLADO", "6", "kg", "", "", 196000),
    ("PREPIZZA", "90", "u", "", "", 98600),
]
LARGA = ALMACEN + [
    (f"{nombre} X {cont} {de.upper()}", cant, "u", cont, de, precio)
    for nombre, cant, cont, de, precio in [
        ("LENTEJAS", "16", "400", "g", 119000),
        ("GARBANZOS", "9", "400", "g", 129600),
        ("POROTOS ALUBIA", "6", "400", "g", 139900),
        ("ATUN EN ACEITE", "24", "170", "g", 219900),
        ("ACEITUNAS VERDES", "6", "2", "kg", 1569000),
        ("MAYONESA", "8", "3", "kg", 996000),
        ("KETCHUP", "9", "3", "kg", 916900),
        ("MOSTAZA", "6", "3", "kg", 799900),
        ("VINAGRE DE ALCOHOL", "18", "1", "l", 96900),
        ("PIMENTON DULCE", "5", "500", "g", 689000),
        ("OREGANO", "6", "250", "g", 396000),
        ("AJI MOLIDO", "9", "250", "g", 419900),
        ("PIMIENTA NEGRA", "2", "250", "g", 996900),
        ("LEVADURA SECA", "16", "500", "g", 666900),
        ("CACAO AMARGO", "3", "1", "kg", 1899600),
        ("DULCE DE LECHE", "6", "10", "kg", 3869000),
    ]
]


def letra(nombre: str, tamano: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(LETRAS / nombre), tamano)


def a_derecha(d: ImageDraw.ImageDraw, x: int, y: int, texto: str, f, tinta) -> None:
    d.text((x - d.textlength(texto, font=f), y), texto, font=f, fill=tinta)


def hoja(p: Papel, fuente: str = "arial.ttf", cuerpo: int = 26, paso: int = 46, a_mano=False):
    """Factura o remito en A4, a 200 puntos por pulgada."""
    im = Image.new("RGB", (1654, 2339), "white")
    d = ImageDraw.Draw(im)
    f, g, t = letra(fuente, cuerpo), letra("arialbd.ttf", 38), (25, 25, 30)
    chica = letra("arial.ttf", 24)
    d.rectangle((70, 70, 1584, 380), outline=t, width=3)
    d.rectangle((780, 70, 874, 164), outline=t, width=3)
    d.text(
        (806, 88), p.letra if p.tipo == "FACTURA" else "R", font=letra("arialbd.ttf", 56), fill=t
    )
    d.text((95, 100), p.proveedor, font=letra("arialbd.ttf", 30), fill=t)
    d.text((95, 160), "Ruta Inventada 1690 - Ciudad Ejemplo", font=chica, fill=t)
    d.text((95, 200), "IVA Responsable Inscripto", font=chica, fill=t)
    d.text((910, 95), p.tipo, font=g, fill=t)
    fm = letra("Inkfree.ttf", 38) if a_mano else chica
    tinta = (30, 40, 130) if a_mano else t
    d.text((910, 160), f"N° {p.numero}", font=letra("arialbd.ttf", 28), fill=t)
    d.text((910, 208), "Fecha:", font=chica, fill=t)
    d.text((1000, 200 if a_mano else 208), p.fecha, font=fm, fill=tinta)
    d.text((910, 256), f"CUIT: {p.cuit}", font=chica, fill=t)
    d.text((910, 296), "Inicio de actividades: 01/06/2016", font=chica, fill=t)
    d.text(
        (95, 410), "Cliente: RESTAURANTE DE PRUEBA S.R.L.   CUIT: 30-11111111-1", font=chica, fill=t
    )
    y = 480
    d.rectangle((70, y, 1584, y + 50), fill=(215, 215, 215), outline=t)
    con_precio = p.tipo == "FACTURA"
    x0 = 200 if p.codigos else 95
    xs = (980, 1010, 1330, 1565) if con_precio else (1300, 1380, 0, 0)
    if p.codigos:
        d.text((90, y + 10), "Cód.", font=chica, fill=t)
    d.text((x0, y + 10), "Descripción", font=chica, fill=t)
    a_derecha(d, xs[0], y + 10, "Cant.", chica, t)
    d.text((xs[1], y + 10), "U.M.", font=chica, fill=t)
    if con_precio:
        a_derecha(d, xs[2], y + 10, "P. Unitario", chica, t)
        a_derecha(d, xs[3], y + 10, "Importe", chica, t)
    y += 66
    for n, (descripcion, cantidad, unidad, _, _, precio, subtotal) in enumerate(p.items):
        fi = letra("Inkfree.ttf", 40) if a_mano else f
        if p.codigos:
            d.text((90, y), str(1069 + n * 37), font=f, fill=t)
        d.text((x0, y), descripcion, font=fi, fill=tinta)
        a_derecha(d, xs[0], y, cantidad, fi, tinta)
        d.text((xs[1], y), unidad, font=fi, fill=tinta)
        if con_precio:
            a_derecha(d, xs[2], y, precio, f, t)
            a_derecha(d, xs[3], y, subtotal, f, t)
        y += paso
    if con_precio:
        y = max(y + 40, 1700)
        d.line((70, y, 1584, y), fill=t, width=2)
        for rotulo, valor in (
            [("Neto gravado", p.extra["neto"]), ("IVA 21%", p.impuestos)] if p.impuestos else []
        ) + [("TOTAL", p.total)]:
            y += 48
            d.text((1010, y), rotulo, font=letra("arialbd.ttf", 28), fill=t)
            a_derecha(d, 1565, y, "$ " + valor, letra("arialbd.ttf", 28), t)
    d.text((95, 2240), "Comprobante ficticio, sin validez", font=chica, fill=t)
    return im


def ticket(p: Papel, tinta: int = 60) -> Image.Image:
    """Papel térmico angosto: dos líneas por producto y sin columna de unidad."""
    f, alto = letra("consola.ttf", 30), 330 + 84 * len(p.items) + 260
    im = Image.new("RGB", (760, alto), (250, 249, 244))
    d = ImageDraw.Draw(im)
    c = (tinta, tinta, tinta + 8)
    y = 30
    for linea in (
        p.proveedor,
        f"CUIT {p.cuit}",
        "TICKET FACTURA B",
        f"Nro. {p.numero}",
        f"Fecha {p.fecha}   Hora 09:46",
        "-" * 42,
    ):
        d.text((30, y), linea, font=f, fill=c)
        y += 42
    for descripcion, cantidad, _, _, _, precio, subtotal in p.items:
        d.text((30, y), f"{cantidad} x {precio}", font=f, fill=c)
        d.text((30, y + 38), descripcion, font=f, fill=c)
        a_derecha(d, 730, y + 38, subtotal, f, c)
        y += 84
    d.text((30, y), "-" * 42, font=f, fill=c)
    d.text((30, y + 44), "TOTAL", font=letra("consolab.ttf", 40), fill=c)
    a_derecha(d, 730, y + 44, p.total, letra("consolab.ttf", 40), c)
    d.text((30, y + 120), "Comprobante ficticio", font=f, fill=c)
    return im


# Lo que le pasa a la hoja y a la foto


def ruido_suave(alto: int, ancho: int, celdas: int) -> np.ndarray:
    base = AZAR.normal(size=(celdas, max(2, round(celdas * ancho / alto)))).astype("float32")
    return np.asarray(Image.fromarray(base).resize((ancho, alto), Image.Resampling.BICUBIC))


def arrugar(im: Image.Image, fuerza: float) -> Image.Image:
    a = np.asarray(im, float)
    alto, ancho = a.shape[:2]
    relieve = ruido_suave(alto, ancho, 9) + 0.5 * ruido_suave(alto, ancho, 22)
    dy, dx = np.gradient(relieve)
    y, x = np.mgrid[0:alto, 0:ancho]
    escala = fuerza * ancho / 9
    a = a[
        np.clip(y + dy * escala, 0, alto - 1).astype(int),
        np.clip(x + dx * escala, 0, ancho - 1).astype(int),
    ]
    sombra = 1 - np.clip((dx + dy) * ancho / 60, -0.22, 0.28)
    return Image.fromarray(np.clip(a * sombra[..., None], 0, 255).astype("uint8"))


def doblar(im: Image.Image) -> Image.Image:
    """Doblada en cuatro: dos marcas y cada parte con otra luz."""
    a = np.asarray(im, float)
    alto, ancho = a.shape[:2]
    luz = np.ones((alto, ancho))
    luz[: alto // 2] *= 0.86
    luz[:, ancho // 2 :] *= 0.92
    for eje, medio in ((0, alto // 2), (1, ancho // 2)):
        lugar = np.abs(np.arange(a.shape[eje]) - medio)
        marca = 1 - 0.35 * np.exp(-(lugar**2) / 18)
        luz *= marca[:, None] if eje == 0 else marca[None, :]
    return Image.fromarray(np.clip(a * luz[..., None], 0, 255).astype("uint8"))


def sellar(im: Image.Image) -> Image.Image:
    capa = Image.new("RGBA", (620, 230), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    d.rectangle((6, 6, 613, 223), outline=(40, 50, 160, 150), width=7)
    d.text((60, 40), "RECIBIDO", font=letra("arialbd.ttf", 96), fill=(40, 50, 160, 150))
    d.text((150, 155), "sin controlar", font=letra("ariali.ttf", 44), fill=(40, 50, 160, 150))
    capa = capa.rotate(14, expand=True)
    im = im.copy()
    im.paste(capa, (820, 560), capa)
    return im


def fotografiar(
    im: Image.Image,
    giro: float = 2,
    perspectiva: float = 0.04,
    luz: float = 0.95,
    sombra: float = 0.2,
    borroso: float = 0.8,
    movido: int = 0,
    reflejo: float = 0,
    ruido: float = 4,
    lado: int = 3600,
    fondo: tuple[int, int, int] = (96, 70, 48),
) -> Image.Image:
    w, h = im.size
    escala = 2800 / h
    W, H = int(w * escala * 1.28 + 200), int(h * escala * 1.22)
    medio = np.array([W / 2, H / 2])
    esquinas = np.array([(-w, -h), (w, -h), (w, h), (-w, h)], float) * escala / 2
    t = np.radians(giro)
    esquinas = esquinas @ np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
    esquinas *= 1 + np.array([[-1], [-0.6], [1], [0.8]]) * perspectiva
    A, B = [], []
    for (u, v), (x, y) in zip([(0, 0), (w, 0), (w, h), (0, h)], esquinas + medio, strict=True):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        B += [u, v]
    c = np.linalg.solve(np.array(A), np.array(B, float))
    forma = (Image.Transform.PERSPECTIVE, c, Image.Resampling.BICUBIC)
    foto = Image.new("RGB", (W, H), fondo)
    foto.paste(
        im.transform((W, H), *forma), (0, 0), Image.new("L", (w, h), 255).transform((W, H), *forma)
    )
    if borroso:
        foto = foto.filter(ImageFilter.GaussianBlur(borroso))
    a = np.asarray(foto, float)
    if movido:
        a = sum(np.roll(a, n, axis=1) for n in range(movido)) / movido
    y, x = np.mgrid[0:H, 0:W]
    brillo = luz * (1 - sombra / (1 + np.exp((x * 0.8 + y * 0.4 - W * 0.55) / (W * 0.08))))
    a = a * brillo[..., None] * np.array([1.02, 0.98, 0.9])
    if reflejo:
        d2 = ((x - W * 0.62) / (W * 0.13)) ** 2 + ((y - H * 0.33) / (H * 0.07)) ** 2
        a += (reflejo * 255 * np.exp(-d2))[..., None]
    a += AZAR.normal(0, ruido, a.shape)
    foto = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    foto.thumbnail((lado, lado), Image.Resampling.LANCZOS)
    return foto


def casos() -> list[tuple[str, Papel, Image.Image, int]]:
    def fac(quien: int, numero: str, fecha: str, items, **k) -> Papel:
        return papel("FACTURA", quien, numero, fecha, items, **k)

    def rem(quien: int, numero: str, fecha: str, items) -> Papel:
        return papel("REMITO", quien, numero, fecha, items)

    a = fac(0, "0006-00069061", "09/12/2026", LACTEOS)
    b = fac(1, "0002-00016890", "16/12/2026", CARNES)
    c = fac(2, "0001-00000696", "06/12/2026", VERDURAS, letra="B")
    d = fac(3, "0009-00191966", "19/12/2026", BEBIDAS, codigos=True)
    e = fac(4, "0016-00096018", "11/12/2026", ALMACEN, codigos=True)
    larga = fac(4, "0016-00096121", "18/12/2026", LARGA, codigos=True)
    t1 = fac(5, "0004-00061809", "10/12/2026", PAN, letra="B")
    t2 = fac(4, "0021-00006916", "20/12/2026", ALMACEN[:5], letra="B")
    r1 = rem(1, "0002-00009160", "16/12/2026", CARNES)
    r2 = rem(2, "0001-00000961", "08/12/2026", VERDURAS)
    r3 = rem(3, "0009-00081690", "19/12/2026", BEBIDAS)
    b2 = fac(1, "0002-00016918", "21/12/2026", CARNES[:4], letra="B")
    return [
        ("01-arrugada.jpg", a, fotografiar(arrugar(hoja(a), 1.0), giro=-3), 85),
        ("02-doblada.jpg", b, fotografiar(doblar(hoja(b)), giro=4, sombra=0.35), 85),
        ("03-borrosa.jpg", c, fotografiar(hoja(c), borroso=3.2, movido=4), 85),
        ("04-poca-luz.jpg", d, fotografiar(hoja(d), luz=0.34, ruido=11, sombra=0.4), 80),
        ("05-por-chat.jpg", e, fotografiar(hoja(e), giro=1, lado=1280), 45),
        ("06-larga.jpg", larga, fotografiar(hoja(larga, cuerpo=24, paso=43), giro=-1.5), 85),
        ("07-ticket.jpg", t1, fotografiar(ticket(t1), giro=3), 85),
        ("08-ticket-gastado.jpg", t2, fotografiar(arrugar(ticket(t2, 150), 0.5), giro=-4), 85),
        ("09-remito-torcido.jpg", r1, fotografiar(hoja(r1), giro=13, perspectiva=0.09), 85),
        ("10-remito-a-mano.jpg", r2, fotografiar(hoja(r2, a_mano=True), giro=2), 85),
        ("11-remito-de-costado.jpg", r3, fotografiar(hoja(r3), giro=2).rotate(90, expand=True), 85),
        ("12-con-sello.jpg", b2, fotografiar(sellar(hoja(b2)), giro=-2), 85),
        ("13-reflejo.jpg", e, fotografiar(hoja(e), giro=-5, reflejo=0.55), 85),
        ("14-matriz-de-puntos.jpg", d, fotografiar(hoja(d, "cour.ttf"), giro=2, borroso=1.5), 85),
    ]


def main() -> None:
    carpeta = Path(sys.argv[1])
    carpeta.mkdir(parents=True, exist_ok=True)
    comprobantes, renglones = [], []
    for archivo, p, foto, calidad in casos():
        foto.save(carpeta / archivo, quality=calidad)
        comprobantes.append(
            [archivo, "sí", p.tipo, p.proveedor, p.cuit, p.numero, p.fecha, p.impuestos, p.total]
        )
        for i in p.items:
            unidades = [{"u": "unidad"}.get(x, x) for x in (i[2], i[4])]
            if archivo.startswith(("07", "08")):
                unidades[0] = "unidad"  # El ticket no trae la columna.
            renglones.append([archivo, i[0], i[1], unidades[0], i[3], unidades[1], i[5], i[6]])
    for nombre, columnas, filas in (
        (
            "comprobantes.csv",
            "archivo legible tipo proveedor cuit numero fecha impuestos total",
            comprobantes,
        ),
        (
            "renglones.csv",
            "archivo descripcion cantidad unidad contenido unidad_contenido precio_unitario "
            "subtotal",
            renglones,
        ),
    ):
        with (carpeta / nombre).open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows([columnas.split(), *filas])
    print(f"{len(comprobantes)} comprobantes en {carpeta}")


if __name__ == "__main__":
    main()
