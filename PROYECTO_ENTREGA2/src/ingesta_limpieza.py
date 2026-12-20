"""Pipeline reproducible de captura, limpieza (R01-R12), uniones y cuarentena.

Conserva intactos los CSV originales y registra bitácora, conciliaciones y políticas A y B.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

from .config import (
    CAMPOS_CRITICOS,
    DATA_DIR,
    ESTADOS_VALIDOS,
    EVIDENCE_DIR,
    LOTES_CORTE,
    LOTE_MESES,
    PREPARED_DIR,
    ROOT_DIR,
    SERVICIOS_VALIDOS,
    UMBRAL_LATENCIA_H,
)


def parse_dates_utc(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Interpreta ISO 8601 UTC y dd/mm/YYYY HH:MM:SS en UTC (R03)."""
    s = series.astype("string").str.strip()
    non_empty = s.notna() & s.ne("")
    is_dmy = non_empty & s.str.contains("/", na=False)
    is_iso = non_empty & ~is_dmy

    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns, UTC]")
    if is_iso.any():
        out.loc[is_iso] = pd.to_datetime(s.loc[is_iso], format="ISO8601", utc=True, errors="coerce")
    if is_dmy.any():
        out.loc[is_dmy] = pd.to_datetime(s.loc[is_dmy], format="%d/%m/%Y %H:%M:%S", utc=True, errors="coerce")

    invalid_nonnull = non_empty & out.isna()
    return out, is_dmy & out.notna(), invalid_nonnull


def parse_numeric_contract(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Convierte números con punto o coma decimal sin miles (R02)."""
    s = series.astype("string").str.strip()
    non_empty = s.notna() & s.ne("")
    has_comma = non_empty & s.str.contains(",", na=False)
    # Contrato: coma decimal sin separador de miles
    normalized = s.str.replace(",", ".", regex=False)
    num = pd.to_numeric(normalized, errors="coerce")
    comma_converted = has_comma & num.notna()
    nonconvertible = non_empty & num.isna()
    return num, comma_converted, nonconvertible


def verificar_fuentes_r01(base_dir: Path = ROOT_DIR) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, dict[str, Any]]:
    """R01: Verifica existencia, SHA-256, dimensiones y esquema contra metadatos.json y diccionario."""
    meta_path = base_dir / "metadatos.json"
    dic_path = base_dir / "diccionario_datos.csv"
    if not meta_path.exists():
        raise FileNotFoundError(f"Falta metadatos.json en {base_dir}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    dic = pd.read_csv(dic_path) if dic_path.exists() else pd.DataFrame()

    expected_cols_by_file: dict[str, list[str]] = {}
    if len(dic) > 0:
        for arch, grp in dic.groupby("archivo", sort=False):
            expected_cols_by_file[arch] = grp["campo"].tolist()

    loaded: dict[str, pd.DataFrame] = {}
    report_rows: list[dict[str, Any]] = []

    for f in meta["files"]:
        rel = f["archivo"]
        path = base_dir / rel
        exists = path.exists()
        if not exists:
            report_rows.append(
                {
                    "archivo": rel,
                    "existe": False,
                    "sha256_esperado": f["sha256"],
                    "sha256_observado": None,
                    "sha256_valido": False,
                    "filas_esperadas": f["filas"],
                    "filas_observadas": 0,
                    "columnas_esperadas": f["columnas"],
                    "columnas_observadas": 0,
                    "columnas_faltantes": "ARCHIVO_AUSENTE",
                    "columnas_inesperadas": "",
                    "esquema_valido": False,
                }
            )
            continue

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        sha_ok = digest == f["sha256"]
        assert sha_ok, f"Hash SHA-256 modificado para {rel}: {digest} != {f['sha256']}"

        df = pd.read_csv(path, dtype="string", keep_default_na=True)
        loaded[rel] = df

        exp_cols = expected_cols_by_file.get(rel, list(df.columns))
        obs_cols = list(df.columns)
        missing_cols = [c for c in exp_cols if c not in obs_cols]
        extra_cols = [c for c in obs_cols if c not in exp_cols]
        shape_ok = (len(df) == f["filas"]) and (len(obs_cols) == f["columnas"])
        schema_ok = sha_ok and shape_ok and not missing_cols and not extra_cols

        report_rows.append(
            {
                "archivo": rel,
                "existe": True,
                "sha256_esperado": f["sha256"],
                "sha256_observado": digest,
                "sha256_valido": sha_ok,
                "filas_esperadas": f["filas"],
                "filas_observadas": len(df),
                "columnas_esperadas": f["columnas"],
                "columnas_observadas": len(obs_cols),
                "columnas_faltantes": "|".join(missing_cols),
                "columnas_inesperadas": "|".join(extra_cols),
                "esquema_valido": schema_ok,
            }
        )

    report_df = pd.DataFrame(report_rows)
    return loaded, report_df, meta


def _append_log(
    log_entries: list[dict[str, Any]],
    df: pd.DataFrame,
    mask: pd.Series,
    campo: str,
    regla: str,
    motivo: str,
    accion: str,
    valor_original_col: pd.Series | None = None,
    valor_preparado_col: pd.Series | str | None = None,
    fecha_ejecucion: str = "",
) -> None:
    """Registra eventos de limpieza/cuarentena usando índices vectorizados (sin lentitud)."""
    if not mask.any():
        return
    sub = df.loc[mask]
    orig_vals = (
        valor_original_col.loc[mask].astype("string").fillna("<NA>")
        if valor_original_col is not None
        else sub[campo].astype("string").fillna("<NA>")
    )
    if isinstance(valor_preparado_col, pd.Series):
        prep_vals = valor_preparado_col.loc[mask].astype("string").fillna("<NA>")
    else:
        prep_vals = pd.Series(str(valor_preparado_col) if valor_preparado_col is not None else "<NA>", index=sub.index)

    ids = sub["envio_id"].astype("string").fillna("<SIN_ID>").tolist()
    lotes = sub["lote"].astype("string").fillna("<SIN_LOTE>").tolist()
    for eid, lot, vo, vp in zip(ids, lotes, orig_vals.tolist(), prep_vals.tolist()):
        log_entries.append(
            {
                "id_registro": eid,
                "lote": lot,
                "campo": campo,
                "valor_original": vo,
                "valor_preparado": vp,
                "regla": regla,
                "motivo": motivo,
                "accion": accion,
                "fecha_ejecucion": fecha_ejecucion,
            }
        )


def ejecutar_preparacion(
    base_dir: Path = ROOT_DIR,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """Ejecuta el flujo completo R01-R12, uniones, políticas A/B y guardado de artefactos."""
    fecha_ejec = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    loaded, reporte_esquema, meta = verificar_fuentes_r01(base_dir)

    # 1. Cargar lotes principales conservando metadatos de origen
    raw_frames = []
    for lote, corte_str in LOTES_CORTE.items():
        rel = f"datos/{lote}/envios.csv"
        df_l = loaded[rel].copy()
        df_l["lote"] = lote
        df_l["corte_lote"] = pd.Timestamp(corte_str)
        df_l["archivo_origen"] = rel
        df_l["fila_origen"] = np.arange(1, len(df_l) + 1, dtype=int)
        raw_frames.append(df_l)

    raw_all = pd.concat(raw_frames, ignore_index=True)
    business_cols = [c for c in loaded["datos/base/envios.csv"].columns]
    n_filas_recibidas = len(raw_all)

    # R04: Copias exactas sobre columnas de negocio (sin lote ni fila_origen)
    dup_mask = raw_all.duplicated(subset=business_cols, keep="first")
    auditoria_duplicados = raw_all.loc[dup_mask, ["envio_id", "lote", "archivo_origen", "fila_origen"] + business_cols].copy()
    auditoria_duplicados["regla"] = "R04"
    auditoria_duplicados["accion"] = "RETIRADA_COPIA_EXACTA"

    log_entries: list[dict[str, Any]] = []
    _append_log(
        log_entries,
        raw_all,
        dup_mask,
        campo="envio_id",
        regla="R04",
        motivo="Copia exacta en 14 columnas de negocio",
        accion="ELIMINACION_COPIA_EXACTA",
        valor_preparado_col="<ELIMINADA>",
        fecha_ejecucion=fecha_ejec,
    )

    df = raw_all.loc[~dup_mask].copy().reset_index(drop=True)
    n_copias_exactas = int(dup_mask.sum())

    # R05: Conflictos de clave primaria / negocio tras eliminar copias exactas
    pk_conflict_mask = df["envio_id"].isna() | df["envio_id"].duplicated(keep=False)
    n_conflictos_pk = int(pk_conflict_mask.sum())
    if pk_conflict_mask.any():
        _append_log(
            log_entries,
            df,
            pk_conflict_mask,
            campo="envio_id",
            regla="R05",
            motivo="Conflicto de clave primaria con valores distintos",
            accion="CUARENTENA_CONFLICTO_PK",
            valor_preparado_col="<CONFLICTO>",
            fecha_ejecucion=fecha_ejec,
        )

    # Guardar valores originales relevantes antes de normalizar
    raw_copy = df[business_cols].copy()

    # R02: Conversión numérica
    num_cols = ["peso_kg", "distancia_km", "intentos", "tarifa_clp", "costo_operacion_clp", "reclamo"]
    r02_nonconv = pd.Series(False, index=df.index)
    r02_details: dict[str, int] = {}
    for col in num_cols:
        num_s, comma_m, nonconv_m = parse_numeric_contract(raw_copy[col])
        df[col] = num_s
        r02_nonconv |= nonconv_m
        r02_details[f"{col}_coma_normalizada"] = int(comma_m.sum())
        r02_details[f"{col}_no_convertible"] = int(nonconv_m.sum())
        _append_log(
            log_entries,
            df,
            comma_m,
            campo=col,
            regla="R02",
            motivo="Coma decimal sin separador de miles convertida a punto",
            accion="CORRECCION_FORMATO",
            valor_original_col=raw_copy[col],
            valor_preparado_col=num_s.astype("string"),
            fecha_ejecucion=fecha_ejec,
        )
        _append_log(
            log_entries,
            df,
            nonconv_m,
            campo=col,
            regla="R02",
            motivo="Cadena no convertible a número según contrato",
            accion="CUARENTENA_INDICADOR",
            valor_original_col=raw_copy[col],
            valor_preparado_col="<NaN>",
            fecha_ejecucion=fecha_ejec,
        )

    # R03: Fechas en UTC y validación de período y secuencia de carga
    date_cols = ["fecha", "compromiso", "entrega", "cargado_en"]
    r03_invalid_date = pd.Series(False, index=df.index)
    for col in date_cols:
        dt_s, dmy_m, inv_m = parse_dates_utc(raw_copy[col])
        df[col] = dt_s
        r03_invalid_date |= inv_m
        _append_log(
            log_entries,
            df,
            dmy_m,
            campo=col,
            regla="R03",
            motivo="Fecha dd/mm/YYYY HH:MM:SS normalizada a UTC ISO",
            accion="CORRECCION_FORMATO",
            valor_original_col=raw_copy[col],
            valor_preparado_col=dt_s.dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            fecha_ejecucion=fecha_ejec,
        )
        _append_log(
            log_entries,
            df,
            inv_m,
            campo=col,
            regla="R03",
            motivo="Cadena de fecha no interpretable en UTC",
            accion="CUARENTENA_INDICADOR",
            valor_original_col=raw_copy[col],
            valor_preparado_col="<NaT>",
            fecha_ejecucion=fecha_ejec,
        )

    # Validar período del lote y fecha <= cargado_en <= corte_lote
    periodo_esperado_ok = pd.Series(True, index=df.index)
    for lote, (m_lo, m_hi) in LOTE_MESES.items():
        m_lote = df["lote"].eq(lote) & df["fecha"].notna()
        in_range = (df["fecha"].dt.year == 2025) & (df["fecha"].dt.month >= m_lo) & (df["fecha"].dt.month <= m_hi)
        periodo_esperado_ok.loc[m_lote] = in_range.loc[m_lote]

    r03_fecha_faltante_o_inv = df["fecha"].isna()
    r03_carga_anomala = (
        df["cargado_en"].isna()
        | (df["fecha"].notna() & (df["cargado_en"] < df["fecha"]))
        | (df["cargado_en"] > df["corte_lote"])
    )
    r03_falla = r03_invalid_date | r03_fecha_faltante_o_inv | ~periodo_esperado_ok | r03_carga_anomala
    _append_log(
        log_entries,
        df,
        df["fecha"].notna() & df["cargado_en"].notna() & (df["cargado_en"] < df["fecha"]),
        campo="cargado_en",
        regla="R03",
        motivo="cargado_en anterior a fecha de negocio",
        accion="ANOMALIA_LATENCIA",
        valor_original_col=raw_copy["cargado_en"],
        valor_preparado_col=df["cargado_en"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        fecha_ejecucion=fecha_ejec,
    )

    # R07: Normalización de espacios, mayúsculas y validación contra dominios
    df["servicio"] = (
        raw_copy["servicio"]
        .astype("string")
        .str.strip()
        .str.lower()
        .str.replace("á", "a", regex=False)
    )
    srv_norm_m = raw_copy["servicio"].notna() & raw_copy["servicio"].ne(df["servicio"])
    _append_log(
        log_entries,
        df,
        srv_norm_m,
        campo="servicio",
        regla="R07",
        motivo="Normalización de espacios y mayúsculas a dominio canónico",
        accion="CORRECCION_FORMATO",
        valor_original_col=raw_copy["servicio"],
        valor_preparado_col=df["servicio"],
        fecha_ejecucion=fecha_ejec,
    )
    df["estado"] = raw_copy["estado"].astype("string").str.strip().str.lower()
    df["destino_id"] = raw_copy["destino_id"].astype("string").str.strip().str.upper()

    r07_srv_inv = ~df["servicio"].isin(SERVICIOS_VALIDOS)
    r07_est_inv = ~df["estado"].isin(ESTADOS_VALIDOS)
    r07_falla = r07_srv_inv | r07_est_inv

    # R06: Campos críticos y nulos estructurales
    # Nulo estructural: entrega vacía cuando estado in ('en_transito', 'cancelado')
    r06_nulo_estructural_entrega = df["estado"].isin(["en_transito", "cancelado"]) & df["entrega"].isna()
    r06_peso_ausente = df["peso_kg"].isna()
    r06_entrega_ausente_entregado = df["estado"].eq("entregado") & (
        raw_copy["entrega"].isna() | raw_copy["entrega"].astype("string").str.strip().eq("")
    )
    r06_otros_criticos = pd.Series(False, index=df.index)
    for c in CAMPOS_CRITICOS:
        if c not in ("peso_kg",):
            r06_otros_criticos |= df[c].isna()
    r06_falla = r06_peso_ausente | r06_entrega_ausente_entregado | r06_otros_criticos

    _append_log(
        log_entries,
        df,
        r06_peso_ausente & ~r02_nonconv,
        campo="peso_kg",
        regla="R06",
        motivo="Campo crítico peso_kg ausente en origen",
        accion="CUARENTENA_INDICADOR",
        valor_original_col=raw_copy["peso_kg"],
        valor_preparado_col="<NaN>",
        fecha_ejecucion=fecha_ejec,
    )
    _append_log(
        log_entries,
        df,
        r06_entrega_ausente_entregado,
        campo="entrega",
        regla="R06/R10",
        motivo="Estado entregado con fecha de entrega ausente",
        accion="CUARENTENA_CUMPLIMIENTO_ATRASO",
        valor_original_col=raw_copy["entrega"],
        valor_preparado_col="<NaT>",
        fecha_ejecucion=fecha_ejec,
    )

    # R08: Cruces con destinos, sla_historial y R12 eventos_envio (con conciliación antes/después)
    conciliaciones: list[dict[str, Any]] = []

    # 8a. destinos.csv (N:1)
    dim_dest = loaded["datos/dimensiones/destinos.csv"].copy()
    dim_dest["destino_id"] = dim_dest["destino_id"].astype("string").str.strip().str.upper()
    assert dim_dest["destino_id"].is_unique, "destinos.csv tiene destino_id duplicados"

    tarifa_antes = float(df["tarifa_clp"].fillna(0).sum())
    costo_antes = float(df["costo_operacion_clp"].fillna(0).sum())
    filas_antes = len(df)
    claves_antes = int(df["envio_id"].nunique())

    df = df.merge(dim_dest, on="destino_id", how="left", validate="many_to_one")
    r08_dest_sin_match = df["zona"].isna()
    _append_log(
        log_entries,
        df,
        r08_dest_sin_match,
        campo="destino_id",
        regla="R08",
        motivo="Clave foránea destino_id sin correspondencia en destinos.csv",
        accion="CUARENTENA_SEGMENTACION",
        valor_original_col=df["destino_id"],
        valor_preparado_col="<SIN_CATALOGO>",
        fecha_ejecucion=fecha_ejec,
    )
    conciliaciones.append(
        {
            "cruce": "envios -> destinos.csv (N:1)",
            "filas_antes": filas_antes,
            "filas_despues": len(df),
            "claves_distintas_antes": claves_antes,
            "claves_distintas_despues": int(df["envio_id"].nunique()),
            "sin_correspondencia": int(r08_dest_sin_match.sum()),
            "coincidencias_multiples": 0,
            "suma_tarifa_antes_clp": tarifa_antes,
            "suma_tarifa_despues_clp": float(df["tarifa_clp"].fillna(0).sum()),
            "suma_costo_antes_clp": costo_antes,
            "suma_costo_despues_clp": float(df["costo_operacion_clp"].fillna(0).sum()),
        }
    )

    # 8b. sla_historial.csv (temporal [vigente_desde, vigente_hasta))
    sla_hist = loaded["datos/complementarios/sla_historial.csv"].copy()
    sla_hist["destino_id"] = sla_hist["destino_id"].astype("string").str.strip().str.upper()
    sla_hist["servicio"] = sla_hist["servicio"].astype("string").str.strip().str.lower()
    sla_hist["vigente_desde"], _, _ = parse_dates_utc(sla_hist["vigente_desde"])
    sla_hist["vigente_hasta"], _, _ = parse_dates_utc(sla_hist["vigente_hasta"])
    sla_hist["sla_horas_vigente"] = pd.to_numeric(sla_hist["sla_horas_vigente"], errors="raise")

    cand = df[["envio_id", "destino_id", "servicio", "fecha"]].merge(
        sla_hist, on=["destino_id", "servicio"], how="left"
    )
    hits = cand[
        cand["fecha"].notna()
        & cand["vigente_desde"].notna()
        & (cand["fecha"] >= cand["vigente_desde"])
        & (cand["fecha"] < cand["vigente_hasta"])
    ]
    sla_multi = int(hits["envio_id"].duplicated().sum())
    assert sla_multi == 0, f"Coincidencias múltiples en sla_historial: {sla_multi}"

    df = df.merge(hits[["envio_id", "sla_horas_vigente"]], on="envio_id", how="left", validate="one_to_one")
    r08_sla_sin_match = df["sla_horas_vigente"].isna()
    conciliaciones.append(
        {
            "cruce": "envios -> sla_historial.csv (temporal [desde, hasta))",
            "filas_antes": filas_antes,
            "filas_despues": len(df),
            "claves_distintas_antes": claves_antes,
            "claves_distintas_despues": int(df["envio_id"].nunique()),
            "sin_correspondencia": int(r08_sla_sin_match.sum()),
            "coincidencias_multiples": sla_multi,
            "suma_tarifa_antes_clp": tarifa_antes,
            "suma_tarifa_despues_clp": float(df["tarifa_clp"].fillna(0).sum()),
            "suma_costo_antes_clp": costo_antes,
            "suma_costo_despues_clp": float(df["costo_operacion_clp"].fillna(0).sum()),
        }
    )

    # R12: eventos_envio.csv -> eventos_resumidos (1 fila por envio_id) y unión 1:1
    ev_raw = loaded["datos/complementarios/eventos_envio.csv"].copy()
    ev_raw["instante"], _, ev_bad_dt = parse_dates_utc(ev_raw["instante"])
    ev_raw["tipo_evento"] = ev_raw["tipo_evento"].astype("string").str.strip().str.lower()
    ev_id_unico = bool(ev_raw["evento_id"].is_unique)
    assert ev_id_unico, "evento_id duplicado en eventos_envio.csv"

    envios_amp_ids = set(df.loc[df["lote"].eq("ampliacion"), "envio_id"])
    ev_huerfanos = int((~ev_raw["envio_id"].isin(set(df["envio_id"]))).sum())
    ev_fuera_amp = int((~ev_raw["envio_id"].isin(envios_amp_ids)).sum())

    ev_piv = ev_raw.pivot(index="envio_id", columns="tipo_evento", values="instante").add_prefix("evento_")
    ev_counts = ev_raw.groupby("envio_id").size().rename("n_eventos")
    eventos_resumidos = ev_piv.join(ev_counts).reset_index()

    # Validar secuencia temporal de eventos respecto al envío y corte
    df = df.merge(eventos_resumidos, on="envio_id", how="left", validate="one_to_one")
    ev_en_amp = df["lote"].eq("ampliacion")
    ev_faltante_en_amp = ev_en_amp & df["evento_recepcion"].isna()
    corte_amp = pd.Timestamp(LOTES_CORTE["ampliacion"])

    # Secuencia válida: recepcion <= posterior <= corte_lote
    ev_post = df["evento_entrega"].combine_first(df["evento_cancelacion"]).combine_first(df["evento_ultimo_control"])
    ev_sec_ok = (
        df["evento_recepcion"].notna()
        & ev_post.notna()
        & (df["evento_recepcion"] <= ev_post)
        & (ev_post <= df["corte_lote"])
    )
    eventos_resumidos = df.loc[
        df["lote"].eq("ampliacion"),
        ["envio_id", "n_eventos", "evento_recepcion", "evento_entrega", "evento_cancelacion", "evento_ultimo_control"],
    ].copy()
    eventos_resumidos["secuencia_temporal_valida"] = ev_sec_ok.loc[df["lote"].eq("ampliacion")].values

    r12_falla = ev_faltante_en_amp | (ev_en_amp & ~ev_sec_ok)
    conciliaciones.append(
        {
            "cruce": "envios -> eventos_resumidos (1:1 desde eventos_envio.csv)",
            "filas_antes": filas_antes,
            "filas_despues": len(df),
            "claves_distintas_antes": claves_antes,
            "claves_distintas_despues": int(df["envio_id"].nunique()),
            "sin_correspondencia": int(ev_faltante_en_amp.sum()),
            "coincidencias_multiples": 0,
            "suma_tarifa_antes_clp": tarifa_antes,
            "suma_tarifa_despues_clp": float(df["tarifa_clp"].fillna(0).sum()),
            "suma_costo_antes_clp": costo_antes,
            "suma_costo_despues_clp": float(df["costo_operacion_clp"].fillna(0).sum()),
        }
    )

    # R09: Dominios numéricos
    r09_peso = df["peso_kg"].notna() & (df["peso_kg"] <= 0)
    r09_dist = df["distancia_km"].notna() & (df["distancia_km"] < 0)
    r09_tarifa = df["tarifa_clp"].notna() & (df["tarifa_clp"] < 0)
    r09_costo = df["costo_operacion_clp"].notna() & (df["costo_operacion_clp"] < 0)
    r09_intentos = df["intentos"].notna() & ((df["intentos"] < 0) | (df["intentos"] % 1 != 0))
    r09_reclamo = df["reclamo"].notna() & (~df["reclamo"].isin([0, 1]))
    r09_falla = r09_peso | r09_dist | r09_tarifa | r09_costo | r09_intentos | r09_reclamo
    _append_log(
        log_entries,
        df,
        r09_peso,
        campo="peso_kg",
        regla="R09",
        motivo="peso_kg no positivo (<= 0)",
        accion="CUARENTENA_INDICADOR",
        valor_original_col=raw_copy["peso_kg"],
        valor_preparado_col=df["peso_kg"].astype("string"),
        fecha_ejecucion=fecha_ejec,
    )

    # R10: Estado canónico y presencia de entrega
    r10_entregado_sin_entrega = df["estado"].eq("entregado") & df["entrega"].isna()
    r10_no_entregado_con_entrega = df["estado"].isin(["en_transito", "cancelado"]) & df["entrega"].notna()
    r10_falla = r07_est_inv | r10_entregado_sin_entrega | r10_no_entregado_con_entrega

    # R11: Orden temporal fecha <= compromiso; fecha <= entrega <= corte; comparación vs SLA vigente
    r11_comp_lt_fecha = df["fecha"].notna() & df["compromiso"].notna() & (df["compromiso"] < df["fecha"])
    r11_ent_incoherente = df["entrega"].notna() & (
        (df["fecha"].notna() & (df["entrega"] < df["fecha"])) | (df["entrega"] > df["corte_lote"])
    )
    df["compromiso_sla"] = df["fecha"] + pd.to_timedelta(df["sla_horas_vigente"], unit="h")
    df["discrepancia_sla_h"] = np.where(
        df["compromiso"].notna() & df["compromiso_sla"].notna(),
        (df["compromiso"] - df["compromiso_sla"]).dt.total_seconds() / 3600.0,
        np.nan,
    )
    r11_discrepancia_sla = df["discrepancia_sla_h"].notna() & (df["discrepancia_sla_h"].abs() > 1e-6)
    r11_falla = r11_comp_lt_fecha | r11_ent_incoherente

    _append_log(
        log_entries,
        df,
        r11_ent_incoherente,
        campo="entrega",
        regla="R11",
        motivo="Fecha de entrega anterior a fecha de negocio o posterior al corte",
        accion="CUARENTENA_CUMPLIMIENTO_ATRASO",
        valor_original_col=raw_copy["entrega"],
        valor_preparado_col=df["entrega"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        fecha_ejecucion=fecha_ejec,
    )

    # Bandera de evidencia de evento_entrega válido para filas entregadas con defecto en entrega principal
    df["evidencia_evento_entrega_valida"] = (
        df["estado"].eq("entregado")
        & (r10_entregado_sin_entrega | r11_ent_incoherente)
        & df["evento_entrega"].notna()
        & df["fecha"].notna()
        & (df["evento_entrega"] >= df["fecha"])
        & (df["evento_entrega"] <= df["corte_lote"])
    )

    # Variables analíticas de población y KPI
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    df["semana"] = df["fecha"].dt.strftime("%G-W%V")
    df["latencia_h"] = np.where(
        df["fecha"].notna() & df["cargado_en"].notna(),
        (df["cargado_en"] - df["fecha"]).dt.total_seconds() / 3600.0,
        np.nan,
    )
    df["promesa_h"] = np.where(
        df["fecha"].notna() & df["compromiso"].notna(),
        (df["compromiso"] - df["fecha"]).dt.total_seconds() / 3600.0,
        np.nan,
    )

    fecha_ok = df["fecha"].notna()
    comp_ok = df["compromiso"].notna() & fecha_ok & (df["compromiso"] >= df["fecha"])
    ent_valida = df["estado"].eq("entregado") & df["entrega"].notna() & fecha_ok & (df["entrega"] >= df["fecha"]) & (df["entrega"] <= df["corte_lote"])

    df["expuesto"] = (~df["estado"].eq("cancelado")) & comp_ok & (df["compromiso"] <= df["corte_lote"])
    df["evaluado_cumplimiento"] = df["expuesto"] & (ent_valida | df["estado"].eq("en_transito"))
    df["incumple"] = df["evaluado_cumplimiento"] & (df["estado"].eq("en_transito") | (df["entrega"] > df["compromiso"]))
    df["cumple"] = df["evaluado_cumplimiento"] & ~df["incumple"]
    df["desconocido_cumplimiento"] = df["expuesto"] & ~df["evaluado_cumplimiento"]

    # KPI 2: Costo por envío entregado
    df["elegible_costo_entregado"] = (
        df["estado"].eq("entregado")
        & df["costo_operacion_clp"].notna()
        & (df["costo_operacion_clp"] >= 0)
    )
    # KPI 3: Margen operacional docente
    df["elegible_margen"] = (
        (~df["estado"].eq("cancelado"))
        & df["tarifa_clp"].notna()
        & (df["tarifa_clp"] >= 0)
        & df["costo_operacion_clp"].notna()
        & (df["costo_operacion_clp"] >= 0)
    )
    # KPI 4: Entrega en primer intento (solo entregados con intentos válidos)
    df["elegible_primer_intento"] = (
        df["estado"].eq("entregado")
        & df["intentos"].notna()
        & (df["intentos"] >= 0)
        & (df["intentos"] % 1 == 0)
    )
    # KPI 5: Backlog vencido (no cancelados, compromiso <= corte, aún en_transito al corte)
    df["es_backlog_vencido"] = (
        (~df["estado"].eq("cancelado"))
        & comp_ok
        & (df["compromiso"] <= df["corte_lote"])
        & df["estado"].eq("en_transito")
    )
    df["antiguedad_backlog_h"] = np.where(
        df["es_backlog_vencido"],
        np.maximum(0.0, (df["corte_lote"] - df["compromiso"]).dt.total_seconds() / 3600.0),
        np.nan,
    )
    # KPI 6: Atraso entre entregados válidos (sin pendientes)
    df["elegible_atraso_entregado"] = ent_valida & comp_ok
    df["atraso_entregado_h"] = np.where(
        df["elegible_atraso_entregado"],
        np.maximum(0.0, (df["entrega"] - df["compromiso"]).dt.total_seconds() / 3600.0),
        np.nan,
    )

    # Política A (conservadora): exige validez simultánea de todo el conjunto crítico analítico
    # Nota: R08_sla_sin_match solo falla cuando falta fecha o destino_id (validado en R03 y R08_dest)
    df["falla_R02"] = r02_nonconv
    df["falla_R03"] = r03_falla
    df["falla_R05"] = pk_conflict_mask
    df["falla_R06"] = r06_falla
    df["falla_R07"] = r07_falla
    df["falla_R08"] = r08_dest_sin_match | r08_sla_sin_match
    df["falla_R09"] = r09_falla
    df["falla_R10"] = r10_falla
    df["falla_R11"] = r11_falla
    df["falla_R12"] = r12_falla

    rule_cols = ["falla_R02", "falla_R03", "falla_R05", "falla_R06", "falla_R07", "falla_R08", "falla_R09", "falla_R10", "falla_R11", "falla_R12"]
    df["alguna_regla_fallida"] = df[rule_cols].any(axis=1)
    df["elegible_A"] = ~df["alguna_regla_fallida"]

    # Cuarentena detallada conservando todos los motivos
    q_mask = df["alguna_regla_fallida"]
    reglas_motivos = pd.Series("", index=df.index, dtype="string")
    rule_map = {
        "falla_R02": "R02_numero_no_convertible",
        "falla_R03": "R03_fecha_o_carga_invalida",
        "falla_R05": "R05_conflicto_pk",
        "falla_R06": "R06_nulo_campo_critico",
        "falla_R07": "R07_dominio_invalido",
        "falla_R08": "R08_fk_o_sla_sin_match",
        "falla_R09": "R09_rango_numerico_invalido",
        "falla_R10": "R10_entrega_ausente_o_sobrante",
        "falla_R11": "R11_orden_temporal_invalido",
        "falla_R12": "R12_secuencia_eventos",
    }
    for col_f, tag in rule_map.items():
        add_m = df[col_f]
        reglas_motivos = np.where(
            add_m,
            np.where(reglas_motivos == "", tag, reglas_motivos + "|" + tag),
            reglas_motivos,
        )
    df["motivos_cuarentena"] = pd.Series(reglas_motivos, index=df.index, dtype="string")

    cuarentena_df = df.loc[q_mask, ["envio_id", "lote", "archivo_origen", "fila_origen", "destino_id", "servicio", "estado", "motivos_cuarentena", "evidencia_evento_entrega_valida"]].copy()
    for orig_c in ["fecha", "compromiso", "entrega", "peso_kg", "cargado_en"]:
        cuarentena_df[f"orig_{orig_c}"] = raw_copy.loc[q_mask, orig_c].values

    # Metas 2025 -> formato largo tidy (reemplaza analíticamente metas_ancho.csv)
    metas_w = loaded["datos/complementarios/metas_2025_ancho.csv"].copy()
    metas_tidy = metas_w.melt(
        id_vars=["destino_id", "indicador", "unidad", "sentido"],
        var_name="mes",
        value_name="meta",
    )
    metas_tidy["destino_id"] = metas_tidy["destino_id"].astype("string").str.strip().str.upper()
    metas_tidy["mes"] = metas_tidy["mes"].str.replace("m", "", regex=False).str.replace("_", "-", regex=False)
    metas_tidy["meta"] = pd.to_numeric(metas_tidy["meta"], errors="raise")
    assert not metas_tidy.duplicated(["destino_id", "indicador", "mes"]).any()

    # Tabla de reglas R01..R12 en formato plantilla_reglas_calidad.csv
    reglas_df = pd.DataFrame(
        [
            ("R01", "todos (9 CSV)", "esquema_y_sha256", "Columnas, dimensiones y hash SHA-256 coinciden con contrato", "critica", "archivos manifiesto", len(reporte_esquema), int((~reporte_esquema["esquema_valido"]).sum()), "Abortar si hay alteración; reportar faltantes", "Garantiza integridad de fuentes antes de transformar", "Todos los KPI"),
            ("R02", "envios", "peso_kg,distancia_km,intentos,tarifa_clp,costo_operacion_clp,reclamo", "Conversión numérica punto o coma decimal sin miles; detectar no convertibles", "alta", "entidades deduplicadas", len(df), int(r02_nonconv.sum()), "Normalizar 600 comas decimales; pasar 'PENDIENTE' a NaN y cuarentena", "Evita pérdida de registros válidos con coma y excluye texto inválido", "Peso/costo y Política A"),
            ("R03", "envios", "fecha,compromiso,entrega,cargado_en", "Parseo ISO/dd-mm UTC; periodo del lote y fecha <= cargado_en <= corte", "critica", "entidades deduplicadas", len(df), int(r03_falla.sum()), "Normalizar dd/mm a UTC; cuarentena a fechas inválidas y reportar carga < fecha", "Sin fecha válida no hay cohorte ni latencia interpretable", "Exposición, Cumplimiento, Latencia"),
            ("R04", "envios", "14 columnas de negocio", "Copias exactas entre columnas de negocio sin lote ni fila_origen", "critica", "filas recibidas", n_filas_recibidas, n_copias_exactas, "Conservar una copia y auditar 700 retiradas en auditoria_duplicados.csv", "Evita doble conteo de envíos, costos y tarifas", "Todos los KPI"),
            ("R05", "envios", "envio_id", "Unicidad de clave principal y ausencia de conflictos con valores distintos", "critica", "entidades deduplicadas", len(df), n_conflictos_pk, "Cuarentena completa ante conflicto sin resolver por primera fila", "Evita decisiones arbitrarias ante registros contradictorios", "Todos los KPI"),
            ("R06", "envios", "campos críticos y entrega", "Nulos en campos críticos excluyendo entrega nula estructural en tránsito/cancelado", "alta", "entidades deduplicadas", len(df), int(r06_falla.sum()), "Diferenciar nulos estructurales (cancelado/tránsito) de defectos; no imputar", "Imputar sesgaría ruralidad y cumplimiento", "Peso, Cumplimiento y Política A"),
            ("R07", "envios", "servicio,estado,destino_id", "Normalización de espacios/mayúsculas y validación contra dominios", "media", "entidades deduplicadas", len(df), int(r07_falla.sum()), "Normalizar 1.500 variantes inequívocas de servicio; registrar en bitácora", "Evita fragmentar segmentos y perder cruces de SLA", "Segmentación por servicio y SLA"),
            ("R08", "envios/dim/sla", "destino_id,sla_horas_vigente", "Integridad referencial N:1 y coincidencia temporal única [desde, hasta)", "alta", "entidades deduplicadas", len(df), int((r08_dest_sin_match | r08_sla_sin_match).sum()), "Cuarentena de zona desconocida para ranking; conservar en global bajo Política B", "Evita perder envíos globales o duplicar filas por vigencia", "Rankings por zona y análisis SLA"),
            ("R09", "envios", "peso_kg,distancia_km,tarifa_clp,costo_operacion_clp,intentos,reclamo", "peso_kg > 0; importes/distancia >= 0; intentos entero >= 0; reclamo in {0,1}", "alta", "entidades deduplicadas", len(df), int(r09_falla.sum()), "Excluir peso_kg <= 0 de análisis físico y Política A; conservar envío en otros KPI", "Valores no positivos distorsionan distribuciones físicas", "Relaciones físicas y Política A"),
            ("R10", "envios", "estado,entrega", "estado canónico; entregado exige entrega válida; tránsito/cancelado admiten nulo", "critica", "entidades deduplicadas", len(df), int(r10_falla.sum()), "Clasificar entregados sin entrega como desconocidos en exposición (sin inventar fecha)", "Mantiene transparencia mediante bandas inferior/superior", "Cumplimiento y Atraso P90"),
            ("R11", "envios", "fecha,compromiso,entrega,sla_horas_vigente", "fecha <= compromiso; fecha <= entrega <= corte; contrastar compromiso vs SLA vigente", "critica", "entidades deduplicadas", len(df), int(r11_falla.sum()), "Excluir entrega < fecha del atraso y marcar desconocidos; conservar SLA y compromiso", "Evita atrasos negativos o inventados y audita promesas", "Cumplimiento y Atraso P90"),
            ("R12", "eventos_envio", "evento_id,envio_id,instante", "evento_id único; envío existente; secuencia temporal <= corte; agregación 1:1", "alta", "envíos lote ampliacion", int(ev_en_amp.sum()), int(r12_falla.sum()), "Pivotear 200.000 eventos a 100.000 filas antes de unir 1:1; no sumar costos", "Evita duplicar tarifa/costo (prueba de eventos repetidos)", "Costo, Margen y evidencia de entrega"),
        ],
        columns=[
            "regla_id", "tabla", "campo", "condicion", "severidad", "denominador",
            "filas_evaluadas", "filas_fallidas", "tratamiento", "justificacion", "impacto_KPI"
        ],
    )

    bitacora_df = pd.DataFrame(
        log_entries,
        columns=[
            "id_registro", "lote", "campo", "valor_original", "valor_preparado",
            "regla", "motivo", "accion", "fecha_ejecucion"
        ],
    )

    conciliacion_df = pd.DataFrame(conciliaciones)

    # Resumen de reglas y conteos útiles para métricas de calidad
    resumen_ingesta = {
        "fecha_ejecucion_utc": fecha_ejec,
        "filas_recibidas": n_filas_recibidas,
        "copias_exactas_retiradas": n_copias_exactas,
        "entidades_unicas": len(df),
        "conflictos_clave_pk": n_conflictos_pk,
        "r02_detalles": r02_details,
        "r03_fecha_invalida_o_nula": int(r03_fecha_faltante_o_inv.sum()),
        "r03_carga_lt_fecha": int((df["fecha"].notna() & df["cargado_en"].notna() & (df["cargado_en"] < df["fecha"])).sum()),
        "r06_peso_ausente_total": int(r06_peso_ausente.sum()),
        "r06_nulo_estructural_entrega": int(r06_nulo_estructural_entrega.sum()),
        "r08_destinos_sin_match": int(r08_dest_sin_match.sum()),
        "r08_sla_sin_match": int(r08_sla_sin_match.sum()),
        "r09_peso_le_0": int(r09_peso.sum()),
        "r10_entregado_sin_entrega": int(r10_entregado_sin_entrega.sum()),
        "r11_entrega_incoherente": int(r11_ent_incoherente.sum()),
        "r11_discrepancia_sla": int(r11_discrepancia_sla.sum()),
        "r12_eventos_totales": len(ev_raw),
        "r12_eventos_huerfanos": ev_huerfanos,
        "r12_eventos_fuera_ampliacion": ev_fuera_amp,
        "r12_candidatos_recuperacion_evento": int(df["evidencia_evento_entrega_valida"].sum()),
        "filas_elegibles_politica_A": int(df["elegible_A"].sum()),
        "filas_cuarentena": int(q_mask.sum()),
    }

    if save_outputs:
        PREPARED_DIR.mkdir(parents=True, exist_ok=True)
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

        # Guardar tablas preparadas en Parquet (rápido y conserva tipos/UTC) y CSV para inspección
        df.to_parquet(PREPARED_DIR / "envios_preparados.parquet", index=False)
        eventos_resumidos.to_parquet(PREPARED_DIR / "eventos_resumidos.parquet", index=False)
        eventos_resumidos.to_csv(PREPARED_DIR / "eventos_resumidos.csv", index=False, encoding="utf-8-sig")
        metas_tidy.to_csv(PREPARED_DIR / "metas_tidy.csv", index=False, encoding="utf-8-sig")
        cuarentena_df.to_csv(PREPARED_DIR / "cuarentena.csv", index=False, encoding="utf-8-sig")

        reporte_esquema.to_csv(EVIDENCE_DIR / "reporte_esquema.csv", index=False, encoding="utf-8-sig")
        auditoria_duplicados.to_csv(EVIDENCE_DIR / "auditoria_duplicados.csv", index=False, encoding="utf-8-sig")
        reglas_df.to_csv(EVIDENCE_DIR / "reglas_calidad.csv", index=False, encoding="utf-8-sig")
        bitacora_df.to_csv(EVIDENCE_DIR / "bitacora_decisiones.csv", index=False, encoding="utf-8-sig")
        conciliacion_df.to_csv(EVIDENCE_DIR / "conciliacion_cruces.csv", index=False, encoding="utf-8-sig")
        (EVIDENCE_DIR / "resumen_ingesta.json").write_text(
            json.dumps(resumen_ingesta, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    return {
        "envios": df,
        "eventos_resumidos": eventos_resumidos,
        "metas_tidy": metas_tidy,
        "cuarentena": cuarentena_df,
        "reporte_esquema": reporte_esquema,
        "auditoria_duplicados": auditoria_duplicados,
        "reglas_calidad": reglas_df,
        "bitacora": bitacora_df,
        "conciliacion_cruces": conciliacion_df,
        "resumen_ingesta": resumen_ingesta,
    }
