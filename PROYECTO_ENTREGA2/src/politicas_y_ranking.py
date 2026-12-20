"""Comparación de políticas A/B, conciliaciones de importes, rankings y análisis de SLA/metas."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from .config import MIN_SEGMENTO_EVALUADOS, PESOS_SCORE, TURNOS_ADICIONALES
from .kpis import calcular_kpis_agrupados, calcular_kpis_segmento


def comparar_politicas_AB(df: pd.DataFrame, resumen_ingesta: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compara los 6 KPI y conciliaciones de importes/volúmenes entre Política A y Política B."""
    res_a = calcular_kpis_segmento(df, politica="A")
    res_b = calcular_kpis_segmento(df, politica="B")

    n_rec = int(resumen_ingesta["filas_recibidas"])
    n_dup = int(resumen_ingesta["copias_exactas_retiradas"])
    n_ent = int(resumen_ingesta["entidades_unicas"])

    kpi_specs = [
        (
            "K1",
            "Cumplimiento",
            "%",
            "pp",
            "evaluados_cumplimiento",
            "cumplimiento_pct",
            "Política A excluye filas con peso nulo/<=0 (4.810), destino sin catálogo (580) y carga<fecha (300); al concentrarse los faltantes de peso en rural, A sobreestima el cumplimiento global.",
        ),
        (
            "K2",
            "Costo por envío entregado",
            "CLP/envío",
            "CLP",
            "costo_entregado_den",
            "costo_entregado_clp",
            "Política A excluye entregados sin peso válido, sin destino o con defecto en fecha de entrega; B conserva todos los entregados con costo válido.",
        ),
        (
            "K3",
            "Margen operacional docente",
            "%",
            "pp",
            "margen_n_envios",
            "margen_docente_pct",
            "Política A excluye no cancelados con fallas en peso, entrega o destino; B evalúa todos los no cancelados con tarifa y costo válidos.",
        ),
        (
            "K4",
            "Entrega en primer intento",
            "%",
            "pp",
            "primer_intento_den",
            "primer_intento_pct",
            "Política A retira entregados con fallas ajenas a intentos (peso_kg, entrega o destino).",
        ),
        (
            "K5",
            "Backlog vencido",
            "envíos",
            "envíos",
            "evaluados_cumplimiento",
            "backlog_vencido_n",
            "Política A descarta envíos en tránsito con peso faltante/<=0 o destino desconocido, subestimando el backlog real.",
        ),
        (
            "K6",
            "Atraso P90 de entregados",
            "horas",
            "horas",
            "atraso_entregados_n",
            "atraso_entregados_p90_h",
            "Política A excluye entregados válidos cuyo peso o latencia fallaron; al ser mayor la ausencia rural de peso, A reduce el P90 observado.",
        ),
    ]

    rows = []
    for kid, nombre, unidad, unidad_dif, col_val, col_kpi, explicacion in kpi_specs:
        val_a = res_a[col_kpi]
        val_b = res_b[col_kpi]
        reg_a = int(res_a[col_val])
        reg_b = int(res_b[col_val])
        dif = (val_b - val_a) if (val_a is not None and val_b is not None) else None
        rows.append(
            {
                "kpi_id": kid,
                "kpi": nombre,
                "unidad": unidad,
                "filas_recibidas": n_rec,
                "copias_retiradas": n_dup,
                "entidades_unicas": n_ent,
                "validos_A": reg_a,
                "exclusiones_A_vs_entidades": n_ent - reg_a,
                "resultado_A": val_a,
                "validos_B": reg_b,
                "exclusiones_B_vs_entidades": n_ent - reg_b,
                "resultado_B": val_b,
                "diferencia_B_menos_A": dif,
                "unidad_diferencia": unidad_dif,
                "reglas_que_explican_diferencia": explicacion,
            }
        )

    conc_rows = [
        ("Exposición (promesas vencidas no canceladas)", res_a["expuestos"], res_b["expuestos"], "envíos"),
        ("Evaluados cumplimiento", res_a["evaluados_cumplimiento"], res_b["evaluados_cumplimiento"], "envíos"),
        ("Incumplimientos", res_a["incumplimientos"], res_b["incumplimientos"], "envíos"),
        ("Backlog vencido", res_a["backlog_vencido_n"], res_b["backlog_vencido_n"], "envíos"),
        ("Tarifa total no cancelados (margen)", res_a["margen_den_tarifa_clp"], res_b["margen_den_tarifa_clp"], "CLP"),
        ("Costo total entregados", res_a["costo_entregado_num_clp"], res_b["costo_entregado_num_clp"], "CLP"),
        ("Costo total no cancelados (margen)", (res_a["margen_den_tarifa_clp"] - res_a["margen_num_clp"]), (res_b["margen_den_tarifa_clp"] - res_b["margen_num_clp"]), "CLP"),
    ]
    conc_df = pd.DataFrame(
        [
            {
                "magnitud": m,
                "politica_A": va,
                "politica_B": vb,
                "diferencia_B_menos_A": vb - va,
                "diferencia_relativa_pct": 100.0 * (vb - va) / va if va else np.nan,
                "unidad": u,
            }
            for m, va, vb, u in conc_rows
        ]
    )
    return pd.DataFrame(rows), conc_df


def _rank_zones_single(df: pd.DataFrame, politica: str) -> pd.DataFrame:
    """Calcula KPIs y rankings (tasa y score equilibrado) por zona elegible bajo una política."""
    valid_cat = df[df["zona"].notna()].copy()
    z = calcular_kpis_agrupados(
        valid_cat,
        group_cols=["destino_id", "zona", "tipo_zona"],
        politica=politica,
        min_evaluados=MIN_SEGMENTO_EVALUADOS,
    )
    z["incumplimiento_pct"] = 100.0 - z["cumplimiento_pct"]

    elig = z[z["cumple_minimo_muestra"]].copy()
    elig["ranking_tasa"] = elig["incumplimiento_pct"].rank(ascending=False, method="min").astype(int)
    elig["score"] = (
        PESOS_SCORE["volumen"] * elig["incumplimientos"].rank(pct=True)
        + PESOS_SCORE["tasa"] * elig["incumplimiento_pct"].rank(pct=True)
        + PESOS_SCORE["costo_inverso"] * elig["costo_entregado_clp"].rank(pct=True, ascending=False)
        + PESOS_SCORE["ruralidad"] * elig["tipo_zona"].eq("rural").astype(float)
    )
    elig = elig.sort_values(["score", "destino_id"], ascending=[False, True]).reset_index(drop=True)
    elig["ranking_equilibrado"] = np.arange(1, len(elig) + 1)

    # Asignación de 10 turnos a las 2 primeras zonas por restos mayores proporcionales a incumplimientos
    elig["turnos_asignados"] = 0
    top2 = elig.index[:2]
    weights = elig.loc[top2, "incumplimientos"].astype(float)
    alloc = TURNOS_ADICIONALES * weights / weights.sum()
    floors = np.floor(alloc).astype(int)
    rem = TURNOS_ADICIONALES - int(floors.sum())
    for idx in (alloc - floors).sort_values(ascending=False).index[:rem]:
        floors.loc[idx] += 1
    elig.loc[top2, "turnos_asignados"] = floors
    return elig


def comparar_rankings_AB(df: pd.DataFrame) -> pd.DataFrame:
    """Contrasta rankings de zonas por tasa y score equilibrado entre Política A y Política B."""
    ra = _rank_zones_single(df, "A")
    rb = _rank_zones_single(df, "B")

    merged = rb[
        [
            "destino_id", "zona", "tipo_zona", "evaluados_cumplimiento", "incumplimientos",
            "cumplimiento_pct", "incumplimiento_pct", "costo_entregado_clp",
            "margen_docente_pct", "primer_intento_pct", "backlog_vencido_n",
            "atraso_entregados_p90_h", "score", "ranking_tasa", "ranking_equilibrado", "turnos_asignados",
        ]
    ].merge(
        ra[
            [
                "destino_id", "evaluados_cumplimiento", "incumplimientos", "cumplimiento_pct",
                "incumplimiento_pct", "costo_entregado_clp", "score",
                "ranking_tasa", "ranking_equilibrado", "turnos_asignados",
            ]
        ],
        on="destino_id",
        suffixes=("_B", "_A"),
    )
    merged["cambio_pos_equilibrado"] = merged["ranking_equilibrado_A"] - merged["ranking_equilibrado_B"]
    merged["cambio_pos_tasa"] = merged["ranking_tasa_A"] - merged["ranking_tasa_B"]
    merged = merged.sort_values("ranking_equilibrado_B").reset_index(drop=True)
    return merged


def construir_kpi_por_periodo(df: pd.DataFrame, metas_tidy: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Construye kpi_por_periodo (por mes, zona y servicio) y comparación contra metas mensuales."""
    df_valid_mes = df[df["mes"].notna() & df["zona"].notna()].copy()
    frames = []
    for pol in ("B", "A"):
        g = calcular_kpis_agrupados(
            df_valid_mes,
            group_cols=["mes", "destino_id", "zona", "tipo_zona", "servicio"],
            politica=pol,
            min_evaluados=MIN_SEGMENTO_EVALUADOS,
        )
        frames.append(g)
    kpi_periodo = pd.concat(frames, ignore_index=True)

    # Brecha frente a meta a nivel de unidad (destino_id) y mes (Política B y A)
    metas_cump = metas_tidy[metas_tidy["indicador"].eq("cumplimiento_pct")].copy()
    comp_frames = []
    for pol in ("B", "A"):
        z_mes = calcular_kpis_agrupados(
            df_valid_mes,
            group_cols=["mes", "destino_id", "zona", "tipo_zona"],
            politica=pol,
            min_evaluados=MIN_SEGMENTO_EVALUADOS,
        )
        m = z_mes.merge(metas_cump, on=["destino_id", "mes"], how="left", validate="one_to_one")
        m["brecha_pp"] = m["cumplimiento_pct"] - m["meta"]
        m["cumple_meta"] = np.where(
            m["sentido"].eq("minimo"),
            m["cumplimiento_pct"] >= m["meta"],
            m["cumplimiento_pct"] <= m["meta"],
        )
        comp_frames.append(m)
    comp_metas = pd.concat(comp_frames, ignore_index=True)
    return kpi_periodo, comp_metas


def analisis_estratos_y_sla(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Analiza mismo servicio/ruralidad, estandarización de mezcla y cambio de SLA en octubre."""
    valid = df[df["zona"].notna()].copy()
    estratos = calcular_kpis_agrupados(
        valid,
        group_cols=["destino_id", "zona", "tipo_zona", "servicio"],
        politica="B",
        min_evaluados=MIN_SEGMENTO_EVALUADOS,
    )
    estratos["incumplimiento_pct"] = 100.0 - estratos["cumplimiento_pct"]

    # Tasa estandarizada por mezcla común dentro de cada ruralidad
    mix = (
        valid[valid["evaluado_cumplimiento"]]
        .groupby(["tipo_zona", "servicio"])
        .size()
    )
    mix = (mix / mix.groupby(level=0).transform("sum")).rename("peso_comun").reset_index()
    est_mix = estratos.merge(mix, on=["tipo_zona", "servicio"], how="left", validate="many_to_one")
    est_mix["aporte_cumpl_pp"] = est_mix["cumplimiento_pct"] * est_mix["peso_comun"]
    est_mix["aporte_inc_pp"] = est_mix["incumplimiento_pct"] * est_mix["peso_comun"]

    ranking_std = (
        est_mix.groupby(["destino_id", "zona", "tipo_zona"], as_index=False)
        .agg(
            evaluados_totales=("evaluados_cumplimiento", "sum"),
            incumplimientos_totales=("incumplimientos", "sum"),
            cumplimiento_estandarizado_pct=("aporte_cumpl_pp", "sum"),
            incumplimiento_estandarizado_pct=("aporte_inc_pp", "sum"),
        )
        .sort_values("incumplimiento_estandarizado_pct", ascending=False)
        .reset_index(drop=True)
    )
    ranking_std["ranking_estandarizado"] = np.arange(1, len(ranking_std) + 1)

    # Cambio SLA por mes, tipo_zona y servicio
    valid_mes = valid[valid["mes"].notna()].copy()
    sla_mes = calcular_kpis_agrupados(
        valid_mes,
        group_cols=["mes", "tipo_zona", "servicio"],
        politica="B",
        min_evaluados=MIN_SEGMENTO_EVALUADOS,
    )
    sla_vals = (
        valid_mes.groupby(["mes", "tipo_zona", "servicio"], as_index=False)
        .agg(
            sla_vigente_media_h=("sla_horas_vigente", "mean"),
            promesa_media_h=("promesa_h", "mean"),
            duracion_fisica_entregados_media_h=(
                "entrega",
                lambda s: np.nan,
            ),
        )
    )
    # Calcular duración física real en entregados válidos (entrega - fecha) para demostrar efecto SLA vs duración
    ent = valid_mes[valid_mes["elegible_atraso_entregado"]].copy()
    ent["duracion_real_h"] = (ent["entrega"] - ent["fecha"]).dt.total_seconds() / 3600.0
    dur = ent.groupby(["mes", "tipo_zona", "servicio"], as_index=False).agg(
        duracion_fisica_media_h=("duracion_real_h", "mean"),
        duracion_fisica_mediana_h=("duracion_real_h", "median"),
        duracion_fisica_p90_h=("duracion_real_h", lambda s: float(np.quantile(s, 0.90, method="linear"))),
    )
    sla_mes = sla_mes.merge(
        sla_vals[["mes", "tipo_zona", "servicio", "sla_vigente_media_h", "promesa_media_h"]],
        on=["mes", "tipo_zona", "servicio"],
        how="left",
    ).merge(dur, on=["mes", "tipo_zona", "servicio"], how="left")

    return estratos, ranking_std, sla_mes
