# Evaluasi baseline ramalan

Dihasilkan `python3 evaluate.py --report` pada 2026-12-03.

Metode: walk-forward, drift diestimasi hanya dari data sampai `t`,
pasangan `(t, t+h)` dibentuk menurut kalender (PRD §9.6).
R² di ruang return, bukan level harga. Akurasi arah dibandingkan ke
proporsi hari naik, bukan 50% (PRD §9.5).

`DM vs naif` negatif berarti naif+drift lebih baik. p dua sisi,
varian Newey-West dengan lag h-1.

### pluang (1 gram)

1358 observasi, 2023-02-22 sampai 2026-12-02. Simpangan baku return harian 1,015% dari 1336 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 1286 | naif | 24861 | 11928 | 0,573% | -0,0032 | - | 48,76% | 11,04% | acuan | - |
| 1 hari | 1286 | naif+drift | 24865 | 12014 | 0,579% | -0,0003 | 48,76% | 48,76% | 11,04% | 0,092 | 0,926 |
| 7 hari | 1284 | naif | 76011 | 40848 | 1,930% | -0,0217 | - | 59,50% | 0,00% | acuan | - |
| 7 hari | 1284 | naif+drift | 76067 | 40494 | 1,905% | -0,0021 | 59,50% | 59,50% | 0,00% | 0,072 | 0,942 |

#### Cakupan interval, pluang

Cakupan empiris: berapa persen harga sebenarnya jatuh di dalam interval. Target = tingkat nominalnya. Lebar = rata-rata lebar interval sebagai fraksi harga saat itu; pada cakupan yang sama, lebih sempit lebih baik.

| Nominal | Horizon | Metode | Cakupan | Selisih | Lebar | n |
|---|---|---|---|---|---|---|
| 95% | 1 hari | GARCH + FHS + rasio | 92,18% | -2,82 pp | 3,09% | 1266 |
| 95% | 1 hari | EWMA 0,94 + rasio | 93,05% | -1,95 pp | 3,45% | 1266 |
| 95% | 1 hari | sd tetap + rasio | 91,07% | -3,93 pp | 2,78% | 1266 |
| 95% | 1 hari | historis h hari | 89,81% | -5,19 pp | 2,69% | 1266 |
| 95% | 1 hari | GARCH(1,1)-t (§9.3) | 90,52% | -4,48 pp | 2,75% | 1266 |
| 95% | 7 hari | GARCH + FHS + rasio | 89,22% | -5,78 pp | 8,30% | 1262 |
| 95% | 7 hari | EWMA 0,94 + rasio | 90,65% | -4,35 pp | 9,53% | 1262 |
| 95% | 7 hari | sd tetap + rasio | 89,14% | -5,86 pp | 7,66% | 1262 |
| 95% | 7 hari | historis h hari | 87,56% | -7,44 pp | 7,92% | 1262 |
| 95% | 7 hari | GARCH(1,1)-t (§9.3) | 86,05% | -8,95 pp | 7,17% | 1262 |
| 80% | 1 hari | GARCH + FHS + rasio | 77,09% | -2,91 pp | 1,75% | 1266 |
| 80% | 1 hari | EWMA 0,94 + rasio | 82,23% | 2,23 pp | 2,26% | 1266 |
| 80% | 1 hari | sd tetap + rasio | 78,91% | -1,09 pp | 1,82% | 1266 |
| 80% | 1 hari | historis h hari | 72,75% | -7,25 pp | 1,43% | 1266 |
| 80% | 1 hari | GARCH(1,1)-t (§9.3) | 69,83% | -10,17 pp | 1,39% | 1266 |
| 80% | 7 hari | GARCH + FHS + rasio | 74,96% | -5,04 pp | 4,87% | 1262 |
| 80% | 7 hari | EWMA 0,94 + rasio | 79,95% | -0,05 pp | 6,23% | 1262 |
| 80% | 7 hari | sd tetap + rasio | 76,70% | -3,30 pp | 5,01% | 1262 |
| 80% | 7 hari | historis h hari | 69,02% | -10,98 pp | 3,90% | 1262 |
| 80% | 7 hari | GARCH(1,1)-t (§9.3) | 64,10% | -15,90 pp | 3,62% | 1262 |

### lm_pegadaian (1 gram)

404 observasi, 2025-07-07 sampai 2026-12-03. Simpangan baku return harian 0,952% dari 400 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 340 | naif | 27859 | 16921 | 0,632% | -0,0043 | - | 40,29% | 21,76% | acuan | - |
| 1 hari | 340 | naif+drift | 27872 | 17549 | 0,655% | 0,0030 | 40,29% | 40,29% | 21,76% | 0,049 | 0,961 |
| 7 hari | 328 | naif | 78447 | 58366 | 2,207% | -0,0297 | - | 53,96% | 2,13% | acuan | - |
| 7 hari | 328 | naif+drift | 78554 | 58774 | 2,210% | 0,0146 | 53,96% | 53,96% | 2,13% | 0,029 | 0,976 |

#### Cakupan interval, lm_pegadaian

Cakupan empiris: berapa persen harga sebenarnya jatuh di dalam interval. Target = tingkat nominalnya. Lebar = rata-rata lebar interval sebagai fraksi harga saat itu; pada cakupan yang sama, lebih sempit lebih baik.

| Nominal | Horizon | Metode | Cakupan | Selisih | Lebar | n |
|---|---|---|---|---|---|---|
| 95% | 1 hari | GARCH + FHS + rasio | 93,15% | -1,85 pp | 3,47% | 336 |
| 95% | 1 hari | EWMA 0,94 + rasio | 94,05% | -0,95 pp | 3,60% | 336 |
| 95% | 1 hari | sd tetap + rasio | 94,64% | -0,36 pp | 3,53% | 336 |
| 95% | 1 hari | historis h hari | 92,26% | -2,74 pp | 3,36% | 336 |
| 95% | 1 hari | GARCH(1,1)-t (§9.3) | 93,45% | -1,55 pp | 3,29% | 336 |
| 95% | 7 hari | GARCH + FHS + rasio | 89,20% | -5,80 pp | 9,93% | 324 |
| 95% | 7 hari | EWMA 0,94 + rasio | 91,98% | -3,02 pp | 10,69% | 324 |
| 95% | 7 hari | sd tetap + rasio | 92,28% | -2,72 pp | 10,41% | 324 |
| 95% | 7 hari | historis h hari | 86,73% | -8,27 pp | 10,49% | 324 |
| 95% | 7 hari | GARCH(1,1)-t (§9.3) | 87,35% | -7,65 pp | 8,69% | 324 |
| 80% | 1 hari | GARCH + FHS + rasio | 74,70% | -5,30 pp | 1,85% | 336 |
| 80% | 1 hari | EWMA 0,94 + rasio | 82,14% | 2,14 pp | 2,35% | 336 |
| 80% | 1 hari | sd tetap + rasio | 84,82% | 4,82 pp | 2,31% | 336 |
| 80% | 1 hari | historis h hari | 75,30% | -4,70 pp | 1,89% | 336 |
| 80% | 1 hari | GARCH(1,1)-t (§9.3) | 72,92% | -7,08 pp | 1,76% | 336 |
| 80% | 7 hari | GARCH + FHS + rasio | 69,14% | -10,86 pp | 6,06% | 324 |
| 80% | 7 hari | EWMA 0,94 + rasio | 75,62% | -4,38 pp | 6,99% | 324 |
| 80% | 7 hari | sd tetap + rasio | 79,01% | -0,99 pp | 6,80% | 324 |
| 80% | 7 hari | historis h hari | 75,31% | -4,69 pp | 6,32% | 324 |
| 80% | 7 hari | GARCH(1,1)-t (§9.3) | 57,72% | -22,28 pp | 4,66% | 324 |

### lm_antam (1 gram)

443 observasi, 2025-07-07 sampai 2026-10-23. Simpangan baku return harian 1,144% dari 439 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 379 | naif | 33445 | 18905 | 0,705% | -0,0060 | - | 43,54% | 20,58% | acuan | - |
| 1 hari | 379 | naif+drift | 33468 | 19349 | 0,721% | -0,0015 | 43,54% | 43,54% | 20,58% | 0,098 | 0,922 |
| 7 hari | 367 | naif | 71226 | 52714 | 1,993% | -0,0357 | - | 51,23% | 1,36% | acuan | - |
| 7 hari | 367 | naif+drift | 71721 | 53613 | 2,014% | -0,0040 | 51,23% | 51,23% | 1,36% | 0,158 | 0,874 |

#### Cakupan interval, lm_antam

Cakupan empiris: berapa persen harga sebenarnya jatuh di dalam interval. Target = tingkat nominalnya. Lebar = rata-rata lebar interval sebagai fraksi harga saat itu; pada cakupan yang sama, lebih sempit lebih baik.

| Nominal | Horizon | Metode | Cakupan | Selisih | Lebar | n |
|---|---|---|---|---|---|---|
| 95% | 1 hari | GARCH + FHS + rasio | 93,62% | -1,38 pp | 3,96% | 376 |
| 95% | 1 hari | EWMA 0,94 + rasio | 93,88% | -1,12 pp | 4,10% | 376 |
| 95% | 1 hari | sd tetap + rasio | 94,68% | -0,32 pp | 4,32% | 376 |
| 95% | 1 hari | historis h hari | 93,88% | -1,12 pp | 4,00% | 376 |
| 95% | 1 hari | GARCH(1,1)-t (§9.3) | 93,35% | -1,65 pp | 3,84% | 376 |
| 95% | 7 hari | GARCH + FHS + rasio | 90,96% | -4,04 pp | 9,52% | 365 |
| 95% | 7 hari | EWMA 0,94 + rasio | 91,23% | -3,77 pp | 9,91% | 365 |
| 95% | 7 hari | sd tetap + rasio | 92,60% | -2,40 pp | 10,26% | 365 |
| 95% | 7 hari | historis h hari | 91,78% | -3,22 pp | 9,96% | 365 |
| 95% | 7 hari | GARCH(1,1)-t (§9.3) | 92,33% | -2,67 pp | 10,49% | 365 |
| 80% | 1 hari | GARCH + FHS + rasio | 78,19% | -1,81 pp | 2,11% | 376 |
| 80% | 1 hari | EWMA 0,94 + rasio | 84,57% | 4,57 pp | 2,68% | 376 |
| 80% | 1 hari | sd tetap + rasio | 88,03% | 8,03 pp | 2,83% | 376 |
| 80% | 1 hari | historis h hari | 77,93% | -2,07 pp | 2,01% | 376 |
| 80% | 1 hari | GARCH(1,1)-t (§9.3) | 76,60% | -3,40 pp | 2,03% | 376 |
| 80% | 7 hari | GARCH + FHS + rasio | 69,86% | -10,14 pp | 5,58% | 365 |
| 80% | 7 hari | EWMA 0,94 + rasio | 74,79% | -5,21 pp | 6,48% | 365 |
| 80% | 7 hari | sd tetap + rasio | 81,92% | 1,92 pp | 6,71% | 365 |
| 80% | 7 hari | historis h hari | 81,37% | 1,37 pp | 6,58% | 365 |
| 80% | 7 hari | GARCH(1,1)-t (§9.3) | 69,04% | -10,96 pp | 5,54% | 365 |

## Kesimpulan

Dari 6 kombinasi seri-horizon yang diuji:

- Naif+drift mengalahkan naif pada RMSE di **0 dari 6** kombinasi.
- Tidak satu pun selisih itu signifikan pada p < 0,05; p terkecil adalah **0,874**.
- R² ruang return positif pada 2 dari 6 kombinasi untuk naif+drift, dan negatif untuk naif di hampir semuanya. R² naif negatif memang bentuknya: naif meramalkan return nol, sementara rata-rata return positif.

**Akurasi arah naif+drift selalu sama persis dengan proporsi hari naik.** Itu bukan kebetulan dan bukan bug: drift emas positif, jadi model ini selalu meramalkan "naik", sehingga tebakannya benar tepat pada hari-hari yang naik. Inilah alasan ambang §9.5 adalah proporsi hari naik, bukan 50%.

**Hari datar harus dibaca bersama kolom hari naik.** Pada horizon 1 hari, 11%-22% pasangan tidak bergerak sama sekali karena harga fisik sering ditahan sehari penuh. Hari datar dihitung sebagai "tidak naik", sehingga proporsi hari naik bisa di bawah 50% walau harga naik puluhan persen sepanjang periode. Model arah apa pun di M4 harus dinilai terhadap ketiga angka itu, bukan terhadap satu.

Hasil ini sejalan dengan literatur (LITERATURE.md): pada horizon terpendek, random walk tidak terkalahkan. Satu konstanta drift pun tidak memberi keunggulan yang signifikan. Yang masih layak dikejar di M4 adalah **interval ketidakpastiannya**, bukan titik ramalannya (PRD §9.3).

## Kesimpulan interval

Peringkat menurut rata-rata selisih mutlak cakupan atas seluruh sel (seri x horizon x tingkat). Makin kecil makin terkalibrasi.

| Peringkat | Metode | Rata-rata selisih mutlak | Sel |
|---|---|---|---|
| 1 | EWMA 0,94 + rasio | 2,81 pp | 12 |
| 2 | sd tetap + rasio | 2,98 pp | 12 |
| 3 | GARCH + FHS + rasio | 4,81 pp | 12 |
| 4 | historis h hari | 4,92 pp | 12 |
| 5 | GARCH(1,1)-t (§9.3) | 8,06 pp | 12 |

Metode paling terkalibrasi: **EWMA 0,94 + rasio**.

**GARCH(1,1)-t seperti ditetapkan PRD §9.3 berada di peringkat 5 dari 5, dengan rata-rata simpangan 8,06 pp.** Itu bukan kegagalan GARCH sebagai model volatilitas, melainkan kegagalan asumsi Student-t pada seri ini: 11%-22% return hariannya tepat nol karena harga fisik sering ditahan sehari penuh, dan MLE menanggapi lonjakan massa di nol itu dengan nu 2,7-3,3. Student-t terstandar dengan nu sekecil itu punya kuantil TENGAH lebih sempit daripada normal, sehingga interval 80%-nya jauh terlalu sempit.

Dua koreksi yang terukur penting, keduanya berlaku untuk semua metode:

1. **Koreksi rasio varians.** Return harian berautokorelasi lag-1 sekitar +0,145, sehingga varians 7 hari adalah 1,25 kali h x varians harian, bukan 1,00. Tanpa koreksi ini setiap metode kurang-cakup pada horizon 7 hari sekitar 6-9 pp.
2. **Interval 80% harus diuji terpisah dari 95%.** Metode yang hampir tepat pada 95% bisa salah 20 pp pada 80%. Menguji satu tingkat saja akan melewatkan itu.
