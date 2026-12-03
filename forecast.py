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
from datetime import date, datetime, timedelta

import chart
import evaluate
import garch
import store

METRIC = "lm_pegadaian"      # target §9.1
LABELS = {"lm_pegadaian": "emas 1 gram (Logam Mulia Pegadaian)",
          "lm_antam": "emas 1 gram (Logam Mulia Antam)",
          "pluang": "emas 1 gram (Pluang)"}
HORIZONS = (1, 7)
CHART_HORIZONS = tuple(range(1, 8))   # pita ramalan digambar per hari
CHART_DAYS = 60                       # riwayat yang ditampilkan di grafik
LEVELS = (0.80, 0.95)
METHOD = "ewma"              # pemenang terukur; lihat BASELINE.md
METHOD_LABEL = "EWMA(0,94) dengan koreksi rasio varians, kuantil normal"
MIN_HISTORY = 60

# Jendela pembanding untuk ringkasan, dan seberapa jauh titik acuan boleh
# bergeser. Data punya lubang (lihat README), jadi "sebulan lalu" kadang tidak
# ada barisnya. Toleransi 5 hari lebih baik daripada diam, tetapi di luar itu
# barisnya dibuang: lebih baik tidak memberi angka daripada memberi angka yang
# sebenarnya dari tanggal lain.
RINGKASAN_JENDELA = ((7, "seminggu lalu"), (30, "sebulan lalu"))
RINGKASAN_TOLERANSI = 5
RINGKASAN_RENTANG = 30
DISCLAIMER = "Ini bukan saran keuangan."
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
         "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def tanggal(iso):
    """'2026-12-03' -> '3 Des 2026'. Pembaca awam tidak membaca ISO."""
    try:
        d = datetime.strptime(str(iso), "%Y-%m-%d").date()
    except ValueError:
        return str(iso)
    return "%d %s %d" % (d.day, BULAN[d.month - 1], d.year)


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


def _dari10(p):
    """0,8214 -> '8,2 dari 10'. Persen membingungkan orang yang tidak terbiasa."""
    return "%s dari 10" % _num(p * 10, 1)


def _acuan(series, last_date, hari):
    """Harga terdekat ke `hari` hari sebelum last_date, atau None.

    None bila barisnya lebih jauh dari RINGKASAN_TOLERANSI hari.
    """
    target = last_date - timedelta(days=hari)
    kandidat = [(abs((d - target).days), d, v) for d, v in series if d < last_date]
    if not kandidat:
        return None
    jarak, _, value = min(kandidat)
    return None if jarak > RINGKASAN_TOLERANSI else value


def ringkasan(conn, metric=METRIC):
    """Baris ringkasan fakta untuk keputusan jual/tahan. [] bila data kurang.

    Fakta saja: posisi harga sekarang dibanding beberapa titik acuan dan
    dibanding rentang sebulan terakhir. TIDAK ada anjuran jual atau tahan.
    Bukan karena sopan-sopanan: tebakan arah bot ini sudah diuji dan tidak
    lebih baik daripada menebak acak (BASELINE.md, uji Diebold-Mariano), jadi
    anjuran apa pun di sini akan menjadi kepercayaan diri yang tidak ada
    dasarnya, dan pembaca yang menanggungnya.
    """
    series = evaluate.load_series(conn, metric)
    if len(series) < 2:
        return []
    last_date, last = series[-1]
    lines = []

    for hari, sebut in RINGKASAN_JENDELA:
        acuan = _acuan(series, last_date, hari)
        if not acuan:
            continue
        beda = last - acuan
        if not beda:
            lines.append("\u2022 sama dengan %s" % sebut)
            continue
        lines.append("\u2022 %s %s (%s%%) dari %s"
                     % ("naik" if beda > 0 else "turun", _rp(abs(beda)),
                        _num(abs(beda) / acuan * 100, 2), sebut))

    jendela = [v for d, v in series
               if (last_date - d).days <= RINGKASAN_RENTANG]
    if len(jendela) >= 2:
        lo, hi = min(jendela), max(jendela)
        lines.append("\u2022 sebulan ini bergerak <b>%s \u2013 %s</b>"
                     % (_rp(lo), _rp(hi)))
        bawah = sum(1 for v in jendela if v < last)
        lines.append("\u2022 sekarang lebih tinggi daripada <b>%d dari %d "
                     "hari</b> yang terdata" % (bawah, len(jendela)))

    if not lines:
        return []
    return ["\U0001F4CA <b>Posisi harga sekarang</b>"] + lines


def chart_png(conn, metric=METRIC):
    """Grafik PNG riwayat harga dengan pita ramalan. None bila data kurang."""
    series = evaluate.load_series(conn, metric)
    if len(series) < 10:
        return None
    f = forecast(conn, metric, horizons=CHART_HORIZONS)
    if not f:
        return None
    bands = {h: f["horizons"][str(h)]["interval"] for h in CHART_HORIZONS}
    tail = series[-CHART_DAYS:]
    try:
        return chart.price_chart([d for d, _ in tail], [v for _, v in tail],
                                 bands)
    except Exception:
        # Grafik gagal tidak boleh menjatuhkan pesan ramalannya.
        return None


def message(conn, metric=METRIC, horizons=HORIZONS, levels=LEVELS):
    """Pesan ramalan dalam bahasa sehari-hari. None bila data belum cukup.

    Ditulis untuk pembaca yang tidak mengenal istilah statistik. Tidak ada
    kata "interval", "kuantil", "drift", "walk-forward" atau "p-value" di
    sini; semuanya ada di BASELINE.md untuk yang mau memeriksa.
    """
    f = forecast(conn, metric, horizons, levels)
    if not f:
        return None
    cov, cov_date = load_coverage(metric)

    lo80_1, hi80_1 = f["horizons"]["1"]["interval"]["0.8"]
    lo80_7, hi80_7 = f["horizons"]["7"]["interval"]["0.8"]
    lo95_1, hi95_1 = f["horizons"]["1"]["interval"]["0.95"]
    lo95_7, hi95_7 = f["horizons"]["7"]["interval"]["0.95"]

    lines = [
        "\U0001F52E <b>Perkiraan harga %s</b>" % f["label"],
        "",
        "Harga sekarang <b>%s</b>" % _rp(f["last_price"]),
        "<i>data %s</i>" % tanggal(f["obs_date"]),
        "",
        "<b>Besok</b>",
        "\u2022 kemungkinan besar <b>%s \u2013 %s</b>" % (_rp(lo80_1), _rp(hi80_1)),
        "\u2022 lebih aman %s \u2013 %s" % (_rp(lo95_1), _rp(hi95_1)),
        "",
        "<b>Seminggu lagi</b>",
        "\u2022 kemungkinan besar <b>%s \u2013 %s</b>" % (_rp(lo80_7), _rp(hi80_7)),
        "\u2022 lebih aman %s \u2013 %s" % (_rp(lo95_7), _rp(hi95_7)),
        "",
        "<b>Apa artinya</b>",
        "\u2022 <i>kemungkinan besar</i> 8 dari 10 kali, <i>lebih aman</i> "
        "9,5 dari 10 kali",
    ]

    if cov:
        c80_1, c80_7 = cov.get("0.8@1"), cov.get("0.8@7")
        if c80_1 is not None and c80_7 is not None:
            lines.append("\u2022 diuji ke harga lama: kena <b>%s</b> besok, "
                         "<b>%s</b> seminggu" % (_dari10(c80_1), _dari10(c80_7)))
    else:
        lines.append("\u2022 ketepatan rentangnya belum diukur")

    lines += [
        "\u2022 arah naik atau turun tidak bisa kami tebak, sudah diuji dan "
        "tidak lebih baik daripada menebak acak \u2014 pakai rentangnya, bukan "
        "angka tengahnya",
        "\u2022 grafik: biru harga lalu, merah hari ini, hijau tua 8 dari 10, "
        "hijau muda 9,5 dari 10",
    ]

    ring = ringkasan(conn, metric)
    if ring:
        lines += [""] + ring

    lines += ["", "<i>%s</i>" % DISCLAIMER]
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
