"""Mide la lectura contra las respuestas correctas de un lote (RNF-02 y RNF-03).

Usa el mismo lector que el servicio y cambia la cola por una carpeta. Compara lo que el usuario
vería en la revisión, después del control. No escribe en la base ni imprime datos del comprobante:
el detalle queda en «resultados.csv», dentro de la carpeta.
"""

import argparse
import csv
import io
import logging
import math
import re
import sys
import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, get_args
from urllib.parse import urlparse
from uuid import uuid4

from scandalo_ocr.asistente import ItemLeido, Leido, Unidad
from scandalo_ocr.cola import ESPERA_S, INTENTOS, Tarea
from scandalo_ocr.config import Config
from scandalo_ocr.controles import Comprobante, Item, controlar
from scandalo_ocr.lector import ARCHIVO_MAXIMO, PAUSA_S, Lector, hoy_argentina, preparar_lectura

COMPROBANTES = "comprobantes.csv"
RENGLONES = "renglones.csv"
RESULTADOS = "resultados.csv"
EXTENSIONES = {".jpg", ".jpeg", ".png", ".pdf"}
COLUMNAS = {
    COMPROBANTES: [
        "archivo",
        "legible",
        "tipo",
        "proveedor",
        "cuit",
        "numero",
        "fecha",
        "impuestos",
        "total",
    ],
    RENGLONES: [
        "archivo",
        "descripcion",
        "cantidad",
        "unidad",
        "contenido",
        "unidad_contenido",
        "precio_unitario",
        "subtotal",
    ],
}
META_CAMPOS = 90
META_TIEMPO = 90
LIMITE_S = 60
LOTE_MINIMO = 50
PROVEEDORES_MINIMOS = 5
PARECIDO_MINIMO = 0.5
IA_CON_CONTRATO = "api.deepseek.com"
"""El único destino aprobado para el texto de comprobantes reales (RNF-06)."""


class LoteInvalido(Exception):
    """Las respuestas están mal cargadas: el mensaje dice dónde."""


@dataclass(frozen=True)
class Esperado:
    archivo: str
    legible: bool
    leido: Leido
    """Lo que dice el papel, con la misma forma que devuelve la IA."""


@dataclass(frozen=True)
class Campo:
    nombre: str
    esperado: str
    leido: str
    correcto: bool
    marcado: bool
    """El usuario lo ve señalado para revisar."""


@dataclass(frozen=True)
class Lectura:
    esperado: Esperado
    estado: str
    """«leido», «rechazado» (no es un comprobante) o «error»."""
    segundos: float
    campos: list[Campo] = field(default_factory=list)


# Respuestas correctas


def leer_lote(carpeta: Path) -> list[Esperado]:
    comprobantes = _filas(carpeta, COMPROBANTES)
    if not comprobantes:
        raise LoteInvalido(f"{COMPROBANTES} no tiene comprobantes")
    items: dict[str, list[ItemLeido]] = defaultdict(list)
    for donde, fila in _filas(carpeta, RENGLONES):
        # La plantilla deja una fila por archivo, y lo que no es un comprobante no la completa.
        if any(valor for columna, valor in fila.items() if columna != "archivo"):
            items[fila["archivo"]].append(_item(donde, fila))

    lote: dict[str, Esperado] = {}
    for donde, fila in comprobantes:
        archivo = fila["archivo"]
        if archivo in lote:
            raise LoteInvalido(f"{donde}: {archivo} está repetido")
        if Path(archivo).name != archivo or not (carpeta / archivo).is_file():
            raise LoteInvalido(f"{donde}: no está el archivo «{archivo}»")
        if (carpeta / archivo).stat().st_size > ARCHIVO_MAXIMO:
            raise LoteInvalido(f"{donde}: {archivo} supera los 10 MB")
        lote[archivo] = _esperado(donde, fila, items.pop(archivo, []))
    if items:
        raise LoteInvalido(f"{RENGLONES}: «{min(items)}» no está en {COMPROBANTES}")
    return list(lote.values())


def _filas(carpeta: Path, nombre: str) -> list[tuple[str, dict[str, str]]]:
    """Cada fila con su ubicación. Admite lo que guarda Excel: «;» o «,» y UTF-8 o Windows."""
    try:
        crudo = (carpeta / nombre).read_bytes()
    except FileNotFoundError:
        raise LoteInvalido(f"falta {nombre}: se crea con --plantilla") from None
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252", errors="replace")
    separador = ";" if ";" in texto.partition("\n")[0] else ","
    lector = csv.DictReader(io.StringIO(texto, newline=""), delimiter=separador)
    if faltan := set(COLUMNAS[nombre]) - set(lector.fieldnames or []):
        raise LoteInvalido(f"{nombre}: faltan las columnas {', '.join(sorted(faltan))}")
    filas = []
    for fila in lector:
        limpia = {c: (fila[c] or "").strip() for c in COLUMNAS[nombre]}
        if any(limpia.values()):
            filas.append((f"{nombre}, fila {lector.line_num}", limpia))
    return filas


def _esperado(donde: str, fila: dict[str, str], items: list[ItemLeido]) -> Esperado:
    tipo = fila["tipo"].upper()
    if tipo not in {"FACTURA", "REMITO", "OTRO"}:
        raise LoteInvalido(f"{donde}: tipo tiene que ser FACTURA, REMITO u OTRO")
    legible = _plano(fila["legible"])
    if legible not in {"si", "no"}:
        raise LoteInvalido(f"{donde}: legible tiene que ser sí o no")
    if tipo != "OTRO" and legible == "si" and not items:
        raise LoteInvalido(f"{donde}: {fila['archivo']} no tiene renglones en {RENGLONES}")
    if "E+" in fila["cuit"].upper():
        raise LoteInvalido(f"{donde}: Excel cambió el cuit; escribilo con guiones")
    return Esperado(
        archivo=fila["archivo"],
        legible=legible == "si",
        leido=Leido(
            tipo=tipo,
            proveedor=fila["proveedor"],
            cuit=fila["cuit"],
            numero=fila["numero"],
            fecha=_fecha(donde, fila["fecha"]),
            items=items,
            impuestos=_numero(donde, "impuestos", fila),
            total=_numero(donde, "total", fila),
        ),
    )


def _item(donde: str, fila: dict[str, str]) -> ItemLeido:
    return ItemLeido(
        descripcion=fila["descripcion"],
        cantidad=_numero(donde, "cantidad", fila),
        unidad=_unidad(donde, "unidad", fila),
        contenido=_numero(donde, "contenido", fila),
        unidad_contenido=_unidad(donde, "unidad_contenido", fila),
        precio_unitario=_numero(donde, "precio_unitario", fila),
        subtotal=_numero(donde, "subtotal", fila),
    )


def _numero(donde: str, columna: str, fila: dict[str, str]) -> Decimal | None:
    """Como en el papel: el punto separa miles y la coma, decimales."""
    valor = re.sub(r"[$\s]", "", fila[columna])
    if not valor:
        return None
    if not re.fullmatch(r"(\d+|\d{1,3}(\.\d{3})+)(,\d+)?", valor):
        raise LoteInvalido(f"{donde}: {columna} tiene que ser un número como 24.500,00")
    return Decimal(valor.replace(".", "").replace(",", "."))


def _unidad(donde: str, columna: str, fila: dict[str, str]) -> str | None:
    valor = fila[columna].upper()
    if valor and valor not in get_args(Unidad):
        raise LoteInvalido(f"{donde}: {columna} tiene que ser kg, g, l, ml o unidad")
    return valor or None


def _fecha(donde: str, valor: str) -> str | None:
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%d/%m/%Y").date().isoformat()
    except ValueError:
        raise LoteInvalido(f"{donde}: fecha tiene que ser día/mes/año, como 05/12/2026") from None


def crear_plantilla(carpeta: Path) -> int:
    """Deja las dos planillas para completar. No pisa las que ya están."""
    archivos = sorted(a.name for a in carpeta.iterdir() if a.suffix.lower() in EXTENSIONES)
    if not archivos:
        raise LoteInvalido("la carpeta no tiene archivos JPG, PNG o PDF")
    if hay := [n for n in COLUMNAS if (carpeta / n).exists()]:
        raise LoteInvalido(f"ya existe {hay[0]}: no se toca")
    for nombre, columnas in COLUMNAS.items():
        vacias = [""] * (len(columnas) - 1)
        _escribir(carpeta / nombre, columnas, [[a, *vacias] for a in archivos])
    return len(archivos)


def _escribir(ruta: Path, columnas: list[str], filas: list[list[str]]) -> None:
    # Con la marca de UTF-8 y «;», Excel en español lo abre en columnas y con acentos.
    with ruta.open("w", encoding="utf-8-sig", newline="") as f:
        salida = csv.writer(f, delimiter=";")
        salida.writerow(columnas)
        salida.writerows([[_sin_formula(v) for v in fila] for fila in filas])


def _sin_formula(valor: str) -> str:
    """Lo que dice un comprobante no puede abrirse en Excel como una fórmula."""
    return f"'{valor}" if valor[:1] in {"=", "+", "-", "@", "\t", "\r"} else valor


# Comparación


def comparar(leido: Leido, visto: Comprobante | None, hoy: date) -> list[Campo]:
    """Un campo cuenta si está en el papel o si el lector lo completó.

    Lo esperado pasa por el mismo control que lo leído: 4 bolsas de 25 kg son 100 kg en los dos.
    Sin lectura, están mal todos los campos del papel.
    """
    papel = controlar(leido, hoy)
    dudas = set(visto.dudas) if visto else set()
    campos: list[Campo] = []

    def agregar(nombre: str, a: Any, b: Any, igual: bool, marcado: bool) -> None:
        if a is not None or b is not None:
            campos.append(Campo(nombre, _texto(a), _texto(b), igual, marcado))

    def de_visto(nombre: str) -> Any:
        return getattr(visto, nombre) if visto else None

    agregar("tipo", papel.tipo, de_visto("tipo"), papel.tipo == de_visto("tipo"), "tipo" in dudas)
    for nombre, a, b, clave in [
        ("proveedor", papel.proveedor, de_visto("proveedor"), _plano),
        (
            "cuit",
            papel.cuit or papel.cuit_leido,
            de_visto("cuit") or de_visto("cuit_leido"),
            _digitos,
        ),
        ("numero", papel.numero, de_visto("numero"), _numero_de_comprobante),
        ("fecha", papel.fecha, de_visto("fecha"), str),
        # Sin impuestos en el papel es lo mismo que cero.
        ("impuestos", papel.impuestos or None, de_visto("impuestos") or None, str),
        ("total", papel.total, de_visto("total"), str),
    ]:
        igual = a is not None and b is not None and clave(a) == clave(b)
        marcado = nombre in dudas or (nombre == "impuestos" and "total" in dudas)
        agregar(nombre, a, b, igual, marcado)

    for n, (del_papel, del_lector) in enumerate(
        emparejar(papel.items, visto.items if visto else []), 1
    ):
        for nombre in ["descripcion", "cantidad", "unidad", "precio_unitario", "subtotal"]:
            a = getattr(del_papel, nombre) if del_papel else None
            b = getattr(del_lector, nombre) if del_lector else None
            igual = a == b if nombre != "descripcion" else _plano(a or "") == _plano(b or "")
            marcado = del_lector is not None and del_lector.dudoso
            agregar(f"renglón {n}: {nombre}", a, b, igual, marcado)
    return campos


def emparejar(papel: list[Item], visto: list[Item]) -> list[tuple[Item | None, Item | None]]:
    """Une cada renglón del papel con el más parecido. Los que sobran quedan sin pareja."""
    puntos = sorted(
        (
            (_parecido(a, b), -abs(i - j), -i, -j)
            for i, a in enumerate(papel)
            for j, b in enumerate(visto)
        ),
        reverse=True,
    )
    pareja: dict[int, int] = {}
    for parecido, _, i, j in puntos:
        if parecido >= PARECIDO_MINIMO and -i not in pareja and -j not in pareja.values():
            pareja[-i] = -j
    usados = set(pareja.values())
    return [(a, visto[pareja[i]] if i in pareja else None) for i, a in enumerate(papel)] + [
        (None, b) for j, b in enumerate(visto) if j not in usados
    ]


def _parecido(a: Item, b: Item) -> float:
    texto = SequenceMatcher(None, _plano(a.descripcion), _plano(b.descripcion), False).ratio()
    numeros = [
        (a.cantidad, b.cantidad),
        (a.precio_unitario, b.precio_unitario),
        (a.subtotal, b.subtotal),
    ]
    return texto + sum(0.2 for x, y in numeros if x is not None and x == y)


def _plano(texto: str) -> str:
    """Sin mayúsculas, acentos, puntos ni espacios: «S.A.» y «SA» son lo mismo."""
    partes = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in partes if c.isalnum())


def _digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def _numero_de_comprobante(texto: str) -> list[int] | str:
    """«0003-00012345» y «3-12345» son el mismo comprobante."""
    return [int(n) for n in re.findall(r"[0-9]+", texto)] or _plano(texto)


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor)


# Lectura del lote


class ColaDeUnArchivo:
    """Ocupa el lugar de la cola para un solo archivo, con los mismos reintentos y esperas."""

    def __init__(self, dormir: Callable[[float], None]) -> None:
        self._dormir = dormir
        self._intento = 0
        self.estado = ""
        self.visto: Comprobante | None = None

    def tomar(self) -> Tarea | None:
        if self.estado:
            return None
        if self._intento:
            self._dormir(self._intento * ESPERA_S)
        self._intento += 1
        return Tarea(uuid4(), "", self._intento)

    def guardar(self, _: Tarea, _texto: str, visto: Comprobante) -> bool:
        self.estado, self.visto = "leido", visto
        return True

    def rechazar(self, _: Tarea) -> None:
        self.estado = "rechazado"

    def fallar(self, tarea: Tarea) -> None:
        if tarea.intento >= INTENTOS:
            self.estado = "error"


def medir(
    carpeta: Path,
    lote: list[Esperado],
    lector_para: Callable[[ColaDeUnArchivo, Callable[[str], bytes]], Lector],
    hoy: date,
    dormir: Callable[[float], None] = time.sleep,
    avisar: Callable[[str], None] = print,
) -> list[Lectura]:
    lecturas = []
    for n, esperado in enumerate(lote, 1):
        archivo = (carpeta / esperado.archivo).read_bytes()
        cola = ColaDeUnArchivo(dormir)
        lector = lector_para(cola, lambda _, contenido=archivo: contenido)
        inicio = time.monotonic()
        while lector.paso():
            pass
        # El servicio mira la cola cada PAUSA_S: es lo más que puede esperar un archivo.
        segundos = time.monotonic() - inicio + PAUSA_S
        campos = comparar(esperado.leido, cola.visto, hoy) if esperado.leido.tipo != "OTRO" else []
        lecturas.append(Lectura(esperado, cola.estado, segundos, campos))
        bien = sum(c.correcto for c in campos)
        avisar(
            f"{n}/{len(lote)} {esperado.archivo}: {cola.estado}, {_segundos(segundos)}"
            + (f", {bien} de {len(campos)} campos" if campos else "")
        )
    return lecturas


# Informe


def informe(lecturas: list[Lectura]) -> str:
    comprobantes = [x for x in lecturas if x.esperado.leido.tipo != "OTRO"]
    legibles = [x for x in comprobantes if x.esperado.legible]
    otros = [x for x in lecturas if x.esperado.leido.tipo == "OTRO"]
    campos = [c for x in legibles for c in x.campos]
    mal = [c for c in campos if not c.correcto]
    tiempos = sorted(x.segundos for x in comprobantes)
    a_tiempo = sum(x.estado == "leido" and x.segundos < LIMITE_S for x in comprobantes)
    proveedores = {_plano(x.esperado.leido.proveedor or "") for x in comprobantes} - {""}

    lineas = ["", "RESULTADO"]
    if campos:
        lineas += [
            _meta("Campos correctos (RNF-03)", len(campos) - len(mal), len(campos), META_CAMPOS),
            f"  De los {len(mal)} campos mal, {sum(c.marcado for c in mal)} quedaron marcados "
            "para revisar.",
        ]
    if comprobantes:
        p90 = tiempos[math.ceil(len(tiempos) * 0.9) - 1]
        lineas += [
            _meta("Listos en menos de 60 s (RNF-02)", a_tiempo, len(comprobantes), META_TIEMPO),
            f"  Mediana {_segundos(tiempos[len(tiempos) // 2])}, el 90% en {_segundos(p90)}, "
            f"el más lento {_segundos(tiempos[-1])}. De a uno y sin contar la subida.",
        ]
    if otros:
        bien = sum(x.estado == "rechazado" for x in otros)
        lineas.append(f"Archivos que no son comprobantes, rechazados: {bien} de {len(otros)}")
    if sin_leer := [x for x in legibles if x.estado != "leido"]:
        lineas.append("Legibles que no se leyeron: " + ", ".join(_nombre(x) for x in sin_leer))
    if borrosos := len(comprobantes) - len(legibles):
        lineas.append(f"Ilegibles, fuera de la cuenta de campos: {borrosos}")

    por_campo: dict[str, list[bool]] = defaultdict(list)
    for c in campos:
        por_campo[c.nombre.partition(": ")[2] or c.nombre].append(c.correcto)
    lineas += ["", "Por campo"]
    lineas += [f"  {n}: {_parte(sum(v), len(v))}" for n, v in por_campo.items()]
    lineas += ["", "Por comprobante, del peor al mejor"]
    lineas += [
        f"  {_nombre(x)}: {_parte(sum(c.correcto for c in x.campos), len(x.campos))}"
        for x in sorted(legibles, key=lambda x: sum(c.correcto for c in x.campos) / len(x.campos))
    ]
    if len(comprobantes) < LOTE_MINIMO or len(proveedores) < PROVEEDORES_MINIMOS:
        lineas += [
            "",
            f"OJO: el plan de pruebas pide al menos {LOTE_MINIMO} comprobantes de "
            f"{PROVEEDORES_MINIMOS} proveedores y hay {len(comprobantes)} de {len(proveedores)}. "
            "Este resultado no alcanza para dar por cumplidos los requisitos.",
        ]
    return "\n".join(lineas)


def _nombre(x: Lectura) -> str:
    return x.esperado.archivo


def _segundos(valor: float) -> str:
    return f"{valor:.1f} s".replace(".", ",")


def _parte(bien: int, total: int) -> str:
    # Hacia abajo: 89,96% no llega a 90%.
    return f"{math.floor(bien * 1000 / total) / 10:.1f}% ({bien} de {total})".replace(".", ",", 1)


def _meta(titulo: str, bien: int, total: int, meta: int) -> str:
    cumple = "cumple" if bien * 100 >= meta * total else "NO cumple"
    return f"{titulo}: {_parte(bien, total)}. Meta {meta}%: {cumple}."


def guardar_detalle(carpeta: Path, lecturas: list[Lectura]) -> None:
    _escribir(
        carpeta / RESULTADOS,
        ["archivo", "estado", "segundos", "campo", "esperado", "leido", "correcto", "marcado"],
        [
            [
                x.esperado.archivo,
                x.estado,
                f"{x.segundos:.1f}".replace(".", ","),
                c.nombre,
                c.esperado,
                c.leido,
                "sí" if c.correcto else "no",
                "sí" if c.marcado else "no",
            ]
            for x in lecturas
            for c in x.campos or [Campo("", "", "", False, False)]
        ],
    )


def revisar_destino(config: Config, ficticios: bool) -> None:
    """El texto de un comprobante real solo puede ir a DeepSeek (RNF-06)."""
    if config.ia_simulada or ficticios:
        return
    if urlparse(config.ia_url).hostname != IA_CON_CONTRATO:
        raise LoteInvalido(
            "la IA configurada no es la de DeepSeek y no puede recibir comprobantes reales. "
            "Si todos son inventados, agregá --ficticios"
        )
    if not config.ia_clave:
        raise LoteInvalido("falta la variable DEEPSEEK_API_KEY")


def main(argumentos: list[str] | None = None) -> int:
    opciones = argparse.ArgumentParser(prog="scandalo_ocr.medicion", description="Mide la lectura")
    opciones.add_argument("carpeta", type=Path, help="carpeta con los archivos y las planillas")
    opciones.add_argument("--plantilla", action="store_true", help="crea las planillas vacías")
    opciones.add_argument("--revisar", action="store_true", help="controla las planillas y termina")
    opciones.add_argument("--ficticios", action="store_true", help="todos son inventados")
    a = opciones.parse_args(argumentos)
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    logging.getLogger("scandalo_ocr.lector").setLevel(logging.WARNING)
    try:
        if not a.carpeta.is_dir():
            raise LoteInvalido("la carpeta no existe")
        if a.plantilla:
            print(f"Planillas creadas para {crear_plantilla(a.carpeta)} archivos.")
            return 0
        lote = leer_lote(a.carpeta)
        if a.revisar:
            print(f"Las planillas están bien: {len(lote)} archivos.")
            return 0
        config = Config.leer()
        revisar_destino(config, a.ficticios)
    except LoteInvalido as e:
        print(f"No se puede medir: {e}.", file=sys.stderr)
        return 2
    print("IA:", "simulada" if config.ia_simulada else config.ia_modelo)
    extractor, asistente = preparar_lectura(config)
    lecturas = medir(
        a.carpeta,
        lote,
        lambda cola, bajar: Lector(cola, bajar, extractor, asistente),
        hoy_argentina(),
    )
    guardar_detalle(a.carpeta, lecturas)
    print(informe(lecturas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
