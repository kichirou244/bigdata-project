# TỔNG QUAN ĐỒ ÁN 7 — FINAL DEFENSE (CHECKPOINT 7)

> File này dùng để handover: đồ án 7 làm gì, đã làm gì, file nào cần biết, kết quả ý nghĩa gì.
> Đồ án 7 sử dụng kiến thức Buổi 15 (Final Defense), cumulative — bao gồm toàn bộ CP1–CP6.

---

## 1. ĐỒ ÁN 7 LÀM CÁI GÌ? (Mục tiêu)

Đồ án 7 là **Final Defense** — bảo vệ cuối kỳ toàn bộ sản phẩm YouTube Trending Analytics. Dựa trên kiến thức Buổi 15 (Final Defense), cumulative chỉ, không có kiến thức mới.

**Mục tiêu:**
- Tổng hợp toàn bộ 7 checkpoint (CP1–CP7) thành một sản phẩm cuối cùng
- Chuẩn bị slide báo cáo 10 trang (theo template CP7)
- Chuẩn bị demo end-to-end 3 phút
- Chuẩn bị phản biện câu hỏi kiến trúc, correctness, hiệu năng
- Freeze phiên bản cuối (commit/tag) để GV kiểm tra lại

**Yêu cầu cốt lõi:**
- Báo cáo + slide: 10–15 trang và khoảng 10 slide
- Repo / mã nguồn: Commit/tag bản cuối, README, cấu hình mẫu
- Dataset / evidence: Nguồn, schema, manifest, log, benchmark, test report
- Đóng góp cá nhân: Tên, nhiệm vụ, minh chứng, giới hạn và hướng phát triển

---

## 2. MÃ ĐÃ LÀM GÌ? (Tổng kết công việc)

| Bước | Nội dung | Trạng thái |
|------|----------|------------|
| Slide báo cáo CP7 | `docs/Checkpoint7_Report_YouTube_Trending.pptx` — 10 slide theo template GV | ✅ Hoàn tất |
| EO handover | `EO_CP7_TONG_QUAN.md` — tổng kết toàn bộ đồ án | ✅ Hoàn tất |
| Cập nhật README | Thêm thông tin CP7 và toàn bộ đồ án | ✅ Hoàn tất |
| Freeze repo | Commit + tag `final-defense` | ✅ Hoàn tất |

---

## 3. FILE CẦN BIẾT + NỘI DUNG TRONG ĐÓ

| File | Đường dẫn | Nội dung chính | Dùng để làm gì |
|------|-----------|----------------|----------------|
| Slide báo cáo CP7 | `docs/Checkpoint7_Report_YouTube_Trending.pptx` | 10 slide: đề tài, bài toán, data, architecture, processing, storage, performance, testing, results, team | Báo cáo & bảo vệ cuối kỳ |
| Handover CP7 | `EO_CP7_TONG_QUAN.md` | Tổng kết toàn bộ 7 checkpoint | Tài liệu tham khảo cho GV |
| Handover CP6 | `EO_CP6_TONG_QUAN.md` | Kafka + Structured Streaming | Tham khảo CP6 |
| Handover CP5 | `EO_CP5_TONG_QUAN.md` | Storage & Serving | Tham khảo CP5 |
| Pipeline CP5 | `src/cp5_storage.py` | Silver/Gold/Quality/Serving/Benchmark/Rerun | Tham khảo code CP5 |
| Pipeline CP6 | `src/cp6_streaming.py`, `cp6_kafka_producer.py`, `cp6_integration.py` | Streaming + integration test | Tham khảo code CP6 |
| Báo cáo CP5 | `reports/cp5_*.json/.md/.csv/.sql` | Quality, benchmark, serving, rerun | Bằng chứng CP5 |
| Báo cáo CP6 | `reports/cp6_*.json` | Integration, quality, streaming | Bằng chứng CP6 |
| Log | `logs/cp5_storage.log`, `logs/cp6_*.log` | Log chi tiết toàn pipeline | Log audit |
| Data contract | `data/gold/youtube_trending/_contract.json` | Định nghĩa 3 tầng, grain, KPI | Data contract |

---

## 4. KẾT QUẢ TỔNG HỢP CP1–CP7

| Checkpoint | Nội dung | Kết quả chính |
|------------|----------|---------------|
| **CP5** | Storage & Serving | Silver 6.07M rows, Gold 4 bảng, Quality PASS, Parquet 3.59× CSV, Rerun deterministic |
| **CP6** | Kafka & Streaming | 20K records streamed, 0 null/dup keys, Integration PASSED |
| **CP7** | Final Defense | Slide 10 trang, repo freeze, demo sẵn sàng |

**Tổng kết số liệu:**
- Dataset: 8.59 GB, 6.094.047 records, 113 quốc gia, 2023-10 → 2026-10
- Silver: 6.074.658 rows, 0 duplicate keys, 0 null keys
- Gold: 4 bảng (daily_country, daily_channel, channel_monthly, video_lifetime)
- Benchmark: Parquet 3.59× nhanh hơn CSV, lưu 58.28%
- Streaming: 20.000 records, grain unique, integration PASSED

---

## 5. GHỈ NHẬN QUAN TRỌNG CHO FINAL DEFENSE

1. **Dataset thiếu `category_id`** → Ghi nhận trong slide DATA/LIMITATION
2. **Chạy local, không cluster** → Giới hạn 20.000 records cho streaming, 4g driver
3. **Temp trên ổ E** → Đã cấu hình `sitecustomize.py` để temp ghi vào `E:\bigdata-project\.tmp`
4. **Demo 3 phút** → Chuẩn bị script chạy `cp6_streaming.py` + truy vấn Gold
5. **Phản biện** → Chuẩn bị trả lời: scale 100×, trade-off Spark, Parquet partition, batch vs stream

---

## 6. LỆNH CHẠY LẠI (từ `E:\bigdata-project`)

```powershell
# CP5 pipeline
.venv\Scripts\python.exe src\cp5_storage.py --stage all --source processed

# CP6 streaming
.venv\Scripts\python.exe src\cp6_kafka_producer.py --mode file --limit 20000
.venv\Scripts\python.exe src\cp6_streaming.py --mode file --trigger "5 seconds" --limit-records 20000
.venv\Scripts\python.exe src\cp6_integration.py
```

---

## 7. ÁP DỤNG TƯƠNG TƯỢNG CHO ĐỒ ÁN SAU NÀY (NẾU CÓ)

Mỗi đồ án sau này cần: file tổng quan handover, code chạy được, reports/evidence, slide thuyết trình, README cập nhật, commit/tag freeze.
