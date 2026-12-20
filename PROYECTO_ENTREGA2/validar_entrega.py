"""Validación integral e independiente de la Entrega Integrada en PROYECTO_ENTREGA2."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys
import nbformat
import pandas as pd
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR
from src.dashboard_core import construir_exportacion_resumen, filtrar_envios
from src.kpis import calcular_kpis_segmento
from src.pruebas_tecnicas import ejecutar_todas_las_pruebas


def main() -> None:
    print("1/6 Verificando SHA-256 de archivos originales en datos/...")
    meta = json.loads((ROOT / "metadatos.json").read_text(encoding="utf-8"))
    for f in meta["files"]:
        p = ROOT / f["archivo"]
        assert p.exists(), f"Falta fuente original: {p}"
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        assert digest == f["sha256"], f"Hash alterado en {f['archivo']}"

    print("2/6 Verificando tablas preparadas y evidencias...")
    required_files = [
        PREPARED_DIR / "envios_preparados.parquet",
        PREPARED_DIR / "eventos_resumidos.parquet",
        PREPARED_DIR / "metas_tidy.csv",
        PREPARED_DIR / "kpi_por_periodo.csv",
        PREPARED_DIR / "cuarentena.csv",
        EVIDENCE_DIR / "reglas_calidad.csv",
        EVIDENCE_DIR / "bitacora_decisiones.csv",
        EVIDENCE_DIR / "conciliacion_cruces.csv",
        EVIDENCE_DIR / "calidad_6_metricas.csv",
        EVIDENCE_DIR / "comparacion_A_vs_B.csv",
        EVIDENCE_DIR / "ranking_A_vs_B.csv",
        EVIDENCE_DIR / "fichas_indicadores.csv",
        EVIDENCE_DIR / "matriz_munzner.csv",
        EVIDENCE_DIR / "trazabilidad_curso.csv",
        EVIDENCE_DIR / "pruebas_usuarios.csv",
        EVIDENCE_DIR / "declaracion_ia.md",
        FIGURES_DIR / "grafico_deficiente_vs_corregido.png",
        FIGURES_DIR / "boceto_dashboard.png",
    ]
    for rf in required_files:
        assert rf.exists(), f"Falta artefacto requerido: {rf}"

    print("3/6 Verificando Sintesis_Ejecutiva.pdf (<= 3 páginas)...")
    pdf = PdfReader(ROOT / "Sintesis_Ejecutiva.pdf")
    assert 1 <= len(pdf.pages) <= 3, f"Sintesis_Ejecutiva.pdf tiene {len(pdf.pages)} páginas (máx 3)"
    assert all(len(p.extract_text().strip()) > 100 for p in pdf.pages), "Alguna página del PDF está vacía"

    print("4/6 Verificando Entrega_Integrada_Chilexpress.ipynb ejecutado sin errores...")
    nb = nbformat.read(ROOT / "Entrega_Integrada_Chilexpress.ipynb", as_version=4)
    for idx, cell in enumerate(nb.cells):
        if cell.cell_type == "code":
            assert cell.execution_count is not None, f"Celda {idx} sin ejecutar"
            errors = [o for o in cell.outputs if o.output_type == "error"]
            assert not errors, f"Error en celda {idx}: {errors}"

    print("5/6 Ejecutando 6 pruebas técnicas y verificando concordancia tablero vs notebook...")
    pruebas = ejecutar_todas_las_pruebas()
    assert (pruebas["estado"] == "PASS").all(), f"Pruebas fallidas:\n{pruebas}"

    envios = pd.read_parquet(PREPARED_DIR / "envios_preparados.parquet")
    # Filtro de prueba: meses 2025-10..12, tipo_zona='rural', servicio=['estandar', 'express'], Política B
    meses_t = ["2025-10", "2025-11", "2025-12"]
    df_sub = filtrar_envios(
        envios,
        meses_sel=meses_t,
        incluir_sin_fecha=False,
        tipos_zona_sel=["rural"],
        servicios_sel=["estandar", "express"],
        zonas_sel=sorted(envios["zona"].fillna("Sin catálogo").unique().tolist()),
        lotes_sel=["base", "actualizacion", "ampliacion"],
    )
    df_exp, _ = construir_exportacion_resumen(df_sub, politica="B", filtros_meta={"prueba": "concordancia"})
    kpi_nb = calcular_kpis_segmento(df_sub, politica="B")
    for col in ("cumplimiento_pct", "costo_entregado_clp", "margen_docente_pct", "primer_intento_pct", "backlog_vencido_n", "atraso_entregados_p90_h"):
        assert math.isclose(float(df_exp.loc[0, col]), float(kpi_nb[col]), abs_tol=1e-9), f"Discordancia en {col}"

    print("6/6 Probando dashboard_v1.py, dashboard_v2.py y caso filtro vacío ('Sin datos')...")
    for app_file in ("dashboard_v1.py", "dashboard_v2.py"):
        at = AppTest.from_file(str(ROOT / app_file), default_timeout=30)
        at.run()
        assert not at.exception, f"Excepción en {app_file}: {at.exception}"

    at_v2 = AppTest.from_file(str(ROOT / "dashboard_v2.py"), default_timeout=30)
    at_v2.run()
    at_v2.sidebar.selectbox[0].set_value("Filtro vacío (verificación Sin datos)").run()
    assert not at_v2.exception, f"Excepción con filtro vacío en dashboard_v2: {at_v2.exception}"
    assert any("Sin datos" in err.value for err in at_v2.error), "El filtro vacío no mostró mensaje 'Sin datos'"

    pu_df = pd.read_csv(EVIDENCE_DIR / "pruebas_usuarios.csv")
    assert pu_df["participante_anonimo"].nunique() >= 3, "Se requieren al menos 3 participantes en pruebas_usuarios.csv"
    assert set(["v1", "v2"]).issubset(set(pu_df["version"].unique())), "pruebas_usuarios.csv debe incluir v1 y v2"
    assert set(["T1", "T2", "T3"]).issubset(set(pu_df["tarea_id"].unique())), "pruebas_usuarios.csv debe incluir T1, T2 y T3"

    resumen_val = {
        "hashes_fuentes_ok": True,
        "paginas_sintesis_pdf": len(pdf.pages),
        "notebook_ejecutado_sin_errores": True,
        "pruebas_tecnicas_aprobadas": int((pruebas["estado"] == "PASS").sum()),
        "concordancia_exportacion_vs_notebook": True,
        "concordancia_muestra_Q4_rural_cumplimiento_pct": float(kpi_nb["cumplimiento_pct"]),
        "dashboard_v1_y_v2_ok": True,
        "filtro_vacio_sin_datos_ok": True,
        "participantes_pruebas_usuarios": int(pu_df["participante_anonimo"].nunique()),
        "registros_pruebas_usuarios": int(len(pu_df)),
    }
    (EVIDENCE_DIR / "verificacion_entrega2.json").write_text(
        json.dumps(resumen_val, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("\n=== VALIDACIÓN COMPLETA EXITOSA ===")
    print(json.dumps(resumen_val, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
