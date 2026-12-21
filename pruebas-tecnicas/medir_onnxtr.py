"""Prueba técnica de OCR (iteración 0): memoria y tiempo de docTR en CPU
con OnnxTR (ONNX Runtime, sin PyTorch).

Carga los modelos una sola vez y lee cada imagen de la carpeta dada. Informa, por comprobante,
el tiempo y la memoria residente máxima del proceso, y guarda el texto leído en <carpeta>/texto/.
Uso: python medir_doctr.py <carpeta_con_imagenes>
Variables: LADO_MAXIMO (px, 0 = sin achicar) e HILOS (hilos de torch).
"""

import os
import resource
import sys
import time
from pathlib import Path


def rss_max_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main(carpeta):
    t0 = time.perf_counter()
    import numpy as np
    import onnxruntime as ort
    from onnxtr.models import EngineConfig, ocr_predictor
    from PIL import Image, ImageOps

    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = int(os.environ.get("HILOS", "1"))
    opciones.enable_cpu_mem_arena = False
    motor = EngineConfig(session_options=opciones)
    lado = int(os.environ.get("LADO_MAXIMO", "0"))

    modelo = ocr_predictor(
        "fast_base",
        "crnn_mobilenet_v3_small",
        assume_straight_pages=False,
        det_engine_cfg=motor,
        reco_engine_cfg=motor,
        clf_engine_cfg=motor,
    )
    print(
        f"carga de modelos: {time.perf_counter() - t0:.1f} s, RSS max {rss_max_mb():.0f} MB",
        flush=True,
    )
    salida = carpeta / "texto"
    salida.mkdir(exist_ok=True)
    for img in sorted(p for p in carpeta.iterdir() if p.suffix.lower() in {".jpg", ".png"}):
        t = time.perf_counter()
        foto = ImageOps.exif_transpose(Image.open(img)).convert("RGB")
        if lado:
            foto.thumbnail((lado, lado))
        doc = modelo([np.asarray(foto)])
        texto = doc.render()
        (salida / f"{img.stem}.txt").write_text(texto, encoding="utf-8")
        print(
            f"{img.name}: {time.perf_counter() - t:.1f} s, RSS max {rss_max_mb():.0f} MB, "
            f"{len(texto.split())} palabras",
            flush=True,
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
