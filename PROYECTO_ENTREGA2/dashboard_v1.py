"""Dashboard Chilexpress — Versión 1 (Línea base funcional para pruebas A/B con usuarios)."""
from __future__ import annotations

from pathlib import Path
import sys
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[0]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import MIN_SEGMENTO_EVALUADOS
from src.dashboard_core import cargar_datos_dashboard, construir_exportacion_resumen, filtrar_envios
from src.kpis import calcular_kpis_agrupados, calcular_kpis_segmento, formatear_kpi

st.set_page_config(page_title="Chilexpress Dashboard v1 (Línea Base)", layout="wide")

data = cargar_datos_dashboard()
envios = data["envios"]
metas = data["metas"]
calidad = data["calidad"]
comp_ab = data["comp_ab"]
ranking_ab = data["ranking_ab"]

st.title("Chilexpress — Tablero Operacional (Versión 1)")
st.caption("Datos sintéticos docentes 2025 · Cortes UTC: 2025-07-08 (base), 2025-08-08 (actualización), 2026-01-08 (ampliación)")

# Filtros básicos en barra lateral
with st.sidebar:
    st.header("Filtros (v1)")
    politica = st.radio("Política de limpieza", ["B", "A"], index=0)
    meses_disp = sorted(envios["mes"].dropna().unique().tolist())
    meses_sel = st.multiselect("Meses", meses_disp, default=meses_disp)
    incluir_sin_fecha = st.checkbox("Incluir envíos sin fecha válida", value=True)
    tipos_disp = ["rural", "urbana", "sin_catalogo"]
    tipos_sel = st.multiselect("Tipo de zona", tipos_disp, default=tipos_disp)
    srv_disp = sorted(envios["servicio"].dropna().unique().tolist())
    srv_sel = st.multiselect("Servicio", srv_disp, default=srv_disp)
    zonas_disp = sorted(envios["zona"].fillna("Sin catálogo").unique().tolist())
    zonas_sel = st.multiselect("Zonas", zonas_disp, default=zonas_disp)
    lotes_disp = ["base", "actualizacion", "ampliacion"]
    lotes_sel = st.multiselect("Lotes", lotes_disp, default=lotes_disp)
    min_muestra = st.number_input("Mínimo evaluados por segmento", min_value=1, max_value=1000, value=MIN_SEGMENTO_EVALUADOS)

df_f = filtrar_envios(envios, meses_sel, incluir_sin_fecha, tipos_sel, srv_sel, zonas_sel, lotes_sel)
kpi = calcular_kpis_segmento(df_f, politica=politica)

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Resumen Ejecutivo",
    "2. Priorización de Zonas",
    "3. Tendencia Mensual",
    "4. Atraso de Entregados",
    "5. Calidad, Política A/B y Exportación",
])

with tab1:
    st.subheader(f"Indicadores Generales (Política {politica})")
    if kpi["estado_resultado"] == "Sin datos":
        st.warning("Sin datos para la combinación de filtros seleccionada (denominador = 0 o filtro vacío).")
    c1, c2, c3 = st.columns(3)
    c1.metric("Cumplimiento", formatear_kpi(kpi["cumplimiento_pct"], "%"))
    c2.metric("Costo por envío entregado", formatear_kpi(kpi["costo_entregado_clp"], " CLP", 0))
    c3.metric("Margen operacional docente", formatear_kpi(kpi["margen_docente_pct"], "%"))
    c4, c5, c6 = st.columns(3)
    c4.metric("Entrega en primer intento", formatear_kpi(kpi["primer_intento_pct"], "%"))
    c5.metric("Backlog vencido", f"{kpi['backlog_vencido_n']:,}" if kpi["estado_resultado"] != "Sin datos" else "Sin datos")
    c6.metric("Atraso P90 entregados (sin pendientes)", formatear_kpi(kpi["atraso_entregados_p90_h"], " h"))
    st.info(
        f"Alertas de calidad (global): Incompletitud crítica = {calidad.loc[0, 'valor_pct']:.2f}% | "
        f"Duplicación = {calidad.loc[1, 'valor_pct']:.2f}% | Latencia >48h = {calidad.loc[4, 'valor_pct']:.2f}%"
    )

with tab2:
    st.subheader("Priorización Territorial")
    if len(df_f) == 0:
        st.warning("Sin datos para mostrar.")
    else:
        tmp = df_f.copy()
        tmp["zona"] = tmp["zona"].fillna("Sin catálogo")
        tmp["tipo_zona"] = tmp["tipo_zona"].fillna("sin_catalogo")
        z_df = calcular_kpis_agrupados(tmp, ["destino_id", "zona", "tipo_zona"], politica=politica, min_evaluados=int(min_muestra))
        z_df = z_df[z_df["evaluados_cumplimiento"] > 0].copy()
        if len(z_df) == 0:
            st.warning("Sin datos evaluables de cumplimiento.")
        else:
            fig = px.scatter(
                z_df,
                x="incumplimientos",
                y="cumplimiento_pct",
                color="tipo_zona",
                hover_name="zona",
                hover_data=["evaluados_cumplimiento", "costo_entregado_clp", "atraso_entregados_p90_h"],
                title="Cumplimiento vs Volumen de Incumplimientos por Zona",
            )
            st.plotly_chart(fig, width="stretch")
            st.dataframe(z_df.sort_values("incumplimientos", ascending=False), width="stretch")

with tab3:
    st.subheader("Tendencia Mensual")
    sub_m = df_f[df_f["mes"].notna()].copy()
    if len(sub_m) == 0:
        st.warning("Sin datos mensuales para los filtros seleccionados.")
    else:
        m_df = calcular_kpis_agrupados(sub_m, ["mes"], politica=politica)
        fig_m = px.line(m_df, x="mes", y="cumplimiento_pct", markers=True, title="Cumplimiento Mensual (%)")
        st.plotly_chart(fig_m, width="stretch")
        st.dataframe(m_df[["mes", "evaluados_cumplimiento", "cumplimientos", "incumplimientos", "cumplimiento_pct"]], width="stretch")

with tab4:
    st.subheader("Distribución del Atraso en Entregados (Excluye Pendientes)")
    sub_e = df_f[df_f["zona"].notna()].copy()
    if len(sub_e) == 0:
        st.warning("Sin datos para mostrar.")
    else:
        e_df = calcular_kpis_agrupados(sub_e, ["tipo_zona", "servicio"], politica=politica)
        st.dataframe(
            e_df[[
                "tipo_zona", "servicio", "atraso_entregados_n", "atraso_entregados_media_h",
                "atraso_entregados_mediana_h", "atraso_entregados_p90_h", "backlog_vencido_n",
            ]],
            width="stretch",
        )

with tab5:
    st.subheader("Diagnóstico de Calidad, Política A/B y Exportación")
    st.dataframe(calidad, width="stretch")
    st.subheader("Comparación Política A vs B")
    st.dataframe(comp_ab, width="stretch")

    filtros_meta = {
        "politica": politica,
        "meses": ",".join(meses_sel) if meses_sel else "NINGUNO",
        "tipo_zona": ",".join(tipos_sel) if tipos_sel else "NINGUNO",
        "servicio": ",".join(srv_sel) if srv_sel else "NINGUNO",
        "lotes": ",".join(lotes_sel) if lotes_sel else "NINGUNO",
    }
    df_res_exp, df_zonas_exp = construir_exportacion_resumen(df_f, politica, filtros_meta)
    st.download_button(
        "Exportar resumen KPI observado (CSV)",
        data=df_res_exp.to_csv(index=False, encoding="utf-8-sig"),
        file_name=f"chilexpress_v1_resumen_pol_{politica}.csv",
        mime="text/csv",
    )
    st.download_button(
        "Exportar desglose por zona filtrado (CSV)",
        data=df_zonas_exp.to_csv(index=False, encoding="utf-8-sig"),
        file_name=f"chilexpress_v1_zonas_pol_{politica}.csv",
        mime="text/csv",
    )
