# -*- coding: utf-8 -*-
"""
TODAY'S OFFICIAL DATA · real numbers to rebut with, never invented
=================================================================
Pulls from the U.S. Bureau of Labor Statistics (BLS, free public API, no key needed):
  - CPI inflation (all items, CUUR0000SA0): last 12 months, Biden term (Jan 2021 → Jan 2025) and Trump's second term so far,
    each with its average per year, so the comparison is about TRENDS and not one cherry-picked month.
  - Average price of a gallon of regular gas (APU000074714) at the start of each term and today.
  - Unemployment rate (LNS14000000) at the start of each term and today.
The script verifier accepts these numbers because they come from here.
If BLS doesn't answer, the data just isn't used that day.
"""
import os, json, datetime
import requests
from .comun import DATOS, log, ahora

CACHE = os.path.join(DATOS, "datos_hoy.json")
MESES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SERIES = {"cpi": "CUUR0000SA0", "gas": "APU000074714", "paro": "LNS14000000"}


def _bls():
    hoy = ahora().year
    r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/",
                      json={"seriesid": list(SERIES.values()), "startyear": str(hoy - 6), "endyear": str(hoy)},
                      headers={"Content-type": "application/json", "User-Agent": "LibertyRoast/1.0"}, timeout=40)
    r.raise_for_status()
    j = r.json()
    if j.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(str(j.get("message"))[:200])
    out = {}
    for s in j["Results"]["series"]:
        clave = next(k for k, v in SERIES.items() if v == s["seriesID"])
        pts = {}
        for d in s["data"]:
            if d["period"].startswith("M") and d["period"] != "M13" and d["value"] not in ("-", ""):
                pts[(int(d["year"]), int(d["period"][1:]))] = float(d["value"])
        out[clave] = dict(sorted(pts.items()))
    return out


def _mes(k):
    return "%s %d" % (MESES[k[1] - 1], k[0])


def _meses(a, b):
    return (b[0] - a[0]) * 12 + b[1] - a[1]


def juntar():
    out = []
    try:
        d = _bls()
    except Exception as e:
        log("Data: BLS not available (%s)" % str(e)[:100])
        return out
    cpi, gas, paro = d.get("cpi", {}), d.get("gas", {}), d.get("paro", {})
    b0, b1 = (2021, 1), (2025, 1)
    if cpi:
        ult = max(cpi)
        hace12 = (ult[0] - 1, ult[1])
        if hace12 in cpi:
            out.append("CPI inflation over the last 12 months (BLS, to %s): %.1f%%" % (_mes(ult), (cpi[ult] / cpi[hace12] - 1) * 100))
        if b0 in cpi and b1 in cpi:
            tot = (cpi[b1] / cpi[b0] - 1) * 100
            anual = ((cpi[b1] / cpi[b0]) ** (12 / _meses(b0, b1)) - 1) * 100
            out.append("Inflation under Biden (BLS CPI, January 2021 to January 2025): prices rose %.1f%% in total, an average of %.1f%% per year"
                       % (tot, anual))
        if b1 in cpi and _meses(b1, ult) >= 6:
            tot = (cpi[ult] / cpi[b1] - 1) * 100
            anual = ((cpi[ult] / cpi[b1]) ** (12 / _meses(b1, ult)) - 1) * 100
            out.append("Inflation under Trump's second term so far (BLS CPI, January 2025 to %s): prices rose %.1f%% in total, an average of %.1f%% per year"
                       % (_mes(ult), tot, anual))
        if (2022, 6) in cpi and (2021, 6) in cpi:
            out.append("Inflation peak under Biden: %.1f%% over the 12 months to June 2022 (BLS CPI)" % ((cpi[(2022, 6)] / cpi[(2021, 6)] - 1) * 100))
    if gas:
        ult = max(gas)
        partes = ["$%.2f in %s" % (gas[k], _mes(k)) for k in (b0, b1) if k in gas] + ["$%.2f in %s (latest)" % (gas[ult], _mes(ult))]
        if (2022, 6) in gas:
            partes.insert(1, "$%.2f in June 2022" % gas[(2022, 6)])
        out.append("Average price of a gallon of regular gas in the US (BLS): " + ", ".join(partes))
    if paro:
        ult = max(paro)
        partes = ["%.1f%% in %s" % (paro[k], _mes(k)) for k in (b0, b1) if k in paro] + ["%.1f%% in %s (latest)" % (paro[ult], _mes(ult))]
        out.append("US unemployment rate (BLS): " + ", ".join(partes))
    return out


def lineas():
    """Today's data (fetched at most once every 6 hours)."""
    try:
        j = json.load(open(CACHE, encoding="utf-8"))
        if (ahora() - datetime.datetime.fromisoformat(j["fecha"])).total_seconds() < 6 * 3600 and j["lineas"]:
            return j["lineas"]
    except Exception:
        pass
    out = juntar()
    if out:
        os.makedirs(DATOS, exist_ok=True)
        json.dump({"fecha": ahora().isoformat(), "lineas": out}, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def texto():
    return " ".join(lineas())


if __name__ == "__main__":
    print("\n".join(juntar()))
