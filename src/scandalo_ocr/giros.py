"""Hacia dónde se lee cada palabra de una foto (ID-2)."""

from collections.abc import Sequence
from typing import Any

PALABRA_LARGA = 3
"""Cuántas veces más larga que alta: con esa forma se sabe si está acostada o parada."""


def enderezar(cajas: Any, medidas: Sequence[tuple[int, int]], giros: Sequence[int]) -> list[int]:
    """Corrige el giro que docTR le dio a cada palabra (0 a 3 cuartos de vuelta).

    docTR decide palabra por palabra y da vuelta algunas cortas: lee «24» como «42» y «6» como «9».
    Las largas marcan hacia dónde se lee la hoja y las demás las siguen. Una larga atravesada queda
    como está: es texto vertical, como el del costado de algunas facturas.
    """
    import numpy as np

    if not len(giros):
        return []
    esquinas = np.asarray(cajas, dtype=float)[:, :4]
    # sentidos[i][g]: hacia dónde se lee la palabra i si se le da el giro g.
    sentidos = np.stack(
        [np.roll(esquinas, g, axis=1)[:, 1] - np.roll(esquinas, g, axis=1)[:, 0] for g in range(4)],
        axis=1,
    )
    normas = np.linalg.norm(sentidos, axis=2, keepdims=True)
    sentidos = sentidos / np.where(normas == 0, 1, normas)

    larga = np.array([max(m) >= PALABRA_LARGA * max(min(m), 1) for m in medidas])
    if not larga.any():
        return list(giros)
    leidos = sentidos[np.arange(len(giros)), list(giros)]
    votos = leidos[larga]
    hoja = votos[(votos @ votos.T).sum(axis=1).argmax()]

    atravesada = larga & (np.abs(leidos @ hoja) < 0.5)
    parejos = (sentidos @ hoja).argmax(axis=1)
    return [int(g) for g in np.where(atravesada, giros, parejos)]
