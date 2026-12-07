# Evaluasi baseline ramalan

Dihasilkan `python3 evaluate.py --report` pada 2026-12-07.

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

408 observasi, 2025-07-07 sampai 2026-12-07. Simpangan baku return harian 0,949% dari 404 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 344 | naif | 27747 | 16852 | 0,630% | -0,0050 | - | 40,41% | 22,09% | acuan | - |
| 1 hari | 344 | naif+drift | 27756 | 17474 | 0,653% | 0,0027 | 40,41% | 40,41% | 22,09% | 0,033 | 0,974 |
| 7 hari | 332 | naif | 78044 | 58018 | 2,195% | -0,0311 | - | 54,52% | 2,11% | acuan | - |
| 7 hari | 332 | naif+drift | 78123 | 58340 | 2,194% | 0,0140 | 54,52% | 54,52% | 2,11% | 0,022 | 0,982 |

#### Cakupan interval, lm_pegadaian

Cakupan empiris: berapa persen harga sebenarnya jatuh di dalam interval. Target = tingkat nominalnya. Lebar = rata-rata lebar interval sebagai fraksi harga saat itu; pada cakupan yang sama, lebih sempit lebih baik.

| Nominal | Horizon | Metode | Cakupan | Selisih | Lebar | n |
|---|---|---|---|---|---|---|
| 95% | 1 hari | GARCH + FHS + rasio | 93,24% | -1,76 pp | 3,47% | 340 |
| 95% | 1 hari | EWMA 0,94 + rasio | 94,12% | -0,88 pp | 3,59% | 340 |
| 95% | 1 hari | sd tetap + rasio | 94,71% | -0,29 pp | 3,54% | 340 |
| 95% | 1 hari | historis h hari | 92,35% | -2,65 pp | 3,36% | 340 |
| 95% | 1 hari | GARCH(1,1)-t (§9.3) | 93,53% | -1,47 pp | 3,29% | 340 |
| 95% | 7 hari | GARCH + FHS + rasio | 89,33% | -5,67 pp | 9,93% | 328 |
| 95% | 7 hari | EWMA 0,94 + rasio | 92,07% | -2,93 pp | 10,67% | 328 |
| 95% | 7 hari | sd tetap + rasio | 92,38% | -2,62 pp | 10,41% | 328 |
| 95% | 7 hari | historis h hari | 86,89% | -8,11 pp | 10,51% | 328 |
| 95% | 7 hari | GARCH(1,1)-t (§9.3) | 87,50% | -7,50 pp | 8,69% | 328 |
| 80% | 1 hari | GARCH + FHS + rasio | 75,00% | -5,00 pp | 1,85% | 340 |
| 80% | 1 hari | EWMA 0,94 + rasio | 82,35% | 2,35 pp | 2,35% | 340 |
| 80% | 1 hari | sd tetap + rasio | 85,00% | 5,00 pp | 2,31% | 340 |
| 80% | 1 hari | historis h hari | 75,59% | -4,41 pp | 1,89% | 340 |
| 80% | 1 hari | GARCH(1,1)-t (§9.3) | 73,24% | -6,76 pp | 1,76% | 340 |
| 80% | 7 hari | GARCH + FHS + rasio | 69,51% | -10,49 pp | 6,06% | 328 |
| 80% | 7 hari | EWMA 0,94 + rasio | 75,91% | -4,09 pp | 6,97% | 328 |
| 80% | 7 hari | sd tetap + rasio | 79,27% | -0,73 pp | 6,81% | 328 |
| 80% | 7 hari | historis h hari | 75,61% | -4,39 pp | 6,32% | 328 |
| 80% | 7 hari | GARCH(1,1)-t (§9.3) | 58,23% | -21,77 pp | 4,66% | 328 |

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
| 1 | EWMA 0,94 + rasio | 2,79 pp | 12 |
| 2 | sd tetap + rasio | 2,96 pp | 12 |
| 3 | GARCH + FHS + rasio | 4,74 pp | 12 |
| 4 | historis h hari | 4,85 pp | 12 |
| 5 | GARCH(1,1)-t (§9.3) | 7,97 pp | 12 |

Metode paling terkalibrasi: **EWMA 0,94 + rasio**.

**GARCH(1,1)-t seperti ditetapkan PRD §9.3 berada di peringkat 5 dari 5, dengan rata-rata simpangan 7,97 pp.** Itu bukan kegagalan GARCH sebagai model volatilitas, melainkan kegagalan asumsi Student-t pada seri ini: 11%-22% return hariannya tepat nol karena harga fisik sering ditahan sehari penuh, dan MLE menanggapi lonjakan massa di nol itu dengan nu 2,7-3,3. Student-t terstandar dengan nu sekecil itu punya kuantil TENGAH lebih sempit daripada normal, sehingga interval 80%-nya jauh terlalu sempit.

Dua koreksi yang terukur penting, keduanya berlaku untuk semua metode:

1. **Koreksi rasio varians.** Return harian berautokorelasi lag-1 sekitar +0,145, sehingga varians 7 hari adalah 1,25 kali h x varians harian, bukan 1,00. Tanpa koreksi ini setiap metode kurang-cakup pada horizon 7 hari sekitar 6-9 pp.
2. **Interval 80% harus diuji terpisah dari 95%.** Metode yang hampir tepat pada 95% bisa salah 20 pp pada 80%. Menguji satu tingkat saja akan melewatkan itu.
