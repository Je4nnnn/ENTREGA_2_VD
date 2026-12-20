# Declaración y Verificación del Uso de Inteligencia Artificial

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
