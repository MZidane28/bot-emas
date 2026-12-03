#!/usr/bin/env python3
"""Backfill riwayat harga logam mulia dari halaman harian harga-emas.org.

Tersedia 1.378 halaman harian, 22 Februari 2023 sampai sekarang (PRD §5.4).
Dijalankan SEKALI untuk mengisi riwayat; setelah itu collect.py cukup mengambil
satu halaman per hari.

Etika pengambilan: ada jeda antar permintaan, dan hanya tanggal yang belum ada
di basis data yang diambil. Menjalankan ulang skrip ini tidak mengambil ulang
tanggal yang sudah tersimpan.

Pemakaian:
    python3 backfill.py                      # semua tanggal yang belum ada
    python3 backfill.py --from 2026-01-01    # mulai dari tanggal tertentu
    python3 backfill.py --limit 50           # berhenti setelah 50 halaman
    python3 backfill.py --delay 2.0          # jeda antar permintaan, detik
"""

import sys
import time
from datetime import date, datetime, timedelta

import sources
import store

FIRST_DAY = date(2023, 2, 22)   # halaman tertua yang terdaftar di sitemap
DEFAULT_DELAY = 1.5


def _arg(argv, name, cast, default):
    if name in argv:
        return cast(argv[argv.index(name) + 1])
    return default


def backfill(conn, start=FIRST_DAY, end=None, limit=None, delay=DEFAULT_DELAY):
    # Halaman riwayat untuk hari ini membalas HTTP 307, jadi berhenti di kemarin.
    end = end or (date.today() - timedelta(days=1))
    todo = store.missing_dates(conn, start, end)
    if limit:
        todo = todo[:limit]
    if not todo:
        print("tidak ada tanggal yang perlu diambil")
        return 0, 0

    print("akan mengambil %d halaman, %s sampai %s, jeda %.1fs"
          % (len(todo), todo[0], todo[-1], delay))
    ok = fail = 0
    for i, d in enumerate(todo, 1):
        try:
            # current=False: data lampau memang tua, jangan ditandai basi.
            rows = sources.fetch_lm(date=d)
            saved, flagged = store.save(conn, rows, current=False)
            ok += 1
            if i % 25 == 0 or i == len(todo):
                print("  [%d/%d] %s -> %d baris" % (i, len(todo), d, saved))
        except sources.FetchError as e:
            fail += 1
            print("  [%d/%d] %s GAGAL: %s" % (i, len(todo), d, e))
            # Beberapa tanggal memang tidak punya halaman. Lanjut, jangan berhenti.
        if i < len(todo):
            time.sleep(delay)
    print("selesai: %d berhasil, %d gagal" % (ok, fail))
    return ok, fail


def main(argv):
    conn = store.connect()
    start = _arg(argv, "--from",
                 lambda s: datetime.strptime(s, "%Y-%m-%d").date(), FIRST_DAY)
    end = _arg(argv, "--to",
               lambda s: datetime.strptime(s, "%Y-%m-%d").date(), None)
    limit = _arg(argv, "--limit", int, None)
    delay = _arg(argv, "--delay", float, DEFAULT_DELAY)
    ok, fail = backfill(conn, start=start, end=end, limit=limit, delay=delay)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
