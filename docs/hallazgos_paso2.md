# Hallazgos del Paso 2 (datos reales P001)

## 1. Resultado de la ingesta
4/4 capturas aceptadas · 15 repeticiones detectadas · **8 completas** (las otras 7 son la primera/última
de cada captura, truncadas) · 0 % de muestras inválidas en articulaciones relevantes.

| Captura | Vista | Lado cercano | Reps (completas) | Flexión pico (completas) | Tronco máx. | Caída pelvis |
|---|---|---|---|---|---|---|
| frente_v1 | frontal | — | 3 (2) | 81,5–83,3° | 20–24° | 250–255 mm |
| frente_v2 | frontal | — | 4 (2) | 84,4–84,5° | 27–29° | 248–251 mm |
| lateral_v1 | lateral | derecha | 4 (2) | 69,7–71,0° | 28° | 191–195 mm |
| lateral_2_v1 | lateral | izquierda | 4 (2) | 78,5° | 27° | 218–223 mm |

`lateral_2` es la captura del **lado opuesto**: la pierna lejana (derecha) llega a 98° con un suelo de ~42°,
típico de oclusión. Por eso en vista lateral solo se usa la pierna cercana.

## 2. Correcciones respecto a mensajes anteriores
- La inclinación del sensor es de **~9–14°** (vector vertical estimado en postura erguida), no ~30°. Los 30°
  venían de medir el tronco en el primer segundo, cuando el paciente ya estaba descendiendo.
- La calibración con "los primeros 30 frames" era inválida: la grabación **inicia con el movimiento en curso**
  (la pelvis se desplaza 104–133 mm en el primer segundo). Se reemplazó por frames erguidos.
- El modelo ER anterior (patología 1:N ejercicio) era incorrecto: la relación es **N:M** (propiocepción aplica
  a 9 patologías). Corregido con la tabla puente `pathology_exercise`.

## 3. Hallazgo pendiente de decisión clínica: valgo
En vista frontal la desviación de la rodilla respecto a la recta cadera-tobillo es **negativa** (rodilla lateral)
y crece de ~-20 mm (erguido) a ~-60/-120 mm (sentadilla). El FPPA máximo por repetición es -3° a -4°.
Esto **no significa ausencia de valgo**: la medida está dominada por el ancho de postura (tobillos más separados
que las caderas) y por el descenso de la cadera hacia la altura de la rodilla. Antes de usarla en una regla se
debe definir con los fisioterapeutas (p. ej. alineación rodilla-pie normalizada por ancho de postura, o cambio
respecto a la postura erguida). Está implementada y reportada, **no validada**.

## 4. Recomendaciones para la próxima captura
1. Iniciar la grabación con 2–3 s de bipedestación estática (calibración limpia y repeticiones completas).
2. Exportar `timestamp_usec` y la IMU desde el .mkv.
3. Registrar el lado del paciente expuesto al sensor en vista lateral.
4. Documentar a qué paciente/patología corresponde cada código P###.
