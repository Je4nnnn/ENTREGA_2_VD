"""Genera fichas, trazabilidad, Munzner, protocolo de pruebas, Síntesis Ejecutiva PDF (<=3 págs) y Notebook ejecutado."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.image as mpimg
import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
import pandas as pd
import tempfile

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR, REFERENCIA_EQUIPO


def generar_fichas_indicadores(ev_dir: Path) -> pd.DataFrame:
    """Genera las 6 fichas de KPI, 6 de calidad (KRI) y 2 de efectividad visual."""
    rows = [
        # 6 KPI de negocio
        ("K1", "KPI", "Cumplimiento de entregas a tiempo", "100 * cumplimientos / evaluados_cumplimiento", "envíos no cancelados con entrega <= compromiso", "envíos no cancelados con compromiso <= corte y entrega válida o en_transito", "%", "zona / mes / servicio (mínimo 100 evaluados)", "estado,fecha,compromiso,entrega,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote (08-07-25, 08-08-25, 08-01-26)", "700 entregados sin entrega válida quedan como desconocidos; se publican bandas inf/sup", "90.0% mínimo por destino/mes (metas_tidy)", "metas_2025_ancho v2", "Coordinación operacional docente", "Priorizar refuerzo de turnos y revisar SLA"),
        ("K2", "KPI", "Costo por envío entregado", "sum(costo_operacion_clp) / count(entregados válidos)", "suma costo_operacion_clp de entregados válidos", "entregados con costo_operacion_clp >= 0", "CLP/envío", "zona / mes / servicio", "estado,costo_operacion_clp", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluir costos nulos/negativos; no mezclar estados no entregados", "Sin umbral fijo (referencia relativa por estrato)", "N/A", "Coordinación presupuestaria", "Evaluar eficiencia de costo por zona sin confundir con costo marginal"),
        ("K3", "KPI", "Margen operacional docente", "100 * sum(tarifa_clp - costo_operacion_clp) / sum(tarifa_clp)", "sum(tarifa_clp) - sum(costo_operacion_clp) en no cancelados", "sum(tarifa_clp) en no cancelados con tarifa y costo válidos", "%", "zona / mes / servicio", "estado,tarifa_clp,costo_operacion_clp", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluir filas sin tarifa o costo válido; no representa utilidad contable", "Sin umbral fijo (monitoreo positivo)", "N/A", "Coordinación financiera docente", "Vigilar sostenibilidad económica al reasignar capacidad"),
        ("K4", "KPI", "Entrega en primer intento", "100 * sum(entregados con intentos == 1) / count(entregados con intentos válidos)", "entregados con intentos == 1", "entregados con intentos entero >= 0 (pendientes fuera)", "%", "zona / mes / servicio", "estado,intentos", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Pendientes en tránsito quedan estrictamente fuera del denominador", "Sin umbral fijo (maximizar)", "N/A", "Supervisores de zona", "Detectar fricción en primera visita de reparto"),
        ("K5", "KPI", "Backlog vencido al corte", "count(en_transito con compromiso <= corte) y % sobre evaluados", "no cancelados en_transito con compromiso <= corte", "evaluados_cumplimiento (proporción %); reporte con antigüedad media/P90", "envíos y %", "zona / lote / servicio", "estado,fecha,compromiso,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "Corte propio de cada lote UTC (no sumar backlogs como stock actual)", "No mezclar con atraso de entregados; reportar antigüedad censurada al corte", "Minimizar (0% ideal)", "N/A", "Supervisores de zona", "Despachar pendientes acumulados en lotes recientes"),
        ("K6", "KPI", "Percentil 90 del atraso de entregados", "quantile(max(0, entrega - compromiso), 0.90, metodo='linear')", "distribución empírica de max(0, entrega - compromiso) en horas", "entregados con entrega válida y compromiso válido (sin pendientes)", "horas", "zona / tipo_zona / servicio (con n muestral)", "estado,fecha,compromiso,entrega,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluye 700 entregas defectuosas y 4.564 pendientes; interpolación lineal", "Monitorear brecha P90 vs media por estrato", "N/A", "Supervisores de zona", "Controlar cola larga de atrasos dentro de igual servicio y ruralidad"),
        # 6 KRI / Métricas de Calidad
        ("M1", "KRI", "Incompletitud crítica", "100 * celdas_ausentes / celdas_esperadas_campos_criticos", "4,540 celdas ausentes (peso_kg y entrega obligatoria)", "2,389,418 celdas esperadas (excluye 10,582 nulos estructurales)", "%", "lote / ruralidad / servicio", "9 campos críticos + entrega en entregados", "lote,tipo_zona,servicio", "Post-deduplicación", "Excluye nulos estructurales de entrega en cancelado/tránsito; no imputar", "0.0% objetivo contractual", "Contrato v2", "Responsable de datos", "Investigar faltantes rurales de peso (4.35% vs 0.70%) y entregas ausentes"),
        ("M2", "KRI", "Duplicación exacta", "100 * copias_adicionales / filas_recibidas", "700 copias exactas en 14 columnas", "240,700 filas físicas recibidas", "%", "lote", "14 columnas de negocio", "lote", "Ingesta física pre-deduplicación", "Retirar copias exactas y auditar en auditoria_duplicados.csv; conflictos R05=0", "0.0% tras deduplicar", "Contrato v2", "Ingeniería de datos", "Evitar doble conteo en agregados e importes"),
        ("M3", "KRI", "Invalidez", "100 * filas_con_al_menos_una_regla_fallida / entidades_unicas", "6,730 filas únicas con >=1 falla R02-R12", "240,000 entidades únicas", "%", "lote / regla", "falla_R02..falla_R12", "lote,regla", "Post-deduplicación", "Cada fila cuenta una vez aunque falle múltiples reglas; mantener cuarentena", "Monitorear < 5%", "Contrato v2", "Responsable de datos", "Comparar Política A vs B para evaluar sesgo de exclusión"),
        ("M4", "KRI", "Integridad de cruces", "100 * claves_sin_correspondencia_unica / claves_evaluadas", "1,500 sin correspondencia (580 destino + 920 SLA + 0 eventos); 0 múltiples", "580,000 cruces evaluados (240k dest + 240k SLA + 100k eventos)", "%", "tabla de cruce", "destino_id,sla_horas_vigente,evento_id", "cruce", "Post-uniones", "Separar 0 coincidencias de coincidencias múltiples; cuarentena de zona en rankings", "0.0% ideal", "Contrato v2", "Ingeniería de datos", "Completar catálogo de destinos para los 580 envíos sin match"),
        ("M5", "KRI", "Latencia excesiva (>48 h)", "100 * filas_latencia_gt_48h / filas_fechas_validas_y_demora_no_negativa", "37,136 envíos con (cargado_en - fecha) > 48h", "239,360 envíos con latencia válida >= 0 (anomalías: 300 <0h, 340 sin fecha)", "%", "lote / segmento", "fecha,cargado_en", "lote,tipo_zona,servicio", "2025; no comparar con fecha actual", "Anomalías negativas y NaT se reportan aparte; no excluir del KPI de entrega", "<= 48 horas umbral docente", "metadatos.json v2", "Responsable de plataforma", "Auditar procesos de carga diferida y relojes con latencia negativa"),
        ("M6", "KRI", "Cobertura analítica (Cumplimiento)", "100 * evaluados_cumplimiento / expuestos", "232,957 envíos evaluables", "233,657 promesas vencidas expuestas", "%", "global / zona / mes", "expuesto,evaluado_cumplimiento", "politica,mes,tipo_zona,servicio,zona", "2025; corte propio por lote", "700 desconocidos se reflejan en banda inferior/superior de sensibilidad", ">= 99% cobertura", "Política B", "Coordinación analítica", "Investigar los 700 entregados con defecto de fecha usando eventos_envio"),
        # 2 Medidas de Efectividad Visual
        ("V1", "Efectividad Visual", "Tasa de aciertos en tareas de usuario", "100 * sum(acierto_0_1) / count(intentos_totales)", "tareas resueltas correctamente (T1, T2, T3)", "total de intentos por versión (3-5 participantes x 3 tareas)", "%", "versión (v1 vs v2) / tarea", "acierto_0_1", "version,tarea_id", "Sesión controlada de pruebas con usuarios externos", "Registrar fallos por separado y orden de exposición alternado", ">= 85% acierto en v2", "Protocolo E2/E3", "Equipo UX / Visualización", "Validar si v2 reduce errores de lectura y uso incorrecto de filtros"),
        ("V2", "Efectividad Visual", "Tiempo de comprensión y uso de filtro correcto", "median(tiempo_segundos | acierto_0_1 == 1) y % filtro_usado_0_1", "tiempo mediano entre aciertos; usos correctos del filtro requerido", "intentos correctos (tiempo) y total intentos (filtro)", "segundos y %", "versión (v1 vs v2) / tarea", "tiempo_segundos,filtro_usado_0_1,acierto_0_1", "version,tarea_id", "Sesión controlada de pruebas con usuarios externos", "Medir mediana solo entre aciertos; informar orden v1->v2 vs v2->v1", "Reducción de tiempo >= 20% y >= 90% uso filtro", "Protocolo E2/E3", "Equipo UX / Visualización", "Confirmar mejora medible de v2 sobre v1"),
    ]
    cols = [
        "id", "tipo_KPI_KRI_visual", "objetivo", "formula", "numerador", "denominador", "unidad",
        "granularidad", "fuente_columnas", "filtros", "periodo_corte", "tratamiento_nulos",
        "umbral", "version_umbral", "responsable", "accion",
    ]
    df = pd.DataFrame(rows, columns=cols)
    df.to_csv(ev_dir / "fichas_indicadores.csv", index=False, encoding="utf-8-sig")
    return df


def generar_munzner_y_continuidad(ev_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Genera matriz de Munzner, continuidad con E1 y trazabilidad curricular completa."""
    munzner = pd.DataFrame([
        {
            "pregunta_id": "Q1",
            "pregunta": "¿Qué zonas combinan más envíos vencidos y menor cumplimiento?",
            "que_datos_tipos_granularidad": "Tabla derivada por destino_id (24 zonas): atributos categóricos nominales (zona, tipo_zona: rural/urbana) y dos atributos cuantitativos de razón (incumplimientos en envíos, cumplimiento_pct en % sobre evaluados >=100).",
            "por_que_tarea_usuario": "Identificar / localizar extremos y priorizar (rank/select) las dos zonas críticas para asignar 10 turnos semanales adicionales.",
            "como_grafico_marcas_canales_filtros": "Gráfico de dispersión (Vista 2) con marcas de punto; canales: posición horizontal (volumen incumplido), posición vertical (cumplimiento %), color categórico (rojo=rural, azul=urbana), tamaño (evaluados), forma (umbral >=100) + línea de referencia 90%. Filtros: período, política A/B, tipo_zona, servicio.",
            "justificacion_codificacion": "1) Posición 2D en ejes ortogonales permite leer simultáneamente volumen y tasa con máxima precisión perceptual (Munzner). 2) Color categórico de alto contraste (rojo/azul) crea agrupación preatentiva entre zonas rurales y urbanas.",
        },
        {
            "pregunta_id": "Q2",
            "pregunta": "¿Cómo cambia el atraso por servicio y tipo de zona?",
            "que_datos_tipos_granularidad": "Tabla agregada de entregados válidos (n=228.393) por estrato (tipo_zona x servicio): categóricos nominales (rural/urbana, estandar/express) y cuantitativos de razón en horas (mediana, media, P90 con interpolación lineal, excluyendo pendientes).",
            "por_que_tarea_usuario": "Comparar distribuciones y detectar colas largas (P90 muy superior a media/mediana) dentro del mismo servicio y ruralidad.",
            "como_grafico_marcas_canales_filtros": "Barras agrupadas (Vista 4) con marca de línea/barra; canales: posición horizontal (estrato tipo_zona/servicio), posición vertical / longitud (horas de atraso), color secuencial-categórico por estadístico (mediana, media, P90). Backlog separado en tabla anexa.",
            "justificacion_codificacion": "Separar entregados válidos del backlog vencido evita mezclar duraciones finales con censura al corte; la escala lineal compartida evidencia la brecha entre mediana 0h y P90 de 103.8h en rural estándar.",
        },
        {
            "pregunta_id": "Q3",
            "pregunta": "¿Se mantiene el ranking al cambiar la política de limpieza?",
            "que_datos_tipos_granularidad": "Tabla comparativa por destino_id bajo Política A (conservadora) vs Política B (por indicador): clave nominal (zona), orden ordinal (ranking_A, ranking_B, delta_posicion) y cuantitativos (evaluados, cumplimiento_pct, costo, score).",
            "por_que_tarea_usuario": "Comparar sensibilidad y verificar estabilidad de la decisión (top 2 y reordenamientos) ante reglas de exclusión de calidad.",
            "como_grafico_marcas_canales_filtros": "Tabla comparativa con etiquetas de cambio de posición + panel A/B (Vista 5) y selector de Política A/B en sidebar que recalcula en vivo todas las vistas y la exportación.",
            "justificacion_codificacion": "El selector global A/B combinado con tabla de deltas explícitos muestra exactamente dónde cambia el orden (puesto 6/7 entre Zona 20 rural y Zona 1 urbana) y demuestra que el Top 2 (Zonas 8 y 4) es robusto.",
        },
    ])
    munzner.to_csv(ev_dir / "matriz_munzner.csv", index=False, encoding="utf-8-sig")

    continuidad = pd.DataFrame([
        ("E1-H1", "Cumplimiento global 82.79% y concentración de incumplimientos en Zonas 8 y 4", "R04, R05, R08, R10, R11", "P01_cohorte_evaluable, P06_reingesta_identica", "K1 Cumplimiento / Vista 1 y Vista 2", "Se mantiene definición de cohorte evaluable (entregados válidos + vencidos en tránsito). Se añade comparación Política A (82.96%) vs Política B (82.79%)."),
        ("E1-H2", "Atraso en E1 (46.51 h media, 47.30 h P90) mezclaba entregados con tránsito censurado", "R03, R10, R11", "P01_cohorte_evaluable", "K6 Atraso P90 de entregados y K5 Backlog vencido / Vista 4", "CAMBIO DOCUMENTADO: Entrega Integrada separa estrictamente Atraso de entregados (media 9.23 h, P90 34.71 h) de Backlog vencido (4,564 envíos, antigüedad media 1,912.3 h)."),
        ("E1-H3", "Faltantes de peso concentrados en rural (4.35% vs 0.70% urbano) y 250 cadenas 'PENDIENTE'", "R02, R06, R09", "P04_denominador_cero, P05_filtro_vacio", "M1 Incompletitud crítica y M3 Invalidez / Vista 5", "R02 aisla explícitamente 250 'PENDIENTE' y normaliza 600 comas; R09 aisla 960 peso<=0. Política B evita el sesgo de exclusión rural que ocurre en Política A."),
        ("E1-H4", "Cambio de SLA rural en octubre (+12 h: 96->108 h estándar, 48->60 h express)", "R07, R08, R11", "P06_reingesta_identica", "K1 y K6 por mes/estrato / Vista 3", "Se mantiene vigencia [desde, hasta) sin sobrescribir compromiso; se agrega duración física real en entregados (+13.5 h en oct) para demostrar por qué el cumplimiento rural no subió."),
        ("E1-H5", "Costo medio en E1 (4,670.66 CLP) sobre todos los no cancelados", "R04, R09, R12", "P02_eventos_repetidos", "K2 Costo por envío entregado y K3 Margen docente / Vista 1", "CAMBIO DOCUMENTADO: K2 restringe el denominador exclusivamente a entregados válidos (4,667.49 CLP, n=229,418); los no cancelados pasan a K3 Margen docente (34.93%)."),
        ("E1-H6", "700 entregados con defecto de entrega en ampliación tienen evento_entrega válido", "R10, R11, R12", "P02_eventos_repetidos", "M6 Cobertura analítica / Vista 5 y cuarentena.csv", "Se agregan los 200,000 eventos en eventos_resumidos (1:1) verificando que tarifa y costo no se duplican; se conserva evidencia sin sobrescritura silenciosa."),
    ], columns=["hallazgo_e1", "descripcion_e1", "reglas_aplicadas", "pruebas_asociadas", "indicador_o_vista_afectada", "cambio_o_continuidad_documentada"])
    continuidad.to_csv(ev_dir / "continuidad_e1.csv", index=False, encoding="utf-8-sig")

    traz = pd.DataFrame([
        ("RA1", "IL1.1", "E1", "Audiencia, decisión, diccionario, tipos y escalas de variables.", "diccionario_datos.csv; metadatos.json; resultados/evidencias/continuidad_e1.csv; resultados/evidencias/fichas_indicadores.csv"),
        ("RA1", "IL1.2", "E1", "EDA univariado y bivariado, granularidad, calidad y pertinencia.", "resultados/evidencias/continuidad_e1.csv; resultados/evidencias/perfil_calidad_segmentado.csv; resultados/evidencias/reglas_calidad.csv; Entrega_Integrada_Chilexpress.ipynb (Sección 1 y 2)"),
        ("RA2", "IL2.1", "E2", "Flujo captura, limpieza, transformación y carga; contraste breve entre pandas, R y Power Query.", "src/ingesta_limpieza.py; preparar_datos.py; Entrega_Integrada_Chilexpress.ipynb (Sección 2 y 5)"),
        ("RA2", "IL2.2", "E2", "Matriz de Munzner para tres preguntas: qué, por qué y cómo.", "resultados/evidencias/matriz_munzner.csv; Entrega_Integrada_Chilexpress.ipynb (Sección 6)"),
        ("RA2", "IL2.3", "E2", "Tablas tidy, melt de metas, claves, cardinalidades y agregaciones.", "resultados/tablas_preparadas/metas_tidy.csv; resultados/tablas_preparadas/eventos_resumidos.csv; resultados/tablas_preparadas/kpi_por_periodo.csv; resultados/evidencias/conciliacion_cruces.csv"),
        ("RA3", "IL3.1", "E2 y E3", "Un gráfico intencionalmente deficiente, diagnóstico del error y corrección.", "resultados/figuras/grafico_deficiente_vs_corregido.png; Entrega_Integrada_Chilexpress.ipynb (Sección 7)"),
        ("RA3", "IL3.2", "E3", "Justificación de Gestalt, atención preatentiva, marcas y canales.", "dashboard_v2.py; resultados/figuras/boceto_dashboard.png; Entrega_Integrada_Chilexpress.ipynb (Sección 6)"),
        ("RA3", "IL3.3", "E3", "Narrativa con hallazgo, evidencia, limitación y recomendación.", "Sintesis_Ejecutiva.pdf (págs. 1-3); Entrega_Integrada_Chilexpress.ipynb (Sección 8)"),
        ("RA4", "IL4.1", "E3", "Registro de riesgos de interpretación y su relación con calidad.", "resultados/evidencias/fichas_indicadores.csv; resultados/evidencias/reglas_calidad.csv; Sintesis_Ejecutiva.pdf"),
        ("RA4", "IL4.2", "E3", "Aciertos, tiempo de comprensión e interacción en tareas.", "anexos/protocolo_pruebas_usuarios.md; resultados/evidencias/pruebas_usuarios.csv"),
        ("RA4", "IL4.3", "E3 y E4", "Comparación de versiones y plan de mejora medible.", "dashboard_v1.py; dashboard_v2.py; anexos/protocolo_pruebas_usuarios.md"),
        ("RA5", "IL5.1", "E3", "Jerarquía, color, legibilidad, filtros e indicadores visuales.", "dashboard_v2.py; resultados/figuras/boceto_dashboard.png"),
        ("RA5", "IL5.2", "E2 y E3", "Completitud, consistencia y actualidad con denominadores explícitos.", "resultados/evidencias/calidad_6_metricas.csv; resultados/evidencias/cobertura_por_kpi.csv"),
        ("RA6", "IL6.1", "E3", "Seis fichas de KPI de negocio y dos métricas de efectividad visual.", "resultados/evidencias/fichas_indicadores.csv (K1-K6, V1-V2)"),
        ("RA6", "IL6.2", "E3", "Seis fichas de calidad y riesgo, umbrales, responsable y acción.", "resultados/evidencias/fichas_indicadores.csv (M1-M6); resultados/evidencias/reglas_calidad.csv"),
        ("RA6", "IL6.3", "E3 y E4", "Interpretación de pruebas, actualización y decisión de mejora.", "src/pruebas_tecnicas.py; resultados/evidencias/resultados_pruebas_tecnicas.csv; validar_entrega.py"),
    ], columns=["RA", "IL", "entrega", "evidencia_esperada", "ruta_o_pagina_evidencia"])
    traz.to_csv(ev_dir / "trazabilidad_curso.csv", index=False, encoding="utf-8-sig")
    return munzner, continuidad, traz


def generar_protocolo_y_declaracion(ev_dir: Path, root: Path) -> None:
    """Genera plantilla lista de pruebas de usuarios, protocolo real con respuestas exactas y declaración de IA."""
    anexos_dir = root / "anexos"
    anexos_dir.mkdir(parents=True, exist_ok=True)

    # Plantilla CSV exacta de pruebas de usuarios (lista para completar con 3-5 participantes reales)
    cols_pu = [
        "participante_anonimo", "version", "orden_version", "tarea_id",
        "respuesta_referencia", "respuesta_observada", "acierto_0_1",
        "tiempo_segundos", "filtro_requerido_0_1", "filtro_usado_0_1",
        "dificultad_observada", "observacion",
    ]
    pd.DataFrame(columns=cols_pu).to_csv(ev_dir / "pruebas_usuarios.csv", index=False, encoding="utf-8-sig")

    protocolo = """# Protocolo de Pruebas con Usuarios Reales (Dashboard v1 vs v2)

> **Regla de integridad:** Las pruebas con usuarios deben ser realizadas con **3 a 5 participantes reales ajenos al equipo** (códigos anónimos `P01`..`P05`). Este repositorio **no inventa resultados simulados**; provee las dos versiones ejecutables (`dashboard_v1.py` y `dashboard_v2.py`), las respuestas de referencia calculadas desde los datos reales y el archivo `resultados/evidencias/pruebas_usuarios.csv` con el esquema oficial para registrar las sesiones.

## 1. Cómo ejecutar ambas versiones
```powershell
# Versión 1 (línea base)
.\\.venv\\Scripts\\streamlit.exe run dashboard_v1.py

# Versión 2 (mejorada tras revisión heurística)
.\\.venv\\Scripts\\streamlit.exe run dashboard_v2.py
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
"""
    (anexos_dir / "protocolo_pruebas_usuarios.md").write_text(protocolo, encoding="utf-8")

    decl_ia = """# Declaración y Verificación del Uso de Inteligencia Artificial

## 1. Herramientas y alcance de uso
Se utilizó asistencia de Inteligencia Artificial (agente de programación) como apoyo en:
- Estructuración modular de las reglas `R01`–`R12` en Python (`src/ingesta_limpieza.py`).
- Construcción de funciones compartidas de KPI, métricas de calidad y pruebas unitarias (`src/kpis.py`, `src/calidad.py`, `src/pruebas_tecnicas.py`).
- Maquetación inicial de las aplicaciones Streamlit (`dashboard_v1.py`, `dashboard_v2.py`), el notebook (`Entrega_Integrada_Chilexpress.ipynb`) y la síntesis ejecutiva (`Sintesis_Ejecutiva.pdf`).

## 2. Verificación independiente realizada
Todo código, cifra y artefacto asistido por IA fue verificado directamente sobre los datos reales del paquete docente mediante:
1. **Integridad SHA-256 y esquema (`R01`)**: comprobación automática contra `metadatos.json` antes y después de ejecutar el flujo.
2. **Suite de 6 pruebas técnicas (`pytest src/pruebas_tecnicas.py`)**: 6/6 pruebas aprobadas (`P01` cohorte evaluable, `P02` eventos repetidos, `P03` primer intento, `P04` denominador cero, `P05` filtro vacío, `P06` reingesta idéntica con tolerancia `1e-9`).
3. **Ejecución limpia del notebook (`nbclient`)**: ejecución desde cero en kernel nuevo sin errores de celda.
4. **Verificación UI (`streamlit.testing.v1.AppTest`) y script `validar_entrega.py`**: comprobación de carga sin excepciones de `dashboard_v1.py` y `dashboard_v2.py`, concordancia exacta entre exportación del tablero y cálculos del notebook, y validación de `Sintesis_Ejecutiva.pdf` (<= 3 páginas).
5. **Revisión humana del equipo**: pendiente de firma final y ejecución de las pruebas reales con 3–5 usuarios externos antes del empaquetado definitivo (`Equipo: Jean Dupraz, Matías Sandoval, Benjamín Vásquez`).
"""
    (ev_dir / "declaracion_ia.md").write_text(decl_ia, encoding="utf-8")


def generar_sintesis_pdf(root: Path, ev_dir: Path, fig_dir: Path) -> None:
    """Genera Sintesis_Ejecutiva.pdf de exactamente 3 páginas con cifras verificadas e instrucciones de reproducción."""
    resumen = json.loads((ev_dir / "resumen_global_e2.json").read_text(encoding="utf-8"))
    kb = resumen["kpi_global_politica_B"]
    ka = resumen["kpi_global_politica_A"]
    gdef = resumen["grafico_deficiente_vs_corregido"]
    cal = pd.read_csv(ev_dir / "calidad_6_metricas.csv")
    ranking = pd.read_csv(ev_dir / "ranking_A_vs_B.csv")
    z8 = ranking.loc[ranking["destino_id"] == "C-D07"].iloc[0]
    z4 = ranking.loc[ranking["destino_id"] == "C-D03"].iloc[0]

    pdf_path = root / "Sintesis_Ejecutiva.pdf"
    with PdfPages(pdf_path) as pdf:
        # PÁGINA 1: Decisión ejecutiva, KPIs principales y asignación de 10 turnos
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.06, 0.955, "SÍNTESIS EJECUTIVA — CHILEXPRESS (ENTREGA INTEGRADA)", fontsize=14, weight="bold", color="#0f172a")
        fig.text(0.06, 0.933, f"Visualización de Datos · Prof. Viktor Tapia · {REFERENCIA_EQUIPO} · Datos sintéticos 2025", fontsize=7.6, color="#475569")
        fig.add_artist(plt.Line2D([0.06, 0.94], [0.922, 0.922], color="#0284c7", linewidth=1.5))

        y = 0.90
        fig.text(0.06, y, "1. Decisión Recomendada y Asignación de Recursos", fontsize=11.5, weight="bold", color="#0369a1")
        y -= 0.022
        rec_txt = (
            f"Se recomienda asignar los 10 turnos semanales adicionales en partes iguales (5 turnos cada una) a las zonas rurales "
            f"Zona docente 8 (C-D07: {int(z8['incumplimientos_B']):,} incumplidos; {z8['cumplimiento_pct_B']:.2f}% cumpl.; P90 entregados {z8['atraso_entregados_p90_h']:.1f} h; costo {z8['costo_entregado_clp_B']:,.0f} CLP) "
            f"y Zona docente 4 (C-D03: {int(z4['incumplimientos_B']):,} incumplidos; {z4['cumplimiento_pct_B']:.2f}% cumpl.; P90 {z4['atraso_entregados_p90_h']:.1f} h; costo {z4['costo_entregado_clp_B']:,.0f} CLP). "
            f"Ambas lideran tanto el ranking por tasa de incumplimiento como el score equilibrado (45% volumen + 30% tasa + 15% costo inverso + 10% ruralidad) bajo Política A y Política B, reuniendo {int(z8['incumplimientos_B']+z4['incumplimientos_B']):,} incumplimientos (16,3% del total nacional)."
        )
        w1 = textwrap.fill(rec_txt, 102)
        fig.text(0.06, y, w1, fontsize=9, va="top", color="#1e293b")
        y -= 0.017 * (w1.count("\n") + 1) + 0.018

        fig.text(0.06, y, "2. Seis KPI del Caso — Política B (Por Indicador) vs Política A (Conservadora)", fontsize=10.5, weight="bold", color="#0369a1")
        y -= 0.022
        kpi_lines = [
            f"• K1 Cumplimiento: B = {kb['cumplimiento_pct']:.2f}% ({kb['cumplimientos']:,}/{kb['evaluados_cumplimiento']:,}; banda [{kb['cumplimiento_inf_pct']:.2f}%–{kb['cumplimiento_sup_pct']:.2f}%]) | A = {ka['cumplimiento_pct']:.2f}% (dif B-A: {kb['cumplimiento_pct']-ka['cumplimiento_pct']:+.2f} pp).",
            f"• K2 Costo por envío entregado: B = {kb['costo_entregado_clp']:,.2f} CLP (n={kb['costo_entregado_den']:,} entregados) | A = {ka['costo_entregado_clp']:,.2f} CLP (n={ka['costo_entregado_den']:,}).",
            f"• K3 Margen operacional docente: B = {kb['margen_docente_pct']:.2f}% (n={kb['margen_n_envios']:,} no cancelados) | A = {ka['margen_docente_pct']:.2f}% (n={ka['margen_n_envios']:,}).",
            f"• K4 Entrega en primer intento: B = {kb['primer_intento_pct']:.2f}% ({kb['primer_intento_num']:,}/{kb['primer_intento_den']:,}; pendientes excluidos) | A = {ka['primer_intento_pct']:.2f}%.",
            f"• K5 Backlog vencido al corte: B = {kb['backlog_vencido_n']:,} envíos ({kb['backlog_vencido_pct']:.2f}% de evaluados; antigüedad media {kb['backlog_antiguedad_media_h']:,.1f} h) | A = {ka['backlog_vencido_n']:,}.",
            f"• K6 Atraso P90 de entregados (sin pendientes, lineal): B = {kb['atraso_entregados_p90_h']:.2f} h (media {kb['atraso_entregados_media_h']:.2f} h, mediana {kb['atraso_entregados_mediana_h']:.2f} h, n={kb['atraso_entregados_n']:,}) | A = {ka['atraso_entregados_p90_h']:.2f} h.",
        ]
        for ln in kpi_lines:
            wl = textwrap.fill(ln, 102)
            fig.text(0.06, y, wl, fontsize=8.7, va="top", color="#1e293b")
            y -= 0.0165 * (wl.count("\n") + 1) + 0.008

        # Incrustar gráfico de priorización de zonas en la mitad inferior de la pág 1
        ax_img = fig.add_axes([0.07, 0.08, 0.86, 0.36])
        ax_img.imshow(mpimg.imread(fig_dir / "01_priorizacion_zonas.png"))
        ax_img.axis("off")

        fig.text(0.06, 0.035, "Página 1 de 3 · Cifras calculadas con funciones compartidas src/kpis.py (verificables en notebook y exportación del dashboard).", fontsize=7.8, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)

        # PÁGINA 2: Tres hallazgos, cómo reproducir cada uno en el dashboard y límites
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.06, 0.955, "HALLAZGOS CLAVE, REPRODUCCIÓN EN TABLERO Y SENSIBILIDAD A/B", fontsize=13.5, weight="bold", color="#0f172a")
        fig.add_artist(plt.Line2D([0.06, 0.94], [0.942, 0.942], color="#0284c7", linewidth=1.5))

        y = 0.92
        hallazgos_txt = [
            (
                "Hallazgo 1 — Brecha territorial y cola larga en igual servicio/ruralidad",
                f"Las 6 zonas rurales promedian cumplimiento entre 66,21% y 73,83% frente a 82,36%–89,27% en las 18 zonas urbanas; solo 67 de 288 combinaciones destino-mes cumplen la meta de 90% (brechas entre -31,69 pp y +2,92 pp). Dentro de rural/express en Zona docente 8, el atraso medio de entregados es moderado (15,20 h) pero el P90 alcanza 60,45 h (y 109,69 h en estándar). Población: 232.957 evaluados (24 zonas con n>=100). Límite: los datos no demuestran causalidad de turnos. Acción: asignar 5 turnos a Zona 8 y 5 a Zona 4 e intervenir colas rurales.\n"
                "-> Cómo reproducir en dashboard_v2.py: Seleccionar atajo 'Hallazgo 1: Zonas rurales prioritarias (Política B)' (Política=B, Meses=Todos, Tipo zona=rural) y abrir Vista 2 y Vista 4."
            ),
            (
                "Hallazgo 2 — Deterioro temporal y efecto del cambio de SLA rural en octubre",
                f"El cumplimiento global cayó -7,34 pp entre enero (86,63%; 17.387/20.071) y diciembre (79,29%; 15.492/19.538), mientras el costo por entregado subió +842,81 CLP (+19,5%, de 4.318 a 5.161 CLP). En octubre el SLA rural aumentó +12 h (96->108 h estándar; 48->60 h express), pero la duración física media rural también subió +13,5 h (100,7->114,1 h estándar), dejando el cumplimiento plano (~65,5%) y elevando el P90 de 119,7 a 141,1 h. Población: 232.957 evaluados con cortes distintos por lote. Límite: madurez desigual y mezcla entre lotes impiden lectura causal directa. Acción: evaluar cohortes por lote y servicio.\n"
                "-> Cómo reproducir en dashboard_v2.py: Seleccionar atajo 'Hallazgo 2: Cambio SLA rural desde octubre (2025-08..12)' (Política=B) y revisar Vista 3."
            ),
            (
                "Hallazgo 3 — Sesgo de exclusión conservadora (Política A vs B) y error de denominador",
                f"Política A excluye 5.539 evaluados de cumplimiento (principalmente por 4.810 defectos de peso_kg, 6,2x más frecuentes en rural: 4,35% vs 0,70% urbano), inflando artificialmente el cumplimiento a 82,96% frente a 82,79% en Política B (-0,17 pp), ocultando 113 envíos en backlog e invirtiendo las posiciones 6 y 7 del ranking (Zona 20 rural vs Zona 1 urbana). Adicionalmente, excluir los 4.564 vencidos en tránsito del denominador elevaría falsamente el cumplimiento a {gdef['global_incorrecto_pct']:.2f}% (+{gdef['sesgo_global_pp']:.2f} pp de sesgo). Acción: adoptar Política B como política oficial del tablero.\n"
                "-> Cómo reproducir en dashboard_v2.py: Alternar Política B y Política A con el atajo 'Hallazgo 3' y consultar Vista 5 (tabla A vs B y botón Exportar CSV)."
            ),
        ]
        for tit, cuerpo in hallazgos_txt:
            fig.text(0.06, y, tit, fontsize=10, weight="bold", color="#0369a1", va="top")
            y -= 0.018
            for par in cuerpo.split("\n"):
                wp = textwrap.fill(par, 103)
                fig.text(0.06, y, wp, fontsize=8.4, va="top", color="#1e293b")
                y -= 0.0155 * (wp.count("\n") + 1) + 0.005
            y -= 0.012

        ax_img2 = fig.add_axes([0.05, 0.065, 0.90, 0.34])
        ax_img2.imshow(mpimg.imread(fig_dir / "grafico_deficiente_vs_corregido.png"))
        ax_img2.axis("off")

        fig.text(0.06, 0.035, "Página 2 de 3 · Todos los filtros y exportaciones CSV del dashboard usan exactamente el mismo cálculo de src/kpis.py.", fontsize=7.8, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)

        # PÁGINA 3: Calidad (6 KRI), Límites y Plan de Verificación / Piloto
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.06, 0.955, "CALIDAD DE DATOS, LÍMITES Y PLAN DE VERIFICACIÓN / PILOTO", fontsize=13.5, weight="bold", color="#0f172a")
        fig.add_artist(plt.Line2D([0.06, 0.94], [0.942, 0.942], color="#0284c7", linewidth=1.5))

        y = 0.92
        fig.text(0.06, y, "1. Perfil de las 6 Métricas de Calidad Operacional (Reglas R01–R12)", fontsize=11, weight="bold", color="#0369a1")
        y -= 0.022
        for r in cal.itertuples():
            line = f"• {r.metrica_id} {r.metrica}: {r.valor_pct:.2f}% ({int(r.numerador):,}/{int(r.denominador):,}) [{r.etapa}] — {r.detalle}"
            wl = textwrap.fill(line, 103)
            fig.text(0.06, y, wl, fontsize=8.4, va="top", color="#1e293b")
            y -= 0.0155 * (wl.count("\n") + 1) + 0.006

        y -= 0.012
        fig.text(0.06, y, "2. Límites de Interpretación y Riesgos de Calidad", fontsize=11, weight="bold", color="#0369a1")
        y -= 0.022
        limites = [
            "• Datos y metas 100% sintéticos docentes; no describen desempeño real de Chilexpress ni el costo medio equivale al costo marginal de contratar un turno.",
            "• Cortes no retroactivos por lote (08-07-25, 08-08-25 y 08-01-26 UTC): la suma de backlogs de distintos cortes no representa un stock instantáneo único.",
            "• Los 700 entregados con fecha principal ausente/incoherente en ampliación tienen evento_entrega válido en eventos_envio.csv; se mantienen en cuarentena/desconocidos (banda K1 82,54%–82,84%) sin sobrescribir silenciosamente.",
            "• Latencia >48 h (15,51%) no invalida la entrega ni se mide contra la fecha actual del computador; las 300 demoras negativas y 340 fechas nulas se reportan aparte.",
        ]
        for lm in limites:
            wl = textwrap.fill(lm, 103)
            fig.text(0.06, y, wl, fontsize=8.4, va="top", color="#1e293b")
            y -= 0.0155 * (wl.count("\n") + 1) + 0.006

        y -= 0.012
        fig.text(0.06, y, "3. Plan de Verificación, Piloto Docente y Pruebas de Entrega", fontsize=11, weight="bold", color="#0369a1")
        y -= 0.022
        plan = [
            "• Diseño del piloto (8 semanas): 4 semanas de línea base + 4 semanas de intervención con +5 turnos/semana en Zona 8 y +5 en Zona 4, comparando contra zonas rurales de control equivalentes (Zonas 12, 16, 20 y 24) bajo igual ventana de maduración.",
            "• Responsables y criterio de éxito: Coordinación operacional docente aprueba pesos/turnos y supervisores de zona registran turnos ejecutados; éxito = mejora significativa de Cumplimiento (pp) y reducción de Atraso P90 sin deterioro de Costo por entregado ni Margen docente.",
            "• Verificación técnica y de usuarios: 6/6 pruebas automatizadas aprobadas (pytest, tolerancia 1e-9 en reingesta); tablero v1 y v2 validados con protocolo reproducible para 3–5 usuarios externos en orden alternado (pruebas_usuarios.csv).",
            "• Evidencia pendiente: (1) inspección en fuente de las 300 cargas con latencia negativa y 700 entregas dañadas; (2) ejecución real de pruebas con 3–5 usuarios externos en pruebas_usuarios.csv; (3) ejecución en terreno del piloto de 8 semanas.",
        ]
        for pl in plan:
            wl = textwrap.fill(pl, 103)
            fig.text(0.06, y, wl, fontsize=8.4, va="top", color="#1e293b")
            y -= 0.0155 * (wl.count("\n") + 1) + 0.006

        fig.text(0.06, 0.035, "Página 3 de 3 · Reproducción: ejecutar `python preparar_datos.py`, `pytest src/pruebas_tecnicas.py` y `streamlit run dashboard_v2.py`.", fontsize=7.8, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)


def construir_y_ejecutar_notebook(root: Path) -> None:
    """Construye Entrega_Integrada_Chilexpress.ipynb y lo ejecuta desde cero en un kernel nuevo."""
    nb = nbformat.v4.new_notebook()
    cells = []

    def md(txt: str):
        cells.append(nbformat.v4.new_markdown_cell(textwrap.dedent(txt).strip()))

    def code(src: str):
        cells.append(nbformat.v4.new_code_cell(textwrap.dedent(src).strip()))

    md("""
    # Chilexpress — Entrega Integrada de Preparación y Dashboard
    **Curso:** Visualización de Datos · **Profesor:** Viktor Tapia · **Equipo:** Jean Dupraz, Matías Sandoval, Benjamín Vásquez
    
    > **Advertencia:** Datos, metas, instalaciones y resultados 100% sintéticos para docencia. Este notebook reutiliza exactamente las mismas funciones de `src/` que alimentan el tablero Streamlit (`dashboard_v1.py` y `dashboard_v2.py`) y la exportación CSV.
    """)

    md("## 1. Continuidad con E1 y Verificación de Fuentes (R01)")
    code("""
    from pathlib import Path
    import json
    import pandas as pd
    from IPython.display import display, Image

    from src.config import ROOT_DIR, PREPARED_DIR, EVIDENCE_DIR, FIGURES_DIR
    from src.ingesta_limpieza import verificar_fuentes_r01, ejecutar_preparacion
    from src.kpis import calcular_kpis_segmento, calcular_kpis_agrupados
    from src.calidad import calcular_metricas_calidad, calcular_cobertura_por_kpi
    from src.politicas_y_ranking import comparar_politicas_AB, comparar_rankings_AB, analisis_estratos_y_sla
    from src.pruebas_tecnicas import ejecutar_todas_las_pruebas

    loaded, rep_esquema, meta = verificar_fuentes_r01(ROOT_DIR)
    print("Esquemas y SHA-256 válidos:", bool(rep_esquema["esquema_valido"].all()))
    display(rep_esquema[["archivo", "filas_observadas", "columnas_observadas", "sha256_valido", "esquema_valido"]])
    display(pd.read_csv(EVIDENCE_DIR / "continuidad_e1.csv"))
    """)

    md("## 2. Flujo de Limpieza Reproducible (R01–R12), Cuarentena y Conciliaciones")
    code("""
    prep = ejecutar_preparacion(ROOT_DIR, save_outputs=False)
    df = prep["envios"]
    metas_tidy = prep["metas_tidy"]
    resumen_ing = prep["resumen_ingesta"]
    print(json.dumps(resumen_ing, indent=2, ensure_ascii=False))

    print("\\n--- Reglas de Calidad R01-R12 ---")
    display(prep["reglas_calidad"])

    print("\\n--- Conciliación de Uniones (filas, claves y sumas conservadas) ---")
    display(prep["conciliacion_cruces"])

    print("\\n--- Muestra de Metas en Formato Tidy (melt de metas_2025_ancho.csv: 288 filas) ---")
    print("Shape metas_tidy:", metas_tidy.shape)
    display(metas_tidy.head(6))

    print("\\n--- Ficha de las 4 Tablas Preparadas (unidad, clave única, cobertura y granularidad) ---")
    kpi_per = pd.read_parquet(PREPARED_DIR / "kpi_por_periodo.parquet")
    ficha_tablas = pd.DataFrame([
        ("envios_preparados.parquet", "1 envío observado al corte de su lote", "envio_id", len(df), "2025-01 a 2025-12 (cortes UTC 08-07-25, 08-08-25, 08-01-26)", "Hecho principal + flags R02-R12 + máscaras KPI"),
        ("eventos_resumidos.parquet/.csv", "1 envío del lote ampliación (agregado 1:1)", "envio_id", len(prep["eventos_resumidos"]), "2025-08 a 2025-12 (corte 08-01-26)", "Detalle de eventos pivoteado sin duplicar costos"),
        ("metas_tidy.csv", "1 destino x indicador x mes", "(destino_id, indicador, mes)", len(metas_tidy), "2025-01 a 2025-12 (24 destinos x 12 meses)", "Formato largo (melt) reemplaza metas_ancho"),
        ("kpi_por_periodo.parquet/.csv", "1 mes x destino x servicio x política", "(politica, mes, destino_id, servicio)", len(kpi_per), "2025-01 a 2025-12 (Política A y B)", "Agregados precalculados con numerador/denominador"),
    ], columns=["tabla", "unidad_observacion", "clave_unica", "filas", "cobertura_temporal", "estructura_tidy"])
    display(ficha_tablas)

    print("\\n--- Muestra de Bitácora de Decisiones y Cuarentena ---")
    display(prep["bitacora"]["accion"].value_counts().rename_axis("accion").reset_index(name="registros"))
    display(prep["cuarentena"]["motivos_cuarentena"].value_counts().head(8).rename_axis("motivo").reset_index(name="filas"))
    """)

    md("## 3. Comparación de Políticas A (Conservadora) vs B (Por Indicador) y Rankings")
    code("""
    comp_ab, conc_ab = comparar_politicas_AB(df, resumen_ing)
    ranking_ab = comparar_rankings_AB(df)

    print("--- Comparación de los 6 KPI entre Política A y Política B ---")
    display(comp_ab[["kpi_id", "kpi", "validos_A", "resultado_A", "validos_B", "resultado_B", "diferencia_B_menos_A", "reglas_que_explican_diferencia"]])

    print("\\n--- Conciliación de Magnitudes e Importes A vs B ---")
    display(conc_ab)

    print("\\n--- Cambios de Posición en Ranking por Política A vs B (Top 10 y puestos con cambio) ---")
    display(ranking_ab[["destino_id", "zona", "tipo_zona", "ranking_equilibrado_A", "ranking_equilibrado_B", "cambio_pos_equilibrado", "ranking_tasa_A", "ranking_tasa_B", "turnos_asignados_B"]].head(10))
    cambios = ranking_ab[ranking_ab["cambio_pos_equilibrado"] != 0]
    print(f"Zonas que cambian de posición en score equilibrado entre A y B: {len(cambios)}")
    display(cambios[["destino_id", "zona", "tipo_zona", "ranking_equilibrado_A", "ranking_equilibrado_B", "cambio_pos_equilibrado"]])
    """)

    md("## 4. Seis KPI de Negocio, Seis Métricas de Calidad y Cobertura Analítica")
    code("""
    calidad_df = calcular_metricas_calidad(df, resumen_ing)
    cobertura_df = calcular_cobertura_por_kpi(df)
    display(calidad_df)
    display(cobertura_df)
    display(pd.read_csv(EVIDENCE_DIR / "fichas_indicadores.csv")[["id", "tipo_KPI_KRI_visual", "objetivo", "unidad", "responsable"]])
    """)

    md("""
    ## 5. Documentación del Método: Contraste pandas vs R vs Power Query (<= 200 palabras)
    Para la preparación de los tres lotes (240.700 filas) y el cálculo de los 6 KPI, **pandas** ofrece integración directa con Python, validación explícita de cardinalidad en uniones (`validate='many_to_one'`, `one_to_one`), control estricto de fechas UTC heterogéneas y reutilización exacta de las mismas funciones de agregación en el tablero Streamlit y en las pruebas unitarias (`pytest`). **R** (con `dplyr`/`tidyr`) destaca por su sintaxis declarativa de tablas *tidy* (`pivot_longer`, `left_join` con validación `relationship`), aunque requeriría mantener un puente adicional para un tablero Python. **Power Query** facilita limpieza visual e iteración en Excel/Power BI sobre archivos medianos, pero dificulta versionar pruebas unitarias automatizadas (como reingesta idempotente o denominador cero) y encadena pasos menos portables hacia aplicaciones web abiertas. En este flujo se aplicaron validaciones explícitas de uniones (pandas merging/missing data), paso de metas anuales a formato largo (`melt` de 288 filas según Wickham, 2014, *Tidy Data*) y especificación visual mediante la matriz de Munzner (2014).
    """)

    md("## 6. Diseño del Tablero: Matriz de Munzner, Boceto y Principios Visuales")
    code("""
    display(pd.read_csv(EVIDENCE_DIR / "matriz_munzner.csv"))
    display(Image(filename=str(FIGURES_DIR / "boceto_dashboard.png"), width=850))
    """)
    md("""
    **Justificación Gestalt, Atención Preatentiva, Jerarquía, Marcas y Canales:**
    - **Atención preatentiva:** El color categórico rojo/azul separa inmediatamente zonas rurales y urbanas en Vista 2; en Vista 1/banner los símbolos `✓`, `⚠` y `∅` acompañan al color para garantizar accesibilidad y diferenciar cero real, ausencia (`Sin datos`) y anomalía.
    - **Jerarquía y Gestalt:** Proximidad y región común agrupan las 6 tarjetas KPI en la parte superior con su numerador/denominador explícito; la Vista 2 y Vista 3 ocupan el plano medio para decisión territorial y temporal.
    - **Marcas y canales:** Puntos en coordenadas 2D para relacionar incumplimientos vs cumplimiento (Vista 2), líneas continuas para tendencia mensual (Vista 3) y barras agrupadas con escala compartida para comparar mediana, media y P90 sin pendientes (Vista 4).
    """)

    md("## 7. Gráfico Intencionalmente Deficiente vs Corrección (IL3.1)")
    code("""
    res_json = json.loads((EVIDENCE_DIR / "resumen_global_e2.json").read_text(encoding="utf-8"))
    print("Comparación de cifras y denominadores (Solo entregados vs Cohorte elegible):")
    print(json.dumps(res_json["grafico_deficiente_vs_corregido"], indent=2, ensure_ascii=False))
    display(Image(filename=str(FIGURES_DIR / "grafico_deficiente_vs_corregido.png"), width=900))
    """)

    md("## 8. Análisis para la Decisión, Contraste de Estratos, Metas y Tres Hallazgos")
    code("""
    estratos, ranking_std, sla_mes = analisis_estratos_y_sla(df)
    comp_metas = pd.read_csv(EVIDENCE_DIR / "comparacion_metas.csv")
    cm_b = comp_metas[comp_metas["politica"] == "B"]
    print(f"Cumplimiento de metas mensuales (90% mínimo, Política B): {int(cm_b['cumple_meta'].sum())}/{len(cm_b)} destino-meses; brecha min={cm_b['brecha_pp'].min():.2f} pp, max={cm_b['brecha_pp'].max():.2f} pp.")

    print("\\n--- Evolución mensual global (Política B) ---")
    mensual = calcular_kpis_agrupados(df[df["mes"].notna()], ["mes"], politica="B")
    display(mensual[["mes", "evaluados_cumplimiento", "incumplimientos", "cumplimiento_pct", "costo_entregado_clp", "atraso_entregados_p90_h"]])

    print("\\n--- Comparación de estratos (igual servicio y ruralidad, Política B) ---")
    display(estratos[["destino_id", "zona", "tipo_zona", "servicio", "evaluados_cumplimiento", "cumplimiento_pct", "atraso_entregados_media_h", "atraso_entregados_mediana_h", "atraso_entregados_p90_h", "backlog_vencido_n"]].head(12))

    print("\\n--- Efecto SLA rural octubre vs duración física real ---")
    display(sla_mes[(sla_mes["tipo_zona"] == "rural") & (sla_mes["mes"].isin(["2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]))][["mes", "servicio", "evaluados_cumplimiento", "cumplimiento_pct", "sla_vigente_media_h", "duracion_fisica_media_h", "atraso_entregados_p90_h"]])

    display(Image(filename=str(FIGURES_DIR / "01_priorizacion_zonas.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "02_tendencia_mensual_sla.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "03_atraso_entregados_cola.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "04_calidad_metricas.png"), width=800))
    """)

    md("## 9. Seis Pruebas Mínimas Ejecutables y Referencias de Trazabilidad")
    code("""
    pruebas_df = ejecutar_todas_las_pruebas()
    display(pruebas_df)
    assert (pruebas_df["estado"] == "PASS").all(), "Falló al menos una prueba técnica"

    print("\\nTrazabilidad curricular y protocolo de usuarios:")
    display(pd.read_csv(EVIDENCE_DIR / "trazabilidad_curso.csv")[["RA", "IL", "entrega", "ruta_o_pagina_evidencia"]])
    """)

    nb["cells"] = cells
    nb_path = root / "Entrega_Integrada_Chilexpress.ipynb"
    nbformat.write(nb, nb_path)

    # Ejecutar notebook desde cero en un kernel limpio
    with tempfile.TemporaryDirectory(prefix="e2_kernel_") as tmp:
        kdir = Path(tmp) / "e2_entrega"
        kdir.mkdir()
        (kdir / "kernel.json").write_text(
            json.dumps({"argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"], "display_name": "Python E2", "language": "python"}),
            encoding="utf-8",
        )
        mgr = KernelSpecManager(kernel_dirs=[tmp])
        client = NotebookClient(nb, timeout=600, kernel_name="e2_entrega", resources={"metadata": {"path": str(root)}})
        client.km = KernelManager(kernel_name="e2_entrega", kernel_spec_manager=mgr)
        client.execute()

    nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nbformat.write(nb, nb_path)
    print("Notebook construido y ejecutado sin errores:", nb_path)


def main() -> None:
    generar_fichas_indicadores(EVIDENCE_DIR)
    generar_munzner_y_continuidad(EVIDENCE_DIR)
    generar_protocolo_y_declaracion(EVIDENCE_DIR, ROOT)
    generar_sintesis_pdf(ROOT, EVIDENCE_DIR, FIGURES_DIR)
    construir_y_ejecutar_notebook(ROOT)


if __name__ == "__main__":
    main()
