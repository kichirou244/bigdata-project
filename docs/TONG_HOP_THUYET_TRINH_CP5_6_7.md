# TỔNG HỢP KIẾN THỨC & NỘI DUNG THUYẾT TRÌNH — ĐỒ ÁN 5, 6, 7

> Tài liệu này tổng hợp **kiến thức cốt lõi, yêu cầu đầu ra và kết quả thực tế** của `bigdata-project` (YouTube Trending Analytics) cho 3 checkpoint cuối: **CP5, CP6, CP7**.

---

## 1. ĐỒ ÁN 5 — Storage & Serving (Lưu trữ & Phục vụ truy vấn)

### A. Kiến thức & Yêu cầu cần nắm
- **Kiến trúc Medallion (3 tầng):**
  - **Bronze:** Lưu dữ liệu gốc bất biến, không sửa trực tiếp, có metadata/manifest (SHA-256) để truy vết.
  - **Silver:** Dữ liệu sạch có cấu trúc, lưu dạng **Parquet** (columnar + nén Snappy), có schema, null policy, loại bỏ trùng lặp (dedup), chọn partition key hợp lý.
  - **Gold:** Bảng tổng hợp phục vụ nghiệp vụ (KPI), có **grain** (mức độ chi tiết 1 dòng) rõ ràng và **data contract** (tên cột, đơn vị, công thức).
- **Serving & Benchmark:**
  - Có truy vấn nghiệp vụ chạy được trên dữ liệu Gold.
  - Benchmark công bằng giữa **CSV vs Parquet vs Partitioned Parquet** (đo ≥ 3 lần, lấy median, so sánh dung lượng, kiểm tra correctness).
  - Chứng minh **rerun idempotency** (chạy lại không sinh trùng output).

### B. Project đã làm gì & Số liệu để thuyết trình
- **Bronze:** Raw CSV `8.59 GB` (`6.094.047` records, `113` quốc gia, `2023-10` → `2026-10`) có `manifest.json` + SHA-256.
- **Silver** (`src/cp5_storage.py`): `6.074.658` rows, grain `video_id × country_code × trending_date`, partition theo `year_month` (`16` partitions), **0 duplicate keys**, **0 null keys**.
- **Gold** (`data/gold/youtube_trending/_contract.json`): 4 bảng KPI:
  - `daily_country` (`122.938` rows)
  - `daily_channel` (`5.713.713` rows)
  - `channel_monthly` (`966.427` rows)
  - `video_lifetime` (`1.592.208` rows)
- **Serving:** 3 truy vấn Spark SQL (`market_overview`, `top_channels`, `top_retention_videos`), độ trễ median `0.09–0.36s`.
- **Benchmark:** Parquet nhanh hơn CSV **3.59×** (median `0.238s` vs `0.854s`), Partitioned Parquet nhanh hơn **4.99×** (`0.171s`), tiết kiệm **58.28%** dung lượng.
- **Quality & Rerun:** `reports/cp5_quality.json` PASS toàn bộ (reconciliation khớp, views Silver = Gold); `reports/cp5_rerun.json` cho `all_equal = True`.

---

## 2. ĐỒ ÁN 6 — Kafka & Structured Streaming + Integration Testing

### A. Kiến thức & Yêu cầu cần nắm
- **Batch vs Streaming:**
  - *Batch:* Xử lý định kỳ, đơn giản, dễ tái lập (phù hợp báo cáo ngày/tháng).
  - *Streaming:* Xử lý gần thời gian thực theo micro-batch, cần **event source** (Kafka), **checkpoint** để phục hồi lỗi, và ghi rõ **giới hạn môi trường demo**.
- **Integration Testing (Kiểm thử tích hợp):**
  - Chứng minh pipeline chạy **end-to-end** từ nguồn → Producer → Streaming → Sink.
  - Đối chiếu số liệu giữa **Batch (CP5)** và **Streaming (CP6)**, kiểm tra null/duplicate/grain.

### B. Project đã làm gì & Số liệu để thuyết trình
- **Producer** (`src/cp6_kafka_producer.py`): Đọc Silver Parquet, phát lên topic `youtube-trending-silver` (hỗ trợ mode `file` mô phỏng Kafka để chạy ổn định trên máy local không cần Kafka server).
- **Structured Streaming** (`src/cp6_streaming.py`): Consume stream, kiểm tra schema/dedup, ghi ra **Streaming Silver** (Parquet append, 3 files / `2.66 MB`) và **Streaming Gold** (Parquet batch, 1 file / `0.14 MB`, `3.479` rows).
- **Integration Test** (`src/cp6_integration.py`):
  - Đối chiếu `batch_rows = stream_rows = 20.000` (giới hạn 20K records để tránh OOM với `4g` driver local).
  - `null_keys = 0`, `dup_keys = 0`, `grain_unique = true`, `passed = true`.

---

## 3. ĐỒ ÁN 7 — Final Defense (Bảo vệ cuối kỳ)

### A. Kiến thức & Yêu cầu cần nắm
- **Không có kiến thức mới**, là tổng hợp toàn bộ **CP1 → CP7** thành một hệ thống hoàn chỉnh.
- **Chuẩn bị 4 thứ:**
  1. **Slide 10 trang** (`docs/Checkpoint7_Report_YouTube_Trending.pptx`) + **Demo 3 phút**.
  2. **Repo sạch & Freeze:** Commit + tag `final-defense`, `README.md`, config mẫu, không secrets.
  3. **Bằng chứng đầy đủ:** Log, benchmark, explain plan, quality report, integration test.
  4. **Trả lời phản biện:**
     - *Kiến trúc & Scale:* Nếu dữ liệu tăng 100× thì bottleneck ở đâu? (Local `4g` driver → cần chuyển lên cluster YARN/K8s, tăng partitions, dùng Kafka thật thay `file` mode).
     - *Trade-off:* Vì sao chọn Parquet + partition `year_month`? (Giảm I/O nhờ columnar + partition pruning, nhanh hơn 3.59–4.99× CSV).
     - *Correctness:* Làm sao biết Gold đúng với Silver/Bronze? (Reconciliation, tổng views Silver = Gold, grain unique, rerun `all_equal = True`).
     - *Limitation:* Dataset thiếu `category_id`, `publish_date` chỉ có ngày (nên `publish_hour` tập trung ở `0`), và streaming demo giới hạn 20K records do chạy local.
