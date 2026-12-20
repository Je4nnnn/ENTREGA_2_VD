# Declaración y Verificación del Uso de Inteligencia Artificial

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
