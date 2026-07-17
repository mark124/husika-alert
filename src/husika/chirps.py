"""Pull REAL CHIRPS rainfall (ICPAC's preferred dataset) and derive drought signals.

Source: ClimateSERV (SERVIR / servirglobal.net) — a public, no-auth JSON service that
returns a spatial-average CHIRPS daily time series for a polygon. No raster downloads.

We aggregate the real daily series to dekads + months, compute the 1991-2020 climatology,
and a proper gamma-fit SPI-3, then cache the result into the district file. The live app
then runs on real-but-cached data — which is exactly the offline-first posture ICPAC says
last-mile early warning needs (their systems fail on "low internet connectivity").

CLI:  python -m husika.chirps KE-TUR 2022-12-31     (updates data/districts/turkana.json)
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from scipy.stats import gamma, norm

from . import DATA_DIR

BASE = "https://climateserv.servirglobal.net/api/"
CHIRPS = 0          # ClimateSERV datatype id for CHIRPS rainfall
AVERAGE = 5         # operationtype: spatial average over the polygon
DAILY = 0           # intervaltype
CLIM = (1991, 2020) # WMO 30-year normal period


# --------------------------------------------------------------------------
# ClimateSERV access
# --------------------------------------------------------------------------
def _get(endpoint: str, **params) -> object:
    url = BASE + endpoint + "/?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.loads(r.read().decode())


def box(lat: float, lon: float, half: float = 0.1) -> dict:
    return {"type": "Polygon", "coordinates": [[
        [lon - half, lat - half], [lon + half, lat - half],
        [lon + half, lat + half], [lon - half, lat + half], [lon - half, lat - half],
    ]]}


def _chunk_series(geom: dict, start: dt.date, end: dt.date) -> list[tuple[dt.date, float]]:
    sub = _get("submitDataRequest", datatype=CHIRPS,
               begintime=start.strftime("%m/%d/%Y"), endtime=end.strftime("%m/%d/%Y"),
               intervaltype=DAILY, operationtype=AVERAGE,
               geometry=json.dumps(geom), callback="")
    jid = sub[0] if isinstance(sub, list) else str(sub).strip('"')
    for _ in range(120):
        pr = _get("getDataRequestProgress", id=jid)
        pct = pr[0] if isinstance(pr, list) and pr else pr
        if isinstance(pct, (int, float)) and pct >= 100:
            break
        time.sleep(2)
    data = _get("getDataFromRequest", id=jid)
    rows = data.get("data", data) if isinstance(data, dict) else data
    out = []
    for x in rows:
        v = x.get("value")
        if isinstance(v, dict):
            v = v.get("avg")
        d = dt.date(x["year"], x["month"], x["day"])
        out.append((d, float(v) if isinstance(v, (int, float)) and v >= 0 else None))
    return out


def series(lat: float, lon: float, start: dt.date, end: dt.date,
           chunk_years: int = 6) -> list[tuple[dt.date, float]]:
    """Full daily CHIRPS series for a point, pulled in multi-year chunks."""
    geom = box(lat, lon)
    out: list = []
    y = start.year
    while y <= end.year:
        cs = dt.date(max(y, start.year), 1, 1) if y != start.year else start
        ce = min(dt.date(y + chunk_years - 1, 12, 31), end)
        print(f"  CHIRPS {cs} .. {ce} ...", flush=True)
        out.extend(_chunk_series(geom, cs, ce))
        y += chunk_years
    return sorted(out, key=lambda t: t[0])


# --------------------------------------------------------------------------
# aggregation + SPI
# --------------------------------------------------------------------------
def _dekad(day: int) -> int:
    return 1 if day <= 10 else 2 if day <= 20 else 3


def dekad_totals(s: list[tuple[dt.date, float]]) -> dict[tuple[int, int, int], float]:
    acc: dict[tuple[int, int, int], list[float]] = {}
    for d, v in s:
        if v is None:
            continue
        acc.setdefault((d.year, d.month, _dekad(d.day)), []).append(v)
    return {k: round(sum(vs), 2) for k, vs in acc.items()}


def month_totals(s: list[tuple[dt.date, float]]) -> dict[tuple[int, int], float]:
    acc: dict[tuple[int, int], list[float]] = {}
    for d, v in s:
        if v is None:
            continue
        acc.setdefault((d.year, d.month), []).append(v)
    return {k: sum(vs) for k, vs in acc.items()}


def spi(months: dict[tuple[int, int], float], year: int, month: int,
        scale: int = 3, clim=CLIM) -> float | None:
    """SPI over a `scale`-month accumulation (gamma-fit). scale=3/6/12 = SPI-3/6/12."""
    def acc(y: int, m: int) -> float | None:
        tot = 0.0
        for k in range(scale):
            mm, yy = m - k, y
            while mm <= 0:
                mm += 12
                yy -= 1
            if (yy, mm) not in months:
                return None
            tot += months[(yy, mm)]
        return tot

    hist = [h for h in (acc(y, month) for y in range(clim[0], clim[1] + 1)) if h is not None]
    cur = acc(year, month)
    if cur is None or len(hist) < 10:
        return None
    q0 = sum(1 for h in hist if h <= 0) / len(hist)
    pos = [h for h in hist if h > 0]
    a, _loc, sc = gamma.fit(pos, floc=0)
    cdf = q0 if cur <= 0 else q0 + (1 - q0) * float(gamma.cdf(cur, a, loc=0, scale=sc))
    return round(float(norm.ppf(min(max(cdf, 1e-6), 1 - 1e-6))), 2)


def spi3(months, year, month, clim=CLIM):
    return spi(months, year, month, 3, clim)


# --------------------------------------------------------------------------
# build the district observation block
# --------------------------------------------------------------------------
_MON = ["", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]


def _season_label(end: dt.date) -> str:
    """East African rainfall seasons, derived from the real data period."""
    m, y = end.month, end.year
    if m in (10, 11, 12):
        return f"OND {y} (short rains)"
    if m in (3, 4, 5):
        return f"MAM {y} (long rains)"
    if m in (6, 7, 8, 9):
        return f"JJAS {y} (dry season)"
    return f"JF {y}"


def build_observation(lat: float, lon: float, end: dt.date, n_dekads: int = 10) -> dict:
    start = dt.date(CLIM[0], 1, 1)
    s = series(lat, lon, start, end)
    dk = dekad_totals(s)
    mo = month_totals(s)

    # climatological mean per (month, dekad) over the normal period
    clim_by_md: dict[tuple[int, int], list[float]] = {}
    for (y, m, d), v in dk.items():
        if CLIM[0] <= y <= CLIM[1]:
            clim_by_md.setdefault((m, d), []).append(v)
    clim_mean = {k: sum(vs) / len(vs) for k, vs in clim_by_md.items()}

    # the last n_dekads up to `end`
    recent_keys = sorted(k for k in dk if dt.date(k[0], k[1], min(k[2] * 10, 28)) <= end)[-n_dekads:]
    labels, rain, climo = [], [], []
    for (y, m, d) in recent_keys:
        labels.append(f"{y}-{_MON[m]}-D{d}")
        rain.append(round(dk[(y, m, d)], 1))
        climo.append(round(clim_mean.get((m, d), 0.0), 1))

    return {
        "observed": {
            "variable": "rainfall_mm", "cadence": "dekadal",
            "source": "CHIRPS v2.0 (real) via ClimateSERV / SERVIR - servirglobal.net",
            "note": f"Spatial-average CHIRPS over a 0.2deg box at ({lat},{lon}); "
                    f"climatology = {CLIM[0]}-{CLIM[1]} mean per dekad.",
            "dekads": labels, "rainfall_mm": rain, "climatology_mm": climo,
        },
        "spi3": spi(mo, end.year, end.month, 3),
        "spi6": spi(mo, end.year, end.month, 6),
        "spi12": spi(mo, end.year, end.month, 12),
        "period_end": end.isoformat(),
    }


def scan(district_id: str, start_ym: str, end_ym: str) -> None:
    """Print real SPI-3/6/12 month-by-month so we can anchor the demo on a genuine drought."""
    d = json.loads(_district_path(district_id).read_text(encoding="utf-8"))
    c = d["centroid"]
    ey, em = (int(x) for x in end_ym.split("-"))
    s = series(c["lat"], c["lon"], dt.date(CLIM[0], 1, 1), dt.date(ey, em, 28))
    mo = month_totals(s)
    sy, sm = (int(x) for x in start_ym.split("-"))
    print(f"\nReal CHIRPS SPI for {district_id} ({c['lat']},{c['lon']}):")
    print(f"{'month':>9} {'SPI-3':>7} {'SPI-6':>7} {'SPI-12':>7}")
    y, m = sy, sm
    while (y, m) <= (ey, em):
        row = [spi(mo, y, m, sc) for sc in (3, 6, 12)]
        print(f"{y}-{m:02d}   " + " ".join(f"{(v if v is not None else 0):7.2f}" for v in row))
        m += 1
        if m > 12:
            m, y = 1, y + 1


def _district_path(district_id: str) -> Path:
    direct = DATA_DIR / "districts" / f"{district_id.split('-')[-1].lower()}.json"
    if direct.exists():
        return direct
    for p in (DATA_DIR / "districts").glob("*.json"):
        if json.loads(p.read_text(encoding="utf-8")).get("district_id") == district_id:
            return p
    raise FileNotFoundError(f"No district file for {district_id}")


def ingest(district_id: str, end: dt.date) -> None:
    path = _district_path(district_id)
    d = json.loads(path.read_text(encoding="utf-8"))
    c = d["centroid"]
    obs = build_observation(c["lat"], c["lon"], end)
    d["observed"] = obs["observed"]
    fc = d.setdefault("forecast", {})
    fc["spi3"], fc["spi6"], fc["spi12"] = obs["spi3"], obs["spi6"], obs["spi12"]
    fc["season"] = _season_label(end)     # always derived from the real data period
    fc["source"] = "SPI computed from real CHIRPS (ClimateSERV / SERVIR)"
    # Nothing here may be hand-written: drop any field we cannot derive from the data.
    for k in ("prob_below_normal", "prob_normal", "prob_above_normal", "issued", "outlook"):
        fc.pop(k, None)
    d.pop("hazard_watch", None)           # was illustrative; we do not fabricate watch flags
    d["chirps"] = {
        "retrieved": dt.date.today().isoformat(),
        "dataset": "CHIRPS v2.0", "provider": "ClimateSERV (SERVIR)",
        "spi3": obs["spi3"], "spi6": obs["spi6"], "spi12": obs["spi12"],
        "period_end": obs["period_end"], "real_data": True,
    }
    path.write_text(json.dumps(d, indent=2), encoding="utf-8")
    r, cl = obs["observed"]["rainfall_mm"], obs["observed"]["climatology_mm"]
    tot, ntot = sum(r[-9:]), sum(cl[-9:]) or 1e-9
    print(f"\nOK {district_id}: real CHIRPS written.")
    print(f"  last 9 dekads: {tot:.0f} mm vs normal {ntot:.0f} mm ({100*(tot-ntot)/ntot:+.0f}%)")
    print(f"  SPI-3={obs['spi3']}  SPI-6={obs['spi6']}  SPI-12={obs['spi12']}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "scan":
        scan(sys.argv[2], sys.argv[3], sys.argv[4])   # scan KE-TUR 2021-01 2023-06
    else:
        did = sys.argv[1] if len(sys.argv) > 1 else "KE-TUR"
        end = dt.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else dt.date.today()
        ingest(did, end)
