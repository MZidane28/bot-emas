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

### lm_pegadaian (1 gram)

404 observasi, 2025-07-07 sampai 2026-12-03. Simpangan baku return harian 0,952% dari 400 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 340 | naif | 27859 | 16921 | 0,632% | -0,0043 | - | 40,29% | 21,76% | acuan | - |
| 1 hari | 340 | naif+drift | 27872 | 17549 | 0,655% | 0,0030 | 40,29% | 40,29% | 21,76% | 0,049 | 0,961 |
| 7 hari | 328 | naif | 78447 | 58366 | 2,207% | -0,0297 | - | 53,96% | 2,13% | acuan | - |
| 7 hari | 328 | naif+drift | 78554 | 58774 | 2,210% | 0,0146 | 53,96% | 53,96% | 2,13% | 0,029 | 0,976 |

### lm_antam (1 gram)

443 observasi, 2025-07-07 sampai 2026-10-23. Simpangan baku return harian 1,144% dari 439 pasangan hari berurutan.

| Horizon | n | Model | RMSE | MAE | MAPE | R² return | Akurasi arah | Hari naik | Hari datar | Statistik DM | p dua sisi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 hari | 379 | naif | 33445 | 18905 | 0,705% | -0,0060 | - | 43,54% | 20,58% | acuan | - |
| 1 hari | 379 | naif+drift | 33468 | 19349 | 0,721% | -0,0015 | 43,54% | 43,54% | 20,58% | 0,098 | 0,922 |
| 7 hari | 367 | naif | 71226 | 52714 | 1,993% | -0,0357 | - | 51,23% | 1,36% | acuan | - |
| 7 hari | 367 | naif+drift | 71721 | 53613 | 2,014% | -0,0040 | 51,23% | 51,23% | 1,36% | 0,158 | 0,874 |

## Kesimpulan

Dari 6 kombinasi seri-horizon yang diuji:

- Naif+drift mengalahkan naif pada RMSE di **0 dari 6** kombinasi.
- Tidak satu pun selisih itu signifikan pada p < 0,05; p terkecil adalah **0,874**.
- R² ruang return positif pada 2 dari 6 kombinasi untuk naif+drift, dan negatif untuk naif di hampir semuanya. R² naif negatif memang bentuknya: naif meramalkan return nol, sementara rata-rata return positif.

**Akurasi arah naif+drift selalu sama persis dengan proporsi hari naik.** Itu bukan kebetulan dan bukan bug: drift emas positif, jadi model ini selalu meramalkan "naik", sehingga tebakannya benar tepat pada hari-hari yang naik. Inilah alasan ambang §9.5 adalah proporsi hari naik, bukan 50%.

**Hari datar harus dibaca bersama kolom hari naik.** Pada horizon 1 hari, 11%-22% pasangan tidak bergerak sama sekali karena harga fisik sering ditahan sehari penuh. Hari datar dihitung sebagai "tidak naik", sehingga proporsi hari naik bisa di bawah 50% walau harga naik puluhan persen sepanjang periode. Model arah apa pun di M4 harus dinilai terhadap ketiga angka itu, bukan terhadap satu.

Hasil ini sejalan dengan literatur (LITERATURE.md): pada horizon terpendek, random walk tidak terkalahkan. Satu konstanta drift pun tidak memberi keunggulan yang signifikan. Yang masih layak dikejar di M4 adalah **interval ketidakpastiannya**, bukan titik ramalannya (PRD §9.3).
