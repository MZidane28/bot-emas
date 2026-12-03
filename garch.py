#!/usr/bin/env python3
"""GARCH(1,1) dengan inovasi Student-t, tanpa dependensi. (PRD §9.3 butir 2)

Bagian inilah yang menurut literatur benar-benar memberi informasi. Titik
ramalan harian emas tidak punya daya prediksi (lihat BASELINE.md: naif+drift
kalah dari naif di 6 dari 6 kombinasi, p terkecil 0,874). Yang berguna adalah
lebar rentangnya, dan GARCH mencapai cakupan empiris 94,0% untuk interval 95%
pada Aldemir dkk. 2026.

Semua numerik ditulis tangan karena bot ini tanpa dependensi:

  - Optimasi: Nelder-Mead (simpleks), tanpa turunan.
  - Fungsi beta tak lengkap: fraksi berlanjut Lentz, untuk CDF Student-t.
  - Kuantil Student-t: bisection atas CDF.

Keduanya diuji terhadap nilai yang sudah diketahui di test_bot.py, bukan hanya
terhadap diri sendiri.

Parameterisasi memakai variance targeting: omega dipaksa = s2 * (1-alpha-beta)
dengan s2 varians sampel. Jadi yang diestimasi hanya tiga parameter
(alpha, beta, nu), bukan empat. Alasannya stabilitas: omega bebas sering
menempel di batas pada sampel beberapa ratus observasi seperti milik kita, dan
varians tak-syarat model lalu melayang jauh dari varians data.
"""

import math
import random

MAX_ITER = 2000
TOL = 1e-10
NU_MIN = 2.1          # nu <= 2 berarti varians tak hingga
EPS = 1e-12


# --- distribusi Student-t ---------------------------------------------------

def _betacf(a, b, x):
    """Fraksi berlanjut untuk fungsi beta tak lengkap (metode Lentz)."""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-16:
            break
    return h


def betai(a, b, x):
    """Fungsi beta tak lengkap teregularisasi I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
             + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(x, nu):
    """CDF Student-t baku (bukan yang distandarkan ke varians satu)."""
    p = 0.5 * betai(nu / 2.0, 0.5, nu / (nu + x * x))
    return p if x <= 0 else 1.0 - p


def t_ppf(q, nu):
    """Kuantil Student-t baku. Bisection: monoton, jadi selalu konvergen."""
    if not 0.0 < q < 1.0:
        raise ValueError("q harus di (0,1), diberi %r" % (q,))
    lo, hi = -1e3, 1e3
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, nu) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi)


def t_ppf_unit(q, nu):
    """Kuantil Student-t yang distandarkan ke varians satu.

    Inilah yang dipakai untuk interval: sigma dari GARCH sudah berupa simpangan
    baku, jadi inovasinya harus bervarians satu. Memakai t_ppf langsung akan
    melebarkan interval dengan faktor sqrt(nu/(nu-2)) tanpa alasan.
    """
    return t_ppf(q, nu) * math.sqrt((nu - 2.0) / nu)


def norm_ppf(q):
    """Kuantil normal baku. Bisection atas erf; dipakai interval baseline."""
    if not 0.0 < q < 1.0:
        raise ValueError("q harus di (0,1), diberi %r" % (q,))
    lo, hi = -40.0, 40.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if 0.5 * (1.0 + math.erf(mid / math.sqrt(2.0))) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return 0.5 * (lo + hi)


def interval_fhs(params, last_price, h, level=0.95, paths=1000, seed=0,
                 drift=None):
    """Rentang harga lewat filtered historical simulation.

    Inovasi diambil dengan pengembalian dari residual terstandar model, bukan
    dari Student-t. Alasannya empiris, dan penting: harga emas fisik sering
    DITAHAN sehari penuh, sehingga 11%-22% return hariannya tepat nol. Itu
    bukan distribusi kontinu. MLE Student-t menanggapi lonjakan di nol itu
    dengan nu yang sangat rendah (2,7-3,3), dan t terstandar dengan nu sekecil
    itu punya kuantil TENGAH yang lebih sempit daripada normal. Hasilnya
    interval 80% yang jauh terlalu sempit. Residual empiris membawa lonjakan
    nol itu apa adanya.

    Jalur disimulasikan, bukan diskalakan sqrt(h), supaya umpan balik
    volatilitas GARCH ikut terbawa ke horizon lebih panjang.

    seed tetap: laporan yang dijalankan ulang harus menghasilkan angka sama.
    """
    z = params["z"]
    if not z:
        raise ValueError("tidak ada residual terstandar")
    mu = params["mu"] if drift is None else drift
    alpha, beta, omega = params["alpha"], params["beta"], params["omega"]
    rnd = random.Random(seed)
    nz = len(z)
    sims = []
    for _ in range(paths):
        v, total = params["next_var"], 0.0
        for _k in range(h):
            e = math.sqrt(v) * z[rnd.randrange(nz)]
            total += mu + e
            v = omega + alpha * e * e + beta * v
        sims.append(total)
    sims.sort()
    tail = (1.0 - level) / 2.0

    def q(p):
        i = int(round(p * (len(sims) - 1)))
        return sims[min(len(sims) - 1, max(0, i))]

    return (last_price * (1.0 + q(tail)),
            last_price * (1.0 + mu * h),
            last_price * (1.0 + q(1.0 - tail)))


def filter_var(params, returns):
    """sigma^2 satu langkah ke depan untuk `returns`, dengan parameter tetap.

    Dipakai walk-forward: GARCH tidak dipasang ulang pada setiap origin karena
    biayanya, tetapi varians bersyaratnya HARUS dijalankan maju sampai origin.
    Memakai next_var dari saat pemasangan akan membekukan volatilitas selama
    puluhan hari dan membuat cakupan intervalnya tidak berarti.
    """
    mu, s2 = params["mu"], params["s2"]
    eps = [r - mu for r in returns]
    var, nxt = _variances(eps, params["alpha"], params["beta"], s2)
    out = dict(params)
    out["next_var"] = nxt
    out["z"] = [e / math.sqrt(v) for e, v in zip(eps, var) if v > EPS]
    return out


def t_logpdf_unit(z, nu):
    """log pdf Student-t bervarians satu."""
    return (math.lgamma((nu + 1.0) / 2.0) - math.lgamma(nu / 2.0)
            - 0.5 * math.log((nu - 2.0) * math.pi)
            - (nu + 1.0) / 2.0 * math.log1p(z * z / (nu - 2.0)))


# --- Nelder-Mead ------------------------------------------------------------

def nelder_mead(f, x0, step=0.5, max_iter=MAX_ITER, tol=TOL):
    """Minimasi tanpa turunan. Kembalikan (x_terbaik, f_terbaik)."""
    n = len(x0)
    pts = [list(x0)]
    for i in range(n):
        p = list(x0)
        p[i] += step
        pts.append(p)
    vals = [f(p) for p in pts]
    for _ in range(max_iter):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts = [pts[i] for i in order]
        vals = [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol * (abs(vals[0]) + tol):
            break
        centroid = [sum(p[i] for p in pts[:-1]) / n for i in range(n)]

        def move(coef):
            return [centroid[i] + coef * (pts[-1][i] - centroid[i])
                    for i in range(n)]

        xr = move(-1.0)                      # refleksi
        fr = f(xr)
        if fr < vals[0]:
            xe = move(-2.0)                  # ekspansi
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = move(0.5)                   # kontraksi
            fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:                            # penyusutan
                for i in range(1, n + 1):
                    pts[i] = [pts[0][j] + 0.5 * (pts[i][j] - pts[0][j])
                              for j in range(n)]
                    vals[i] = f(pts[i])
    best = min(range(n + 1), key=lambda i: vals[i])
    return pts[best], vals[best]


# --- model ------------------------------------------------------------------

def _sigmoid(x):
    if x < -500:
        return 0.0
    if x > 500:
        return 1.0
    return 1.0 / (1.0 + math.exp(-x))


def _unpack(theta):
    """(alpha, beta, nu) dari parameter tak terbatas.

    persistence = alpha+beta dipaksa < 1 lewat sigmoid, dan bagian alpha-nya
    lewat sigmoid kedua. Tanpa transformasi ini Nelder-Mead akan melangkah ke
    alpha+beta >= 1, yang membuat varians tak-syarat negatif.
    """
    pers = 0.9995 * _sigmoid(theta[0])
    share = _sigmoid(theta[1])
    nu = NU_MIN + math.exp(min(theta[2], 50.0))
    return pers * share, pers * (1.0 - share), nu


def _variances(eps, alpha, beta, s2):
    """Jalur sigma^2 bersyarat. s2 = varians sampel (variance targeting)."""
    omega = s2 * (1.0 - alpha - beta)
    out, v = [], s2
    for e in eps:
        out.append(v)
        v = omega + alpha * e * e + beta * v
    return out, v           # v = sigma^2 untuk satu langkah ke depan


def _neg_loglik(theta, eps, s2):
    alpha, beta, nu = _unpack(theta)
    var, _ = _variances(eps, alpha, beta, s2)
    total = 0.0
    for e, v in zip(eps, var):
        if v <= EPS:
            return 1e12
        sd = math.sqrt(v)
        total += t_logpdf_unit(e / sd, nu) - math.log(sd)
    if not math.isfinite(total):
        return 1e12
    return -total


def fit(returns):
    """Estimasi GARCH(1,1)-t. Kembalikan dict parameter dan keadaan akhir.

    returns: daftar return harian (bukan harga). Rata-ratanya dipakai sebagai
    mu dan dibuang dari residual.
    """
    n = len(returns)
    if n < 30:
        raise ValueError("butuh minimal 30 return, diberi %d" % n)
    mu = sum(returns) / n
    eps = [r - mu for r in returns]
    s2 = sum(e * e for e in eps) / n
    if s2 <= EPS:
        raise ValueError("varians sampel nol")

    # Titik awal dari nilai yang lazim untuk data harian keuangan:
    # alpha 0,08, beta 0,90, nu 6. Dua titik awal dicoba lalu diambil yang
    # likelihood-nya lebih tinggi, karena simpleks bisa berhenti di tepi.
    best = None
    for start in ([4.0, -2.4, 1.4], [1.0, -1.0, 2.0]):
        theta, nll = nelder_mead(lambda t: _neg_loglik(t, eps, s2), start)
        if best is None or nll < best[1]:
            best = (theta, nll)
    alpha, beta, nu = _unpack(best[0])
    var, next_var = _variances(eps, alpha, beta, s2)
    # Residual terstandar. Dipakai filtered historical simulation, yang tidak
    # mengandaikan bentuk distribusi apa pun.
    z = [e / math.sqrt(v) for e, v in zip(eps, var) if v > EPS]
    return {"mu": mu, "alpha": alpha, "beta": beta, "nu": nu,
            "omega": s2 * (1.0 - alpha - beta), "s2": s2,
            "next_var": next_var, "nll": best[1], "n": n,
            "persistence": alpha + beta, "z": z}


def forecast_var(params, h):
    """Varians return kumulatif h hari ke depan.

    E[sigma^2_{t+k}] = s2 + (alpha+beta)^(k-1) * (sigma^2_{t+1} - s2), lalu
    dijumlahkan k=1..h. Penjumlahan ini mengasumsikan return tidak berkorelasi
    antar hari, yang konsisten dengan temuan random walk di BASELINE.md.
    """
    s2 = params["s2"]
    pers = params["persistence"]
    v1 = params["next_var"]
    total, term = 0.0, v1
    for _ in range(h):
        total += term
        term = s2 + pers * (term - s2)
    return total


def interval(params, last_price, h, level=0.95, drift=None):
    """Rentang harga h hari ke depan. Kembalikan (bawah, titik, atas).

    Titik tengahnya naif+drift (§9.3 butir 1). drift=None memakai mu dari
    model, yaitu rata-rata return data latih.

    PENDEKATAN YANG PERLU DISADARI: jumlah h inovasi Student-t bukan Student-t.
    Kuantil t dipakai apa adanya karena itu praktik standar dan karena yang
    diuji adalah cakupan empirisnya (lihat laporan cakupan), bukan ketepatan
    bentuk distribusinya.
    """
    mu = params["mu"] if drift is None else drift
    sd = math.sqrt(forecast_var(params, h))
    q = t_ppf_unit(0.5 + level / 2.0, params["nu"])
    center = last_price * (1.0 + mu * h)
    half = last_price * q * sd
    return center - half, center, center + half
