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
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 6.0), sharey=True)
    y = np.arange(len(top))
    x_max = 132
    label_bbox = dict(boxstyle="square,pad=0.14", facecolor="white", edgecolor="none", alpha=1.0)

    # Panel izquierdo: enfoque incorrecto (solo entregados)
    ax1.barh(y, top["cumplimiento_bad_pct"], color="#d97706", alpha=0.88, zorder=2)
    ax1.axvline(90.0, color="#64748b", linestyle="--", linewidth=1.1, alpha=0.7, zorder=1)
    ax1.set_yticks(y)
    ax1.set_yticklabels([f"{r.zona} ({r.tipo_zona})" for r in top.itertuples()], fontsize=9)
    ax1.set_xlim(0, x_max)
    ax1.set_ylim(-0.6, len(top) + 0.15)
    ax1.set_xticks([0, 20, 40, 60, 80, 100])
    ax1.set_xlabel("Cumplimiento aparente (%)")
    ax1.set_title(
        "INCORRECTO (fines docentes): solo envíos entregados\n"
        f"Global: {bad_pct_global:.2f}% ({bad_num_global:,} / {bad_den_global:,}) | Omite {global_ok['backlog_vencido_n']:,} vencidos en tránsito",
        fontsize=9.6,
        color="#991b1b",
        fontweight="bold",
        pad=10,
    )
    ax1.grid(axis="x", linestyle="--", alpha=0.3, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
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

    # Panel derecho: cálculo corregido sobre cohorte elegible
    colors_ok = ["#b91c1c" if t == "rural" else "#1d4ed8" for t in top["tipo_zona"]]
    ax2.barh(y, top["cumplimiento_pct"], color=colors_ok, alpha=0.9, zorder=2)
    ax2.axvline(90.0, color="#111827", linestyle="--", linewidth=1.2, label="Meta mensual (90%)", zorder=1)
    ax2.set_xlim(0, x_max)
    ax2.set_xticks([0, 20, 40, 60, 80, 100])
    ax2.set_xlabel("Cumplimiento sobre cohorte elegible (%)")
    ax2.set_title(
        "CORREGIDO (Política B): entregados + vencidos en tránsito\n"
        f"Global: {global_ok['cumplimiento_pct']:.2f}% ({global_ok['cumplimientos']:,} / {global_ok['evaluados_cumplimiento']:,}) | Sesgo corregido: +{bad_pct_global - global_ok['cumplimiento_pct']:.2f} pp",
        fontsize=9.6,
        color="#065f46",
        fontweight="bold",
        pad=10,
    )
    ax2.grid(axis="x", linestyle="--", alpha=0.3, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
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
        "Efecto de excluir envíos vencidos en tránsito sobre el cumplimiento por zona",
        fontsize=11.8,
        fontweight="bold",
    )
    fig.text(
        0.5,
        0.012,
        "Base Chilexpress 2025 (3 lotes, cortes UTC propios). Política B. Los 700 entregados sin fecha válida se reportan aparte.",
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
    """Genera un wireframe de baja fidelidad con la arquitectura de 5 vistas del tablero."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13.5, 7.8))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def panel(x, y, w, h, fc="#ffffff", ec="#94a3b8", lw=1.2, ls="-"):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.35",
            facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls,
        )
        ax.add_patch(rect)

    # Sidebar izquierda (filtros)
    panel(1.5, 3.0, 19.0, 91.0, fc="#f8fafc", ec="#475569", lw=1.3)
    ax.text(3.0, 91.5, "PANEL DE FILTROS", fontsize=8.8, fontweight="bold", color="#0f172a")
    filtros_ui = [
        ("Vista rapida", "[Selector predefinido]"),
        ("Politica limpieza", "(o) B  ( ) A"),
        ("Periodo (mes)", "[2025-01 .. 2025-12]"),
        ("Tipo de zona", "[rural, urbana]"),
        ("Servicio", "[estandar, express]"),
        ("Zonas / Lotes", "[24 zonas | 3 lotes]"),
        ("Min. evaluados", "[slider: n >= 100]"),
    ]
    fy = 85.0
    for lbl, ctrl in filtros_ui:
        ax.text(3.0, fy, lbl, fontsize=7.6, fontweight="bold", color="#334155")
        panel(3.0, fy - 4.8, 16.0, 3.6, fc="#ffffff", ec="#cbd5e1", lw=0.9)
        ax.text(3.8, fy - 3.0, ctrl, fontsize=7.1, color="#64748b", va="center")
        fy -= 10.6
    ax.text(3.0, 8.5, "Cortes UTC por lote:\n08-07-25 | 08-08-25 | 08-01-26", fontsize=6.9, color="#475569")

    # Encabezado y cinta de cobertura / alertas de calidad
    panel(22.5, 84.5, 76.0, 9.5, fc="#f1f5f9", ec="#475569", lw=1.2)
    ax.text(24.0, 91.8, "CHILEXPRESS | CUMPLIMIENTO, TURNOS Y CALIDAD OPERACIONAL", fontsize=9.5, fontweight="bold", color="#0f172a")
    ax.text(24.0, 88.8, "Objetivo: distribuir 10 turnos semanales entre 2 zonas | Unidad/Corte visibles", fontsize=7.5, color="#475569")
    badge_x = 24.0
    for b_txt, b_col in [
        ("Cobertura K1: 99.7% [OK]", "#dcfce7"),
        ("Incompletitud M1: 0.19% [OK]", "#dcfce7"),
        ("Duplicados M2: 0.29% [Alerta]", "#fef3c7"),
        ("Latencia >48h M5: 15.5% [Alerta]", "#fee2e2"),
    ]:
        panel(badge_x, 85.3, 17.5, 2.5, fc=b_col, ec="#94a3b8", lw=0.7)
        ax.text(badge_x + 8.75, 86.55, b_txt, fontsize=6.4, ha="center", va="center", color="#1e293b", fontweight="bold")
        badge_x += 18.6

    # Vista 1: Tarjetas KPI (2 filas de 3)
    panel(22.5, 65.5, 76.0, 17.2, fc="#ffffff", ec="#334155", lw=1.2)
    ax.text(24.0, 80.5, "VISTA 1: RESUMEN EJECUTIVO DE 6 KPI (numerador, denominador y banda de desconocidos)", fontsize=8.3, fontweight="bold", color="#0f172a")
    kpi_cards = [
        ("K1 Cumplimiento (%)", "82.8% | num/den"),
        ("K2 Costo entregado (CLP)", "4,667 | n=229k"),
        ("K3 Margen docente (%)", "34.9% | n=234k"),
        ("K4 Primer intento (%)", "76.4% | sin pend."),
        ("K5 Backlog vencido (n, %)", "4,564 | 1.96%"),
        ("K6 Atraso P90 (horas)", "34.7 h | entregados"),
    ]
    for idx, (ktit, ksub) in enumerate(kpi_cards):
        col_i = idx % 3
        row_i = idx // 3
        kx = 24.0 + col_i * 24.8
        ky = 73.2 if row_i == 0 else 66.8
        panel(kx, ky, 23.2, 5.4, fc="#f8fafc", ec="#cbd5e1", lw=0.9)
        ax.text(kx + 1.0, ky + 3.8, ktit, fontsize=7.2, fontweight="bold", color="#1e293b")
        ax.text(kx + 1.0, ky + 1.5, ksub, fontsize=6.8, color="#64748b")

    # Vista 2: Scatter Priorizacion
    panel(22.5, 34.5, 37.2, 29.0, fc="#ffffff", ec="#334155", lw=1.2)
    ax.text(24.0, 61.3, "VISTA 2: PRIORIZACION POR ZONA", fontsize=8.2, fontweight="bold", color="#0f172a")
    ax.text(24.0, 59.0, "Eje X: Incumplimientos | Eje Y: Cumpl. (%) | Color: Rural/Urbano", fontsize=6.8, color="#64748b")
    # Mini ejes wireframe
    ax.plot([26.5, 26.5, 57.0], [56.5, 37.5, 37.5], color="#64748b", lw=1.0)
    ax.plot([26.5, 57.0], [53.5, 53.5], color="#94a3b8", lw=0.9, ls="--")
    ax.text(49.5, 54.1, "Meta 90%", fontsize=6.5, color="#475569")
    ax.scatter([31, 33, 35, 38, 40], [52, 51, 50, 48, 47], s=25, c="#2563eb", alpha=0.8)
    ax.scatter([46, 48, 52, 54], [43, 42, 39.5, 39], s=32, c="#dc2626", alpha=0.9)
    ax.text(50.5, 41.2, "Zonas 8 y 4\n(5+5 turnos)", fontsize=6.6, color="#991b1b", fontweight="bold")

    # Vista 3: Tendencia mensual y SLA
    panel(61.3, 34.5, 37.2, 29.0, fc="#ffffff", ec="#334155", lw=1.2)
    ax.text(62.8, 61.3, "VISTA 3: TENDENCIA MENSUAL Y SLA", fontsize=8.2, fontweight="bold", color="#0f172a")
    ax.text(62.8, 59.0, "Cumplimiento (%) 2025-01..12 por estrato y brecha meta (pp)", fontsize=6.8, color="#64748b")
    ax.plot([65.0, 65.0, 96.0], [56.5, 37.5, 37.5], color="#64748b", lw=1.0)
    xs = np.linspace(66.0, 95.0, 12)
    ax.plot(xs, [52, 52.2, 52.5, 51.8, 50.1, 50.2, 50.4, 48.9, 49.3, 49.1, 48.7, 49.0], color="#2563eb", lw=1.4, label="Urbana")
    ax.plot(xs, [46, 45.5, 46.2, 46.5, 44.3, 44.4, 44.1, 41.2, 41.5, 41.3, 41.4, 41.5], color="#dc2626", lw=1.4, label="Rural")
    ax.axvline(xs[9], ymin=0.38, ymax=0.56, color="#0f172a", ls=":", lw=1.1)
    ax.text(xs[9] - 1.5, 54.5, "Oct: SLA +12h", fontsize=6.5, fontweight="bold", color="#0f172a")

    # Vista 4: Atraso entregados vs backlog
    panel(22.5, 3.0, 37.2, 29.5, fc="#ffffff", ec="#334155", lw=1.2)
    ax.text(24.0, 30.3, "VISTA 4: ATRASO ENTREGADOS VS. BACKLOG", fontsize=8.2, fontweight="bold", color="#0f172a")
    ax.text(24.0, 28.0, "Mediana, Media y P90 (h) solo en entregados; backlog separado", fontsize=6.8, color="#64748b")
    ax.plot([26.5, 26.5, 57.0], [25.5, 6.5, 6.5], color="#64748b", lw=1.0)
    bx = np.array([31, 39, 47, 54])
    ax.bar(bx - 1.2, [0.5, 0.5, 0.5, 0.5], width=1.1, bottom=6.5, color="#94a3b8")
    ax.bar(bx, [5.5, 3.2, 1.8, 0.9], width=1.1, bottom=6.5, color="#3b82f6")
    ax.bar(bx + 1.2, [16.5, 9.5, 4.2, 1.8], width=1.1, bottom=6.5, color="#dc2626")
    for x_pos, lbl in zip(bx, ["Rural/Est", "Rural/Exp", "Urb/Est", "Urb/Exp"]):
        ax.text(x_pos, 4.3, lbl, fontsize=6.6, color="#475569", ha="center")

    # Vista 5: Calidad A/B y Exportacion
    panel(61.3, 3.0, 37.2, 29.5, fc="#fffbeb", ec="#b45309", lw=1.2)
    ax.text(62.8, 30.3, "VISTA 5: CALIDAD (6 KRI), POLITICA A/B Y EXPORTACION", fontsize=8.2, fontweight="bold", color="#0f172a")
    ax.text(62.8, 28.0, "Diferencia cero vs. Sin datos vs. Alerta | Tabla A vs B | Descarga CSV", fontsize=6.8, color="#64748b")
    # Wireframe tabla
    for ry in [23.0, 19.5, 16.0, 12.5]:
        panel(63.0, ry, 33.8, 2.7, fc="#ffffff", ec="#cbd5e1", lw=0.7)
    ax.text(64.0, 24.3, "M1..M6 (etapa, num/den, estado)  |  Comparacion A vs B", fontsize=6.7, color="#334155", va="center")
    ax.text(64.0, 20.8, "K1: Pol A = 82.96%  |  Pol B = 82.79% (-0.17 pp)", fontsize=6.7, color="#334155", va="center")
    ax.text(64.0, 17.3, "K5: Pol A = 4,451   |  Pol B = 4,564 (+113 envios)", fontsize=6.7, color="#334155", va="center")
    ax.text(64.0, 13.8, "Filtro vacio -> mensaje explicito 'Sin datos' (sin 0%)", fontsize=6.7, color="#991b1b", va="center")
    panel(63.0, 5.2, 16.0, 4.4, fc="#1e293b", ec="#0f172a", lw=0.9)
    ax.text(71.0, 7.4, "Exportar Resumen CSV", fontsize=6.9, color="#ffffff", ha="center", va="center", fontweight="bold")
    panel(80.8, 5.2, 16.0, 4.4, fc="#1e293b", ec="#0f172a", lw=0.9)
    ax.text(88.8, 7.4, "Exportar Zonas CSV", fontsize=6.9, color="#ffffff", ha="center", va="center", fontweight="bold")

    fig.suptitle("Boceto de Diseno del Tablero (5 Vistas Integradas y Filtros Sincronizados)", fontsize=12, fontweight="bold", y=0.98)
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
    ax.set_ylabel("Cumplimiento sobre evaluados (%)")
    ax.set_title("Cumplimiento vs. envíos incumplidos por zona (Política B)", fontsize=11, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower left", frameon=True)
    plt.tight_layout()
    plt.savefig(out_dir / "01_priorizacion_zonas.png", dpi=150)
    plt.close(fig)
    generated.append("01_priorizacion_zonas.png")

    # 2. Tendencia mensual por tipo_zona y servicio con hito SLA Octubre
    fig, ax = plt.subplots(figsize=(10.5, 5))
    styles = [
        ("rural", "estandar", "#dc2626", "-", "Rural - Estándar (SLA 96 -> 108h)"),
        ("rural", "express", "#f97316", "--", "Rural - Express (SLA 48 -> 60h)"),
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
    ax.set_title("Evolución mensual del cumplimiento por tipo de zona y servicio", fontsize=11, fontweight="bold")
    ax.set_xticks(range(len(meses)))
    ax.set_xticklabels(meses, rotation=45)
    ax.set_ylim(55, 96)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(fontsize=8.5, loc="lower left", frameon=True)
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
    ax.set_title("Atraso de entregados válidos (sin pendientes): mediana, media y P90", fontsize=11, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=True)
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
    ax.set_title("Métricas de calidad de datos e integridad de cruces", fontsize=11, fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.3, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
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
