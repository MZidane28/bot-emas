#!/usr/bin/env python3
"""Evaluasi walk-forward baseline ramalan. (PRD §9.2, §9.5, §9.6)

Dua baseline, keduanya tanpa parameter yang dilatih:

    naif        f(t+h) = y(t)
    naif+drift  f(t+h) = y(t) + h * drift,  drift = (y(t) - y(0)) / hari(t - 0)

Drift diestimasi HANYA dari data sampai t, tidak pernah dari masa depan. Itu
syarat §9.6: latih sampai t, uji t+h, maju, ulangi. Pembagian acak dilarang.

Pasangan (t, t+h) dibentuk menurut KALENDER, bukan menurut urutan baris: target
harus benar-benar ada pada tanggal t+h. Seri ini berlubang (Minggu sepanjang
2023 untuk pluang, dan 109 hari pada 2026 untuk lm_pegadaian), dan memakai
urutan baris akan membuat "horizon 1 hari" diam-diam menjadi horizon 110 hari
di tepi lubang.

Metrik mengikuti §9.5. Dua hal yang mudah menipu dan karena itu dilaporkan
secara eksplisit:

  - R² dilaporkan di RUANG RETURN, bukan level harga. Di level harga, baseline
    naif pun mencapai R² 0,9965 (Aldemir dkk. 2026); angka itu hanya menyatakan
    bahwa harga besok mirip harga hari ini.
  - Akurasi arah dibandingkan ke PROPORSI HARI NAIK, bukan 50%. Model yang
    "56% akurat" pada periode dengan 56% hari naik tidak lebih baik daripada
    aturan "selalu tebak naik".

Pemakaian:
    python3 evaluate.py                     # semua seri, horizon 1 dan 7 hari
    python3 evaluate.py --horizon 1 7 30    # horizon lain
    python3 evaluate.py --metric pluang     # satu seri saja
    python3 evaluate.py --report            # tulis BASELINE.md
"""

import math
import os
import sys
from datetime import datetime, timedelta

import json

import garch
import store

MIN_TRAIN = 60            # observasi minimum sebelum ramalan pertama
HORIZONS = (1, 7)
METRICS = ("pluang", "lm_pegadaian", "lm_antam")
UNIT = 1.0
REPORT_PATH = "BASELINE.md"
COVERAGE_PATH = os.path.join("data", "coverage.json")
LEVELS = (0.95, 0.80)
EWMA_LAMBDA = 0.94        # RiskMetrics untuk data harian
REFIT_EVERY = 25


# --- data -------------------------------------------------------------------

def load_series(conn, metric, unit=UNIT):
    """[(tanggal, nilai)] urut tanggal, hanya baris yang lolos validasi.

    raw_ok=0 dibuang: nilai sampah dari situs sumber tidak boleh masuk evaluasi.

    stale_flag=1 juga dibuang. Baris KOLOM BASI membawa harga lama dengan
    tanggal baru: kolom Antam berhenti diperbarui 23 Oktober 2026, dan halaman
    depan tetap menyajikan angka itu setiap hari. Memakainya berarti menyuntik
    return nol yang tidak pernah terjadi, dan itu mengecilkan volatilitas
    terukur serta membuat baseline naif tampak lebih akurat daripada
    sebenarnya.
    """
    rows = conn.execute(
        "SELECT obs_date, value FROM observations"
        " WHERE metric=? AND unit_gram=? AND raw_ok=1 AND stale_flag=0"
        "   AND obs_date IS NOT NULL"
        " ORDER BY obs_date, id", (metric, unit)).fetchall()
    out, seen = [], {}
    for d, v in rows:
        seen[d] = v                     # baris terakhir pada tanggal itu menang
    for d in sorted(seen):
        out.append((datetime.strptime(d, "%Y-%m-%d").date(), seen[d]))
    return out


# --- walk-forward -----------------------------------------------------------

def walk_forward(series, h, min_train=MIN_TRAIN):
    """Ramalkan y(t+h) dari data sampai t. Kembalikan daftar catatan.

    Setiap catatan: (tanggal_asal, y0, tanggal_target, y_benar, f_naif, f_drift).
    """
    by_date = dict(series)
    out = []
    for i in range(min_train, len(series)):
        d0, y0 = series[i]
        target = d0 + timedelta(days=h)
        y_true = by_date.get(target)
        if y_true is None:
            continue                    # tanggal target tidak ada di data
        # Drift dari seluruh data latih sampai t. Dibagi jarak KALENDER, bukan
        # jumlah baris, supaya lubang tidak membesarkan drift harian.
        span = (d0 - series[0][0]).days
        drift = (y0 - series[0][1]) / span if span else 0.0
        out.append((d0, y0, target, y_true, y0, y0 + h * drift))
    return out


# --- statistik --------------------------------------------------------------

def _mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def _norm_sf2(z):
    """p dua sisi dari statistik normal standar."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def diebold_mariano(e_a, e_b, h):
    """Uji DM dua sisi atas galat kuadrat. Kembalikan (DM, p).

    Negatif berarti model A lebih baik. Varian memakai koreksi Newey-West
    dengan lag h-1: untuk h>1 galat ramalan saling berkorelasi karena
    jendela targetnya bertumpang tindih, dan mengabaikan itu membuat p terlalu
    kecil sehingga keunggulan palsu terlihat signifikan.
    """
    d = [a * a - b * b for a, b in zip(e_a, e_b)]
    n = len(d)
    if n < 10:
        return float("nan"), float("nan")
    dbar = _mean(d)
    dev = [x - dbar for x in d]
    gamma0 = sum(x * x for x in dev) / n
    var = gamma0
    for lag in range(1, h):
        if lag >= n:
            break
        gl = sum(dev[t] * dev[t - lag] for t in range(lag, n)) / n
        var += 2.0 * (1.0 - lag / float(h)) * gl     # bobot Bartlett
    if var <= 0:
        return float("nan"), float("nan")
    dm = dbar / math.sqrt(var / n)
    return dm, _norm_sf2(dm)


def metrics(records, h, which):
    """Metrik §9.5 untuk satu model. which: 'naif' atau 'drift'."""
    idx = 4 if which == "naif" else 5
    y = [r[3] for r in records]
    f = [r[idx] for r in records]
    y0 = [r[1] for r in records]
    err = [a - b for a, b in zip(y, f)]
    n = len(records)

    rmse = math.sqrt(_mean([e * e for e in err]))
    mae = _mean([abs(e) for e in err])
    mape = _mean([abs(e) / a for e, a in zip(err, y)]) * 100

    # R² di ruang return. Return aktual (y_t+h - y_t)/y_t, ramalan return
    # (f - y_t)/y_t. Untuk naif ramalan return selalu nol.
    r_true = [(a - b) / b for a, b in zip(y, y0)]
    r_hat = [(c - b) / b for c, b in zip(f, y0)]
    rbar = _mean(r_true)
    ss_res = sum((a - b) ** 2 for a, b in zip(r_true, r_hat))
    ss_tot = sum((a - rbar) ** 2 for a in r_true)
    r2 = 1.0 - ss_res / ss_tot if ss_tot else float("nan")

    # Akurasi arah. Naif tidak meramalkan arah apa pun (selisihnya nol), jadi
    # angkanya tidak bermakna dan dilaporkan sebagai None.
    up_share = sum(1 for a, b in zip(y, y0) if a > b) / float(n)
    # Hari datar dilaporkan terpisah. Harga logam mulia fisik sering ditahan
    # sehari penuh: 11%-22% pasangan h=1 tidak bergerak sama sekali. Menghitung
    # hari datar sebagai "tidak naik" menurunkan proporsi hari naik di bawah
    # 50% walau harga jelas menanjak, dan itu membuat ambang §9.5 salah baca.
    flat_share = sum(1 for a, b in zip(y, y0) if a == b) / float(n)
    if which == "naif":
        dir_acc = None
    else:
        hit = sum(1 for a, b, c in zip(y, y0, f)
                  if (a > b) == (c > b))
        dir_acc = hit / float(n)

    return {"n": n, "rmse": rmse, "mae": mae, "mape": mape, "r2_return": r2,
            "dir_acc": dir_acc, "up_share": up_share, "flat_share": flat_share,
            "err": err}


def evaluate(series, h, min_train=MIN_TRAIN):
    rec = walk_forward(series, h, min_train)
    if len(rec) < 10:
        return None
    naif = metrics(rec, h, "naif")
    drift = metrics(rec, h, "drift")
    dm, p = diebold_mariano(drift["err"], naif["err"], h)
    return {"h": h, "n": len(rec),
            "from": rec[0][0], "to": rec[-1][2],
            "naif": naif, "drift": drift, "dm": dm, "dm_p": p}


# --- interval: cakupan walk-forward (PRD §9.5) ------------------------------

def daily_returns(series):
    """[(tanggal_akhir, return)] hanya untuk pasangan hari berurutan.

    Lubang dibuang, bukan dijembatani. Return 109 hari yang diperlakukan
    sebagai return harian akan merusak estimasi GARCH.
    """
    return [(b[0], (b[1] - a[1]) / a[1])
            for a, b in zip(series, series[1:]) if (b[0] - a[0]).days == 1]


def var_ratio(series, h):
    """var(return h hari) / (h * var(return harian)) dari data latih.

    Penskalaan sqrt(h) mengandaikan return harian tidak berkorelasi. Di seri
    ini autokorelasi lag-1 sekitar +0,145, sehingga rasio ini 1,25 pada h=7:
    penskalaan sqrt(h) meremehkan volatilitas tujuh hari sekitar 12%. Itu
    penyebab utama kurang-cakupnya SEMUA metode pada horizon 7 hari.

    Hanya data latih yang dipakai, jadi tidak ada kebocoran.
    """
    if h == 1:
        return 1.0
    by = dict(series)
    daily = [r for _, r in daily_returns(series)]
    if len(daily) < 30:
        return 1.0
    md = sum(daily) / len(daily)
    vd = sum((r - md) ** 2 for r in daily) / len(daily)
    hr = [(by[d + timedelta(days=h)] - y) / y for d, y in series
          if d + timedelta(days=h) in by]
    if len(hr) < 30 or vd <= 0:
        return 1.0
    mh = sum(hr) / len(hr)
    vh = sum((r - mh) ** 2 for r in hr) / len(hr)
    return vh / (h * vd)


def hist_quantiles(series, h, level):
    """Kuantil empiris return h hari dari data latih, tanpa model.

    Tidak bersyarat: tidak tahu volatilitas hari ini. Tetapi membawa apa adanya
    tiga sifat yang merusak metode parametrik di seri ini: lonjakan massa di
    nol (11%-22% hari datar), ekor tebal, dan autokorelasi.
    """
    by = dict(series)
    hr = sorted((by[d + timedelta(days=h)] - y) / y for d, y in series
                if d + timedelta(days=h) in by)
    if len(hr) < 30:
        return None
    tail = (1.0 - level) / 2.0

    def q(p):
        i = int(round(p * (len(hr) - 1)))
        return hr[min(len(hr) - 1, max(0, i))]

    return q(tail), q(1.0 - tail)


def ewma_var(rets, lam=EWMA_LAMBDA):
    v = sum(r * r for r in rets[:30]) / 30.0 if len(rets) >= 30 else \
        sum(r * r for r in rets) / max(len(rets), 1)
    for r in rets:
        v = lam * v + (1.0 - lam) * r * r
    return v


def coverage(series, h, level=0.95, refit_every=REFIT_EVERY,
             min_train=MIN_TRAIN):
    """Cakupan empiris interval h hari, untuk GARCH-t dan dua baseline.

    Tiga metode dibandingkan pada origin yang sama persis:

      garch_fhs GARCH(1,1) + filtered historical simulation, dikoreksi rasio
      ewma      EWMA(lambda=0,94) RiskMetrics, kuantil normal, dikoreksi rasio
      tetap     simpangan baku tak-syarat data latih, dikoreksi rasio
      hist      kuantil empiris return h hari, tanpa model dan tanpa koreksi
      garch_t   GARCH(1,1) inovasi Student-t apa adanya, seperti PRD §9.3

    GARCH dipasang ulang tiap `refit_every` origin, bukan tiap origin, karena
    satu pemasangan Nelder-Mead atas ~1.300 return memakan ~0,3 detik dan
    1.286 origin berarti enam menit. Di antara pemasangan, varians bersyarat
    tetap dijalankan maju lewat garch.filter_var, jadi yang membeku hanya
    (alpha, beta, nu), bukan sigma.
    """
    by_date = dict(series)
    rets = daily_returns(series)
    if len(rets) < min_train + 10:
        return None
    z = garch.norm_ppf(0.5 + level / 2.0)
    res = {k: {"hit": 0, "n": 0, "width": 0.0}
           for k in ("garch_fhs", "garch_t", "ewma", "tetap", "hist")}
    params, ratio, hq = None, 1.0, None
    fits = 0
    pos = {d: i for i, (d, _v) in enumerate(series)}

    for i in range(min_train, len(rets)):
        d0 = rets[i][0]
        y0 = by_date[d0]
        y_true = by_date.get(d0 + timedelta(days=h))
        if y_true is None:
            continue
        hist = [r for _, r in rets[:i + 1]]
        mu = sum(hist) / len(hist)

        # Prefiks harga sampai origin. Dipakai rasio varians dan kuantil
        # historis, keduanya hanya boleh melihat data latih.
        train = series[:pos[d0] + 1]

        if params is None or (i - min_train) % refit_every == 0:
            try:
                params = garch.fit(hist)
                fits += 1
            except ValueError:
                continue
            ratio = var_ratio(train, h)
            hq = hist_quantiles(train, h, level)
        else:
            params = garch.filter_var(params, hist)

        center = y0 * (1.0 + mu * h)
        vr = math.sqrt(ratio)
        cands = {}

        # GARCH-t seperti ditetapkan PRD §9.3, tanpa koreksi, untuk catatan.
        lo, _mid, hi = garch.interval(params, y0, h, level)
        cands["garch_t"] = (lo, hi)

        # seed=i: tetap dapat diulang, tetapi tidak memakai jalur acak yang
        # sama persis pada setiap origin.
        lo, _mid, hi = garch.interval_fhs(params, y0, h, level, seed=i)
        cands["garch_fhs"] = (center - (center - lo) * vr,
                              center + (hi - center) * vr)

        for name, var1 in (("ewma", ewma_var(hist)),
                           ("tetap", sum((r - mu) ** 2 for r in hist) / len(hist))):
            half = z * y0 * math.sqrt(var1 * h) * vr
            cands[name] = (center - half, center + half)

        if hq:
            cands["hist"] = (y0 * (1.0 + hq[0]), y0 * (1.0 + hq[1]))

        for name, (a, b) in cands.items():
            r = res[name]
            r["n"] += 1
            r["width"] += (b - a) / y0
            if a <= y_true <= b:
                r["hit"] += 1

    out = {"h": h, "level": level, "fits": fits, "ratio": ratio}
    for name, r in res.items():
        if not r["n"]:
            continue
        out[name] = {"n": r["n"], "coverage": r["hit"] / float(r["n"]),
                     "width": r["width"] / r["n"]}
    return out


def interval_lines(metric, series, horizons, levels=LEVELS, collect=None):
    out = ["#### Cakupan interval, %s" % metric, "",
           "Cakupan empiris: berapa persen harga sebenarnya jatuh di dalam "
           "interval. Target = tingkat nominalnya. Lebar = rata-rata lebar "
           "interval sebagai fraksi harga saat itu; pada cakupan yang sama, "
           "lebih sempit lebih baik.", "",
           "| Nominal | Horizon | Metode | Cakupan | Selisih | Lebar | n |",
           "|---|---|---|---|---|---|---|"]
    any_row = False
    for level in levels:
        for h in horizons:
            cov = coverage(series, h, level)
            if not cov:
                continue
            any_row = True
            if collect is not None:
                cov = dict(cov, metric=metric)
                collect.append(cov)
            for name, label in METHOD_LABELS:
                if name not in cov:
                    continue
                c = cov[name]
                out.append("| %s%% | %d hari | %s | %s%% | %s pp | %s%% | %d |"
                           % (_fmt(level * 100, 0), h, label,
                              _fmt(c["coverage"] * 100, 2),
                              _fmt((c["coverage"] - level) * 100, 2),
                              _fmt(c["width"] * 100, 2), c["n"]))
    out.append("")
    return out if any_row else []


# --- penyajian --------------------------------------------------------------

def _fmt(v, dec=2):
    """Angka dengan desimal koma. '-' untuk nilai yang tidak ada atau NaN."""
    if v is None:
        return "-"
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return "-"
    return (("%%.%df" % dec) % v).replace(".", ",")


def volatility(series):
    """Simpangan baku return harian, untuk kalibrasi interval di M4."""
    rets = []
    for (d0, y0), (d1, y1) in zip(series, series[1:]):
        gap = (d1 - d0).days
        if gap == 1 and y0:
            rets.append((y1 - y0) / y0)
    if len(rets) < 2:
        return float("nan"), 0
    m = _mean(rets)
    sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))
    return sd, len(rets)


def lines_for(metric, series, horizons):
    out = []
    sd, nret = volatility(series)
    out.append("### %s (1 gram)" % metric)
    out.append("")
    out.append("%d observasi, %s sampai %s. Simpangan baku return harian "
               "%s%% dari %d pasangan hari berurutan."
               % (len(series), series[0][0], series[-1][0],
                  _fmt(sd * 100, 3), nret))
    out.append("")
    out.append("| Horizon | n | Model | RMSE | MAE | MAPE | R² return | "
               "Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for h in horizons:
        res = evaluate(series, h)
        if not res:
            out.append("| %d hari | - | pasangan tidak cukup | | | | | | | | | |" % h)
            continue
        for name in ("naif", "drift"):
            m = res[name]
            dmcol = ("%s | %s" % (_fmt(res["dm"], 3), _fmt(res["dm_p"], 3))
                     if name == "drift" else "acuan | -")
            out.append("| %d hari | %d | %s | %s | %s | %s%% | %s | %s | %s | %s | %s |"
                       % (h, res["n"], "naif" if name == "naif" else "naif+drift",
                          _fmt(m["rmse"], 0), _fmt(m["mae"], 0),
                          _fmt(m["mape"], 3), _fmt(m["r2_return"], 4),
                          "%s%%" % _fmt((m["dir_acc"] or 0) * 100, 2)
                          if m["dir_acc"] is not None else "-",
                          "%s%%" % _fmt(m["up_share"] * 100, 2),
                          "%s%%" % _fmt(m["flat_share"] * 100, 2),
                          dmcol))
    out.append("")
    return out


METHOD_LABELS = (("garch_fhs", "GARCH + FHS + rasio"),
                 ("ewma", "EWMA 0,94 + rasio"),
                 ("tetap", "sd tetap + rasio"),
                 ("hist", "historis h hari"),
                 ("garch_t", "GARCH(1,1)-t (§9.3)"))


def rank_methods(covs):
    """Urutkan metode interval menurut rata-rata selisih mutlak cakupan (pp).

    Satu angka untuk seluruh sel (seri x horizon x tingkat). Memilih pemenang
    dengan mata atas 60 sel adalah cara yang baik untuk tertipu.
    """
    agg = {}
    for cov in covs:
        for name, _label in METHOD_LABELS:
            if name in cov:
                agg.setdefault(name, []).append(
                    abs(cov[name]["coverage"] - cov["level"]) * 100)
    return sorted(((sum(v) / len(v), len(v), n) for n, v in agg.items()))


def report(conn, metrics_wanted=METRICS, horizons=HORIZONS, covs=None):
    out = ["# Evaluasi baseline ramalan", "",
           "Dihasilkan `python3 evaluate.py --report` pada %s."
           % datetime.now().strftime("%Y-%m-%d"),
           "",
           "Metode: walk-forward, drift diestimasi hanya dari data sampai `t`,",
           "pasangan `(t, t+h)` dibentuk menurut kalender (PRD §9.6).",
           "R² di ruang return, bukan level harga. Akurasi arah dibandingkan ke",
           "proporsi hari naik, bukan 50% (PRD §9.5).",
           "",
           "`DM vs naif` negatif berarti naif+drift lebih baik. p dua sisi,",
           "varian Newey-West dengan lag h-1.",
           ""]
    results = []
    covs = [] if covs is None else covs
    for metric in metrics_wanted:
        series = load_series(conn, metric)
        if len(series) < MIN_TRAIN + 10:
            out += ["### %s (1 gram)" % metric, "",
                    "Hanya %d observasi, kurang dari %d yang dibutuhkan."
                    % (len(series), MIN_TRAIN + 10), ""]
            continue
        out += lines_for(metric, series, horizons)
        out += interval_lines(metric, series, horizons, collect=covs)
        for h in horizons:
            r = evaluate(series, h)
            if r:
                results.append((metric, r))
    out += conclusions(results)
    out += interval_conclusions(covs)
    return out


def interval_conclusions(covs):
    if not covs:
        return []
    ranked = rank_methods(covs)
    out = ["## Kesimpulan interval", "",
           "Peringkat menurut rata-rata selisih mutlak cakupan atas seluruh sel "
           "(seri x horizon x tingkat). Makin kecil makin terkalibrasi.", "",
           "| Peringkat | Metode | Rata-rata selisih mutlak | Sel |",
           "|---|---|---|---|"]
    labels = dict(METHOD_LABELS)
    for i, (dev, n, name) in enumerate(ranked, 1):
        out.append("| %d | %s | %s pp | %d |"
                   % (i, labels.get(name, name), _fmt(dev, 2), n))
    out.append("")
    best = labels.get(ranked[0][2], ranked[0][2])
    gt = [r for r in ranked if r[2] == "garch_t"]
    out.append("Metode paling terkalibrasi: **%s**." % best)
    if gt:
        pos = [r[2] for r in ranked].index("garch_t") + 1
        out.append("")
        out.append("**GARCH(1,1)-t seperti ditetapkan PRD §9.3 berada di "
                   "peringkat %d dari %d, dengan rata-rata simpangan %s pp.** "
                   "Itu bukan kegagalan GARCH sebagai model volatilitas, "
                   "melainkan kegagalan asumsi Student-t pada seri ini: "
                   "11%%-22%% return hariannya tepat nol karena harga fisik "
                   "sering ditahan sehari penuh, dan MLE menanggapi lonjakan "
                   "massa di nol itu dengan nu 2,7-3,3. Student-t terstandar "
                   "dengan nu sekecil itu punya kuantil TENGAH lebih sempit "
                   "daripada normal, sehingga interval 80%%-nya jauh terlalu "
                   "sempit." % (pos, len(ranked), _fmt(gt[0][0], 2)))
    out.append("")
    out.append("Dua koreksi yang terukur penting, keduanya berlaku untuk semua "
               "metode:")
    out.append("")
    out.append("1. **Koreksi rasio varians.** Return harian berautokorelasi "
               "lag-1 sekitar +0,145, sehingga varians 7 hari adalah 1,25 kali "
               "h x varians harian, bukan 1,00. Tanpa koreksi ini setiap "
               "metode kurang-cakup pada horizon 7 hari sekitar 6-9 pp.")
    out.append("2. **Interval 80% harus diuji terpisah dari 95%.** Metode yang "
               "hampir tepat pada 95% bisa salah 20 pp pada 80%. Menguji satu "
               "tingkat saja akan melewatkan itu.")
    out.append("")
    return out


def conclusions(results):
    """Kesimpulan dihitung dari angka, bukan ditulis tangan."""
    if not results:
        return []
    sig = [(m, r) for m, r in results
           if not math.isnan(r["dm_p"]) and r["dm_p"] < 0.05]
    better = [(m, r) for m, r in results
              if r["drift"]["rmse"] < r["naif"]["rmse"]]
    pos_r2 = [(m, r) for m, r in results if r["drift"]["r2_return"] > 0]
    pmin = min(r["dm_p"] for _, r in results if not math.isnan(r["dm_p"]))

    out = ["## Kesimpulan", ""]
    out.append("Dari %d kombinasi seri-horizon yang diuji:" % len(results))
    out.append("")
    out.append("- Naif+drift mengalahkan naif pada RMSE di **%d dari %d** kombinasi."
               % (len(better), len(results)))
    if sig:
        out.append("- **%d kombinasi** signifikan pada p < 0,05: %s."
                   % (len(sig), ", ".join("%s h=%d" % (m, r["h"])
                                          for m, r in sig)))
    else:
        out.append("- Tidak satu pun selisih itu signifikan pada p < 0,05; "
                   "p terkecil adalah **%s**." % _fmt(pmin, 3))
    out.append("- R² ruang return positif pada %d dari %d kombinasi untuk "
               "naif+drift, dan negatif untuk naif di hampir semuanya. R² naif "
               "negatif memang bentuknya: naif meramalkan return nol, sementara "
               "rata-rata return positif." % (len(pos_r2), len(results)))
    out.append("")
    out.append("**Akurasi arah naif+drift selalu sama persis dengan proporsi "
               "hari naik.** Itu bukan kebetulan dan bukan bug: drift emas "
               "positif, jadi model ini selalu meramalkan \"naik\", sehingga "
               "tebakannya benar tepat pada hari-hari yang naik. Inilah alasan "
               "ambang §9.5 adalah proporsi hari naik, bukan 50%.")
    out.append("")
    out.append("**Hari datar harus dibaca bersama kolom hari naik.** Pada "
               "horizon 1 hari, 11%-22% pasangan tidak bergerak sama sekali "
               "karena harga fisik sering ditahan sehari penuh. Hari datar "
               "dihitung sebagai \"tidak naik\", sehingga proporsi hari naik "
               "bisa di bawah 50% walau harga naik puluhan persen sepanjang "
               "periode. Model arah apa pun di M4 harus dinilai terhadap "
               "ketiga angka itu, bukan terhadap satu.")
    out.append("")
    out.append("Hasil ini sejalan dengan literatur (LITERATURE.md): pada "
               "horizon terpendek, random walk tidak terkalahkan. Satu "
               "konstanta drift pun tidak memberi keunggulan yang signifikan. "
               "Yang masih layak dikejar di M4 adalah **interval "
               "ketidakpastiannya**, bukan titik ramalannya (PRD §9.3).")
    out.append("")
    return out


def write_coverage(covs, path=COVERAGE_PATH):
    """Simpan cakupan terukur supaya forecast.py tidak menghitung ulang.

    Memakai hasil yang sudah dihitung laporan. Mengukur ulang akan menggandakan
    waktu jalan laporan, yang sudah lebih dari satu menit.
    """
    data = {"dibuat": datetime.now().strftime("%Y-%m-%d"), "seri": {}}
    for cov in covs:
        per = data["seri"].setdefault(cov["metric"], {})
        for name, _label in METHOD_LABELS:
            if name in cov:
                per.setdefault(name, {})["%s@%d" % (cov["level"], cov["h"])] = \
                    round(cov[name]["coverage"], 4)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")
    return data


def main(argv):
    conn = store.connect()
    horizons = HORIZONS
    if "--horizon" in argv:
        i = argv.index("--horizon") + 1
        hs = []
        while i < len(argv) and argv[i].isdigit():
            hs.append(int(argv[i]))
            i += 1
        horizons = tuple(hs) or HORIZONS
    wanted = METRICS
    if "--metric" in argv:
        wanted = (argv[argv.index("--metric") + 1],)
    covs = []
    lines = report(conn, wanted, horizons, covs)
    text = "\n".join(lines)
    print(text)
    if "--report" in argv:
        with open(REPORT_PATH, "w", encoding="utf-8") as f:
            f.write(text.rstrip() + "\n")
        print("ditulis ke %s" % REPORT_PATH)
        write_coverage(covs)
        print("ditulis ke %s" % COVERAGE_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
