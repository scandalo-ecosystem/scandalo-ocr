"""El programa que mide la lectura contra las respuestas correctas (RNF-02, RNF-03, RNF-06)."""

import csv
from datetime import date
from decimal import Decimal as D

import pytest

from scandalo_ocr import medicion
from scandalo_ocr.asistente import IaNoDisponible, ItemLeido, Leido
from scandalo_ocr.config import Config
from scandalo_ocr.controles import controlar
from scandalo_ocr.lector import Lector
from scandalo_ocr.medicion import (
    Campo,
    Esperado,
    Lectura,
    LoteInvalido,
    comparar,
    crear_plantilla,
    informe,
    leer_lote,
    main,
    medir,
    revisar_destino,
)

HOY = date(2026, 12, 28)
ENCABEZADO = "archivo;legible;tipo;proveedor;cuit;numero;fecha;impuestos;total\n"
COLUMNAS = (
    "archivo;descripcion;cantidad;unidad;contenido;unidad_contenido;precio_unitario;subtotal\n"
)
FACTURA = "a.pdf;Sí;factura;Láctea S.A.;30-71234567-1;0003-00000012;05/12/2026;2.100,00;12.100,00\n"
HARINA = "a.pdf;Harina x 25 kg;4;unidad;25;kg;2.500,00;10.000,00\n"


def lote(carpeta, comprobantes=FACTURA, renglones=HARINA, codificacion="utf-8-sig"):
    (carpeta / "a.pdf").write_bytes(b"%PDF-")
    (carpeta / "comprobantes.csv").write_text(ENCABEZADO + comprobantes, codificacion)
    (carpeta / "renglones.csv").write_text(COLUMNAS + renglones, codificacion)
    return carpeta


def factura(**cambios):
    datos = {
        "tipo": "FACTURA",
        "proveedor": "Láctea S.A.",
        "cuit": "30-71234567-1",
        "numero": "0003-00000012",
        "fecha": "2026-12-05",
        "impuestos": D(2100),
        "total": D(12100),
        "items": [harina()],
    }
    return Leido(**datos | cambios)


def harina(**cambios):
    datos = {
        "descripcion": "Harina x 25 kg",
        "cantidad": D(4),
        "unidad": "UNIDAD",
        "contenido": D(25),
        "unidad_contenido": "KG",
        "precio_unitario": D(2500),
        "subtotal": D(10000),
    }
    return ItemLeido(**datos | cambios)


def errores(papel, leido):
    return {c.nombre for c in comparar(papel, controlar(leido, HOY), HOY) if not c.correcto}


# Planillas


@pytest.mark.parametrize("codificacion", ["utf-8-sig", "utf-8", "cp1252"])
def test_lee_las_planillas_como_las_guarda_excel(tmp_path, codificacion):
    (leida,) = leer_lote(lote(tmp_path, codificacion=codificacion))
    assert (leida.archivo, leida.legible, leida.leido) == ("a.pdf", True, factura())


def test_admite_comas_como_separador(tmp_path):
    lote(tmp_path)
    for nombre in ["comprobantes.csv", "renglones.csv"]:
        with (tmp_path / nombre).open(encoding="utf-8-sig", newline="") as f:
            filas = list(csv.reader(f, delimiter=";"))
        with (tmp_path / nombre).open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(filas)
    assert leer_lote(tmp_path)[0].leido == factura()


@pytest.mark.parametrize(
    ("viejo", "nuevo", "mensaje"),
    [
        ("factura", "ticket", "fila 2: tipo"),
        ("Sí", "", "legible"),
        ("05/12/2026", "2026-12-05", "día/mes/año"),
        ("12.100,00", "12100.00", "total tiene que ser un número"),
        ("30-71234567-1", "3,07123E+10", "Excel cambió el cuit"),
        ("a.pdf", "b.pdf", "no está el archivo"),
        ("a.pdf", "../a.pdf", "no está el archivo"),
        (FACTURA, FACTURA * 2, "repetido"),
        (FACTURA, "", "no tiene comprobantes"),
    ],
)
def test_dice_donde_esta_mal_la_planilla(tmp_path, viejo, nuevo, mensaje):
    with pytest.raises(LoteInvalido, match=mensaje):
        leer_lote(lote(tmp_path, FACTURA.replace(viejo, nuevo)))


@pytest.mark.parametrize(
    ("renglones", "mensaje"),
    [
        ("", "no tiene renglones"),
        ("a.pdf;;;;;;;\n", "no tiene renglones"),
        (HARINA.replace(";unidad;", ";bolsa;"), "unidad tiene que ser"),
        (HARINA + HARINA.replace("a.pdf", "z.pdf"), "«z.pdf» no está en comprobantes.csv"),
    ],
)
def test_dice_que_renglon_esta_mal(tmp_path, renglones, mensaje):
    with pytest.raises(LoteInvalido, match=mensaje):
        leer_lote(lote(tmp_path, renglones=renglones))


def test_planilla_ausente_o_sin_una_columna(tmp_path):
    with pytest.raises(LoteInvalido, match="--plantilla"):
        leer_lote(tmp_path)
    lote(tmp_path)
    (tmp_path / "renglones.csv").write_text("archivo;descripcion\n", "utf-8")
    with pytest.raises(LoteInvalido, match="faltan las columnas cantidad"):
        leer_lote(tmp_path)


def test_archivo_de_mas_de_10_mb(tmp_path, monkeypatch):
    monkeypatch.setattr(medicion, "ARCHIVO_MAXIMO", 2)
    with pytest.raises(LoteInvalido, match="10 MB"):
        leer_lote(lote(tmp_path))


def test_la_plantilla_trae_los_archivos_y_no_pisa_lo_cargado(tmp_path):
    with pytest.raises(LoteInvalido, match="no tiene archivos"):
        crear_plantilla(tmp_path)
    for nombre in ["b.JPG", "a.pdf", "notas.txt"]:
        (tmp_path / nombre).write_bytes(b"x")
    assert crear_plantilla(tmp_path) == 2
    lineas = (tmp_path / "comprobantes.csv").read_text("utf-8-sig").splitlines()
    assert lineas == [ENCABEZADO.strip(), "a.pdf;;;;;;;;", "b.JPG;;;;;;;;"]
    with pytest.raises(LoteInvalido, match="ya existe"):
        crear_plantilla(tmp_path)


# Comparación


def test_todo_bien_leido():
    campos = comparar(factura(), controlar(factura(), HOY), HOY)
    assert len(campos) == 12
    assert all(c.correcto for c in campos)


def test_no_son_errores_las_diferencias_de_escritura():
    leido = factura(
        proveedor="LACTEA SA",
        cuit="30712345671",
        numero="3-12",
        items=[harina(descripcion="HARINA X 25KG")],
    )
    assert errores(factura(), leido) == set()


def test_sin_impuestos_es_lo_mismo_que_cero():
    assert errores(factura(impuestos=None), factura(impuestos=D(0))) == set()


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"tipo": "REMITO"}, "tipo"),
        ({"proveedor": "Lácteo S.A."}, "proveedor"),
        ({"cuit": "30-71234567-2"}, "cuit"),
        ({"numero": "0003-00000013"}, "numero"),
        ({"fecha": "2026-12-06"}, "fecha"),
        ({"total": D(12101)}, "total"),
        ({"total": None}, "total"),
        ({"impuestos": None}, "impuestos"),
    ],
)
def test_encuentra_el_campo_mal_leido(cambio, campo):
    assert errores(factura(), factura(**cambio)) == {campo}


def test_un_dato_que_no_esta_en_el_papel_es_un_error():
    assert errores(factura(cuit=None), factura()) == {"cuit"}


def test_dice_si_el_error_quedo_marcado():
    leido = factura(items=[harina(cantidad=D(9))], numero="0003-00000013")
    mal = {c.nombre: c.marcado for c in comparar(factura(), controlar(leido, HOY), HOY)}
    assert mal["renglón 1: cantidad"]
    assert not mal["numero"]


def test_empareja_los_renglones_aunque_falte_uno_o_cambie_el_orden():
    aceite = harina(descripcion="Aceite de girasol", contenido=None, unidad_contenido=None)
    sal = harina(descripcion="Sal fina", contenido=None, unidad_contenido=None)
    papel = factura(items=[harina(), aceite, sal])
    assert errores(papel, factura(items=[sal, harina(), aceite])) == set()
    assert errores(papel, factura(items=[aceite, sal])) == {
        f"renglón 1: {c}"
        for c in ["descripcion", "cantidad", "unidad", "precio_unitario", "subtotal"]
    }


def test_un_renglon_inventado_suma_errores():
    papel = factura()
    leido = factura(items=[harina(), harina(descripcion="Zzz", cantidad=D(1), subtotal=D(7))])
    assert len([n for n in errores(papel, leido) if n.startswith("renglón 2")]) == 5


def test_sin_lectura_estan_mal_todos_los_campos():
    campos = comparar(factura(), None, HOY)
    assert len(campos) == 12
    assert not any(c.correcto or c.marcado for c in campos)


# Lote


class Ia:
    def __init__(self, *respuestas):
        self._respuestas = list(respuestas)

    def leer_comprobante(self, _):
        r = self._respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class Texto:
    def extraer(self, _):
        return "texto suficiente para no ser ilegible"


def leer(carpeta, ia, esperados):
    esperas, avisos = [], []
    lecturas = medir(
        carpeta,
        esperados,
        lambda cola, bajar: Lector(cola, bajar, Texto(), ia, lambda: HOY),
        HOY,
        esperas.append,
        avisos.append,
    )
    return lecturas, esperas, avisos


def test_reintenta_con_las_esperas_de_la_cola(tmp_path):
    esperados = leer_lote(lote(tmp_path))
    ia = Ia(IaNoDisponible("x"), IaNoDisponible("x"), factura())
    (lectura,), esperas, avisos = leer(tmp_path, ia, esperados)
    assert (lectura.estado, esperas) == ("leido", [30, 60])
    assert lectura.segundos >= 3
    assert "12 de 12 campos" in avisos[0]


def test_tres_fallas_son_un_error_y_un_rechazo_no_se_reintenta(tmp_path):
    esperados = leer_lote(lote(tmp_path)) * 2
    ia = Ia(*[IaNoDisponible("x")] * 3, Leido(tipo="OTRO"))
    lecturas, _, _ = leer(tmp_path, ia, esperados)
    assert [x.estado for x in lecturas] == ["error", "rechazado"]
    assert not any(c.correcto for x in lecturas for c in x.campos)


def lectura(bien=9, mal=1, *, tipo="FACTURA", legible=True, estado="leido", segundos=10.0, n=1):
    leido = Leido(tipo=tipo, proveedor=f"P{n}")
    campos = [Campo("total", "1", "1", True, False)] * bien
    campos += [Campo("renglón 1: cantidad", "1", "2", False, True)] * mal
    return Lectura(Esperado(f"{n}.pdf", legible, leido), estado, segundos, campos)


def test_informe_de_un_lote_que_cumple():
    texto = informe([lectura(n=n % 5) for n in range(50)])
    assert "Campos correctos (RNF-03): 90,0% (450 de 500). Meta 90%: cumple." in texto
    assert "60 s (RNF-02): 100,0% (50 de 50). Meta 90%: cumple." in texto
    assert "De los 50 campos mal, 50 quedaron marcados" in texto
    assert "cantidad: 0,0% (0 de 50)" in texto
    assert "OJO" not in texto


def test_informe_no_redondea_hacia_la_meta():
    texto = informe([lectura(bien=8999, mal=1001)])
    assert "89,9% (8999 de 10000). Meta 90%: NO cumple." in texto


def test_informe_aparta_ilegibles_y_lo_que_no_es_comprobante():
    texto = informe(
        [
            lectura(10, 0, n=1),
            lectura(0, 10, n=2, legible=False),
            lectura(0, 10, n=3, estado="error", segundos=99),
            lectura(0, 0, n=4, tipo="OTRO", estado="rechazado"),
        ]
    )
    assert "50,0% (10 de 20)" in texto
    assert "66,6% (2 de 3)" in texto
    assert "rechazados: 1 de 1" in texto
    assert "Legibles que no se leyeron: 3.pdf" in texto
    assert "Ilegibles, fuera de la cuenta de campos: 1" in texto
    assert "hay 3 de 3" in texto


# Programa


@pytest.fixture(autouse=True)
def sin_ia(monkeypatch):
    for variable in ["ASISTENTE_IA", "DEEPSEEK_URL", "DEEPSEEK_API_KEY"]:
        monkeypatch.delenv(variable, raising=False)


def test_un_comprobante_real_solo_va_a_deepseek():
    otra = Config.leer({"DEEPSEEK_URL": "https://openrouter.ai/api/v1", "DEEPSEEK_API_KEY": "x"})
    parecida = Config.leer({"DEEPSEEK_URL": "https://api.deepseek.com.ar", "DEEPSEEK_API_KEY": "x"})
    for config in [otra, parecida]:
        with pytest.raises(LoteInvalido, match="no puede recibir comprobantes reales"):
            revisar_destino(config, ficticios=False)
        revisar_destino(config, ficticios=True)
    revisar_destino(Config.leer({"DEEPSEEK_API_KEY": "x"}), ficticios=False)
    with pytest.raises(LoteInvalido, match="DEEPSEEK_API_KEY"):
        revisar_destino(Config.leer({}), ficticios=False)


def test_mide_y_deja_el_detalle_sin_mostrar_datos(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ASISTENTE_IA", "simulado")
    leida = factura(proveedor="=Láctea")
    monkeypatch.setattr(medicion, "preparar_lectura", lambda _: (Texto(), Ia(leida)))
    assert main([str(lote(tmp_path))]) == 0
    salida = capsys.readouterr().out
    assert "11 de 12 campos" in salida
    assert "Láctea" not in salida and "71234567" not in salida
    detalle = (tmp_path / "resultados.csv").read_text("utf-8-sig")
    assert ";proveedor;Láctea S.A.;'=Láctea;no;no" in detalle


def test_opciones_que_no_leen(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(medicion, "preparar_lectura", lambda _: pytest.fail("no tenía que leer"))
    assert main([str(tmp_path / "nada")]) == 2
    (tmp_path / "a.pdf").write_bytes(b"x")
    assert main([str(tmp_path), "--plantilla"]) == 0
    assert main([str(tmp_path), "--revisar"]) == 2
    assert main([str(lote(tmp_path)), "--revisar"]) == 0
    assert main([str(tmp_path)]) == 2
    salida = capsys.readouterr()
    assert "Las planillas están bien: 1 archivos." in salida.out
    assert "DEEPSEEK_API_KEY" in salida.err
