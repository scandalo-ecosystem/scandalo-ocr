"""Ciclo del servicio: toma una tarea, la lee y guarda el resultado (CU-09, CU-24)."""

import logging
import threading
import time
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from scandalo_ocr.asistente import AsistenteIA, DeepSeekAdapter, IaNoDisponible
from scandalo_ocr.cola import CARTA, Cola, Tarea
from scandalo_ocr.config import Config
from scandalo_ocr.controles import controlar, controlar_carta
from scandalo_ocr.extractores import (
    ExtractorAutomatico,
    ExtractorImagen,
    ExtractorPdf,
    ExtractorTexto,
)
from scandalo_ocr.simulado import AsistenteSimulado

log = logging.getLogger(__name__)

PAUSA_S = 3
LETRAS_MINIMAS = 20
ARCHIVO_MAXIMO = 10 * 1024 * 1024


class Ilegible(Exception):
    """El archivo casi no tiene texto."""


class Almacen:
    """Descarga del bucket privado «comprobantes»."""

    def __init__(self, cliente: httpx.Client, url: str, clave: str) -> None:
        self._http = cliente
        self._url = url
        self._cabeceras = {"apikey": clave, "Authorization": f"Bearer {clave}"}

    def bajar(self, ruta: str) -> bytes:
        r = self._http.get(
            f"{self._url}/storage/v1/object/comprobantes/{ruta}",
            headers=self._cabeceras,
            timeout=30,
        )
        r.raise_for_status()
        if len(r.content) > ARCHIVO_MAXIMO:
            raise ValueError("el archivo supera los 10 MB")
        return r.content


def hoy_argentina() -> date:
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()


class Lector:
    def __init__(
        self,
        cola: Cola,
        bajar: Callable[[str], bytes],
        extractor: ExtractorTexto,
        asistente: AsistenteIA,
        hoy: Callable[[], date] = hoy_argentina,
    ) -> None:
        self._cola = cola
        self._bajar = bajar
        self._extractor = extractor
        self._asistente = asistente
        self._hoy = hoy

    def paso(self) -> bool:
        """Procesa una tarea. Devuelve False si no había ninguna."""
        tarea = self._cola.tomar()
        if tarea is None:
            return False
        inicio = time.monotonic()
        try:
            final = self._leer(tarea)
        except Exception as e:  # Lo que falle con un archivo no puede frenar a los demás.
            # Al log va el tipo de error y no el mensaje, que puede traer texto del comprobante.
            log.warning("Tarea %s, intento %d: falló (%s)", tarea.id, tarea.intento, _resumen(e))
            self._cola.fallar(tarea)
            return True
        log.info(
            "Tarea %s, intento %d: %s en %.1f s",
            tarea.id,
            tarea.intento,
            final,
            time.monotonic() - inicio,
        )
        return True

    def _leer(self, tarea: Tarea) -> str:
        texto = self._extractor.extraer(self._bajar(tarea.ruta))
        if sum(c.isalnum() for c in texto) < LETRAS_MINIMAS:
            raise Ilegible
        if tarea.tipo == CARTA:
            return self._leer_carta(tarea, texto)
        leido = self._asistente.leer_comprobante(texto)
        if leido.tipo == "OTRO":
            self._cola.rechazar(tarea)
            return "no es un comprobante"
        if not self._cola.guardar(tarea, texto, controlar(leido, self._hoy())):
            return "descartada, la tomó otro lector"
        return "por revisar"

    def _leer_carta(self, tarea: Tarea, texto: str) -> str:
        platos = controlar_carta(self._asistente.leer_carta(texto), texto)
        if not platos:
            self._cola.rechazar(tarea)
            return "no es una carta"
        if not self._cola.guardar_carta(tarea, texto, platos):
            return "descartada, la tomó otro lector"
        return f"carta con {len(platos)} platos"

    def correr(self, parar: threading.Event) -> None:
        """Termina la tarea en curso antes de salir. Sin tareas, espera unos segundos."""
        while not parar.is_set():
            try:
                hubo = self.paso()
            except Exception as e:  # Base caída: se sigue probando.
                log.error("No se pudo usar la cola (%s)", type(e).__name__)
                hubo = False
            if not hubo:
                parar.wait(PAUSA_S)
        self._cola.cerrar()


def _resumen(e: Exception) -> str:
    return str(e) if isinstance(e, IaNoDisponible) else type(e).__name__


def preparar_lectura(
    config: Config, cliente: httpx.Client | None = None
) -> tuple[ExtractorTexto, AsistenteIA]:
    """Lo que necesita leer un archivo, venga de la cola o de un lote para medir."""
    cliente = cliente or httpx.Client()
    imagen = ExtractorImagen()
    # Antes de tomar tareas: si no, la primera foto esperaría la carga de los modelos.
    imagen.preparar()
    asistente: AsistenteIA = (
        AsistenteSimulado()
        if config.ia_simulada
        else DeepSeekAdapter(cliente, config.ia_url, config.ia_modelo, config.ia_clave)
    )
    return ExtractorAutomatico(ExtractorPdf(), imagen), asistente


def armar(config: Config) -> Lector:
    cliente = httpx.Client()
    extractor, asistente = preparar_lectura(config, cliente)
    return Lector(
        Cola(config.db_url, config.db_usuario, config.db_contrasena),
        Almacen(cliente, config.supabase_url, config.supabase_clave).bajar,
        extractor,
        asistente,
    )
