# KneeGuard (Beta) — Paso 2: base del sistema

Detección de errores biomecánicos en ejercicios terapéuticos de rodilla con **Azure Kinect**
(tesis UCSM, Ingeniería de Sistemas). Alcance de la Beta: **tendinopatía rotuliana → fortalecimiento de
glúteos y cuádriceps**.

Este paso entrega: repositorio, entorno reproducible, esquema de base de datos con migraciones, y el
pipeline **CSV → validación → calidad → filtro → vertical → cinemática → repeticiones → características**
verificado con los 4 CSV de P001. *Aún no incluye* motor de reglas (Paso 3), API/WebSocket (Paso 4) ni interfaz (Paso 5).

## Inicio rápido (Windows 11 / PowerShell)

```powershell
pip install uv                  # una sola vez
uv sync --extra dev             # crea .venv con las versiones EXACTAS de uv.lock
copy <tus CSV> data\raw\        # los datos clinicos NO se versionan (ver .gitignore)
uv run kneeguard init-db        # migraciones Alembic + catalogo de patologias/ejercicios
uv run kneeguard validate data\raw          # analiza sin escribir en la BD
uv run kneeguard ingest data\raw            # Parquet + JSON + BD (idempotente por SHA-256)
uv run pytest --cov=kneeguard               # 49 pruebas
```

## Estructura

```
config/processing.yaml   parametros del pipeline (provisionales, versionados)
config/exercises.yaml    catalogo 10 patologias -> ejercicios -> errores (umbrales = null hasta validar)
src/kneeguard/
  constants.py           32 articulaciones Azure Kinect, ternas de pierna
  config.py, schemas.py  configuracion y contratos tipados (Pydantic v2)
  ingestion/             nombre de archivo, lectura y validacion de CSV
  processing/            quality, filtering, kinematics, segmentation, features
  pipeline.py            orquestador  ->  CaptureAnalysis
  db/                    modelos SQLAlchemy 2, seed del catalogo, persistencia
  cli.py                 validate | ingest | init-db
alembic/                 migracion 0001 (12 tablas de dominio)
tests/                   49 pruebas (sinteticas con verdad de terreno + datos reales P001)
scripts/make_figure.py   figura de verificacion (evidencia OE1)
```

## Qué hace cada etapa (trazabilidad con la tesis)

| Etapa | Módulo | Decisión clave | OE |
|---|---|---|---|
| Validación | `ingestion/loader.py` | 12 columnas, 32 joints por frame, 1 cuerpo, frames contiguos, confianza 0-3. Un CSV con errores **no entra** al pipeline y queda registrado. | OE1 |
| Calidad | `processing/quality.py` | El criterio se aplica **solo a 12 articulaciones relevantes**. Huecos ≤ 6 frames se interpolan; > 10 % de muestras inválidas o huecos mayores ⇒ captura rechazada con motivo. | OE1 |
| Filtro | `processing/filtering.py` | Butterworth 2.º orden, 6 Hz, fase cero (offline). `causal=True` disponible para tiempo real (suma retardo a la latencia). | OE3 |
| Vertical | `processing/kinematics.py` | Se estima con los **frames erguidos** (percentil 10 inferior de flexión), no con el inicio de la captura. Sustituible por la IMU. | OE3 |
| Cinemática | `processing/kinematics.py` | Flexión = 180° − ángulo interno cadera-rodilla-tobillo (Gálvez Meza, 2015). Desviación medial y FPPA en el eje mediolateral del paciente. | OE1, OE3 |
| Repeticiones | `processing/segmentation.py` | Picos de flexión (`find_peaks`); límites al cruzar 10 % de la amplitud. Repeticiones que tocan el borde se marcan `truncated`. | OE3 |
| Lado cercano | `detect_near_side` | En vista lateral solo se reporta la pierna **más cercana al sensor** (menor z); la lejana está ocluida. | OE1 |

## Reproducibilidad

- `uv.lock` fija versiones; semillas y parámetros en YAML versionado.
- Cada reporte JSON incluye `config_sha256` (hash de `processing.yaml` + `exercises.yaml`) y `kneeguard_version`.
- Cada captura se identifica por el **SHA-256 del CSV** (los originales son inmutables).
- Alembic: `uv run alembic upgrade head` / `downgrade base` (verificado en ambos sentidos).

## Limitaciones conocidas (leer antes de citar resultados)

1. **Umbrales clínicos = null.** No se inventaron; los define el Anexo D con los fisioterapeutas.
2. **Etiquetas expertas inexistentes (N3).** Sin ellas no hay ML válido ni κ de Cohen. Con un solo
   participante tampoco es posible particionar por participante (§3.3).
3. **Valgo/FPPA no validados.** Ver `docs/hallazgos_paso2.md` §3.
4. **Vertical por postura erguida** asume tronco vertical al estar de pie. La IMU del Azure Kinect (en el .mkv) lo resolvería.
5. El CSV no trae `timestamp_usec`: se asume 30 fps constante.
6. Primera y última repetición de cada captura quedan truncadas (la grabación empieza/termina con movimiento).
