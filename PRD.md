# PRD — Bot Pemantau & Peramal Harga Emas Indonesia

**Status:** Draft v1
**Tanggal:** 2026-12-03
**Pemilik:** Zidane

---

## 1. Ringkasan

Sebuah bot yang memantau harga emas, mengirim notifikasi Telegram ketika harga
bergerak melewati ambang tertentu, dan memberikan ramalan harga jangka pendek
beserta ukuran ketidakpastiannya.

Sistem berjalan tanpa server sendiri (GitHub Actions cron), menyimpan riwayat
harga di SQLite yang di-commit kembali ke repo, dan tidak melakukan transaksi
apa pun.

## 2. Masalah

Harga emas Antam berubah setiap hari, tetapi untuk mengetahuinya seseorang
harus membuka situs secara manual. Tidak ada cara pasif untuk mengetahui kapan
harga bergerak cukup besar untuk menjadi penting. Selain itu, tidak ada
gambaran arah harga ke depan yang disertai kejujuran tentang seberapa besar
ketidakpastiannya.

## 3. Pengguna

Satu orang (pemilik). Tidak ada kebutuhan multi-user, autentikasi, atau
dashboard web pada v1.

## 4. Lingkup

### 4.1 Termasuk (v1)

| # | Kemampuan |
|---|-----------|
| F1 | Ambil harga spot XAU/USD secara berkala |
| F2 | Ambil kurs USD/IDR secara berkala |
| F3 | Ambil harga jual Logam Mulia Pegadaian sekali sehari, seluruh satuan batangan |
| F4 | Simpan seluruh pengamatan ke SQLite dengan timestamp dan nama sumber |
| F3b | Ambil **semua** kolom harga yang ada di halaman dalam satu permintaan (`lm_antam`, `lm_pegadaian`, `pluang`), karena kolom yang tersedia berbeda menurut tanggal dan scraping ulang harus dihindari |
| F5 | Kirim notifikasi Telegram bila harga bergerak > ambang dari harga terakhir yang dinotifikasi |
| F6 | Kirim notifikasi kegagalan bila pengambilan data gagal berulang |
| F7 | Ramalkan harga Antam 1 hari dan 7 hari ke depan, sebagai rentang |
| F8 | Laporkan akurasi model dibandingkan baseline naif, secara terbuka |

### 4.2 Tidak termasuk (sengaja)

- Eksekusi pembelian atau penjualan emas, otomatis maupun semi-otomatis.
- Saran investasi atau rekomendasi beli/jual. Output sistem adalah data dan
  ketidakpastiannya, bukan nasihat keuangan.
- Dashboard web, aplikasi mobile, atau antarmuka selain Telegram.
- Dukungan multi-pengguna.
- Harga emas selain Logam Mulia Pegadaian (UBS, Galeri24, Pluang) pada v1.
- **Harga buyback.** Dibatalkan dari v1 pada 3 Desember 2026: satu-satunya
  angka buyback di sumber kita ("Harga pembelian kembali: Rp2.421.000/grm")
  menempel pada kolom Antam yang basi, dan halaman riwayat harian tidak memuat
  buyback sama sekali. Melaporkan buyback dari stempel enam minggu lalu lebih
  buruk daripada tidak melaporkannya.

## 5. Sumber data

### 5.1 Harga spot XAU/USD

| Peran | Sumber | Catatan |
|---|---|---|
| Utama | `gold-api.com` | Tanpa API key, realtime tanpa rate limit menurut FAQ-nya. Endpoint riwayat dibatasi 10 permintaan/jam. |
| Cadangan | *belum ditentukan* | `xaus.com` dicoba dan endpoint-nya tidak ditemukan (404). Perlu dicari cadangan lain. |

Keduanya adalah layanan gratis pihak ketiga tanpa SLA. Klaim "tanpa rate limit"
berasal dari halaman vendor dan harus diverifikasi ulang sebelum diandalkan.
Sistem harus tetap benar ketika salah satu mati.

### 5.2 Kurs USD/IDR

**Sumber utama: `api.fxratesapi.com`** — tanpa API key, dan mengembalikan
timestamp menit berjalan, bukan kurs penutupan H-1. Ini satu-satunya sumber
intraday tanpa key yang berhasil dari semua kandidat yang diuji (§15).

**Cadangan: `open.er-api.com`** — tanpa key, harian, dipakai bila kuota
fxratesapi habis atau endpoint utamanya mati.

Batasan kuota yang mengikat: free tier fxratesapi dilaporkan **1.000
permintaan/bulan dan 60/jam**. Angka ini berasal dari halaman pembanding pihak
ketiga, bukan dokumentasi resmi — halaman harga resminya dirender JavaScript
dan tidak memuat teks yang dapat dibaca. Harus diverifikasi sebelum diandalkan.

Konsekuensi langsung ke §8: mengambil kurs setiap 15 menit berarti 2.880
permintaan/bulan, hampir tiga kali kuota. Karena itu **kurs diambil terpisah
dan lebih jarang daripada spot** (§8.2). Ini adalah
sumber galat terbesar untuk harga emas dalam rupiah: kurs yang basi sehari
dapat menggeser harga rupiah lebih besar daripada ambang notifikasi itu
sendiri.

Umur data kurs tetap ditampilkan di setiap notifikasi, karena ketika sistem
jatuh ke sumber cadangan yang harian, kurs dapat tertinggal sampai 24 jam
tanpa terlihat.

### 5.3 Harga Antam

Tidak ada API resmi dari Antam maupun Pegadaian. Harga harus diambil dengan
scraping.

**Sumber kanonik: `harga-emas.org`**, kolom **Logam Mulia Pegadaian**.

Diperbarui 3 Desember 2026 setelah implementasi M1. Rencana awal memakai kolom
Antam. Itu dibatalkan karena **kolom Antam di situs itu basi**: pada 3 Desember
2026 stempelnya berbunyi "Update harga LM Antam: 23 Oktober 2026", tertinggal
enam minggu, sementara kolom Pegadaian berbunyi "03 Desember 2026".

Kolom Pegadaian adalah satu-satunya yang benar-benar harian, dan kolom itulah
yang dipakai halaman riwayat 1.378 hari. Jadi seri kanonik kita adalah harga
Logam Mulia di Pegadaian, bukan harga di situs Antam sendiri.

Pilihan ini adalah kompromi. Situs resmi `logammulia.com` lebih dapat
dipercaya sebagai penerbit, tetapi menolak klien non-browser dengan HTTP 403
(terverifikasi 3 Des 2026). Mengakalinya dengan memalsukan identitas klien
tidak dilakukan: itu melawan kehendak pemilik situs dan dapat membuat alamat IP
diblokir. `harga-emas.org` dapat diakses secara wajar dan menyajikan harga
Antam beserta harga emas dunia dalam rupiah pada satu halaman.

Konsekuensi: kita bergantung pada ketepatan pihak ketiga. Bila suatu saat
harga Antam penting untuk keputusan uang nyata, angkanya harus dicek silang
ke situs resmi secara manual.

Alasan memilih satu sumber tunggal: pada 3 Desember 2026, sumber-sumber
berbeda melaporkan harga Antam 1 gram sebagai Rp2.533.000 (Pegadaian),
Rp2.505.000 (Logam Mulia), dan Rp2.355.000 (satu agregator, kemungkinan
keliru). Mencampur sumber akan menghasilkan "perubahan harga" palsu yang
sebenarnya hanya perbedaan penerbit. Harga Pegadaian dan harga Logam Mulia
adalah dua kuantitas berbeda dan tidak boleh dibandingkan satu sama lain.

**Risiko scraping.** Struktur HTML dapat berubah tanpa pemberitahuan. Parser
wajib memvalidasi hasilnya (lihat §7) dan melaporkan kegagalan secara eksplisit.
Mengirim angka yang salah lebih buruk daripada tidak mengirim apa pun.

### 5.4 Riwayat untuk pelatihan model

**Sebagian terpecahkan, dan klaim awal dokumen ini salah.**
`harga-emas.org` menerbitkan halaman riwayat harian di
`https://harga-emas.org/history-harga/<tahun>/<Bulan>/<tanggal>`: **1.378
halaman, dari 22 Februari 2023** (terverifikasi 3 Des 2026).

**Koreksi 3 Desember 2026, ditemukan saat implementasi M1.** Versi awal
dokumen ini menyatakan tersedia "3,8 tahun data harian nyata" untuk harga
Logam Mulia. Itu tidak benar. Kolom yang tersedia berbeda-beda menurut
tanggal, dan sudah dipetakan dengan menguji halaman per bulan:

Angka di bawah bukan lagi perkiraan: backfill sudah dijalankan penuh
(1.363 dari 1.377 halaman berhasil) dan basis datanya diukur langsung.

| Seri | Hari terpakai | Rentang | Blok kontinyu terpanjang |
|---|---|---|---|
| `pluang` | **1.358** dari 1.380 | 2023-02-22 .. 2026-12-02 | **1.347 hari** (2023-03-27 .. 2026-12-02) |
| `lm_pegadaian` | **411** dari 515 | 2025-07-07 .. 2026-12-03 | 326 hari (2025-07-07 .. 2026-05-28) |
| `lm_antam` | 444 | 2025-07-07 .. 2026-10-23 | 401 hari (2025-07-07 .. 2026-08-11) |

`pluang` hanya bolong 22 hari dan praktis satu seri menerus. Emas digital tanpa
premium batangan: harga per gramnya sama untuk semua ukuran.

`lm_pegadaian` bolong **104 hari**, dan lubangnya bukan akhir pekan melainkan
satu blok besar: Juni sampai pertengahan September 2026. Jadi serinya terpecah
dua, 326 hari lalu 80 hari (2026-09-15 .. 2026-12-03).

`lm_antam` berhenti pada 23 Oktober 2026. Baris lm_antam bertanggal hari ini
ada di basis data tetapi bertanda `KOLOM BASI` karena stempelnya 23 Oktober.

**Jadi data latih harga fisik bukan 1.378 hari, dan bukan pula 480 hari seperti
perkiraan sebelumnya, melainkan 411 hari terbelah oleh lubang 3,5 bulan.**

Setiap halaman memuat tabel harga Logam Mulia Pegadaian dan Pluang untuk
satuan 1000/500/250/100/50/25/10/5/2/1/0,5 gram.

**Peringatan satuan:** header tabel menulis "per Gram (Rp)", tetapi angkanya
adalah harga total satu batangan. Baris 1000 gram berbunyi Rp2.290.144.000,
yakni Rp2.290.144 per gram. Pembagian ke per-gram wajib dilakukan di parser.
Menyimpan angka mentah sebagai harga per gram akan salah seribu kali.

**Konsekuensi untuk pemodelan.** Dekomposisi di §9 menjadi lebih penting,
bukan opsional:

- `pluang` memberi 1.347 hari menerus seri harga emas dalam rupiah. Karena Pluang adalah emas digital tanpa premium batangan, serinya
  praktis setara `spot x kurs`, sehingga berguna sebagai tulang punggung harga.
- `lm_pegadaian` memberi 411 hari, terbelah oleh lubang 3,5 bulan. Cukup untuk
  mengestimasi **premium** Logam Mulia terhadap harga emas dunia, tetapi
  terlalu pendek dan terlalu terputus untuk melatih model apa pun yang rumit.
  Backtest walk-forward harus memperlakukan kedua blok terpisah, bukan
  menyambungnya seolah menerus.
- Karena itu harga Logam Mulia dimodelkan sebagai harga emas rupiah ditambah
  premium yang bergerak lambat, bukan sebagai satu seri mandiri.

Dengan 411 observasi terbelah, kesimpulan §9.4 menjadi lebih kuat, bukan lebih
lemah:
Aldemir dkk. (2026) gagal menemukan model yang mengalahkan naif dengan 3.153
observasi. Melatih model kompleks di atas 480 observasi tidak akan menjawab
pertanyaan yang data sebesar itu pun tidak bisa jawab.

**Catatan implementasi:** nama bulan pada URL memakai ejaan situs tersebut,
termasuk salah ejaan `Febuari` (bukan `Februari`). Pembangun URL wajib memakai
ejaan mereka, bukan ejaan yang benar, atau seluruh bulan Februari akan hilang
dari data latih.

**Sitemap tertinggal.** `sitemap-history.xml` berhenti di 30 November 2026,
tetapi halaman `/history-harga/2026/Desember/02` tetap ada dan dapat diambil.
Jadi backfill menghitung tanggal sendiri dari kalender, bukan membaca sitemap;
sitemap hanya dipakai untuk mengetahui tanggal tertua yang tersedia
(22 Februari 2023).

**Halaman hari ini tidak ada.** `/history-harga/<hari ini>` membalas HTTP 307 ke
indeks. Karena itu harga hari ini diambil dari homepage, sedangkan tanggal
lampau dari halaman riwayat. Kolom dicari lewat teks headernya, sehingga satu
parser melayani kedua tata letak itu.

**Etika pengambilan:** 1.378 halaman diambil **satu kali** sebagai backfill,
dengan jeda 1,5 detik antar permintaan, dan hanya tanggal yang belum ada di
basis data. Menjalankan ulang tidak mengambil ulang. Setelah itu hanya satu
halaman per hari.

Dekomposisi `spot x kurs + premium` tetap dipakai sebagai fitur model, karena
premium Antam besar dan bergerak sendiri (§14.1).

## 6. Logika notifikasi

### 6.1 Aturan pemicu

Notifikasi dikirim bila:

```
|harga_sekarang - harga_terakhir_dinotifikasi| / harga_terakhir_dinotifikasi > AMBANG
```

`AMBANG` default 0,5%, dapat diubah lewat konfigurasi.

**Pembanding adalah harga terakhir yang dinotifikasi, bukan harga pada siklus
sebelumnya.** Bila dibandingkan ke siklus sebelumnya, tren yang naik perlahan
0,1% berulang kali tidak akan pernah memicu notifikasi meskipun totalnya sudah
bergerak 3%; sebaliknya, harga yang bergetar di sekitar ambang akan mengirim
notifikasi terus-menerus. Membandingkan ke harga yang terakhir dilaporkan
menyelesaikan keduanya.

### 6.2 Pengendalian kebisingan

- **Cooldown:** minimum 30 menit antar notifikasi harga, kecuali gerakan
  melebihi 2%.
- **Jam tenang:** tidak ada notifikasi antara 22.00 dan 06.00 WIB; gerakan
  dalam periode itu digabungkan dan dilaporkan pada notifikasi pertama setelah
  jam tenang berakhir.

### 6.3 Notifikasi kesehatan sistem

Bila pengambilan data gagal pada dua siklus berurutan, kirim notifikasi bahwa
bot tidak dapat mengambil data.

Alasan: bot yang sepi bersifat ambigu — pengguna tidak dapat membedakan "harga
stabil" dari "bot mati tiga hari lalu". Kegagalan harus terdengar.

### 6.4 Isi pesan

Setiap notifikasi harga memuat: harga sekarang, patokan yang dibandingkan dan
kapan patokan itu disetel, perubahan nominal dan persentase, waktu pengamatan,
nama sumber, dan umur data kurs.

**Koreksi terhadap rancangan awal.** Versi pertama bagian ini menyebut "harga
Antam jual dan harga buyback". Keduanya tidak tersedia:

- Sumber kanonik berpindah ke kolom Logam Mulia **Pegadaian** di
  harga-emas.org, bukan Antam, karena kolom Antam di situs itu berhenti
  diperbarui pada 23 Oktober 2026 (§5.3).
- Situs itu tidak menerbitkan harga buyback, jadi buyback tidak dapat
  dinotifikasi tanpa sumber tambahan.

### 6.5 Seri yang dipantau

| Seri | Satuan | Frekuensi perubahan | Dinotifikasi |
|---|---|---|---|
| `lm_pegadaian` 1 gram | rupiah | sekali sehari | ya |
| `spot_xauusd` | USD per troy ounce | tiap siklus | tidak |
| `usdidr` | rupiah per dolar | tiap siklus | tidak |

Hanya harga emas Indonesia yang dinotifikasi. Pengguna membeli di toko emas di
dalam negeri, jadi harga spot dunia dan kurs dolar tidak dapat ia belanjakan;
menampilkannya hanya menambah angka yang harus diabaikan.

Spot dan kurs tetap dikumpulkan dan disimpan sebagai data untuk ramalan dan
riwayat. Keduanya berhenti memicu notifikasi, bukan berhenti dikumpulkan.

Konsekuensi yang diterima pengguna: spot adalah satu-satunya seri yang bergerak
tiap siklus, jadi notifikasi harga kini paling banyak **sekali sehari**, bukan
realtime. Cron 30 menit tetap diperlukan untuk mengumpulkan spot dan kurs serta
mengisi tanggal yang bolong, bukan untuk notifikasi.

Keputusan ini membatalkan keputusan sebelumnya di versi PRD yang lebih awal,
yang memantau spot justru supaya ada pergerakan intraday.

### 6.6 Penyimpanan patokan

Patokan dan penghitung kegagalan disimpan di `data/notify_state.json` dan ikut
di-commit. Runner GitHub Actions tidak punya memori antar siklus: tanpa file
yang persisten, patokan akan disemai ulang tiap siklus dan notifikasi tidak
pernah terkirim.

Baris dengan `raw_ok=0` atau `stale_flag=1` tidak pernah dipakai sebagai harga
sekarang (§7), sehingga nilai sampah dan kolom yang berhenti diperbarui tidak
dapat memicu notifikasi.

## 7. Integritas data

Setiap nilai yang masuk harus melewati pemeriksaan berikut sebelum disimpan
atau dinotifikasi:

| Pemeriksaan | Aturan |
|---|---|
| Rentang kewajaran | Harga Antam per gram harus berada dalam Rp500.000–Rp20.000.000 |
| Lompatan mendadak | Ambang diskalakan akar jarak hari: `10% x sqrt(hari)`, dibatasi 60%. Ambang tetap akan menandai setiap jeda panjang sebagai kerusakan, dan data kita bolong 3,5 bulan |
| Tipe data | Nilai harus berupa angka setelah parsing, bukan string kosong atau `None` |
| Kesepakatan kurs | Bila dua sumber kurs berbeda >1%, kurs ditandai dan notifikasi harga ditahan |
| Stempel sumber | Tanggal "Update harga" dari situs harus selisih <=1 hari dari tanggal data, atau ditandai `KOLOM BASI` |
| Kesegaran | Pengamatan dengan timestamp lebih lama dari 24 jam tidak dianggap sebagai harga sekarang |

Nilai yang gagal pemeriksaan dicatat dengan penandanya dan **tidak**
memicu notifikasi harga; yang terpicu adalah notifikasi kesehatan sistem.

Terbukti bekerja: sumbernya kadang menaruh sampah di sel harga, sehingga parser
menghasilkan 1 rupiah per gram. Pemeriksaan rentang menandai **58 baris pada 7
tanggal** (18 Juni, 12-15 Juli, 29 Juli, 9 September 2026). Tanpa pemeriksaan
itu, angka 1 rupiah masuk ke data latih.

`python3 collect.py --revalidate` menghitung ulang seluruh validasi tanpa
mengambil ulang halaman, dan wajib dijalankan setiap kali aturan validasi
berubah.

## 8. Arsitektur

```
GitHub Actions (cron, tiap 30 menit)
  -> fetch spot                 -> validasi -> CSV
  -> fetch kurs (tiap jam saja) -> validasi -> CSV
  -> fetch harga LM (1x/hari)   -> validasi -> CSV
  -> evaluasi aturan notifikasi -> Telegram Bot API
  -> commit data/observations.csv kembali ke repo
```

**Mengapa GitHub Actions:** gratis, selalu hidup, tanpa server untuk dirawat.

**Cadence 30 menit, dan alasannya biaya.** Repo ini privat. GitHub menagih
Actions repo privat per job dibulatkan **ke atas** ke menit terdekat, sehingga
job 25 detik tetap tertagih satu menit penuh. Cron 15 menit berarti sekitar
2.880 job per bulan, yaitu sekitar 2.880 menit tertagih, melewati kuota gratis
2.000 menit per bulan sekitar hari ke-21. Cron 30 menit memberi sekitar 1.440
menit dengan sisa lega. Repo publik mendapat Actions tanpa batas, tetapi itu
berarti seluruh kode dan riwayat harga dapat dibaca siapa saja; privat dipilih.

Angka kuota ini perlu dicek sendiri di halaman billing akun, karena ketentuan
GitHub dapat berubah.

**Konsekuensi yang diterima:** cron GitHub tidak tepat waktu dan sering telat
beberapa menit, sehingga interval efektif 30–45 menit. Ini memadai untuk
ambang 0,5% dan untuk harga Antam yang hanya berubah sekali sehari. Ini **tidak**
memadai bila kelak dibutuhkan notifikasi per menit; pada kasus itu sistem harus
dipindah ke VPS. Karena itu logika bot dipisahkan dari penjadwalnya, sehingga
pemindahan hanya mengganti lapisan penjadwalan.

### 8.1 Anggaran permintaan per sumber

| Sumber | Frekuensi | Permintaan/bulan | Kuota |
|---|---|---|---|
| `gold-api.com` (spot) | tiap 30 menit | ~1.440 | tanpa batas (klaim vendor) |
| `fxratesapi.com` (kurs) | tiap 1 jam | ~720 | 1.000/bulan (belum terverifikasi resmi) |
| `harga-emas.org` (LM Pegadaian) | 1x sehari | ~30 | scraping; `robots.txt` memuat `Disallow:` kosong, jadi mengizinkan |

Kurs diambil satu kali per jam, bukan setiap siklus. Alasannya kuota, dan itu
dapat diterima karena rupiah bergerak jauh lebih lambat daripada harga emas:
pada 3 Desember 2026, kurs intraday (18.434) dan kurs harian H-1 (18.429)
hanya berbeda 0,03% — sekitar seperlima belas dari ambang notifikasi 0,5%.

Sisa ~280 permintaan/bulan adalah cadangan untuk percobaan ulang dan
pengembangan. Bila kuota habis, sistem jatuh ke `open.er-api.com` dan menandai
kurs sebagai basi, bukan berhenti.

Peringatan: angka 0,03% itu satu sampel pada hari tenang. Rupiah dapat bergerak
jauh lebih besar saat gejolak, dan pada hari seperti itu kurs yang tertinggal
akan memunculkan lompatan harga palsu. Karena itu umur kurs selalu ditampilkan.

### 8.2 Bentuk penyimpanan

**Diperbarui 3 Desember 2026.** Rencana awal meng-commit basis data SQLite ke
repo. Itu dibatalkan sebelum commit pertama karena akan merusak repo.

SQLite berbentuk biner, sehingga git menyimpan blob baru utuh setiap commit.
Basis data sudah berukuran 6,1 MB setelah backfill, dan siklus 15 menit
menghasilkan sekitar 2.880 commit per bulan. Pertumbuhannya beberapa gigabyte
per bulan, sementara GitHub mulai memperingatkan di atas 1 GB.

Sumber kebenaran sekarang `data/observations.csv`, berkas teks yang hanya
ditambah di akhir. SQLite dibangun di memori dari CSV setiap program jalan.

Terukur: lima siklus berurutan menambah **3 KiB** ke repo, sekitar 0,6 KiB per
siklus, atau sekitar 1,7 MB per bulan. Seluruh repo termasuk 24.342 baris data
berukuran 230 KiB terkompresi.

`gold.db` diabaikan git dan hanya turunan untuk analisis manual
(`python3 collect.py --rebuild-db`).

### 8.3 Skema data

Satu tabel observasi:

```
observations(
  id, ts_utc, source, metric, value, currency, stale_flag, raw_ok
)
```

`metric` membedakan `spot_xauusd`, `usdidr`, `antam_sell`, `antam_buyback`.
Satu tabel datar memadai untuk volume ini dan menghindari migrasi skema saat
sumber baru ditambahkan.

Tabel kedua mencatat notifikasi terkirim, agar aturan §6.1 punya acuan.

### 8.4 Rahasia

`TELEGRAM_BOT_TOKEN` dan `TELEGRAM_CHAT_ID` disimpan sebagai GitHub Actions
Secrets. Untuk pengembangan lokal, keduanya dibaca dari `.env` yang wajib
masuk `.gitignore`. Token bot yang bocor memungkinkan orang lain mengirim pesan
sebagai bot ini, jadi token tidak boleh pernah tertulis di dalam kode, di log,
atau di dalam file yang di-commit.

## 9. Forecasting

Seluruh bagian ini direvisi pada 3 Desember 2026 setelah tinjauan literatur.
Lihat `LITERATURE.md` untuk sumber dan angkanya.

### 9.1 Target

Harga Logam Mulia Pegadaian 1 gram dalam rupiah, horizon 1 hari dan 7 hari.
**Dimodelkan di ruang return, bukan level harga.**

**Koreksi.** Versi pertama menyebut "harga jual Antam". Kolom Antam di
harga-emas.org berhenti diperbarui pada 23 Oktober 2026 (§5.3), jadi targetnya
berpindah ke kolom Pegadaian, sejalan dengan §5.3 dan §6.

Seri `pluang` dipakai sebagai seri uji utama karena riwayatnya jauh lebih
panjang: 1.358 hari berurutan terhadap 404 hari untuk `lm_pegadaian`. Keduanya
harga emas fisik dalam rupiah dan bergerak hampir seiring, jadi kesimpulan
metodologis dari `pluang` berlaku untuk target.

Alasan: Aldemir dkk. (2026) menunjukkan R² di level harga mencapai 0,9965 untuk
benchmark naif sekalipun, sementara R² di ruang return non-positif untuk semua
model. R² level harga yang hampir sempurna itu ilusi — ia hanya mencerminkan
bahwa harga besok mirip harga hari ini.

### 9.2 Baseline wajib

`ramalan(t+1) = harga(t)`, ditambah suku drift konstan.

Bukti bahwa ini sulit dikalahkan:

| Sumber | Horizon | Hasil |
|---|---|---|
| Aldemir dkk. 2026 | 1 hari | RMSE naif 52,98; model terbaik 52,79. Diebold–Mariano dua sisi: tidak satu pun p < 0,05 |
| IMF WP/11/254 | 91 hari | RMSE random walk emas 7,0%; ARIMA 10,6% — ARIMA ~50% lebih buruk |
| Zeng dkk. 2022 | panjang | Baseline ulang-nilai-terakhir mengalahkan semua Transformer pada data kurs, ~45% |
| Hassani dkk. 2015 | 1 bulan | RW terbaik dari 9 model (RMSE 28,17); ETS 3% lebih buruk (RRMSE 1,03), tanpa signifikansi |
| Hassani dkk. 2015 | 1–24 bulan | ETS unggul rata-rata 22%, tetapi signifikan hanya pada **4 dari 24** horizon |

### 9.3 Model yang dipakai

Hanya dua komponen, dan keduanya sederhana:

1. **Titik ramalan: naif + drift.** Satu konstanta drift, diestimasi dari data
   latih. Ridge pada Aldemir dkk. adalah satu-satunya model yang mendekati
   signifikan (p satu sisi 0,038), dan penulisnya menyatakan keunggulan itu
   *"attributable to gold's upward drift rather than to learned structure"* —
   yakni dapat ditangkap oleh satu konstanta, tanpa model.

2. **Interval ketidakpastian: GARCH(1,1) dengan inovasi Student-t.** Ini bagian
   yang benar-benar memberi informasi. Pada Aldemir dkk., GARCH mencapai
   cakupan empiris **94,0% untuk interval 95%** — terkalibrasi baik — dan MAE
   terendah di antara semua model (30,33).

#### 9.3a Koreksi terukur: GARCH-t ditolak pada data kita (3 Desember 2026)

Butir 2 di atas diuji dan **gagal pada data Indonesia**. Lima metode interval
dibandingkan walk-forward pada tiga seri, dua horizon dan dua tingkat
kepercayaan. Peringkat menurut rata-rata selisih mutlak cakupan dari nominal:

| Peringkat | Metode | Rata-rata selisih mutlak |
|---|---|---|
| 1 | EWMA(0,94) + koreksi rasio varians | 2,81 pp |
| 2 | sd tak-syarat + koreksi rasio varians | 2,98 pp |
| 3 | GARCH(1,1) + filtered historical simulation + rasio | 4,81 pp |
| 4 | Kuantil historis h hari | 4,92 pp |
| 5 | **GARCH(1,1)-t seperti butir 2** | **8,06 pp** |

Kasus terburuknya: interval 80% untuk `lm_pegadaian` horizon 7 hari hanya
mencakup **57,72%**, kurang 22,28 pp.

**Penyebabnya bukan GARCH, melainkan asumsi Student-t-nya.** Harga emas fisik
sering ditahan sehari penuh, sehingga 11%-22% return hariannya **tepat nol**
(§9.5a). Itu bukan distribusi kontinu. MLE menanggapi lonjakan massa di nol itu
dengan nu 2,7-3,3, dan Student-t terstandar dengan nu sekecil itu punya kuantil
**tengah** yang lebih sempit daripada normal: t_ppf_unit(0,9; nu=3,3) = 1,005
sementara normalnya 1,282. Interval 80% karena itu 22% terlalu sempit.

Aldemir dkk. tidak salah; datanya berbeda. Mereka memakai harga spot yang
bergerak setiap hari perdagangan, tanpa lonjakan massa di nol.

**Keputusan: rentang yang dikirim ke pengguna memakai EWMA(0,94) dengan
koreksi rasio varians dan kuantil normal.** Kode GARCH tetap ada di `garch.py`
karena laporan membandingkannya setiap minggu; bila suatu saat ia menang,
laporan akan menunjukkannya.

#### 9.3b Koreksi rasio varians

Return harian berautokorelasi lag-1 sekitar **+0,145** pada kedua seri panjang.
Akibatnya varians return 7 hari adalah **1,25 kali** h x varians harian, bukan
1,00 kali. Penskalaan sqrt(h) yang lazim karena itu meremehkan volatilitas 7
hari sekitar 12%, dan tanpa koreksi **setiap** metode kurang-cakup pada horizon
7 hari sekitar 6-9 pp.

Rasio itu diestimasi dari data latih saja, lalu lebar interval dikalikan
akarnya. Ini satu-satunya koreksi yang memperbaiki semua metode sekaligus.

Output yang dikirim ke pengguna adalah rentang EWMA+rasio, dengan titik tengah
dari naif + drift.

### 9.4 Model yang ditolak, beserta alasannya

| Ditolak | Alasan |
|---|---|
| LSTM / BiLSTM | R² ruang return −0,0180, lebih buruk daripada naif, pada 3.153 observasi — dua kali data kita. DM p = 0,821 |
| Transformer | Self-attention bersifat permutation-invariant sehingga kehilangan informasi urutan; mengacak input hampir tidak mengubah galatnya |
| ARIMA / ARMA | IMF: RMSE emas 10,6% vs 7,0% random walk pada 91 hari. Aldemir: DM p = 0,224 |
| SVR-RBF | RMSE 53,56, terburuk; akurasi arah 49,45%, di bawah koin |
| Pohon (RF, XGBoost) untuk **level harga** | Tidak dapat berekstrapolasi di luar rentang harga latih. Harga emas Indonesia kini di sekitar rekor tertinggi, jadi model pohon secara struktural tak mampu meramalkan harga yang lebih tinggi daripada yang pernah dilihatnya |

Model pohon masih boleh dicoba **di ruang return saja**, dan hanya bila lolos
§9.6. Pada Aldemir dkk. pun Random Forest hanya mencapai DM p = 0,857.

### 9.4a Satu kandidat yang layak dicoba: ETS, tetapi bukan untuk horizon kita

Exponential smoothing (ETS) adalah satu-satunya metode yang muncul sebagai
pesaing serius random walk di tiga sumber independen:

| Sumber | Temuan |
|---|---|
| Hassani dkk. 2015 | RMSE rata-rata terendah dari 17 model untuk emas bulanan (95,70 vs RW 123,46); mendominasi pada uji SPA Hansen |
| IMF WP/11/254 | Exponential smoother mengalahkan RW untuk emas pada horizon 728 hari (16,8% vs 25,5%) |
| Sarkandiz 2023 | Simple exponential smoothing mengalahkan semua alternatif pada USD/TRY harian |

Namun ETS **tidak** dipakai untuk horizon 1 hari dan 7 hari, karena pada
horizon terpendek yang pernah diuji untuk emas (1 bulan) ETS justru 3% lebih
buruk daripada random walk, dan keunggulan rata-ratanya signifikan hanya pada
4 dari 24 horizon. Penulisnya sendiri menyatakan keunggulan itu *"less reliable
owing to its considerably low statistical significance across the 24
horizons."*

Keputusan: ETS masuk daftar tunggu. Bila kelak ditambahkan horizon bulanan,
ETS adalah kandidat pertama, dan harus tetap lolos §9.5.

### 9.5 Metrik

| Metrik | Ambang kelulusan |
|---|---|
| MAE / RMSE | Harus lebih kecil daripada naif + drift, dan harus lolos uji Diebold–Mariano dua sisi pada p < 0,05 |
| Akurasi arah | Harus melebihi **proporsi hari naik**, bukan 50% |
| Cakupan interval | Target 95% aktual untuk interval 95%, mengikuti tolok ukur GARCH 94,0%. **Interval 80% diuji terpisah:** metode yang hampir tepat pada 95% bisa salah 20 pp pada 80%, dan menguji satu tingkat saja akan melewatkan itu |
| R² ruang return | Harus positif. Semua model pada Aldemir dkk. gagal di sini |

**Koreksi penting terhadap rencana awal:** ambang akurasi arah bukan 50%.
Pada Aldemir dkk., GARCH dan Ridge sama-sama mencapai 55,94% — dan angka itu
persis sama dengan proporsi hari naik di periode uji. Model yang tampak "56%
akurat" itu sebenarnya tidak lebih baik daripada aturan "selalu tebak naik".
Membandingkan ke 50% akan membuat kita menyimpulkan ada sinyal padahal tidak ada.

### 9.5a Hasil baseline yang terukur (3 Desember 2026)

Lihat `BASELINE.md` untuk tabel lengkap; dihasilkan `python3 evaluate.py
--report`. Ringkasnya, dari 6 kombinasi seri-horizon:

- Naif+drift mengalahkan naif pada RMSE di **0 dari 6** kombinasi.
- p Diebold-Mariano dua sisi terkecil **0,874**. Tidak ada yang mendekati 0,05.
- R² ruang return: negatif untuk naif di hampir semua kombinasi, dan positif
  tetapi sangat kecil (0,003-0,015) untuk naif+drift pada `lm_pegadaian`.
- Simpangan baku return harian: 1,015% (`pluang`), 0,952% (`lm_pegadaian`),
  1,144% (`lm_antam`).

Dua temuan yang mengubah cara §9.5 harus dibaca:

1. **Akurasi arah naif+drift selalu sama persis dengan proporsi hari naik.**
   Drift emas positif, jadi model itu selalu meramalkan "naik" dan benar tepat
   pada hari-hari yang naik. Ini bukti empiris bahwa ambang 50% akan menyesatkan.

2. **Hari datar banyak, dan harus dilaporkan.** Pada horizon 1 hari, 11,0%
   (`pluang`), 21,8% (`lm_pegadaian`) dan 20,6% (`lm_antam`) pasangan tidak
   bergerak sama sekali: harga fisik sering ditahan sehari penuh. Karena hari
   datar dihitung sebagai "tidak naik", proporsi hari naik `lm_pegadaian`
   hanya 40,29% pada horizon 1 hari walau harganya naik 25,6% sepanjang
   periode. Setiap klaim arah di M4 dinilai terhadap ketiga angka (naik,
   datar, turun), bukan satu.

Kesimpulan untuk M4: titik ramalan harian tidak punya ruang perbaikan yang
dapat dibuktikan. Yang dikerjakan adalah intervalnya (§9.3 butir 2).

### 9.6 Validasi

**Walk-forward (berurutan waktu).** Latih sampai `t`, uji `t+1`, maju, ulangi.

Pembagian acak dilarang. Bukti bahwa ini bukan kehati-hatian berlebihan:
Sadorsky (2021) melaporkan akurasi arah 85–90% untuk emas, angka yang sering
dikutip. Setelah diperiksa, targetnya 20 hari dengan label yang tumpang tindih
antar tanggal, metode split-nya tidak dinyatakan kronologis, dan angka
time-series CV-nya lebih rendah daripada angka CV acak (GLD 20 hari: 0,8609
versus 0,8906). Paper itu juga tidak melaporkan baseline naif, padahal menyebut
sendiri bahwa proporsi hari naik tidak pernah melebihi 55%.

Aldemir dkk. (2026) menguji horizon 1 hari dengan split kronologis dan
mendapat 55,94%. Selisih antara 85–90% dan 55,94% adalah selisih antara
metodologi yang bocor dan metodologi yang benar.

Setiap klaim akurasi yang dihasilkan sistem ini harus bertahan di bawah
walk-forward, atau tidak dilaporkan.

### 9.7 Penyajian

Output selalu rentang dengan interval ketidakpastian, disertai akurasi historis
apa adanya, termasuk ketika model kalah dari baseline.

Setiap pesan ramalan memuat penafian bahwa ini bukan saran keuangan.

**Tambahan 3 Desember 2026: bahasa dan grafik.** Pembacanya bukan analis.
Seluruh pesan Telegram ditulis tanpa istilah statistik, dan ramalan dikirim
sebagai gambar PNG berisi grafik 60 hari terakhir dengan pita ramalannya.

Prinsip terjemahannya: angka probabilitas dinyatakan sebagai frekuensi
("8 dari 10 kali"), bukan persen, karena frekuensi lebih mudah dibayangkan
orang yang tidak terbiasa. Kejujuran §9.7 tidak dikurangi, hanya diterjemahkan:
pernyataan bahwa titik ramalan tidak punya daya prediksi tetap ada, berbunyi
"tebakan arah kami tidak lebih baik daripada menebak acak".

Aturan ini ditegakkan tes, bukan niat baik: `test_messages_are_free_of_technical_jargon`
menolak daftar istilah tertentu di keempat jenis pesan.

**Tambahan 3 Desember 2026: ringkasan posisi harga, dan batas yang tidak
dilewati.** Pengguna memakai bot ini untuk satu keputusan: menjual emasnya
sekarang, atau menahannya dulu. Satu gerakan harga tidak cukup untuk itu.
Naik 0,70% terdengar banyak sampai terlihat bahwa sebulan terakhir bergerak
Rp2.329.000-Rp2.518.000, dan harga sekarang masih lebih rendah daripada 20 dari
30 hari yang terdata.

Karena itu notifikasi harga dan pesan harian sama-sama diakhiri blok
**Posisi harga sekarang** (`forecast.ringkasan`): selisih terhadap seminggu dan
sebulan lalu, rentang pergerakan sebulan terakhir, dan peringkat harga sekarang
di dalam rentang itu.

Isinya **fakta, bukan anjuran.** Bot tidak pernah menulis "jual", "beli",
"tahan" atau "sebaiknya". Alasannya bukan kehati-hatian hukum, melainkan hasil
pengukuran sendiri: uji Diebold-Mariano di §9.3b menunjukkan tebakan arah tidak
lebih baik daripada menebak acak (naive+drift kalah di 0 dari 6 kombinasi, p
terkecil 0,874). Anjuran jual/tahan dari sistem yang terbukti tidak bisa
menebak arah adalah kepercayaan diri tanpa dasar, dan penggunanya yang
menanggung uangnya. Keputusan tetap milik pengguna; tugas bot adalah menaruh
angka yang relevan di depan matanya.

Dua hal ditegakkan tes: `test_ringkasan_states_facts_and_never_advises` menolak
kata anjuran, dan `test_ringkasan_omits_reference_point_beyond_tolerance`
memastikan titik acuan yang lebih jauh dari 5 hari dari target **dihilangkan**,
bukan dipakai dengan label tanggal yang salah. Data punya lubang (§5.4), jadi
"sebulan lalu" kadang tidak punya barisnya; diam lebih baik daripada angka dari
tanggal lain.

Penjelasan berulang di pesan harian dipendekkan untuk memberi ruang blok ini,
sehingga pesan harian tetap utuh dalam satu caption bersama grafiknya (914 dari
1.024 karakter terlihat). Batas caption dihitung setelah tag HTML dibaca, bukan
dari panjang mentah; `test_forecast_message_fits_telegram_caption` mengukurnya
begitu dan juga menolak pesan yang terpecah.

Berdasarkan literatur, **ekspektasi yang jujur adalah bahwa titik ramalan harian
tidak akan punya daya prediksi yang berarti.** Yang berguna adalah rentang
volatilitasnya. Sistem dirancang untuk melaporkan kenyataan itu, bukan
menyembunyikannya di balik satu angka yang terlihat pasti.

Catatan tambahan: IMF WP/11/254 menemukan hipotesis nol efisiensi pasar untuk
emas **tidak ditolak** pada horizon 91 hari (p = 0,93). Pada horizon pendek,
emas berperilaku efisien. Itu konsisten dengan semua temuan di atas.

Pola yang muncul dari seluruh literatur yang dibaca: **semakin pendek horizon,
semakin kuat random walk.** Pada 1 hari tidak ada model yang mengalahkannya
(Aldemir dkk. 2026). Pada 1 bulan random walk masih yang terbaik (Hassani dkk.
2015). Pada 2–7 bulan ETS mulai menang secara signifikan. Pada 728 hari
exponential smoother dan harga futures menang. Horizon kita adalah yang
terpendek dari semuanya.

## 10. Kriteria keberhasilan

| # | Kriteria |
|---|---|
| S1 | Bot berjalan 7 hari berturut-turut tanpa intervensi manual |
| S2 | Setiap perubahan harga Antam harian tercatat, tanpa hari yang bolong |
| S3 | Tidak ada notifikasi berisi angka yang salah |
| S4 | Jumlah notifikasi 1–3 per hari pada kondisi pasar normal |
| S5 | Kegagalan pengambilan data selalu terdeteksi dan dilaporkan |
| S6 | Laporan akurasi forecast tersedia dan jujur, termasuk bila hasilnya buruk |
| S7 | Interval ketidakpastian terkalibrasi: cakupan aktual interval 95% berada di kisaran 93-97% |

Catatan tentang S6: kriteria keberhasilan forecast adalah *mengetahui* seberapa
baik model bekerja, bukan model yang akurat. Bila ternyata harga emas tidak
dapat diramalkan pada horizon ini, itu adalah temuan yang sah dan sistem tetap
dianggap berhasil.

## 11. Risiko

| Risiko | Dampak | Penanganan |
|---|---|---|
| Sumber kurs USD/IDR hanya harian | Harga rupiah bergeser melebihi ambang notifikasi | §5.2 belum selesai; umur data kurs ditampilkan di setiap notifikasi |
| HTML harga-emas.org berubah | Parser rusak, harga salah atau hilang | Validasi §7 + notifikasi kesehatan §6.3; kolom dicari lewat teks header, bukan posisi |
| harga-emas.org salah mengutip harga | Notifikasi berisi angka yang keliru | Cek silang manual ke situs resmi sebelum keputusan uang nyata |
| **Sebuah kolom berhenti diperbarui tanpa pemberitahuan** | Harga enam minggu lalu tersimpan sebagai harga hari ini | **Sudah terjadi pada kolom Antam.** Stempel "Update harga" diurai jadi tanggal dan dibandingkan ke tanggal data; selisih >1 hari ditandai `KOLOM BASI` |
| harga-emas.org mulai memblokir atau melarang scraping | Kehilangan harga Antam | Hormati `robots.txt`, interval 1x/hari, hentikan bila diminta pemilik situs |
| API gratis dimatikan atau dibatasi | Data spot hilang | Sumber cadangan `xaus.com`; kegagalan terdeteksi |
| Cron GitHub telat | Interval tidak konsisten | Diterima; logika dipisah dari penjadwal agar bisa pindah ke VPS |
| Model forecast tidak punya daya prediksi | Ramalan menyesatkan | **Diperkirakan memang begitu**, bukan risiko tak terduga (§9, `LITERATURE.md`). Baseline wajib + uji Diebold-Mariano + penyajian sebagai rentang GARCH |
| Tergoda memakai model rumit karena ada paper yang klaim akurasi 85-90% | Membangun yang kompleks lalu mempercayai hasil yang bocor | Klaim itu sudah diperiksa dan ditolak (§9.6); ambang kelulusan §9.5 mengikat |
| Token Telegram bocor | Orang lain mengirim pesan sebagai bot ini | Secrets + `.gitignore`; token tidak pernah masuk kode atau log |

## 12. Pertanyaan terbuka

1. ~~Sumber kurs USD/IDR.~~ **Terjawab:** `fxratesapi.com` intraday tanpa key,
   cadangan `open.er-api.com` (§5.2). Sisa yang perlu dipastikan: kuota resmi
   free tier-nya.
2. ~~Riwayat harga Antam historis.~~ **Terjawab sebagian:** tersedia 1.378
   halaman harian, tetapi hanya seri `pluang` yang menerus sejak Feb 2023.
   Harga Logam Mulia hanya ada sejak sekitar Agustus 2025, sekitar 480 hari,
   dan berlubang (§5.4). Yang masih terbuka: apakah 480 hari cukup untuk
   mengestimasi premium secara stabil.
3. Apakah harga UBS dan Galeri24 akan dibutuhkan nanti? Bila ya, skema
   `observations` sudah mengakomodasinya tanpa perubahan.

## 13. Rencana tahapan

| Tahap | Isi |
|---|---|
| M1 | F1–F4: pengambilan data + penyimpanan + validasi. Tanpa notifikasi. |
| M2 | F5–F6: notifikasi Telegram + aturan kebisingan + health check. |
| M3 | Pengumpulan riwayat berjalan; baseline naif dievaluasi. |
| M4 | F7–F8: model forecast + laporan akurasi walk-forward. |

---

## 14. Hasil verifikasi endpoint (3 Desember 2026)

Semua pengujian di bawah dijalankan sebagai klien biasa, tanpa memalsukan
identitas browser.

| Endpoint | Hasil | Keterangan |
|---|---|---|
| `api.gold-api.com/price/XAU` | **200 OK** | `{"price": 3669.69, "updatedAt": "...04:01:46Z"}`. Tanpa key, segar dalam hitungan detik. Layak jadi sumber utama. |
| `api.gold-api.com/price/XAU/history` | 404 | Path riwayat yang benar belum diketahui. Riwayat tetap diambil dari stooq/Yahoo. |
| `xaus.com/api/spot` | 404 | Endpoint cadangan tidak ditemukan. Perlu alternatif lain. |
| `logammulia.com/id/harga-emas-hari-ini` | **403** | Menolak klien non-browser. Tidak dipakai. |
| `pegadaian.co.id/harga_emas_hari_ini` | 404 | Path salah atau sudah dipindah. |
| `harga-emas.org` | **200 OK**, 442 KB | Memuat harga Antam dan harga dunia dalam rupiah. Dipakai sebagai sumber Antam. |
| `api.frankfurter.dev/v1/latest?base=USD&symbols=IDR` | **200 OK** | `{"date": "2026-12-02", "rates": {"IDR": 18412}}`. Perhatikan: tanggalnya H-1. |

### 14.1 Temuan penting

**Model premium terbukti masuk akal.** Dengan spot $3.669,69/oz dan kurs
Rp18.412:

```
3669,69 / 31,1035 x 18412 = Rp2.172.000 per gram
```

Angka `2.176.103` yang muncul di `harga-emas.org` cocok dengan perhitungan ini
(selisih tipis karena kurs yang dipakai sedikit berbeda). Harga jual Antam di
halaman yang sama sekitar `2.537.000`, dan buyback sekitar `2.112.000`.

Artinya:

- Harga jual mengandung premium di atas nilai emas dunia, dan besarnya
  bergantung ukuran batangan.
- **Koreksi 3 Desember 2026:** angka 17% di versi awal dokumen ini salah,
  karena dihitung terhadap harga Antam 1 gram yang ternyata stempel 23 Oktober.
  Diukur terhadap kolom Pegadaian yang segar, premiumnya **+5,5% untuk
  batangan 1000 gram dan +8,8% untuk 1 gram** (emas dunia Rp2.170.932/gram,
  LM 1000g Rp2.290.144/gram, LM 1g Rp2.363.000/gram). Ini sejalan dengan FAQ
  situs itu sendiri yang menyebut spread emas fisik 7-14%.
- Premium batangan kecil lebih tinggi daripada batangan besar, jadi premium
  adalah fungsi ukuran, bukan satu angka.
- Dekomposisi `spot x kurs + premium` di §5.4 valid, dan premium cukup besar
  sehingga memodelkannya secara terpisah memang perlu — bukan detail yang bisa
  diabaikan.

**Kurs tertinggal satu hari sudah terbukti, bukan dugaan.** Frankfurter
mengembalikan tanggal 2 Desember saat diminta pada 3 Desember. Dengan kurs
H-1, pergerakan rupiah semalam akan muncul sebagai lompatan harga palsu di
pagi hari. Mitigasi §5.2 (menampilkan umur data kurs) menjadi wajib, bukan
opsional, dan pertanyaan terbuka §12.1 tetap terbuka.

---

## 15. Hasil uji sumber kurs USD/IDR (3 Desember 2026)

Semua diuji sebagai klien biasa, tanpa API key dan tanpa memalsukan identitas
browser.

| Kandidat | Hasil | Kesegaran | Verdict |
|---|---|---|---|
| `api.fxratesapi.com/latest` | **200 OK** | **Intraday**, granularitas menit | **Dipilih sebagai utama** |
| `open.er-api.com/v6/latest/USD` | 200 OK | Harian, update berikutnya +24 jam | **Dipilih sebagai cadangan** |
| `api.frankfurter.dev` | 200 OK | Harian, mengembalikan tanggal H-1 | Tidak dipakai; kalah dari cadangan |
| `cdn.jsdelivr.net/.../currency-api` | 200 OK | Harian (`date: 2026-12-02`) | Cadangan kedua bila perlu |
| `query1.finance.yahoo.com/v8/.../USDIDR=X` | **429** | — | Ditolak di edge, tidak dapat diandalkan |
| `stooq.com/q/l/` dan `stooq.pl/q/l/` | **404** | — | Path tidak ditemukan |

### 15.1 Bukti bahwa fxratesapi benar-benar intraday

Timestamp dan nilai kurs diambil pada dua waktu berbeda:

```
04:09:00Z  IDR 18434.103497651
04:12:00Z  IDR 18433.502150197
04:13:00Z  IDR 18434.102271783
04:14:00Z  IDR 18434.101877609
```

Timestamp maju tepat satu menit tiap langkah, dan nilainya berubah. Ini
membuktikan datanya benar-benar bergerak dalam sehari, bukan satu angka harian
yang diberi label waktu sekarang. Pemeriksaan ini penting dilakukan: beberapa
penyedia menyajikan kurs penutupan H-1 dengan timestamp permintaan, sehingga
tampak segar padahal basi.

Dua catatan dari sampel ini:

- **Granularitas update adalah satu menit, bukan per detik.** Dua permintaan
  dalam menit yang sama mengembalikan timestamp dan nilai yang identik
  (terlihat pada dua panggilan pertama yang keduanya jatuh di 04:09). Memanggil
  lebih sering dari sekali per menit hanya membuang kuota tanpa data baru.
- **Pergerakan antar menit sangat kecil** — sekitar 0,003% pada sampel ini.
  Ini menguatkan keputusan §8.1 untuk mengambil kurs tiap jam, bukan tiap
  siklus: perubahan semenit tidak berarti apa pun terhadap ambang 0,5%.

### 15.2 Kesepakatan antar sumber

Pada waktu yang hampir sama, ketiga sumber yang hidup memberikan:

| Sumber | USD/IDR |
|---|---|
| fxratesapi (intraday) | 18.433,50 |
| open.er-api (harian) | 18.428,99 |
| frankfurter (harian, H-1) | 18.412 |

Rentangnya 18.412–18.434, atau sekitar **0,12%**. Masih di bawah ambang
notifikasi 0,5%, jadi perpindahan ke sumber cadangan tidak akan dengan
sendirinya memicu notifikasi palsu pada hari yang tenang.

Pemeriksaan kewajaran di §7 ditambah satu aturan: bila dua sumber kurs yang
tersedia berbeda lebih dari 1%, kurs ditandai mencurigakan dan notifikasi harga
ditahan, karena salah satu sumber hampir pasti sedang rusak.
