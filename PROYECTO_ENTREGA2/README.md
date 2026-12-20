# Chilexpress - Entrega Integrada (Preparación y Dashboard)

**Curso:** Visualización de Datos | **Profesor:** Viktor Tapia  
**Equipo:** Jean Dupraz, Matías Sandoval, Benjamín Vásquez  

> **Nota:** Los datos, metas y zonas de este caso son simulados para fines académicos y no representan resultados reales de Chilexpress.

---

## 1. Reproducir resultados y abrir el tablero (PowerShell)

Desde la raíz del proyecto (`PROYECTO_ENTREGA2`):

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Ejecutar preparación de datos (reglas R01-R12), calidad, políticas A/B, gráficos y pruebas
.\.venv\Scripts\python.exe preparar_datos.py

# 3. Ejecutar pruebas técnicas y verificación integral de la entrega
.\.venv\Scripts\python.exe -m pytest src\pruebas_tecnicas.py -v
.\.venv\Scripts\python.exe validar_entrega.py

# 4. Abrir el tablero principal (Versión 2)
.\.venv\Scripts\streamlit.exe run dashboard_v2.py
```

Para revisar la **Versión 1** (línea base utilizada en la comparación de versiones):
```powershell
.\.venv\Scripts\streamlit.exe run dashboard_v1.py
```

Para empaquetar el entregable final `Integrada_Chilexpress_EquipoXX.zip`:
```powershell
.\.venv\Scripts\python.exe empacar_zip.py --equipo EquipoXX
```

---

## 2. Estructura del repositorio

- `datos/`, `metadatos.json`, `diccionario_datos.csv`: archivos fuente sin modificar, verificados mediante SHA-256 (`R01`).
- `src/`: módulos compartidos por el flujo de preparación, el notebook, las pruebas y ambos tableros:
  - `src/ingesta_limpieza.py`: reglas `R01` a `R12`, bitácora de decisiones, cuarentena, uniones validadas y `metas_tidy`.
  - `src/kpis.py`: cálculo unificado de los 6 KPI (`Cumplimiento`, `Costo por envío entregado`, `Margen operacional docente`, `Entrega en primer intento`, `Backlog vencido`, `Atraso P90 de entregados`).
  - `src/calidad.py`: cálculo de las 6 métricas de calidad operacional y cobertura por indicador.
  - `src/politicas_y_ranking.py`: comparación Política A vs. Política B, conciliación de magnitudes y ranking para asignación de turnos.
  - `src/pruebas_tecnicas.py`: 6 pruebas unitarias y de integración ejecutables con `pytest`.
  - `src/visualizaciones.py`: generación de figuras analíticas, gráfico deficiente vs. corregido y boceto del tablero.
- `preparar_datos.py`: script maestro que regenera las tablas preparadas, evidencias numéricas y figuras en `resultados/`.
- `generar_documentos_y_evidencias.py`: genera fichas, trazabilidad, matriz de Munzner, protocolo y bitácora de usuarios, `Sintesis_Ejecutiva.pdf` y ejecuta `Entrega_Integrada_Chilexpress.ipynb`.
- `Entrega_Integrada_Chilexpress.ipynb`: notebook completo ejecutado en kernel limpio.
- `Sintesis_Ejecutiva.pdf`: informe ejecutivo de 3 páginas con decisión, cifras, reproducción en tablero y plan de verificación.
- `dashboard_v1.py` y `dashboard_v2.py`: versiones v1 y v2 del tablero en Streamlit.
- `resultados/tablas_preparadas/`: `envios_preparados.parquet`, `eventos_resumidos.parquet/.csv`, `metas_tidy.csv`, `kpi_por_periodo.csv/.parquet`, `cuarentena.csv`.
- `resultados/evidencias/`: `reglas_calidad.csv`, `bitacora_decisiones.csv`, `conciliacion_cruces.csv`, `calidad_6_metricas.csv`, `comparacion_A_vs_B.csv`, `ranking_A_vs_B.csv`, `fichas_indicadores.csv`, `matriz_munzner.csv`, `trazabilidad_curso.csv`, `continuidad_e1.csv`, `pruebas_usuarios.csv`, `declaracion_ia.md`.
- `anexos/protocolo_pruebas_usuarios.md`: protocolo de evaluación v1 vs. v2, respuestas de referencia y diseño alternado.

---

## 3. Verificación de concordancia entre tablero y notebook

1. Ejecutar `.\.venv\Scripts\streamlit.exe run dashboard_v2.py`.
2. Seleccionar la vista rápida **"Hallazgo 1: Zonas rurales y turnos (Política B)"** (o filtrar `2025-10` a `2025-12` y tipo de zona `rural`).
3. En la pestaña **5. Calidad, Política A/B y exportación**, descargar **"Exportar resumen KPI filtrado (CSV)"**.
4. Contrastar `cumplimiento_pct`, `evaluados_cumplimiento` y `atraso_entregados_p90_h` del CSV con `calcular_kpis_segmento` en `Entrega_Integrada_Chilexpress.ipynb` (chequeado automáticamente en `validar_entrega.py`).
