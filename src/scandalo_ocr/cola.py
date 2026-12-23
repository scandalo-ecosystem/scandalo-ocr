"""La cola TAREAS_OCR y el guardado de lo leído (Productor-consumidor, Diseño 2.3)."""

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg

from scandalo_ocr.avisos import Aviso, aviso_de_error, aviso_de_lectura
from scandalo_ocr.controles import Comprobante, Plato

INTENTOS = 3
ESPERA_S = 30
"""Entre intentos: 30 segundos después del primero y 60 después del segundo."""
TRABADA_S = 300

NO_ES = "No parece una factura ni un remito"
SIN_PLATOS = "No encontramos platos en el archivo"
ILEGIBLE = "No pudimos leerlo"

CARTA = "MENU"


@dataclass(frozen=True)
class Tarea:
    id: UUID
    ruta: str
    intento: int
    tipo: str = "COMPROBANTE"
    """O «MENU», la carta del local (PC-6). No tiene un comprobante asociado."""


class Cola:
    """Usa una sola conexión y la abre de nuevo si se corta."""

    def __init__(self, url: str, usuario: str, contrasena: str) -> None:
        self._url = url
        self._acceso = {"user": usuario, "password": contrasena}
        self._con: psycopg.Connection[Any] | None = None

    @contextmanager
    def _transaccion(self) -> Iterator[psycopg.Connection[Any]]:
        if self._con is None or self._con.closed:
            # Sin sentencias preparadas: el pooler de Supabase no siempre las admite.
            self._con = psycopg.connect(
                self._url, connect_timeout=10, prepare_threshold=None, **self._acceso
            )
        try:
            with self._con.transaction():
                yield self._con
        except psycopg.OperationalError:
            self.cerrar()
            raise

    def cerrar(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    def tomar(self) -> Tarea | None:
        """Reserva la más antigua. SKIP LOCKED evita que dos lectores tomen la misma."""
        with self._transaccion() as con:
            # Se cortó en el último intento: ya no se reintenta.
            for (id_,) in con.execute(
                """select id from public.tareas_ocr
                   where estado = 'EN_PROCESO' and intentos >= %s
                   and updated_at < now() - make_interval(secs => %s)
                   for update skip locked""",
                (INTENTOS, TRABADA_S),
            ).fetchall():
                self._terminar(con, id_, "ERROR", ILEGIBLE)
            fila = con.execute(
                """update public.tareas_ocr
                   set estado = 'EN_PROCESO', intentos = intentos + 1, updated_at = now()
                   where id = (
                       select id from public.tareas_ocr
                       where intentos < %(maximo)s
                       and (estado = 'PENDIENTE'
                            and (intentos = 0 or updated_at
                                 < now() - intentos * make_interval(secs => %(espera)s))
                            or estado = 'EN_PROCESO'
                            and updated_at < now() - make_interval(secs => %(trabada)s))
                       order by created_at, id limit 1 for update skip locked)
                   returning id, ruta_archivo, intentos, tipo_documento""",
                {"maximo": INTENTOS, "espera": ESPERA_S, "trabada": TRABADA_S},
            ).fetchone()
        return Tarea(*fila) if fila else None

    def guardar(self, tarea: Tarea, texto: str, c: Comprobante) -> bool:
        """Todo o nada. Devuelve False si mientras tanto otro lector tomó la tarea."""
        with self._transaccion() as con:
            fila = self._propia(con, tarea)
            if fila is None:
                return False
            comprobante_id, negocio_id, tipo, proveedor_id = fila
            dudas = list(c.dudas)
            if tipo != c.tipo:
                dudas.append("tipo")
            if c.cuit:
                # Lo que eligió el usuario se respeta; si el CUIT es de otro, queda como duda.
                leido = con.execute(
                    """select id from public.proveedores
                       where negocio_id = %s and cuit = %s and activo""",
                    (negocio_id, c.cuit),
                ).fetchone()
                if proveedor_id is None:
                    proveedor_id = leido[0] if leido else None
                elif not leido or leido[0] != proveedor_id:
                    dudas.append("proveedor")
            con.execute(
                """update public.comprobantes
                   set tipo = %s, proveedor_id = %s, numero_comprobante = %s, fecha_emision = %s,
                       monto_total = %s, estado = 'POR_REVISAR'
                   where id = %s""",
                (c.tipo, proveedor_id, c.numero, c.fecha, c.total, comprobante_id),
            )
            con.execute(
                "delete from public.comprobante_items where comprobante_id = %s", (comprobante_id,)
            )
            for i, item in enumerate(c.items):
                con.execute(
                    """insert into public.comprobante_items
                       (id, comprobante_id, descripcion, cantidad, unidad, precio_unitario,
                        subtotal, dudoso)
                       values (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        id_ordenado(i),
                        comprobante_id,
                        item.descripcion,
                        item.cantidad,
                        item.unidad,
                        item.precio_unitario,
                        item.subtotal,
                        item.dudoso,
                    ),
                )
            resultado = {
                "proveedor": c.proveedor,
                "cuit": c.cuit or c.cuit_leido,
                "impuestos": None if c.impuestos is None else str(c.impuestos),
                "dudas": sorted(set(dudas)),
            }
            self._cerrar_leida(con, tarea.id, texto, resultado)
            self._avisar(con, negocio_id, comprobante_id, aviso_de_lectura(c))
        return True

    def guardar_carta(self, tarea: Tarea, texto: str, platos: list[Plato]) -> bool:
        """Deja los platos para que el Dueño los revise: acá no se crea ninguno (PC-6)."""
        resultado = {
            "platos": [
                {
                    "nombre": p.nombre,
                    "categoria": p.categoria,
                    "precio": None if p.precio is None else str(p.precio),
                    "dudoso": p.dudoso,
                }
                for p in platos
            ]
        }
        with self._transaccion() as con:
            if self._propia(con, tarea) is None:
                return False
            self._cerrar_leida(con, tarea.id, texto, resultado)
        return True

    @staticmethod
    def _cerrar_leida(
        con: psycopg.Connection[Any], id_: UUID, texto: str, resultado: dict[str, Any]
    ) -> None:
        con.execute(
            """update public.tareas_ocr
               set estado = 'TERMINADA', texto_extraido = %s, resultado = %s, error = null,
                   updated_at = now()
               where id = %s""",
            # PostgreSQL no guarda el carácter nulo.
            (texto.replace("\x00", ""), json.dumps(resultado, ensure_ascii=False), id_),
        )

    def rechazar(self, tarea: Tarea) -> None:
        """No es una factura ni un remito, o no es una carta: no se reintenta (ID-2.1, PC-6)."""
        with self._transaccion() as con:
            if self._propia(con, tarea):
                motivo = SIN_PLATOS if tarea.tipo == CARTA else NO_ES
                self._terminar(con, tarea.id, "TERMINADA", motivo)

    def fallar(self, tarea: Tarea) -> None:
        """Vuelve a la cola o, en el último intento, queda con error (ID-2.2)."""
        with self._transaccion() as con:
            if not self._propia(con, tarea):
                return
            if tarea.intento >= INTENTOS:
                self._terminar(con, tarea.id, "ERROR", ILEGIBLE)
            else:
                con.execute(
                    """update public.tareas_ocr set estado = 'PENDIENTE', updated_at = now()
                       where id = %s""",
                    (tarea.id,),
                )

    @staticmethod
    def _propia(con: psycopg.Connection[Any], tarea: Tarea) -> tuple[Any, ...] | None:
        """Comprobante de la tarea, si el intento sigue siendo el de este lector.

        De una carta, solo el identificador de la tarea.
        """
        if tarea.tipo == CARTA:
            return con.execute(
                """select id from public.tareas_ocr
                   where id = %s and estado = 'EN_PROCESO' and intentos = %s for update""",
                (tarea.id, tarea.intento),
            ).fetchone()
        return con.execute(
            """select c.id, c.negocio_id, c.tipo, c.proveedor_id
               from public.tareas_ocr t join public.comprobantes c on c.tarea_ocr_id = t.id
               where t.id = %s and t.estado = 'EN_PROCESO' and t.intentos = %s
               and c.estado = 'EN_PROCESO'
               for update""",
            (tarea.id, tarea.intento),
        ).fetchone()

    @staticmethod
    def _terminar(con: psycopg.Connection[Any], id_: UUID, estado: str, motivo: str) -> None:
        con.execute(
            """update public.tareas_ocr set estado = %s, error = %s, updated_at = now()
               where id = %s""",
            (estado, motivo, id_),
        )
        # De una carta no hay comprobante, y tampoco aviso: el Menú muestra cómo va (PC-6).
        fila = con.execute(
            """update public.comprobantes set estado = 'CON_ERROR'
               where tarea_ocr_id = %s and estado = 'EN_PROCESO' returning negocio_id, id""",
            (id_,),
        ).fetchone()
        if fila:
            Cola._avisar(con, *fila, aviso_de_error(no_es=motivo == NO_ES))

    @staticmethod
    def _avisar(
        con: psycopg.Connection[Any], negocio_id: UUID, comprobante_id: UUID, a: Aviso
    ) -> None:
        """Una sola alerta abierta por comprobante; la cierra el backend (CU-09, AN-1)."""
        con.execute(
            """insert into public.alertas as a
               (negocio_id, tipo_alerta, nivel_severidad, titulo, mensaje, entidad_tipo, entidad_id)
               values (%s, 'OCR_PENDIENTE', %s, %s, %s, 'COMPROBANTE', %s)
               on conflict (negocio_id, tipo_alerta, entidad_id) where not resuelta do update
               set nivel_severidad = excluded.nivel_severidad, titulo = excluded.titulo,
                   mensaje = excluded.mensaje, leida = false, created_at = excluded.created_at""",
            (negocio_id, a.severidad, a.titulo, a.mensaje, comprobante_id),
        )


def id_ordenado(posicion: int) -> UUID:
    """UUID versión 7: al ordenar por id, los ítems quedan como en el papel."""
    valor = (time.time_ns() // 1_000_000) << 80 | 0x7 << 76 | (posicion & 0xFFF) << 64
    return UUID(int=valor | 0b10 << 62 | int.from_bytes(os.urandom(8)) >> 2)
