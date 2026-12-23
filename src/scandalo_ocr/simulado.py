"""Doble de la IA para desarrollar sin gastar: respuestas guardadas para las muestras ficticias."""

import re
from decimal import Decimal as D

from scandalo_ocr.asistente import CartaLeida, ItemLeido, Leido

_PRODUCTOS = [
    ("Harina 000 x 25 kg", "4", "UNIDAD", "25", "KG", "18500.00", "74000.00"),
    ("Aceite de girasol x 5 l", "6", "UNIDAD", "5", "L", "9850.50", "59103.00"),
    ("Queso muzzarella", "12.500", "KG", None, None, "7420.00", "92750.00"),
    ("Tomate perita en lata x 400 g", "24", "UNIDAD", "400", "G", "1290.75", "30978.00"),
    ("Levadura fresca x 500 g", "10", "UNIDAD", "500", "G", "2150.00", "21500.00"),
    ("Sal fina x 1 kg", "5", "UNIDAD", "1", "KG", "780.00", "3900.00"),
]

_CARTA = [
    {"categoria": "ENTRADAS", "platos": [["Provoleta", "8500"], ["Empanada de carne", "2200"]]},
    {
        "categoria": "PRINCIPALES",
        "platos": [
            ["Milanesa napolitana", "14500"],
            ["Muzzarella (chica)", "9000"],
            ["Muzzarella (grande)", "14000"],
            ["Pesca del día", None],
        ],
    },
    {"categoria": "POSTRES", "platos": [["Flan casero", "4500"]]},
]


def _items(con_precio: bool) -> list[ItemLeido]:
    return [
        ItemLeido(
            descripcion=d,
            cantidad=D(c),
            unidad=u,
            contenido=D(k) if k else None,
            unidad_contenido=uk,
            precio_unitario=D(p) if con_precio else None,
            subtotal=D(s) if con_precio else None,
        )
        for d, c, u, k, uk, p, s in _PRODUCTOS
    ]


class AsistenteSimulado:
    """Reconoce las muestras de «pruebas-tecnicas» por su número; de lo demás no lee ningún dato."""

    def leer_comprobante(self, texto: str) -> Leido:
        plano = texto.lower()
        if re.search(r"0003\W?00012345", texto):
            return Leido(
                tipo="FACTURA",
                proveedor="DISTRIBUIDORA EJEMPLO S.A.",
                cuit="30-00000000-0",
                numero="0003-00012345",
                fecha="2026-12-15",
                items=_items(True),
                impuestos=D("59268.51"),
                total=D("341499.51"),
            )
        if re.search(r"0003\W?00004567", texto):
            return Leido(
                tipo="REMITO",
                proveedor="DISTRIBUIDORA EJEMPLO S.A.",
                cuit="30-00000000-0",
                numero="0003-00004567",
                fecha="2026-12-15",
                items=_items(False),
            )
        if "factura" in plano:
            return Leido(tipo="FACTURA")
        return Leido(tipo="REMITO" if "remito" in plano else "OTRO")

    def leer_carta(self, texto: str) -> CartaLeida:
        """Reconoce la carta de «pruebas-tecnicas» por su nombre."""
        if "bodeg" not in texto.lower():
            return CartaLeida(secciones=[])
        return CartaLeida.model_validate({"secciones": _CARTA})
