"""La cola con PostgreSQL de verdad y las migraciones del backend (ID-2, ID-2.1, ID-2.2, PC-6)."""

import os
import threading
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer

from scandalo_ocr.asistente import CartaLeida, IaNoDisponible, Leido
from scandalo_ocr.cola import ILEGIBLE, NO_ES, SIN_PLATOS, Cola
from scandalo_ocr.lector import Lector
from scandalo_ocr.simulado import AsistenteSimulado

ESQUEMA = Path(__file__).parent / "esquema.sql"
MIGRACIONES = Path(__file__).parents[2] / "scandalo-backend/src/main/resources/db/migration"
USUARIO = UUID(int=1)


@pytest.fixture(scope="session")
def servidor():
    with PostgresContainer("postgres:17-alpine", driver=None) as pg:
        with psycopg.connect(pg.get_connection_url(), autocommit=True) as con:
            con.execute("create role scandalo_ocr login password 'local' bypassrls")
            con.execute(ESQUEMA.read_text(encoding="utf-8"))
        yield pg


@pytest.fixture
def db(servidor):
    with psycopg.connect(servidor.get_connection_url(), autocommit=True) as con:
        con.execute("truncate public.negocios, public.usuarios cascade")
        yield con


@pytest.fixture
def cola(servidor):
    c = nueva_cola(servidor)
    yield c
    c.cerrar()


def nueva_cola(servidor):
    url = f"postgresql://{servidor.get_container_host_ip()}:{servidor.get_exposed_port(5432)}/test"
    return Cola(url, "scandalo_ocr", "local")


@pytest.fixture
def negocio(db):
    db.execute(
        """insert into public.usuarios (id, email, nombre, consentimiento_at)
           values (%s, 'prueba@example.com', 'Prueba', now())""",
        (USUARIO,),
    )
    return nuevo_negocio(db)


def nuevo_negocio(db):
    return db.execute(
        """insert into public.negocios (nombre, tipo_rubro, plan)
           values ('Bar', 'BAR', 'BASICO') returning id"""
    ).fetchone()[0]


def proveedor(db, negocio, cuit, activo=True):
    return db.execute(
        """insert into public.proveedores (negocio_id, razon_social, cuit, activo)
           values (%s, 'P', %s, %s) returning id""",
        (negocio, cuit, activo),
    ).fetchone()[0]


def cargar(db, negocio, tipo="FACTURA", proveedor_id=None, documento="COMPROBANTE"):
    ruta = f"{negocio}/{uuid4()}.pdf"
    tarea = db.execute(
        """insert into public.tareas_ocr (negocio_id, usuario_id, tipo_documento, ruta_archivo)
           values (%s, %s, %s, %s) returning id""",
        (negocio, USUARIO, documento, ruta),
    ).fetchone()[0]
    if documento == "MENU":
        return tarea
    db.execute(
        """insert into public.comprobantes
           (negocio_id, tipo, proveedor_id, estado, origen, ruta_archivo, tarea_ocr_id)
           values (%s, %s, %s, 'EN_PROCESO', 'OCR', %s, %s)""",
        (negocio, tipo, proveedor_id, ruta, tarea),
    )
    return tarea


def tarea(db, id_):
    return db.execute(
        "select estado, intentos, error, resultado from public.tareas_ocr where id = %s", (id_,)
    ).fetchone()


def comprobante(db, id_):
    return db.execute(
        """select estado, tipo, proveedor_id, numero_comprobante, fecha_emision, monto_total
           from public.comprobantes where tarea_ocr_id = %s""",
        (id_,),
    ).fetchone()


def envejecer(db, segundos):
    db.execute(
        "update public.tareas_ocr set updated_at = updated_at - make_interval(secs => %s)",
        (segundos,),
    )


def alertas(db):
    return db.execute(
        """select nivel_severidad, titulo, mensaje from public.alertas
           where tipo_alerta = 'OCR_PENDIENTE' and entidad_tipo = 'COMPROBANTE' and not resuelta
           and entidad_id in (select id from public.comprobantes c
                              where c.negocio_id = alertas.negocio_id)"""
    ).fetchall()


class Fijo:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos = 0

    def leer_comprobante(self, _):
        self.pedidos += 1
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        if isinstance(r, Exception):
            raise r
        return r

    leer_carta = leer_comprobante


class Texto:
    def __init__(self, texto="FACTURA A 0003-00012345 con sus renglones"):
        self.texto = texto

    def extraer(self, _):
        return self.texto


def lector(cola, asistente=None, texto=None):
    return Lector(
        cola,
        lambda _: b"",
        texto or Texto(),
        asistente or AsistenteSimulado(),
        lambda: date(2026, 12, 22),
    )


def test_deja_el_comprobante_por_revisar_con_sus_datos(db, cola, negocio):
    id_ = cargar(db, negocio)

    assert lector(cola).paso()

    assert comprobante(db, id_) == (
        "POR_REVISAR",
        "FACTURA",
        None,
        "0003-00012345",
        date(2026, 12, 15),
        D("341499.51"),
    )
    estado, intentos, error, resultado = tarea(db, id_)
    assert (estado, intentos, error) == ("TERMINADA", 1, None)
    assert resultado["proveedor"] == "DISTRIBUIDORA EJEMPLO S.A."
    assert resultado["dudas"] == ["cuit"]  # el de la muestra es inventado
    items = db.execute(
        """select descripcion, cantidad, unidad, precio_unitario, subtotal, dudoso
           from public.comprobante_items order by id"""
    ).fetchall()
    assert len(items) == 6
    assert items[0] == ("Harina 000 x 25 kg", D(100), "KG", D(740), D(74000), False)
    assert items[-1][0] == "Sal fina x 1 kg"
    # AN-1
    assert alertas(db) == [
        (
            "INFO",
            "Factura 0003-00012345 lista para revisar",
            "DISTRIBUIDORA EJEMPLO S.A. 6 ítems leídos.",
        )
    ]
    assert not lector(cola).paso()


CUIT = "30-71234567-1"


@pytest.mark.parametrize(
    "caso", ["por cuit", "inactivo", "otro negocio", "elegido", "elegido otro"]
)
def test_proveedor(db, cola, negocio, caso):
    otro = nuevo_negocio(db)
    duenio = otro if caso == "otro negocio" else negocio
    p = proveedor(db, duenio, CUIT, activo=caso != "inactivo")
    elegido = {"elegido": p, "elegido otro": proveedor(db, negocio, "30-70000000-7")}.get(caso)
    id_ = cargar(db, negocio, proveedor_id=elegido)

    lector(cola, Fijo(Leido(tipo="FACTURA", proveedor="P", cuit=CUIT))).paso()

    esperado = {"por cuit": p, "inactivo": None, "otro negocio": None}.get(caso, elegido)
    assert comprobante(db, id_)[2] == esperado
    assert ("proveedor" in tarea(db, id_)[3]["dudas"]) == (caso == "elegido otro")


def test_vale_el_tipo_leido_y_queda_en_duda(db, cola, negocio):
    id_ = cargar(db, negocio, tipo="REMITO")
    lector(cola).paso()
    assert comprobante(db, id_)[1] == "FACTURA"
    assert "tipo" in tarea(db, id_)[3]["dudas"]


def test_no_es_una_factura_ni_un_remito(db, cola, negocio):
    """CP-04.3"""
    id_ = cargar(db, negocio)
    ia = Fijo(Leido(tipo="OTRO"))

    lector(cola, ia).paso()

    assert comprobante(db, id_)[0] == "CON_ERROR"
    assert tarea(db, id_)[:3] == ("TERMINADA", 1, NO_ES)
    assert alertas(db) == [
        (
            "WARNING",
            "Un archivo no parece una factura ni un remito",
            "Descartalo o cargalo a mano.",
        )
    ]
    envejecer(db, 3600)
    assert not lector(cola, ia).paso()


def test_ia_no_disponible_en_tres_intentos(db, cola, negocio):
    """CP-04.4"""
    id_ = cargar(db, negocio)
    ia = Fijo(IaNoDisponible("503"))
    l_ = lector(cola, ia)

    assert l_.paso()
    assert tarea(db, id_)[:2] == ("PENDIENTE", 1)
    assert not l_.paso()  # todavía no pasaron 30 segundos
    envejecer(db, 31)
    assert l_.paso()
    envejecer(db, 31)
    assert not l_.paso()  # el segundo reintento espera 60
    assert alertas(db) == []
    envejecer(db, 31)
    assert l_.paso()

    assert ia.pedidos == 3
    assert [a[:2] for a in alertas(db)] == [("WARNING", "No pudimos leer un comprobante")]
    assert tarea(db, id_)[:3] == ("ERROR", 3, ILEGIBLE)
    assert comprobante(db, id_)[0] == "CON_ERROR"
    envejecer(db, 3600)
    assert not l_.paso()


def test_se_recupera_en_el_segundo_intento(db, cola, negocio):
    id_ = cargar(db, negocio)
    l_ = lector(cola, Fijo(IaNoDisponible("503"), Leido(tipo="FACTURA")))
    l_.paso()
    envejecer(db, 31)
    l_.paso()
    assert comprobante(db, id_)[0] == "POR_REVISAR"


def test_archivo_sin_texto_se_reintenta_sin_llamar_a_la_ia(db, cola, negocio):
    id_ = cargar(db, negocio)
    ia = Fijo(Leido(tipo="FACTURA"))
    lector(cola, ia, Texto(". . -")).paso()
    assert (tarea(db, id_)[0], ia.pedidos) == ("PENDIENTE", 0)


def test_retoma_la_tarea_de_un_servicio_que_se_corto(db, cola, negocio):
    id_ = cargar(db, negocio)
    vieja = cola.tomar()
    assert cola.tomar() is None
    envejecer(db, 301)

    assert lector(cola).paso()

    assert (comprobante(db, id_)[0], tarea(db, id_)[1]) == ("POR_REVISAR", 2)
    # El que se había demorado ya no puede escribir ni duplicar los ítems.
    cola.fallar(vieja)
    cola.rechazar(vieja)
    assert comprobante(db, id_)[0] == "POR_REVISAR"
    assert db.execute("select count(*) from public.comprobante_items").fetchone() == (6,)


def test_se_corto_en_el_ultimo_intento(db, cola, negocio):
    id_ = cargar(db, negocio)
    for _ in range(3):
        cola.tomar()
        envejecer(db, 301)
    assert cola.tomar() is None
    assert tarea(db, id_)[:3] == ("ERROR", 3, ILEGIBLE)
    assert comprobante(db, id_)[0] == "CON_ERROR"
    assert len(alertas(db)) == 1


def test_releido_no_repite_la_alerta(db, cola, negocio):
    """AN-1"""
    id_ = cargar(db, negocio)
    lector(cola, Fijo(Leido(tipo="OTRO"))).paso()
    db.execute("update public.alertas set leida = true")
    db.execute(
        "update public.tareas_ocr set estado = 'PENDIENTE', intentos = 0 where id = %s", (id_,)
    )
    db.execute("update public.comprobantes set estado = 'EN_PROCESO'")
    lector(cola).paso()
    assert [a[0] for a in alertas(db)] == ["INFO"]
    assert db.execute("select count(*), bool_or(leida) from public.alertas").fetchone() == (
        1,
        False,
    )


def test_dos_lectores_no_toman_la_misma_tarea(db, servidor, negocio):
    esperadas = {cargar(db, negocio) for _ in range(20)}
    tomadas, candado = [], threading.Lock()

    def tomar_todas():
        c = nueva_cola(servidor)
        while t := c.tomar():
            with candado:
                tomadas.append(t.id)
        c.cerrar()

    hilos = [threading.Thread(target=tomar_todas) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(tomadas) == 20
    assert set(tomadas) == esperadas


def test_toma_primero_la_mas_antigua(db, cola, negocio):
    nueva, vieja = cargar(db, negocio), cargar(db, negocio)
    db.execute(
        "update public.tareas_ocr set created_at = now() - interval '1 hour' where id = %s",
        (vieja,),
    )
    assert [cola.tomar().id, cola.tomar().id, cola.tomar()] == [vieja, nueva, None]


CARTA = Texto("BODEGÓN EJEMPLO\nProvoleta | $ 8.500 | Flan casero | $ 4.500")


def test_deja_la_carta_por_revisar_sin_crear_platos(db, cola, negocio):
    """PC-6"""
    factura = cargar(db, negocio)
    id_ = cargar(db, negocio, documento="MENU")
    db.execute("update public.tareas_ocr set created_at = '2026-01-01' where id = %s", (id_,))

    assert lector(cola, texto=CARTA).paso()

    estado, intentos, error, resultado = tarea(db, id_)
    assert (estado, intentos, error) == ("TERMINADA", 1, None)
    assert resultado["platos"][0] == {
        "nombre": "Provoleta",
        "categoria": "ENTRADAS",
        "precio": "8500.00",
        "dudoso": False,
    }
    assert resultado["platos"][-2] == {
        "nombre": "Pesca del día",
        "categoria": "PRINCIPALES",
        "precio": None,
        "dudoso": True,
    }
    assert db.execute("select count(*) from public.platos").fetchone() == (0,)
    assert db.execute("select count(*) from public.alertas").fetchone() == (0,)
    assert comprobante(db, factura)[0] == "EN_PROCESO"


def test_archivo_sin_platos(db, cola, negocio):
    id_ = cargar(db, negocio, documento="MENU")
    lector(cola, Fijo(CartaLeida(secciones=[]))).paso()
    assert tarea(db, id_)[:3] == ("TERMINADA", 1, SIN_PLATOS)


def test_carta_que_no_se_puede_leer(db, cola, negocio):
    id_ = cargar(db, negocio, documento="MENU")
    l_ = lector(cola, Fijo(IaNoDisponible("503")))
    for _ in range(3):
        assert l_.paso()
        envejecer(db, 61)
    assert tarea(db, id_)[:3] == ("ERROR", 3, ILEGIBLE)


def test_carta_descartada_o_retomada_mientras_se_leia(db, cola, negocio):
    id_ = cargar(db, negocio, documento="MENU")
    vieja = cola.tomar()
    envejecer(db, 301)
    assert lector(cola, texto=CARTA).paso()
    assert not cola.guardar_carta(vieja, "x", [])
    cola.fallar(vieja)
    cola.rechazar(vieja)
    assert tarea(db, id_)[:3] == ("TERMINADA", 2, None)


def test_descartado_mientras_se_leia(db, cola, negocio):
    id_ = cargar(db, negocio)

    class Borra(Texto):
        def extraer(self, _):
            db.execute("delete from public.comprobantes where tarea_ocr_id = %s", (id_,))
            db.execute("delete from public.tareas_ocr where id = %s", (id_,))
            return self.texto

    assert lector(cola, texto=Borra()).paso()
    assert db.execute("select count(*) from public.comprobante_items").fetchone() == (0,)


def test_sigue_si_eliminan_el_negocio_mientras_leia(db, cola, negocio):
    """SG-7. El resultado se descarta y la tarea de otro negocio se lee igual."""
    cargar(db, negocio)
    otro = cargar(db, nuevo_negocio(db))

    class Elimina(Texto):
        def extraer(self, _):
            db.execute("delete from public.comprobantes where negocio_id = %s", (negocio,))
            db.execute("delete from public.tareas_ocr where negocio_id = %s", (negocio,))
            db.execute("delete from public.negocios where id = %s", (negocio,))
            return self.texto

    assert lector(cola, texto=Elimina()).paso()
    assert db.execute("select count(*) from public.alertas").fetchone() == (0,)
    assert lector(cola).paso()
    assert tarea(db, otro)[0] == "TERMINADA"


def test_el_log_no_lleva_el_texto_leido(db, cola, negocio, caplog):
    cargar(db, negocio)
    lector(cola, Fijo(ValueError("DISTRIBUIDORA PRIVADA"))).paso()
    assert "ValueError" in caplog.text
    assert "PRIVADA" not in caplog.text


def test_se_reconecta_si_se_corta_la_base(db, cola, negocio):
    cargar(db, negocio)
    cola.tomar()
    db.execute(
        """select pg_terminate_backend(pid) from pg_stat_activity
           where usename = 'scandalo_ocr'"""
    )
    with pytest.raises(psycopg.OperationalError):
        cola.tomar()
    assert cola.tomar() is None


@pytest.mark.parametrize(
    "consulta",
    [
        "select * from public.usuarios",
        "select * from public.ingredientes",
        "delete from public.comprobantes",
        "delete from public.alertas",
        "update public.proveedores set razon_social = 'x'",
    ],
)
def test_el_rol_no_puede_tocar_lo_que_no_necesita(cola, consulta):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), cola._transaccion() as con:
        con.execute(consulta)


@pytest.mark.skipif(
    "CI" in os.environ or not MIGRACIONES.exists(), reason="el backend está en otro repositorio"
)
def test_el_esquema_es_el_del_backend():
    assert ESQUEMA.read_text(encoding="utf-8") == esquema_del_backend()


def esquema_del_backend():
    archivos = sorted(MIGRACIONES.glob("V*.sql"), key=lambda a: int(a.name[1:].split("__")[0]))
    return "\n".join(a.read_text(encoding="utf-8") for a in archivos)


if __name__ == "__main__":
    ESQUEMA.write_text(esquema_del_backend(), encoding="utf-8", newline="\n")
