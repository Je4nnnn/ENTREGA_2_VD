"""Dashboard Chilexpress — Versión 2 (Mejorada tras revisión heurística y diseño Munzner/Gestalt)."""
from __future__ import annotations

from pathlib import Path
import sys
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[0]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import MIN_SEGMENTO_EVALUADOS
from src.dashboard_core import cargar_datos_dashboard, construir_exportacion_resumen, filtrar_envios
from src.kpis import calcular_kpis_agrupados, calcular_kpis_segmento, formatear_kpi

st.set_page_config(page_title="Chilexpress | Cumplimiento Operacional y Turnos (v2)", layout="wide")

st.markdown(
    """
    <style>
    div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 6px;
        padding: 10px 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

data = cargar_datos_dashboard()
envios = data["envios"]
metas = data["metas"]
calidad = data["calidad"]
cobertura_kpi = data["cobertura_kpi"]
comp_ab = data["comp_ab"]
conc_ab = data["conc_ab"]
ranking_ab = data["ranking_ab"]
reglas = data["reglas"]

st.title("Chilexpress | Cumplimiento Operacional y Asignación de Turnos (v2)")
st.caption(
    "Caso piloto: asignar 10 turnos semanales adicionales equilibrando volumen vencido, cumplimiento, costo y ruralidad. "
    "Base simulada 2025 | Cortes UTC: 08-07-2025, 08-08-2025 y 08-01-2026."
)

# Sidebar unificado con vistas rápidas para hallazgos y pruebas de usuario
meses_disp = sorted(envios["mes"].dropna().unique().tolist())
tipos_disp = ["rural", "urbana", "sin_catalogo"]
srv_disp = sorted(envios["servicio"].dropna().unique().tolist())
zonas_disp = sorted(envios["zona"].fillna("Sin catálogo").unique().tolist())
lotes_disp = ["base", "actualizacion", "ampliacion"]

with st.sidebar:
    st.header("Filtros y Población")
    vista_preset = st.selectbox(
        "Vistas rápidas",
        [
            "Año completo 2025 (vista general)",
            "Hallazgo 1: Zonas rurales y turnos (Política B)",
            "Hallazgo 2: Cambio SLA rural desde octubre (Ago-Dic)",
            "Hallazgo 3: Comparativa Política A vs B",
            "Filtro vacío (verificación Sin datos)",
        ],
    )

    if vista_preset == "Hallazgo 1: Zonas rurales y turnos (Política B)":
        def_pol, def_meses, def_tipos, def_srv = 0, meses_disp, ["rural"], srv_disp
    elif vista_preset == "Hallazgo 2: Cambio SLA rural desde octubre (Ago-Dic)":
        def_pol, def_meses, def_tipos, def_srv = 0, ["2025-08", "2025-09", "2025-10", "2025-11", "2025-12"], ["rural", "urbana"], srv_disp
    elif vista_preset == "Hallazgo 3: Comparativa Política A vs B":
        def_pol, def_meses, def_tipos, def_srv = 1, meses_disp, tipos_disp, srv_disp
    elif vista_preset == "Filtro vacío (verificación Sin datos)":
        def_pol, def_meses, def_tipos, def_srv = 0, [], tipos_disp, srv_disp
    else:
        def_pol, def_meses, def_tipos, def_srv = 0, meses_disp, tipos_disp, srv_disp

    politica = st.radio(
        "Política de limpieza",
        ["B", "A"],
        index=def_pol,
        format_func=lambda x: "Política B: por indicador (recomendada)" if x == "B" else "Política A: conservadora (excluye fila completa)",
    )
    meses_sel = st.multiselect("Período (mes UTC)", meses_disp, default=def_meses)
    incluir_sin_fecha = st.checkbox("Incluir registros sin fecha válida (cuarentena)", value=(len(def_meses) > 0))
    tipos_sel = st.multiselect("Tipo de zona", tipos_disp, default=def_tipos)
    srv_sel = st.multiselect("Servicio", srv_disp, default=def_srv)
    zonas_sel = st.multiselect("Zonas", zonas_disp, default=zonas_disp)
    lotes_sel = st.multiselect("Lotes", lotes_disp, default=lotes_disp)
    min_muestra = st.slider("Mínimo de evaluados por segmento", min_value=10, max_value=500, value=MIN_SEGMENTO_EVALUADOS, step=10)

df_f = filtrar_envios(envios, meses_sel, incluir_sin_fecha, tipos_sel, srv_sel, zonas_sel, lotes_sel)
kpi = calcular_kpis_segmento(df_f, politica=politica)

# Cinta superior de cobertura y 3 métricas de calidad visibles desde la vista ejecutiva
cov_cump = (100.0 * kpi["evaluados_cumplimiento"] / kpi["expuestos"]) if kpi["expuestos"] > 0 else None
m_inc = calidad.loc[calidad["metrica_id"] == "M1"].iloc[0]
m_dup = calidad.loc[calidad["metrica_id"] == "M2"].iloc[0]
m_lat = calidad.loc[calidad["metrica_id"] == "M5"].iloc[0]

b1, b2, b3, b4 = st.columns(4)
b1.metric(
    "Cobertura Cumplimiento [OK]" if cov_cump is not None else "Cobertura Cumplimiento [Sin datos]",
    formatear_kpi(cov_cump, "%"),
    f"{kpi['evaluados_cumplimiento']:,} / {kpi['expuestos']:,} expuestos" if kpi["expuestos"] else "Sin datos (den = 0)",
    delta_color="off",
)
b2.metric(
    "Incompletitud crítica M1 [OK]" if m_inc["valor_pct"] < 1 else "Incompletitud crítica M1 [Alerta]",
    f"{m_inc['valor_pct']:.2f}%",
    f"{int(m_inc['numerador']):,} / {int(m_inc['denominador']):,} celdas",
    delta_color="off",
)
b3.metric(
    "Duplicación exacta M2 [Alerta]" if m_dup["valor_pct"] > 0 else "Duplicación exacta M2 [Cero]",
    f"{m_dup['valor_pct']:.2f}%",
    f"{int(m_dup['numerador']):,} copias retiradas | 0 conflictos PK",
    delta_color="off",
)
b4.metric(
    "Latencia >48h M5 [Fuera de rango]",
    f"{m_lat['valor_pct']:.2f}%",
    f"{int(m_lat['numerador']):,} / {int(m_lat['denominador']):,} válidas (+640 anomalías)",
    delta_color="off",
)
st.divider()

# VISTA 1: 6 KPI Ejecutivos con numerador/denominador explícito
st.subheader(f"Vista 1: Resumen Ejecutivo (Política {politica})")
if kpi["estado_resultado"] == "Sin datos":
    st.error("Sin datos para los filtros seleccionados (denominador igual a 0 o selección vacía).")
else:
    r1c1, r1c2, r1c3 = st.columns(3)
    r1c1.metric(
        "K1. Cumplimiento (%)",
        formatear_kpi(kpi["cumplimiento_pct"], "%"),
        f"{kpi['cumplimientos']:,} / {kpi['evaluados_cumplimiento']:,} | Banda [{formatear_kpi(kpi['cumplimiento_inf_pct'],'%',2)} - {formatear_kpi(kpi['cumplimiento_sup_pct'],'%',2)}]",
        delta_color="off",
    )
    r1c2.metric(
        "K2. Costo por envío entregado (CLP)",
        formatear_kpi(kpi["costo_entregado_clp"], " CLP", 2),
        f"n = {kpi['costo_entregado_den']:,} entregados válidos",
        delta_color="off",
    )
    r1c3.metric(
        "K3. Margen operacional docente (%)",
        formatear_kpi(kpi["margen_docente_pct"], "%"),
        f"n = {kpi['margen_n_envios']:,} no cancelados | Tarifa {formatear_kpi(kpi['margen_den_tarifa_clp'],' CLP',0)}",
        delta_color="off",
    )
    r2c1, r2c2, r2c3 = st.columns(3)
    r2c1.metric(
        "K4. Entrega en primer intento (%)",
        formatear_kpi(kpi["primer_intento_pct"], "%"),
        f"{kpi['primer_intento_num']:,} / {kpi['primer_intento_den']:,} entregados (sin pendientes)",
        delta_color="off",
    )
    r2c2.metric(
        "K5. Backlog vencido al corte (envíos)",
        f"{kpi['backlog_vencido_n']:,} ({formatear_kpi(kpi['backlog_vencido_pct'], '%')})",
        f"Antigüedad media {formatear_kpi(kpi['backlog_antiguedad_media_h'],' h',1)} | P90 {formatear_kpi(kpi['backlog_antiguedad_p90_h'],' h',1)}",
        delta_color="off",
    )
    r2c3.metric(
        "K6. Atraso P90 en entregados (h)",
        formatear_kpi(kpi["atraso_entregados_p90_h"], " h"),
        f"n = {kpi['atraso_entregados_n']:,} (sin pendientes) | Media {formatear_kpi(kpi['atraso_entregados_media_h'],' h',2)}",
        delta_color="off",
    )

# Vistas 2 a 5 organizadas por pestañas
tab_prio, tab_trend, tab_atraso, tab_calidad = st.tabs([
    "2. Priorización por zona",
    "3. Tendencia mensual y SLA",
    "4. Atraso entregados vs. backlog",
    "5. Calidad, Política A/B y exportación",
])

with tab_prio:
    st.subheader("Priorización territorial (cumplimiento vs. volumen incumplido)")
    if len(df_f) == 0:
        st.warning("Sin datos para la selección actual.")
    else:
        tmp = df_f.copy()
        tmp["destino_id"] = tmp["destino_id"].fillna("SIN_CATALOGO")
        tmp["zona"] = tmp["zona"].fillna("Sin catálogo")
        tmp["tipo_zona"] = tmp["tipo_zona"].fillna("sin_catalogo")
        z_df = calcular_kpis_agrupados(tmp, ["destino_id", "zona", "tipo_zona"], politica=politica, min_evaluados=int(min_muestra))
        z_eval = z_df[z_df["evaluados_cumplimiento"] > 0].copy()
        if len(z_eval) == 0:
            st.warning("Sin datos evaluables de cumplimiento para estos filtros.")
        else:
            z_eval["incumplimiento_pct"] = 100.0 - z_eval["cumplimiento_pct"]
            small_n = int((~z_eval["cumple_minimo_muestra"]).sum())
            if small_n > 0:
                st.warning(f"[Muestra baja] {small_n} segmento(s) tienen menos de {min_muestra} evaluados (cumple_minimo_muestra = False).")

            fig_z = px.scatter(
                z_eval,
                x="incumplimientos",
                y="cumplimiento_pct",
                color="tipo_zona",
                symbol="cumple_minimo_muestra",
                size="evaluados_cumplimiento",
                color_discrete_map={"rural": "#dc2626", "urbana": "#2563eb", "sin_catalogo": "#6b7280"},
                hover_name="zona",
                hover_data=["evaluados_cumplimiento", "incumplimiento_pct", "costo_entregado_clp", "atraso_entregados_p90_h", "backlog_vencido_n"],
                labels={"incumplimientos": "Envíos incumplidos", "cumplimiento_pct": "Cumplimiento (%)", "tipo_zona": "Tipo de zona"},
                title=f"Cumplimiento vs. envíos incumplidos por zona (Política {politica})",
            )
            fig_z.add_hline(y=90.0, line_dash="dash", line_color="#111827", annotation_text="Meta 90%")
            st.plotly_chart(fig_z, width="stretch")

            st.markdown("**Propuesta de asignación de 10 turnos semanales (ranking anual Política A vs. B):**")
            st.dataframe(
                ranking_ab[[
                    "destino_id", "zona", "tipo_zona", "evaluados_cumplimiento_B", "incumplimientos_B",
                    "cumplimiento_pct_B", "costo_entregado_clp_B", "ranking_tasa_B", "ranking_equilibrado_B",
                    "ranking_equilibrado_A", "cambio_pos_equilibrado", "turnos_asignados_B",
                ]],
                width="stretch",
            )

with tab_trend:
    st.subheader("Tendencia mensual, brecha contra meta (pp) y cambio de SLA en octubre")
    sub_m = df_f[df_f["mes"].notna() & df_f["zona"].notna()].copy()
    if len(sub_m) == 0:
        st.warning("Sin datos mensuales válidos para los filtros seleccionados.")
    else:
        m_grp = calcular_kpis_agrupados(sub_m, ["mes", "tipo_zona", "servicio"], politica=politica)
        m_grp = m_grp[m_grp["cumplimiento_pct"].notna()].copy()
        if len(m_grp) == 0:
            st.warning("Sin datos: denominador cero en los segmentos mensuales filtrados.")
        else:
            m_grp["segmento"] = m_grp["tipo_zona"] + " / " + m_grp["servicio"]
            fig_m = px.line(
                m_grp,
                x="mes",
                y="cumplimiento_pct",
                color="segmento",
                markers=True,
                hover_data=["evaluados_cumplimiento", "incumplimientos", "atraso_entregados_p90_h"],
                labels={"mes": "Mes (2025)", "cumplimiento_pct": "Cumplimiento (%)"},
                title=f"Cumplimiento mensual por tipo de zona y servicio (Política {politica})",
            )
            fig_m.add_hline(y=90.0, line_dash="dash", line_color="#111827", annotation_text="Meta 90%")
            if "2025-10" in m_grp["mes"].values:
                fig_m.add_vline(x="2025-10", line_dash="dot", line_color="#991b1b")
                fig_m.add_annotation(x="2025-10", y=92, text="Oct 2025: SLA rural +12h", showarrow=False, font=dict(color="#991b1b"))
            st.plotly_chart(fig_m, width="stretch")

            # Brecha contra meta mensual a nivel destino/mes
            z_m = calcular_kpis_agrupados(sub_m, ["mes", "destino_id", "zona", "tipo_zona"], politica=politica)
            metas_cump = metas[metas["indicador"].eq("cumplimiento_pct")]
            z_meta = z_m.merge(metas_cump, on=["destino_id", "mes"], how="left")
            z_meta["brecha_pp"] = z_meta["cumplimiento_pct"] - z_meta["meta"]
            st.markdown("**Brecha frente a la meta mensual (pp) por destino y mes (sentido: mínimo 90%):**")
            st.dataframe(
                z_meta[["mes", "destino_id", "zona", "tipo_zona", "evaluados_cumplimiento", "cumplimiento_pct", "meta", "brecha_pp"]].sort_values(["mes", "brecha_pp"]),
                width="stretch",
            )

with tab_atraso:
    st.subheader("Distribución del atraso en entregados (sin pendientes) vs. backlog vencido")
    st.caption("El percentil 90 (interpolación lineal) considera solo envíos entregados válidos; los pendientes vencidos se muestran en tabla aparte.")
    sub_e = df_f[df_f["zona"].notna()].copy()
    if len(sub_e) == 0:
        st.warning("Sin datos para la selección actual.")
    else:
        e_df = calcular_kpis_agrupados(sub_e, ["tipo_zona", "servicio"], politica=politica)
        if len(e_df) == 0 or e_df["atraso_entregados_n"].sum() == 0:
            st.warning("Sin entregados válidos para calcular atraso.")
        else:
            e_df["estrato"] = e_df["tipo_zona"] + " / " + e_df["servicio"]
            melt_e = e_df.melt(
                id_vars=["estrato", "atraso_entregados_n", "backlog_vencido_n"],
                value_vars=["atraso_entregados_mediana_h", "atraso_entregados_media_h", "atraso_entregados_p90_h"],
                var_name="estadistico",
                value_name="horas",
            )
            fig_a = px.bar(
                melt_e,
                x="estrato",
                y="horas",
                color="estadistico",
                barmode="group",
                hover_data=["atraso_entregados_n", "backlog_vencido_n"],
                title=f"Atraso de entregados válidos: mediana, media y P90 en horas (Política {politica})",
            )
            st.plotly_chart(fig_a, width="stretch")
            st.dataframe(
                e_df[[
                    "tipo_zona", "servicio", "atraso_entregados_n", "atraso_entregados_mediana_h",
                    "atraso_entregados_media_h", "atraso_entregados_p90_h",
                    "backlog_vencido_n", "backlog_vencido_pct", "backlog_antiguedad_media_h", "backlog_antiguedad_p90_h",
                ]],
                width="stretch",
            )

with tab_calidad:
    st.subheader("Diagnóstico de calidad (6 métricas), comparación Política A/B y exportación")
    # Diferenciar explícitamente cero (0.00%), ausencia (Sin datos) y fuera de rango con etiquetas además del color
    cal_disp = calidad.copy()
    cal_disp["estado_etiqueta"] = np.where(
        cal_disp["valor_pct"].isna(),
        "[Sin datos] Ausencia",
        np.where(
            cal_disp["metrica_id"] == "M6",
            "[OK] Cobertura",
            np.where(cal_disp["valor_pct"] == 0, "[Cero] 0.00%", "[Fuera de rango] Alerta"),
        ),
    )
    st.dataframe(cal_disp[["metrica_id", "metrica", "estado_etiqueta", "etapa", "numerador", "denominador", "valor_pct", "detalle"]], width="stretch")

    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("**Comparación Política A (conservadora) vs. Política B (por indicador):**")
        st.dataframe(comp_ab[["kpi_id", "kpi", "validos_A", "resultado_A", "validos_B", "resultado_B", "diferencia_B_menos_A"]], width="stretch")
    with c_right:
        st.markdown("**Conciliación de magnitudes entre Políticas A y B:**")
        st.dataframe(conc_ab, width="stretch")

    with st.expander("Detalle de reglas de calidad (R01-R12) y cobertura por KPI"):
        st.dataframe(reglas, width="stretch")
        st.dataframe(cobertura_kpi, width="stretch")

    st.markdown("### Exportación de la vista activa")
    filtros_meta = {
        "politica": politica,
        "meses": ",".join(meses_sel) if meses_sel else "NINGUNO",
        "incluir_sin_fecha": str(incluir_sin_fecha),
        "tipo_zona": ",".join(tipos_sel) if tipos_sel else "NINGUNO",
        "servicio": ",".join(srv_sel) if srv_sel else "NINGUNO",
        "zonas_n": str(len(zonas_sel)),
        "lotes": ",".join(lotes_sel) if lotes_sel else "NINGUNO",
    }
    df_res_exp, df_zonas_exp = construir_exportacion_resumen(df_f, politica, filtros_meta)
    e1, e2 = st.columns(2)
    e1.download_button(
        "Exportar resumen KPI filtrado (CSV)",
        data=df_res_exp.to_csv(index=False, encoding="utf-8-sig"),
        file_name=f"chilexpress_v2_resumen_pol_{politica}.csv",
        mime="text/csv",
    )
    e2.download_button(
        "Exportar desglose por zona filtrado (CSV)",
        data=df_zonas_exp.to_csv(index=False, encoding="utf-8-sig"),
        file_name=f"chilexpress_v2_zonas_pol_{politica}.csv",
        mime="text/csv",
    )
