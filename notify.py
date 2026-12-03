#!/usr/bin/env python3
"""Notifikasi Telegram untuk pergerakan harga dan kesehatan bot. (PRD §6 / M2)

Aturan yang diterapkan:
  - Ambang 0,5% dihitung terhadap harga yang TERAKHIR DINOTIFIKASI, bukan
    terhadap siklus sebelumnya (PRD §6.1).
  - Cooldown 30 menit antar notifikasi harga, dilewati bila gerakan >2%.
  - Jam tenang 22.00-06.00 WIB: tidak mengirim, dan patokan tidak diperbarui,
    sehingga gerakan selama jam tenang tergabung ke notifikasi pertama setelahnya.
  - Dua siklus gagal berurutan memicu notifikasi kesehatan (PRD §6.3).
  - Ramalan harian dikirim sekali sehari setelah jam 8 WIB (PRD §9.7), dengan
    penafian bahwa ini bukan saran keuangan.

Patokan dan penghitung kegagalan disimpan di data/notify_state.json, karena
runner GitHub Actions tidak punya memori antar siklus. File itu ikut di-commit.

Token bot TIDAK BOLEH masuk kode, log, atau repo. Dibaca dari environment
TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID, atau dari .env saat pengembangan lokal
(.env ada di .gitignore). URL Telegram memuat token, jadi URL tidak pernah
dimasukkan ke pesan galat.

Pemakaian:
    python3 notify.py --dry-run   # evaluasi dan cetak pesan, tanpa kirim
    python3 notify.py --test      # kirim satu pesan uji ke Telegram
    python3 notify.py             # evaluasi dan kirim bila perlu
"""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import forecast
import store

STATE_PATH = os.path.join("data", "notify_state.json")
ENV_PATH = ".env"
USER_AGENT = "BotEmas/1.0 (personal gold price monitor)"

THRESHOLD = 0.005          # 0,5%, keputusan pengguna
URGENT = 0.02              # gerakan >2% melewati cooldown
COOLDOWN = timedelta(minutes=30)
QUIET_START_WIB = 22       # inklusif
QUIET_END_WIB = 6          # eksklusif
FAIL_STREAK_ALERT = 2
# Ramalan dikirim sekali sehari, tidak tiap siklus: harga logam mulia hanya
# berubah sekali sehari, jadi ramalan tiap 30 menit akan mengulang angka yang
# sama. Jam 8 WIB dipilih karena situs sumber biasanya sudah memperbarui
# harga pagi.
FORECAST_HOUR_WIB = 8
WIB = timezone(timedelta(hours=7))
TROY_OZ_GRAM = 31.1034768
API_TIMEOUT = 20

# (metrik, ukuran gram, label, mata uang, harian)
# Harian berarti urutan yang benar adalah obs_date, bukan urutan penyimpanan:
# backfill memasukkan baris lama setelah baris baru.
SERIES = [
    ("lm_pegadaian", 1.0, "Emas 1 gram (Logam Mulia Pegadaian)", "IDR", True),
    ("spot_xauusd", None, "Spot emas XAU/USD", "USD", False),
]

MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
          "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


class NotifyError(Exception):
    """Pengiriman notifikasi gagal."""


# --- format angka Indonesia -------------------------------------------------

def _num(v, dec=0):
    """1234567.5 -> '1.234.567,5' (ribuan titik, desimal koma)."""
    s = format(float(v), ",.%df" % dec)
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _rp(v):
    return "Rp" + _num(v)


def _signed(v, dec=0, prefix=""):
    return "%s%s%s" % ("+" if v >= 0 else "-", prefix, _num(abs(v), dec))


def _wib(ts_utc):
    """ISO UTC -> '3 Des 2026 13:13 WIB'. Kembalikan apa adanya bila gagal."""
    try:
        t = datetime.fromisoformat(ts_utc)
    except (TypeError, ValueError):
        return str(ts_utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    t = t.astimezone(WIB)
    return "%d %s %d %02d:%02d WIB" % (
        t.day, MONTHS[t.month - 1], t.year, t.hour, t.minute)


def _age(ts_utc, now):
    try:
        t = datetime.fromisoformat(ts_utc)
    except (TypeError, ValueError):
        return "umur tidak diketahui"
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    mins = int((now - t).total_seconds() // 60)
    if mins < 1:
        return "baru"
    if mins < 120:
        return "%d menit" % mins
    if mins < 48 * 60:
        return "%d jam" % (mins // 60)
    return "%d hari" % (mins // 1440)


# --- konfigurasi ------------------------------------------------------------

def _load_env(path=ENV_PATH):
    """Isi os.environ dari .env bila ada. Nilai yang sudah ada tidak ditimpa."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def config(env_path=ENV_PATH):
    """Kembalikan (token, chat_id). Keduanya None bila belum dikonfigurasi."""
    _load_env(env_path)
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or None,
            os.environ.get("TELEGRAM_CHAT_ID") or None)


# --- pengiriman -------------------------------------------------------------

CAPTION_LIMIT = 1024          # batas caption Telegram
PARSE_MODE = "HTML"           # <b>, <i>, <code>. Lebih aman daripada
                              # MarkdownV2, yang mewajibkan meng-escape
                              # belasan karakter biasa termasuk titik dan
                              # tanda hubung yang banyak ada di harga.


def esc(s):
    """Escape untuk HTML Telegram.

    WAJIB untuk setiap nilai yang tidak kita tulis sendiri: nama sumber, dan
    terutama teks kegagalan, yang kerap berbentuk "<urlopen error ...>" dan
    akan membuat Telegram menolak seluruh pesan dengan "can't parse entities".
    """
    return html.escape(str(s), quote=False)


def strip_tags(s):
    """Buang tag HTML, untuk cadangan teks biasa."""
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def _post(url_path, body, content_type, token, timeout):
    url = "https://api.telegram.org/bot%s/%s" % (token, url_path)
    req = urllib.request.Request(url, data=body, headers={
        "User-Agent": USER_AGENT, "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(
                e.read().decode("utf-8", errors="replace")).get("description", "")
        except Exception:
            pass
        # URL memuat token, jadi tidak pernah disertakan di pesan galat.
        raise NotifyError("Telegram menolak: HTTP %s %s" % (e.code, detail))
    except Exception as e:
        raise NotifyError(
            "Telegram tidak terjangkau: %s" % str(e).replace(token, "***"))
    if not out.get("ok"):
        raise NotifyError("Telegram menolak: %s" % out.get("description"))
    return True


def send_photo(png, caption, token, chat_id, timeout=API_TIMEOUT):
    """Kirim gambar PNG dengan caption. Caption dipotong di batas Telegram.

    Pemanggil bertanggung jawab mengirim sisa teksnya; lihat run().
    """
    boundary = "BotEmas" + os.urandom(16).hex()
    parts = []
    for name, val in (("chat_id", str(chat_id)),
                      ("caption", caption[:CAPTION_LIMIT]),
                      ("parse_mode", PARSE_MODE)):
        parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n'
                      '\r\n%s\r\n' % (boundary, name, val)).encode("utf-8"))
    parts.append(('--%s\r\nContent-Disposition: form-data; name="photo";'
                  ' filename="grafik.png"\r\nContent-Type: image/png\r\n\r\n'
                  % boundary).encode("utf-8"))
    parts.append(bytes(png))
    parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    try:
        return _post("sendPhoto", b"".join(parts),
                     "multipart/form-data; boundary=%s" % boundary,
                     token, timeout)
    except NotifyError as e:
        if "parse entities" not in str(e):
            raise
        # Pesan yang HTML-nya rusak tetap harus sampai, walau tanpa tebal.
        return send_photo_plain(png, strip_tags(caption), token, chat_id,
                                timeout)


def send_photo_plain(png, caption, token, chat_id, timeout=API_TIMEOUT):
    boundary = "BotEmas" + os.urandom(16).hex()
    parts = []
    for name, val in (("chat_id", str(chat_id)),
                      ("caption", caption[:CAPTION_LIMIT])):
        parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n'
                      '\r\n%s\r\n' % (boundary, name, val)).encode("utf-8"))
    parts.append(('--%s\r\nContent-Disposition: form-data; name="photo";'
                  ' filename="grafik.png"\r\nContent-Type: image/png\r\n\r\n'
                  % boundary).encode("utf-8"))
    parts.append(bytes(png))
    parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    return _post("sendPhoto", b"".join(parts),
                 "multipart/form-data; boundary=%s" % boundary, token, timeout)


def send_telegram(text, token, chat_id, timeout=API_TIMEOUT, parse=True):
    fields = {"chat_id": chat_id, "text": text,
              "disable_web_page_preview": "true"}
    if parse:
        fields["parse_mode"] = PARSE_MODE
    data = urllib.parse.urlencode(fields).encode("utf-8")
    try:
        return _post("sendMessage", data,
                     "application/x-www-form-urlencoded", token, timeout)
    except NotifyError as e:
        if not parse or "parse entities" not in str(e):
            raise
        # Pesan yang HTML-nya rusak tetap harus sampai, walau tanpa tebal.
        return send_telegram(strip_tags(text), token, chat_id, timeout,
                             parse=False)


# --- state ------------------------------------------------------------------

def load_state(path=STATE_PATH):
    s = {}
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            s = {}
    s.setdefault("series", {})
    s.setdefault("fail_streak", 0)
    s.setdefault("fail_alerted", False)
    s.setdefault("last_sent", None)
    s.setdefault("last_forecast", None)
    return s


def save_state(state, path=STATE_PATH):
    if path is None:
        return
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write("\n")


# --- aturan waktu -----------------------------------------------------------

def in_quiet_hours(now):
    h = now.astimezone(WIB).hour
    return h >= QUIET_START_WIB or h < QUIET_END_WIB


def split_caption(text, limit=CAPTION_LIMIT):
    """(caption, sisa). Dipotong di batas paragraf, bukan di tengah kata.

    Caption Telegram dibatasi 1.024 karakter yang tampak. Pesan ramalan
    sekarang 858, jadi muat, tetapi harga emas akan bertambah digit suatu saat
    dan pemotongan diam-diam akan memakan penafiannya.
    """
    # Telegram menghitung panjang SETELAH tag diurai, bukan panjang mentah.
    # Memakai panjang mentah akan memotong pesan yang sebenarnya muat.
    if len(strip_tags(text)) <= limit:
        return text, ""
    paras = text.split("\n\n")
    out, used = [], 0
    for i, p in enumerate(paras):
        add = len(strip_tags(p)) + (2 if out else 0)
        if out and used + add > limit:
            return "\n\n".join(out), "\n\n".join(paras[i:])
        out.append(p)
        used += add
    # Satu paragraf saja sudah melewati batas: potong keras, tidak ada
    # batas paragraf yang bisa dipakai.
    return text[:limit], text[limit:]


def forecast_due(state, now):
    """Sudah waktunya kirim ramalan harian?"""
    local = now.astimezone(WIB)
    if in_quiet_hours(now) or local.hour < FORECAST_HOUR_WIB:
        return False
    return state.get("last_forecast") != local.strftime("%Y-%m-%d")


def cooldown_active(state, now, biggest_move):
    if abs(biggest_move) > URGENT:
        return False
    last = state.get("last_sent")
    if not last:
        return False
    try:
        t = datetime.fromisoformat(last)
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return now - t < COOLDOWN


# --- pembacaan data ---------------------------------------------------------

def _latest(conn, metric, unit, daily):
    order = "obs_date DESC, ts_utc DESC, id DESC" if daily else "ts_utc DESC, id DESC"
    return conn.execute(
        "SELECT value, ts_utc, obs_date, source FROM observations"
        " WHERE metric=? AND (unit_gram IS ? OR unit_gram=?)"
        "   AND raw_ok=1 AND stale_flag=0"
        " ORDER BY " + order + " LIMIT 1",
        (metric, unit, unit),
    ).fetchone()


RATE_PRIMARY = "fxratesapi"


def _rate(conn):
    """Kurs terbaru: (nilai, sumber, ts_utc) atau None.

    Sumber utama diutamakan, cadangan hanya bila utama tidak ada. Memilih
    "baris terbaru menurut ts_utc" selalu memilih cadangan, karena kedua
    sumber disimpan dalam satu siklus dan cadangan disimpan terakhir.
    """
    sql = ("SELECT value, source, ts_utc FROM observations"
           " WHERE metric='usdidr' AND raw_ok=1 %s"
           " ORDER BY ts_utc DESC, id DESC LIMIT 1")
    row = conn.execute(sql % "AND source=?", (RATE_PRIMARY,)).fetchone()
    return row or conn.execute(sql % "").fetchone()


# --- penyusunan pesan -------------------------------------------------------

def price_report(conn, state, now):
    """Kembalikan (teks_atau_None, patokan_baru, gerakan_terbesar, disemai).

    patokan_baru hanya untuk seri yang melewati ambang. Seri yang belum punya
    patokan diberi patokan tanpa mengirim apa pun, supaya pemasangan pertama
    tidak langsung membanjiri.
    """
    moved, new_base, seeded, biggest = [], {}, [], 0.0

    for metric, unit, label, currency, daily in SERIES:
        row = _latest(conn, metric, unit, daily)
        if not row:
            continue
        value, ts_utc, obs_date, source = row
        key = "%s:%s" % (metric, unit)
        base = state["series"].get(key)
        if not base:
            seeded.append(key)
            new_base[key] = {"value": value, "at": now.isoformat(),
                             "obs": obs_date or ts_utc}
            continue
        prev = base.get("value")
        if not prev:
            continue
        change = value - prev
        pct = change / prev
        if abs(pct) <= THRESHOLD:
            continue
        if abs(pct) > abs(biggest):
            biggest = pct
        moved.append((label, currency, value, prev, change, pct,
                      ts_utc, obs_date, source, base))
        new_base[key] = {"value": value, "at": now.isoformat(),
                         "obs": obs_date or ts_utc}

    # Patokan awal disimpan walau tidak ada yang dikirim.
    for key in seeded:
        state["series"][key] = new_base.pop(key)

    if not moved:
        return None, {}, 0.0, seeded

    rate = _rate(conn)
    naik = biggest > 0
    lines = ["%s <b>Harga emas %s</b>" % ("\U0001F4C8" if naik else "\U0001F4C9",
                                          "naik" if naik else "turun"), ""]

    for (label, currency, value, prev, change, pct,
         ts_utc, obs_date, source, base) in moved:
        kata = "naik" if change > 0 else "turun"
        if currency == "IDR":
            lines.append("<b>%s</b>" % esc(label))
            lines.append("\u2022 sekarang <b>%s</b>" % _rp(value))
            lines.append("\u2022 %s <b>%s</b> (%s%%) dari %s"
                         % (kata, _rp(abs(change)),
                            _num(abs(pct) * 100, 2), _rp(prev)))
            lines.append("\u2022 harga itu terakhir kami kabarkan %s"
                         % _wib(base.get("at")))
            lines.append("\u2022 data harga %s, <i>%s</i>"
                         % (forecast.tanggal(obs_date) if obs_date
                            else _wib(ts_utc), esc(source)))
        else:
            lines.append("<b>Harga emas dunia</b>")
            lines.append("\u2022 <b>%s</b> dolar AS per ons, %s %s%% dari %s"
                         % (_num(value, 2), kata,
                            _num(abs(pct) * 100, 2), _num(prev, 2)))
            if rate:
                per_gram = value / TROY_OZ_GRAM * rate[0]
                lines.append("\u2022 setara <b>%s</b> per gram dengan kurs "
                             "sekarang" % _rp(per_gram))
                lines.append("\u2022 itu harga bahannya saja; di toko lebih "
                             "tinggi karena ada ongkos cetak batangan dan "
                             "untung penjual")
            lines.append("\u2022 data %s, <i>%s</i>" % (_wib(ts_utc), esc(source)))
        lines.append("")

    if rate:
        umur = _age(rate[2], now)
        lines.append("<i>Kurs dolar %s, %s.</i>" % (
            _rp(rate[0]),
            "baru diperbarui" if umur == "baru" else "data %s lalu" % umur))
    return "\n".join(lines).rstrip(), new_base, biggest, seeded


def health_report(state, failures, now):
    """Perbarui penghitung kegagalan. Kembalikan teks notifikasi atau None."""
    if failures:
        state["fail_streak"] = state.get("fail_streak", 0) + 1
        if state["fail_streak"] >= FAIL_STREAK_ALERT and not state["fail_alerted"]:
            state["fail_alerted"] = True
            return ("\u26A0\uFE0F <b>Bot tidak bisa mengambil harga</b>\n\n"
                    "\u2022 sudah <b>%d kali berturut-turut</b> gagal\n"
                    "\u2022 harga yang kamu lihat di sini mungkin sudah "
                    "tertinggal\n"
                    "\u2022 biasanya situs sumbernya sedang tidak bisa "
                    "dibuka, dan pulih sendiri\n\n"
                    "<b>Penyebab terakhir</b>\n%s" % (
                        state["fail_streak"],
                        "\n".join("\u2022 <code>%s</code>" % esc(f)
                                   for f in failures)))
        return None
    recovered = state.get("fail_alerted")
    state["fail_streak"] = 0
    state["fail_alerted"] = False
    if not recovered:
        return None
    return ("\u2705 <b>Harga sudah bisa diambil lagi</b>\n"
            "Semuanya normal.")


# --- satu putaran -----------------------------------------------------------

def run(conn, failures=(), now=None, sender=None, state_path=STATE_PATH,
        env_path=ENV_PATH, write_state=True, photo_sender=None):
    """Evaluasi dan kirim. Kembalikan daftar baris status untuk dicetak.

    sender(text) dan photo_sender(png, caption) dipakai menggantikan Telegram
    pada pengujian dan --dry-run. Tanpa photo_sender, ramalan dikirim sebagai
    teks biasa.
    """
    now = now or datetime.now(timezone.utc)
    state = load_state(state_path)
    out = []

    if sender is None:
        token, chat_id = config(env_path)
        if not token or not chat_id:
            # Bukan kegagalan: M1 jalan tanpa Telegram. Tapi harus terdengar,
            # karena bot yang sepi tidak bisa dibedakan dari bot yang mati.
            out.append("notifikasi mati: TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID"
                       " belum diisi")
            sender = None
        else:
            sender = lambda text: send_telegram(text, token, chat_id)
            if photo_sender is None:
                photo_sender = (lambda png, caption:
                                send_photo(png, caption, token, chat_id))

    health = health_report(state, list(failures), now)
    text, new_base, biggest, seeded = price_report(conn, state, now)

    quiet = in_quiet_hours(now)
    if text and quiet:
        # Patokan TIDAK diperbarui: gerakan tergabung ke notifikasi pertama
        # setelah jam tenang berakhir (PRD §6.2).
        out.append("jam tenang: notifikasi harga ditahan")
        text = None
    elif text and cooldown_active(state, now, biggest):
        out.append("cooldown: notifikasi harga ditahan")
        text = None
    if health and quiet:
        out.append("jam tenang: notifikasi kesehatan ditahan")
        # fail_alerted sudah diset True, jadi perlu dibatalkan agar terkirim
        # setelah jam tenang berakhir.
        state["fail_alerted"] = False
        health = None

    fc, fc_png = None, None
    if forecast_due(state, now):
        try:
            fc = forecast.message(conn)
            if fc is None:
                out.append("ramalan dilewati: riwayat belum cukup")
            else:
                fc_png = forecast.chart_png(conn)
                if fc_png is None:
                    out.append("grafik gagal dibuat, ramalan dikirim tanpa gambar")
        except Exception as e:
            # Ramalan gagal tidak boleh menjatuhkan notifikasi harga.
            out.append("ramalan GAGAL dihitung: %s" % e)

    for kind, body in (("kesehatan", health), ("harga", text),
                       ("ramalan", fc)):
        if not body:
            continue
        if sender is None:
            out.append("tidak terkirim (%s):\n%s" % (kind, body))
            continue
        try:
            if kind == "ramalan" and fc_png and photo_sender:
                caption, sisa = split_caption(body)
                photo_sender(fc_png, caption)
                if sisa:
                    sender(sisa)
            else:
                sender(body)
            out.append("notifikasi %s terkirim" % kind)
            if kind == "harga":
                state["series"].update(new_base)
                state["last_sent"] = now.isoformat()
            elif kind == "ramalan":
                state["last_forecast"] = now.astimezone(WIB).strftime("%Y-%m-%d")
        except NotifyError as e:
            # Patokan dan tanda kesehatan tidak diperbarui, jadi siklus
            # berikutnya mencoba mengirim lagi.
            if kind == "kesehatan":
                state["fail_alerted"] = False
            out.append("notifikasi %s GAGAL: %s" % (kind, e))

    if seeded:
        out.append("patokan awal disemai: " + ", ".join(sorted(seeded)))
    if not out:
        out.append("tidak ada gerakan di atas ambang %s%%"
                   % _num(THRESHOLD * 100, 1))
    if write_state:
        save_state(state, state_path)
    return out


def main(argv):
    conn = store.connect()
    if "--test" in argv:
        token, chat_id = config()
        if not token or not chat_id:
            print("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID belum diisi")
            return 1
        send_telegram("Bot emas: pesan uji. Notifikasi aktif.", token, chat_id)
        print("pesan uji terkirim")
        return 0
    dry = "--dry-run" in argv
    sender = photo = None
    if dry:
        sender = lambda text: print("--- teks ---\n%s\n---" % text)
        photo = lambda png, caption: print(
            "--- gambar %d byte, caption %d karakter ---\n%s\n---"
            % (len(png), len(caption), caption))
    for line in run(conn, sender=sender, photo_sender=photo,
                    write_state=not dry):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
