"""Seis pruebas mínimas ejecutables (pytest + ejecución programática en notebook/validador)."""
from __future__ import annotations

import math
from typing import Any
import numpy as np
import pandas as pd

from .config import ROOT_DIR
from .ingesta_limpieza import ejecutar_preparacion
from .kpis import EMPTY_KPI_SCHEMA, calcular_kpis_agrupados, calcular_kpis_segmento


def _df_sintetico_base(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Construye un mini DataFrame con las mismas máscaras de elegibilidad que envios_preparados."""
    df = pd.DataFrame(rows)
    corte = pd.Timestamp("2025-07-08T00:00:00Z")
    for col in ("fecha", "compromiso", "entrega"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
        else:
            df[col] = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    df["corte_lote"] = corte
    if "costo_operacion_clp" not in df.columns:
        df["costo_operacion_clp"] = 1000.0
    if "tarifa_clp" not in df.columns:
        df["tarifa_clp"] = 2000.0
    if "intentos" not in df.columns:
        df["intentos"] = 1
    if "elegible_A" not in df.columns:
        df["elegible_A"] = True

    fecha_ok = df["fecha"].notna()
    comp_ok = df["compromiso"].notna() & fecha_ok & (df["compromiso"] >= df["fecha"])
    ent_valida = (
        df["estado"].eq("entregado")
        & df["entrega"].notna()
        & fecha_ok
        & (df["entrega"] >= df["fecha"])
        & (df["entrega"] <= df["corte_lote"])
    )
    df["expuesto"] = (~df["estado"].eq("cancelado")) & comp_ok & (df["compromiso"] <= df["corte_lote"])
    df["evaluado_cumplimiento"] = df["expuesto"] & (ent_valida | df["estado"].eq("en_transito"))
    df["incumple"] = df["evaluado_cumplimiento"] & (df["estado"].eq("en_transito") | (df["entrega"] > df["compromiso"]))
    df["cumple"] = df["evaluado_cumplimiento"] & ~df["incumple"]
    df["elegible_costo_entregado"] = df["estado"].eq("entregado") & df["costo_operacion_clp"].notna() & (df["costo_operacion_clp"] >= 0)
    df["elegible_margen"] = (~df["estado"].eq("cancelado")) & df["tarifa_clp"].notna() & (df["tarifa_clp"] >= 0) & df["costo_operacion_clp"].notna() & (df["costo_operacion_clp"] >= 0)
    df["elegible_primer_intento"] = df["estado"].eq("entregado") & df["intentos"].notna() & (df["intentos"] >= 0)
    df["es_backlog_vencido"] = (~df["estado"].eq("cancelado")) & comp_ok & (df["compromiso"] <= df["corte_lote"]) & df["estado"].eq("en_transito")
    df["antiguedad_backlog_h"] = np.where(df["es_backlog_vencido"], np.maximum(0.0, (df["corte_lote"] - df["compromiso"]).dt.total_seconds() / 3600.0), np.nan)
    df["elegible_atraso_entregado"] = ent_valida & comp_ok
    df["atraso_entregado_h"] = np.where(df["elegible_atraso_entregado"], np.maximum(0.0, (df["entrega"] - df["compromiso"]).dt.total_seconds() / 3600.0), np.nan)
    return df


def check_01_cohorte_evaluable() -> dict[str, Any]:
    """2 puntuales, 1 entregado tarde, 1 vencido en tránsito -> 2/4 = 50%. Cancelado y no vencido no cambian tasa."""
    rows = [
        {"envio_id": "E1", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T12:00:00Z"},
        {"envio_id": "E2", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-03T00:00:00Z"},
        {"envio_id": "E3", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-04T00:00:00Z"},
        {"envio_id": "E4", "estado": "en_transito", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-05T00:00:00Z", "entrega": None},
        {"envio_id": "E5", "estado": "cancelado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": None},
        {"envio_id": "E6", "estado": "en_transito", "fecha": "2025-07-06T00:00:00Z", "compromiso": "2025-07-10T00:00:00Z", "entrega": None},
    ]
    df = _df_sintetico_base(rows)
    res = calcular_kpis_segmento(df, politica="B")
    assert res["evaluados_cumplimiento"] == 4
    assert res["cumplimientos"] == 2
    assert res["incumplimientos"] == 2
    assert math.isclose(res["cumplimiento_pct"], 50.0, abs_tol=1e-9)
    return {"prueba": "P01_cohorte_evaluable", "estado": "PASS", "detalle": f"cumplimiento={res['cumplimiento_pct']:.2f}% (2/4)"}


def check_02_eventos_repetidos() -> dict[str, Any]:
    """Un envío cuesta 5.000 y tiene dos eventos: tras pivotear y unir 1:1 el costo sigue en 5.000."""
    envios = _df_sintetico_base([
        {"envio_id": "E100", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T00:00:00Z", "costo_operacion_clp": 5000.0},
    ])
    eventos = pd.DataFrame([
        {"evento_id": "EV1", "envio_id": "E100", "tipo_evento": "recepcion", "instante": "2025-07-01T01:00:00Z"},
        {"evento_id": "EV2", "envio_id": "E100", "tipo_evento": "entrega", "instante": "2025-07-02T00:00:00Z"},
    ])
    ev_res = eventos.pivot(index="envio_id", columns="tipo_evento", values="instante").add_prefix("evento_").reset_index()
    integrado = envios.merge(ev_res, on="envio_id", how="left", validate="one_to_one")
    assert len(integrado) == 1
    res = calcular_kpis_segmento(integrado, politica="B")
    assert math.isclose(res["costo_entregado_num_clp"], 5000.0, abs_tol=1e-9)
    assert math.isclose(res["costo_entregado_clp"], 5000.0, abs_tol=1e-9)
    return {"prueba": "P02_eventos_repetidos", "estado": "PASS", "detalle": f"costo_integrado={res['costo_entregado_clp']:.0f} CLP"}


def check_03_primer_intento() -> dict[str, Any]:
    """3 entregados (2 con intentos=1) y 1 pendiente: 2/3 = 66,67%. Pendiente fuera del denominador."""
    rows = [
        {"envio_id": "E1", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T00:00:00Z", "intentos": 1},
        {"envio_id": "E2", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T00:00:00Z", "intentos": 1},
        {"envio_id": "E3", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T00:00:00Z", "intentos": 2},
        {"envio_id": "E4", "estado": "en_transito", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": None, "intentos": 1},
    ]
    df = _df_sintetico_base(rows)
    res = calcular_kpis_segmento(df, politica="B")
    assert res["primer_intento_num"] == 2
    assert res["primer_intento_den"] == 3
    assert math.isclose(res["primer_intento_pct"], 200.0 / 3.0, abs_tol=1e-9)
    return {"prueba": "P03_primer_intento", "estado": "PASS", "detalle": f"primer_intento={res['primer_intento_pct']:.2f}% (2/3)"}


def check_04_denominador_cero() -> dict[str, Any]:
    """Denominador cero devuelve None y estado 'Sin datos', sin inf ni 0% inventado."""
    rows = [
        {"envio_id": "E1", "estado": "cancelado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": None, "tarifa_clp": 0.0, "costo_operacion_clp": 0.0},
    ]
    df = _df_sintetico_base(rows)
    res = calcular_kpis_segmento(df, politica="B")
    assert res["evaluados_cumplimiento"] == 0
    assert res["cumplimiento_pct"] is None
    assert res["costo_entregado_clp"] is None
    assert res["margen_docente_pct"] is None
    assert res["primer_intento_pct"] is None
    assert res["atraso_entregados_p90_h"] is None
    assert res["estado_resultado"] == "Sin datos"
    return {"prueba": "P04_denominador_cero", "estado": "PASS", "detalle": f"estado_resultado={res['estado_resultado']}, cumplimiento={res['cumplimiento_pct']}"}


def check_05_filtro_vacio() -> dict[str, Any]:
    """Filtro vacío devuelve esquema estable y mensaje 'Sin datos' sin error de ejecución."""
    df_empty = _df_sintetico_base([
        {"envio_id": "E1", "estado": "entregado", "fecha": "2025-07-01T00:00:00Z", "compromiso": "2025-07-03T00:00:00Z", "entrega": "2025-07-02T00:00:00Z"}
    ]).iloc[0:0]
    res = calcular_kpis_segmento(df_empty, politica="B")
    assert res["estado_resultado"] == "Sin datos"
    assert res["entidades_totales"] == 0
    grouped = calcular_kpis_agrupados(df_empty, ["estado"], politica="B")
    assert list(grouped.columns) == ["estado"] + EMPTY_KPI_SCHEMA + ["cumple_minimo_muestra"]
    assert len(grouped) == 0
    return {"prueba": "P05_filtro_vacio", "estado": "PASS", "detalle": "esquema estable y estado='Sin datos'"}


def check_06_reingesta_identica() -> dict[str, Any]:
    """Procesar dos veces los mismos lotes conserva conteos, claves únicas y KPIs dentro de 1e-9."""
    p1 = ejecutar_preparacion(ROOT_DIR, save_outputs=False)
    p2 = ejecutar_preparacion(ROOT_DIR, save_outputs=False)

    df1, df2 = p1["envios"], p2["envios"]
    assert len(df1) == len(df2) == 240000
    assert df1["envio_id"].is_unique and df2["envio_id"].is_unique

    k1 = calcular_kpis_segmento(df1, politica="B")
    k2 = calcular_kpis_segmento(df2, politica="B")
    for metric in ("cumplimiento_pct", "costo_entregado_clp", "margen_docente_pct", "primer_intento_pct", "backlog_vencido_n", "atraso_entregados_p90_h"):
        assert math.isclose(float(k1[metric]), float(k2[metric]), abs_tol=1e-9), f"Diferencia en {metric}"

    return {"prueba": "P06_reingesta_identica", "estado": "PASS", "detalle": "240.000 entidades y 6 KPI idénticos (tol=1e-9)"}


def ejecutar_todas_las_pruebas() -> pd.DataFrame:
    """Ejecuta las 6 pruebas mínimas y devuelve tabla resumen verificable."""
    resultados = [
        check_01_cohorte_evaluable(),
        check_02_eventos_repetidos(),
        check_03_primer_intento(),
        check_04_denominador_cero(),
        check_05_filtro_vacio(),
        check_06_reingesta_identica(),
    ]
    return pd.DataFrame(resultados)


def test_01_cohorte_evaluable() -> None:
    assert check_01_cohorte_evaluable()["estado"] == "PASS"


def test_02_eventos_repetidos() -> None:
    assert check_02_eventos_repetidos()["estado"] == "PASS"


def test_03_primer_intento() -> None:
    assert check_03_primer_intento()["estado"] == "PASS"


def test_04_denominador_cero() -> None:
    assert check_04_denominador_cero()["estado"] == "PASS"


def test_05_filtro_vacio() -> None:
    assert check_05_filtro_vacio()["estado"] == "PASS"


def test_06_reingesta_identica() -> None:
    assert check_06_reingesta_identica()["estado"] == "PASS"
