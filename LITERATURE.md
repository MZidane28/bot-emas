# Tinjauan Literatur — Forecasting Harga Emas

**Dibuat:** 2026-12-03
**Tujuan:** menentukan metode forecast paling efisien untuk Bot Emas, berdasarkan
sumber yang dibaca langsung, bukan ingatan.

**Catatan keterbacaan.** Beberapa sumber tidak dapat dibaca utuh. Setiap angka di
bawah diberi label asalnya: `[verbatim]` berarti terbaca langsung dari teks
sumber, `[ringkasan]` berarti berasal dari ringkasan otomatis halaman yang
terpotong dan **belum diverifikasi ke tabel aslinya**. Jangan mengutip angka
`[ringkasan]` ke pihak luar tanpa memeriksa sumbernya lagi.

---

## 1. Sumber paling relevan: Aldemir, Korkmaz & Akın (2026)

> "Financial Resilience Under a Major Gold-Price Regime Shift: A Benchmark-Based
> Assessment of Machine Learning, Deep Learning, and Econometric Models."
> *Mathematics* 14(20), 3708. DOI 10.3390/math14203708.

Ini praktis proyek yang sama dengan rencana kita: emas harian, ramalan 1 hari ke
depan, dibandingkan ke benchmark naif.

**Desain** `[verbatim]`
- Data: COMEX `GC=F` sebagai proksi spot, plus `DX-Y.NYB`, `CL=F`, `^GSPC`, `^VIX`.
- Periode: 2 Januari 2014 – 13 April 2026. 3.203 observasi mentah, 3.153 dipakai.
- Target: log return 1 hari ke depan, lalu dikonversi balik ke harga.
- Split: kronologis 80/20. Latih 2.522 (Mar 2014–Nov 2023), uji 631 (Nov 2023–Apr 2026).
- Kutipan: *"Random splitting was not used because it would disrupt the temporal ordering of the observations."*
- 38 fitur: lag return t−1..t−21, rolling mean/vol, RSI, MACD, Bollinger,
  stochastic, Williams %R, CCI, ATR%, ROC, SMA/EMA ratio, OBV, kalender, dan
  perubahan DXY/WTI/S&P500/VIX.

**Hasil RMSE (USD/oz)** `[ringkasan]`

| Model | RMSE | MAE |
|---|---|---|
| Naif (random walk) | 52,98 | — |
| Ridge | 52,94 | 30,57 |
| SVR-RBF | 53,56 | 32,68 |
| Random Forest | 52,79 | 30,67 |
| GARCH(1,1) | 52,83 | **30,33** |
| BiLSTM | 53,05 | 30,81 |

Seluruh RMSE berada dalam ~1% dari benchmark naif. Perbedaannya tidak berarti.

**Uji Diebold–Mariano vs naif** `[ringkasan]`

| Model | p dua sisi | p satu sisi |
|---|---|---|
| Ridge | 0,076 | 0,038 |
| SVR-RBF | 0,491 | 0,754 |
| Random Forest | 0,857 | 0,428 |
| GARCH(1,1) | 0,576 | 0,288 |
| BiLSTM | 0,821 | 0,589 |
| ARIMA(1,0,1) | 0,224 | — |
| Exponential smoothing | 0,642 | — |

Tidak ada p dua sisi di bawah 0,05. Hanya Ridge yang lolos satu sisi, dan
penulisnya sendiri menyebut itu berasal dari drift naik emas, bukan dari struktur
yang dipelajari model.

**Akurasi arah** `[ringkasan]`

| Model | Akurasi arah |
|---|---|
| GARCH(1,1) | 55,94% |
| Ridge | 55,94% |
| Random Forest | 53,09% |
| BiLSTM | 49,76% |
| SVR-RBF | 49,45% |

Angka 55,94% itu **sama dengan proporsi hari naik** pada periode uji. Artinya
model terbaik tidak lebih baik daripada aturan "selalu tebak naik". Dua model
justru di bawah 50%.

**R² ruang return** `[ringkasan]`: GARCH −0,0002; RF −0,0044; Ridge −0,0091;
naif −0,0114; BiLSTM −0,0180; SVR −0,0724. Semua non-positif. R² di ruang harga
0,9965 untuk naif — dan itulah jebakannya: R² tinggi di level harga hanya
mencerminkan bahwa harga besok mirip harga hari ini.

**Kesimpulan penulis** `[verbatim, dari abstrak]`

> "All models attain near-unity price-level R2 but non-positive return-space R2,
> and none of the flexible models significantly outperforms the naïve benchmark;
> only a heavily regularised linear model shows a marginal one-sided edge
> attributable to gold's upward drift rather than to learned structure, while
> GARCH's contribution lies in calibrated uncertainty rather than point accuracy."

> "Increasing model complexity did not yield resilient incremental predictive value."

**Temuan yang paling berguna bagi kita:** GARCH(1,1) mencapai **cakupan interval
95% empiris sebesar 94,0%** `[ringkasan]`. Jadi nilai GARCH bukan pada titik
ramalannya, melainkan pada ketidakpastiannya yang terkalibrasi.

---

## 2. Horizon panjang: Reichsfeld & Roache (2011), IMF WP/11/254

> "Do Commodity Futures Help Forecast Spot Prices?" IMF Working Paper 11/254.

Teks PDF diekstrak lokal. Tabel terbaca; prosa naratifnya tidak terekstrak oleh
parser yang dipakai, jadi tidak ada kutipan kesimpulan dari sumber ini.

**RMSE untuk EMAS (persen), horizon 91 / 182 / 364 / 728 hari** `[verbatim dari tabel]`

| Model | 91h | 182h | 364h | 728h |
|---|---|---|---|---|
| **Random walk** | **7,0** | **9,9** | **15,2** | 25,5 |
| ARIMA | 10,6 | 14,9 | 22,3 | 34,6 |
| ARMA(1,1) | 10,5 | 15,2 | 24,3 | 36,6 |
| Weekly ARIMA(1,1) | 7,5 | 10,8 | 16,4 | 28,6 |
| Exponential smoother | 7,7 | 11,2 | 17,1 | **16,8** |
| Harga futures | **6,9** | **9,7** | **14,7** | **24,4** |
| Futures + risk premium | 10,6 | 15,7 | 26,0 | 38,2 |
| Basis model | 10,5 | 15,8 | 26,2 | 38,4 |
| Error-correction | 10,6 | 15,4 | 22,8 | 34,7 |
| Levels dengan lag | 10,3 | 14,7 | 22,9 | 34,7 |

Bacaan:

- **Semua model ARIMA/ARMA/ekonometrik kalah jauh dari random walk** — 10,5–10,6%
  versus 7,0% pada 91 hari, yaitu sekitar 50% lebih buruk.
- Hanya harga futures yang mengalahkan random walk, dan tipis: 6,9 vs 7,0.
  Kita tidak punya akses data futures emas gratis, jadi keunggulan ini tidak
  dapat kita pakai.
- Exponential smoother mengalahkan random walk hanya di horizon 728 hari
  (16,8 vs 25,5). Di horizon pendek ia kalah.
- Emas adalah komoditas dengan RMSE random walk **terendah** dalam sampel itu
  (7,0% pada 91 hari, bandingkan gas alam 29,5%). Emas paling menyerupai random
  walk di antara komoditas yang diuji.

**Uji efisiensi pasar untuk emas** `[verbatim dari tabel]`: p = 0,93 pada 91 hari
(hipotesis nol efisiensi **tidak** ditolak), lalu 0,00 pada horizon lebih panjang.
Jadi pada horizon pendek, emas berperilaku efisien.

---

## 3. Mengapa jangan pakai deep learning: Zeng dkk. (2022)

> Ailing Zeng, Muxi Chen, Lei Zhang, Qiang Xu. "Are Transformers Effective for
> Time Series Forecasting?" arXiv:2205.13504.

- Model linear satu lapis (DLinear/NLinear, sekitar 9–18 ribu bobot)
  mengalahkan Informer, Autoformer dan FEDformer di hampir semua benchmark.
- Pada dataset **Exchange-Rate** (satu-satunya data finansial di studi itu),
  baseline `Repeat` — sekadar mengulang nilai terakhir — mengalahkan **semua**
  model Transformer, sekitar 45% lebih baik. Pada horizon 96: MSE 0,081 versus
  0,148 untuk FEDformer.
- Penulis menjelaskan penyebabnya: *"the nature of the permutation-invariant
  self-attention mechanism inevitably results in temporal information loss."*
  Uji acak-urutan memperkuat ini: mengacak input hampir tidak mengubah galat
  Transformer pada Exchange (turun 0% dan 0,09%).
- Dataset terkecil mereka, ILI (966 observasi), adalah kasus paling mirip dengan
  kita; di situ model linear menang dengan selisih besar.

Relevansinya: data kita sekitar 1.378 observasi harian. Itu kecil. Bukti
terdekat yang ada mengatakan model linear sederhana adalah pilihan yang benar,
dan ramalan "nilai terakhir" adalah baseline yang sulit dikalahkan pada data
harga.

---

## 4. Klaim 85–90% yang harus ditolak: Sadorsky (2021)

> Perry Sadorsky. "Predicting Gold and Silver Price Direction Using Tree-Based
> Classifiers." *Journal of Risk and Financial Management* 14(5), 198.

Paper ini sering dikutip sebagai bukti bahwa machine learning bisa memprediksi
arah harga emas dengan akurasi 85–90%. Setelah diperiksa, angka itu tidak dapat
dipakai untuk membenarkan forecast harian:

1. **Targetnya bukan 1 hari, tapi sampai 20 hari.** Label 20 hari pada tanggal
   t mencakup return t sampai t+20, sehingga label tanggal-tanggal berdekatan
   saling tumpang tindih.
2. **Metode split-nya tidak dinyatakan kronologis.** Yang terbaca hanya
   `[verbatim]` *"For the analysis, 80% of the data was used for training and 20%
   used for testing."* Tidak ada pernyataan bahwa urutan waktu dipertahankan.
3. **Angka cross-validation acak lebih tinggi daripada angka time-series CV**
   `[ringkasan, Tabel 3, belum terverifikasi]`: GLD 20 hari 0,8906 (CV acak)
   versus 0,8609 (tsCV); GLD 10 hari 0,8698 versus 0,8061. Pola ini konsisten
   dengan kebocoran informasi akibat label yang tumpang tindih.
4. **Tidak ada baseline naif atau kelas mayoritas.** Padahal paper itu sendiri
   menyebut `[verbatim]`: *"The percentage of up days for GLD never gets higher
   than 55% while the percentage of up days for SLV never gets higher than 53%."*
   Jadi hasil logit 55–60% hampir sama dengan menebak "naik" terus.
5. **Struktur lag fitur tidak dinyatakan** di teks yang terbaca, padahal
   fiturnya mencakup MA200 dan MA50 yang membentang jauh ke belakang.

Kesimpulan kita: paper ini bukan bukti bahwa arah harga emas harian dapat
diprediksi. Bandingkan dengan Aldemir dkk. (2026) yang menguji 1 hari secara
kronologis dan mendapat 55,94%, setara menebak "naik".

---

## 5. Sumber pendukung

- **Sarkandiz (2023), arXiv:2302.08897** — USD/TRY harian. Abstrak `[verbatim]`:
  *"the study concluded the simple models provide better forecasts for exchange
  rates than the complicated approaches."* Simple exponential smoothing
  mengalahkan semua alternatif. Hanya abstrak yang terbaca; bukan emas, jadi
  bobotnya rendah.
- **Pierdzioch, Risse & Rohloff (boosting, bulanan)** — prediktor yang paling
  sering terpilih dalam model optimalnya: lagged excess gold returns, tingkat
  inflasi, dan corporate bond spread. Frekuensi bulanan, bukan harian.
  Belum dibaca penuh.
- Satu studi survei menemukan peramal profesional **tidak** punya kemampuan
  market timing untuk arah harga emas (punya untuk perak).

**Celah yang sudah ditutup:** paper Bournemouth kini sudah dibaca penuh.
Lihat bagian 5a di bawah.


---

## 5a. Paper yang tadinya diblokir: Hassani, Silva, Gupta & Segnon (2015)

> Hossein Hassani, Emmanuel Sirimal Silva, Rangan Gupta, Mawuli K. Segnon.
> "Forecasting the price of gold." *Applied Economics*, terbit online 26 Maret
> 2015. DOI 10.1080/00036846.2015.1026580. 92 sitasi.

Situs `eprints.bournemouth.ac.uk` memblokir klien non-browser. Paper ini
akhirnya diperoleh dari salinan akses terbuka di repositori Universitas
Pretoria (institusi Gupta), lalu teks PDF-nya diekstrak lokal. Seluruh angka di
bawah `[verbatim dari tabel]`.

**Desain**
- Data **bulanan**, Januari 1972 – Desember 2013, dari kitco.com.
- Emas, plus perak, platinum, paladium, rodium untuk model multivariat.
- Horizon h = 1 sampai **24 bulan**.
- 17 model diuji, sembilan paling kompetitif dilaporkan: RW, AR, VAR, BAR,
  BVAR, ARIMA, ETS, ARFIMA, TBATS.
- Titik potong latih/uji ditentukan dengan uji pemecahan struktural
  Bai–Perron, dirancang agar **semua pemecahan struktural jatuh di bagian
  out-of-sample**, dengan estimasi rekursif. Ini desain validasi yang kuat.
- Benchmark dinyatakan eksplisit: *"We use the RW as a benchmark, as it is a
  widely accepted practice that a forecasting technique which is recommended
  for a particular forecast should at least be more accurate than a RW."*

**RMSE emas, horizon terpilih (Tabel 3)**

| Horizon (bulan) | RW | ARIMA | ETS | TBATS | AR | VAR |
|---|---|---|---|---|---|---|
| 1 | **28,17** | 29,52 | 28,99 | 28,23 | 30,41 | 63,57 |
| 2 | 43,17 | **24,97** | 27,02 | 43,11 | 49,53 | 126,30 |
| 3 | 54,31 | 52,60 | **48,05** | 60,38 | 60,83 | 152,83 |
| 9 | **106,77** | 334,92 | 278,16 | 308,04 | 139,79 | 402,32 |
| 24 | 196,23 | 141,60 | **137,35** | 138,91 | 447,99 | 21.536,77 |
| **Rata-rata** | 123,46 | 103,08 | **95,70** | 103,20 | 203,66 | 5.065,67 |

Baris Score (jumlah horizon di mana sebuah model terbaik dari semua):
ETS 14, TBATS 5, ARIMA 3, **RW 2**, sisanya 0.

**RRMSE ETS terhadap RW (Tabel 4), dan signifikansinya**

Rata-rata RRMSE ETS/RW = **0,78**, yakni ETS 22% lebih baik daripada RW
dirata-ratakan pada 24 horizon. Tapi inilah bagian yang menentukan:

**Sig.Score ETS versus RW = 4 dari 24 horizon.**

Artinya keunggulan ETS atas RW signifikan secara statistik hanya pada 4
horizon: h=2 (p=0,01), h=4 (p=0,05), h=5 (p=0,05), h=7 (p=0,10). Dua puluh
horizon sisanya tidak signifikan.

Bandingkan Sig.Score ETS terhadap model lain: AR 22, BAR 20, BVAR 19, VAR 16.
Jadi ETS unggul meyakinkan terhadap model-model yang lemah, tetapi tidak
terhadap random walk.

**Dua angka yang paling relevan bagi kita:**

1. **Pada h=1, RW adalah model terbaik dari sembilan.** RMSE 28,17, terendah di
   barisnya. RRMSE ETS/RW = **1,03**, artinya ETS 3% **lebih buruk** daripada
   RW, dan tanpa penanda signifikansi.
2. **Pada h=9, RW menang besar.** RMSE 106,77 melawan ETS 278,16 dan ARIMA
   334,92. RRMSE ETS/RW = 2,61.

**Pengakuan penulisnya sendiri** `[verbatim]`:

> "the superior out-of-sample forecasting RMSE results obtained by ETS in
> relation to RW, ARIMA, ARFIMA and TBATS models are less reliable owing to its
> considerably low statistical significance across the 24 horizons."

> "after the h = 10 months ahead step, none of the RRMSE results between
> ETS-RW, ETS-ARFIMA and ETS-TBATS are found to be statistically significant."

Penulis juga menerapkan uji Superior Predictive Ability (Hansen, 2005) dan
menyatakan ETS mendominasi semua model lain. Jadi ETS memang pilihan terbaik
**di antara model-model yang diuji** bila seseorang harus memilih satu model
untuk 24 horizon sekaligus.

**Koreksi terhadap ringkasan pencarian awal.** Hasil pencarian sebelumnya
menyebut ada studi di mana "hanya ARIMA yang mampu mengalahkan random walk di
setiap horizon". Itu **bukan** paper ini. Di paper ini rata-rata RMSE ARIMA
103,08 versus RW 123,46, dan Sig.Score ETS/ARIMA hanya 3 — ARIMA bahkan tidak
konsisten mengalahkan ETS. Klaim tersebut berasal dari sumber lain yang belum
diperiksa, dan tidak boleh dipakai.

**Dampaknya bagi Bot Emas:** paper ini **tidak** membatalkan kesimpulan kita,
justru memperkuatnya pada horizon pendek. Pada horizon terpendek yang mereka
uji (1 bulan), random walk adalah yang terbaik. Horizon kita lebih pendek lagi
(1 hari dan 7 hari), dan di sana Aldemir dkk. (2026) menemukan hal yang sama.

Satu hal baru yang paper ini tambahkan: **ETS (exponential smoothing) adalah
satu-satunya metode sederhana yang berulang kali muncul sebagai pesaing serius
random walk di horizon menengah.** Ini sejalan dengan dua sumber lain:
IMF WP/11/254 menemukan exponential smoother mengalahkan RW pada 728 hari
(16,8 vs 25,5), dan Sarkandiz (2023) menemukan simple exponential smoothing
mengalahkan semua alternatif pada USD/TRY. Tiga sumber independen menunjuk ke
metode yang sama, dan metode itu sederhana serta murah.

---

## 6. Kesimpulan untuk Bot Emas

**Metode paling efisien, menurut bukti yang terbaca, adalah yang paling
sederhana.**

1. **Titik ramalan: naif + drift.** Tidak ada bukti bahwa model yang lebih rumit
   mengalahkannya untuk horizon 1 hari. Satu-satunya hasil yang mendekati
   (Ridge, p satu sisi 0,038) diakui penulisnya berasal dari drift, yang dapat
   ditangkap dengan satu konstanta.
2. **Interval ketidakpastian: GARCH(1,1).** Di sinilah nilai nyata berada.
   Cakupan empiris 94,0% untuk interval 95%. Inilah satu-satunya komponen yang
   terbukti memberi informasi tambahan.
3. **Jangan pakai LSTM atau Transformer.** BiLSTM mendapat R² −0,0180, lebih
   buruk daripada naif, dengan data 3.153 observasi — dua kali lipat data kita.
4. **Hati-hati dengan model berbasis pohon untuk level harga.** Random Forest
   dan gradient boosting tidak dapat berekstrapolasi di luar rentang harga
   latih. Harga emas Indonesia sekarang berada di sekitar rekor tertinggi, jadi
   model pohon secara struktural tidak mampu meramalkan harga yang lebih tinggi
   dari apa pun yang pernah dilihatnya. Bila dipakai, hanya untuk ruang return,
   tidak untuk level harga.
5. **Modelkan return, bukan level harga.** R² 0,9965 di level harga adalah ilusi.
6. **Ambang akurasi arah bukan 50%, melainkan proporsi hari naik** (sekitar
   55%). Ini koreksi penting terhadap rencana awal.
7. **Bila kelak ingin horizon bulanan, pakai ETS (exponential smoothing).**
   Tiga sumber independen menunjuk ke sana: Hassani dkk. (RMSE rata-rata
   terendah dari 17 model, dominan pada uji SPA), IMF (exponential smoother
   mengalahkan RW pada 728 hari), dan Sarkandiz (SES mengalahkan semua
   alternatif). Catatan penting: keunggulan ETS atas RW signifikan hanya pada
   4 dari 24 horizon, dan **tidak ada pada h=1**. Jadi ETS layak dicoba untuk
   horizon menengah, bukan untuk besok.
8. **Backtest walk-forward, bukan split acak** — dikonfirmasi oleh praktik
   Aldemir dkk. dan oleh kegagalan metodologis Sadorsky.
