#!/usr/bin/env python3
"""Pemeriksaan mandiri berbasis assert. Jalankan: python3 test_bot.py

Parser diuji terhadap HTML nyata yang disimpan di testdata/, bukan terhadap
contoh buatan. Kalau situsnya berubah bentuk, tes ini tetap lulus sementara
produksi gagal, jadi tes ini menjaga logika parsing, bukan kesehatan situs.
"""

import io
import math
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

import chart
import collect
import evaluate
import forecast
import garch
import notify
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


# --- notifikasi (PRD §6) ----------------------------------------------------

class _Sink:
    """Pengganti pengirim Telegram. Tidak ada jaringan yang disentuh."""

    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def __call__(self, text):
        if self.fail:
            raise notify.NotifyError("uji: pengiriman gagal")
        self.sent.append(text)


def _state_path():
    return os.path.join(tempfile.mkdtemp(), "notify_state.json")


def _at(hour_wib, day=None):
    """Waktu UTC yang jatuh pada jam tertentu WIB pada hari ini."""
    d = day or date.today()
    return datetime(d.year, d.month, d.day, hour_wib, 0,
                    tzinfo=notify.WIB).astimezone(timezone.utc)


def _seed_price(conn, value, day_offset=0, metric="lm_pegadaian"):
    d = (date.today() + timedelta(days=day_offset)).strftime("%Y-%m-%d")
    store.save(conn, [sources.Obs("%sT00:00:00+00:00" % d, d, "harga-emas.org",
                                  metric, 1.0, value, "IDR", None)],
               csv_path=None)


_lm_tick = [0]


def _seed_lm(conn, value):
    """Gerakkan harga logam mulia hari ini.

    Tiap pemanggilan memakai nama sumber berbeda supaya barisnya tidak
    ter-dedup oleh UNIQUE INDEX ux_daily, dan obs_date hari ini supaya tidak
    ditandai basi. _latest memilih ts_utc terbaru, jadi nilai terakhirlah
    yang terbaca.
    """
    _lm_tick[0] += 1
    d = date.today().strftime("%Y-%m-%d")
    ts = (datetime.now(timezone.utc).replace(microsecond=0)
          + timedelta(seconds=_lm_tick[0])).isoformat()
    store.save(conn, [sources.Obs(ts, d, "uji-%d" % _lm_tick[0],
                                  "lm_pegadaian", 1.0, value, "IDR", None)],
               csv_path=None)


def _seed_rate(conn, value=18400.0):
    store.save(conn, [sources.Obs(
        datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        None, "fxratesapi", "usdidr", None, value, "IDR", None)], csv_path=None)


def test_notify_quiet_hours_window():
    # 22.00-06.00 WIB. Batasnya: 22.00 tenang, 06.00 sudah tidak.
    assert notify.in_quiet_hours(_at(22))
    assert notify.in_quiet_hours(_at(23))
    assert notify.in_quiet_hours(_at(3))
    assert not notify.in_quiet_hours(_at(6))
    assert not notify.in_quiet_hours(_at(10))
    assert not notify.in_quiet_hours(_at(21))


def test_notify_first_run_seeds_without_sending():
    # Pemasangan pertama tidak boleh langsung mengirim: belum ada patokan.
    conn = store.connect(":memory:", csv_path=None)
    _seed_price(conn, 2000000.0)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    assert sink.sent == [], sink.sent
    st = notify.load_state(path)
    assert st["series"]["lm_pegadaian:1.0"]["value"] == 2000000.0, st


def test_notify_sends_above_threshold_only():
    conn = store.connect(":memory:", csv_path=None)
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(10), state_path=path)   # semai

    _seed_lm(conn, 2008000.0)                # +0,40%, di bawah ambang
    notify.run(conn, sender=sink, now=_at(11), state_path=path)
    assert sink.sent == [], sink.sent

    _seed_lm(conn, 2016000.0)                # +0,80% dari patokan
    notify.run(conn, sender=sink, now=_at(12), state_path=path)
    assert len(sink.sent) == 1, sink.sent
    assert "0,80%" in sink.sent[0], sink.sent[0]


def test_notify_compares_to_last_notified_not_last_cycle():
    # Tiga langkah 0,2% tidak pernah melewati ambang bila dibandingkan ke
    # siklus sebelumnya, tetapi totalnya 0,6% terhadap patokan. PRD §6.1.
    conn = store.connect(":memory:", csv_path=None)
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(9), state_path=path)
    for i, v in enumerate((2004000.0, 2008000.0, 2012000.0)):
        _seed_lm(conn, v)
        notify.run(conn, sender=sink, now=_at(10 + i), state_path=path)
    assert len(sink.sent) == 1, sink.sent
    assert "0,60%" in sink.sent[0], sink.sent[0]


def test_notify_cooldown_holds_small_move_not_large():
    conn = store.connect(":memory:", csv_path=None)
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(10), state_path=path)

    _seed_lm(conn, 2020000.0)                # +1,0%
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    assert len(sink.sent) == 1

    # 10 menit kemudian, gerakan ~1% lagi: tertahan cooldown 30 menit.
    _seed_lm(conn, 2040000.0)
    later = _at(10) + timedelta(minutes=10)
    notify.run(conn, sender=sink, now=later, state_path=path)
    assert len(sink.sent) == 1, sink.sent

    # Gerakan >2% melewati cooldown.
    _seed_lm(conn, 2090000.0)                # +3,47% dari patokan 2.020.000
    notify.run(conn, sender=sink, now=later, state_path=path)
    assert len(sink.sent) == 2, sink.sent


def test_notify_quiet_hours_merges_movement():
    conn = store.connect(":memory:", csv_path=None)
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(20), state_path=path)

    _seed_lm(conn, 2016000.0)                # +0,8% saat jam tenang
    notify.run(conn, sender=sink, now=_at(23), state_path=path)
    assert sink.sent == [], sink.sent
    # Patokan harus tetap di nilai lama, bukan diperbarui diam-diam.
    assert notify.load_state(path)["series"]["lm_pegadaian:1.0"]["value"] == 2000000.0

    _seed_lm(conn, 2024000.0)                # pagi: total +1,2% dari patokan
    notify.run(conn, sender=sink, now=_at(7), state_path=path)
    assert len(sink.sent) == 1, sink.sent
    assert "1,20%" in sink.sent[0], sink.sent[0]


def test_notify_health_after_two_consecutive_failures():
    conn = store.connect(":memory:", csv_path=None)
    sink, path = _Sink(), _state_path()
    notify.run(conn, failures=["spot: HTTP 503"], sender=sink,
               now=_at(10), state_path=path)
    assert sink.sent == [], sink.sent        # satu kegagalan belum cukup
    notify.run(conn, failures=["spot: HTTP 503"], sender=sink,
               now=_at(10), state_path=path)
    assert len(sink.sent) == 1, sink.sent
    assert "2 kali berturut-turut" in sink.sent[0], sink.sent[0]
    # Tidak diulang tiap siklus selama masih gagal.
    notify.run(conn, failures=["spot: HTTP 503"], sender=sink,
               now=_at(10), state_path=path)
    assert len(sink.sent) == 1, sink.sent


def test_notify_health_reports_recovery():
    conn = store.connect(":memory:", csv_path=None)
    sink, path = _Sink(), _state_path()
    for _ in range(2):
        notify.run(conn, failures=["kurs: HTTP 500"], sender=sink,
                   now=_at(10), state_path=path)
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    assert len(sink.sent) == 2, sink.sent
    assert "Semuanya normal" in sink.sent[1], sink.sent[1]
    # Pemulihan dilaporkan sekali saja.
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    assert len(sink.sent) == 2, sink.sent


def test_notify_health_held_in_quiet_hours_then_sent():
    conn = store.connect(":memory:", csv_path=None)
    sink, path = _Sink(), _state_path()
    for _ in range(2):
        notify.run(conn, failures=["spot: HTTP 503"], sender=sink,
                   now=_at(23), state_path=path)
    assert sink.sent == [], sink.sent
    notify.run(conn, failures=["spot: HTTP 503"], sender=sink,
               now=_at(7), state_path=path)
    assert len(sink.sent) == 1, sink.sent


def test_notify_ignores_broken_and_stale_rows():
    conn = store.connect(":memory:", csv_path=None)
    _seed_price(conn, 1000000.0, -1)
    _seed_rate(conn)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    # Nilai sampah: raw_ok=0, jadi tidak boleh dipakai sebagai harga sekarang.
    _seed_price(conn, 1.0, 0)
    notify.run(conn, sender=sink, now=_at(11), state_path=path)
    assert sink.sent == [], sink.sent


def test_notify_message_has_fields_prd_requires():
    # PRD §6.4: harga, perubahan nominal dan persen, waktu pengamatan, nama
    # sumber, dan umur data kurs.
    conn = store.connect(":memory:", csv_path=None)
    _seed_price(conn, 2000000.0, -1)
    _seed_rate(conn, 18400.0)
    sink, path = _Sink(), _state_path()
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    _seed_price(conn, 2020000.0, 0)
    notify.run(conn, sender=sink, now=_at(11), state_path=path)
    msg = sink.sent[0]
    for want in ("Rp2.020.000", "Rp20.000", "1,00%", "Rp2.000.000",
                 "harga-emas.org", "naik",
                 forecast.tanggal(date.today().strftime("%Y-%m-%d"))):
        assert want in msg, (want, msg)


def test_notify_baseline_kept_when_send_fails():
    # Kirim gagal -> patokan tidak boleh maju, supaya siklus berikutnya
    # mencoba lagi dan notifikasi tidak hilang.
    conn = store.connect(":memory:", csv_path=None)
    _seed_price(conn, 1000000.0, -1)
    _seed_rate(conn)
    path = _state_path()
    notify.run(conn, sender=_Sink(), now=_at(10), state_path=path)
    _seed_price(conn, 1010000.0, 0)
    notify.run(conn, sender=_Sink(fail=True), now=_at(11), state_path=path)
    assert notify.load_state(path)["series"]["lm_pegadaian:1.0"]["value"] == 1000000.0
    ok = _Sink()
    notify.run(conn, sender=ok, now=_at(12), state_path=path)
    assert len(ok.sent) == 1, ok.sent


def test_notify_number_format_is_indonesian():
    assert notify._num(1234567.0) == "1.234.567"
    assert notify._num(3651.239, 2) == "3.651,24"
    assert notify._signed(-22.1, 2) == "-22,10"
    assert notify._rp(2345000.0) == "Rp2.345.000"


def test_notify_error_never_leaks_token():
    # URL Telegram memuat token. Pesan galat tidak boleh memuatnya.
    try:
        notify.send_telegram("x", "123456:RAHASIA", "1", timeout=1)
    except notify.NotifyError as e:
        assert "RAHASIA" not in str(e), str(e)
    except Exception as e:
        assert "RAHASIA" not in str(e), str(e)


# --- evaluasi baseline (PRD §9.5, §9.6) -------------------------------------

def _line(n, start=1000.0, step=10.0, skip=()):
    """Seri harga lurus naik. skip: offset hari yang dibuang, untuk uji lubang."""
    base = date(2024, 1, 1)
    return [(base + timedelta(days=i), start + step * i)
            for i in range(n) if i not in skip]


def test_eval_pairs_follow_calendar_not_row_order():
    # Lubang 20 hari. Horizon 1 hari tidak boleh menyeberangi lubang itu,
    # karena kalau memakai urutan baris, pasangan di tepi lubang akan
    # diam-diam menjadi horizon 21 hari.
    series = _line(120, skip=range(80, 100))
    rec = evaluate.walk_forward(series, 1, min_train=10)
    for d0, y0, target, y_true, _f, _d in rec:
        assert (target - d0).days == 1, (d0, target)
        assert abs(y_true - y0 - 10.0) < 1e-9, (d0, y0, y_true)
    # Origin tepat sebelum lubang tidak punya pasangan.
    origins = {r[0] for r in rec}
    assert series[79][0] not in origins, "pasangan menyeberangi lubang"


def test_eval_drift_is_exact_on_straight_line():
    # Harga naik 10 per hari. Drift yang benar persis 10, jadi naif+drift
    # harus tepat dan naif harus salah sebesar 10*h.
    series = _line(200)
    for h in (1, 7):
        rec = evaluate.walk_forward(series, h, min_train=10)
        naif = evaluate.metrics(rec, h, "naif")
        drift = evaluate.metrics(rec, h, "drift")
        assert drift["rmse"] < 1e-6, (h, drift["rmse"])
        assert abs(naif["rmse"] - 10.0 * h) < 1e-6, (h, naif["rmse"])


def test_eval_no_future_leak():
    # Ramalan untuk origin yang sama tidak boleh berubah ketika data di
    # belakangnya ditambah. Itu definisi operasional "tidak bocor".
    full = _line(300)
    short = full[:200]
    a = {r[0]: (r[4], r[5]) for r in evaluate.walk_forward(short, 1, min_train=10)}
    b = {r[0]: (r[4], r[5]) for r in evaluate.walk_forward(full, 1, min_train=10)}
    assert a, "tidak ada catatan"
    for d in a:
        assert abs(a[d][0] - b[d][0]) < 1e-9, d
        assert abs(a[d][1] - b[d][1]) < 1e-9, d


def test_eval_drift_direction_equals_up_share():
    # Klaim §9.5: naif+drift selalu meramalkan naik, jadi akurasi arahnya
    # sama persis dengan proporsi hari naik. Dipakai zigzag yang tetap
    # menanjak supaya ada hari turun dan hari datar.
    base = date(2024, 1, 1)
    vals, v = [], 1000.0
    for i in range(200):
        v += (30.0, -10.0, 0.0)[i % 3]
        vals.append((base + timedelta(days=i), v))
    rec = evaluate.walk_forward(vals, 1, min_train=10)
    m = evaluate.metrics(rec, 1, "drift")
    assert abs(m["dir_acc"] - m["up_share"]) < 1e-12, m
    assert m["flat_share"] > 0.2, m["flat_share"]


def test_eval_r2_in_return_space_not_price_level():
    # Naif meramalkan return nol. Karena rata-rata return positif, R² ruang
    # return harus NEGATIF. Di level harga angka yang sama akan mendekati 1,
    # dan itulah ilusi yang dihindari §9.1.
    series = _line(200)
    rec = evaluate.walk_forward(series, 1, min_train=10)
    naif = evaluate.metrics(rec, 1, "naif")
    assert naif["r2_return"] < 0, naif["r2_return"]
    y = [r[3] for r in rec]
    f = [r[4] for r in rec]
    ybar = sum(y) / len(y)
    r2_level = 1 - (sum((a - b) ** 2 for a, b in zip(y, f))
                    / sum((a - ybar) ** 2 for a in y))
    assert r2_level > 0.99, r2_level


def test_eval_dm_detects_a_real_difference():
    # Model yang jelas lebih baik harus menghasilkan p kecil, dan model yang
    # identik harus menghasilkan p besar. Tanpa ini, uji DM bisa selalu
    # mengembalikan "tidak signifikan" dan tidak ada yang tahu.
    # Galat berderau, bukan konstan: galat konstan membuat varians nol,
    # sehingga uji ini akan "lulus" karena derau titik-mengambang saja.
    import random
    random.seed(11)
    good = [random.gauss(0, 1) for _ in range(200)]
    bad = [g * 1.5 for g in good]        # jelas lebih buruk, varians nyata
    dm, p = evaluate.diebold_mariano(good, bad, 1)
    assert dm < 0 and p < 0.001, (dm, p)

    # Dua model yang galatnya sama besar: tidak boleh signifikan.
    mirror = [-g for g in good]          # kuadratnya identik, tanda berbeda
    dm2, p2 = evaluate.diebold_mariano(good, mirror, 1)
    assert math.isnan(p2) or p2 > 0.5, (dm2, p2)

    # Beda kecil dan acak: p harus besar.
    noisy = [g + random.gauss(0, 0.01) for g in good]
    dm3, p3 = evaluate.diebold_mariano(good, noisy, 1)
    assert p3 > 0.05, (dm3, p3)


def test_eval_dm_newey_west_widens_variance():
    # Untuk h>1 jendela target bertumpang tindih, jadi varian harus dikoreksi.
    # Pada galat yang berkorelasi positif, p untuk h=7 harus LEBIH BESAR
    # daripada p untuk h=1: mengabaikan korelasi membuat keunggulan palsu
    # terlihat signifikan.
    import random
    random.seed(7)
    a, b, prev = [], [], 0.0
    for _ in range(400):
        prev = 0.9 * prev + random.gauss(0, 1)
        a.append(1.0 + 0.3 * prev)
        b.append(1.2 + 0.3 * prev)
    _, p1 = evaluate.diebold_mariano(a, b, 1)
    _, p7 = evaluate.diebold_mariano(a, b, 7)
    assert p7 > p1, (p1, p7)


def test_eval_skips_broken_and_stale_rows():
    conn = store.connect(":memory:", csv_path=None)
    # Kolom basi: harga Oktober dengan tanggal hari ini. Harus dibuang, kalau
    # tidak ia menyuntik return nol yang tidak pernah terjadi.
    today = date.today().strftime("%Y-%m-%d")
    store.save(conn, [sources.Obs(today + "T00:00:00+00:00", today, "uji",
                                  "lm_antam", 1.0, 2000000.0, "IDR",
                                  "stempel 2026-10-23")], csv_path=None)
    assert evaluate.load_series(conn, "lm_antam") == [], \
        evaluate.load_series(conn, "lm_antam")


def test_eval_volatility_uses_consecutive_days_only():
    # Lubang 20 hari tidak boleh dihitung sebagai satu return harian: selisih
    # 20 hari akan terbaca sebagai lompatan harian dan membesarkan volatilitas.
    series = _line(120, step=10.0, skip=range(80, 100))
    sd, n = evaluate.volatility(series)
    assert n == len(series) - 2, n        # satu pasangan hilang di tepi lubang
    assert sd < 0.01, sd


def test_catchup_fetches_only_missing_recent_dates():
    # Tanpa susulan, setiap hari workflow mati berlubang selamanya: collect.py
    # hanya pernah mengambil halaman hari ini.
    conn = store.connect(":memory:", csv_path=None)
    today = date.today()
    # Isi seminggu terakhir KECUALI tiga hari.
    missing = {today - timedelta(days=n) for n in (2, 4, 6)}
    for n in range(1, collect.CATCHUP_DAYS + 1):
        d = today - timedelta(days=n)
        if d in missing:
            continue
        iso = d.strftime("%Y-%m-%d")
        store.save(conn, [sources.Obs(iso + "T00:00:00+00:00", iso, "uji",
                                      "pluang", 1.0, 2000000.0, "IDR", None)],
                   current=False, csv_path=None)

    asked = []
    real_fetch, real_sleep = sources.fetch_lm, collect.time.sleep
    sources.fetch_lm = lambda date=None: asked.append(date) or [
        sources.Obs(date.strftime("%Y-%m-%d") + "T00:00:00+00:00",
                    date.strftime("%Y-%m-%d"), "uji", "pluang", 1.0,
                    2000000.0, "IDR", None)]
    collect.time.sleep = lambda s: None
    try:
        notes, failures = [], []
        collect._catchup(conn, notes, failures, csv_path=None)
    finally:
        sources.fetch_lm, collect.time.sleep = real_fetch, real_sleep

    assert failures == [], failures
    assert len(asked) == collect.CATCHUP_MAX_PAGES, asked
    assert set(asked) <= missing, (asked, missing)
    # Hari ini tidak boleh diminta: halaman riwayat hari ini membalas HTTP 307.
    assert today not in asked, asked


def test_csv_has_no_foreign_sources():
    """Penjaga agar tes tidak pernah lagi menulis ke CSV produksi.

    Pernah terjadi: tes susulan memanggil collect._catchup tanpa mengarahkan
    csv_path, dan tiga baris bernilai 2.000.000 dengan source 'uji' masuk ke
    riwayat pluang. Akibatnya volatilitas terukur naik dari 1,015% ke 1,242%
    dan sigma satu-langkah GARCH meledak ke 7,955%.
    """
    path = os.path.join(HERE, "data", "observations.csv")
    if not os.path.exists(path):
        return
    allowed = {"gold-api", "fxratesapi", "open.er-api",
               "harga-emas.org/home", "harga-emas.org/history"}
    import csv as _csv
    with open(path, encoding="utf-8") as f:
        bad = sorted({r["source"] for r in _csv.DictReader(f)
                      if r["source"] not in allowed})
    assert not bad, "sumber tak dikenal di CSV produksi: %s" % bad


# --- numerik GARCH (PRD §9.3) -----------------------------------------------

def test_garch_quantiles_match_published_tables():
    """Numerik sendiri harus diuji terhadap nilai luar, bukan terhadap dirinya."""
    for nu, want in ((1, 12.7062), (5, 2.5706), (10, 2.2281), (30, 2.0423)):
        got = garch.t_ppf(0.975, nu)
        assert abs(got - want) < 2e-3, (nu, got, want)
    # nu besar harus menuju normal.
    assert abs(garch.t_ppf(0.975, 1e6) - 1.959964) < 1e-3
    for q, want in ((0.975, 1.959964), (0.995, 2.575829), (0.9, 1.281552)):
        assert abs(garch.norm_ppf(q) - want) < 1e-5, (q, want)
    # CDF dan PPF harus saling membalik.
    for nu in (3.0, 8.0, 50.0):
        for q in (0.05, 0.5, 0.9, 0.99):
            assert abs(garch.t_cdf(garch.t_ppf(q, nu), nu) - q) < 1e-6, (nu, q)


def test_garch_standardized_t_has_unit_variance():
    # Kalau ini salah, interval melebar atau menyempit dengan faktor
    # sqrt(nu/(nu-2)) tanpa alasan.
    nu = 6.0
    n, lo, hi = 20000, -40.0, 40.0
    w = (hi - lo) / n
    tot = var = 0.0
    for i in range(n):
        z = lo + (i + 0.5) * w
        p = math.exp(garch.t_logpdf_unit(z, nu)) * w
        tot += p
        var += z * z * p
    assert abs(tot - 1.0) < 1e-3, tot
    assert abs(var - 1.0) < 2e-2, var


def test_nelder_mead_finds_known_minimum():
    f = lambda x: (x[0] - 3.0) ** 2 + (x[1] + 1.5) ** 2 + 7.0
    x, v = garch.nelder_mead(f, [0.0, 0.0])
    assert abs(x[0] - 3.0) < 1e-3 and abs(x[1] + 1.5) < 1e-3, x
    assert abs(v - 7.0) < 1e-6, v


def _sim_garch(n, omega=1e-6, alpha=0.10, beta=0.85, seed=3):
    import random
    rnd = random.Random(seed)
    v = omega / (1.0 - alpha - beta)
    out = []
    for _ in range(n):
        e = math.sqrt(v) * rnd.gauss(0.0, 1.0)
        out.append(e)
        v = omega + alpha * e * e + beta * v
    return out


def test_garch_fit_recovers_simulated_parameters():
    # MLE tulisan sendiri harus mengembalikan parameter yang dipakai membuat
    # datanya. Tanpa uji ini, fit bisa selalu berhenti di tepi dan tidak ada
    # yang tahu.
    p = garch.fit(_sim_garch(3000))
    assert 0.03 < p["alpha"] < 0.20, p["alpha"]
    assert 0.72 < p["beta"] < 0.94, p["beta"]
    assert abs(p["persistence"] - 0.95) < 0.07, p["persistence"]
    assert p["nu"] > 4.0, p["nu"]        # inovasi normal: nu harus besar


def test_garch_forecast_var_converges_to_unconditional():
    p = garch.fit(_sim_garch(600))
    # Varians rata-rata per hari harus menuju varians tak-syarat saat h besar.
    per_day = garch.forecast_var(p, 500) / 500.0
    assert abs(per_day / p["s2"] - 1.0) < 0.15, (per_day, p["s2"])
    # dan harus naik monoton terhadap h.
    vals = [garch.forecast_var(p, h) for h in (1, 2, 5, 10)]
    assert vals == sorted(vals), vals


def test_garch_interval_widens_with_horizon_and_level():
    p = garch.fit(_sim_garch(600))
    w = {}
    for h in (1, 7):
        for level in (0.80, 0.95):
            lo, mid, hi = garch.interval(p, 1000.0, h, level)
            assert lo < mid < hi, (h, level, lo, mid, hi)
            w[(h, level)] = hi - lo
    assert w[(1, 0.95)] > w[(1, 0.80)], w
    assert w[(7, 0.80)] > w[(1, 0.80)], w


def test_garch_fhs_interval_brackets_point_and_is_reproducible():
    p = garch.fit(_sim_garch(600))
    a = garch.interval_fhs(p, 1000.0, 7, 0.95, paths=400, seed=1)
    b = garch.interval_fhs(p, 1000.0, 7, 0.95, paths=400, seed=1)
    assert a == b, "seed tetap harus menghasilkan angka sama"
    assert a[0] < a[1] < a[2], a
    c = garch.interval_fhs(p, 1000.0, 7, 0.80, paths=400, seed=1)
    assert (a[2] - a[0]) > (c[2] - c[0]), (a, c)


def test_garch_filter_var_advances_volatility():
    # filter_var harus menjalankan varians bersyarat maju. Kalau tidak, cakupan
    # walk-forward memakai sigma yang membeku puluhan hari.
    rets = _sim_garch(400)
    p = garch.fit(rets[:300])
    v300 = garch.filter_var(p, rets[:300])["next_var"]
    v400 = garch.filter_var(p, rets[:400])["next_var"]
    assert v300 != v400, (v300, v400)
    # Satu guncangan besar harus menaikkan sigma hari berikutnya.
    shocked = garch.filter_var(p, rets[:300] + [0.20])["next_var"]
    assert shocked > v300 * 2, (shocked, v300)


# --- interval: rasio varians dan kalibrasi ----------------------------------

def _walk(n, step=0.0, sd=0.01, seed=5, ar=0.0):
    """Jalan harga harian berurutan, opsional dengan autokorelasi AR(1)."""
    import random
    rnd = random.Random(seed)
    base, v, prev = date(2024, 1, 1), 1000.0, 0.0
    out = [(base, v)]
    for i in range(1, n):
        e = rnd.gauss(0.0, sd)
        r = step + e + ar * prev
        prev = e
        v *= (1.0 + r)
        out.append((base + timedelta(days=i), v))
    return out


def test_var_ratio_one_without_autocorrelation_above_one_with():
    plain = _walk(1500)
    assert evaluate.var_ratio(plain, 1) == 1.0
    assert abs(evaluate.var_ratio(plain, 7) - 1.0) < 0.12, \
        evaluate.var_ratio(plain, 7)
    # Autokorelasi positif harus menaikkan rasio di atas 1: inilah yang
    # membuat penskalaan sqrt(h) meremehkan volatilitas 7 hari.
    corr = _walk(1500, ar=0.4)
    assert evaluate.var_ratio(corr, 7) > 1.2, evaluate.var_ratio(corr, 7)


def test_hist_quantiles_are_empirical_order_statistics():
    series = _walk(400)
    by = dict(series)
    rets = sorted((by[d + timedelta(days=1)] - y) / y for d, y in series
                  if d + timedelta(days=1) in by)
    lo, hi = evaluate.hist_quantiles(series, 1, 0.80)
    assert lo == rets[int(round(0.10 * (len(rets) - 1)))], lo
    assert hi == rets[int(round(0.90 * (len(rets) - 1)))], hi


def test_coverage_is_calibrated_on_clean_random_walk():
    # Uji ujung-ke-ujung: pada jalan acak tanpa lonjakan nol dan tanpa
    # autokorelasi, metode yang dipakai produksi harus mendekati nominalnya.
    series = _walk(400, sd=0.01)
    cov = evaluate.coverage(series, 1, 0.95, refit_every=200, min_train=100)
    assert cov, "tidak ada hasil"
    got = cov[forecast.METHOD]["coverage"]
    assert abs(got - 0.95) < 0.05, got
    cov80 = evaluate.coverage(series, 1, 0.80, refit_every=200, min_train=100)
    assert abs(cov80[forecast.METHOD]["coverage"] - 0.80) < 0.07, cov80


# --- ramalan (PRD §9.7) -----------------------------------------------------

def _forecast_conn():
    conn = store.connect(":memory:", csv_path=None)
    rows = []
    for d, v in _walk(200, step=0.0005, sd=0.008):
        iso = d.strftime("%Y-%m-%d")
        rows.append(sources.Obs(iso + "T00:00:00+00:00", iso, "uji",
                                "lm_pegadaian", 1.0, v * 2000.0, "IDR", None))
    store.save(conn, rows, current=False, csv_path=None)
    return conn


def test_forecast_intervals_ordered_and_nested():
    f = forecast.forecast(_forecast_conn())
    assert f, "ramalan kosong"
    for h in ("1", "7"):
        row = f["horizons"][h]
        lo80, hi80 = row["interval"]["0.8"]
        lo95, hi95 = row["interval"]["0.95"]
        assert lo95 < lo80 < row["titik"] < hi80 < hi95, (h, row)
    # Horizon lebih panjang harus lebih lebar.
    w1 = f["horizons"]["1"]["interval"]["0.95"]
    w7 = f["horizons"]["7"]["interval"]["0.95"]
    assert (w7[1] - w7[0]) > (w1[1] - w1[0]), (w1, w7)


def test_forecast_message_states_disclaimer_and_method():
    # PRD §9.7: selalu rentang, selalu akurasi historis apa adanya, selalu
    # penafian. Pesan tanpa penafian tidak boleh pernah terkirim.
    msg = forecast.message(_forecast_conn())
    assert msg, "pesan kosong"
    assert forecast.DISCLAIMER in msg, msg
    for want in ("<b>Besok</b>", "<b>Seminggu lagi</b>",
                 "kemungkinan besar", "lebih aman",
                 "8 dari 10 kali", "9,5 dari 10 kali",
                 "tidak lebih baik daripada menebak acak",
                 "biru harga lalu", "merah hari ini",
                 "<b>Posisi harga sekarang</b>"):
        assert want in msg, (want, msg)


def test_ringkasan_states_facts_and_never_advises():
    """Ringkasan tidak boleh menganjurkan jual, beli atau tahan.

    Bukan soal gaya. Tebakan arah bot ini sudah diuji dan tidak lebih baik
    daripada menebak acak (BASELINE.md), jadi anjuran apa pun di sini adalah
    kepercayaan diri tanpa dasar, dan pembaca yang menanggung uangnya.
    """
    teks = "\n".join(forecast.ringkasan(_forecast_conn())).lower()
    assert teks, "ringkasan kosong"
    for kata in ("jual", "beli", "tahan", "sebaiknya", "disarankan",
                 "sebaiknya", "peluang naik", "prediksi arah"):
        assert kata not in teks, (kata, teks)
    # Fakta yang memang harus ada.
    assert "seminggu lalu" in teks, teks
    assert "sebulan" in teks, teks
    assert "lebih tinggi daripada" in teks, teks


def test_ringkasan_omits_reference_point_beyond_tolerance():
    # Data punya lubang. Titik acuan yang terlalu jauh harus DIHILANGKAN,
    # bukan dipakai dengan label tanggal yang salah.
    conn = store.connect(":memory:", csv_path=None)
    hari_ini = date.today()
    # Hanya hari ini dan 20 hari lalu: "seminggu lalu" tidak punya acuan dalam
    # toleransi 5 hari, "sebulan lalu" juga tidak (selisih 10 hari).
    for d, v in ((hari_ini - timedelta(days=20), 2000000.0),
                 (hari_ini, 2100000.0)):
        iso = d.strftime("%Y-%m-%d")
        store.save(conn, [sources.Obs(iso + "T00:00:00+00:00", iso, "uji",
                                      "lm_pegadaian", 1.0, v, "IDR", None)],
                   current=False, csv_path=None)
    teks = "\n".join(forecast.ringkasan(conn))
    assert "seminggu lalu" not in teks, teks
    assert "sebulan lalu" not in teks, teks
    # Rentangnya masih boleh: kedua baris ada di dalam 30 hari.
    assert "sebulan ini bergerak" in teks, teks


def test_forecast_needs_enough_history():
    conn = store.connect(":memory:", csv_path=None)
    for d, v in _walk(20):
        iso = d.strftime("%Y-%m-%d")
        store.save(conn, [sources.Obs(iso + "T00:00:00+00:00", iso, "uji",
                                      "lm_pegadaian", 1.0, v * 2000.0, "IDR",
                                      None)], current=False, csv_path=None)
    assert forecast.forecast(conn) is None
    assert forecast.message(conn) is None


def test_notify_forecast_sent_once_per_day_after_eight_wib():
    conn = _forecast_conn()
    sink, path = _Sink(), _state_path()
    # Sebelum jam 8 WIB: belum.
    notify.run(conn, sender=sink, now=_at(7), state_path=path)
    assert not any("Perkiraan harga" in m for m in sink.sent), sink.sent
    # Jam 9 WIB: terkirim.
    notify.run(conn, sender=sink, now=_at(9), state_path=path)
    fc = [m for m in sink.sent if "Perkiraan harga" in m]
    assert len(fc) == 1, sink.sent
    # Siklus berikutnya pada hari yang sama: tidak diulang.
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    assert len([m for m in sink.sent if "Perkiraan harga" in m]) == 1, sink.sent
    # Jam tenang: tidak dikirim walau tanggalnya sudah berganti.
    assert not notify.forecast_due(notify.load_state(path), _at(23))


# --- pesan harus terbaca orang awam -----------------------------------------

JARGON = ("naif", "drift", "EWMA", "GARCH", "kuantil", "walk-forward",
          "Diebold", "p-value", "varians", "volatilitas", "premium",
          "empiris", "interval", "stale", "raw_ok", "persentil")


def _no_jargon(msg, label):
    low = msg.lower()
    found = [w for w in JARGON if w.lower() in low]
    assert not found, "%s memuat istilah teknis: %s\n%s" % (label, found, msg)


def test_messages_are_free_of_technical_jargon():
    """Pesan Telegram dibaca orang yang tidak mengenal istilah statistik.

    Daftar istilahnya bukan selera: tiap kata di JARGON pernah ada di pesan,
    dan tiap kata itu butuh penjelasan satu paragraf sebelum berarti apa pun.
    """
    conn = _forecast_conn()
    _no_jargon(forecast.message(conn), "pesan ramalan")

    sink, path = _Sink(), _state_path()
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    _seed_lm(conn, 2040000.0)
    notify.run(conn, sender=sink, now=_at(12), state_path=path)
    harga = [m for m in sink.sent if "Harga emas" in m]
    assert harga, sink.sent
    _no_jargon(harga[0], "pesan harga")

    st = notify.load_state(path)
    for _ in range(2):
        sakit = notify.health_report(st, ["sumber -> HTTP 503"], _at(10))
    _no_jargon(sakit, "pesan kesehatan")
    _no_jargon(notify.health_report(st, [], _at(10)), "pesan pulih")


def test_forecast_message_fits_telegram_caption():
    # Caption Telegram 1.024 karakter, DIHITUNG SETELAH TAG DIBACA: <b>x</b>
    # memakan 1 karakter, bukan 8. Mengukur panjang mentah menolak pesan yang
    # sebenarnya masuk. Pesan harian harus utuh dalam satu caption bersama
    # grafiknya, jadi sisa harus kosong.
    msg = forecast.message(_forecast_conn())
    cap, sisa = notify.split_caption(msg)
    assert len(notify.strip_tags(cap)) <= notify.CAPTION_LIMIT, \
        len(notify.strip_tags(cap))
    assert not sisa, "pesan harian terpecah: %d karakter tersisa" % len(sisa)
    assert (cap + ("\n\n" + sisa if sisa else "")).replace("\n\n\n", "\n\n") \
        .startswith(cap)
    # Penafian tidak boleh hilang gara-gara pemotongan.
    assert forecast.DISCLAIMER in (cap + sisa), (cap, sisa)


def test_split_caption_cuts_at_paragraph_not_mid_word():
    paras = ["paragraf %d %s" % (i, "x" * 200) for i in range(10)]
    teks = "\n\n".join(paras)
    cap, sisa = notify.split_caption(teks, limit=500)
    assert len(cap) <= 500, len(cap)
    # Potongannya harus berupa sejumlah paragraf utuh, bukan sebagian.
    k = len(cap.split("\n\n"))
    assert cap == "\n\n".join(paras[:k]), cap[-60:]
    assert sisa == "\n\n".join(paras[k:]), sisa[:60]
    assert sisa.startswith("paragraf "), sisa[:40]
    # Teks pendek tidak dipotong sama sekali.
    assert notify.split_caption("halo", limit=500) == ("halo", "")


# --- grafik PNG -------------------------------------------------------------

def test_png_is_structurally_valid():
    """Penulis PNG ditulis sendiri, jadi strukturnya harus diperiksa."""
    import struct as _s
    import zlib as _z
    w, h = 7, 5
    data = chart.png_bytes(w, h, bytearray(b"\x10\x20\x30" * (w * h)))
    assert data[:8] == b"\x89PNG\r\n\x1a\n", data[:8]
    pos, seen, idat = 8, [], b""
    while pos < len(data):
        ln = _s.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        crc = _s.unpack(">I", data[pos + 8 + ln:pos + 12 + ln])[0]
        assert crc == _z.crc32(tag + body) & 0xFFFFFFFF, tag
        seen.append(tag)
        if tag == b"IDAT":
            idat += body
        pos += 12 + ln
    assert seen == [b"IHDR", b"IDAT", b"IEND"], seen
    assert _s.unpack(">IIBBBBB", data[16:29]) == (w, h, 8, 2, 0, 0, 0)
    # Scanline: satu byte filter di depan tiap baris, lalu RGB.
    raw = _z.decompress(idat)
    assert len(raw) == h * (1 + w * 3), len(raw)
    for y in range(h):
        assert raw[y * (1 + w * 3)] == 0, "filter harus 0"


def test_price_chart_renders_and_is_deterministic():
    series = _walk(60)
    dates = [d for d, _ in series]
    vals = [v for _, v in series]
    bands = {k: {"0.8": (vals[-1] * (1 - 0.004 * k), vals[-1] * (1 + 0.004 * k)),
                 "0.95": (vals[-1] * (1 - 0.008 * k), vals[-1] * (1 + 0.008 * k))}
             for k in range(1, 8)}
    a = chart.price_chart(dates, vals, bands)
    b = chart.price_chart(dates, vals, bands)
    assert a == b, "grafik harus sama untuk data yang sama"
    assert a[:8] == b"\x89PNG\r\n\x1a\n"
    # Tanpa ramalan pun harus jadi.
    assert chart.price_chart(dates, vals)[:8] == b"\x89PNG\r\n\x1a\n"


def test_chart_axis_labels_are_whole_rupiah_not_thousands():
    # Label '2.363' akan dibaca orang awam sebagai dua ribu rupiah.
    assert chart._rupiah(2363000) == "2.363.000"
    assert chart._rupiah(2363000.4) == "2.363.000"
    # Garis bantu harus jatuh di kelipatan bulat.
    assert chart._nice_step(300000.0) in (100000.0, 50000.0), \
        chart._nice_step(300000.0)
    assert chart._nice_step(0.0) > 0


def test_chart_png_from_real_pipeline():
    png = forecast.chart_png(_forecast_conn())
    assert png and png[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png) > 1000, len(png)


# --- tipografi HTML Telegram ------------------------------------------------

ALLOWED_TAGS = {"b", "i", "u", "s", "code", "pre"}


def _check_html(msg, label):
    """Tag harus dikenal dan berpasangan, dan '<' lain harus sudah di-escape.

    Telegram menolak SELURUH pesan dengan "can't parse entities" bila ada satu
    tag rusak. Itu berarti notifikasi hilang, bukan sekadar jelek.
    """
    import re as _re
    stack = []
    for m in _re.finditer(r"<(/?)([a-zA-Z]+)>", msg):
        closing, tag = m.group(1), m.group(2).lower()
        assert tag in ALLOWED_TAGS, "%s: tag asing <%s>" % (label, tag)
        if closing:
            assert stack and stack[-1] == tag, \
                "%s: </%s> tanpa pembuka" % (label, tag)
            stack.pop()
        else:
            stack.append(tag)
    assert not stack, "%s: tag belum ditutup: %s" % (label, stack)
    # Setiap '<' yang bukan awal tag yang sah harus sudah menjadi &lt;
    for m in _re.finditer(r"<", msg):
        rest = msg[m.start():]
        assert _re.match(r"</?[a-zA-Z]+>", rest), \
            "%s: '<' mentah di %r" % (label, rest[:40])


def test_all_messages_are_valid_telegram_html():
    conn = _forecast_conn()
    _check_html(forecast.message(conn), "pesan ramalan")

    sink, path = _Sink(), _state_path()
    _seed_lm(conn, 2000000.0)
    _seed_rate(conn)
    notify.run(conn, sender=sink, now=_at(10), state_path=path)
    _seed_lm(conn, 2040000.0)
    notify.run(conn, sender=sink, now=_at(12), state_path=path)
    harga = [m for m in sink.sent if "Harga emas" in m]
    assert harga, sink.sent
    _check_html(harga[0], "pesan harga")

    st = notify.load_state(path)
    for _ in range(2):
        sakit = notify.health_report(st, ["spot: <urlopen error A & B>"], _at(10))
    _check_html(sakit, "pesan kesehatan")
    _check_html(notify.health_report(st, [], _at(10)), "pesan pulih")


def test_failure_text_is_escaped_not_injected():
    # Teks kegagalan berasal dari pesan galat, bukan dari kita. Bentuk
    # "<urlopen error ...>" akan dibaca Telegram sebagai tag dan menjatuhkan
    # seluruh pesan.
    st = notify.load_state(_state_path())
    for _ in range(2):
        msg = notify.health_report(
            st, ["spot: <urlopen error [Errno 8] A & B>"], _at(10))
    assert "&lt;urlopen error [Errno 8] A &amp; B&gt;" in msg, msg
    assert "<urlopen" not in msg, msg
    _check_html(msg, "kesehatan dengan teks berbahaya")


def test_strip_tags_recovers_plain_text():
    # Jaring pengaman: kalau Telegram menolak HTML-nya, pesan tetap harus
    # sampai sebagai teks biasa, bukan hilang.
    assert notify.strip_tags("<b>Halo</b> &amp; dunia") == "Halo & dunia"
    msg = forecast.message(_forecast_conn())
    plain = notify.strip_tags(msg)
    assert "<" not in plain and "&amp;" not in plain, plain[:200]
    assert forecast.DISCLAIMER in plain, plain[-120:]


def test_split_caption_counts_visible_length_not_markup():
    # Telegram menghitung panjang setelah tag diurai. Memakai panjang mentah
    # akan memotong pesan yang sebenarnya muat.
    teks = "<b>%s</b>" % ("a" * 900)
    assert len(teks) > 900
    cap, sisa = notify.split_caption(teks, limit=1000)
    assert sisa == "", "panjang mentah %d dihitung, bukan yang tampak" % len(teks)
    assert cap == teks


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
