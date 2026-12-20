"""Cálculo único y reutilizable de los 6 KPI de negocio para análisis y dashboard.

Todas las vistas, exportaciones, pruebas unitarias y notebook consumen estas mismas funciones,
garantizando concordancia exacta entre numerador, denominador, población, política y filtros.
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


EMPTY_KPI_SCHEMA = [
    "politica",
    "estado_resultado",
    "entidades_totales",
    "expuestos",
    "evaluados_cumplimiento",
    "cumplimientos",
    "incumplimientos",
    "desconocidos_cumplimiento",
    "cumplimiento_pct",
    "cumplimiento_inf_pct",
    "cumplimiento_sup_pct",
    "costo_entregado_clp",
    "costo_entregado_num_clp",
    "costo_entregado_den",
    "margen_docente_pct",
    "margen_num_clp",
    "margen_den_tarifa_clp",
    "margen_n_envios",
    "primer_intento_pct",
    "primer_intento_num",
    "primer_intento_den",
    "backlog_vencido_n",
    "backlog_vencido_pct",
    "backlog_antiguedad_media_h",
    "backlog_antiguedad_mediana_h",
    "backlog_antiguedad_p90_h",
    "atraso_entregados_n",
    "atraso_entregados_media_h",
    "atraso_entregados_mediana_h",
    "atraso_entregados_p90_h",
]


def _safe_pct(num: float, den: float) -> float | None:
    if den is None or den == 0 or pd.isna(den):
        return None
    return float(100.0 * num / den)


def _safe_ratio(num: float, den: float) -> float | None:
    if den is None or den == 0 or pd.isna(den):
        return None
    return float(num / den)


def formatear_kpi(valor: float | None, sufijo: str = "", decimales: int = 2) -> str:
    """Devuelve 'Sin datos' cuando un denominador es cero o el filtro queda vacío."""
    if valor is None or pd.isna(valor) or np.isinf(valor):
        return "Sin datos"
    return f"{valor:,.{decimales}f}{sufijo}"


def calcular_kpis_segmento(df: pd.DataFrame, politica: str = "B") -> dict[str, Any]:
    """Calcula los 6 KPI de negocio sobre un DataFrame preparado.

    Parámetros:
        df: DataFrame con las columnas booleanas y métricas de `envios_preparados`.
        politica: 'A' (conservadora: exige `elegible_A`) o 'B' (por indicador).
    """
    if politica not in ("A", "B"):
        raise ValueError(f"Política desconocida: {politica}. Use 'A' o 'B'.")

    if df is None or len(df) == 0:
        out = {col: None for col in EMPTY_KPI_SCHEMA}
        out.update(
            {
                "politica": politica,
                "estado_resultado": "Sin datos",
                "entidades_totales": 0,
                "expuestos": 0,
                "evaluados_cumplimiento": 0,
                "cumplimientos": 0,
                "incumplimientos": 0,
                "desconocidos_cumplimiento": 0,
                "costo_entregado_den": 0,
                "margen_n_envios": 0,
                "primer_intento_num": 0,
                "primer_intento_den": 0,
                "backlog_vencido_n": 0,
                "atraso_entregados_n": 0,
            }
        )
        return out

    base_mask = df["elegible_A"].fillna(False) if politica == "A" else pd.Series(True, index=df.index)

    # 1. Cumplimiento (elegibles: no cancelados, compromiso <= corte, entrega válida o en_transito)
    expuestos_m = base_mask & df["expuesto"].fillna(False)
    eval_cump_m = base_mask & df["evaluado_cumplimiento"].fillna(False)
    cumple_m = eval_cump_m & df["cumple"].fillna(False)
    incumple_m = eval_cump_m & df["incumple"].fillna(False)
    desc_m = expuestos_m & ~eval_cump_m

    n_exp = int(expuestos_m.sum())
    n_eval = int(eval_cump_m.sum())
    n_cump = int(cumple_m.sum())
    n_inc = int(incumple_m.sum())
    n_desc = int(desc_m.sum())

    cump_pct = _safe_pct(n_cump, n_eval)
    cump_inf = _safe_pct(n_cump, n_exp)
    cump_sup = _safe_pct(n_cump + n_desc, n_exp)

    # 2. Costo por envío entregado (solo entregados con costo válido >= 0)
    costo_m = base_mask & df["elegible_costo_entregado"].fillna(False)
    costo_den = int(costo_m.sum())
    costo_num = float(df.loc[costo_m, "costo_operacion_clp"].sum()) if costo_den > 0 else 0.0
    costo_val = _safe_ratio(costo_num, costo_den)

    # 3. Margen operacional docente (no cancelados con tarifa >= 0 y costo >= 0)
    margen_m = base_mask & df["elegible_margen"].fillna(False)
    margen_n = int(margen_m.sum())
    tarifa_sum = float(df.loc[margen_m, "tarifa_clp"].sum()) if margen_n > 0 else 0.0
    costo_margen_sum = float(df.loc[margen_m, "costo_operacion_clp"].sum()) if margen_n > 0 else 0.0
    margen_num = tarifa_sum - costo_margen_sum
    margen_pct = _safe_pct(margen_num, tarifa_sum) if margen_n > 0 else None

    # 4. Entrega en primer intento (entregados con intentos válidos; pendientes fuera del denominador)
    pi_m = base_mask & df["elegible_primer_intento"].fillna(False)
    pi_den = int(pi_m.sum())
    pi_num = int((df.loc[pi_m, "intentos"] == 1).sum()) if pi_den > 0 else 0
    pi_pct = _safe_pct(pi_num, pi_den)

    # 5. Backlog vencido (no cancelados, compromiso <= corte, aún sin entrega al corte: en_transito)
    bl_m = base_mask & df["es_backlog_vencido"].fillna(False)
    bl_n = int(bl_m.sum())
    bl_pct = _safe_pct(bl_n, n_eval)
    if bl_n > 0:
        bl_horas = df.loc[bl_m, "antiguedad_backlog_h"].dropna().to_numpy(dtype=float)
        if len(bl_horas) > 0:
            bl_media = float(np.mean(bl_horas))
            bl_mediana = float(np.quantile(bl_horas, 0.50, method="linear"))
            bl_p90 = float(np.quantile(bl_horas, 0.90, method="linear"))
        else:
            bl_media = bl_mediana = bl_p90 = None
    else:
        bl_media = bl_mediana = bl_p90 = None

    # 6. Percentil 90 del atraso entre entregados válidos (interpolación lineal; sin pendientes)
    atr_m = base_mask & df["elegible_atraso_entregado"].fillna(False)
    atr_n = int(atr_m.sum())
    if atr_n > 0:
        atr_vals = df.loc[atr_m, "atraso_entregado_h"].dropna().to_numpy(dtype=float)
        atr_n = len(atr_vals)
        if atr_n > 0:
            atr_media = float(np.mean(atr_vals))
            atr_mediana = float(np.quantile(atr_vals, 0.50, method="linear"))
            atr_p90 = float(np.quantile(atr_vals, 0.90, method="linear"))
        else:
            atr_media = atr_mediana = atr_p90 = None
    else:
        atr_media = atr_mediana = atr_p90 = None

    estado = "OK" if any(v is not None for v in (cump_pct, costo_val, margen_pct, pi_pct, atr_p90)) or bl_n > 0 else "Sin datos"

    return {
        "politica": politica,
        "estado_resultado": estado,
        "entidades_totales": int(len(df)),
        "expuestos": n_exp,
        "evaluados_cumplimiento": n_eval,
        "cumplimientos": n_cump,
        "incumplimientos": n_inc,
        "desconocidos_cumplimiento": n_desc,
        "cumplimiento_pct": cump_pct,
        "cumplimiento_inf_pct": cump_inf,
        "cumplimiento_sup_pct": cump_sup,
        "costo_entregado_clp": costo_val,
        "costo_entregado_num_clp": costo_num if costo_den > 0 else None,
        "costo_entregado_den": costo_den,
        "margen_docente_pct": margen_pct,
        "margen_num_clp": margen_num if margen_n > 0 else None,
        "margen_den_tarifa_clp": tarifa_sum if margen_n > 0 else None,
        "margen_n_envios": margen_n,
        "primer_intento_pct": pi_pct,
        "primer_intento_num": pi_num,
        "primer_intento_den": pi_den,
        "backlog_vencido_n": bl_n,
        "backlog_vencido_pct": bl_pct,
        "backlog_antiguedad_media_h": bl_media,
        "backlog_antiguedad_mediana_h": bl_mediana,
        "backlog_antiguedad_p90_h": bl_p90,
        "atraso_entregados_n": atr_n,
        "atraso_entregados_media_h": atr_media,
        "atraso_entregados_mediana_h": atr_mediana,
        "atraso_entregados_p90_h": atr_p90,
    }


def calcular_kpis_agrupados(
    df: pd.DataFrame,
    group_cols: list[str],
    politica: str = "B",
    min_evaluados: int = 0,
) -> pd.DataFrame:
    """Agrupa un DataFrame y calcula los 6 KPI con esquema estable incluso ante filtro vacío."""
    cols = list(group_cols) + EMPTY_KPI_SCHEMA + ["cumple_minimo_muestra"]
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=cols)

    rows = []
    for keys, part in df.groupby(group_cols, dropna=False, sort=True):
        if not isinstance(keys, tuple):
            keys = (keys,)
        res = calcular_kpis_segmento(part, politica=politica)
        for col, key_val in zip(group_cols, keys):
            res[col] = key_val
        res["cumple_minimo_muestra"] = bool(res["evaluados_cumplimiento"] >= min_evaluados)
        rows.append(res)

    if not rows:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(rows)
    return out[cols]
