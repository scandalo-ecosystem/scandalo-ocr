"""Textos y severidad del aviso que deja una lectura (AN-1, Figma 13)."""

from dataclasses import dataclass

from scandalo_ocr.controles import Comprobante

TITULO_MAXIMO = 120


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
    if no_es:
        return Aviso(
            "WARNING",
            "Un archivo no parece una factura ni un remito",
            "Descartalo o cargalo a mano.",
        )
    return Aviso(
        "WARNING",
        "No pudimos leer un comprobante",
        "Cargalo a mano o subí una foto más nítida.",
    )


def _items(total: int, dudosos: int) -> str:
    if not total:
        return "No se leyó ningún ítem."
    texto = "1 ítem leído" if total == 1 else f"{total} ítems leídos"
    if dudosos:
        texto += f", {dudosos} dudoso" + ("s" if dudosos > 1 else "")
    return texto + "."
