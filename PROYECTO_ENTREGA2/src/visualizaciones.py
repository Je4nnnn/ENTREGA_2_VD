"""Generación reproducible de gráficos analíticos, gráfico deficiente vs corregido y boceto."""
from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR
    from src.kpis import calcular_kpis_agrupados, calcular_kpis_segmento
else:
    from .config import EVIDENCE_DIR, FIGURES_DIR, PREPARED_DIR
    from .kpis import calcular_kpis_agrupados, calcular_kpis_segmento


def generar_grafico_deficiente_vs_corregido(
    df: pd.DataFrame,
    out_dir: Path = FIGURES_DIR,
) -> dict[str, float | int]:
    """Genera el gráfico intencionalmente deficiente (solo entregados) y su corrección."""
    out_dir.mkdir(parents=True, exist_ok=True)
    valid = df[df["zona"].notna()].copy()

    # Cálculo INCORRECTO: solo entregados válidos (omite vencidos en tránsito)
    solo_ent = valid[valid["elegible_atraso_entregado"]].copy()
    solo_ent["puntual"] = solo_ent["entrega"] <= solo_ent["compromiso"]
    g_bad = solo_ent.groupby(["zona", "tipo_zona"], as_index=False).agg(
        cumplimientos_bad=("puntual", "sum"),
        denominador_bad=("envio_id", "size"),
    )
    g_bad["cumplimiento_bad_pct"] = 100.0 * g_bad["cumplimientos_bad"] / g_bad["denominador_bad"]

    # Cálculo CORRECTO (Política B): cohorte elegible completa (incluye vencidos en tránsito)
    g_ok = calcular_kpis_agrupados(valid, ["zona", "tipo_zona"], politica="B", min_evaluados=100)

    comp = g_ok.merge(g_bad, on=["zona", "tipo_zona"])
    comp["sesgo_pp"] = comp["cumplimiento_bad_pct"] - comp["cumplimiento_pct"]
    comp = comp.sort_values("cumplimiento_pct", ascending=True).reset_index(drop=True)

    # Cifras globales para comparación explícita
    global_ok = calcular_kpis_segmento(df, politica="B")
    ent_all = df[df["elegible_atraso_entregado"]]
    bad_num_global = int((ent_all["entrega"] <= ent_all["compromiso"]).sum())
    bad_den_global = int(len(ent_all))
    bad_pct_global = 100.0 * bad_num_global / bad_den_global

    # Figura comparativa lado a lado (Top 10 zonas más afectadas + resumen global)
    top = comp.head(10).copy()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), sharey=True)
    y = np.arange(len(top))
    x_max = 132
    label_bbox = dict(boxstyle="square,pad=0.14", facecolor="white", edgecolor="none", alpha=1.0)

    # Panel izquierdo: INCORRECTO
    ax1.barh(y, top["cumplimiento_bad_pct"], color="#d97706", alpha=0.85, zorder=2)
    ax1.axvline(90.0, color="#6b7280", linestyle="--", linewidth=1.1, alpha=0.65, zorder=1)
    ax1.set_yticks(y)
    ax1.set_yticklabels([f"{r.zona} ({r.tipo_zona})" for r in top.itertuples()], fontsize=9)
    ax1.set_xlim(0, x_max)
    ax1.set_ylim(-0.6, len(top) + 0.15)
    ax1.set_xticks([0, 20, 40, 60, 80, 100])
    ax1.set_xlabel("Cumplimiento aparente (%)")
    ax1.set_title(
        "INCORRECTO (Fines Docentes): Solo Entregados\n"
        f"Global: {bad_pct_global:.2f}% ({bad_num_global:,} / {bad_den_global:,}) | Omite {global_ok['backlog_vencido_n']:,} vencidos en tránsito",
        fontsize=9.8,
        color="#991b1b",
        fontweight="bold",
    )
    ax1.grid(axis="x", linestyle="--", alpha=0.35, zorder=0)
    for i, r in enumerate(top.itertuples()):
        ax1.text(
            r.cumplimiento_bad_pct + 1.0,
            i,
            f"{r.cumplimiento_bad_pct:.1f}% (n={r.denominador_bad:,})",
            va="center",
            fontsize=8,
            bbox=label_bbox,
            zorder=4,
        )

    # Panel derecho: CORREGIDO
    colors_ok = ["#b91c1c" if t == "rural" else "#1d4ed8" for t in top["tipo_zona"]]
    ax2.barh(y, top["cumplimiento_pct"], color=colors_ok, alpha=0.9, zorder=2)
    ax2.axvline(90.0, color="#111827", linestyle="--", linewidth=1.2, label="Meta docente (90%)", zorder=1)
    ax2.set_xlim(0, x_max)
    ax2.set_xticks([0, 20, 40, 60, 80, 100])
    ax2.set_xlabel("Cumplimiento real sobre cohorte elegible (%)")
    ax2.set_title(
        "CORREGIDO (Política B): Entregados + Vencidos en Tránsito\n"
        f"Global: {global_ok['cumplimiento_pct']:.2f}% ({global_ok['cumplimientos']:,} / {global_ok['evaluados_cumplimiento']:,}) | Sesgo evitado: +{bad_pct_global - global_ok['cumplimiento_pct']:.2f} pp",
        fontsize=9.8,
        color="#065f46",
        fontweight="bold",
    )
    ax2.grid(axis="x", linestyle="--", alpha=0.35, zorder=0)
    ax2.legend(loc="upper right", fontsize=8.5, framealpha=0.95)
    for i, r in enumerate(top.itertuples()):
        ax2.text(
            r.cumplimiento_pct + 1.0,
            i,
            f"{r.cumplimiento_pct:.1f}% (n={r.evaluados_cumplimiento:,}; +{r.sesgo_pp:.1f} pp)",
            va="center",
            fontsize=8,
            bbox=label_bbox,
            zorder=4,
        )

    fig.suptitle(
        "Diagnóstico de Error de Denominador (IL3.1): Por qué excluir vencidos en tránsito distorsiona el cumplimiento",
        fontsize=12,
        fontweight="bold",
    )
    fig.text(
        0.5,
        0.01,
        "Datos sintéticos Chilexpress 2025 (3 lotes, cortes UTC propios). Política B. Los desconocidos (700) se excluyen del denominador evaluable y se reportan aparte.",
        ha="center",
        fontsize=8,
        color="#4b5563",
    )
    plt.tight_layout(rect=[0, 0.03, 1, 0.94])
    plt.savefig(out_dir / "grafico_deficiente_vs_corregido.png", dpi=160)
    plt.close(fig)

    return {
        "global_incorrecto_pct": bad_pct_global,
        "global_incorrecto_num": bad_num_global,
        "global_incorrecto_den": bad_den_global,
        "global_corregido_pct": float(global_ok["cumplimiento_pct"]),
        "global_corregido_num": int(global_ok["cumplimientos"]),
        "global_corregido_den": int(global_ok["evaluados_cumplimiento"]),
        "sesgo_global_pp": float(bad_pct_global - global_ok["cumplimiento_pct"]),
        "backlog_vencido_omitido": int(global_ok["backlog_vencido_n"]),
    }


def generar_boceto_dashboard(out_dir: Path = FIGURES_DIR) -> None:
    """Genera un diagrama wireframe limpio del boceto de 5 vistas del tablero."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 7.5))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def box(x, y, w, h, title, desc, fc="#f8fafc", ec="#334155"):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6", facecolor=fc, edgecolor=ec, linewidth=1.4)
        ax.add_patch(rect)
        ax.text(x + 1.4, y + h - 1.8, title, fontsize=8.8, fontweight="bold", va="top", color="#0f172a")
        ax.text(x + 1.4, y + h - 5.2, desc, fontsize=7.5, va="top", color="#334155", linespacing=1.35)

    # Header & Filters
    box(2, 86, 96, 11, "ENCABEZADO, FILTROS Y ADVERTENCIAS DE COBERTURA",
        "Filtros: Período (2025-01..12) | Política (B por indicador vs A conservadora) | Tipo zona | Servicio | Zona(s) | Umbral muestra >=100\n"
        "Banner dinámico: Cortes UTC por lote (08-07-25, 08-08-25, 08-01-26) | Cobertura analítica (%) | Alerta SLA Oct (rural +12h)",
        fc="#e0f2fe", ec="#0284c7")

    # Row 1: 6 KPI Cards + 3 Quality Badges
    box(2, 71, 96, 13, "VISTA 1 — TARJETAS DE 6 KPI + ALERTAS DE CALIDAD EN EJECUTIVA",
        "K1 Cumplimiento (%) + banda inf/sup | K2 Costo entregado (CLP) | K3 Margen docente (%) | K4 Primer intento (%) | K5 Backlog vencido (n, %) | K6 Atraso P90 (h, solo entregados)\n"
        "Cada tarjeta muestra: Numerador / Denominador explícito, Cobertura (%) y estado 'Sin datos' si den=0. Mini-banda: Incompletitud | Duplicados | Latencia >48h.",
        fc="#f1f5f9", ec="#475569")

    # Row 2: Priorización de Zonas + Tendencia Mensual
    box(2, 39, 47, 29, "VISTA 2 — PRIORIZACIÓN TERRITORIAL (Cumplimiento vs Vencidos)",
        "• Gráfico de dispersión / barras ordenadas por Zona\n"
        "• Eje X: Volumen incumplido (envíos) | Eje Y: Cumplimiento (%)\n"
        "• Codificación preatentiva: color por ruralidad (rojo=rural, azul=urbana)\n"
        "• Destaca Top 2 (Zona 8 y Zona 4: 5+5 turnos piloto) y línea meta 90%",
        fc="#ffffff", ec="#1e293b")

    box(51, 39, 47, 29, "VISTA 3 — TENDENCIA MENSUAL Y CAMBIO SLA OCTUBRE",
        "• Serie temporal mensual (2025-01 a 2025-12) por servicio/ruralidad\n"
        "• Unidad: Cumplimiento (%) vs Meta docente mensual (pp)\n"
        "• Anotación vertical en 2025-10: ampliación SLA rural (+12h)\n"
        "• Separa evolución de madurez y mezcla de servicio",
        fc="#ffffff", ec="#1e293b")

    # Row 3: Atraso de Entregados + Calidad & Exportación
    box(2, 5, 47, 31, "VISTA 4 — DISTRIBUCIÓN DEL ATRASO DE ENTREGADOS (Sin pendientes)",
        "• Boxplot / Barras de Media, Mediana y P90 (horas) por servicio y tipo_zona\n"
        "• Declara explícitamente: excluye pendientes (backlog mostrado aparte)\n"
        "• Compara misma ruralidad y servicio para evitar sesgo de composición",
        fc="#ffffff", ec="#1e293b")

    box(51, 5, 47, 31, "VISTA 5 — CALIDAD (6 KRI), POLÍTICA A/B Y EXPORTACIÓN",
        "• Las 6 métricas de calidad con denominadores, etapa y anomalías aparte\n"
        "• Tabla comparativa Política A vs Política B y cambios de ranking\n"
        "• Botón 'Exportar CSV observado' sincronizado exactamente con filtros activos",
        fc="#fefce8", ec="#ca8a04")

    fig.suptitle("Boceto Funcional del Dashboard Chilexpress (Vistas 1 a 5 — Diseño Munzner & Gestalt)", fontsize=12, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.savefig(out_dir / "boceto_dashboard.png", dpi=150)
    plt.close(fig)


def generar_figuras_analiticas(
    df: pd.DataFrame,
    ranking_ab: pd.DataFrame,
    sla_mes: pd.DataFrame,
    calidad_df: pd.DataFrame,
    out_dir: Path = FIGURES_DIR,
) -> list[str]:
    """Genera las figuras analíticas para el notebook y la síntesis ejecutiva."""
    out_dir.mkdir(parents=True, exist_ok=True)
    generated = []

    # 1. Cumplimiento vs Volumen incumplido por zona (Priorización)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for tz, color, label in [("rural", "#dc2626", "Rural"), ("urbana", "#2563eb", "Urbana")]:
        sub = ranking_ab[ranking_ab["tipo_zona"] == tz]
        ax.scatter(
            sub["incumplimientos_B"],
            sub["cumplimiento_pct_B"],
            s=95,
            c=color,
            alpha=0.85,
            edgecolors="white",
            linewidth=0.8,
            label=label,
            zorder=3,
        )
    ax.axhline(90.0, color="#374151", linestyle="--", linewidth=1, label="Meta docente (90%)")

    ann_cfg = {
        "C-D07": {"xytext": (-10, -18), "ha": "center", "va": "top"},
        "C-D03": {"xytext": (-10, 12), "ha": "center", "va": "bottom"},
        "C-D11": {"xytext": (14, -14), "ha": "left", "va": "top"},
        "C-D23": {"xytext": (-14, -18), "ha": "right", "va": "top"},
        "C-D15": {"xytext": (12, 14), "ha": "left", "va": "bottom"},
        "C-D19": {"xytext": (-14, 14), "ha": "right", "va": "bottom"},
    }
    for r in ranking_ab.head(6).itertuples():
        cfg = ann_cfg.get(r.destino_id, {"xytext": (8, 8), "ha": "left", "va": "bottom"})
        tag = f"{r.zona} ({r.turnos_asignados_B} turnos)" if r.turnos_asignados_B > 0 else r.zona
        ax.annotate(
            tag,
            xy=(r.incumplimientos_B, r.cumplimiento_pct_B),
            xytext=cfg["xytext"],
            textcoords="offset points",
            ha=cfg["ha"],
            va=cfg["va"],
            fontsize=8.2,
            fontweight="bold" if r.turnos_asignados_B > 0 else "normal",
            arrowprops=dict(arrowstyle="-", color="#9ca3af", lw=0.8, shrinkA=0, shrinkB=4),
            zorder=4,
        )
    ax.set_xlim(900, 3580)
    ax.set_ylim(63.0, 91.5)
    ax.set_xlabel("Volumen de incumplimientos (envíos)")
    ax.set_ylabel("Cumplimiento observado (% sobre evaluados)")
    ax.set_title("Priorización Territorial (Política B): Zonas Rurales 8 y 4 lideran urgencia", fontsize=11)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower left")
    plt.tight_layout()
    plt.savefig(out_dir / "01_priorizacion_zonas.png", dpi=150)
    plt.close(fig)
    generated.append("01_priorizacion_zonas.png")

    # 2. Tendencia mensual por tipo_zona y servicio con hito SLA Octubre
    fig, ax = plt.subplots(figsize=(10.5, 5))
    styles = [
        ("rural", "estandar", "#dc2626", "-", "Rural - Estándar (SLA 96->108h)"),
        ("rural", "express", "#f97316", "--", "Rural - Express (SLA 48->60h)"),
        ("urbana", "estandar", "#1d4ed8", "-", "Urbana - Estándar (SLA 72h)"),
        ("urbana", "express", "#0ea5e9", "--", "Urbana - Express (SLA 24h)"),
    ]
    meses = sorted(sla_mes["mes"].unique())
    for tz, srv, col, ls, lbl in styles:
        sub = sla_mes[(sla_mes["tipo_zona"] == tz) & (sla_mes["servicio"] == srv)].sort_values("mes")
        ax.plot(sub["mes"], sub["cumplimiento_pct"], color=col, linestyle=ls, marker="o", markersize=4, linewidth=1.8, label=lbl)
    if "2025-10" in meses:
        idx_oct = meses.index("2025-10")
        ax.axvline(idx_oct, color="#111827", linestyle=":", linewidth=1.5)
        ax.text(idx_oct + 0.1, 61.5, "Oct 2025: SLA rural +12h", fontsize=8.5, fontweight="bold", color="#111827")
    ax.set_ylabel("Cumplimiento (% de evaluados)")
    ax.set_xlabel("Mes de despacho (2025, cortes UTC por lote)")
    ax.set_title("Evolución Mensual del Cumplimiento por Ruralidad y Servicio (Política B)")
    ax.set_xticks(range(len(meses)))
    ax.set_xticklabels(meses, rotation=45)
    ax.set_ylim(55, 96)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(fontsize=8.5, loc="lower left")
    plt.tight_layout()
    plt.savefig(out_dir / "02_tendencia_mensual_sla.png", dpi=150)
    plt.close(fig)
    generated.append("02_tendencia_mensual_sla.png")

    # 3. Atraso de entregados (Media, Mediana y P90) por servicio y tipo_zona (sin pendientes)
    valid_cat = df[df["zona"].notna()]
    est = calcular_kpis_agrupados(valid_cat, ["tipo_zona", "servicio"], politica="B")
    est["etiqueta"] = est["tipo_zona"] + " / " + est["servicio"]
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    x = np.arange(len(est))
    w = 0.25
    ax.bar(x - w, est["atraso_entregados_mediana_h"].fillna(0), width=w, label="Mediana (h)", color="#94a3b8")
    ax.bar(x, est["atraso_entregados_media_h"].fillna(0), width=w, label="Media (h)", color="#3b82f6")
    ax.bar(x + w, est["atraso_entregados_p90_h"].fillna(0), width=w, label="Percentil 90 (h)", color="#dc2626")
    for i, r in enumerate(est.itertuples()):
        med = r.atraso_entregados_mediana_h
        ax.text(i - w, med + 0.6, f"{med:.1f}h", ha="center", fontsize=8, color="#475569")
        ax.text(i, r.atraso_entregados_media_h + 0.6, f"{r.atraso_entregados_media_h:.1f}h", ha="center", fontsize=8)
        ax.text(i + w, r.atraso_entregados_p90_h + 0.6, f"{r.atraso_entregados_p90_h:.1f}h", ha="center", fontsize=8, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(est["etiqueta"], fontsize=9.5)
    ax.set_ylabel("Atraso en entregados válidos (horas)")
    ax.set_title("Atraso de Entregados Válidos (Excluye Pendientes): Cola P90 vs Media y Mediana")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend()
    plt.tight_layout()
    plt.savefig(out_dir / "03_atraso_entregados_cola.png", dpi=150)
    plt.close(fig)
    generated.append("03_atraso_entregados_cola.png")

    # 4. Perfil de las 6 métricas de calidad
    fig, ax = plt.subplots(figsize=(9.5, 4.5))
    cal_sorted = calidad_df.sort_values("valor_pct", ascending=True)
    bars = ax.barh(
        cal_sorted["metrica"],
        cal_sorted["valor_pct"],
        color=["#059669" if "Cobertura" in m else "#d97706" for m in cal_sorted["metrica"]],
        zorder=2,
    )
    for b, row in zip(bars, cal_sorted.itertuples()):
        lbl = f"{row.valor_pct:.2f}% ({row.numerador:,}/{row.denominador:,})"
        cy = b.get_y() + b.get_height() / 2
        if row.valor_pct >= 70.0:
            ax.text(row.valor_pct - 1.5, cy, lbl, va="center", ha="right", fontsize=8.5, color="white", fontweight="bold", zorder=3)
        else:
            ax.text(row.valor_pct + 1.2, cy, lbl, va="center", ha="left", fontsize=8.5, color="#111827", zorder=3)
    ax.set_xlim(0, 105)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("Porcentaje (%)")
    ax.set_title("Resumen de las 6 Métricas de Calidad Operacional (Post-deduplicación / Ingesta)")
    ax.grid(axis="x", linestyle="--", alpha=0.35, zorder=0)
    plt.tight_layout()
    plt.savefig(out_dir / "04_calidad_metricas.png", dpi=150)
    plt.close(fig)
    generated.append("04_calidad_metricas.png")

    return generated


if __name__ == "__main__":
    df_prep = pd.read_parquet(PREPARED_DIR / "envios_preparados.parquet")
    ranking_ab_df = pd.read_csv(EVIDENCE_DIR / "ranking_A_vs_B.csv")
    sla_mes_df = pd.read_csv(EVIDENCE_DIR / "cambio_sla_mensual.csv")
    calidad_df_in = pd.read_csv(EVIDENCE_DIR / "calidad_6_metricas.csv")
    generar_grafico_deficiente_vs_corregido(df_prep, FIGURES_DIR)
    generar_boceto_dashboard(FIGURES_DIR)
    generar_figuras_analiticas(df_prep, ranking_ab_df, sla_mes_df, calidad_df_in, FIGURES_DIR)
    print("Gráficos regenerados en:", FIGURES_DIR)
