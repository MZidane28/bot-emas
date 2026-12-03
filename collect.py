#!/usr/bin/env python3
"""Satu siklus pengambilan data: ambil, validasi, simpan. (PRD.md M1 / F1-F4)

Data tersimpan di data/observations.csv. gold.db hanya turunan untuk analisis
manual dan tidak masuk git; lihat store.py untuk alasannya.

Notifikasi Telegram ditangani notify.py (PRD §6).

Pemakaian:
    python3 collect.py              # spot + kurs, plus harga LM sekali sehari
    python3 collect.py --with-lm    # paksa ambil harga LM juga
    python3 collect.py --force-rate # abaikan jeda satu jam untuk kurs
    python3 collect.py --status     # ringkasan isi basis data
    python3 collect.py --revalidate # hitung ulang validasi seluruh baris harian
    python3 collect.py --rebuild-db # bangun gold.db dari CSV untuk analisis manual
    python3 collect.py --no-notify  # ambil data tanpa mengirim notifikasi
    python3 evaluate.py             # evaluasi baseline ramalan (PRD §9)
"""

import sys
import time
from datetime import date, datetime, timedelta, timezone

# Kurs diambil paling sering sekali per jam. Kuota free tier fxratesapi
# dilaporkan 1.000 permintaan/bulan, sementara siklus 15 menit akan memakai
# 2.880. Lihat PRD §8.1. Pembaruan sumbernya sendiri bergranularitas satu menit,
# jadi memanggil lebih sering tidak memberi data baru.
RATE_MIN_INTERVAL = timedelta(minutes=55)

# Susulan riwayat. collect.py hanya pernah mengambil halaman hari ini, jadi
# setiap kali workflow mati beberapa hari, hari-hari itu berlubang selamanya.
# Tiap siklus memeriksa seminggu terakhir dan mengambil paling banyak tiga
# halaman yang belum ada. Dalam keadaan normal daftarnya kosong dan tidak ada
# permintaan tambahan sama sekali.
CATCHUP_DAYS = 7
CATCHUP_MAX_PAGES = 3
CATCHUP_DELAY = 1.5

import notify
import sources
import store


def _lm_already_today(conn):
    today = date.today().strftime("%Y-%m-%d")
    row = conn.execute(
        "SELECT 1 FROM observations WHERE metric LIKE 'lm_%' AND obs_date=?"
        " AND raw_ok=1 LIMIT 1", (today,)).fetchone()
    return row is not None


def _rate_fetched_recently(conn):
    row = conn.execute(
        "SELECT ts_utc FROM observations WHERE metric='usdidr'"
        " ORDER BY ts_utc DESC LIMIT 1").fetchone()
    if not row:
        return False
    try:
        last = datetime.fromisoformat(row[0])
    except ValueError:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - last < RATE_MIN_INTERVAL


def _collect_rates(conn, notes, failures, force, csv_path=store.CSV_PATH):
    if _rate_fetched_recently(conn) and not force:
        notes.append("kurs dilewati: belum satu jam sejak pengambilan terakhir")
        return
    try:
        rates = sources.fetch_rates()
        if not store.rate_spread_ok(rates):
            spread = ", ".join("%s=%.2f" % (r.source, r.value) for r in rates)
            # Tetap disimpan, tetapi ditandai: satu sumber hampir pasti rusak.
            rates = [r._replace(note="selisih antar sumber >1%% (%s)" % spread)
                     for r in rates]
            failures.append("kurs: sumber tidak sepakat (%s)" % spread)
        store.save(conn, rates, csv_path=csv_path)
        notes.append("kurs " + ", ".join(
            "%s=%.2f" % (r.source, r.value) for r in rates))
    except sources.FetchError as e:
        failures.append("kurs: %s" % e)


def _collect_lm(conn, notes, failures, csv_path=store.CSV_PATH):
    try:
        lm = sources.fetch_lm()
    except sources.FetchError as e:
        failures.append("LM: %s" % e)
        return
    saved, flagged = store.save(conn, lm, csv_path=csv_path)
    notes.append("harga harian: %d baris tersimpan, %d ditandai" % (saved, flagged))

    # Laporkan tiap kolom terpisah. Kolom yang tersedia berbeda menurut tanggal,
    # dan menggabungkannya akan menyembunyikan kolom yang hilang atau basi.
    by_metric = {}
    for o in lm:
        by_metric.setdefault(o.metric, {})[o.unit_gram] = o
    for metric in sorted(by_metric):
        rows = by_metric[metric]
        one = rows.get(1.0)
        kilo = rows.get(1000.0)
        notes.append("  %-13s 1g=%s 1000g=%s | %s" % (
            metric,
            "%.0f" % one.value if one else "-",
            "%.0f" % kilo.value if kilo else "-",
            (one or kilo or list(rows.values())[0]).note))


def _catchup(conn, notes, failures, csv_path=store.CSV_PATH):
    """Ambil tanggal yang terlewat dalam seminggu terakhir.

    csv_path dapat diarahkan. Tanpa itu, tes yang memanggil fungsi ini menulis
    ke data/observations.csv yang sesungguhnya; itu pernah terjadi dan
    menyuntik tiga baris palsu ke riwayat.
    """
    # Halaman riwayat untuk hari ini membalas HTTP 307, jadi berhenti di kemarin.
    end = date.today() - timedelta(days=1)
    todo = store.missing_dates(conn, end - timedelta(days=CATCHUP_DAYS - 1), end)
    if not todo:
        return
    todo = todo[:CATCHUP_MAX_PAGES]
    for i, d in enumerate(todo):
        if i:
            time.sleep(CATCHUP_DELAY)
        try:
            # current=False: data lampau memang tua, jangan ditandai basi.
            saved, flagged = store.save(conn, sources.fetch_lm(date=d),
                                        current=False, csv_path=csv_path)
            notes.append("susulan %s: %d baris tersimpan, %d ditandai"
                         % (d, saved, flagged))
        except sources.FetchError as e:
            failures.append("susulan %s: %s" % (d, e))


def run(conn, force_lm=False, force_rate=False, csv_path=store.CSV_PATH):
    """Jalankan satu siklus. Kembalikan (daftar_pesan, daftar_kegagalan)."""
    notes, failures = [], []

    # Spot: tiap siklus. Sumbernya tanpa batas kuota.
    try:
        obs = sources.fetch_spot()
        store.save(conn, [obs], csv_path=csv_path)
        notes.append("spot XAU/USD %.2f" % obs.value)
    except sources.FetchError as e:
        failures.append("spot: %s" % e)

    _collect_rates(conn, notes, failures, force_rate, csv_path)

    # Harga logam mulia: sekali sehari, karena memang hanya berubah sekali sehari.
    if force_lm or not _lm_already_today(conn):
        _collect_lm(conn, notes, failures, csv_path)

    _catchup(conn, notes, failures, csv_path)

    return notes, failures


def status(conn):
    """Ringkasan per metrik. Diringkas per metrik, bukan per ukuran batangan,
    karena satu hari harga menghasilkan 11 baris dan daftar mentahnya tak
    terbaca."""
    rows = conn.execute(
        "SELECT metric, COUNT(*), COUNT(DISTINCT unit_gram),"
        "       COUNT(DISTINCT obs_date), MIN(obs_date), MAX(obs_date),"
        "       SUM(raw_ok=0), SUM(stale_flag=1)"
        " FROM observations GROUP BY metric ORDER BY metric"
    ).fetchall()
    if not rows:
        print("basis data kosong")
        return
    print("%-13s %8s %7s %6s %12s %12s %6s %5s" % (
        "metric", "baris", "ukuran", "hari", "dari", "sampai", "rusak", "basi"))
    for m, n, units, days, lo, hi, bad, stale in rows:
        print("%-13s %8d %7d %6d %12s %12s %6d %5d" % (
            m, n, units, days, lo or "-", hi or "-", bad or 0, stale or 0))

    # Lubang pada seri harian penting: hari yang bolong berarti data latih
    # tidak utuh, dan itu harus terlihat tanpa harus membuka basis data.
    for metric in ("pluang", "lm_pegadaian"):
        row = conn.execute(
            "SELECT MIN(obs_date), MAX(obs_date), COUNT(DISTINCT obs_date)"
            " FROM observations WHERE metric=? AND unit_gram=1", (metric,)
        ).fetchone()
        if not row or not row[0]:
            continue
        lo = datetime.strptime(row[0], "%Y-%m-%d").date()
        hi = datetime.strptime(row[1], "%Y-%m-%d").date()
        span = (hi - lo).days + 1
        print("%-13s %d/%d hari terisi, %d bolong" % (
            metric, row[2], span, span - row[2]))


def main(argv):
    conn = store.connect()
    if "--status" in argv:
        status(conn)
        return 0
    if "--revalidate" in argv:
        n = store.revalidate(conn)
        # Revalidasi mengubah baris yang sudah ada, jadi CSV ditulis ulang.
        # Ini satu-satunya operasi yang tidak sekadar menambah di akhir.
        store.write_csv(conn)
        print("revalidasi %d baris, CSV ditulis ulang" % n)
        status(conn)
        return 0
    if "--rebuild-db" in argv:
        import os
        if os.path.exists(store.DB_PATH):
            os.remove(store.DB_PATH)
        disk = store.connect(store.DB_PATH)
        n = disk.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        print("%s dibangun dari CSV: %d baris" % (store.DB_PATH, n))
        return 0
    notes, failures = run(conn, force_lm="--with-lm" in argv,
                          force_rate="--force-rate" in argv)
    for n in notes:
        print("ok   :", n)
    for f in failures:
        print("GAGAL:", f)

    # Notifikasi dijalankan walau ada kegagalan: kegagalan berurutan justru
    # yang memicu notifikasi kesehatan (PRD §6.3).
    if "--no-notify" not in argv:
        for line in notify.run(conn, failures=failures):
            print("notif:", line)
    # Keluar bukan-nol bila semuanya gagal, supaya runner menandai siklus ini.
    return 1 if failures and not notes else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
