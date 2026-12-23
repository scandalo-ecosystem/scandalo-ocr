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
| Imagen para Render, sin docTR | `docker build -t scandalo-ocr .` |
| Leer comprobantes en la PC (2 GB) | `docker compose up -d --build` |
| Actualizar el esquema de las pruebas | `uv run python -m tests.test_cola` |

`GET /estado` responde `{"servicio", "version", "estado"}` sin consultar la base ni cargar modelos: lo usa Render.

## Lectura de comprobantes y cartas

El servicio mira la cola cada 3 segundos y lee un archivo a la vez: una factura, un remito o la carta del local (tarea de tipo `MENU`). De una carta deja los platos en `TAREAS_OCR.resultado`; los crea el backend cuando el Dueño los confirma. Necesita las variables de `.env.example`: en la PC van en `.env.secretos`. Si falta alguna, arranca igual, lo dice en el log y no toma tareas. Con `ASISTENTE_IA=simulado` usa respuestas guardadas para las muestras y no llama a DeepSeek.

El rol `scandalo_ocr` de la base se crea con `docs/rol-ocr.sql` del repositorio `scandalo-backend`. Las pruebas de la cola necesitan Docker y usan `tests/esquema.sql`, una copia de las migraciones del backend que hay que actualizar cuando cambian.

Las muestras de comprobantes van en `muestras/`, que git ignora.
