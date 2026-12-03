# Bot Emas

Pemantau harga emas Indonesia dengan notifikasi Telegram dan ramalan harga.

Spesifikasi lengkap: [PRD.md](PRD.md). Dasar pemilihan metode ramalan:
[LITERATURE.md](LITERATURE.md).

Repo privat. Cron 30 menit, bukan 15, karena GitHub menagih Actions repo privat
per job dibulatkan ke atas ke menit terdekat: 15 menit akan melewati kuota
gratis 2.000 menit per bulan sekitar hari ke-21.

## Status

**M1-M4 selesai** — pengambilan data, validasi, penyimpanan, notifikasi
Telegram, evaluasi baseline, dan ramalan dengan interval ketidakpastian.

| Tahap | Isi | Status |
|---|---|---|
| M1 | Ambil data, validasi, SQLite | selesai |
| M2 | Notifikasi Telegram, aturan kebisingan, health check | selesai |
| M3 | Pengumpulan riwayat berjalan, baseline naif dievaluasi | selesai |
| M4 | Model ramalan, laporan akurasi walk-forward | selesai |

## Menjalankan

Tanpa instalasi apa pun. Hanya butuh Python 3 standard library.

```bash
python3 collect.py
```

```bash
python3 collect.py --status
```

```bash
python3 test_bot.py
```

Lihat notifikasi apa yang akan dikirim, tanpa mengirim dan tanpa mengubah patokan:

```bash
python3 notify.py --dry-run
```

Kirim satu pesan uji ke Telegram:

```bash
python3 notify.py --test
```

Evaluasi baseline dan cakupan interval, tulis ulang `BASELINE.md` dan
`data/coverage.json` (butuh ~75 detik):

```bash
python3 evaluate.py --report
```

Lihat ramalan sekarang:

```bash
python3 forecast.py
```

Backfill riwayat, dijalankan sekali saja:

```bash
python3 backfill.py --delay 1.5
```

Bangun gold.db untuk kueri SQL manual, kapan pun diperlukan:

```bash
python3 collect.py --rebuild-db
```

## Mengapa CSV, bukan SQLite, yang di-commit

SQLite berbentuk biner, sehingga git menyimpan blob baru utuh setiap commit.
Dengan siklus 30 menit, yaitu sekitar 1.440 commit per bulan dikali basis data
6 MB, repo akan tumbuh beberapa gigabyte per bulan dan melewati batas peringatan
GitHub dalam hitungan hari.

CSV hanya ditambah di akhir, jadi git menyimpan selisihnya saja. Terukur: lima
siklus berurutan menambah **3 KiB**, sekitar 0,6 KiB per siklus, atau sekitar
1,7 MB per bulan. Seluruh repo termasuk 24.342 baris data berukuran 230 KiB
terkompresi.

`--revalidate` adalah satu-satunya operasi yang menulis ulang seluruh CSV,
karena ia mengubah baris yang sudah ada.

## Isi

| Berkas | Isi |
|---|---|
| `sources.py` | Pengambilan dan penguraian dari gold-api.com, fxratesapi.com, harga-emas.org |
| `store.py` | Skema SQLite dan pemeriksaan integritas |
| `collect.py` | Satu siklus: ambil, validasi, simpan, notifikasi |
| `notify.py` | Notifikasi Telegram: ambang, cooldown, jam tenang, health check |
| `evaluate.py` | Evaluasi walk-forward: baseline titik dan cakupan interval |
| `garch.py` | GARCH(1,1)-t, Nelder-Mead, kuantil t dan normal, FHS. Semua tanpa dependensi |
| `forecast.py` | Ramalan titik dan rentang yang dikirim ke pengguna |
| `chart.py` | Penulis PNG dan grafik harga, ditulis sendiri karena tanpa dependensi |
| `data/coverage.json` | Cakupan interval terukur, dibaca `forecast.py` |
| `BASELINE.md` | Hasil evaluasi baseline, dihasilkan `evaluate.py --report` |
| `backfill.py` | Tarik riwayat harian sejak 22 Februari 2023 |
| `test_bot.py` | Pemeriksaan mandiri berbasis assert, termasuk parser terhadap HTML nyata |
| `testdata/` | Salinan HTML nyata untuk menguji parser tanpa jaringan |
| `data/notify_state.json` | Patokan harga terakhir dinotifikasi dan penghitung kegagalan. Di-commit, karena runner tidak punya memori antar siklus |
| `data/observations.csv` | **Sumber kebenaran.** Teks yang hanya ditambah di akhir, di-commit ke git |
| `gold.db` | Turunan untuk analisis manual. Diabaikan git; bangun dengan `python3 collect.py --rebuild-db` |

## Data yang dikumpulkan

| Metrik | Satuan | Sumber | Frekuensi |
|---|---|---|---|
| `spot_xauusd` | USD per troy ounce | gold-api.com | tiap siklus |
| `usdidr` | IDR per USD | fxratesapi.com, cadangan open.er-api.com | tiap jam |
| `lm_pegadaian` | IDR per gram, per ukuran batangan | harga-emas.org | sekali sehari |
| `lm_antam` | IDR per gram, per ukuran batangan | harga-emas.org | sekali sehari, **sudah berhenti diperbarui** |
| `pluang` | IDR per gram | harga-emas.org | sekali sehari |

Cakupan riwayat berbeda per seri, dan ini sudah dipetakan:

| Seri | Hari terpakai | Rentang | Blok terpanjang |
|---|---|---|---|
| `pluang` | 1.358 dari 1.380 | 2023-02-22 .. 2026-12-02 | 1.347 hari |
| `lm_pegadaian` | 411 dari 515 | 2025-07-07 .. 2026-12-03 | 326 hari, lalu lubang 3,5 bulan, lalu 80 hari |
| `lm_antam` | 444 | 2025-07-07 .. 2026-10-23 | 401 hari, lalu berhenti |

Backfill penuh sudah dijalankan: 1.363 dari 1.377 halaman berhasil. Delapan
belas tanggal di Feb-Jun 2023 memang tidak punya tabel harga, sebagian besar
hari Minggu.

Sumbernya kadang menaruh sampah di sel harga sehingga parser menghasilkan
1 rupiah per gram. Pemeriksaan rentang menandai 58 baris seperti itu pada 7
tanggal. Baris bertanda tetap disimpan dengan `raw_ok=0` agar bisa diselidiki,
tetapi tidak dipakai sebagai harga.

## Hal yang mudah salah

Empat jebakan yang sudah ditemukan dan ditangani. Jangan dihapus tanpa
membaca alasannya.

1. **Kolom Antam di harga-emas.org basi.** Pada 3 Desember 2026 stempelnya 23
   Oktober 2026, tertinggal enam minggu, sementara kolom Pegadaian harian. Seri
   kanonik kita adalah Pegadaian. Stempel tanggal diurai dan dibandingkan;
   selisih lebih dari sehari ditandai `KOLOM BASI`.
2. **Angka tabel adalah harga per batangan, bukan per gram,** walaupun
   headernya menulis "per Gram". Baris 1000 gram berbunyi Rp2.290.144.000.
3. **Nama bulan di URL riwayat memakai ejaan situs itu, termasuk salah tulis
   `Febuari`.** Memakai `Februari` yang benar menghasilkan 404 dan akan
   menghilangkan seluruh bulan Februari dari data latih. Stempel tanggal justru
   memakai `Februari` yang benar, jadi keduanya harus diterima.
4. **Halaman riwayat untuk hari ini membalas HTTP 307.** Harga hari ini diambil
   dari homepage. Satu parser melayani kedua tata letak karena kolom dicari
   lewat teks header, bukan posisinya.
5. **Kolom yang tersedia berbeda menurut tanggal.** Halaman 2023 sampai
   pertengahan 2025 hanya punya Pluang. Parser mengambil apa pun yang ada dan
   tidak menuntut kolom tertentu, karena menuntut `Pegadaian` membuat seluruh
   backfill 2023 gagal.
6. **Penanda backfill adalah `pluang`, bukan `lm_pegadaian`.** Hanya Pluang yang
   ada di setiap halaman. Memakai lm_pegadaian sebagai penanda akan membuat
   tanggal lama dianggap belum diambil selamanya, lalu diambil ulang tiap kali
   backfill dijalankan.
7. **Ambang lompatan diskalakan akar jarak hari** (`10% x sqrt(hari)`, batas
   60%), bukan tetap 10%. Ini bug nyata yang pernah terjadi: harga hari ini
   disimpan lebih dulu, lalu backfill menyimpan data 2025, dan pemeriksaan
   membandingkan tiap baris lampau ke harga hari ini. Akibatnya 1.905 baris
   tertandai rusak padahal benar. Pembanding sekarang hari kalender sebelumnya.
8. **Deteksi kolom basi ada di `store.check()`, bukan di parser.** Kalau ada di
   parser, `--revalidate` membuangnya dan baris lm_antam bertanggal hari ini
   akan terbaca seperti harga hari ini padahal stempelnya Oktober.
9. **`sitemap-history.xml` tertinggal.** Berhenti di 30 November 2026 padahal
   halaman Desember ada. Backfill menghitung tanggal dari kalender, bukan dari
   sitemap.

10. **`git diff --quiet -- data/` tidak melihat file baru.** `data/notify_state.json`
   lahir belum terlacak pada siklus pertama. Kalau penjaga commit-balik memakai
   `git diff`, file itu terlewat, patokan harga disemai ulang tiap siklus, dan
   notifikasi tidak pernah terkirim. Penjaganya memakai `git status --porcelain`.

11. **Kurs yang ditampilkan harus dari sumber utama, bukan baris terbaru.**
   Kedua sumber kurs disimpan dalam satu siklus, dan cadangan disimpan terakhir.
   `ORDER BY ts_utc DESC` karena itu selalu memilih cadangan. `notify._rate`
   memilih `fxratesapi` lebih dulu dan jatuh ke cadangan hanya bila utama kosong.

12. **Seri harian berumur lebih dari satu hari ditandai basi,** jadi uji ambang
   notifikasi tidak bisa memakai tanggal lampau: `notify` memang mengabaikan
   baris basi. Pengujian ambang memakai seri tick (spot), yang tidak punya
   `obs_date` sehingga tidak pernah basi.

13. **Lubang riwayat `lm_pegadaian` 29 Mei - 14 September 2026 ada di sumbernya,
   bukan di backfill.** Halaman harian untuk tanggal-tanggal itu memang tidak
   punya kolom Pegadaian, sementara kolom Antam dan Pluang ada. Diperiksa
   dengan mengambil ulang 2026-03-30, 2026-07-01 dan 2026-11-03 secara
   langsung. Jangan jalankan ulang backfill untuk mengisinya; tidak akan terisi.

14. **Baris `stale_flag=1` harus dibuang dari evaluasi ramalan.** Kolom Antam
   yang berhenti di 23 Oktober 2026 tetap disajikan halaman depan setiap hari,
   jadi memakainya menyuntik return nol yang tidak pernah terjadi: volatilitas
   terukur mengecil dan baseline naif tampak lebih akurat daripada sebenarnya.

15. **Pasangan `(t, t+h)` harus dibentuk menurut kalender, bukan urutan baris.**
   Seri ini berlubang. Dengan urutan baris, "horizon 1 hari" di tepi lubang 109
   hari diam-diam menjadi horizon 110 hari.

16. **Uji Diebold-Mariano butuh koreksi Newey-West untuk h>1.** Jendela target
   bertumpang tindih, jadi galatnya berkorelasi. Tanpa koreksi, p terlalu kecil
   dan keunggulan palsu terlihat signifikan.

17. **Tes tidak boleh memanggil fungsi `collect.py` tanpa `csv_path`.** Pernah
   terjadi: `test_catchup_*` memanggil `collect._catchup` dengan csv_path
   bawaan, dan tiga baris bernilai 2.000.000 dengan `source='uji'` masuk ke
   riwayat `pluang` yang di-commit. Akibatnya volatilitas terukur naik dari
   1,015% ke 1,242% dan sigma satu-langkah GARCH meledak ke 7,955%.
   `test_csv_has_no_foreign_sources` menjaga ini sekarang.

18. **Penskalaan sqrt(h) salah di seri ini.** Autokorelasi lag-1 sekitar +0,145
   membuat varians 7 hari 1,25 kali h x varians harian. Tanpa koreksi rasio
   varians, setiap metode interval kurang-cakup 6-9 pp pada horizon 7 hari.

19. **Interval 80% harus diuji terpisah dari 95%.** GARCH-t hampir tepat pada
   95% (-1,55 pp) tetapi salah 22,28 pp pada 80%. Menguji satu tingkat saja
   akan melewatkan kegagalan itu sepenuhnya.

20. **nu Student-t yang sangat rendah (2,7-3,3) adalah gejala, bukan hasil.**
   Ia muncul karena 11%-22% return harian tepat nol. t terstandar dengan nu
   sekecil itu punya kuantil tengah LEBIH SEMPIT daripada normal, jadi
   intervalnya menyempit justru saat seharusnya melebar.

21. **`garch.filter_var` wajib dipakai di antara pemasangan ulang.** Cakupan
   walk-forward memasang GARCH tiap 25 origin demi biaya, tetapi varians
   bersyaratnya harus tetap dijalankan maju. Memakai `next_var` dari saat
   pemasangan akan membekukan sigma puluhan hari dan membuat angka cakupannya
   tidak berarti.

22. **Caption Telegram dibatasi 1.024 karakter.** Pesan ramalan sekarang 914
   karakter terlihat, jadi muat, tetapi harga emas akan bertambah digit suatu
   saat.
   `notify.split_caption` memotong di batas paragraf dan mengirim sisanya
   sebagai pesan terpisah, supaya penafiannya tidak hilang diam-diam.

23. **Label sumbu grafik harus angka rupiah penuh.** Label `2.363` akan
   dibaca orang awam sebagai dua ribu tiga ratus rupiah, bukan dua juta tiga
   ratus enam puluh tiga ribu. Sembilan digit muat di margin kiri.

24. **`sendPhoto` memakai multipart, bukan form biasa.** Batas boundary-nya
   dibuat dari `os.urandom(16).hex()`, karena boundary tetap bisa saja muncul
   di dalam byte PNG dan memotong badan permintaan di tempat yang salah.

25. **Satu tag HTML rusak menjatuhkan seluruh pesan.** Telegram membalas
   `can't parse entities` dan tidak mengirim apa pun. Teks kegagalan paling
   berbahaya karena kerap berbentuk `<urlopen error ...>`; semuanya harus
   lewat `notify.esc()`. Ada jaring pengaman yang mengulang tanpa
   `parse_mode`, tetapi itu cadangan, bukan izin untuk ceroboh.

26. **Batas caption 1.024 dihitung SETELAH tag diurai.** Pesan ramalan 970
   karakter mentah tetapi hanya 858 yang tampak. Memakai panjang mentah akan
   memotong pesan yang sebenarnya muat, jadi `split_caption` mengukur dengan
   `strip_tags`.

27. **Tesnya harus memakai satuan yang sama.** Setelah `split_caption`
   diperbaiki, `test_forecast_message_fits_telegram_caption` masih mengukur
   `len(cap)` mentah. Saat blok ringkasan ditambahkan, tes itu gagal pada 1.026
   mentah padahal yang terlihat hanya 914 — dan hampir memaksa pemotongan isi
   yang sebenarnya tidak perlu. Memperbaiki kode tanpa memperbaiki satuan di
   tesnya meninggalkan jebakan yang menyala di kemudian hari.

## Ramalan

Titik ramalan: naif + drift. Rentang: **EWMA(0,94) dengan koreksi rasio
varians**, kuantil normal. Metode rentang itu **dipilih dari pengukuran**, bukan
dari asumsi: lima metode dibandingkan walk-forward atas tiga seri, dua horizon
dan dua tingkat kepercayaan, dan peringkatnya ada di [BASELINE.md](BASELINE.md).

GARCH(1,1) dengan inovasi Student-t, yang semula ditetapkan PRD §9.3, adalah
yang **terburuk** dari lima: rata-rata selisih cakupan 8,06 pp, dengan kasus
terburuk interval 80% yang hanya mencakup 57,72%. Penyebabnya bukan GARCH,
melainkan asumsi Student-t-nya. Harga emas fisik sering ditahan sehari penuh,
jadi 11%-22% return hariannya tepat nol; MLE menanggapi lonjakan massa di nol
itu dengan nu 2,7-3,3, dan Student-t terstandar dengan nu sekecil itu punya
kuantil **tengah** lebih sempit daripada normal. Kodenya tetap ada di
`garch.py` karena laporan mingguan membandingkannya; kalau suatu saat ia
menang, laporan akan menunjukkannya.

Ramalan dikirim sekali sehari setelah jam 8 WIB sebagai **gambar PNG** berisi
grafik 60 hari terakhir dengan pita ramalannya, plus caption penjelasan.

### Tipografi

Pesan dikirim dengan `parse_mode=HTML`: judul tebal, kata kunci miring, dan
daftar berbulir. HTML dipilih, bukan MarkdownV2, karena MarkdownV2 mewajibkan
meng-escape belasan karakter biasa termasuk titik dan tanda hubung, yang
justru paling banyak muncul di angka harga.

Setiap nilai yang bukan tulisan kita sendiri harus lewat `notify.esc()`,
terutama teks kegagalan: bentuk `<urlopen error ...>` akan dibaca Telegram
sebagai tag dan menjatuhkan **seluruh** pesan dengan `can't parse entities`.
Itu berarti notifikasi hilang, bukan sekadar jelek. `test_all_messages_are_valid_telegram_html`
memeriksa tag berpasangan dan tidak ada `<` mentah di keempat jenis pesan.

Kalau Telegram tetap menolak, `send_telegram` dan `send_photo` mengulang
sekali tanpa `parse_mode` dengan tag dibuang. Pesan sampai tanpa tebal, bukan
hilang.

### Bahasa pesan

Pesan Telegram ditulis untuk pembaca yang tidak mengenal istilah statistik.
Tidak ada kata "naif", "drift", "EWMA", "GARCH", "kuantil", "walk-forward",
"varians", "volatilitas", "premium" atau "cakupan empiris" di dalamnya; semua
itu ada di sini dan di [BASELINE.md](BASELINE.md) untuk yang mau memeriksa.
`test_messages_are_free_of_technical_jargon` menegakkan aturan itu atas
keempat jenis pesan, jadi istilah teknis tidak bisa menyelinap masuk lagi.

Terjemahan yang dipakai:

| Di dalam kode dan laporan | Di pesan Telegram |
|---|---|
| Interval 80% | "kemungkinan besar", dijelaskan sebagai "8 dari 10 kali" |
| Cakupan empiris 82,14% | "kenyataannya kena 8,2 dari 10" |
| Premium batangan | "ongkos cetak batangan dan untung penjual" |
| Titik ramalan tidak signifikan | "tebakan arah kami tidak lebih baik daripada menebak acak" |
| Harga spot XAU/USD | "harga emas dunia, sekian dolar AS per ons" |

Setiap pesan ramalan selalu memuat rentangnya, ketepatan rentang itu apa
adanya, dan penafian bahwa ini bukan saran keuangan.

### Grafik

`chart.py` menulis PNG sendiri: RGB 8-bit tanpa interlace, satu IHDR, satu
IDAT berisi scanline yang dikompresi zlib, lalu IEND. Fontnya hanya angka dan
beberapa tanda baca, 3x5 piksel. Itu disengaja — semua kata ada di caption,
dan font huruf lengkap berarti ~70 glif yang harus ditulis tangan tanpa ada
yang membutuhkannya.

Warna: biru untuk harga yang sudah terjadi, titik merah untuk hari ini, hijau
tua untuk rentang 8 dari 10, hijau muda untuk rentang 9,5 dari 10.

## Baseline titik

Hasil terukur ada di [BASELINE.md](BASELINE.md). Ringkasnya: dari 6 kombinasi
seri-horizon, naif+drift tidak mengalahkan naif pada satu pun, dan p
Diebold-Mariano terkecil adalah 0,874. Itu sejalan dengan literatur
([LITERATURE.md](LITERATURE.md)): pada horizon sehari, random walk tidak
terkalahkan.

Dua hal yang membuat angka arah mudah disalahbaca, dan karena itu dilaporkan
eksplisit:

- **Akurasi arah naif+drift sama persis dengan proporsi hari naik.** Drift emas
  positif, jadi model itu selalu menebak "naik" dan benar tepat pada hari naik.
  Membandingkan ke 50% akan menyimpulkan ada sinyal padahal tidak ada.
- **11%-22% pasangan horizon 1 hari datar**, karena harga fisik sering ditahan
  sehari penuh. Hari datar dihitung "tidak naik", sehingga proporsi hari naik
  `lm_pegadaian` cuma 40,29% walau harganya naik 25,6% sepanjang periode.

## Notifikasi

Aturan yang berlaku (PRD §6):

| Hal | Nilai | Alasan |
|---|---|---|
| Ambang | 0,5% | Keputusan pengguna |
| Pembanding | harga **terakhir dinotifikasi** | Dibanding ke siklus sebelumnya, tren naik 0,1% berulang tidak pernah memicu apa pun walau totalnya 3%; dan harga yang bergetar di sekitar ambang mengirim terus-menerus |
| Cooldown | 30 menit | Dilewati bila gerakan >2% |
| Jam tenang | 22.00–06.00 WIB | Gerakan digabung ke notifikasi pertama setelahnya, karena patokan tidak diperbarui selama jam tenang |
| Health check | 2 siklus gagal berurutan | Bot yang sepi ambigu: "harga stabil" tidak bisa dibedakan dari "bot mati tiga hari lalu" |

Yang dinotifikasi hanya satu seri: harga Logam Mulia Pegadaian 1 gram dalam
rupiah. Spot XAU/USD dan kurs USD/IDR tetap dikumpulkan sebagai data untuk
ramalan dan riwayat, tetapi tidak memicu notifikasi, karena pengguna membeli di
toko emas di dalam negeri dan tidak dapat membelanjakan harga dunia.

Akibatnya notifikasi harga paling banyak sekali sehari, bukan realtime: harga
logam mulia hanya berubah sekali sehari, dan spot adalah satu-satunya seri yang
bergerak tiap siklus. Cron 30 menit masih diperlukan untuk mengumpulkan spot
dan kurs serta mengisi tanggal yang bolong.

Baris yang `raw_ok=0` atau `stale_flag=1` tidak pernah memicu notifikasi. Nilai
sampah dan kolom yang berhenti diperbarui tidak boleh terbaca sebagai harga
sekarang.

Pada pemasangan pertama, patokan disemai tanpa mengirim apa pun. Tanpa itu,
siklus pertama akan mengirim notifikasi untuk "perubahan" dari ketiadaan.

Notifikasi harga dan pesan harian sama-sama diakhiri blok **Posisi harga
sekarang**: selisih terhadap seminggu dan sebulan lalu, rentang pergerakan
sebulan terakhir, dan peringkat harga sekarang di dalam rentang itu. Gunanya
memutuskan sendiri mau menjual sekarang atau menahan dulu.

Blok itu berisi fakta, bukan anjuran. Bot tidak pernah menulis "jual", "beli"
atau "tahan", karena tebakan arahnya sudah diuji dan tidak lebih baik daripada
menebak acak (BASELINE.md). Anjuran dari sistem seperti itu cuma kepercayaan
diri tanpa dasar.

Titik acuan yang lebih jauh dari 5 hari dari target dihilangkan, bukan dipakai
dengan label tanggal yang salah: data punya lubang, jadi "sebulan lalu" kadang
tidak punya barisnya.

## Rahasia

`TELEGRAM_BOT_TOKEN` dan `TELEGRAM_CHAT_ID` disimpan sebagai GitHub Actions
Secrets, dan untuk pengembangan lokal di `.env` yang sudah masuk `.gitignore`.
Token bot yang bocor memungkinkan orang lain mengirim pesan sebagai bot ini,
jadi token tidak boleh masuk kode atau log. URL API Telegram memuat token di
dalam path-nya, jadi `notify.py` tidak pernah memasukkan URL ke pesan galat;
`test_notify_error_never_leaks_token` menjaga itu.

Tanpa kedua rahasia itu bot tetap mengumpulkan data dan mencetak baris
`notifikasi mati: ...` setiap siklus.
