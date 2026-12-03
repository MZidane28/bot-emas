#!/usr/bin/env python3
"""Grafik harga sebagai PNG, tanpa dependensi.

Bot ini tidak memakai paket luar sama sekali (lihat README), jadi penulis PNG
dan fontnya ditulis sendiri. PNG yang dihasilkan adalah RGB 8-bit tanpa
interlace: satu IHDR, satu IDAT berisi scanline yang dikompresi zlib dengan
byte filter 0 di depan setiap baris, lalu IEND.

Fontnya hanya angka dan beberapa tanda baca, 3x5 piksel. Itu disengaja: semua
kata ada di caption pesan Telegram, bukan di dalam gambar. Font huruf lengkap
berarti ~70 glif yang harus ditulis tangan, dan tidak ada yang membutuhkannya
karena caption memuat 1.024 karakter.
"""

import math
import struct
import zlib

# --- PNG --------------------------------------------------------------------

def png_bytes(width, height, rgb):
    """PNG RGB 8-bit dari bytearray berukuran width*height*3."""
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    row = width * 3
    for y in range(height):
        raw.append(0)                      # filter 0: tanpa prediksi
        raw += rgb[y * row:(y + 1) * row]
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


# --- font angka 3x5 ---------------------------------------------------------

GLYPHS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "001", "001"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "001"),
    ".": ("000", "000", "000", "000", "010"),
    "/": ("001", "001", "010", "100", "100"),
    "-": ("000", "000", "111", "000", "000"),
    "+": ("000", "010", "111", "010", "000"),
    "%": ("101", "001", "010", "100", "101"),
    " ": ("000", "000", "000", "000", "000"),
}
GLYPH_W, GLYPH_H = 3, 5


class Canvas:
    def __init__(self, width, height, bg=(255, 255, 255)):
        self.w, self.h = width, height
        self.px = bytearray(bytes(bg) * (width * height))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def rect(self, x0, y0, x1, y1, c):
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        for y in range(max(y0, 0), min(y1 + 1, self.h)):
            for x in range(max(x0, 0), min(x1 + 1, self.w)):
                self.set(x, y, c)

    def line(self, x0, y0, x1, y1, c, thick=1):
        """Bresenham. thick melebarkan tegak lurus kasar, cukup untuk grafik."""
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        steep = dy > dx
        while True:
            for t in range(thick):
                off = t - thick // 2
                if steep:
                    self.set(x0 + off, y0, c)
                else:
                    self.set(x0, y0 + off, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def dot(self, cx, cy, r, c):
        for y in range(-r, r + 1):
            for x in range(-r, r + 1):
                if x * x + y * y <= r * r:
                    self.set(cx + x, cy + y, c)

    def text(self, x, y, s, c, scale=2):
        """Tulis angka. Kembalikan lebar yang terpakai."""
        cx = x
        for ch in str(s):
            g = GLYPHS.get(ch)
            if g is None:
                cx += (GLYPH_W + 1) * scale
                continue
            for ry, rowbits in enumerate(g):
                for rx, bit in enumerate(rowbits):
                    if bit == "1":
                        self.rect(cx + rx * scale, y + ry * scale,
                                  cx + rx * scale + scale - 1,
                                  y + ry * scale + scale - 1, c)
            cx += (GLYPH_W + 1) * scale
        return cx - x

    def text_width(self, s, scale=2):
        return len(str(s)) * (GLYPH_W + 1) * scale


def text_w(s, scale=2):
    return len(str(s)) * (GLYPH_W + 1) * scale


# --- grafik harga -----------------------------------------------------------

BG = (255, 255, 255)
GRID = (226, 229, 233)
AXIS = (140, 146, 153)
HIST = (31, 111, 235)          # biru: harga yang sudah terjadi
BAND95 = (214, 240, 222)       # hijau muda: rentang 95%
BAND80 = (150, 213, 172)       # hijau tua: rentang 80%
NOW = (209, 36, 47)            # merah: harga hari ini
LABEL = (90, 96, 104)

WIDTH, HEIGHT = 760, 420
PAD_L, PAD_R, PAD_T, PAD_B = 98, 40, 24, 44


def _nice_step(span, target=4):
    """Jarak garis bantu yang berupa angka bulat.

    Tanpa ini labelnya menjadi 2.558.211 dan 2.455.693, yang terbaca seperti
    presisi palsu dan susah dibandingkan dengan cepat.
    """
    raw = span / float(target)
    if raw <= 0:
        return 1.0
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in (1.0, 2.0, 2.5, 5.0):
        if raw <= mag * m:
            return mag * m
    return mag * 10.0


def _rupiah(v):
    """2363000 -> '2.363.000'. Angka penuh, bukan ribuan.

    Label '2.363' akan dibaca orang awam sebagai dua ribu tiga ratus rupiah.
    Sembilan digit muat di margin kiri, jadi tidak ada alasan menyingkatnya.
    """
    return "{:,}".format(int(round(v))).replace(",", ".")


def price_chart(dates, values, bands=None, width=WIDTH, height=HEIGHT):
    """PNG grafik harga.

    dates, values : riwayat harga, urut tanggal
    bands         : {hari_ke: {"0.8": (bawah, atas), "0.95": (bawah, atas)}}
                    untuk hari 1..n setelah titik terakhir. None = tanpa ramalan.
    """
    if not values:
        raise ValueError("tidak ada data")
    c = Canvas(width, height, BG)
    x0, x1 = PAD_L, width - PAD_R
    y0, y1 = PAD_T, height - PAD_B

    ahead = max(bands) if bands else 0
    n = len(values)
    total = (n - 1) + ahead

    lows = [min(values)]
    highs = [max(values)]
    if bands:
        for b in bands.values():
            lows.append(b["0.95"][0])
            highs.append(b["0.95"][1])
    lo, hi = min(lows), max(highs)
    span = (hi - lo) or 1.0
    lo -= span * 0.08
    hi += span * 0.08
    span = hi - lo

    def px(i):
        return x0 + int(round((x1 - x0) * i / float(total or 1)))

    def py(v):
        return y1 - int(round((y1 - y0) * (v - lo) / span))

    # Garis bantu mendatar dan labelnya, pada kelipatan bulat.
    step = _nice_step(span)
    v = math.ceil(lo / step) * step
    while v <= hi:
        y = py(v)
        c.line(x0, y, x1, y, GRID)
        lab = _rupiah(v)
        c.text(x0 - 12 - text_w(lab), y - 5, lab, LABEL)
        v += step

    # Rentang ramalan, digambar sebelum garis harga supaya tidak menutupinya.
    if bands:
        base = values[-1]
        bi = px(n - 1)
        for key, col in (("0.95", BAND95), ("0.8", BAND80)):
            prev = (bi, py(base), py(base))
            for k in sorted(bands):
                b = bands[k][key]
                xk = px(n - 1 + k)
                top_a, top_b = prev[1], py(b[1])
                bot_a, bot_b = prev[2], py(b[0])
                for x in range(prev[0], xk + 1):
                    f = (x - prev[0]) / float(max(xk - prev[0], 1))
                    ty = int(round(top_a + (top_b - top_a) * f))
                    by = int(round(bot_a + (bot_b - bot_a) * f))
                    c.rect(x, ty, x, by, col)
                prev = (xk, py(b[1]), py(b[0]))

    # Garis harga.
    for i in range(n - 1):
        c.line(px(i), py(values[i]), px(i + 1), py(values[i + 1]), HIST, 2)

    # Sumbu.
    c.line(x0, y1, x1, y1, AXIS)
    c.line(x0, y0, x0, y1, AXIS)

    # Harga hari ini: garis putus-putus mendatar, supaya terlihat apakah
    # rentang ramalan berada di atas atau di bawah harga sekarang.
    ynow = py(values[-1])
    for x in range(x0, x1, 8):
        c.line(x, ynow, min(x + 4, x1), ynow, NOW)

    # Pembatas antara yang sudah terjadi dan yang diramalkan.
    if bands:
        xnow = px(n - 1)
        for y in range(y0, y1, 8):
            c.line(xnow, y, xnow, min(y + 4, y1), AXIS)

    # Titik harga sekarang.
    c.dot(px(n - 1), py(values[-1]), 5, NOW)

    # Label tanggal: awal, hari ini, akhir ramalan.
    def datelab(d):
        return "%02d/%02d" % (d.day, d.month)

    marks = [(0, dates[0]), (n - 1, dates[-1])]
    if bands:
        from datetime import timedelta
        marks.append((total, dates[-1] + timedelta(days=ahead)))
    for i, d in marks:
        lab = datelab(d)
        x = px(i)
        c.line(x, y1, x, y1 + 4, AXIS)
        c.text(min(max(x - text_w(lab) // 2, 2), width - text_w(lab) - 2),
               y1 + 10, lab, LABEL)

    return png_bytes(width, height, c.px)
