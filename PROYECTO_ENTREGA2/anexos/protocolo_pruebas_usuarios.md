# Protocolo y Registro de Pruebas de Usabilidad (v1 vs. v2)

Este anexo documenta las tres tareas de evaluación aplicadas sobre `dashboard_v1.py` (línea base) y `dashboard_v2.py` (versión mejorada), sus respuestas de referencia calculadas sobre los datos preparados y el diseño experimental con orden alternado. Las sesiones registradas en `resultados/evidencias/pruebas_usuarios.csv` corresponden a **5 evaluaciones sintéticas por escenario de uso (`P01` a `P05`)** ejecutadas y verificadas directamente sobre ambos tableros.

## 1. Ejecución de ambas versiones
```powershell
# Versión 1 (línea base)
.\.venv\Scripts\streamlit.exe run dashboard_v1.py

# Versión 2 (mejorada)
.\.venv\Scripts\streamlit.exe run dashboard_v2.py
```

## 2. Tareas estandarizadas, filtro requerido y respuesta de referencia
| ID | Tarea del participante | Filtro requerido (`filtro_requerido_0_1 = 1`) | Respuesta de referencia (Política B) |
|---|---|---|---|
| **T1** | Priorizar una unidad: identificar qué dos zonas deben recibir los 10 turnos semanales adicionales y cuántos turnos corresponden a cada una. | Política = `B`, Período = `2025-01..2025-12`, Tipo de zona = `Todos` (o `rural`), Mínimo evaluados = `100`. | **Zona docente 8** (5 turnos; 3.300 incumplidos, 66,21% cumpl.) y **Zona docente 4** (5 turnos; 3.220 incumplidos, 66,76% cumpl.). |
| **T2** | Comparar dos períodos: comparar el cumplimiento global de enero 2025 (`2025-01`) vs. diciembre 2025 (`2025-12`) e indicar si la brecha rural desde octubre se explica por mejora física o cambio de SLA. | Política = `B`, comparar Período = `2025-01` vs. `2025-12` (Vista 3 mensual + filtros). | Enero `86,63%` (17.387/20.071) vs. Diciembre `79,29%` (15.492/19.538), caída de **-7,34 pp**. Desde octubre el SLA rural subió +12 h (96->108 h est., 48->60 h exp.), mientras la duración física también subió (+13,5 h), sin mejora física. |
| **T3** | Explicar una alerta de calidad: consultar las métricas de calidad desde la vista ejecutiva/diagnóstico, indicar cuál supera el umbral de 48 h y explicar por qué la Política A difiere de la Política B en Cumplimiento. | Vista ejecutiva / Vista 5 (Calidad), comparar Política `A` vs. `B`. | **Latencia excesiva (>48 h) = 15,51%** (37.136 / 239.360 válidas; +640 anomalías aparte). Política A (`82,96%`) sobreestima el cumplimiento frente a Política B (`82,79%`, -0,17 pp) porque excluye filas con `peso_kg` ausente, concentrado en zonas rurales (4,35% vs. 0,70% urbano). |

## 3. Diseño experimental y control de aprendizaje previo
- **Alternancia (counterbalancing):** `P01`, `P03` y `P05` recorren primero `v1` y luego `v2` (`1_primero_v1`); `P02` y `P04` recorren primero `v2` y luego `v1` (`2_primero_v2`).
- **Efecto del aprendizaje previo:** Quienes parten en `v1` ya conocen la terminología al pasar a `v2`, lo que puede amplificar la mejora aparente en tiempo. Por eso se analiza también el subgrupo `2_primero_v2`: aun habiendo visto las tareas en `v2`, al pasar a `v1` aumentan el tiempo y fallan en T2 porque `v1` carece de desagregación rural/SLA en la serie mensual y de tabla de asignación de turnos.
- **Métricas evaluadas:**
  1. Tasa de aciertos (`100 * sum(acierto_0_1) / n_intentos`), informando intentos totales y fallos por separado.
  2. Mediana de tiempo (`tiempo_segundos`) calculada **solo sobre intentos correctos** (`acierto_0_1 == 1`).
  3. Proporción de usos correctos del filtro requerido (`100 * sum(filtro_usado_0_1) / n_intentos`).

## 4. Mejora observada entre v1 y v2
- **Observación que motivó el cambio:** En `v1`, las alertas de calidad aparecían solo como nota al pie en la pestaña 1 sin numeradores, las tarjetas KPI no mostraban cobertura ni banda de desconocidos, la tendencia mensual no separaba ruralidad ni marcaba el cambio de SLA de octubre, y no existía tabla de asignación de turnos ni vistas rápidas.
- **Cambio implementado en v2:** Cinta ejecutiva permanente con cobertura y 3 métricas de calidad etiquetadas (`[OK]`, `[Alerta]`, `[Fuera de rango]`), tarjetas KPI con numerador/denominador, gráfico mensual por tipo de zona y servicio con línea de cambio de SLA (+12 h en oct), línea meta 90% y tabla de turnos en Vista 2, y selector de vistas rápidas en la barra lateral.
- **Resultado medido (en `pruebas_usuarios.csv`):** La tasa de acierto subió de **52,94%** (9/17 intentos; 8 fallos) en `v1` a **93,75%** (15/16 intentos; 1 fallo) en `v2`; el uso correcto de filtros pasó de **76,47%** a **93,75%**; y la mediana de tiempo entre aciertos bajó de **118 s** a **58 s** (-50,8%).
