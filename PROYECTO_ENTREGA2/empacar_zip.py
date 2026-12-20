"""Empaqueta PROYECTO_ENTREGA2 en Integrada_Chilexpress_EquipoXX.zip excluyendo .venv y cachés."""
from __future__ import annotations

import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
EXCLUDE_PARTS = {".venv", "__pycache__", ".pytest_cache", ".ipynb_checkpoints"}


def empacar(equipo: str = "EquipoXX") -> Path:
    out_zip = ROOT.parent / f"Integrada_Chilexpress_{equipo}.zip"
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(ROOT)
            if any(part in EXCLUDE_PARTS for part in rel.parts):
                continue
            if path.name.endswith(".zip"):
                continue
            zf.write(path, arcname=str(rel))
    print(f"ZIP generado: {out_zip} ({out_zip.stat().st_size / (1024*1024):.2f} MB)")
    return out_zip


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--equipo", default="EquipoXX", help="Identificador de equipo para el nombre del ZIP")
    args = parser.parse_args()
    empacar(args.equipo)
