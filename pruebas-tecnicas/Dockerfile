# Imagen solo para la prueba técnica de OCR (no es la del servicio).
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch==2.5.1 torchvision==0.20.1 \
      --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir "python-doctr[torch]==0.10.0"
# Descarga los pesos en la imagen para que la medición no incluya la red.
RUN python -c "from doctr.models import ocr_predictor; ocr_predictor('fast_base','crnn_mobilenet_v3_small',pretrained=True,assume_straight_pages=False)"
WORKDIR /prueba
COPY medir_doctr.py .
ENTRYPOINT ["python", "medir_doctr.py"]
