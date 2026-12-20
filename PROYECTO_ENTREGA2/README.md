# Chilexpress — Entrega Integrada (Preparación + Dashboard)

**Curso:** Visualización de Datos · **Profesor:** Viktor Tapia  
**Equipo:** Jean Dupraz, Matías Sandoval, Benjamín Vásquez  
> **Nota:** Datos, metas, instalaciones y encargos son 100% sintéticos para docencia y no describen resultados reales de Chilexpress.

---

## 1. Reproducir desde cero en una carpeta nueva (PowerShell)

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Ejecutar preparación reproducible (R01-R12), calidad, políticas A/B, gráficos y pruebas
.\.venv\Scripts\python.exe preparar_datos.py

# 3. Ejecutar las 6 pruebas unitarias/integración y la validación completa de la entrega
.\.venv\Scripts\python.exe -m pytest src\pruebas_tecnicas.py -v
.\.venv\Scripts\python.exe validar_entrega.py

# 4. Abrir el tablero funcional (Versión 2 recomendada o Versión 1 línea base)
.\.venv\Scripts\streamlit.exe run dashboard_v2.py
```

Para inspeccionar la **Versión 1** conservada para las pruebas A/B con usuarios:
```powershell
.\.venv\Scripts\streamlit.exe run dashboard_v1.py
```

Para generar el entregable único `Integrada_Chilexpress_EquipoXX.zip` (reemplazar `EquipoXX` por el número de equipo asignado):
```powershell
.\.venv\Scripts\python.exe empacar_zip.py --equipo EquipoXX
```

---

## 2. Estructura de archivos y evidencias

- `datos/`, `metadatos.json`, `diccionario_datos.csv`: fuentes originales intactas verificadas por SHA-256 (`R01`).
- `src/`: código compartido por el pipeline, el notebook, las pruebas y ambos tableros:
  - `src/ingesta_limpieza.py`: reglas `R01`–`R12`, bitácora, cuarentena, uniones y `metas_tidy`.
  - `src/kpis.py`: cálculo único de los 6 KPI (`Cumplimiento`, `Costo por envío entregado`, `Margen operacional docente`, `Entrega en primer intento`, `Backlog vencido`, `Atraso P90 de entregados`).
  - `src/calidad.py`: las 6 métricas de calidad (`Incompletitud crítica`, `Duplicación exacta`, `Invalidez`, `Integridad de cruces`, `Latencia excesiva >48h`, `Cobertura analítica`).
  - `src/politicas_y_ranking.py`: comparación Política A vs B, conciliación de importes y ranking de turnos.
  - `src/pruebas_tecnicas.py`: 6 pruebas mínimas ejecutables (`pytest`).
- `preparar_datos.py`: genera todas las tablas preparadas y figuras en `resultados/`.
- `Entrega_Integrada_Chilexpress.ipynb`: notebook ejecutado desde cero en kernel limpio.
- `Sintesis_Ejecutiva.pdf`: síntesis ejecutiva de 3 páginas con recomendación, cifras, reproducción en tablero y plan de verificación.
- `dashboard_v1.py` y `dashboard_v2.py`: las dos versiones probadas del tablero Streamlit.
- `resultados/tablas_preparadas/`: `envios_preparados.parquet`, `eventos_resumidos.parquet/.csv`, `metas_tidy.csv`, `kpi_por_periodo.csv/.parquet`, `cuarentena.csv`.
- `resultados/evidencias/`: `reglas_calidad.csv`, `bitacora_decisiones.csv`, `conciliacion_cruces.csv`, `calidad_6_metricas.csv`, `comparacion_A_vs_B.csv`, `ranking_A_vs_B.csv`, `fichas_indicadores.csv`, `matriz_munzner.csv`, `trazabilidad_curso.csv`, `continuidad_e1.csv`, `pruebas_usuarios.csv`, `declaracion_ia.md`.
- `anexos/protocolo_pruebas_usuarios.md`: protocolo de prueba v1 vs v2 con respuestas de referencia exactas y alternancia de orden.

---

## 3. Cómo comprobar concordancia entre tablero y notebook
1. Abrir `dashboard_v2.py` y seleccionar el atajo **"Hallazgo 1: Zonas rurales prioritarias (Política B)"** (o filtrar manualmente `2025-10..2025-12` + `rural`).
2. En la **Vista 5**, pulsar **"Exportar resumen KPI filtrado (CSV)"**.
3. Comparar el valor de `cumplimiento_pct`, `evaluados_cumplimiento` y `atraso_entregados_p90_h` del CSV exportado con el resultado de `calcular_kpis_segmento` en `Entrega_Integrada_Chilexpress.ipynb` (validado automáticamente en `validar_entrega.py`).

---

## 4. Pendientes antes de subir el ZIP final
1. Ejecutar las pruebas reales con **3 a 5 participantes externos** usando `dashboard_v1.py` y `dashboard_v2.py` siguiendo `anexos/protocolo_pruebas_usuarios.md` y registrar los resultados en `resultados/evidencias/pruebas_usuarios.csv`.
2. Reemplazar `EquipoXX` por el número de equipo oficial al ejecutar `empacar_zip.py`.
