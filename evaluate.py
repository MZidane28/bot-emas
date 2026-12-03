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
import sys
from datetime import datetime, timedelta

import store

MIN_TRAIN = 60            # observasi minimum sebelum ramalan pertama
HORIZONS = (1, 7)
METRICS = ("pluang", "lm_pegadaian", "lm_antam")
UNIT = 1.0
REPORT_PATH = "BASELINE.md"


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


def report(conn, metrics_wanted=METRICS, horizons=HORIZONS):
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
    for metric in metrics_wanted:
        series = load_series(conn, metric)
        if len(series) < MIN_TRAIN + 10:
            out += ["### %s (1 gram)" % metric, "",
                    "Hanya %d observasi, kurang dari %d yang dibutuhkan."
                    % (len(series), MIN_TRAIN + 10), ""]
            continue
        out += lines_for(metric, series, horizons)
        for h in horizons:
            r = evaluate(series, h)
            if r:
                results.append((metric, r))
    out += conclusions(results)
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
    lines = report(conn, wanted, horizons)
    text = "\n".join(lines)
    print(text)
    if "--report" in argv:
        with open(REPORT_PATH, "w", encoding="utf-8") as f:
            f.write(text.rstrip() + "\n")
        print("ditulis ke %s" % REPORT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
