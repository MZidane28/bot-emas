"""Pengambilan dan penguraian harga emas dari sumber publik.

Semua sumber di sini sudah diuji hidup pada 3 Desember 2026; lihat PRD.md §14-15.
Tidak ada dependensi di luar standard library, supaya bot bisa jalan di runner
GitHub Actions kosong tanpa langkah install.
"""

import json
import re
import urllib.error
import urllib.request
from collections import namedtuple
from datetime import datetime, timezone

# Ejaan bulan milik harga-emas.org, BUKAN ejaan Indonesia yang benar.
# "Febuari" memang salah tulis di situs itu; memakai "Februari" menghasilkan 404
# dan akan menghilangkan seluruh bulan Februari dari data latih.
MONTHS_ID = [
    "Januari", "Febuari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

USER_AGENT = "BotEmas/1.0 (personal gold price monitor)"
TIMEOUT = 30

SPOT_URL = "https://api.gold-api.com/price/XAU"
RATE_URLS = [
    ("fxratesapi", "https://api.fxratesapi.com/latest?base=USD&currencies=IDR"),
    ("open.er-api", "https://open.er-api.com/v6/latest/USD"),
]
HOME_URL = "https://harga-emas.org/"
HISTORY_URL = "https://harga-emas.org/history-harga/{year}/{month}/{day:02d}"

# Satu pengamatan. obs_date diisi hanya untuk seri harian (harga logam mulia);
# untuk spot dan kurs dibiarkan None, karena tiap tick disimpan sendiri.
Obs = namedtuple(
    "Obs",
    "ts_utc obs_date source metric unit_gram value currency note",
)


class FetchError(Exception):
    """Pengambilan data gagal. Dipakai pemanggil untuk memicu notifikasi kesehatan."""


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise FetchError("%s -> HTTP %s" % (url, r.status))
            return r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise FetchError("%s -> HTTP %s" % (url, e.code))
    except Exception as e:
        raise FetchError("%s -> %s" % (url, e))


def _rupiah(text):
    """'Rp2.290.144.000' -> 2290144000.0 ; kembalikan None bila bukan angka."""
    t = re.sub(r"[^\d]", "", text or "")
    return float(t) if t else None


# --- spot dan kurs ---------------------------------------------------------

def fetch_spot():
    """Harga spot emas USD per troy ounce."""
    d = json.loads(_get(SPOT_URL))
    value = d.get("price")
    if not isinstance(value, (int, float)):
        raise FetchError("gold-api: field 'price' tidak berupa angka: %r" % (value,))
    return Obs(_now(), None, "gold-api", "spot_xauusd", None,
               float(value), "USD", d.get("updatedAt"))


def fetch_rates():
    """Kurs USD/IDR dari setiap sumber yang berhasil.

    Mengembalikan daftar, bukan satu nilai, supaya pemanggil dapat
    membandingkan antar sumber (PRD §15.2: selisih >1% berarti salah satu rusak).
    """
    out, errors = [], []
    for name, url in RATE_URLS:
        try:
            d = json.loads(_get(url))
            value = (d.get("rates") or {}).get("IDR")
            if not isinstance(value, (int, float)):
                raise FetchError("%s: rates.IDR tidak berupa angka" % name)
            stamp = d.get("date") or d.get("time_last_update_utc")
            out.append(Obs(_now(), None, name, "usdidr", None,
                           float(value), "IDR", str(stamp)))
        except FetchError as e:
            errors.append(str(e))
    if not out:
        raise FetchError("semua sumber kurs gagal: " + "; ".join(errors))
    return out


# --- harga logam mulia ------------------------------------------------------

def _tables(html):
    for m in re.finditer(r"<table.*?</table>", html, re.S):
        block = m.group(0)
        rows = []
        for rm in re.finditer(r"<tr.*?</tr>", block, re.S):
            cells = [
                re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip()
                for c in re.findall(r"<t[dh].*?</t[dh]>", rm.group(0), re.S)
            ]
            if cells:
                rows.append(cells)
        if rows:
            yield rows


def parse_ladder(html, column="Pegadaian"):
    """Ambil harga per gram untuk setiap ukuran batangan.

    Kolom dicari lewat teks headernya, bukan posisinya, karena tata letaknya
    berbeda antar halaman: homepage memakai 'Satuan | Antam | Pegadaian',
    sedangkan halaman riwayat memakai
    'Satuan | Harga Emas Logam Mulia Pegadaian | Harga Emas Pluang'.
    Mencari lewat header membuat satu parser melayani keduanya.

    Angka di tabel adalah harga total satu batangan, meski headernya menulis
    'per Gram'. Pembagian ke per-gram dilakukan di sini.
    """
    for rows in _tables(html):
        header = rows[0]
        if not any("Satuan" in c for c in header):
            continue
        idx = next((i for i, c in enumerate(header) if column.lower() in c.lower()), None)
        if idx is None:
            continue
        per_gram = {}
        for cells in rows[1:]:
            if len(cells) <= idx:
                continue
            grams = re.fullmatch(r"(\d+(?:[.,]\d+)?)", cells[0].strip())
            if not grams:
                continue
            g = float(grams.group(1).replace(",", "."))
            total = _rupiah(cells[idx])
            if g > 0 and total:
                per_gram[g] = total / g
        if per_gram:
            return per_gram
    raise FetchError("tabel harga dengan kolom %r tidak ditemukan" % column)


# Stempel tanggal memakai ejaan Indonesia yang benar, termasuk "Februari",
# berbeda dari ejaan di URL. Keduanya diterima.
_STAMP_MONTHS = {m.lower(): i + 1 for i, m in enumerate(MONTHS_ID)}
_STAMP_MONTHS["februari"] = 2


def parse_stamp(html, label="Pegadaian"):
    """Tanggal 'Update harga LM <label>' yang ditulis situs, sebagai date.

    Dipakai untuk mendeteksi kolom basi. Kolom Antam di homepage pernah
    tertinggal enam minggu sementara kolom Pegadaian tetap harian, jadi stempel
    ini bukan hiasan.

    Hanya pola tanggalnya yang ditangkap, bukan teks bebas sesudahnya: halaman
    ini aplikasi Next.js dan harganya juga tertanam di payload JSON, sehingga
    pencocokan yang longgar akan menyedot tanda kutip dan kurung sebagai
    bagian dari "tanggal".
    """
    m = re.search(
        r"Update harga(?: LM)? %s\s*:[^0-9]{0,30}(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})"
        % re.escape(label), html)
    if not m:
        return None
    month = _STAMP_MONTHS.get(m.group(2).lower())
    if not month:
        return None
    try:
        return datetime(int(m.group(3)), month, int(m.group(1))).date()
    except ValueError:
        return None


# Teks header -> nama metrik. Dicocokkan sebagai substring, karena homepage
# menulis "Antam" / "Pegadaian" sedangkan halaman riwayat menulis
# "Harga Emas Logam Mulia Antam" / "... Pegadaian" / "Harga Emas Pluang".
COLUMN_METRICS = [
    ("Pegadaian", "lm_pegadaian"),
    ("Antam", "lm_antam"),
    ("Pluang", "pluang"),
]


def parse_ladders(html):
    """Semua kolom harga yang ada di halaman, sebagai {metrik: {gram: per_gram}}.

    Kolom yang tersedia berbeda-beda menurut tanggal, jadi parser mengambil apa
    pun yang ada dan tidak menuntut kolom tertentu. Halaman 2023 sampai
    pertengahan 2025 hanya punya Pluang; kolom Logam Mulia Antam dan Pegadaian
    baru muncul sekitar Agustus 2025 dan sempat hilang di beberapa tanggal.
    """
    out = {}
    for label, metric in COLUMN_METRICS:
        try:
            out[metric] = parse_ladder(html, label)
        except FetchError:
            pass
    if not out:
        raise FetchError("tidak ada satu pun kolom harga yang dikenali")
    return out


def fetch_lm(date=None):
    """Harga logam mulia per gram.

    date=None mengambil harga hari ini dari homepage. Untuk tanggal lampau
    dipakai halaman riwayat harian. Halaman riwayat untuk hari ini sendiri
    membalas HTTP 307 ke indeks, jadi hari ini harus lewat homepage.

    Semua kolom yang ada di halaman itu diambil sekaligus dalam satu permintaan,
    supaya tidak perlu mengulang scraping bila kelak seri lain dibutuhkan.
    """
    if date is None:
        html = _get(HOME_URL)
        obs_date = datetime.now().strftime("%Y-%m-%d")
        source = "harga-emas.org/home"
    else:
        html = _get(HISTORY_URL.format(
            year=date.year, month=MONTHS_ID[date.month - 1], day=date.day))
        obs_date = date.strftime("%Y-%m-%d")
        source = "harga-emas.org/history"
    ladders = parse_ladders(html)
    ts = _now()

    out = []
    for label, metric in COLUMN_METRICS:
        if metric not in ladders:
            continue
        # Stempel dicatat apa adanya di sini. Perbandingannya terhadap tanggal
        # data dilakukan di store.check(), supaya revalidasi dapat
        # menghitungnya ulang tanpa mengambil halaman lagi.
        stamp = parse_stamp(html, label)
        note = "stempel %s" % (stamp.isoformat() if stamp else "tidak ada")
        out.extend(
            Obs(ts, obs_date, source, metric, g, v, "IDR", note)
            for g, v in sorted(ladders[metric].items())
        )
    return out
