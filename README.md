# scandalo-ocr

Servicio de procesamiento OCR de **Scandalo**: lee facturas, remitos y menús. Toma las tareas de la tabla `TAREAS_OCR`, extrae el texto con **pdfminer.six** (PDF con texto) o **docTR** (imágenes) y lo interpreta con DeepSeek, que solo recibe texto. Se publica en Render.

La especificación está en el repositorio [Desarrollo](https://github.com/scandalo-ecosystem/Desarrollo), en `docs/especificacion/`.

## Requisitos

- [uv](https://docs.astral.sh/uv/), que instala Python 3.12.

## Uso

| Qué | Comando |
|---|---|
| Instalar | `uv sync` |
| Lint y formato | `uv run ruff check .` y `uv run ruff format --check .` |
| Pruebas y cobertura (mínimo 80%) | `uv run pytest` |
| Correr en local | `uv run scandalo-ocr` (puerto 8000) |
| Imagen Docker | `docker build -t scandalo-ocr .` |

`GET /estado` responde `{"servicio", "version", "estado"}` sin consultar la base ni cargar modelos: lo usa Render.

Las muestras de comprobantes van en `muestras/`, que git ignora.
