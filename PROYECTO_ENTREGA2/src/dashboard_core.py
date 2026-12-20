"""Funciones compartidas de carga, filtrado y exportación para dashboard_v1 y dashboard_v2."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from .config import EVIDENCE_DIR, MIN_SEGMENTO_EVALUADOS, PREPARED_DIR
from .kpis import calcular_kpis_agrupados, calcular_kpis_segmento, formatear_kpi


@st.cache_data(show_spinner="Cargando base analítica preparada...")
def cargar_datos_dashboard() -> dict[str, pd.DataFrame]:
    """Carga las tablas preparadas y evidencias generadas por preparar_datos.py."""
    envios = pd.read_parquet(PREPARED_DIR / "envios_preparados.parquet")
    metas = pd.read_csv(PREPARED_DIR / "metas_tidy.csv")
    calidad = pd.read_csv(EVIDENCE_DIR / "calidad_6_metricas.csv")
    cobertura_kpi = pd.read_csv(EVIDENCE_DIR / "cobertura_por_kpi.csv")
    comp_ab = pd.read_csv(EVIDENCE_DIR / "comparacion_A_vs_B.csv")
    conc_ab = pd.read_csv(EVIDENCE_DIR / "conciliacion_A_vs_B.csv")
    ranking_ab = pd.read_csv(EVIDENCE_DIR / "ranking_A_vs_B.csv")
    sla_mes = pd.read_csv(EVIDENCE_DIR / "cambio_sla_mensual.csv")
    reglas = pd.read_csv(EVIDENCE_DIR / "reglas_calidad.csv")
    return {
        "envios": envios,
        "metas": metas,
        "calidad": calidad,
        "cobertura_kpi": cobertura_kpi,
        "comp_ab": comp_ab,
        "conc_ab": conc_ab,
        "ranking_ab": ranking_ab,
        "sla_mes": sla_mes,
        "reglas": reglas,
    }


def filtrar_envios(
    envios: pd.DataFrame,
    meses_sel: list[str],
    incluir_sin_fecha: bool,
    tipos_zona_sel: list[str],
    servicios_sel: list[str],
    zonas_sel: list[str],
    lotes_sel: list[str],
) -> pd.DataFrame:
    """Aplica filtros consistentes a todas las vistas y a la exportación."""
    m = pd.Series(True, index=envios.index)

    if meses_sel:
        if incluir_sin_fecha:
            m &= envios["mes"].isin(meses_sel) | envios["mes"].isna()
        else:
            m &= envios["mes"].isin(meses_sel)
    else:
        if incluir_sin_fecha:
            m &= envios["mes"].isna()
        else:
            return envios.iloc[0:0].copy()

    tz_col = envios["tipo_zona"].fillna("sin_catalogo")
    if tipos_zona_sel:
        m &= tz_col.isin(tipos_zona_sel)
    else:
        return envios.iloc[0:0].copy()

    if servicios_sel:
        m &= envios["servicio"].isin(servicios_sel)
    else:
        return envios.iloc[0:0].copy()

    zona_col = envios["zona"].fillna("Sin catálogo")
    if zonas_sel:
        m &= zona_col.isin(zonas_sel)
    else:
        return envios.iloc[0:0].copy()

    if lotes_sel:
        m &= envios["lote"].isin(lotes_sel)
    else:
        return envios.iloc[0:0].copy()

    return envios.loc[m].copy()


def construir_exportacion_resumen(
    df_filtrado: pd.DataFrame,
    politica: str,
    filtros_meta: dict[str, str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Genera las tablas exactas de exportación (resumen KPI + desglose por zona) según filtros activos."""
    res = calcular_kpis_segmento(df_filtrado, politica=politica)
    row_res = dict(res)
    for k, v in filtros_meta.items():
        row_res[f"filtro_{k}"] = v
    df_res = pd.DataFrame([row_res])

    if len(df_filtrado) == 0:
        df_zonas = calcular_kpis_agrupados(df_filtrado, ["destino_id", "zona", "tipo_zona"], politica=politica)
    else:
        tmp = df_filtrado.copy()
        tmp["destino_id"] = tmp["destino_id"].fillna("SIN_CATALOGO")
        tmp["zona"] = tmp["zona"].fillna("Sin catálogo")
        tmp["tipo_zona"] = tmp["tipo_zona"].fillna("sin_catalogo")
        df_zonas = calcular_kpis_agrupados(
            tmp,
            ["destino_id", "zona", "tipo_zona"],
            politica=politica,
            min_evaluados=MIN_SEGMENTO_EVALUADOS,
        )
        df_zonas["incumplimiento_pct"] = 100.0 - df_zonas["cumplimiento_pct"]
    return df_res, df_zonas
