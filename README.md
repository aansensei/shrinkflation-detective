# Shrinkflation Detective (Enterprise Edition)

Real-Time Retail Price Integrity and Unit-Economics Engine.

**[Read in English](#english-version) | [Doc bang Tieng Viet](#vietnamese-version)**

<a id="english-version"></a>

## English Version

### The Observation

A bowl of crispy stir-fried noodles in Ho Chi Minh City used to cost 55,000 VND and came loaded with shrimp and squid. Today, the same bowl costs 70,000 VND, and the seafood has noticeably thinned out. The nominal price increased 27 percent, while the real price per unit increased even more because the portion shrank at the same time.

This pattern appears across everyday retail staples. Manufacturers frequently hold the shelf tag steady while trimming package weight, volume, or sheet count. The official Consumer Price Index (CPI) tracks listed prices and misses silent quantity reductions. Shrinkflation Detective tracks unit economics (`$/oz`, `$/ml`, `$/count`), separates macro cost push from package shrinkage, and provides calibrated Buy or Wait guidance.

### Research Questions

- **H1 (PPI as a Leading Indicator):** Input cost increases measured by the Producer Price Index (`PPIACO`, `WPSFD49207`) lead retail shrinkflation events by 2 to 3 quarters because manufacturers prefer silent quantity cuts over visible price hikes when raw costs rise.
- **H2 (Price Salience as a Predictor):** Categories with strong consumer price anchors (snacks, beverages, household staples) exhibit higher shrinkflation rates than low-salience categories.

### Current Implementation Status (Preparation Phase)

This repository delivers the production foundation so you can clone, boot the local stack, inspect the initial UI on fictional sample data, and implement ML and streaming phases incrementally.

| Component | Status | Location |
| --- | --- | --- |
| Unit normalizer (fixed `lb` regex, multi-pack, `pack of N`) | Working with tests | `services/streaming/unit_normalizer.py` |
| Kroger OAuth2 client, gzipped SHA-256 raw landing, Kafka producer | Working | `services/ingestion/` |
| Baseline LAG shrinkflation detector and monthly SFI | Working with tests | `services/ml/baseline_detector.py` |
| Point-in-time Macro Bridge (`PointInTimeMacro`, Fixture, Parquet, ALFRED) | Working with leakage test | `services/ml/macro_bridge/` |
| Polyglot database schemas (Postgres SCD2, Cassandra CQL, Redis spec) | Working | `db/` |
| FastAPI service (health, products, sample endpoints, Redis reader) | Working | `services/api/` |
| Next.js App Router UI (3 screens, Cmd+K, Aquamarine dark theme, brand kit) | Working on sample data | `apps/web/`, `brand/` |
| Spark Structured Streaming, MinHash+LSH, Count-Min Sketch | Typed stub (Phase 2) | `services/streaming/` |
| Flagship Conformalized Quantile LightGBM, CQR, TreeSHAP, Drift, MLflow | Typed stub (Phase 3 to 4) | `services/ml/` |

### Quick Start

1. Copy `.env.example` to `.env` and fill in any API credentials you plan to use (`KROGER_CLIENT_ID`, `KROGER_CLIENT_SECRET`, `FRED_API_KEY`).
2. Start the core services (PostgreSQL, Redis, FastAPI):

```bash
docker compose --profile core up -d
```

3. Run the web frontend (runs on deterministic fictional sample data by default via `NEXT_PUBLIC_USE_MOCK_DATA=true`):

```bash
cd apps/web
npm install
npm run dev
```

4. Run tests and checks:

```bash
pytest
ruff check services tests
node scripts/check_no_emoji.mjs
```

See `docs/ARCHITECTURE.md`, `docs/DATA_CONTRACT.md`, `docs/MACRO_BRIDGE.md`, `docs/LEGACY_AUDIT.md`, and `docs/ASSUMPTIONS.md` for full system details.

<a id="vietnamese-version"></a>

## Phien ban Tieng Viet

### Quan sat ban dau

Mot to mi xao gion o Thanh pho Ho Chi Minh ngay truoc co gia 55.000 dong, day tom muc. Bay gio cung to do gia len 70.000 dong, nhung tom muc voi di ro ret. Gia danh nghia tang 27 phan tram, nhung don gia thuc te tang manh hon vi khau phan bi cat giam cung luc.

Hien tuong nay xay ra pho bien tren ke sieu thi khi nha san xuat giu nguyen gia niem yet nhung am tham cat giam khoi luong, dung tich hoac so to. Chi so Gia Tieu dung (CPI) theo doi gia niem yet nen thuong bo sot kenh lam phat an nay. Shrinkflation Detective theo doi don gia thuc te (`$/oz`, `$/ml`, `$/count`), boc tach tac dong chi phi vi mo khoi hanh vi cat giam bao bi, va dua ra khuyen nghi Mua ngay hay Doi co hieu chinh do tin cay.

### Cau hoi Nghien cuu

- **H1 (PPI la chi bao som):** Chi phi dau vao tang (do bang `PPIACO`, `WPSFD49207`) dan truoc cac su kien shrinkflation tu 2 den 3 quy, do doanh nghiep uu tien giam khoi luong am tham hon la tang gia truc tiep.
- **H2 (Do nho gia la yeu to du bao):** Cac nganh hang nguoi mua nho ro gia tham chieu (do an vat, do uong, hang gia dung thiet yeu) co ty le shrinkflation cao hon cac nhom hang it nhay cam gia.

### Trang thai hien tai (Giai doan Chuan bi)

Kho ma nguon nay cung cap nen tang hoan chinh de ban clone, khoi chay bang Docker Compose, xem giao dien ban dau tren du lieu mau gia lap, va lap trinh dan cac module Spark va ML theo tung giai doan:

- **Da chay duoc va co kiem thu:** bo chuan hoa don vi (`unit_normalizer.py`), Kroger crawler kem luu raw gzip SHA-256 va Kafka producer, bo phat hien baseline dung `LAG`, cau noi du lieu vi mo point-in-time (`macro_bridge`), schema Postgres SCD Type 2, Cassandra CQL, dac ta Redis, FastAPI, va giao dien Next.js 3 man hinh.
- **Dang la typed stub (chua tra du lieu gia):** Spark Structured Streaming, MinHash+LSH, Count-Min Sketch, huan luyen LightGBM phan vi, hieu chinh CQR, TreeSHAP, va theo doi drift Evidently.
