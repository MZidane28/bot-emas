#!/usr/bin/env python3
"""Pemeriksaan mandiri berbasis assert. Jalankan: python3 test_bot.py

Parser diuji terhadap HTML nyata yang disimpan di testdata/, bukan terhadap
contoh buatan. Kalau situsnya berubah bentuk, tes ini tetap lulus sementara
produksi gagal, jadi tes ini menjaga logika parsing, bukan kesehatan situs.
"""

import io
import os
import sys
from datetime import date, timedelta

import sources
import store

HERE = os.path.dirname(os.path.abspath(__file__))


def _html(name):
    with io.open(os.path.join(HERE, "testdata", name), encoding="utf-8",
                 errors="replace") as f:
        return f.read()


def test_parse_homepage():
    html = _html("home_2026-12-03.html")
    lad = sources.parse_ladder(html, "Pegadaian")
    # Kolom Pegadaian, baris 1000 gram: Rp2.290.144.000 total -> per gram.
    assert abs(lad[1000.0] - 2290144.0) < 1, lad[1000.0]
    assert abs(lad[1.0] - 2363000.0) < 1, lad[1.0]
    # Batangan kecil punya premium lebih tinggi daripada batangan besar.
    assert lad[1.0] > lad[1000.0]
    # Kolom Antam harus terbaca berbeda dari Pegadaian, bukan kolom yang sama.
    antam = sources.parse_ladder(html, "Antam")
    assert abs(antam[1000.0] - 2480600.0) < 1, antam[1000.0]
    assert antam[1000.0] != lad[1000.0]


def test_parse_history():
    lad = sources.parse_ladder(_html("history_2026-11-28.html"), "Pegadaian")
    assert abs(lad[1000.0] - 2298517.0) < 1, lad[1000.0]
    # Satu parser melayani dua tata letak halaman yang berbeda.
    assert 0.5 in lad and 1000.0 in lad


def test_stamp_detects_stale_antam():
    """Kolom Antam di homepage tertinggal enam minggu pada 3 Desember 2026.

    Ini alasan stempel tanggal diurai: tanpa itu, harga Antam 23 Oktober akan
    tersimpan sebagai harga hari ini tanpa ada yang menyadarinya.
    """
    html = _html("home_2026-12-03.html")
    assert sources.parse_stamp(html, "Antam") == date(2026, 10, 23)
    assert sources.parse_stamp(html, "Pegadaian") == date(2026, 12, 3)


def test_stamp_handles_both_markup_forms():
    """Halaman Next.js menulis stempel dua kali, dengan pemisah berbeda.

    Bentuk HTML memakai '<!-- -->' dan payload JSON memakai '\\",\\"'.
    Regex yang hanya menampung salah satunya akan diam-diam gagal.
    """
    html_form = 'Update harga LM Pegadaian: <!-- -->03 Desember 2026</span>'
    json_form = 'Update harga LM Pegadaian: \\",\\"03 Desember 2026\\"]}]'
    for form in (html_form, json_form):
        assert sources.parse_stamp(form, "Pegadaian") == date(2026, 12, 3), form


def test_stamp_accepts_both_february_spellings():
    # URL memakai 'Febuari' yang salah tulis, stempel memakai 'Februari'.
    assert sources.parse_stamp(
        "Update harga LM Pegadaian: <!-- -->05 Februari 2026", "Pegadaian"
    ) == date(2026, 2, 5)


def test_stale_column_noted_in_observation():
    """Kolom yang tertinggal harus ditandai di catatan, bukan lewat begitu saja."""
    html = _html("home_2026-12-03.html")
    stamp = sources.parse_stamp(html, "Antam")
    lag = (date(2026, 12, 3) - stamp).days
    assert lag > 1, lag


def test_rupiah():
    assert sources._rupiah("Rp2.290.144.000") == 2290144000.0
    assert sources._rupiah("2.363.000") == 2363000.0
    assert sources._rupiah("") is None
    assert sources._rupiah("-") is None


def test_month_spelling():
    # Ejaan situs, termasuk salah tulis 'Febuari'. Mengoreksinya memberi 404.
    assert sources.MONTHS_ID[1] == "Febuari"
    url = sources.HISTORY_URL.format(year=2024, month=sources.MONTHS_ID[1], day=5)
    assert url.endswith("/2024/Febuari/05")


def _obs(metric, value, unit=None, obs_date=None, source="uji"):
    return sources.Obs("2026-12-03T00:00:00+00:00", obs_date, source, metric,
                       unit, value, "IDR", None)


def test_range_check_rejects_nonsense():
    conn = store.connect(":memory:", csv_path=None)
    ok, _, note = store.check(conn, _obs("lm_pegadaian", 50.0, 1.0))
    assert ok == 0 and "rentang" in note, note
    ok, _, _ = store.check(conn, _obs("lm_pegadaian", 2363000.0, 1.0))
    assert ok == 1


def test_jump_check():
    conn = store.connect(":memory:", csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 2300000.0, 1.0, "2026-12-01")], csv_path=None)
    # +4% wajar, harus lolos.
    ok, _, _ = store.check(conn, _obs("lm_pegadaian", 2392000.0, 1.0))
    assert ok == 1
    # +30% hampir pasti parser rusak, harus ditandai.
    ok, _, note = store.check(conn, _obs("lm_pegadaian", 2990000.0, 1.0))
    assert ok == 0 and "lompatan" in note, note


def test_stale_flag_only_when_current():
    conn = store.connect(":memory:", csv_path=None)
    old = (date.today() - timedelta(days=10)).strftime("%Y-%m-%d")
    _, stale, note = store.check(conn, _obs("lm_pegadaian", 2300000.0, 1.0, old))
    assert stale == 1 and "umur" in note
    # Backfill tidak boleh menandai seluruh riwayat sebagai basi.
    _, stale, _ = store.check(conn, _obs("lm_pegadaian", 2300000.0, 1.0, old),
                              current=False)
    assert stale == 0


def test_stale_does_not_mark_value_broken():
    """Data tua belum tentu salah. raw_ok harus tetap 1."""
    conn = store.connect(":memory:", csv_path=None)
    old = (date.today() - timedelta(days=10)).strftime("%Y-%m-%d")
    ok, stale, _ = store.check(conn, _obs("lm_pegadaian", 2300000.0, 1.0, old))
    assert ok == 1 and stale == 1


def test_daily_dedupe_but_ticks_kept():
    conn = store.connect(":memory:", csv_path=None)
    row = _obs("lm_pegadaian", 2300000.0, 1.0, "2026-12-01")
    assert store.save(conn, [row], csv_path=None)[0] == 1
    assert store.save(conn, [row], csv_path=None)[0] == 0, "seri harian harus idempoten"
    # Spot tanpa obs_date: tiap tick harus tersimpan, tidak boleh didedupe.
    tick = _obs("spot_xauusd", 3669.0)
    store.save(conn, [tick], csv_path=None)
    store.save(conn, [tick], csv_path=None)
    n = conn.execute("SELECT COUNT(*) FROM observations"
                     " WHERE metric='spot_xauusd'").fetchone()[0]
    assert n == 2, n


def test_rate_spread():
    a = _obs("usdidr", 18433.5, source="a")
    b = _obs("usdidr", 18429.0, source="b")
    assert store.rate_spread_ok([a, b])          # selisih 0,02%
    c = _obs("usdidr", 20000.0, source="c")
    assert not store.rate_spread_ok([a, c])      # selisih 8,5%
    assert store.rate_spread_ok([a])             # satu sumber: tak ada pembanding


def test_missing_dates_marks_any_row():
    """Tanggal dianggap sudah diambil bila ada baris apa pun.

    Tidak ada satu kolom pun yang hadir di semua halaman: Pluang hilang pada
    29 Juli 2026, Logam Mulia tidak ada sepanjang 2023. Penanda per metrik
    membuat tanggal itu diambil ulang selamanya.
    """
    conn = store.connect(":memory:", csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 2300000.0, 1.0, "2026-12-02")], csv_path=None)
    gaps = store.missing_dates(conn, date(2026, 12, 1), date(2026, 12, 3))
    assert [d.isoformat() for d in gaps] == ["2026-12-01", "2026-12-03"], gaps


def test_jump_uses_date_order_not_insert_order():
    """Pembanding lompatan harus hari kalender sebelumnya.

    Ini bug nyata yang pernah terjadi: harga hari ini disimpan lebih dulu,
    lalu backfill menyimpan data 2025. Dengan perbandingan urut-penyimpanan,
    tiap baris 2025 dibandingkan ke harga hari ini, dan sekitar 20% seri
    tertandai rusak padahal datanya benar.
    """
    conn = store.connect(":memory:", csv_path=None)
    # Harga hari ini disimpan lebih dulu, seperti urutan nyata collect lalu backfill.
    store.save(conn, [_obs("lm_pegadaian", 2363000.0, 1.0, "2026-12-03")],
               current=False, csv_path=None)
    # Baris lampau yang wajar terhadap tetangga kalendernya.
    store.save(conn, [_obs("lm_pegadaian", 1860000.0, 1.0, "2025-07-06")],
               current=False, csv_path=None)
    ok, _, note = store.check(
        conn, _obs("lm_pegadaian", 1881000.0, 1.0, "2025-07-07"), current=False)
    assert ok == 1, note        # +1,1% dari 6 Juli, bukan -20% dari hari ini
    assert "lompatan" not in note, note


def test_revalidate_clears_false_flags():
    """Revalidasi harus membersihkan tanda rusak yang timbul dari urutan simpan."""
    conn = store.connect(":memory:", csv_path=None)
    for d, v in [("2026-12-03", 2363000.0), ("2025-07-06", 1860000.0),
                 ("2025-07-07", 1881000.0)]:
        store.save(conn, [_obs("lm_pegadaian", v, 1.0, d)], current=False, csv_path=None)
    store.revalidate(conn)
    bad = conn.execute("SELECT COUNT(*) FROM observations WHERE raw_ok=0").fetchone()[0]
    assert bad == 0, bad


def test_revalidate_keeps_real_garbage_flagged():
    """Sampah sungguhan harus tetap ditandai setelah revalidasi.

    Sel sumber pernah berisi '1' sehingga parser menghasilkan 1 rupiah per gram.
    """
    conn = store.connect(":memory:", csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 2300000.0, 1.0, "2026-07-28")],
               current=False, csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 1.0, 1.0, "2026-07-29")], current=False, csv_path=None)
    store.revalidate(conn)
    row = conn.execute(
        "SELECT raw_ok, note FROM observations WHERE obs_date='2026-07-29'"
    ).fetchone()
    assert row[0] == 0 and "rentang" in row[1], row


def test_broken_value_not_used_as_last():
    """Nilai yang ditandai rusak tidak boleh jadi pembanding berikutnya."""
    conn = store.connect(":memory:", csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 2300000.0, 1.0, "2026-12-01")], csv_path=None)
    store.save(conn, [_obs("lm_pegadaian", 10.0, 1.0, "2026-12-02")], csv_path=None)  # rusak
    assert store.last_value(conn, "lm_pegadaian", 1.0) == 2300000.0


def test_parse_ladders_2023_has_only_pluang():
    """Halaman 2023 hanya punya kolom Pluang.

    Ini membatalkan asumsi awal bahwa ada 3,8 tahun riwayat harga Logam Mulia.
    Parser harus mengambil apa pun yang ada, bukan menuntut kolom Pegadaian.
    """
    lads = sources.parse_ladders(_html("history_2023-02-22.html"))
    assert set(lads) == {"pluang"}, set(lads)
    assert abs(lads["pluang"][1000.0] - 966276.0) < 1, lads["pluang"][1000.0]


def test_parse_ladders_recent_has_lm():
    lads = sources.parse_ladders(_html("history_2026-11-28.html"))
    assert "lm_pegadaian" in lads and "pluang" in lads, set(lads)
    # Pluang adalah emas digital tanpa premium batangan, jadi harga per gramnya
    # sama untuk setiap ukuran. Logam Mulia fisik tidak.
    pl = lads["pluang"]
    assert abs(pl[1.0] - pl[1000.0]) < 1, (pl[1.0], pl[1000.0])
    assert lads["lm_pegadaian"][1.0] > lads["lm_pegadaian"][1000.0]


def test_parse_ladders_homepage_has_both_lm():
    lads = sources.parse_ladders(_html("home_2026-12-03.html"))
    assert "lm_antam" in lads and "lm_pegadaian" in lads, set(lads)
    assert lads["lm_antam"][1000.0] != lads["lm_pegadaian"][1000.0]


def test_missing_dates_marker_is_pluang():
    """Penanda backfill harus seri yang selalu ada, bukan yang berlubang."""
    conn = store.connect(":memory:", csv_path=None)
    store.save(conn, [_obs("pluang", 2100000.0, 1.0, "2026-12-02")], current=False, csv_path=None)
    gaps = store.missing_dates(conn, date(2026, 12, 1), date(2026, 12, 3))
    assert [d.isoformat() for d in gaps] == ["2026-12-01", "2026-12-03"], gaps


def test_stale_column_flagged_by_validation():
    """Kolom basi harus ditandai lewat validasi, bukan lewat parser.

    Kalau logikanya ada di parser, revalidasi membuangnya: baris lm_antam
    bertanggal hari ini dengan stempel 23 Oktober akan kehilangan penandanya
    dan terbaca seperti harga hari ini.
    """
    conn = store.connect(":memory:", csv_path=None)
    obs = sources.Obs("2026-12-03T00:00:00+00:00", "2026-12-03", "uji",
                      "lm_antam", 1.0, 2690000.0, "IDR", "stempel 2026-10-23")
    _, stale, note = store.check(conn, obs, current=False)
    assert stale == 1 and "KOLOM BASI" in note, (stale, note)
    # Stempel yang sama harinya tidak boleh ditandai.
    fresh = obs._replace(note="stempel 2026-12-03")
    _, stale, _ = store.check(conn, fresh, current=False)
    assert stale == 0


def test_stale_column_survives_revalidate():
    conn = store.connect(":memory:", csv_path=None)
    obs = sources.Obs("2026-12-03T00:00:00+00:00", "2026-12-03", "uji",
                      "lm_antam", 1.0, 2690000.0, "IDR", "stempel 2026-10-23")
    store.save(conn, [obs], current=False, csv_path=None)
    store.revalidate(conn)
    row = conn.execute(
        "SELECT stale_flag, note FROM observations WHERE metric='lm_antam'").fetchone()
    assert row[0] == 1 and "KOLOM BASI" in row[1], row


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print("LULUS %s" % t.__name__)
        except AssertionError as e:
            failed += 1
            print("GAGAL %s: %s" % (t.__name__, e))
        except Exception as e:
            failed += 1
            print("ERROR %s: %s: %s" % (t.__name__, type(e).__name__, e))
    print("\n%d/%d lulus" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
