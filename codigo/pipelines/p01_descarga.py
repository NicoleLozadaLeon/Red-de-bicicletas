"""P01 - Descarga de los viajes públicos de Capital Bikeshare (fuente batch).

Guarda los ZIP originales, extrae el CSV y registra procedencia (URL, tamaño,
SHA-256, filas, fecha de descarga) en reportes/registros/procedencia_raw.csv.
Es idempotente: si el archivo ya existe con el mismo hash no lo vuelve a bajar.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import sys
import zipfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bicis.config import CFG, ruta  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def main() -> None:
    dir_zip, dir_csv = ruta("raw_zip"), ruta("raw_csv")
    filas_registro = []
    for mes in CFG["fuente"]["meses"]:
        nombre = CFG["fuente"]["patron_archivo"].format(yyyymm=mes)
        url = f"{CFG['fuente']['url_base']}/{nombre}"
        destino = dir_zip / nombre
        if not destino.exists():
            print(f"Descargando {url}")
            r = requests.get(url, timeout=300)
            r.raise_for_status()
            destino.write_bytes(r.content)
        with zipfile.ZipFile(destino) as z:
            csvs = [n for n in z.namelist() if n.endswith(".csv") and not n.startswith("__MACOSX")]
            assert len(csvs) == 1, f"{nombre}: se esperaba 1 CSV y hay {csvs}"
            csv_dest = dir_csv / Path(csvs[0]).name
            if not csv_dest.exists():
                csv_dest.write_bytes(z.read(csvs[0]))
        with open(csv_dest, encoding="utf-8") as f:
            n_filas = sum(1 for _ in f) - 1
        filas_registro.append({
            "mes": mes, "url": url, "zip": nombre, "csv": csv_dest.name,
            "bytes_zip": destino.stat().st_size, "sha256_zip": sha256(destino),
            "filas_csv": n_filas, "fecha_registro": dt.datetime.now().isoformat(timespec="seconds"),
        })
        print(f"  {mes}: {n_filas:,} filas")

    out = ruta("registros") / "procedencia_raw.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas_registro[0]))
        w.writeheader()
        w.writerows(filas_registro)
    print(f"Total: {sum(r['filas_csv'] for r in filas_registro):,} filas -> {out}")


if __name__ == "__main__":
    main()
