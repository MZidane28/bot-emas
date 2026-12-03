"""Penyimpanan dan pemeriksaan integritas (PRD.md §7, §8.2).

Sumber kebenarannya adalah `data/observations.csv`, berkas teks yang hanya
ditambah di akhir. SQLite dipakai sebagai indeks dalam memori untuk kueri, dan
dibangun ulang dari CSV setiap kali program jalan.

Alasannya git. Basis data SQLite berukuran megabyte dan berbentuk biner,
sehingga git menyimpan blob baru utuh setiap commit. Dengan siklus 15 menit itu
berarti sekitar 2.880 commit per bulan dikali ukuran penuh basis data, yaitu
pertumbuhan repo dalam hitungan gigabyte per bulan. Teks yang hanya ditambah di
akhir membuat git menyimpan selisihnya saja, sekitar belasan kilobyte per hari.
"""

import csv
import io
import math
import os
import re
import sqlite3
from datetime import date, datetime, timedelta

CSV_PATH = os.path.join("data", "observations.csv")
DB_PATH = "gold.db"

CSV_FIELDS = ["ts_utc", "obs_date", "source", "metric", "unit_gram", "value",
              "currency", "stale_flag", "raw_ok", "note"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
  id         INTEGER PRIMARY KEY,
  ts_utc     TEXT    NOT NULL,
  obs_date   TEXT,
  source     TEXT    NOT NULL,
  metric     TEXT    NOT NULL,
  unit_gram  REAL,
  value      REAL    NOT NULL,
  currency   TEXT    NOT NULL,
  stale_flag INTEGER NOT NULL DEFAULT 0,
  raw_ok     INTEGER NOT NULL DEFAULT 1,
  note       TEXT
);

-- Dedupe hanya berlaku untuk seri harian. Di SQLite dua NULL dianggap berbeda
-- dalam indeks UNIQUE, jadi baris spot dan kurs (obs_date NULL) tetap tersimpan
-- setiap tick, sementara harga harian tidak terduplikasi saat backfill diulang.
CREATE UNIQUE INDEX IF NOT EXISTS ux_daily
  ON observations (metric, unit_gram, obs_date, source);

CREATE INDEX IF NOT EXISTS ix_metric_ts ON observations (metric, ts_utc);
"""

# Rentang kewajaran. Nilai di luar ini hampir pasti berarti parser rusak,
# bukan pasar bergerak.
RANGES = {
    "spot_xauusd": (200.0, 20000.0),      # USD per troy ounce
    "usdidr": (5000.0, 50000.0),          # IDR per USD
    "lm_pegadaian": (500000.0, 20000000.0),  # IDR per gram
    "lm_antam": (500000.0, 20000000.0),
    "pluang": (500000.0, 20000000.0),
}
JUMP_LIMIT = 0.10        # ambang untuk jarak satu hari
JUMP_LIMIT_MAX = 0.60    # batas atas, supaya jeda bertahun tidak melumpuhkan pemeriksaan
RATE_SPREAD_LIMIT = 0.01  # selisih antar sumber kurs >1% berarti satu sumber rusak
STALE_AFTER_DAYS = 1


def connect(path=":memory:", csv_path=CSV_PATH):
    """Basis data siap pakai, dimuat dari CSV.

    path=":memory:" adalah jalur normal. Beri jalur berkas hanya bila ingin
    salinan di disk untuk analisis manual; salinan itu turunan dan diabaikan
    git.
    """
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    if csv_path:
        load_csv(conn, csv_path)
    return conn


def load_csv(conn, csv_path=CSV_PATH):
    """Muat CSV ke dalam basis data. Mengembalikan jumlah baris."""
    if not os.path.exists(csv_path):
        return 0
    n = 0
    with io.open(csv_path, encoding="utf-8", newline="") as f:
        rows = []
        for r in csv.DictReader(f):
            rows.append((
                r["ts_utc"], r["obs_date"] or None, r["source"], r["metric"],
                float(r["unit_gram"]) if r["unit_gram"] else None,
                float(r["value"]), r["currency"],
                int(r["stale_flag"]), int(r["raw_ok"]), r["note"] or None,
            ))
            n += 1
        conn.executemany(
            "INSERT OR IGNORE INTO observations"
            " (ts_utc, obs_date, source, metric, unit_gram, value, currency,"
            "  stale_flag, raw_ok, note) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return n


def append_csv(rows, csv_path=CSV_PATH):
    """Tambahkan baris ke akhir CSV. Header ditulis sekali saja."""
    if not rows:
        return
    folder = os.path.dirname(csv_path)
    if folder:
        try:
            os.makedirs(folder)
        except OSError:
            pass
    new = not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0
    with io.open(csv_path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow(r)


def write_csv(conn, csv_path=CSV_PATH):
    """Tulis ulang seluruh CSV dari basis data, urut tanggal.

    Dipakai setelah revalidasi, karena revalidasi mengubah kolom raw_ok,
    stale_flag dan note pada baris yang sudah ada. Ini satu-satunya operasi yang
    menulis ulang seluruh berkas.
    """
    rows = conn.execute(
        "SELECT %s FROM observations ORDER BY COALESCE(obs_date,''), ts_utc, id"
        % ", ".join(CSV_FIELDS)).fetchall()
    folder = os.path.dirname(csv_path)
    if folder:
        try:
            os.makedirs(folder)
        except OSError:
            pass
    with io.open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_FIELDS)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
    return len(rows)


def last_value(conn, metric, unit_gram=None):
    """Pengamatan terakhir menurut waktu penyimpanan. Untuk seri tick."""
    row = conn.execute(
        "SELECT value FROM observations"
        " WHERE metric=? AND raw_ok=1 AND (unit_gram IS ? OR unit_gram=?)"
        " ORDER BY ts_utc DESC, id DESC LIMIT 1",
        (metric, unit_gram, unit_gram),
    ).fetchone()
    return row[0] if row else None


def previous_value(conn, obs):
    """Pembanding yang benar untuk pemeriksaan lompatan.

    Untuk seri harian, pembandingnya adalah hari kalender sebelumnya, BUKAN
    baris yang terakhir disimpan. Membandingkan ke urutan penyimpanan membuat
    setiap baris backfill dibandingkan ke harga hari ini: selisih satu setengah
    tahun kenaikan emas terbaca sebagai "lompatan", dan sekitar 20% seri
    tertandai rusak padahal datanya benar.

    Untuk seri tick (obs_date kosong), urutan penyimpanan justru yang benar.
    """
    if not obs.obs_date:
        return last_value(conn, obs.metric, obs.unit_gram)
    row = conn.execute(
        "SELECT value, obs_date FROM observations"
        " WHERE metric=? AND (unit_gram IS ? OR unit_gram=?)"
        "   AND obs_date < ? AND raw_ok=1"
        " ORDER BY obs_date DESC LIMIT 1",
        (obs.metric, obs.unit_gram, obs.unit_gram, obs.obs_date),
    ).fetchone()
    if not row:
        return None
    gap = (datetime.strptime(obs.obs_date, "%Y-%m-%d").date()
           - datetime.strptime(row[1], "%Y-%m-%d").date()).days
    return (row[0], max(gap, 1))


def jump_limit(gap_days):
    """Ambang lompatan untuk jarak sekian hari.

    Diskalakan dengan akar jarak hari, bukan tetap. Emas berperilaku mendekati
    random walk (lihat LITERATURE.md), sehingga simpangan tumbuh kira-kira
    sebanding akar waktu. Ambang tetap 10% akan menandai setiap jeda panjang
    sebagai kerusakan: data kita bolong di 2023, dan jeda 17 bulan antar dua
    pengamatan berurutan memang menghasilkan selisih puluhan persen yang nyata.
    """
    return min(JUMP_LIMIT * math.sqrt(gap_days), JUMP_LIMIT_MAX)


def check(conn, obs, current=True):
    """Kembalikan (raw_ok, stale_flag, catatan).

    Nilai yang gagal pemeriksaan tetap disimpan dengan raw_ok=0, supaya
    kerusakan parser dapat diselidiki belakangan. Yang tidak boleh terjadi
    adalah nilai itu dipakai sebagai harga sekarang atau memicu notifikasi harga.

    current=False dipakai backfill: di sana data lampau memang tua, jadi
    pemeriksaan umur dimatikan agar tidak menandai seluruh riwayat.
    """
    value_problems = []
    lo, hi = RANGES.get(obs.metric, (None, None))
    if lo is not None and not (lo <= obs.value <= hi):
        value_problems.append("di luar rentang wajar %.0f-%.0f" % (lo, hi))

    found = previous_value(conn, obs)
    if isinstance(found, tuple):
        prev, gap = found
    else:
        prev, gap = found, 1
    if prev and prev > 0:
        move = abs(obs.value - prev) / prev
        limit = jump_limit(gap)
        if move > limit:
            value_problems.append(
                "lompatan %.1f%% dari %.2f dalam %d hari (ambang %.1f%%)"
                % (move * 100, prev, gap, limit * 100))

    # Umur data ditandai terpisah: data lama belum tentu salah, hanya tidak
    # boleh dipakai sebagai harga sekarang.
    stale, stale_note = 0, []

    # Kolom yang berhenti diperbarui. Diperiksa dari stempel yang ditulis situs
    # terhadap tanggal yang kita anggap berlaku, dan SELALU diperiksa, juga saat
    # current=False: kolom basi adalah fakta sumber, bukan soal kebaruan data.
    # Inilah yang menangkap kolom Antam yang berhenti di 23 Oktober 2026
    # sementara kolom Pegadaian di sebelahnya tetap harian.
    stamp = re.search(r"stempel (\d{4}-\d{2}-\d{2})", obs.note or "")
    if stamp and obs.obs_date:
        lag = (datetime.strptime(obs.obs_date, "%Y-%m-%d").date()
               - datetime.strptime(stamp.group(1), "%Y-%m-%d").date()).days
        if lag > 1:
            stale = 1
            stale_note.append("KOLOM BASI: tertinggal %d hari" % lag)

    if current and obs.obs_date:
        age = (date.today() - datetime.strptime(obs.obs_date, "%Y-%m-%d").date()).days
        if age > STALE_AFTER_DAYS:
            stale = 1
            stale_note.append("umur data %d hari" % age)

    parts = [p for p in [obs.note] if p] + value_problems + stale_note
    return (0 if value_problems else 1, stale, " | ".join(parts))


def save(conn, observations, current=True, csv_path=CSV_PATH):
    """Simpan pengamatan. Kembalikan (jumlah_tersimpan, jumlah_ditandai).

    Deteksi lompatan membandingkan ke pengamatan terakhir menurut ts_utc, yaitu
    urutan penyimpanan. Karena itu backfill harus berjalan dari tanggal tertua
    ke terbaru, supaya perbandingannya tetap berarti.
    """
    saved = flagged = 0
    fresh = []
    for obs in observations:
        raw_ok, stale, note = check(conn, obs, current=current)
        try:
            conn.execute(
                "INSERT INTO observations"
                " (ts_utc, obs_date, source, metric, unit_gram, value, currency,"
                "  stale_flag, raw_ok, note)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (obs.ts_utc, obs.obs_date, obs.source, obs.metric, obs.unit_gram,
                 obs.value, obs.currency, stale, raw_ok, note or None),
            )
            saved += 1
            if not raw_ok or stale:
                flagged += 1
            fresh.append({
                "ts_utc": obs.ts_utc, "obs_date": obs.obs_date or "",
                "source": obs.source, "metric": obs.metric,
                "unit_gram": "" if obs.unit_gram is None else obs.unit_gram,
                "value": obs.value, "currency": obs.currency,
                "stale_flag": stale, "raw_ok": raw_ok, "note": note or "",
            })
        except sqlite3.IntegrityError:
            pass  # sudah ada: backfill idempoten
    conn.commit()
    if fresh and csv_path:
        append_csv(fresh, csv_path)
    return saved, flagged


def revalidate(conn):
    """Hitung ulang raw_ok, stale_flag dan catatan untuk seluruh baris harian.

    Diperlukan setelah aturan validasi berubah, atau setelah backfill yang
    menyimpan baris di luar urutan tanggal. Diproses menurut obs_date supaya
    pemeriksaan lompatan memakai pembanding yang benar.
    """
    import sources  # impor lokal: store tidak perlu bergantung ke sources

    rows = conn.execute(
        "SELECT id, ts_utc, obs_date, source, metric, unit_gram, value,"
        "       currency, note FROM observations"
        " WHERE obs_date IS NOT NULL ORDER BY obs_date, metric, unit_gram"
    ).fetchall()

    # Catatan lama memuat hasil pemeriksaan sebelumnya. Hanya bagian pertama,
    # yaitu stempel dari situs, yang merupakan fakta sumber dan layak disimpan.
    changed = 0
    for rid, ts, od, src, metric, unit, value, cur, note in rows:
        base = (note or "").split(" | ")[0]
        if not base.startswith("stempel"):
            base = ""
        obs = sources.Obs(ts, od, src, metric, unit, value, cur, base or None)
        raw_ok, stale, new_note = check(conn, obs, current=False)
        conn.execute(
            "UPDATE observations SET raw_ok=?, stale_flag=?, note=? WHERE id=?",
            (raw_ok, stale, new_note or None, rid))
        changed += 1
    conn.commit()
    return changed


def rate_spread_ok(rates):
    """True bila sumber-sumber kurs saling sepakat dalam RATE_SPREAD_LIMIT."""
    values = [r.value for r in rates]
    if len(values) < 2:
        return True
    return (max(values) - min(values)) / min(values) <= RATE_SPREAD_LIMIT


def missing_dates(conn, start, end):
    """Tanggal yang belum punya data apa pun, untuk dipakai backfill.

    Penandanya keberadaan baris apa pun pada tanggal itu, bukan satu metrik
    tertentu. Tidak ada satu kolom pun yang ada di semua halaman: Pluang hilang
    pada 29 Juli 2026, sedangkan Logam Mulia tidak ada sepanjang 2023. Penanda
    per metrik membuat tanggal-tanggal itu dianggap belum diambil selamanya,
    lalu diambil ulang setiap kali backfill dijalankan.
    """
    have = {r[0] for r in conn.execute(
        "SELECT DISTINCT obs_date FROM observations WHERE obs_date IS NOT NULL")}
    out, d = [], start
    while d <= end:
        if d.strftime("%Y-%m-%d") not in have:
            out.append(d)
        d += timedelta(days=1)
    return out
