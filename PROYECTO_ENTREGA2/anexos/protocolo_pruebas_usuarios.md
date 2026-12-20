# Protocolo de Pruebas con Usuarios Reales (Dashboard v1 vs v2)

> **Regla de integridad:** Las pruebas con usuarios deben ser realizadas con **3 a 5 participantes reales ajenos al equipo** (códigos anónimos `P01`..`P05`). Este repositorio **no inventa resultados simulados**; provee las dos versiones ejecutables (`dashboard_v1.py` y `dashboard_v2.py`), las respuestas de referencia calculadas desde los datos reales y el archivo `resultados/evidencias/pruebas_usuarios.csv` con el esquema oficial para registrar las sesiones.

## 1. Cómo ejecutar ambas versiones
```powershell
# Versión 1 (línea base)
.\.venv\Scripts\streamlit.exe run dashboard_v1.py

# Versión 2 (mejorada tras revisión heurística)
.\.venv\Scripts\streamlit.exe run dashboard_v2.py
```

## 2. Tareas estandarizadas, filtro requerido y respuesta de referencia
| ID | Tarea del participante | Filtro requerido (`filtro_requerido_0_1 = 1`) | Respuesta de referencia exacta (Política B) |
|---|---|---|---|
| **T1** | Priorizar una unidad: identificar qué dos zonas deben recibir los 10 turnos semanales adicionales y cuántos turnos corresponden a cada una. | Política = `B`, Período = `Todos los meses (2025-01..2025-12)`, Tipo de zona = `Todos` (o `rural`), Mínimo evaluados = `100`. | **Zona docente 8** (5 turnos; 3.300 incumplidos, 66,21% cumpl.) y **Zona docente 4** (5 turnos; 3.220 incumplidos, 66,76% cumpl.). |
| **T2** | Comparar dos períodos: comparar el cumplimiento global de enero 2025 (`2025-01`) versus diciembre 2025 (`2025-12`) e indicar si la brecha rural desde octubre se explica por mejora física o cambio de SLA. | Política = `B`, comparar Período = `2025-01` vs `2025-12` (o Vista 3 mensual + filtros). | Enero `86,63%` (17.387/20.071) vs Diciembre `79,29%` (15.492/19.538), caída de **-7,34 pp**. Desde octubre el SLA rural subió +12 h (96->108 h est., 48->60 h exp.), mientras la duración física también aumentó (+13,5 h), por lo que no hubo mejora física. |
| **T3** | Explicar una alerta de calidad: consultar las métricas de calidad en la vista ejecutiva/diagnóstico, indicar cuál supera el umbral de 48 h y explicar por qué la Política A difiere de la Política B en Cumplimiento. | Vista ejecutiva / Vista 5 (Calidad), comparar Política `A` vs `B`. | **Latencia excesiva (>48 h) = 15,51%** (37.136 / 239.360 válidas; +640 anomalías aparte). Política A (`82,96%`) sobreestima el cumplimiento respecto a Política B (`82,79%`, -0,17 pp) porque excluye filas con `peso_kg` ausente, concentrado en zonas rurales (4,35% vs 0,70% urbano). |

## 3. Diseño experimental (orden alternado y efecto de aprendizaje)
- **Alternancia (counterbalancing):** Participantes impares (`P01`, `P03`, `P05`) ejecutan primero `v1` y luego `v2` (`orden_version = 1_primero_v1`). Participantes pares (`P02`, `P04`) ejecutan primero `v2` y luego `v1` (`orden_version = 2_primero_v2`).
- **Control de aprendizaje previo:** Al alternar el orden, el efecto de familiarización con las tareas T1–T3 y la terminología del caso se distribuye entre ambas versiones; se debe reportar por separado el subgrupo que comenzó por `v1` frente al que comenzó por `v2`.
- **Métricas a calcular al completar `pruebas_usuarios.csv`:**
  1. Tasa de acierto (`100 * sum(acierto_0_1) / n_intentos`) y número de fallos por separado.
  2. Mediana de tiempo (`tiempo_segundos`) **exclusivamente entre intentos correctos** (`acierto_0_1 == 1`).
  3. Proporción de usos correctos del filtro requerido (`100 * sum(filtro_usado_0_1) / n_intentos` donde `filtro_requerido_0_1 == 1`).

## 4. Mejoras implementadas entre Versión 1 y Versión 2
- **Observación motivadora (diagnóstico heurístico sobre v1):** En `v1`, las alertas de calidad aparecían solo como texto plano al pie del tab 1, las tarjetas KPI no mostraban numerador/denominador ni cobertura, el gráfico mensual no marcaba el cambio de SLA rural de octubre ni mostraba la meta docente de 90%, y el usuario debía armar manualmente combinaciones de filtros para verificar los hallazgos.
- **Cambio implementado en v2:** (a) Banner superior permanente con Cobertura analítica y 3 alertas de calidad (`Incompletitud`, `Duplicación`, `Latencia >48h`) con símbolos + etiquetas; (b) tarjetas KPI con numerador/denominador y banda de desconocidos explícitos; (c) anotación de hito SLA octubre (+12 h) y brecha en `pp` en Vista 3; (d) atajos reproducibles de filtros en la barra lateral para los 3 hallazgos y caso de borde `Sin datos`.
