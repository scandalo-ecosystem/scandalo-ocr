"""El «monitor»: cuentas, formatos y unidades. Marca lo dudoso; no inventa ni corrige (ID-2)."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from scandalo_ocr.asistente import PLATOS_MAXIMOS, CartaLeida, ItemLeido, Leido

TOLERANCIA = Decimal(1)
"""Pesos de diferencia que se aceptan por redondeo."""

_MONTO_MAXIMO = Decimal("999999999999.99")
_CANTIDAD_MAXIMA = Decimal("999999999.999")
_A_UNIDAD_GRANDE = {"G": "KG", "ML": "L"}
_PESOS_CUIT = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


@dataclass(frozen=True)
class Item:
    descripcion: str
    cantidad: Decimal | None
    unidad: str | None
    precio_unitario: Decimal | None
    subtotal: Decimal | None
    dudoso: bool


@dataclass(frozen=True)
class Comprobante:
    tipo: str
    proveedor: str | None
    cuit: str | None
    """Con guiones y solo si el dígito verificador corresponde."""
    cuit_leido: str | None
    numero: str | None
    fecha: date | None
    total: Decimal | None
    impuestos: Decimal | None
    items: list[Item]
    dudas: list[str] = field(default_factory=list)
    """Campos del encabezado para revisar."""


@dataclass(frozen=True)
class Plato:
    nombre: str
    categoria: str
    precio: Decimal | None
    dudoso: bool


def controlar_carta(leida: CartaLeida, texto: str) -> list[Plato]:
    """Dudoso: sin precio, con uno que no está en el papel o con el nombre repetido (PC-6)."""
    en_el_papel = _numeros(texto)
    platos = [
        (limpio, s.categoria, _monto(precio) or None)
        for s in leida.secciones
        for nombre, precio in s.platos
        if (limpio := _texto(nombre, 120))
    ][:PLATOS_MAXIMOS]
    veces = Counter(_clave(nombre) for nombre, _, _ in platos)
    return [
        Plato(nombre, categoria, precio, precio not in en_el_papel or veces[_clave(nombre)] > 1)
        for nombre, categoria, precio in platos
    ]


def _numeros(texto: str) -> set[Decimal | None]:
    """Los del texto, leídos con el punto como separador de miles y también como decimal."""
    numeros: set[Decimal | None] = set()
    for n in re.findall(r"\d+(?:[.,]\d+)*", texto):
        numeros.add(Decimal(re.sub(r"[.,]", "", n)))
        entero, _, decimales = n.replace(",", ".").rpartition(".")
        if entero:
            numeros.add(Decimal(f"{entero.replace('.', '')}.{decimales}"))
    return numeros


def _clave(nombre: str) -> str:
    sin_acentos = unicodedata.normalize("NFD", nombre.casefold())
    return "".join(c for c in sin_acentos if not unicodedata.combining(c))


def controlar(leido: Leido, hoy: date) -> Comprobante:
    dudas: list[str] = []
    es_factura = leido.tipo == "FACTURA"
    # Las columnas de importes que trae este papel.
    columnas = [
        columna
        for columna in ("precio_unitario", "subtotal")
        if es_factura and any(getattr(i, columna) is not None for i in leido.items)
    ]
    items = [_item(i, es_factura, columnas) for i in leido.items]

    proveedor = _texto(leido.proveedor, 150)
    if not proveedor:
        dudas.append("proveedor")
    cuit = formato_cuit(leido.cuit)
    if not cuit:
        dudas.append("cuit")
    numero = _texto(leido.numero, 30)
    # Una letra entre dos dígitos («00P06910») es un cero mal leído.
    if not numero or not re.search(r"\d", numero) or re.search(r"\d[^\W\d_]\d", numero):
        dudas.append("numero")
    fecha = _fecha(leido.fecha)
    if not fecha or not hoy - timedelta(days=365) <= fecha <= hoy:
        dudas.append("fecha")
    total = _monto(leido.total)
    impuestos = _monto(leido.impuestos)
    if not items:
        dudas.append("items")
    if es_factura and (total is None or not _cierra(items, impuestos, total)):
        dudas.append("total")
    return Comprobante(
        tipo=leido.tipo,
        proveedor=proveedor,
        cuit=cuit,
        cuit_leido=_texto(leido.cuit, 20),
        numero=numero,
        fecha=fecha,
        total=total,
        impuestos=impuestos,
        items=items,
        dudas=dudas,
    )


def _item(i: ItemLeido, con_precio: bool, columnas: list[str]) -> Item:
    descripcion = _texto(i.descripcion, 200)
    dudoso = not descripcion
    cantidad = _cantidad(i.cantidad)
    unidad = i.unidad
    precio = _monto(i.precio_unitario)
    subtotal = _monto(i.subtotal)
    if cantidad is None or unidad is None:
        dudoso = True
    if con_precio and precio is None and subtotal is None:
        dudoso = True
    if any(getattr(i, columna) is None for columna in columnas):
        # Los demás lo tienen: algo lo tapa, y sin él no hay cuenta que confirme la cantidad.
        dudoso = True
    if cantidad is not None and precio is not None:
        if subtotal is None:
            subtotal = _redondear(cantidad * precio, 2)
        elif abs(cantidad * precio - subtotal) > TOLERANCIA:
            dudoso = True

    envase = _cantidad(i.contenido)
    if envase is not None and i.unidad_contenido is not None and cantidad is not None:
        if unidad == "UNIDAD":
            # 4 bolsas de 25 kg son 100 kg; el precio pasa a ser por kilo.
            cantidad, unidad, precio = cantidad * envase, i.unidad_contenido, None
        elif i.unidad_contenido != "UNIDAD" and (envase, i.unidad_contenido) != (1, unidad):
            # «X 25 KG» y la columna también dice kg: no se sabe si son 4 kg o 4 bolsas.
            dudoso = True
    if unidad in _A_UNIDAD_GRANDE and cantidad is not None:
        cantidad, unidad = cantidad / 1000, _A_UNIDAD_GRANDE[unidad]
        precio = precio * 1000 if precio is not None else None
    if precio is None and subtotal is not None and cantidad:
        precio = subtotal / cantidad

    final = _cantidad(cantidad)
    dudoso = dudoso or final is None
    return Item(
        descripcion=descripcion or "Sin descripción",
        cantidad=final,
        unidad=unidad,
        precio_unitario=_monto(precio),
        subtotal=subtotal,
        dudoso=dudoso,
    )


def _cierra(items: list[Item], impuestos: Decimal | None, total: Decimal) -> bool:
    """En la factura A los ítems van sin IVA; en la B lo incluyen, aunque el pie lo informe."""
    if any(i.subtotal is None for i in items):
        return False
    suma = sum((i.subtotal for i in items if i.subtotal is not None), Decimal(0))
    return any(abs(suma + extra - total) <= TOLERANCIA for extra in (Decimal(0), impuestos or 0))


def formato_cuit(texto: str | None) -> str | None:
    n = re.sub(r"\D", "", texto or "")
    if len(n) != 11 or n == "0" * 11:
        return None
    verificador = 11 - sum(int(d) * p for d, p in zip(n, _PESOS_CUIT, strict=False)) % 11
    if verificador == 11:
        verificador = 0
    return f"{n[:2]}-{n[2:10]}-{n[10]}" if verificador == int(n[10]) else None


def _fecha(texto: str | None) -> date | None:
    try:
        return date.fromisoformat((texto or "").strip())
    except ValueError:
        return None


def _texto(texto: str | None, maximo: int) -> str | None:
    limpio = re.sub(r"[\s\x00]+", " ", texto or "").strip()
    return limpio[:maximo].strip() or None


def _redondear(valor: Decimal, decimales: int) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def _monto(valor: Decimal | None) -> Decimal | None:
    if valor is None or not 0 <= valor <= _MONTO_MAXIMO:
        return None
    return _redondear(valor, 2)


def _cantidad(valor: Decimal | None) -> Decimal | None:
    if valor is None or not 0 < valor <= _CANTIDAD_MAXIMA:
        return None
    redondeado = _redondear(valor, 3)
    return redondeado or None
