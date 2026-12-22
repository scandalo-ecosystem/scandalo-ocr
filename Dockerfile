# Dos imágenes (Arquitectura 4.2):
#   docker build --target lector …  → lee comprobantes con docTR; necesita 2 GB.
#   docker build …                  → sin docTR, para la instancia gratuita de Render (512 MB).
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
ENV PATH="/app/.venv/bin:$PATH" PORT=8000
RUN useradd --system --uid 10001 scandalo
COPY pyproject.toml uv.lock README.md ./
EXPOSE 8000
CMD ["scandalo-ocr"]

FROM base AS lector
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN uv sync --locked --no-dev --no-install-project --extra doctr
# Los modelos quedan en la imagen: el servicio arranca sin descargarlos.
ENV DOCTR_CACHE_DIR=/app/modelos
RUN python -c "from doctr.models import ocr_predictor; ocr_predictor('fast_base', 'crnn_mobilenet_v3_small', pretrained=True, assume_straight_pages=False)"
COPY src/ src/
RUN uv sync --locked --no-dev --extra doctr
USER scandalo

FROM base AS liviana
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
RUN uv sync --locked --no-dev
USER scandalo
