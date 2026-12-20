"""Script maestro reproducible para preparación, calidad, comparación A/B, gráficos y pruebas."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.calidad import (
    calcular_cobertura_por_kpi,
    calcular_metricas_calidad,
    calcular_perfil_calidad_segmentado,
)
from src.config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR, ROOT_DIR
from src.ingesta_limpieza import ejecutar_preparacion
from src.kpis import calcular_kpis_segmento
from src.politicas_y_ranking import (
    analisis_estratos_y_sla,
    comparar_politicas_AB,
    comparar_rankings_AB,
    construir_kpi_por_periodo,
)
from src.pruebas_tecnicas import ejecutar_todas_las_pruebas
from src.visualizaciones import (
    generar_boceto_dashboard,
    generar_figuras_analiticas,
    generar_grafico_deficiente_vs_corregido,
)


def main() -> None:
    print("1/6 Ejecutando ingesta, limpieza R01-R12 y uniones...")
    prep = ejecutar_preparacion(ROOT_DIR, save_outputs=True)
    df = prep["envios"]
    metas_tidy = prep["metas_tidy"]
    resumen_ingesta = prep["resumen_ingesta"]

    print("2/6 Calculando 6 métricas de calidad y cobertura por KPI...")
    calidad_df = calcular_metricas_calidad(df, resumen_ingesta)
    cobertura_kpi_df = calcular_cobertura_por_kpi(df)
    perfil_seg_df = calcular_perfil_calidad_segmentado(df)

    print("3/6 Calculando KPIs globales, comparación Política A vs B y rankings...")
    kpi_global_b = calcular_kpis_segmento(df, politica="B")
    kpi_global_a = calcular_kpis_segmento(df, politica="A")
    comp_ab_df, conc_ab_df = comparar_politicas_AB(df, resumen_ingesta)
    ranking_ab_df = comparar_rankings_AB(df)

    print("4/6 Construyendo kpi_por_periodo, brechas contra metas, estratos y análisis SLA...")
    kpi_periodo_df, comp_metas_df = construir_kpi_por_periodo(df, metas_tidy)
    estratos_df, ranking_std_df, sla_mes_df = analisis_estratos_y_sla(df)

    # Guardar tablas preparadas y evidencias
    PREPARED_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    kpi_periodo_df.to_csv(PREPARED_DIR / "kpi_por_periodo.csv", index=False, encoding="utf-8-sig")
    kpi_periodo_df.to_parquet(PREPARED_DIR / "kpi_por_periodo.parquet", index=False)

    calidad_df.to_csv(EVIDENCE_DIR / "calidad_6_metricas.csv", index=False, encoding="utf-8-sig")
    cobertura_kpi_df.to_csv(EVIDENCE_DIR / "cobertura_por_kpi.csv", index=False, encoding="utf-8-sig")
    perfil_seg_df.to_csv(EVIDENCE_DIR / "perfil_calidad_segmentado.csv", index=False, encoding="utf-8-sig")
    comp_ab_df.to_csv(EVIDENCE_DIR / "comparacion_A_vs_B.csv", index=False, encoding="utf-8-sig")
    conc_ab_df.to_csv(EVIDENCE_DIR / "conciliacion_A_vs_B.csv", index=False, encoding="utf-8-sig")
    ranking_ab_df.to_csv(EVIDENCE_DIR / "ranking_A_vs_B.csv", index=False, encoding="utf-8-sig")
    comp_metas_df.to_csv(EVIDENCE_DIR / "comparacion_metas.csv", index=False, encoding="utf-8-sig")
    estratos_df.to_csv(EVIDENCE_DIR / "analisis_estratos_servicio_ruralidad.csv", index=False, encoding="utf-8-sig")
    ranking_std_df.to_csv(EVIDENCE_DIR / "ranking_estandarizado.csv", index=False, encoding="utf-8-sig")
    sla_mes_df.to_csv(EVIDENCE_DIR / "cambio_sla_mensual.csv", index=False, encoding="utf-8-sig")

    print("5/6 Generando gráficos (deficiente vs corregido, boceto y figuras analíticas)...")
    res_deficiente = generar_grafico_deficiente_vs_corregido(df, FIGURES_DIR)
    generar_boceto_dashboard(FIGURES_DIR)
    figs = generar_figuras_analiticas(df, ranking_ab_df, sla_mes_df, calidad_df, FIGURES_DIR)

    print("6/6 Ejecutando las 6 pruebas técnicas...")
    pruebas_df = ejecutar_todas_las_pruebas()
    pruebas_df.to_csv(EVIDENCE_DIR / "resultados_pruebas_tecnicas.csv", index=False, encoding="utf-8-sig")

    resumen_final = {
        "kpi_global_politica_B": kpi_global_b,
        "kpi_global_politica_A": kpi_global_a,
        "grafico_deficiente_vs_corregido": res_deficiente,
        "figuras_generadas": figs + ["grafico_deficiente_vs_corregido.png", "boceto_dashboard.png"],
        "pruebas_tecnicas_ok": bool((pruebas_df["estado"] == "PASS").all()),
    }
    (EVIDENCE_DIR / "resumen_global_e2.json").write_text(
        json.dumps(resumen_final, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("\n=== RESUMEN POLÍTICA B ===")
    print(json.dumps(kpi_global_b, indent=2, ensure_ascii=False))
    print("\n=== COMPARACIÓN A vs B ===")
    print(comp_ab_df[["kpi_id", "kpi", "validos_A", "resultado_A", "validos_B", "resultado_B", "diferencia_B_menos_A"]].to_string(index=False))
    print("\n=== TOP 6 RANKING ZONAS (A vs B) ===")
    print(ranking_ab_df[["destino_id", "zona", "tipo_zona", "ranking_equilibrado_A", "ranking_equilibrado_B", "cambio_pos_equilibrado", "turnos_asignados_B"]].head(6).to_string(index=False))
    print("\n=== PRUEBAS TÉCNICAS ===")
    print(pruebas_df.to_string(index=False))


if __name__ == "__main__":
    main()
