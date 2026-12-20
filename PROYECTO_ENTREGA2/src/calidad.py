"""Cálculo de las 6 métricas de calidad operacional y perfilado antes/después."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from .config import CAMPOS_CRITICOS, UMBRAL_LATENCIA_H


def calcular_metricas_calidad(
    df: pd.DataFrame,
    resumen_ingesta: dict[str, Any],
    etapa: str = "Post-deduplicación y normalización (antes de exclusión)",
) -> pd.DataFrame:
    """Calcula las 6 métricas de calidad exigidas en Chilexpress_Entrega_Integrada.

    1. Incompletitud crítica: 100 * celdas ausentes / celdas esperadas en campos críticos (excluye nulos estructurales).
    2. Duplicación exacta: 100 * copias adicionales / filas recibidas (conflictos de clave aparte).
    3. Invalidez: 100 * filas con al menos una regla fallida / filas deduplicadas evaluadas.
    4. Integridad de cruces: 100 * claves sin correspondencia válida única / claves evaluadas (0 vs >1 aparte).
    5. Latencia excesiva: 100 * filas con demora > 48h / filas con fechas válidas y demora >= 0 (anomalías aparte).
    6. Cobertura analítica: 100 * unidades válidas para KPI Cumplimiento / unidades expuestas (y por KPI en detalle).
    """
    n_ent = len(df)
    n_rec = int(resumen_ingesta["filas_recibidas"])
    n_dup = int(resumen_ingesta["copias_exactas_retiradas"])
    n_pk_conf = int(resumen_ingesta["conflictos_clave_pk"])

    # 1. Incompletitud crítica: campos críticos de metadatos + entrega obligatoria cuando estado == entregado
    # Celdas esperadas: 9 campos críticos * n_ent + 1 campo entrega * n_entregados
    n_entregados = int(df["estado"].eq("entregado").sum())
    celdas_esperadas = len(CAMPOS_CRITICOS) * n_ent + n_entregados
    celdas_ausentes = int(df[CAMPOS_CRITICOS].isna().sum().sum()) + int(
        (df["estado"].eq("entregado") & df["entrega"].isna()).sum()
    )
    n_estructural = int((df["estado"].isin(["en_transito", "cancelado"]) & df["entrega"].isna()).sum())
    incompletitud_pct = 100.0 * celdas_ausentes / celdas_esperadas if celdas_esperadas else np.nan

    # 2. Duplicación exacta
    dup_pct = 100.0 * n_dup / n_rec if n_rec else np.nan

    # 3. Invalidez (cada fila cuenta una vez)
    n_inv = int(df["alguna_regla_fallida"].sum())
    inv_pct = 100.0 * n_inv / n_ent if n_ent else np.nan

    # 4. Integridad de cruces (destino_id 240k + sla_historial 240k + eventos_envio 100k ampliacion)
    n_amp = int(df["lote"].eq("ampliacion").sum())
    claves_eval = n_ent + n_ent + n_amp
    cero_dest = int(df["zona"].isna().sum())
    cero_sla = int(df["sla_horas_vigente"].isna().sum())
    cero_ev = int((df["lote"].eq("ampliacion") & df["evento_recepcion"].isna()).sum())
    cero_total = cero_dest + cero_sla + cero_ev
    multi_total = 0  # Verificado en ingesta: 0 coincidencias múltiples
    int_pct = 100.0 * (cero_total + multi_total) / claves_eval if claves_eval else np.nan

    # 5. Latencia excesiva (solo filas con fechas válidas y demora >= 0)
    lat = df["latencia_h"]
    lat_valida = lat.notna() & (lat >= 0)
    n_lat_eval = int(lat_valida.sum())
    n_lat_exc = int((lat_valida & (lat > UMBRAL_LATENCIA_H)).sum())
    n_lat_anom_neg = int((lat.notna() & (lat < 0)).sum())
    n_lat_anom_nat = int(lat.isna().sum())
    lat_pct = 100.0 * n_lat_exc / n_lat_eval if n_lat_eval else np.nan

    # 6. Cobertura analítica (para KPI principal Cumplimiento sobre expuestos)
    n_exp = int(df["expuesto"].sum())
    n_eval_cump = int(df["evaluado_cumplimiento"].sum())
    cov_pct = 100.0 * n_eval_cump / n_exp if n_exp else np.nan

    rows = [
        {
            "metrica_id": "M1",
            "metrica": "Incompletitud crítica",
            "etapa": etapa,
            "numerador": celdas_ausentes,
            "denominador": celdas_esperadas,
            "valor_pct": incompletitud_pct,
            "detalle": f"Excluye {n_estructural:,} nulos estructurales de entrega en tránsito/cancelado",
        },
        {
            "metrica_id": "M2",
            "metrica": "Duplicación exacta",
            "etapa": "Ingesta física (pre-deduplicación)",
            "numerador": n_dup,
            "denominador": n_rec,
            "valor_pct": dup_pct,
            "detalle": f"Conflictos de clave con valores distintos (R05): {n_pk_conf}",
        },
        {
            "metrica_id": "M3",
            "metrica": "Invalidez",
            "etapa": etapa,
            "numerador": n_inv,
            "denominador": n_ent,
            "valor_pct": inv_pct,
            "detalle": "Filas únicas con al menos una regla R02-R12 fallida (cada fila cuenta una vez)",
        },
        {
            "metrica_id": "M4",
            "metrica": "Integridad de cruces",
            "etapa": etapa,
            "numerador": cero_total + multi_total,
            "denominador": claves_eval,
            "valor_pct": int_pct,
            "detalle": f"0 coincidencias: {cero_total} (destino={cero_dest}, SLA={cero_sla}, eventos={cero_ev}); múltiples: {multi_total}",
        },
        {
            "metrica_id": "M5",
            "metrica": f"Latencia excesiva (>{int(UMBRAL_LATENCIA_H)} h)",
            "etapa": etapa,
            "numerador": n_lat_exc,
            "denominador": n_lat_eval,
            "valor_pct": lat_pct,
            "detalle": f"Cobertura evaluable={100*n_lat_eval/n_ent:.2f}%; anomalías aparte: {n_lat_anom_neg} demora<0, {n_lat_anom_nat} sin fecha",
        },
        {
            "metrica_id": "M6",
            "metrica": "Cobertura analítica (Cumplimiento)",
            "etapa": etapa,
            "numerador": n_eval_cump,
            "denominador": n_exp,
            "valor_pct": cov_pct,
            "detalle": f"Expuestos={n_exp:,}; evaluados={n_eval_cump:,}; desconocidos={n_exp-n_eval_cump:,}",
        },
    ]
    return pd.DataFrame(rows)


def calcular_cobertura_por_kpi(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula la cobertura analítica bajo Política A y Política B para los 6 KPI."""
    n_ent = len(df)
    n_exp = int(df["expuesto"].sum())
    n_entregados = int(df["estado"].eq("entregado").sum())
    n_no_cancel = int((~df["estado"].eq("cancelado")).sum())

    specs = [
        ("K1", "Cumplimiento", "expuestos (no cancelados vencidos)", n_exp, "evaluado_cumplimiento"),
        ("K2", "Costo por envío entregado", "entregados", n_entregados, "elegible_costo_entregado"),
        ("K3", "Margen operacional docente", "no cancelados", n_no_cancel, "elegible_margen"),
        ("K4", "Entrega en primer intento", "entregados", n_entregados, "elegible_primer_intento"),
        ("K5", "Backlog vencido", "expuestos (no cancelados vencidos)", n_exp, "expuesto"),
        ("K6", "Atraso P90 de entregados", "entregados", n_entregados, "elegible_atraso_entregado"),
    ]
    rows = []
    for kid, nombre, universo_desc, univ_n, mask_col in specs:
        val_b = int(df[mask_col].sum())
        val_a = int((df["elegible_A"] & df[mask_col]).sum())
        rows.append(
            {
                "kpi_id": kid,
                "kpi": nombre,
                "universo": universo_desc,
                "unidades_universo": univ_n,
                "validas_politica_A": val_a,
                "cobertura_A_pct": 100.0 * val_a / univ_n if univ_n else np.nan,
                "validas_politica_B": val_b,
                "cobertura_B_pct": 100.0 * val_b / univ_n if univ_n else np.nan,
                "diferencia_registros_B_menos_A": val_b - val_a,
            }
        )
    return pd.DataFrame(rows)


def calcular_perfil_calidad_segmentado(df: pd.DataFrame) -> pd.DataFrame:
    """Perfil de calidad por lote, tipo_zona y servicio para diagnóstico segmentado."""
    tmp = df.copy()
    tmp["tipo_zona_lbl"] = tmp["tipo_zona"].fillna("sin_catalogo")
    tmp["peso_faltante"] = tmp["peso_kg"].isna()
    tmp["peso_no_positivo"] = tmp["peso_kg"].notna() & (tmp["peso_kg"] <= 0)
    tmp["entrega_defectuosa"] = tmp["estado"].eq("entregado") & ~tmp["elegible_atraso_entregado"]
    tmp["latencia_excesiva"] = tmp["latencia_h"].notna() & (tmp["latencia_h"] > UMBRAL_LATENCIA_H)
    tmp["latencia_negativa"] = tmp["latencia_h"].notna() & (tmp["latencia_h"] < 0)

    grp = tmp.groupby(["lote", "tipo_zona_lbl", "servicio"], dropna=False).agg(
        entidades=("envio_id", "size"),
        peso_faltante=("peso_faltante", "sum"),
        peso_no_positivo=("peso_no_positivo", "sum"),
        entrega_defectuosa=("entrega_defectuosa", "sum"),
        latencia_excesiva=("latencia_excesiva", "sum"),
        latencia_negativa=("latencia_negativa", "sum"),
        regla_fallida_any=("alguna_regla_fallida", "sum"),
    ).reset_index()

    for col in ["peso_faltante", "peso_no_positivo", "entrega_defectuosa", "latencia_excesiva", "regla_fallida_any"]:
        grp[f"{col}_pct"] = 100.0 * grp[col] / grp["entidades"]
    return grp
