#!/usr/bin/env python3
"""Ramalan harga: titik naif+drift dengan rentang ketidakpastian. (PRD §9.3, §9.7)

Metode yang dipakai dipilih dari pengukuran, bukan dari asumsi. Lihat
BASELINE.md bagian "Kesimpulan interval": dari lima metode yang diuji
walk-forward atas tiga seri, dua horizon dan dua tingkat kepercayaan,
EWMA(0,94) dengan koreksi rasio varians adalah yang paling terkalibrasi.

GARCH(1,1) dengan inovasi Student-t, yang ditetapkan PRD §9.3, justru yang
TERBURUK. Penyebabnya bukan GARCH, melainkan asumsi Student-t-nya: 11%-22%
return harian harga emas fisik tepat nol karena harganya sering ditahan sehari
penuh, dan MLE menanggapi lonjakan massa di nol itu dengan nu 2,7-3,3.
Student-t terstandar dengan nu sekecil itu punya kuantil tengah yang lebih
sempit daripada normal, sehingga interval 80%-nya jauh terlalu sempit.
Kodenya tetap ada di garch.py karena laporan membandingkannya.

Titik ramalan dilaporkan apa adanya, disertai pernyataan bahwa ia tidak punya
daya prediksi yang terbukti (§9.7). Pada BASELINE.md, naif+drift tidak
mengalahkan naif di satu pun dari enam kombinasi, dengan p terkecil 0,874.

Pemakaian:
    python3 forecast.py                  # pesan ramalan untuk seri utama
    python3 forecast.py --metric pluang  # seri lain
    python3 forecast.py --json           # angka mentah
"""

import json
import math
import os
import sys
from datetime import datetime

import evaluate
import garch
import store

METRIC = "lm_pegadaian"      # target §9.1
LABELS = {"lm_pegadaian": "Logam Mulia Pegadaian 1 gram",
          "lm_antam": "Logam Mulia Antam 1 gram",
          "pluang": "Emas Pluang 1 gram"}
HORIZONS = (1, 7)
LEVELS = (0.80, 0.95)
METHOD = "ewma"              # pemenang terukur; lihat BASELINE.md
METHOD_LABEL = "EWMA(0,94) dengan koreksi rasio varians, kuantil normal"
MIN_HISTORY = 60
DISCLAIMER = "Ini bukan saran keuangan."


def _rp(v):
    s = format(round(v), ",d")
    return "Rp" + s.replace(",", ".")


def _num(v, dec=2):
    return (("%%.%df" % dec) % v).replace(".", ",")


def forecast(conn, metric=METRIC, horizons=HORIZONS, levels=LEVELS):
    """Kembalikan dict ramalan, atau None bila riwayatnya belum cukup."""
    series = evaluate.load_series(conn, metric)
    if len(series) < MIN_HISTORY:
        return None
    rets = [r for _, r in evaluate.daily_returns(series)]
    if len(rets) < MIN_HISTORY:
        return None
    mu = sum(rets) / len(rets)
    var1 = evaluate.ewma_var(rets)
    last_date, last_price = series[-1]

    out = {"metric": metric, "label": LABELS.get(metric, metric),
           "obs_date": last_date.strftime("%Y-%m-%d"), "last_price": last_price,
           "drift_harian": mu, "sd_harian": math.sqrt(var1),
           "n_return": len(rets), "horizons": {}}
    for h in horizons:
        ratio = evaluate.var_ratio(series, h)
        sd_h = math.sqrt(var1 * h * ratio)
        row = {"titik": last_price * (1.0 + mu * h), "ratio": ratio,
               "sd": sd_h, "interval": {}}
        for level in levels:
            z = garch.norm_ppf(0.5 + level / 2.0)
            half = z * last_price * sd_h
            row["interval"][str(level)] = [row["titik"] - half,
                                           row["titik"] + half]
        out["horizons"][str(h)] = row
    return out


def load_coverage(metric, path=None):
    """Cakupan empiris terukur untuk METHOD, dari data/coverage.json.

    Dibaca, bukan dihitung: satu pengukuran penuh butuh lebih dari satu menit,
    dan pesan harian tidak boleh menanggung biaya itu. Diperbarui oleh
    `python3 evaluate.py --report`.
    """
    path = path or evaluate.COVERAGE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None, None
    per = (data.get("seri") or {}).get(metric, {}).get(METHOD)
    return (per or None), data.get("dibuat")


def message(conn, metric=METRIC, horizons=HORIZONS, levels=LEVELS):
    """Pesan ramalan siap kirim. Kembalikan None bila data belum cukup."""
    f = forecast(conn, metric, horizons, levels)
    if not f:
        return None
    cov, cov_date = load_coverage(metric)

    lines = ["Ramalan %s" % f["label"],
             "Acuan %s pada %s." % (_rp(f["last_price"]), f["obs_date"]),
             ""]
    for h in horizons:
        row = f["horizons"][str(h)]
        lines.append("%d hari ke depan" % h)
        lines.append("  titik %s" % _rp(row["titik"]))
        for level in levels:
            lo, hi = row["interval"][str(level)]
            lines.append("  %s%%   %s .. %s"
                         % (round(level * 100), _rp(lo), _rp(hi)))
        lines.append("")

    lines.append("Metode: titik = naif + drift; rentang = %s." % METHOD_LABEL)
    if cov:
        parts = []
        for level in levels:
            for h in horizons:
                v = cov.get("%s@%d" % (level, h))
                if v is not None:
                    parts.append("nominal %d%% h=%d hari tercapai %s%%"
                                 % (round(level * 100), h, _num(v * 100)))
        if parts:
            lines.append("")
            lines.append("Cakupan empiris walk-forward pada seri ini (diukur %s): %s."
                         % (cov_date or "tanggal tidak dicatat", "; ".join(parts)))
    else:
        lines.append("")
        lines.append("Cakupan empiris belum diukur untuk seri ini. Jalankan"
                     " `python3 evaluate.py --report`.")

    lines.append("")
    lines.append("Titik ramalan harian emas tidak punya daya prediksi yang "
                 "terbukti: pada uji walk-forward, naif+drift tidak "
                 "mengalahkan naif di satu pun dari enam kombinasi "
                 "seri-horizon, dengan p Diebold-Mariano terkecil 0,874. Yang "
                 "berarti adalah lebar rentangnya, bukan angka tengahnya.")
    lines.append("")
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def main(argv):
    conn = store.connect()
    metric = METRIC
    if "--metric" in argv:
        metric = argv[argv.index("--metric") + 1]
    if "--json" in argv:
        f = forecast(conn, metric)
        print(json.dumps(f, indent=1, sort_keys=True, default=str)
              if f else "riwayat belum cukup")
        return 0 if f else 1
    text = message(conn, metric)
    if not text:
        print("riwayat belum cukup untuk seri %s" % metric)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
