"""Configuración central, rutas y constantes del caso Chilexpress (Entrega Integrada)."""
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "datos"
OUT_DIR = ROOT_DIR / "resultados"
PREPARED_DIR = OUT_DIR / "tablas_preparadas"
EVIDENCE_DIR = OUT_DIR / "evidencias"
FIGURES_DIR = OUT_DIR / "figuras"

LOTES_CORTE = {
    "base": "2025-07-08T00:00:00Z",
    "actualizacion": "2025-08-08T00:00:00Z",
    "ampliacion": "2026-01-08T00:00:00Z",
}

LOTE_MESES = {
    "base": (1, 6),
    "actualizacion": (7, 7),
    "ampliacion": (8, 12),
}

CAMPOS_CRITICOS = [
    "envio_id",
    "fecha",
    "destino_id",
    "servicio",
    "estado",
    "compromiso",
    "peso_kg",
    "costo_operacion_clp",
    "tarifa_clp",
]

SERVICIOS_VALIDOS = ("estandar", "express")
ESTADOS_VALIDOS = ("entregado", "en_transito", "cancelado")
UMBRAL_LATENCIA_H = 48.0
MIN_SEGMENTO_EVALUADOS = 100
TURNOS_ADICIONALES = 10
PESOS_SCORE = {
    "volumen": 0.45,
    "tasa": 0.30,
    "costo_inverso": 0.15,
    "ruralidad": 0.10,
}

REFERENCIA_EQUIPO = "Equipo Chilexpress (Jean Dupraz, Matías Sandoval, Benjamín Vásquez)"
