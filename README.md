# YouTube Trending Analytics — Checkpoint 5: Storage & Serving

## 📌 Overview
Checkpoint 5 extends the YouTube Trending Analytics pipeline with **Storage (Bronze → Silver → Gold Parquet)** and **Serving (Spark SQL queries + Benchmarking)** layers. The pipeline processes the Kaggle YouTube Trending Videos dataset (8.59 GB, 6.09M records, 113 countries) and produces quality-guaranteed analytical datasets.

## 🏗️ Pipeline Architecture

| Layer | Description | Key Properties |
|---|---|---|
| **Bronze** | Raw CSV data preserved immutably with manifest + SHA-256 | `data/raw/youtube_trending/ingest_date=*/run_*/manifest.json` — unchanged, serves as source of truth |
| **Silver** | Parquet deduped to grain `video_id × country_code × trending_date` | 6.074.658 rows, 113 countries, 16 monthly partitions (`year_month`), Snappy compression, 0 duplicate keys, 0 null keys |
| **Gold** | 4 KPI tables for analytics | - `daily_country`: 122.938 rows (trending_date × country_code)<br>- `daily_channel`: 5.713.713 rows (trending_date × country_code × channel_title)<br>- `channel_monthly`: 966.427 rows (year_month × country_code × channel_title)<br>- `video_lifetime`: 1.592.208 rows (video_id × country_code) |
| **Serving** | Spark SQL queries on Gold for dashboard/reporting | 3 queries: market_overview, top_channels, top_retention_videos; median latency 0.09–0.36s |
| **Benchmark** | CSV vs Parquet vs Partitioned Parquet performance | Parquet 3.59× faster than CSV, 58.28% storage saving; correctness verified across all formats |
| **Quality Gate** | Reconciliation + grain uniqueness + view consistency | input = accepted + rejected ✓; Silver views = Gold views ✓; all grains unique ✓; rerun deterministic ✓ |

## 📂 Directory Layout

```
bigdata-project/
├─ data/
│   ├─ raw/            ← Bronze: raw CSV + manifest (immutable)
│   ├─ silver/         ← Silver: Parquet deduped daily (year_month partition)
│   └─ gold/           ← Gold: 4 KPI Parquet tables
│       └─ _contract.json   ← Data contract + KPI definitions
├─ reports/            ← CP5 evidence & metrics
│   ├─ cp5_quality.json / .md   ← Quality report (PASS all checks)
│   ├─ cp5_benchmark.json / .csv← CSV vs Parquet benchmark
│   ├─ cp5_serving.json / .sql  ← Serving queries + results
│   ├─ cp5_rerun.json           ← Rerun idempotency (all_equal=True)
│   ├─ cp5_silver_metrics.json  ← Raw → Silver metrics
│   ├─ cp5_gold_metrics.json    ← Gold table metrics
│   └─ cp5_explain_*.txt        ← Spark query execution plans
├─ logs/               ← Pipeline run logs (cp5_storage.log)
├─ config/config.json  ← Spark configs (driver=4g, shuffle_partitions=8)
└─ src/
    ├─ pipeline.py     ← Shared: spark build, read_raw, transform, join
    ├─ cp5_storage.py  ← Full CP5 pipeline (silver/gold/quality/serving/benchmark/rerun)
    └─ ...
```

## ▶️ Running the Pipeline

From `E:\bigdata-project`:

```powershell
# Tắt temp ổ C (đã được sitecustomize.py cấu hình tự động)
# Chạy từ stage gold trở đi (sử dụng Silver đã có):
.venv\Scripts\python.exe src\cp5_storage.py --stage gold
.venv\Scripts\python.exe src\cp5_storage.py --stage quality
.venv\Scripts\python.exe src\cp5_storage.py --stage serving
.venv\Scripts\python.exe src\cp5_storage.py --stage benchmark
.venv\Scripts\python.exe src\cp5_storage.py --stage rerun

# Hoặc chạy full từ raw (đọc lại 8.59 GB CSV, ~5-8 phút):
.venv\Scripts\python.exe src\cp5_storage.py --stage all --source raw
```

**Config** (`config/config.json`):
- `spark_driver_memory`: `4g`
- `shuffle_partitions`: `8` (tối ưu cho local[*], 41.62% tốc độ cải thiện so với 64)

## 📊 Kết quả chính

| Metric | Value |
|---|---|
| **Silver rows** | 6.074.658 |
| **Silver duplicate keys** | 0 |
| **Gold daily_country rows** | 122.938 |
| **Gold channel grain unique** | True |
| **Reconciliation (input = accepted + rejected)** | True |
| **Silver views = Gold views** | True |
| **Benchmark median CSV** | 0.854 s |
| **Benchmark median Parquet** | 0.238 s |
| **Benchmark median Partitioned** | 0.171 s |
| **Speedup Parquet over CSV** | 3.59× |
| **Storage saving CSV→Parquet** | 58.28% |
| **Rerun all_equal** | True |

## ⚠️ Ghi nhận quan trọng

1. **Thiếu cột `category_id` trong dataset** — Header gốc chỉ chứa `title, channel_name, video_id, channel_id, ...`. Do đó bảng Gold thứ 3 là **`daily_channel`** (grain: `trending_date × country_code × channel_title`) thay vì `daily_country_category`. Đây là hạn chế của dữ liệu cung cấp, cần ghi nhận trong báo cáo bằng lời giải thích.

2. **Temp files** — Đã cấu hình `sitecustomize.py` để mọi temp Python/Spark ghi vào `E:\bigdata-project\.tmp` thay vì ổ C. Một số `NoSuchFileException` trong log là do Spark cleanup khi temp file đã bị xóa trước — **không ảnh hưởng kết quả**.

3. **Spark configs** — `local[*]`, `4g driver`, `shuffle.partitions=8`. Nâng cấp resource có thể giảm shuffle partitions xuống 4 hoặc tăng driver memory.

4. **Deterministic** — Rerun so sánh Gold vs Gold `_rerun` cho `all_equal: True` — pipeline có kiến định nghĩa tốt.

## 📄 Liên hệ / Thành viên nhóm
- **Nhóm 1**: Trương Đình Phúc, Phan Đình Bảo, Trần Thị Khánh Linh, Đoàn Ngọc Trân Châu
- **Môn**: Big Data — Đồ án 5: Storage & Serving
- **Thời gian**: Đồ án 5 sử dụng kiến thức Buổi 11 (NoSQL/Data Lake/Parquet/Medallion) + Buổi 12 (Storage & Serving)

---

## 🔄 CHECKPOINT 6 — Kafka & Structured Streaming

### Mục tiêu
Xây dựng **Streaming Pipeline** cho YouTube Trending Analytics, dựa trên kiến thức Buổi 13 (Kafka/Structured Streaming) + Buổi 14 (Integration & Testing), kế thừa Đồ án 5.

Luồng:
```
Silver Parquet (batch CP5)
    → Kafka topic (hoặc mô phỏng file stream)
    → Spark Structured Streaming (consume, transform, aggregate)
    → Sink: streaming Silver + batch Gold + Console
```

### Thành phần
| File | Mô tả |
|------|-------|
| `src/cp6_kafka_producer.py` | Gửi Silver records lên Kafka (mode file/kafka) |
| `src/cp6_streaming.py` | Consume, transform, ghi Silver (append) + Gold (batch) |
| `src/cp6_integration.py` | Integration test end-to-end |
| `reports/cp6_integration.json` | Integration result (PASSED) |
| `reports/cp6_quality.json` | Quality gate (null_keys=0, dup_keys=0, grain_unique=true) |
| `reports/cp6_streaming_result.json` | Streaming output stats |
| `docs/Checkpoint6_Report_YouTube_Trending.pptx` | Slide 6 trang |

### Kết quả chính
| Chỉ số | Giá trị |
|--------|---------|
| Mode | file (mô phỏng Kafka, không cần server thật) |
| Limit records | 20.000 (tránh OOM local 4g) |
| Batch rows | 20.000 |
| Stream rows | 20.000 |
| Null keys | 0 |
| Duplicate keys | 0 |
| Grain unique | true |
| Integration passed | true |
| Silver output | 3 files, 2.66 MB |
| Gold output | 1 file, 0.14 MB |

### Lệnh chạy
```powershell
.venv\Scripts\python.exe src\cp6_kafka_producer.py --mode file --limit 20000
.venv\Scripts\python.exe src\cp6_streaming.py --mode file --trigger "5 seconds" --limit-records 20000
.venv\Scripts\python.exe src\cp6_integration.py
```

### Ghi chú
- Nếu có Kafka server thật, chuyển sang `--mode kafka`
- Chỉ stream 20.000 records để tránh OutOfMemoryError trên local (4g driver)
- Streaming output ghi ra `data/streaming/` (không commit, tạo lại bằng pipeline)

---

## 📄 Liên hệ / Thành viên nhóm
- **Nhóm 1**: Trương Đình Phúc, Phan Đình Bảo, Trần Thị Khánh Linh, Đoàn Ngọc Trân Châu
- **Môn**: Big Data
- **Đồ án 5**: Storage & Serving (Buổi 11 + 12)
- **Đồ án 6**: Kafka & Structured Streaming (Buổi 13 + 14)


---

## 🚀 Checkpoint 6: Kafka & Structured Streaming + Integration Testing

Checkpoint 6 extends the pipeline with **Streaming** (`src/cp6_kafka_producer.py`, `src/cp6_streaming.py`) and **Integration Testing** (`src/cp6_integration.py`):

- **Producer (`cp6_kafka_producer.py`):** Reads Silver Parquet and emits records to Kafka topic `youtube-trending-silver` (or simulated JSON file stream in `file` mode).
- **Structured Streaming (`cp6_streaming.py`):** Consumes the stream, applies schema/dedup/quality checks, and writes Streaming Silver (Parquet append) and Streaming Gold (Parquet batch).
- **Integration Test (`cp6_integration.py`):** Verifies end-to-end producer → streaming → sink against CP5 batch (`batch_rows = stream_rows = 20,000`, `null_keys = 0`, `dup_keys = 0`, `grain_unique = true`, `passed = true`).

```powershell
# Run CP6 integration test (file mode, 20,000 records):
.venv\Scripts\python.exe src\cp6_integration.py
```

- **Reports:** `reports/cp6_integration.json`, `reports/cp6_quality.json`, `reports/cp6_streaming_result.json`, `reports/cp6_producer_result.json`
- **Slide:** `docs/Checkpoint6_Report_YouTube_Trending.pptx`
- **Handover:** `EO_CP6_TONG_QUAN.md`

---

## 🎓 Checkpoint 7: Final Defense

- **Slide:** `docs/Checkpoint7_Report_YouTube_Trending.pptx` (10-slide final defense deck)
- **Handover:** `EO_CP7_TONG_QUAN.md` (full summary CP1–CP7, defense Q&A, limitations)
- **Git tag:** `final-defense`
