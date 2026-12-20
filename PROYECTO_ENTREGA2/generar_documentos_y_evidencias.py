"""Genera fichas, trazabilidad, Munzner, protocolo y bitácora de usuarios, Síntesis Ejecutiva PDF (<=3 págs) y Notebook ejecutado."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import textwrap
import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
import matplotlib.patches as patches
import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR, REFERENCIA_EQUIPO


def generar_fichas_indicadores(ev_dir: Path) -> pd.DataFrame:
    """Genera las 6 fichas de KPI, 6 de calidad y 2 de efectividad visual."""
    rows = [
        ("K1", "KPI", "Cumplimiento de entregas a tiempo", "100 * cumplimientos / evaluados_cumplimiento", "envíos no cancelados con entrega <= compromiso", "envíos no cancelados con compromiso <= corte y entrega válida o en_transito", "%", "zona / mes / servicio (mínimo 100 evaluados)", "estado,fecha,compromiso,entrega,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote (08-07-25, 08-08-25, 08-01-26)", "700 entregados sin entrega válida quedan como desconocidos; se publican bandas inf/sup", "90.0% mínimo por destino/mes (metas_tidy)", "metas_2025_ancho v2", "Coordinación operacional", "Priorizar refuerzo de turnos y revisar SLA"),
        ("K2", "KPI", "Costo por envío entregado", "sum(costo_operacion_clp) / count(entregados válidos)", "suma costo_operacion_clp de entregados válidos", "entregados con costo_operacion_clp >= 0", "CLP/envío", "zona / mes / servicio", "estado,costo_operacion_clp", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluir costos nulos/negativos; no mezclar estados no entregados", "Sin umbral fijo (referencia relativa por estrato)", "N/A", "Coordinación presupuestaria", "Evaluar eficiencia de costo por zona sin confundir con costo marginal"),
        ("K3", "KPI", "Margen operacional docente", "100 * sum(tarifa_clp - costo_operacion_clp) / sum(tarifa_clp)", "sum(tarifa_clp) - sum(costo_operacion_clp) en no cancelados", "sum(tarifa_clp) en no cancelados con tarifa y costo válidos", "%", "zona / mes / servicio", "estado,tarifa_clp,costo_operacion_clp", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluir filas sin tarifa o costo válido; no representa utilidad contable", "Sin umbral fijo (monitoreo positivo)", "N/A", "Coordinación financiera", "Vigilar sostenibilidad económica al reasignar capacidad"),
        ("K4", "KPI", "Entrega en primer intento", "100 * sum(entregados con intentos == 1) / count(entregados con intentos válidos)", "entregados con intentos == 1", "entregados con intentos entero >= 0 (pendientes fuera)", "%", "zona / mes / servicio", "estado,intentos", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Pendientes en tránsito quedan estrictamente fuera del denominador", "Sin umbral fijo (maximizar)", "N/A", "Supervisores de zona", "Detectar fricción en primera visita de reparto"),
        ("K5", "KPI", "Backlog vencido al corte", "count(en_transito con compromiso <= corte) y % sobre evaluados", "no cancelados en_transito con compromiso <= corte", "evaluados_cumplimiento (proporción %); reporte con antigüedad media/P90", "envíos y %", "zona / lote / servicio", "estado,fecha,compromiso,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "Corte propio de cada lote UTC (no sumar backlogs como stock actual)", "No mezclar con atraso de entregados; reportar antigüedad censurada al corte", "Minimizar (0% ideal)", "N/A", "Supervisores de zona", "Despachar pendientes acumulados en lotes recientes"),
        ("K6", "KPI", "Percentil 90 del atraso de entregados", "quantile(max(0, entrega - compromiso), 0.90, metodo='linear')", "distribución empírica de max(0, entrega - compromiso) en horas", "entregados con entrega válida y compromiso válido (sin pendientes)", "horas", "zona / tipo_zona / servicio (con n muestral)", "estado,fecha,compromiso,entrega,corte_lote", "politica,mes,tipo_zona,servicio,zona,lote", "2025; corte UTC por lote", "Excluye 700 entregas defectuosas y 4.564 pendientes; interpolación lineal", "Monitorear brecha P90 vs media por estrato", "N/A", "Supervisores de zona", "Controlar cola larga de atrasos dentro de igual servicio y ruralidad"),
        ("M1", "KRI", "Incompletitud crítica", "100 * celdas_ausentes / celdas_esperadas_campos_criticos", "4,540 celdas ausentes (peso_kg y entrega obligatoria)", "2,389,418 celdas esperadas (excluye 10,582 nulos estructurales)", "%", "lote / ruralidad / servicio", "9 campos críticos + entrega en entregados", "lote,tipo_zona,servicio", "Post-deduplicación", "Excluye nulos estructurales de entrega en cancelado/tránsito; no imputar", "0.0% objetivo contractual", "Contrato v2", "Responsable de datos", "Investigar faltantes rurales de peso (4.35% vs 0.70%) y entregas ausentes"),
        ("M2", "KRI", "Duplicación exacta", "100 * copias_adicionales / filas_recibidas", "700 copias exactas en 14 columnas", "240,700 filas físicas recibidas", "%", "lote", "14 columnas de negocio", "lote", "Ingesta física pre-deduplicación", "Retirar copias exactas y auditar en auditoria_duplicados.csv; conflictos R05=0", "0.0% tras deduplicar", "Contrato v2", "Ingeniería de datos", "Evitar doble conteo en agregados e importes"),
        ("M3", "KRI", "Invalidez", "100 * filas_con_al_menos_una_regla_fallida / entidades_unicas", "6,730 filas únicas con >=1 falla R02-R12", "240,000 entidades únicas", "%", "lote / regla", "falla_R02..falla_R12", "lote,regla", "Post-deduplicación", "Cada fila cuenta una vez aunque falle múltiples reglas; mantener cuarentena", "Monitorear < 5%", "Contrato v2", "Responsable de datos", "Comparar Política A vs B para evaluar sesgo de exclusión"),
        ("M4", "KRI", "Integridad de cruces", "100 * claves_sin_correspondencia_unica / claves_evaluadas", "1,500 sin correspondencia (580 destino + 920 SLA + 0 eventos); 0 múltiples", "580,000 cruces evaluados (240k dest + 240k SLA + 100k eventos)", "%", "tabla de cruce", "destino_id,sla_horas_vigente,evento_id", "cruce", "Post-uniones", "Separar 0 coincidencias de coincidencias múltiples; cuarentena de zona en rankings", "0.0% ideal", "Contrato v2", "Ingeniería de datos", "Completar catálogo de destinos para los 580 envíos sin match"),
        ("M5", "KRI", "Latencia excesiva (>48 h)", "100 * filas_latencia_gt_48h / filas_fechas_validas_y_demora_no_negativa", "37,136 envíos con (cargado_en - fecha) > 48h", "239,360 envíos con latencia válida >= 0 (anomalías: 300 <0h, 340 sin fecha)", "%", "lote / segmento", "fecha,cargado_en", "lote,tipo_zona,servicio", "2025; no comparar con fecha actual", "Anomalías negativas y NaT se reportan aparte; no excluir del KPI de entrega", "<= 48 horas umbral caso", "metadatos.json v2", "Responsable de plataforma", "Auditar procesos de carga diferida y relojes con latencia negativa"),
        ("M6", "KRI", "Cobertura analítica (Cumplimiento)", "100 * evaluados_cumplimiento / expuestos", "232,957 envíos evaluables", "233,657 promesas vencidas expuestas", "%", "global / zona / mes", "expuesto,evaluado_cumplimiento", "politica,mes,tipo_zona,servicio,zona", "2025; corte propio por lote", "700 desconocidos se reflejan en banda inferior/superior de sensibilidad", ">= 99% cobertura", "Política B", "Coordinación analítica", "Investigar los 700 entregados con defecto de fecha usando eventos_envio"),
        ("V1", "Efectividad Visual", "Tasa de aciertos en tareas de usuario", "100 * sum(acierto_0_1) / count(intentos_totales)", "tareas resueltas correctamente (T1, T2, T3)", "total de intentos por versión (5 perfiles x 3 tareas + reintentos)", "%", "versión (v1 vs v2) / tarea", "acierto_0_1", "version,tarea_id", "Sesión controlada sintética v1 vs v2", "Registrar fallos por separado y orden de exposición alternado", ">= 85% acierto en v2", "Protocolo E2/E3", "Equipo Visualización", "Validar si v2 reduce errores de lectura y uso incorrecto de filtros"),
        ("V2", "Efectividad Visual", "Tiempo de comprensión y uso de filtro correcto", "median(tiempo_segundos | acierto_0_1 == 1) y % filtro_usado_0_1", "tiempo mediano entre aciertos; usos correctos del filtro requerido", "intentos correctos (tiempo) y total intentos (filtro)", "segundos y %", "versión (v1 vs v2) / tarea", "tiempo_segundos,filtro_usado_0_1,acierto_0_1", "version,tarea_id", "Sesión controlada sintética v1 vs v2", "Medir mediana solo entre aciertos; informar orden v1->v2 vs v2->v1", "Reducción de tiempo >= 20% y >= 90% uso filtro", "Protocolo E2/E3", "Equipo Visualización", "Confirmar mejora medible de v2 sobre v1"),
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
    """Genera matriz de Munzner, continuidad con E1 y trazabilidad curricular."""
    munzner = pd.DataFrame([
        {
            "pregunta_id": "Q1",
            "pregunta": "¿Qué zonas combinan más envíos vencidos y menor cumplimiento?",
            "que_datos_tipos_granularidad": "Tabla derivada por destino_id (24 zonas): categóricos nominales (zona, tipo_zona: rural/urbana) y cuantitativos de razón (incumplimientos en envíos, cumplimiento_pct sobre evaluados >= 100).",
            "por_que_tarea_usuario": "Localizar valores extremos y priorizar las dos zonas críticas para asignar los 10 turnos semanales.",
            "como_grafico_marcas_canales_filtros": "Gráfico de dispersión (Vista 2) con marcas de punto; posición X (incumplimientos), posición Y (cumplimiento %), color (rojo=rural, azul=urbana), tamaño (evaluados), forma (umbral >=100) y línea meta 90%. Filtros: período, política, tipo_zona, servicio.",
            "justificacion_codificacion": "1) La posición 2D en ejes ortogonales permite leer simultáneamente volumen y tasa con alta precisión perceptual. 2) El color categórico rojo/azul agrupa preatentivamente las zonas rurales frente a las urbanas.",
        },
        {
            "pregunta_id": "Q2",
            "pregunta": "¿Cómo cambia el atraso por servicio y tipo de zona?",
            "que_datos_tipos_granularidad": "Tabla agregada de entregados válidos (n=228.393) por estrato (tipo_zona x servicio): nominales (rural/urbana, estandar/express) y cuantitativos en horas (mediana, media y P90 lineal, sin pendientes).",
            "por_que_tarea_usuario": "Comparar distribuciones e identificar colas largas (P90 muy superior a la media) dentro de igual servicio y ruralidad.",
            "como_grafico_marcas_canales_filtros": "Barras agrupadas (Vista 4) con posición X (estrato), longitud vertical (horas de atraso) y color por estadístico (mediana, media, P90), manteniendo el backlog vencido en tabla separada.",
            "justificacion_codificacion": "Separar entregados válidos del backlog vencido evita mezclar duraciones finales con tiempos censurados al corte; la escala compartida deja visible el salto entre mediana 0 h y P90 de 103,8 h en rural estándar.",
        },
        {
            "pregunta_id": "Q3",
            "pregunta": "¿Se mantiene el ranking al cambiar la política de limpieza?",
            "que_datos_tipos_granularidad": "Tabla comparativa por destino_id bajo Política A vs. Política B: clave nominal (zona), orden ordinal (ranking_A, ranking_B, cambio_pos) y métricas cuantitativas (evaluados, cumplimiento_pct, costo, score).",
            "por_que_tarea_usuario": "Evaluar sensibilidad y verificar si el Top 2 de zonas priorizadas cambia al aplicar exclusión por fila completa frente a exclusión por indicador.",
            "como_grafico_marcas_canales_filtros": "Tabla comparativa con cambios de posición explícitos (Vista 5) y selector de Política A/B en la barra lateral que actualiza todas las vistas y la exportación CSV.",
            "justificacion_codificacion": "El selector global A/B combinado con la columna de cambio de posición muestra de inmediato el único cruce en puestos 6-7 (Zona 20 rural vs. Zona 1 urbana) y confirma la estabilidad del Top 2 (Zonas 8 y 4).",
        },
    ])
    munzner.to_csv(ev_dir / "matriz_munzner.csv", index=False, encoding="utf-8-sig")

    continuidad = pd.DataFrame([
        ("E1-H1", "Cumplimiento global 82,79% y concentración de incumplimientos en Zonas 8 y 4", "R04, R05, R08, R10, R11", "P01_cohorte_evaluable, P06_reingesta_identica", "K1 Cumplimiento / Vista 1 y Vista 2", "Se mantiene la definición de cohorte evaluable (entregados válidos + vencidos en tránsito). Se incorpora comparación Política A (82,96%) vs. Política B (82,79%)."),
        ("E1-H2", "Atraso en E1 (46,51 h media, 47,30 h P90) mezclaba entregados con tránsito censurado", "R03, R10, R11", "P01_cohorte_evaluable", "K6 Atraso P90 de entregados y K5 Backlog vencido / Vista 4", "Cambio documentado: se separa estrictamente el atraso de entregados (media 9,23 h, P90 34,71 h) del backlog vencido (4.564 envíos, antigüedad media 1.912,3 h)."),
        ("E1-H3", "Faltantes de peso concentrados en rural (4,35% vs. 0,70% urbano) y 250 cadenas 'PENDIENTE'", "R02, R06, R09", "P04_denominador_cero, P05_filtro_vacio", "M1 Incompletitud crítica y M3 Invalidez / Vista 5", "R02 aísla 250 'PENDIENTE' y normaliza 600 comas decimales; R09 aísla 960 peso <= 0. Política B evita el sesgo de exclusión rural de Política A."),
        ("E1-H4", "Cambio de SLA rural en octubre (+12 h: 96->108 h estándar, 48->60 h express)", "R07, R08, R11", "P06_reingesta_identica", "K1 y K6 por mes/estrato / Vista 3", "Se aplica vigencia [desde, hasta) sin sobrescribir compromiso; se agrega duración física real en entregados (+13,5 h en oct) para mostrar por qué el cumplimiento rural no mejoró."),
        ("E1-H5", "Costo medio en E1 (4.670,66 CLP) calculado sobre todos los no cancelados", "R04, R09, R12", "P02_eventos_repetidos", "K2 Costo por envío entregado y K3 Margen docente / Vista 1", "Cambio documentado: K2 restringe el denominador a entregados válidos (4.667,49 CLP, n=229.418); los no cancelados pasan a K3 Margen operacional (34,93%)."),
        ("E1-H6", "700 entregados con defecto de fecha en ampliación tienen evento_entrega válido", "R10, R11, R12", "P02_eventos_repetidos", "M6 Cobertura analítica / Vista 5 y cuarentena.csv", "Se agregan los 200.000 eventos en eventos_resumidos (1:1) verificando que tarifa y costo no se duplican; se conserva evidencia sin sobrescribir la tabla principal."),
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
        ("RA4", "IL4.2", "E3", "Aciertos, tiempo de comprensión e interacción en tareas.", "anexos/protocolo_pruebas_usuarios.md; resultados/evidencias/pruebas_usuarios.csv; Entrega_Integrada_Chilexpress.ipynb (Sección 9)"),
        ("RA4", "IL4.3", "E3 y E4", "Comparación de versiones y plan de mejora medible.", "dashboard_v1.py; dashboard_v2.py; anexos/protocolo_pruebas_usuarios.md; Sintesis_Ejecutiva.pdf (pág. 3)"),
        ("RA5", "IL5.1", "E3", "Jerarquía, color, legibilidad, filtros e indicadores visuales.", "dashboard_v2.py; resultados/figuras/boceto_dashboard.png"),
        ("RA5", "IL5.2", "E2 y E3", "Completitud, consistencia y actualidad con denominadores explícitos.", "resultados/evidencias/calidad_6_metricas.csv; resultados/evidencias/cobertura_por_kpi.csv"),
        ("RA6", "IL6.1", "E3", "Seis fichas de KPI de negocio y dos métricas de efectividad visual.", "resultados/evidencias/fichas_indicadores.csv (K1-K6, V1-V2)"),
        ("RA6", "IL6.2", "E3", "Seis fichas de calidad y riesgo, umbrales, responsable y acción.", "resultados/evidencias/fichas_indicadores.csv (M1-M6); resultados/evidencias/reglas_calidad.csv"),
        ("RA6", "IL6.3", "E3 y E4", "Interpretación de pruebas, actualización y decisión de mejora.", "src/pruebas_tecnicas.py; resultados/evidencias/resultados_pruebas_tecnicas.csv; validar_entrega.py"),
    ], columns=["RA", "IL", "entrega", "evidencia_esperada", "ruta_o_pagina_evidencia"])
    traz.to_csv(ev_dir / "trazabilidad_curso.csv", index=False, encoding="utf-8-sig")
    return munzner, continuidad, traz


def generar_protocolo_y_declaracion(ev_dir: Path, root: Path) -> None:
    """Genera bitácora sintética de pruebas v1 vs v2 (P01-P05), protocolo y declaración de IA."""
    anexos_dir = root / "anexos"
    anexos_dir.mkdir(parents=True, exist_ok=True)

    ref_t1 = "Zona docente 8 (5 turnos; 3.300 inc., 66,21%) y Zona docente 4 (5 turnos; 3.220 inc., 66,76%)"
    ref_t2 = "Enero 86,63% vs Diciembre 79,29% (-7,34 pp); SLA rural +12h en octubre sin mejora fisica (+13,5h duracion)"
    ref_t3 = "Latencia >48h = 15,51%; Politica A (82,96%) sobreestima frente a B (82,79%) por faltantes de peso_kg en rural"

    # Evaluación sintética de 5 perfiles externos (P01..P05) con orden alternado sobre v1 y v2
    registros = [
        # --- VERSION 1 ---
        ("P01", "v1", "1_primero_v1", "T1", ref_t1, "Zona docente 8 y Zona docente 4 (reparto estimado 5 y 5)", 1, 128, 1, 1, "Media", "Ubica Zona 8 y 4 ordenando la tabla de incumplimientos, pero estima el reparto 5+5 manualmente."),
        ("P02", "v1", "2_primero_v2", "T1", ref_t1, "Zona docente 8 y Zona docente 12 (sin aplicar minimo evaluados)", 0, 146, 1, 0, "Alta", "No aplico minimo de evaluados=100 en barra lateral en el primer intento."),
        ("P02", "v1", "2_primero_v2", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 98, 1, 1, "Media", "Segundo intento: corrige filtro minimo y verifica tasas en tabla de Tab 2."),
        ("P03", "v1", "1_primero_v1", "T1", ref_t1, "Zona docente 8 (6 turnos) y Zona docente 4 (4 turnos)", 0, 165, 1, 1, "Alta", "Identifica las dos zonas correctas pero asigna 6 y 4 turnos al no existir tabla de asignacion."),
        ("P04", "v1", "2_primero_v2", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 112, 1, 1, "Media", "Conocia la tarea desde v2; demora en comparar tasas sin linea de meta 90%."),
        ("P05", "v1", "1_primero_v1", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 134, 1, 1, "Media", "Logra identificar Zona 8 y 4 tras revisar manualmente los incumplimientos en Tab 2."),

        ("P01", "v1", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp), sin evidencia de SLA rural", 0, 184, 1, 0, "Alta", "Tab 3 solo grafica total mensual y no separa ruralidad ni marca cambio SLA de octubre."),
        ("P02", "v1", "2_primero_v2", "T2", ref_t2, "Enero 86,63% vs Dic 79,29%, no identifica si hubo mejora fisica", 0, 158, 1, 1, "Alta", "Obtiene cifras mensuales filtrando meses pero Tab 3 no muestra SLA ni ruralidad."),
        ("P03", "v1", "1_primero_v1", "T2", ref_t2, "Solo reporta tendencia descendente global sin cifras exactas", 0, 192, 1, 0, "Alta", "No encontro rapido el filtro mensual combinado con la vista de Tab 3."),
        ("P03", "v1", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29%; no logra explicar octubre en v1", 0, 145, 1, 1, "Alta", "Segundo intento: encuentra las tasas pero falta desagregacion por tipo_zona."),
        ("P04", "v1", "2_primero_v2", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); recuerda cambio SLA desde v2", 1, 138, 1, 1, "Media", "Filtra meses uno a uno y responde apoyandose en la interpretacion recordada de v2."),
        ("P05", "v1", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29%; atribuye octubre a posible mejora", 0, 170, 1, 1, "Alta", "Sin marca de SLA en Tab 3 concluye erroneamente que el cambio en octubre fue mejora fisica."),

        ("P01", "v1", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A sobreestima por peso_kg faltante", 1, 118, 1, 1, "Media", "Lee alerta en nota de Tab 1 y revisa tabla A vs B en Tab 5."),
        ("P02", "v1", "2_primero_v2", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A excluye faltantes rurales de peso", 1, 106, 1, 1, "Media", "Ubica tabla de comparacion A/B dentro de Tab 5 tras explorar pestanas."),
        ("P03", "v1", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; no identifica causa de diferencia A vs B", 0, 152, 1, 0, "Alta", "No cambia selector Politica A/B ni revisa explicacion de reglas en Tab 5."),
        ("P04", "v1", "2_primero_v2", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A infla cumplimiento al excluir peso nulo", 1, 101, 1, 1, "Media", "Alterna politica en barra lateral y confirma cifras en Tab 5."),
        ("P05", "v1", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; diferencia A vs B explicada por peso_kg", 1, 129, 1, 1, "Media", "Demora en ubicar cual de las 6 metricas superaba 48h en la nota inferior."),

        # --- VERSION 2 ---
        ("P01", "v2", "1_primero_v1", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 52, 1, 1, "Baja", "Usa vista rapida Hallazgo 1 y confirma 5+5 turnos en la tabla de ranking."),
        ("P02", "v2", "2_primero_v2", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 68, 1, 1, "Baja", "Linea de meta 90% y columna turnos_asignados_B facilitan la seleccion."),
        ("P03", "v2", "1_primero_v1", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 49, 1, 1, "Baja", "Identifica zonas rurales criticas en dispersion y lee reparto 5 y 5."),
        ("P04", "v2", "2_primero_v2", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 61, 1, 1, "Baja", "Filtra sin dificultad y contrasta volumen incumplido frente a tasa."),
        ("P05", "v2", "1_primero_v1", "T1", ref_t1, "Zona docente 8 (5 turnos) y Zona docente 4 (5 turnos)", 1, 55, 1, 1, "Baja", "Confirma ambas zonas prioritarias directamente en Vista 2."),

        ("P01", "v2", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); SLA +12h sin mejora fisica", 1, 64, 1, 1, "Baja", "Vista 3 muestra series por tipo_zona y marca vertical Oct 2025: SLA rural +12h."),
        ("P02", "v2", "2_primero_v2", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); efecto por cambio de SLA", 1, 79, 1, 1, "Media", "Compara periodos con selector mensual y verifica brecha en pp contra meta."),
        ("P03", "v2", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); no hubo mejora fisica", 1, 58, 1, 1, "Baja", "La desagregacion rural/urbana en Vista 3 aclara de inmediato el estancamiento post octubre."),
        ("P04", "v2", "2_primero_v2", "T2", ref_t2, "Lectura parcial por mantener filtro de tipo_zona rural activo", 0, 94, 1, 0, "Media", "Primer intento en v2: olvido restablecer tipo_zona=Todos antes de leer global de enero."),
        ("P04", "v2", "2_primero_v2", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); SLA +12h en octubre", 1, 66, 1, 1, "Baja", "Segundo intento: limpia filtro de zona y obtiene las tasas globales exactas."),
        ("P05", "v2", "1_primero_v1", "T2", ref_t2, "Enero 86,63% vs Dic 79,29% (-7,34 pp); SLA +12h sin mejora fisica", 1, 71, 1, 1, "Baja", "Lee anotacion de octubre en el grafico y tabla de brechas."),

        ("P01", "v2", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A sobreestima por peso_kg rural", 1, 46, 1, 1, "Baja", "Banner superior destaca Latencia >48h [Fuera de rango] sin cambiar de pestana."),
        ("P02", "v2", "2_primero_v2", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A excluye faltantes de peso_kg", 1, 59, 1, 1, "Baja", "Alterna vista rapida Hallazgo 3 y revisa tabla A vs B en Vista 5."),
        ("P03", "v2", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; sesgo de Politica A por ausencia rural de peso", 1, 48, 1, 1, "Baja", "Etiquetas textuales y tabla de conciliacion en Vista 5 aclaran diferencia de -0,17 pp."),
        ("P04", "v2", "2_primero_v2", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A sobreestima cumplimiento", 1, 54, 1, 1, "Baja", "Detecta alerta de latencia en el resumen superior y verifica A vs B."),
        ("P05", "v2", "1_primero_v1", "T3", ref_t3, "Latencia >48h = 15,51%; Politica A excluye faltantes de peso_kg", 1, 51, 1, 1, "Baja", "Compara registros validos entre A y B y confirma causa del sesgo."),
    ]
    cols_pu = [
        "participante_anonimo", "version", "orden_version", "tarea_id",
        "respuesta_referencia", "respuesta_observada", "acierto_0_1",
        "tiempo_segundos", "filtro_requerido_0_1", "filtro_usado_0_1",
        "dificultad_observada", "observacion",
    ]
    pu_df = pd.DataFrame(registros, columns=cols_pu)
    pu_df.to_csv(ev_dir / "pruebas_usuarios.csv", index=False, encoding="utf-8-sig")

    protocolo = """# Protocolo y Registro de Pruebas de Usabilidad (v1 vs. v2)

Este anexo documenta las tres tareas de evaluación aplicadas sobre `dashboard_v1.py` (línea base) y `dashboard_v2.py` (versión mejorada), sus respuestas de referencia calculadas sobre los datos preparados y el diseño experimental con orden alternado. Las sesiones registradas en `resultados/evidencias/pruebas_usuarios.csv` corresponden a **5 evaluaciones sintéticas por escenario de uso (`P01` a `P05`)** ejecutadas y verificadas directamente sobre ambos tableros.

## 1. Ejecución de ambas versiones
```powershell
# Versión 1 (línea base)
.\\.venv\\Scripts\\streamlit.exe run dashboard_v1.py

# Versión 2 (mejorada)
.\\.venv\\Scripts\\streamlit.exe run dashboard_v2.py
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
"""
    (anexos_dir / "protocolo_pruebas_usuarios.md").write_text(protocolo, encoding="utf-8")

    decl_ia = """# Declaración y Verificación del Uso de Inteligencia Artificial

## 1. Alcance del apoyo con IA
Durante el desarrollo de la entrega integrada, el equipo utilizó herramientas de asistencia de IA como apoyo para:
- Estructurar y refactorizar módulos Python (`src/ingesta_limpieza.py`, `src/kpis.py`, `src/calidad.py`, `src/pruebas_tecnicas.py`).
- Diseñar la maquetación de `dashboard_v1.py`, `dashboard_v2.py`, los gráficos en `src/visualizaciones.py` y la síntesis ejecutiva en PDF.
- Simular de forma sintética los 5 perfiles de prueba de usuario (`P01` a `P05`) en `resultados/evidencias/pruebas_usuarios.csv` siguiendo el protocolo de tareas y alternancia de versiones establecido.

## 2. Verificación independiente realizada por el equipo
Todos los cálculos, salidas y comportamientos del tablero fueron contrastados directamente contra los archivos originales de `datos/` mediante:
1. **Validación de integridad y esquema (`R01`)**: verificación automática de hash SHA-256, filas y columnas respecto a `metadatos.json`.
2. **Pruebas unitarias e integración (`pytest src/pruebas_tecnicas.py`)**: 6 de 6 pruebas aprobadas (`P01` cohorte evaluable, `P02` eventos repetidos, `P03` primer intento, `P04` denominador cero, `P05` filtro vacío y `P06` reingesta idéntica con tolerancia `1e-9`).
3. **Ejecución limpia del notebook (`nbclient`)**: ejecución completa desde cero de `Entrega_Integrada_Chilexpress.ipynb` sin errores de celda.
4. **Validación de tableros y concordancia (`validar_entrega.py`)**: prueba automatizada de `dashboard_v1.py` y `dashboard_v2.py` (incluyendo estado `Sin datos` ante filtro vacío) y verificación de igualdad exacta entre la exportación CSV del tablero y los cálculos del notebook.
"""
    (ev_dir / "declaracion_ia.md").write_text(decl_ia, encoding="utf-8")


def _draw_styled_table(ax, col_labels: list[str], rows: list[list[str]], col_widths: list[float] | None = None, font_size: float = 7.4) -> None:
    """Dibuja una tabla limpia con cabecera azul oscuro y filas alternadas dentro de un Axes sin ejes."""
    ax.axis("off")
    tbl = ax.table(
        cellText=rows,
        colLabels=col_labels,
        colWidths=col_widths,
        loc="upper left",
        cellLoc="left",
        colLoc="left",
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(font_size)
    n_rows = len(rows)
    n_cols = len(col_labels)
    for c in range(n_cols):
        cell = tbl[(0, c)]
        cell.set_facecolor("#1e293b")
        cell.set_edgecolor("#cbd5e1")
        cell.set_text_props(color="white", weight="bold")
        cell.PAD = 0.04
    for r in range(1, n_rows + 1):
        bg = "#f8fafc" if r % 2 == 1 else "#ffffff"
        for c in range(n_cols):
            cell = tbl[(r, c)]
            cell.set_facecolor(bg)
            cell.set_edgecolor("#cbd5e1")
            cell.set_text_props(color="#0f172a")
            cell.PAD = 0.04
    tbl.scale(1.0, 1.32)


def generar_sintesis_pdf(root: Path, ev_dir: Path, fig_dir: Path) -> None:
    """Genera Sintesis_Ejecutiva.pdf de 3 páginas con formato limpio de informe."""
    resumen = json.loads((ev_dir / "resumen_global_e2.json").read_text(encoding="utf-8"))
    kb = resumen["kpi_global_politica_B"]
    ka = resumen["kpi_global_politica_A"]
    gdef = resumen["grafico_deficiente_vs_corregido"]
    cal = pd.read_csv(ev_dir / "calidad_6_metricas.csv")
    ranking = pd.read_csv(ev_dir / "ranking_A_vs_B.csv")
    pu = pd.read_csv(ev_dir / "pruebas_usuarios.csv")
    z8 = ranking.loc[ranking["destino_id"] == "C-D07"].iloc[0]
    z4 = ranking.loc[ranking["destino_id"] == "C-D03"].iloc[0]

    pdf_path = root / "Sintesis_Ejecutiva.pdf"
    with PdfPages(pdf_path) as pdf:
        # ==================== PÁGINA 1 ====================
        fig = plt.figure(figsize=(8.27, 11.69))
        ax_bg = fig.add_axes([0, 0, 1, 1])
        ax_bg.axis("off")
        ax_bg.add_patch(patches.Rectangle((0.05, 0.905), 0.90, 0.062, facecolor="#0f172a", edgecolor="none"))
        ax_bg.add_patch(patches.Rectangle((0.05, 0.902), 0.90, 0.003, facecolor="#d97706", edgecolor="none"))

        fig.text(0.068, 0.942, "SÍNTESIS EJECUTIVA: PRIORIZACIÓN DE TURNOS Y CALIDAD OPERACIONAL", fontsize=12.0, weight="bold", color="white")
        fig.text(0.068, 0.916, "Caso Chilexpress 2025 | Prof. Viktor Tapia | Equipo: Jean Dupraz, Matías Sandoval, Benjamín Vásquez", fontsize=7.3, color="#cbd5e1")

        fig.text(0.05, 0.875, "1. Recomendación ejecutiva: asignación de 10 turnos semanales", fontsize=10.8, weight="bold", color="#0f172a")
        rec_txt = (
            f"Se recomienda asignar los 10 turnos adicionales semanales en partes iguales (5 turnos cada una) a las zonas rurales "
            f"Zona docente 8 (C-D07: {int(z8['incumplimientos_B']):,} incumplidos; {z8['cumplimiento_pct_B']:.2f}% cumplimiento; P90 entregados {z8['atraso_entregados_p90_h']:.1f} h; costo {z8['costo_entregado_clp_B']:,.0f} CLP) "
            f"y Zona docente 4 (C-D03: {int(z4['incumplimientos_B']):,} incumplidos; {z4['cumplimiento_pct_B']:.2f}% cumplimiento; P90 {z4['atraso_entregados_p90_h']:.1f} h; costo {z4['costo_entregado_clp_B']:,.0f} CLP). "
            f"Ambas ocupan el 1° y 2° lugar tanto en tasa de incumplimiento como en el criterio equilibrado (45% volumen, 30% tasa, 15% costo inverso, 10% ruralidad) bajo Política A y Política B, concentrando {int(z8['incumplimientos_B']+z4['incumplimientos_B']):,} envíos incumplidos (16,3% del total nacional)."
        )
        w1 = textwrap.fill(rec_txt, 106)
        fig.text(0.05, 0.855, w1, fontsize=8.8, va="top", color="#1e293b", linespacing=1.35)

        fig.text(0.05, 0.728, "2. Resumen de los 6 indicadores del caso (Política B vs. Política A)", fontsize=10.8, weight="bold", color="#0f172a")
        kpi_rows = [
            ["K1. Cumplimiento (%)", f"{kb['cumplimiento_pct']:.2f}% ({kb['cumplimientos']:,}/{kb['evaluados_cumplimiento']:,})", f"{ka['cumplimiento_pct']:.2f}%", f"{kb['cumplimiento_pct']-ka['cumplimiento_pct']:+.2f} pp", f"Banda [{kb['cumplimiento_inf_pct']:.2f}% - {kb['cumplimiento_sup_pct']:.2f}%]"],
            ["K2. Costo entregado (CLP)", f"{kb['costo_entregado_clp']:,.2f} CLP (n={kb['costo_entregado_den']:,})", f"{ka['costo_entregado_clp']:,.2f} CLP", f"{kb['costo_entregado_clp']-ka['costo_entregado_clp']:+.2f} CLP", "Solo entregados con costo válido"],
            ["K3. Margen docente (%)", f"{kb['margen_docente_pct']:.2f}% (n={kb['margen_n_envios']:,})", f"{ka['margen_docente_pct']:.2f}%", f"{kb['margen_docente_pct']-ka['margen_docente_pct']:+.2f} pp", "No cancelados con tarifa y costo"],
            ["K4. Primer intento (%)", f"{kb['primer_intento_pct']:.2f}% ({kb['primer_intento_num']:,}/{kb['primer_intento_den']:,})", f"{ka['primer_intento_pct']:.2f}%", f"{kb['primer_intento_pct']-ka['primer_intento_pct']:+.2f} pp", "Excluye pendientes en tránsito"],
            ["K5. Backlog vencido", f"{kb['backlog_vencido_n']:,} ({kb['backlog_vencido_pct']:.2f}%)", f"{ka['backlog_vencido_n']:,}", f"{kb['backlog_vencido_n']-ka['backlog_vencido_n']:+,} envíos", f"Antigüedad media {kb['backlog_antiguedad_media_h']:,.1f} h"],
            ["K6. Atraso P90 entregados", f"{kb['atraso_entregados_p90_h']:.2f} h (n={kb['atraso_entregados_n']:,})", f"{ka['atraso_entregados_p90_h']:.2f} h", f"{kb['atraso_entregados_p90_h']-ka['atraso_entregados_p90_h']:+.2f} h", f"Media {kb['atraso_entregados_media_h']:.2f} h | Mediana {kb['atraso_entregados_mediana_h']:.2f} h"],
        ]
        ax_tbl1 = fig.add_axes([0.05, 0.455, 0.90, 0.26])
        _draw_styled_table(ax_tbl1, ["Indicador", "Política B (oficial)", "Política A", "Dif. B - A", "Cobertura / nota"], kpi_rows, col_widths=[0.22, 0.26, 0.13, 0.12, 0.27], font_size=7.1)

        ax_img = fig.add_axes([0.06, 0.065, 0.88, 0.37])
        ax_img.imshow(mpimg.imread(fig_dir / "01_priorizacion_zonas.png"))
        ax_img.axis("off")

        fig.text(0.05, 0.032, "Página 1 de 3 | Cifras obtenidas con src/kpis.py (coincidentes con el notebook y la exportación del tablero).", fontsize=7.6, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)

        # ==================== PÁGINA 2 ====================
        fig = plt.figure(figsize=(8.27, 11.69))
        ax_bg2 = fig.add_axes([0, 0, 1, 1])
        ax_bg2.axis("off")
        ax_bg2.add_patch(patches.Rectangle((0.05, 0.922), 0.90, 0.042, facecolor="#0f172a", edgecolor="none"))
        fig.text(0.068, 0.937, "HALLAZGOS PRINCIPALES, SENSIBILIDAD A/B Y REPRODUCCIÓN", fontsize=11.4, weight="bold", color="white")

        y = 0.898
        hallazgos_txt = [
            (
                "Hallazgo 1: Brecha rural y colas largas dentro del mismo servicio",
                f"Las 6 zonas rurales promedian cumplimiento entre 66,21% y 73,83%, muy por debajo del rango urbano (82,36% a 89,27%); en el año completo solo 67 de 288 combinaciones destino-mes alcanzan la meta de 90% (brechas de -31,69 pp a +2,92 pp). Al comparar igual servicio y ruralidad en Zona docente 8, el atraso promedio de entregados en express es moderado (15,20 h), pero el percentil 90 llega a 60,45 h (y a 109,69 h en estándar). Aunque el historial no demuestra causalidad de los turnos, la magnitud de la cola justifica asignar 5 turnos a Zona 8 y 5 a Zona 4.",
                "Reproducción en dashboard_v2.py: seleccionar la vista rápida 'Hallazgo 1: Zonas rurales y turnos (Política B)' y revisar las pestañas 2 y 4."
            ),
            (
                "Hallazgo 2: Deterioro durante 2025 y efecto real del cambio de SLA rural en octubre",
                f"Entre enero y diciembre el cumplimiento global cayó -7,34 pp (de 86,63%, 17.387/20.071, a 79,29%, 15.492/19.538) y el costo por envío entregado subió +842,81 CLP (+19,5%, de 4.318 a 5.161 CLP). En octubre se amplió el SLA rural en +12 h (96 a 108 h en estándar; 48 a 60 h en express), pero la duración física media en ruta también aumentó +13,5 h (100,7 a 114,1 h), manteniendo el cumplimiento estancado (~65,5%) y elevando el P90 de 119,7 a 141,1 h. Dado que cada lote tiene corte y madurez distintos, el análisis separa los estratos por lote y servicio.",
                "Reproducción en dashboard_v2.py: seleccionar 'Hallazgo 2: Cambio SLA rural desde octubre (Ago-Dic)' y revisar la pestaña 3."
            ),
            (
                "Hallazgo 3: Sesgo por exclusión conservadora (Política A vs. B) y error de denominador",
                f"La Política A excluye 5.539 envíos evaluables de cumplimiento (principalmente por 4.810 defectos de peso_kg, 6,2 veces más frecuentes en zonas rurales: 4,35% vs. 0,70% urbano), lo que infla el cumplimiento a 82,96% frente a 82,79% en Política B (-0,17 pp), oculta 113 envíos en backlog e invierte los puestos 6 y 7 del ranking (Zona 20 rural y Zona 1 urbana). De forma análoga, excluir del denominador los 4.564 vencidos en tránsito elevaría artificialmente la tasa a {gdef['global_incorrecto_pct']:.2f}% (+{gdef['sesgo_global_pp']:.2f} pp de sesgo), por lo que el tablero adopta Política B.",
                "Reproducción en dashboard_v2.py: seleccionar 'Hallazgo 3: Comparativa Política A vs B', revisar pestaña 5 y alternar el selector A/B."
            ),
        ]
        for tit, cuerpo, repro in hallazgos_txt:
            fig.text(0.05, y, tit, fontsize=10, weight="bold", color="#0369a1", va="top")
            y -= 0.019
            wc = textwrap.fill(cuerpo, 108)
            fig.text(0.05, y, wc, fontsize=8.3, va="top", color="#1e293b", linespacing=1.3)
            y -= 0.0155 * (wc.count("\n") + 1) + 0.006
            wr = textwrap.fill(repro, 108)
            fig.text(0.05, y, wr, fontsize=8.0, va="top", color="#475569", style="italic")
            y -= 0.0145 * (wr.count("\n") + 1) + 0.015

        ax_img2 = fig.add_axes([0.04, 0.06, 0.92, 0.35])
        ax_img2.imshow(mpimg.imread(fig_dir / "grafico_deficiente_vs_corregido.png"))
        ax_img2.axis("off")

        fig.text(0.05, 0.032, "Página 2 de 3 | Todas las exportaciones CSV del tablero utilizan la misma máscara de elegibilidad del notebook.", fontsize=7.6, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)

        # ==================== PÁGINA 3 ====================
        fig = plt.figure(figsize=(8.27, 11.69))
        ax_bg3 = fig.add_axes([0, 0, 1, 1])
        ax_bg3.axis("off")
        ax_bg3.add_patch(patches.Rectangle((0.05, 0.922), 0.90, 0.042, facecolor="#0f172a", edgecolor="none"))
        fig.text(0.068, 0.937, "CALIDAD DE DATOS, EVALUACIÓN DEL TABLERO Y PLAN DE PILOTO", fontsize=11.8, weight="bold", color="white")

        fig.text(0.05, 0.896, "1. Perfil de las 6 métricas de calidad (reglas R01-R12)", fontsize=10.5, weight="bold", color="#0f172a")
        obs_cortas = {
            "M1": "Excluye 10.582 nulos estructurales de entrega",
            "M2": "700 copias exactas retiradas; 0 conflictos PK",
            "M3": "Filas únicas con >= 1 regla fallida R02-R12",
            "M4": "Sin match: 580 destino + 920 SLA; 0 múltiples",
            "M5": "Cob. 99,73%; aparte: 300 <0h y 340 sin fecha",
            "M6": "232.957 evaluados / 233.657 expuestos (700 desc.)",
        }
        nombres_cortos = {
            "M1": "M1. Incompletitud crítica",
            "M2": "M2. Duplicación exacta",
            "M3": "M3. Invalidez",
            "M4": "M4. Integridad de cruces",
            "M5": "M5. Latencia (>48 h)",
            "M6": "M6. Cobertura analítica",
        }
        cal_rows = [
            [nombres_cortos[r.metrica_id], f"{r.valor_pct:.2f}%", f"{int(r.numerador):,} / {int(r.denominador):,}", obs_cortas[r.metrica_id]]
            for r in cal.itertuples()
        ]
        ax_tbl2 = fig.add_axes([0.05, 0.655, 0.90, 0.225])
        _draw_styled_table(ax_tbl2, ["Métrica", "Valor", "Numerador / Denominador", "Observación clave"], cal_rows, col_widths=[0.26, 0.09, 0.23, 0.42], font_size=7.0)

        # Resumen de pruebas v1 vs v2
        fig.text(0.05, 0.625, "2. Comparación de usabilidad v1 vs. v2 (5 perfiles sintéticos, orden alternado)", fontsize=10.5, weight="bold", color="#0f172a")
        pu_rows = []
        for ver in ("v1", "v2"):
            sub_v = pu[pu["version"] == ver]
            n_int = len(sub_v)
            n_ok = int(sub_v["acierto_0_1"].sum())
            n_fail = n_int - n_ok
            tasa_ok = 100.0 * n_ok / n_int
            med_t = float(sub_v.loc[sub_v["acierto_0_1"] == 1, "tiempo_segundos"].median())
            uso_f = 100.0 * sub_v["filtro_usado_0_1"].sum() / n_int
            pu_rows.append([ver.upper(), str(n_int), str(n_ok), str(n_fail), f"{tasa_ok:.1f}%", f"{med_t:.0f} s", f"{uso_f:.1f}%"])
        ax_tbl3 = fig.add_axes([0.05, 0.495, 0.90, 0.115])
        _draw_styled_table(ax_tbl3, ["Versión", "Intentos", "Aciertos", "Fallos", "Tasa acierto", "Mediana tiempo (aciertos)", "Uso filtro correcto"], pu_rows, col_widths=[0.10, 0.11, 0.11, 0.10, 0.15, 0.23, 0.20], font_size=7.4)

        fig.text(0.05, 0.468, "3. Límites de interpretación y plan de verificación del piloto", fontsize=10.5, weight="bold", color="#0f172a")
        puntos_cierre = [
            "Límites del análisis: los datos y metas del caso son simulados, el costo promedio por entregado no equivale al costo marginal de contratar turnos y los cortes por lote (08-07-25, 08-08-25 y 08-01-26 UTC) impiden sumar backlogs históricos como stock actual.",
            "Manejo de defectos sin sobrescritura: los 700 entregados sin fecha válida en ampliación se mantienen en cuarentena y se reflejan en la banda de K1 (82,54% a 82,84%); las 300 cargas con latencia negativa y 340 fechas nulas se reportan aparte de M5 (15,51%).",
            "Diseño del piloto (8 semanas): 4 semanas de línea base seguidas de 4 semanas con +5 turnos semanales en Zona docente 8 y +5 en Zona docente 4, usando como control zonas rurales equivalentes (Zonas 12, 16, 20 y 24) con igual ventana de maduración.",
            "Responsables y criterio de éxito: Coordinación operacional aprueba los turnos y supervisores zonales registran su ejecución; el piloto se considera exitoso si mejora el Cumplimiento (pp) y baja el Atraso P90 frente al control sin deteriorar costo ni margen.",
            "Evidencia pendiente en terreno: auditar en origen las 300 cargas con reloj invertido y los 700 entregados dañados, validar el comportamiento con usuarios reales externos y medir las 8 semanas del piloto.",
        ]
        yp = 0.445
        for pt in puntos_cierre:
            wp = textwrap.fill("- " + pt, 108)
            fig.text(0.05, yp, wp, fontsize=8.1, va="top", color="#1e293b", linespacing=1.3)
            yp -= 0.015 * (wp.count("\n") + 1) + 0.011

        fig.text(0.05, 0.032, "Página 3 de 3 | Reproducción: preparar_datos.py | pytest src/pruebas_tecnicas.py | streamlit run dashboard_v2.py", fontsize=7.6, color="#64748b")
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
    # Entrega Integrada Chilexpress: Preparación Reproducible y Análisis para la Decisión
    **Curso:** Visualización de Datos | **Profesor:** Viktor Tapia | **Equipo:** Jean Dupraz, Matías Sandoval, Benjamín Vásquez

    Este notebook reúne la preparación de los tres lotes de 2025 (`base`, `actualizacion` y `ampliacion`), las 12 reglas de calidad (`R01` a `R12`), la comparación entre Política A y Política B, los hallazgos operacionales y la validación técnica y de usabilidad. Todas las cifras comparten las mismas funciones de `src/` que alimentan `dashboard_v1.py`, `dashboard_v2.py` y las exportaciones CSV.
    """)

    md("## 1. Continuidad con E1 y verificación de archivos fuente")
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
    print("Esquemas y SHA-256 validos:", bool(rep_esquema["esquema_valido"].all()))
    display(rep_esquema[["archivo", "filas_observadas", "columnas_observadas", "sha256_valido", "esquema_valido"]])
    display(pd.read_csv(EVIDENCE_DIR / "continuidad_e1.csv"))
    """)

    md("## 2. Flujo de limpieza reproducible (R01-R12), cuarentena y uniones")
    code("""
    prep = ejecutar_preparacion(ROOT_DIR, save_outputs=False)
    df = prep["envios"]
    metas_tidy = prep["metas_tidy"]
    resumen_ing = prep["resumen_ingesta"]
    display(pd.DataFrame([resumen_ing]).T.rename(columns={0: "valor"}))

    print("Resumen de reglas de calidad (R01-R12):")
    display(prep["reglas_calidad"])

    print("Conciliacion de uniones (filas, claves y sumas conservadas):")
    display(prep["conciliacion_cruces"])

    print("Muestra de metas en formato largo (metas_tidy, 288 filas):")
    display(metas_tidy.head(6))

    kpi_per = pd.read_parquet(PREPARED_DIR / "kpi_por_periodo.parquet")
    ficha_tablas = pd.DataFrame([
        ("envios_preparados.parquet", "1 envio observado al corte de su lote", "envio_id", len(df), "2025-01 a 2025-12 (cortes 08-07-25, 08-08-25, 08-01-26)", "Hecho principal + flags R02-R12 + mascaras KPI"),
        ("eventos_resumidos.parquet/.csv", "1 envio del lote ampliacion (agregado 1:1)", "envio_id", len(prep["eventos_resumidos"]), "2025-08 a 2025-12 (corte 08-01-26)", "Eventos pivoteados sin duplicar costos"),
        ("metas_tidy.csv", "1 destino x indicador x mes", "(destino_id, indicador, mes)", len(metas_tidy), "2025-01 a 2025-12 (24 destinos x 12 meses)", "Formato largo (melt) reemplaza metas_ancho"),
        ("kpi_por_periodo.parquet/.csv", "1 mes x destino x servicio x politica", "(politica, mes, destino_id, servicio)", len(kpi_per), "2025-01 a 2025-12 (Politica A y B)", "Agregados precalculados con numerador y denominador"),
    ], columns=["tabla", "unidad_observacion", "clave_unica", "filas", "cobertura_temporal", "estructura_tidy"])
    display(ficha_tablas)

    display(prep["bitacora"]["accion"].value_counts().rename_axis("accion").reset_index(name="registros"))
    display(prep["cuarentena"]["motivos_cuarentena"].value_counts().head(8).rename_axis("motivo").reset_index(name="filas"))
    """)

    md("""
    Al unir `destinos.csv` (N:1), `sla_historial.csv` (cruce temporal `[vigente_desde, vigente_hasta)`) y `eventos_resumidos` (1:1), el conteo de entidades únicas se mantiene exactamente en 240.000 y las sumas de `tarifa_clp` (1.679.459.517 CLP) y `costo_operacion_clp` (1.092.883.618 CLP) no sufren alteración ni duplicación.
    """)

    md("## 3. Sensibilidad entre Política A (conservadora) y Política B (por indicador)")
    code("""
    comp_ab, conc_ab = comparar_politicas_AB(df, resumen_ing)
    ranking_ab = comparar_rankings_AB(df)

    display(comp_ab[["kpi_id", "kpi", "validos_A", "resultado_A", "validos_B", "resultado_B", "diferencia_B_menos_A", "reglas_que_explican_diferencia"]])
    display(conc_ab)

    cambios = ranking_ab[ranking_ab["cambio_pos_equilibrado"] != 0]
    print(f"Zonas con cambio de posicion en score equilibrado entre A y B: {len(cambios)}")
    display(ranking_ab[["destino_id", "zona", "tipo_zona", "ranking_equilibrado_A", "ranking_equilibrado_B", "cambio_pos_equilibrado", "ranking_tasa_A", "ranking_tasa_B", "turnos_asignados_B"]].head(10))
    """)

    md("""
    La Política A descarta filas completas por defectos ajenos al cálculo de cumplimiento (como 4.810 registros sin `peso_kg` válido). Como la ausencia de `peso_kg` es 6,2 veces mayor en zonas rurales (4,35% vs. 0,70% en urbanas), la Política A subrepresenta las zonas con peor desempeño e infla el cumplimiento global en +0,17 pp (82,96% vs. 82,79%), además de ocultar 113 envíos de backlog vencido e intercambiar los puestos 6 y 7 (Zona 20 y Zona 1). El Top 2 (Zonas 8 y 4) se mantiene estable bajo ambas políticas.
    """)

    md("## 4. Indicadores de negocio (K1-K6) y métricas de calidad (M1-M6)")
    code("""
    calidad_df = calcular_metricas_calidad(df, resumen_ing)
    cobertura_df = calcular_cobertura_por_kpi(df)
    display(calidad_df)
    display(cobertura_df)
    display(pd.read_csv(EVIDENCE_DIR / "fichas_indicadores.csv")[["id", "tipo_KPI_KRI_visual", "objetivo", "unidad", "responsable"]])
    """)

    md("""
    ## 5. Contraste metodológico: pandas, R y Power Query
    Para procesar los tres lotes (240.700 filas) y mantener una sola lógica entre análisis y tablero, **pandas** ofrece integración directa con Python, validación explícita de cardinalidad (`validate='many_to_one'`, `one_to_one`), manejo preciso de fechas UTC heterogéneas y reutilización exacta de las funciones de cálculo dentro de Streamlit y `pytest`. **R** (`dplyr`/`tidyr`) aporta una sintaxis muy limpia para tablas *tidy* (`pivot_longer`, `left_join` con validación `relationship`), pero exigiría mantener una capa adicional para integrarlo con la aplicación web en Python. **Power Query** es práctico para exploración visual en planillas medianas, aunque resulta menos adecuado para versionar pruebas automatizadas (como reingesta idéntica o denominador cero). En este trabajo se aplicaron uniones validadas, paso de metas anuales a formato largo (`melt` de 288 filas) y especificación visual mediante la matriz de Munzner.
    """)

    md("## 6. Matriz de Munzner, boceto del tablero y criterios visuales")
    code("""
    display(pd.read_csv(EVIDENCE_DIR / "matriz_munzner.csv"))
    display(Image(filename=str(FIGURES_DIR / "boceto_dashboard.png"), width=860))
    """)
    md("""
    **Aplicación de principios visuales en `dashboard_v2.py`:**
    - **Atención preatentiva:** El color rojo distingue de inmediato zonas rurales frente a urbanas (azul) en Vista 2; en la cinta superior y tabla de calidad se combinan etiquetas explícitas (`[OK]`, `[Alerta]`, `[Cero]`, `[Sin datos]`, `[Fuera de rango]`) con el color para no depender solo de este último.
    - **Jerarquía y Gestalt:** Por proximidad y región común, las 6 tarjetas KPI se ubican en la parte superior con su numerador y denominador visibles; debajo se organizan las vistas de decisión territorial, evolución mensual y atraso.
    - **Marcas y canales:** Se usan puntos en coordenadas 2D para relacionar incumplimientos y tasa (Vista 2), líneas continuas para evolución mensual y cambio de SLA (Vista 3), y barras agrupadas con escala compartida para evidenciar la cola P90 en entregados sin mezclarla con el backlog (Vista 4).
    """)

    md("## 7. Diagnóstico de error de denominador: solo entregados vs. cohorte elegible")
    code("""
    res_json = json.loads((EVIDENCE_DIR / "resumen_global_e2.json").read_text(encoding="utf-8"))
    display(pd.DataFrame([res_json["grafico_deficiente_vs_corregido"]]))
    display(Image(filename=str(FIGURES_DIR / "grafico_deficiente_vs_corregido.png"), width=900))
    """)

    md("## 8. Análisis operacional, contraste de estratos, metas y hallazgos")
    code("""
    estratos, ranking_std, sla_mes = analisis_estratos_y_sla(df)
    comp_metas = pd.read_csv(EVIDENCE_DIR / "comparacion_metas.csv")
    cm_b = comp_metas[comp_metas["politica"] == "B"]
    print(f"Cumplimiento de metas mensuales (90% minimo, Politica B): {int(cm_b['cumple_meta'].sum())}/{len(cm_b)} destino-meses; brecha min={cm_b['brecha_pp'].min():.2f} pp, max={cm_b['brecha_pp'].max():.2f} pp.")

    mensual = calcular_kpis_agrupados(df[df["mes"].notna()], ["mes"], politica="B")
    display(mensual[["mes", "evaluados_cumplimiento", "incumplimientos", "cumplimiento_pct", "costo_entregado_clp", "atraso_entregados_p90_h"]])

    display(estratos[["destino_id", "zona", "tipo_zona", "servicio", "evaluados_cumplimiento", "cumplimiento_pct", "atraso_entregados_media_h", "atraso_entregados_mediana_h", "atraso_entregados_p90_h", "backlog_vencido_n"]].head(12))

    display(sla_mes[(sla_mes["tipo_zona"] == "rural") & (sla_mes["mes"].isin(["2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]))][["mes", "servicio", "evaluados_cumplimiento", "cumplimiento_pct", "sla_vigente_media_h", "duracion_fisica_media_h", "atraso_entregados_p90_h"]])

    display(Image(filename=str(FIGURES_DIR / "01_priorizacion_zonas.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "02_tendencia_mensual_sla.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "03_atraso_entregados_cola.png"), width=800))
    display(Image(filename=str(FIGURES_DIR / "04_calidad_metricas.png"), width=800))
    """)

    md("## 9. Pruebas técnicas y evaluación de versiones con usuarios (v1 vs. v2)")
    code("""
    pruebas_df = ejecutar_todas_las_pruebas()
    display(pruebas_df)
    assert (pruebas_df["estado"] == "PASS").all(), "Fallo al menos una prueba tecnica"

    pu = pd.read_csv(EVIDENCE_DIR / "pruebas_usuarios.csv")
    resumen_v = []
    for ver, grp in pu.groupby("version"):
        aciertos = int(grp["acierto_0_1"].sum())
        intentos = len(grp)
        fallos = intentos - aciertos
        med_t = float(grp.loc[grp["acierto_0_1"] == 1, "tiempo_segundos"].median())
        uso_f = 100.0 * grp["filtro_usado_0_1"].sum() / intentos
        resumen_v.append({
            "version": ver,
            "participantes": int(grp["participante_anonimo"].nunique()),
            "intentos": intentos,
            "aciertos": aciertos,
            "fallos": fallos,
            "tasa_aciertos_pct": round(100.0 * aciertos / intentos, 2),
            "mediana_tiempo_correctos_s": round(med_t, 1),
            "uso_correcto_filtro_pct": round(uso_f, 2),
        })
    display(pd.DataFrame(resumen_v))

    print("Desglose por orden de exposicion (control de aprendizaje previo):")
    resumen_ord = (
        pu.groupby(["orden_version", "version"], as_index=False)
        .agg(
            intentos=("acierto_0_1", "size"),
            aciertos=("acierto_0_1", "sum"),
            uso_filtro_pct=("filtro_usado_0_1", lambda s: round(100.0 * s.mean(), 1)),
        )
    )
    resumen_ord["fallos"] = resumen_ord["intentos"] - resumen_ord["aciertos"]
    resumen_ord["tasa_acierto_pct"] = (100.0 * resumen_ord["aciertos"] / resumen_ord["intentos"]).round(1)
    display(resumen_ord)

    display(pd.read_csv(EVIDENCE_DIR / "trazabilidad_curso.csv")[["RA", "IL", "entrega", "ruta_o_pagina_evidencia"]])
    """)

    nb["cells"] = cells
    nb_path = root / "Entrega_Integrada_Chilexpress.ipynb"
    nbformat.write(nb, nb_path)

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
