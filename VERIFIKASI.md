# VERIFIKASI: Zano Price-Feed and Oracle Consistency Monitor v0.1.0

## Angka spike yang dipakai

Sumber: `~/workspace/zano-quest/price-feed-monitor-spike/SPIKE-RESULT.md`
(6 Des 2026) dan snapshot mentah di `raw/round1`, `raw/round2`,
`raw/round2b`, `raw/btcx-pair-745.json`, `raw/fusd-orderbook-643.json`.

### Ronde 1 spike (6 Des 2026, 06:22:54-06:23:03Z)

- freedomdollar dashboard: coverage 0,73; reserves $4.015.568,10;
  reserves ZANO 1.584.819,93; ZANO $2,534; circulating 5.500.000;
  minted 12.000.000; updated 12/6/2026, 6:21:41 AM.
- ZanoStats headline: ZANO $1,974; 24h change -14,17% (field ini
  tidak dipakai tool ini; lihat bawah).
- ZanoStats exchanges: hotcoin $2,70; xt $2,45; biconomy $2,49;
  updatedAt 06:21:00Z; fetchedAt 06:22:11Z; source CoinGecko.
- Trade pair 643: rate 0,413545759737; high = low = rate;
  volume 0,1944492162283374; updatedAt 06:19:56Z.
- CoinGecko: ZANO $2,53.
- FreedomSwap: zanoPrice $2,53; buy 1,002; sell 0,998;
  bestAsk $1,977; bestBid $1,95; emergencyStop false.
- Divergensi inti: $2,534 vs $1,974 = 28,4%. Rentang penuh: $2,70
  vs $1,974 = 36,8%. Trade-implied: 1 / 0,413545759737 = $2,4181.
- Coverage: 0,7302x di harga dashboard; 0,7290x di CoinGecko;
  0,6968x di Trade-implied; 0,5688x di headline.
- BTCX: pair 745 rate 6.674,9351 ZANO per BTCX; Trade-implied
  6.674,9351 x $2,53 = $16.887,59; ZanoStats tradeStats BTCX
  22.199,31 ZANO x $1,974 = $43.821,44; gap 2,6x dalam USD.
- Self-consistency ZanoStats: fUSD tradeStats 0,50607 ZANO vs rate
  live Trade 0,41355 ZANO = selisih 22,4%.

### Ronde 2 spike (6 Des 2026, 06:53:51-06:54:11Z)

- Headline GAGAL transport (PARTIAL, IncompleteRead 8.880 byte,
  5 try habis). Spot check 06:54:27Z masih PARTIAL (6 try,
  8.886 byte). Nilai headline dari body parsial ($1,966) dicatat
  spike sebagai bukti pendukung saja, BUKAN data bersih; tool ini
  membuang body parsial dan tidak pernah mem-parse-nya.
- Exchanges menyajikan snapshot basi 4 hari (ourbit $3,01;
  hotcoin $3,00; xt $2,97; biconomy $2,74; updatedAt
  2026-12-02T15:15:50+00:00; fetchedAt 2026-12-02T15:17:31.808Z),
  lalu segar kembali 1 menit kemudian (fetchedAt 06:54:02.333Z).
  Flip-flop cache ini alasan monitor memeriksa fetchedAt/updatedAt
  tiap fetch dan menandai STALE.
- Dashboard $2,524; CoinGecko $2,52; FreedomSwap $2,52; rate Trade
  tetap 0,4135; bestAsk tetap $1,977. Spread sekitar 28% BERTAHAN.

### Angka-angka yang dipakai test

- Test divergensi memakai angka ronde 1: 2,534 vs 1,974 = 28,4%
  (inti) dan 2,70 vs 1,974 = 36,8% (rentang penuh).
- Test STALE memakai snapshot exchanges basi 4 hari ronde 2.
- Test BTCX memakai rate 745 dan tradeStats ronde 1.
- Test coverage memakai tabel ronde 1 (0,7302x / 0,7290x /
  0,6968x / 0,5688x).

## Angka live run build (ronde pertama, 6 Des 2026, 07:04:10Z)

Satu live `check` dijalankan dari workdir (PYTHONPATH=src,
--data-dir data). Hasil tersimpan di `data/history.jsonl` dan
`data/report.html`. Exit code: 2 (alert, divergensi inti di atas 5%).

- Feeds OK: 8/8, tidak ada yang mati, tidak ada yang STALE.
- freedomdollar dashboard: coverage 0,72; reserves $3.993.756,17;
  reserves ZANO 1.584.820,93; ZANO $2,520; circulating 5.500.000;
  minted 12.000.000; updated 12/6/2026, 7:03:45 AM (25 detik sebelum
  fetch, konsisten dengan asumsi dashboard_updated = UTC).
- ZanoStats headline: ZANO $1,968 (HTTP Date 07:04:13Z, 3 detik
  setelah fetched_utc karena fetched_utc dicatat saat ronde mulai;
  umur tercatat -3 detik, tidak material).
- ZanoStats exchanges: hotcoin $2,64; xt $2,45; biconomy $2,49;
  updatedAt 06:51:50Z (umur 740 detik, segar); fetchedAt segar.
- Trade pair 643: rate 0,413545759737 (tetap sejak ronde spike);
  volume 0,1944492162283374; updatedAt 07:00:17Z. Klasifikasi:
  "moved" karena ini ronde pertama monitor (tidak ada ronde
  sebelumnya untuk membandingkan rate).
- Trade pair 745: rate 6.674,9351 ZANO per BTCX (tetap);
  updatedAt 07:00:17Z.
- Order book 643: 32 order aktif; best ask 0,2679; best bid 0,5.
- CoinGecko: ZANO $2,52. FreedomSwap: zanoPrice $2,52; buy 1,002;
  sell 0,998; bestAsk $1,977; bestBid $1,95; emergencyStop false.
- Divergensi inti: 28,05% (dashboard $2,520 vs headline $1,968).
  Rentang penuh: 34,15% (hotcoin $2,64 vs headline $1,968).
  Klaster atas $2,45-$2,64 (6 titik); klaster bawah $1,968-$2,418
  (3 titik). Divergensi sekitar 28% dari spike BERTAHAN.
- Coverage: 0,7261x di harga dashboard dan CoinGecko; 0,6968x di
  Trade-implied; 0,5671x di headline.
- BTCX: Trade-implied $16.820,84; ZanoStats $43.558,50
  (tradeStats 22.133,38 ZANO x $1,968); gap 2,590x. Bobot rendah:
  volume 0 di kedua sisi.
- Self-consistency ZanoStats: fUSD tradeStats 0,50813 ZANO vs
  Trade 643 rate 0,41355 = +22,9%.
- Transport: headline lolos di attempt 1 kali ini; Trade 643 butuh
  4 attempt dan Trade 745 butuh 2 attempt (retry bekerja, sesuai
  syarat 1). Tidak ada feed yang mati sehingga fallback pairs-page
  tidak terpakai di ronde ini.

## Ronde verifikasi koordinator (ronde kedua, 6 Des 2026, 07:05:06Z)

Koordinator menjalankan ulang full test suite (30/30 lolos, 0,105
detik, tanpa network live di test) dan satu live `check` independen
dari workdir (PYTHONPATH=src, --data-dir data). Ronde ini tersimpan
sebagai record kedua di `data/history.jsonl`; laporan di-regenerate
(2 ronde, chart divergensi aktif). Exit code: 2 (alert).

- Feeds OK: 8/8, tidak ada yang mati, tidak ada yang STALE.
- freedomdollar dashboard: coverage 0,72; reserves $3.993.756,17
  (dashboard sendiri; hitung ulang 1.584.820,93 x $2,52 =
  $3.993.748,74, selisih $7,43 dari pembulatan harga tampil, tidak
  material); ZANO $2,520; circulating 5.500.000; minted 12.000.000;
  updated 12/6/2026, 7:03:45 AM.
- ZanoStats headline: ZANO $1,969 (HTTP Date 07:05:09Z; umur tercatat
  -3 detik, sama seperti ronde pertama, tidak material).
- ZanoStats exchanges: hotcoin $2,64; xt $2,45; biconomy $2,49;
  updatedAt 07:02:50Z (segar; endpoint sudah refresh dari 06:51:50Z
  di ronde pertama).
- Trade pair 643: rate 0,413545759737 (tetap); volume
  0,1944492162283374; updatedAt 07:05:20Z (umur tercatat -14 detik,
  tidak material). Klasifikasi: "flat market" (rate tetap +
  updatedAt segar), berbeda dari ronde pertama ("moved", karena
  belum ada pembanding). Pembeda datar vs basi bekerja antar ronde.
- Trade pair 745: rate 6.674,9351 ZANO per BTCX (tetap);
  updatedAt 07:05:20Z.
- Order book 643: 32 order aktif; best ask 0,2679; best bid 0,5.
- CoinGecko: ZANO $2,52. FreedomSwap: zanoPrice $2,52; buy 1,002;
  sell 0,998; bestAsk $1,977; bestBid $1,95; emergencyStop false
  (HTTP 202, tetap di-parse sebagai OK).
- Divergensi inti: 27,98% (dashboard $2,520 vs headline $1,969).
  Rentang penuh: 34,08% (hotcoin $2,64 vs headline $1,969).
  Klaster atas $2,45-$2,64 (6 titik); klaster bawah $1,969-$2,418
  (3 titik). Divergensi sekitar 28% dari spike BERTAHAN di dua
  ronde independen berurutan (28,05% lalu 27,98%).
- Coverage: 0,7261x di harga dashboard dan CoinGecko; 0,6968x di
  Trade-implied; 0,5674x di headline.
- BTCX: Trade-implied $16.820,84; ZanoStats $43.611,29
  (tradeStats 22.148,95 ZANO x $1,969); gap 2,593x. Bobot rendah:
  volume 0 di kedua sisi.
- Self-consistency ZanoStats: fUSD tradeStats 0,50813 ZANO vs
  Trade 643 rate 0,41355 = +22,9%.
- Transport: Trade 643 butuh 4 attempt di ronde ini juga; Trade
  745 butuh 2 attempt. Retry bekerja; tidak ada feed yang mati.

## Recheck independen divisi konten creator (ronde ketiga, 6 Des 2026, 07:07:47Z)

Divisi konten creator menjalankan ulang full test suite (30/30
lolos, 0,098 detik, tanpa network live di test) dan satu live `check`
independen dari workdir. Ronde ini tersimpan sebagai record ketiga di
`data/history.jsonl`; laporan di-regenerate (3 ronde, chart
divergensi aktif). Exit code: 2 (alert).

- Feeds OK: 8/8, tidak ada yang mati, tidak ada yang STALE.
- freedomdollar dashboard: coverage 0,72; reserves $3.992.636,70
  (dashboard sendiri; hitung ulang 1.584.820,93 x $2,519 =
  $3.992.163,92, selisih $472,78 dari pembulatan harga tampil, tidak
  material); ZANO $2,519; circulating 5.500.000; minted 12.000.000;
  updated 12/6/2026, 7:06:13 AM.
- ZanoStats headline: ZANO $1,972 (HTTP Date 07:07:50Z; umur tercatat
  -3 detik, tidak material).
- ZanoStats exchanges: hotcoin $2,64; xt $2,45; biconomy $2,49;
  updatedAt 07:02:50Z, fetchedAt 07:04:14Z (segar).
- Trade pair 643: rate 0,413545759737 (tetap); volume
  0,1944492162283374; updatedAt 07:05:20Z. Klasifikasi: "flat market".
- Trade pair 745: rate 6.674,9351 ZANO per BTCX (tetap);
  updatedAt 07:05:20Z.
- Order book 643: 32 order aktif; best ask 0,2679; best bid 0,5.
- CoinGecko: ZANO $2,52. FreedomSwap: zanoPrice $2,52; buy 1,002;
  sell 0,998; bestAsk $1,977; bestBid $1,95; emergencyStop false
  (HTTP 202, tetap di-parse sebagai OK).
- Divergensi inti: 27,79% (CoinGecko $2,520 vs headline $1,972;
  ronde ini max point-nya CoinGecko, bukan dashboard, dan tool
  memberi label max dengan benar). Rentang penuh: 33,87% (hotcoin
  $2,64 vs headline $1,972). Klaster atas $2,45-$2,64 (6 titik);
  klaster bawah $1,972-$2,418 (3 titik). Divergensi sekitar 28%
  BERTAHAN di tiga ronde independen berurutan (28,05% lalu 27,98%
  lalu 27,79%).
- Coverage: dashboard 0,7258x; CoinGecko 0,7261x; Trade-implied
  0,6968x; headline 0,5682x.
- BTCX: Trade-implied $16.814,16; ZanoStats $43.558,43 (tradeStats
  22.088,45 ZANO x $1,972); gap 2,591x. Bobot rendah: volume 0 di
  kedua sisi.
- Self-consistency ZanoStats: fUSD tradeStats 0,50710 ZANO vs
  Trade 643 rate 0,41355 = +22,6%.
- Transport: Trade 643 butuh 2 attempt; Trade 745 butuh 1 attempt.
  Retry bekerja; tidak ada feed yang mati.
- Pemeriksaan kebocoran konten creator: bersih (nol hit
  api_key/token/password/secret/mnemonic/private key/bearer/
  authorization; tidak ada alamat wallet; satu-satunya string 64-hex
  adalah ID Confidential Asset publik fUSD). Em dash 0, en dash 0.

## Kelemahan yang diketahui

- Truncation headline: bundle ZanoStats (~10,7 KB) terpotong proxy
  egress VM di sekitar 8,2-8,9 KB pada sekitar separuh percobaan;
  ronde 2 spike menghabiskan 5 try + 6 try spot check tanpa satu
  pun body lengkap. Retry 6x dengan backoff tidak selalu cukup.
  Mitigasi: partial read diperlakukan gagal (body dibuang, tidak
  di-parse), dan degradasi anggun menghitung divergensi dari
  Trade-implied + FreedomSwap bestAsk saat headline mati.
  Optimasi opsional yang belum dibangun: Range request 4 KB pertama
  (field zanoPrice ada di byte 1755), bukan andalan.
- Flip-flop cache exchanges: endpoint ZanoStats bisa menyajikan
  snapshot basi 4 hari lalu segar kembali 1 menit kemudian.
  Mitigasi: tiap fetch memeriksa fetchedAt/updatedAt dan menandai
  STALE; snapshot basi tidak pernah tampil sebagai data kini dan
  tidak memicu alert.
- CoinGecko free tier: dokumentasi membatasi 5-15 call/menit;
  poll 10-15 menit sekali aman. Bila 429, backoff dan pakai ronde
  terakhir yang tersimpan.
- Kerapuhan sumber: path API bisa berubah (Trade API v2 sedang
  dibangun tim) dan field bisa hilang. Parser gagal keras dengan
  nama field yang hilang, bukan angka basi; tiap feed dicatat
  status + error-nya; satu feed mati tidak menghentikan feed lain.
- usd_24h_change ZanoStats tidak stabil: -17,86% ke -14,09% ke
  -14,17% ke -17,36% dalam sekitar 50 menit padahal harga hampir
  tidak bergerak ($1,977 ke $1,966). Tool ini tidak pernah membaca
  field itu; perubahan harga dihitung dari histori monitor sendiri.
- Headline ZanoStats tidak berlabel sumber: disajikan apa adanya
  dengan label "sumber tidak dinyatakan ZanoStats"; atribusi
  memakai tabel exchanges (berlabel CoinGecko).

## Asumsi yang didokumentasikan

- dashboard_updated = UTC. Halaman freedomdollar tidak menyatakan
  zona waktu untuk "Last updated". Bukti pendukung: stempel ronde 1
  spike (12/6/2026, 6:21:41 AM) sekitar 1 menit sebelum fetch,
  yang hanya benar bila stempel itu UTC. Bila halaman suatu saat
  menyatakan zona waktu, perbarui parser dan catatan ini.
- Trade-implied ZANO USD memakai asumsi peg fUSD = $1; konteks
  peg dicatat tiap ronde lewat FreedomSwap buy/sell.
- Feed tanpa timestamp sumber (CoinGecko, FreedomSwap): umur 0 saat
  fetch; tidak bisa STALE karena umur, tapi fetch gagal berarti
  mati, bukan basi.
- BTCX berbobot rendah: volume 0 di kedua sisi, jadi gap BTCX
  adalah selisih dua harga basi, bukan dua feed live yang bergerak.
  Fakta tetap benar, bobot lebih rendah daripada divergensi ZANO.

## Feed yang dipakai (hanya daftar ini)

freedomdollar dashboard, ZanoStats headline, ZanoStats exchanges,
Trade pair 643, Trade pair 745 (fallback get-pairs-page), Trade
order book 643, CoinGecko, FreedomSwap rates. Tidak ada feed lain
yang ditambahkan; penambahan feed butuh alasan tertulis di sini
dulu.
