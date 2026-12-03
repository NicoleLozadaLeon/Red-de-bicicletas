"""P10 - Ingesta en micro-lotes del feed GBFS en tiempo real de Capital Bikeshare.

Fuente streaming del proyecto: estado de estaciones (`station_status`) y posición GPS de las bicis libres
(`free_bike_status`, bicis eléctricas estacionadas fuera de estación). Cada consulta:
  1. guarda el JSON crudo en la zona de aterrizaje (datos/landing/gbfs/AAAAMMDD/...),
  2. agrega un micro-lote a bronze.gbfs_estado_estaciones y bronze.gbfs_bicis_libres (Delta, append).

Es liviano a propósito: respeta el `ttl` del feed (60 s) y por defecto corre 5 ciclos.
Uso:  python p10_streaming_gbfs.py --ciclos 5 --intervalo 60
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests
from deltalake import write_deltalake

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bicis.config import CFG, ruta, tabla  # noqa: E402

CABECERAS = {"User-Agent": "proyecto-academico-movilidad/1.0"}


def urls_feeds() -> dict[str, str]:
    feeds = requests.get(CFG["fuente"]["gbfs"], timeout=30, headers=CABECERAS).json()["data"]["en"]["feeds"]
    return {f["name"]: f["url"] for f in feeds}


def un_ciclo(urls: dict[str, str]) -> dict:
    ahora = dt.datetime.now(dt.timezone.utc)
    lote = ahora.strftime("%Y%m%dT%H%M%S")
    landing = ruta("landing_streaming") / ahora.strftime("%Y%m%d")
    landing.mkdir(parents=True, exist_ok=True)
    out = {"lote": lote}
    for feed in ["station_status", "free_bike_status"]:
        t0 = time.time()
        r = requests.get(urls[feed], timeout=30, headers=CABECERAS)
        r.raise_for_status()
        (landing / f"{feed}_{lote}.json").write_text(r.text, encoding="utf-8")
        js = r.json()
        meta = {"_lote": lote, "_ingesta_utc": ahora.isoformat(timespec="seconds"),
                "_last_updated_feed": int(js.get("last_updated", 0)), "_ttl": int(js.get("ttl", 0))}
        if feed == "station_status":
            df = pd.DataFrame(js["data"]["stations"])
            cols = ["station_id", "num_bikes_available", "num_ebikes_available", "num_bikes_disabled",
                    "num_docks_available", "num_docks_disabled", "is_installed", "is_renting", "is_returning", "last_reported"]
            df = df[[c for c in cols if c in df.columns]].assign(**meta)
            write_deltalake(tabla("bronze", "gbfs_estado_estaciones"), df, mode="append")
        else:
            df = pd.DataFrame(js["data"]["bikes"])
            cols = ["bike_id", "lat", "lon", "is_reserved", "is_disabled", "vehicle_type_id", "current_range_meters"]
            df = df[[c for c in cols if c in df.columns]].assign(**meta)
            write_deltalake(tabla("bronze", "gbfs_bicis_libres"), df, mode="append")
        out[f"filas_{feed}"] = len(df)
        out[f"latencia_s_{feed}"] = round(time.time() - t0, 2)
        out[f"antiguedad_feed_s_{feed}"] = int(ahora.timestamp()) - meta["_last_updated_feed"]
    return out


def main(ciclos: int = 5, intervalo: int = 60) -> pd.DataFrame:
    urls = urls_feeds()
    registro = []
    for i in range(ciclos):
        t0 = time.time()
        try:
            registro.append(un_ciclo(urls))
            print(f"ciclo {i + 1}/{ciclos}: {registro[-1]}")
        except Exception as e:  # una falla de red no detiene la ingesta: se registra y se reintenta
            registro.append({"lote": dt.datetime.now().isoformat(timespec="seconds"), "error": str(e)[:200]})
            print(f"ciclo {i + 1}: ERROR {e}")
        if (i + 1) % 30 == 0:  # mantenimiento: OPTIMIZE cada 30 micro-lotes (archivos pequeños)
            try:
                from bicis.lakehouse import compactar
                for t in ["gbfs_estado_estaciones", "gbfs_bicis_libres"]:
                    compactar("bronze", t, 64)
                print(f"ciclo {i + 1}: OPTIMIZE aplicado")
            except Exception as e:
                print(f"ciclo {i + 1}: OPTIMIZE falló ({e})")
        if i < ciclos - 1:
            time.sleep(max(0, intervalo - (time.time() - t0)))
    reg = pd.DataFrame(registro)
    archivo = ruta("registros") / "streaming_gbfs_ciclos.csv"
    reg.to_csv(archivo, mode="a", header=not archivo.exists(), index=False)
    return reg


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ciclos", type=int, default=5)
    ap.add_argument("--intervalo", type=int, default=60)
    a = ap.parse_args()
    main(a.ciclos, a.intervalo)
