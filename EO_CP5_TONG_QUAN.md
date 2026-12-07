# TỔNG QUAN ĐỒ ÁN 5 — STORAGE & SERVING (CHECKPOINT 5)

> File này dùng để handover: đồ án 5 làm gì, đã làm gì, file nào cần biết, kết quả ý nghĩa gì.
> Áp dụng cùng cấu trúc cho Đồ án 6 và 7.

---

## 1. ĐỒ ÁN 5 LÀM CÁI GÌ? (Mục tiêu)

Đồ án 5 xây dựng **Storage & Serving** cho pipeline YouTube Trending Analytics, dựa trên kiến thức Buổi 11 (NoSQL/Data Lake/Parquet/Medallion) + Buổi 12 (Storage & Serving).

Luồng dữ liệu 3 tầng:

```
Bronze (raw CSV + manifest, bất biến)
    ↓ dedup + schema
Silver (Parquet, grain video_id × country_code × trending_date)
    ↓ aggregate KPI
Gold (4 bảng KPI: daily_country, daily_channel, channel_monthly, video_lifetime)
    ↓ Spark SQL
Serving (query dashboard, benchmark CSV vs Parquet)
```

**Yêu cầu cốt lõi:**
- Bronze: raw bất biến, có manifest + SHA-256
- Silver: dedup theo key, Parquet + Snappy, partitioned `year_month`
- Gold: 4 bảng KPI, grain unique, công thức rõ ràng
- Serving: ít nhất 2 truy vấn Spark SQL có kết quả thực
- Benchmark: CSV vs Parquet, >= 3 lần đo, báo cáo median + dung lượng
- Quality gate: reconciliation, grain unique, views Silver = Gold
- Rerun: chạy 2 lần cho ra kết quả giống hệt (định kiến)

---

## 2. MÃ ĐÃ LÀM GÌ? (Tổng kết công việc)

| Bước | Nội dung | Trạng thái |
|------|----------|------------|
| Bronze | Raw CSV 8.59 GB đã có sẵn (`data/raw/.../manifest.json`) | ✅ Có sẵn |
| Silver | `src/cp5_storage.py` — build Silver từ raw/processed, dedup key, Parquet partitioned | ✅ Hoàn tất |
| Gold | 4 bảng KPI từ Silver, viết `_contract.json` | ✅ Hoàn tất |
| Serving | 3 truy vấn Spark SQL (market_overview, top_channels, top_retention_videos) | ✅ Hoàn tất |
| Benchmark | CSV vs Parquet vs Partitioned Parquet, 3 lần đo, correctness | ✅ Hoàn tất |
| Quality | reconciliation, null/duplicate key, views Silver=Gold | ✅ Tất cả PASS |
| Rerun | Gold gốc vs Gold `_rerun` → `all_equal = True` | ✅ Hoàn tất |
| README | Cập nhật toàn bộ CP5 (architecture, config, kết quả, ghi nhận) | ✅ Hoàn tất |
| Slide | 6-slide deck `docs/Checkpoint5_Report_YouTube_Trending.pptx` | ✅ Hoàn tất |

---

## 3. FILE CẦN BIẾT + NỘI DUNG TRONG ĐÓ

| File | Đường dẫn | Nội dung chính | Dùng để làm gì |
|------|-----------|----------------|----------------|
| Pipeline CP5 | `src/cp5_storage.py` | Toàn bộ logic silver/gold/quality/serving/benchmark/rerun | Chạy lại pipeline, hiểu code |
| Config | `config/config.json` | Spark: `4g` driver, `shuffle_partitions=8`, local[*] | Tùy chỉnh tài nguyên Spark |
| Silver metrics | `reports/cp5_silver_metrics.json` | 6.074.658 rows, 113 quốc gia, 37 file, 2023-10→2026-10 | Báo cáo độ lớn Silver |
| Gold metrics | `reports/cp5_gold_metrics.json` | Dung lượng/row từng bảng Gold | Báo cáo Gold table sizes |
| Quality | `reports/cp5_quality.json` + `.md` | Tất cả PASS: reconciliation, grain unique, views khớp | Rà soát chất lượng dữ liệu |
| Serving | `reports/cp5_serving.json` + `.sql` + `cp5_serving_*.csv` | 3 truy vấn + kết quả thực, median 0.09–0.36s | Trình diễn truy vấn dashboard |
| Benchmark | `reports/cp5_benchmark.json` + `.csv` | Parquet 3.59× nhanh hơn CSV, lưu 58.28%, correctness True | So sánh định dạng lưu trữ |
| Rerun | `reports/cp5_rerun.json` | `all_equal = True` | Chứng minh pipeline định kiến |
| Data contract | `data/gold/youtube_trending/_contract.json` | Định nghĩa 3 tầng, grain, KPI công thức | Tài liệu kỹ thuật cho đồ án 6/7 |
| Log | `logs/cp5_storage.log` | Log chi tiết mỗi lần chạy | Debug, audit |

---

## 4. KẾT QUẢ CÓ Ý NGHỈ GÌ ĐỂ THUYẾT TRÌNH

| Chỉ số | Giá trị | Ý nghĩa khi thuyết trình |
|--------|---------|--------------------------|
| Silver rows | 6.074.658 | Dữ liệu đã được làm sạch, dedup, sẵn sàng phân tích |
| Duplicate keys | 0 | Mỗi video/nước/ngày chỉ còn 1 dòng — không double-count |
| Null khóa | 0 | Không mất dữ liệu quan trọng (video_id, date, country, views) |
| Reconciliation | input = accepted + rejected | Tổng số dòng khớp, không mất mát khi chuyển Bronze→Silver |
| Gold grain unique | Tất cả PASS | Mỗi bảng Gold có khóa duy nhất, không trùng lặp |
| Views Silver = Gold | Khác nhau = 0 | Tổng views bảo toàn từ Silver sang Gold — tính nhất quán |
| Benchmark median CSV | 0.854s | Thời gian truy vấn trên file CSV |
| Benchmark median Parquet | 0.238s | Parquet nhanh hơn 3.59× so với CSV |
| Benchmark median Partitioned | 0.171s | Partitioned Parquet nhanh nhất (4.99× vs CSV) |
| Storage saving | 58.28% | Parquet tiết kiệm hơn nửa dung lượng so với CSV |
| Correctness | CSV = Parquet = Partitioned | Kết quả truy vấn giống nhau trên cả 3 định dạng |
| Rerun | all_equal = True | Pipeline chạy lại cho kết quả giống hệt — định kiến, tin cậy |

**Lời khuyên thuyết trình:** Nhấn mạnh vào (1) deduplication tránh double-count views (điểm mấu chốt của YouTube data), (2) Parquet nhanh hơn và gọn hơn CSV, (3) pipeline định kiến (rerun cho kết quả giống nhau).

---

## 5. GHỈ NHẬN QUAN TRỌNG (Dùng trong report/slide)

1. **Thiếu cột `category_id` trong dataset** → Bảng Gold thứ 3 là `daily_channel` (grain: `trending_date × country_code × channel_title`) thay vì `daily_country_category`. Đây là hạn chế của dữ liệu, cần nêu rõ.
2. **Temp files** — Đã cấu hình `sitecustomize.py` để mọi temp Python/Spark ghi vào `E:\bigdata-project\.tmp` thay vì ổ C. Một số `NoSuchFileException` trong log là do Spark cleanup, **không ảnh hưởng kết quả**.
3. **Spark configs** — `local[*]`, `4g` driver, `shuffle_partitions=8`. Có thể điều chỉnh tùy máy.

---

## 6. ÁP DỤNG TƯƠNG TƯỢNG CHO ĐỒ ÁN 6 VÀ 7

| Thành phần | Đồ án 5 (làm xong) | Đồ án 6 (Kafka + Streaming) | Đồ án 7 (Final Defense) |
|------------|-------------------|----------------------------|------------------------|
| Mục tiêu | Storage & Serving (batch) | Real-time ingestion & streaming processing | Tổng hợp, bảo vệ đồ án |
| Kiến thức | Buổi 11 + 12 | Buổi 13 + 14 (Kafka, Structured Streaming) | Buổi 15 (cumulative) |
| File tổng quan | `EO_CP5_TONG_QUAN.md` | Tương tự: `EO_CP6_TONG_QUAN.md` | `EO_CP7_TONG_QUAN.md` |
| Code chính | `src/cp5_storage.py` | `src/cp6_streaming.py` | `src/cp7_defense.py` |
| Evidence | `reports/cp5_*.json/.md/.csv` | `reports/cp6_*.json/.md/.csv` | `reports/cp7_*.json/.md/.csv` |
| Slide | `docs/Checkpoint5_Report_YouTube_Trending.pptx` | `docs/Checkpoint6_Report_YouTube_Trending.pptx` | `docs/Final_Defense_YouTube_Trending.pptx` |
| README | Cập nhật CP5 | Cập nhật thêm CP6 | Cập nhật toàn bộ đồ án |

**Quy tắc chung:** Mỗi đồ án phải có (1) file tổng quan handover, (2) code chạy được, (3) reports/evidence đầy đủ, (4) slide thuyết trình, (5) README cập nhật.

---

## 6. LỆNH CHẠY LẠI (từ `E:\bigdata-project`)

```powershell
# Temp đã được ép sang ổ E qua sitecustomize.py
.venv\Scripts\python.exe src\cp5_storage.py --stage gold
.venv\Scripts\python.exe src\cp5_storage.py --stage quality
.venv\Scripts\python.exe src\cp5_storage.py --stage serving
.venv\Scripts\python.exe src\cp5_storage.py --stage benchmark
.venv\Scripts\python.exe src\cp5_storage.py --stage rerun

# Hoặc chạy full từ raw (~5-8 phút):
.venv\Scripts\python.exe src\cp5_storage.py --stage all --source raw
```
