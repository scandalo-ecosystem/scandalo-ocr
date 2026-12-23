"""Textos y severidad del aviso que deja una lectura (AN-1, Figma 13)."""

from dataclasses import dataclass

from scandalo_ocr.controles import Comprobante

TITULO_MAXIMO = 120
A_MANO = "Cargalo a mano o subí una foto más nítida."


@dataclass(frozen=True)
class Aviso:
    severidad: str
    titulo: str
    mensaje: str


def aviso_de_lectura(c: Comprobante) -> Aviso:
    """Informativo; de advertencia si a una factura le falta el total. Un remito no lo necesita."""
    factura = c.tipo == "FACTURA"
    documento = " ".join(filter(None, ("Factura" if factura else "Remito", c.numero)))
    listo = "lista" if factura else "listo"
    if factura and c.total is None:
        severidad = "WARNING"
        detalle = "No se pudo leer el total: revisala antes de confirmar."
    else:
        severidad = "INFO"
        detalle = _items(len(c.items), sum(i.dudoso for i in c.items))
    proveedor = f"{c.proveedor.strip().rstrip('.')}. " if c.proveedor else ""
    return Aviso(
        severidad,
        f"{documento} {listo} para revisar"[:TITULO_MAXIMO],
        proveedor + detalle,
    )


def aviso_de_error(*, no_es: bool) -> Aviso:
    titulo = (
        "Un archivo no parece una factura ni un remito"
        if no_es
        else "No pudimos leer un comprobante"
    )
    return Aviso("WARNING", titulo, A_MANO)


def _items(total: int, dudosos: int) -> str:
    if not total:
        return "No se leyó ningún ítem."
    texto = "1 ítem leído" if total == 1 else f"{total} ítems leídos"
    if dudosos:
        texto += f", {dudosos} dudoso" + ("s" if dudosos > 1 else "")
    return texto + "."
