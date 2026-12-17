# TỔNG QUAN ĐỒ ÁN 6 — KAFKA & STRUCTURED STREAMING (CHECKPOINT 6)

> File này dùng để handover: đồ án 6 làm gì, đã làm gì, file nào cần biết, kết quả ý nghĩa gì.
> Kế thừa từ Đồ án 5 (Silver/Gold/Serving đã có sẵn).

---

## 1. ĐỒ ÁN 6 LÀM CÁI GÌ? (Mục tiêu)

Đồ án 6 xây dựng **Streaming Pipeline** cho YouTube Trending Analytics, dựa trên kiến thức Buổi 13 (Kafka/Structured Streaming) + Buổi 14 (Integration & Testing), kế thừa Đồ án 5.

Luồng dữ liệu streaming:

```
Silver Parquet (batch CP5)
    ↓ (gửi lên Kafka / mô phỏng file stream)
Kafka Topic: youtube-trending-silver
    ↓ (consume)
Spark Structured Streaming
    ↓ (transform: dedup, schema, aggregate)
Sink:
  - Streaming Silver (Parquet append)
  - Streaming Gold (Parquet batch từ streaming Silver)
  - Console (log mỗi micro-batch)
```

**Yêu cầu cốt lõi:**
- Kafka Producer: gửi Silver records lên Kafka topic (hoặc mô phỏng bằng file JSON)
- Structured Streaming: consume từ Kafka/file stream, transform (dedup, làm sạch), ghi sink
- Integration Test: kiểm tra producer ↔ consumer ↔ sink, so sánh với Đồ án 5
- Quality Gate: grain unique, không null key, pipeline chạy được
- Slide thuyết trình: 6 trang chuẩn template GV

---

## 2. MÃ ĐÃ LÀM GÌ? (Tổng kết công việc)

| Bước | Nội dung | Trạng thái |
|------|----------|------------|
| Thiết kế | `EO_CP6_DESIGN.md` — kiến trúc streaming | ✅ Hoàn tất |
| Kafka Producer | `src/cp6_kafka_producer.py` — gửi Silver lên Kafka (mode file/kafka) | ✅ Hoàn tất |
| Structured Streaming | `src/cp6_streaming.py` — consume, transform, ghi Silver + Gold | ✅ Hoàn tất |
| Integration Test | `src/cp6_integration.py` — producer → streaming → so sánh CP5 | ✅ Hoàn tất (PASSED) |
| Quality | `reports/cp6_quality.json` — null_keys=0, dup_keys=0, grain_unique=true | ✅ Hoàn tất |
| Integration | `reports/cp6_integration.json` — batch_rows=stream_rows=20000 | ✅ Hoàn tất |
| README | Cập nhật thêm CP6 | ✅ Hoàn tất (trong `README.md`) |
| Slide | 6-slide deck CP6 | ✅ Hoàn tất (`docs/Checkpoint6_Report_YouTube_Trending.pptx`) |

---

## 3. FILE CẦN BIẾT + NỘI DUNG TRONG ĐÓ

| File | Đường dẫn | Nội dung chính | Dùng để làm gì |
|------|-----------|----------------|----------------|
| Kafka Producer | `src/cp6_kafka_producer.py` | Đọc Silver Parquet, gửi lên Kafka (hoặc file JSON mock) | Chạy producer, hiểu cách gửi stream |
| Streaming | `src/cp6_streaming.py` | Consume Kafka/file, transform, ghi Silver+Gold, tính Gold batch | Chạy streaming, hiểu Structured Streaming |
| Integration Test | `src/cp6_integration.py` | Chạy producer + streaming, so sánh với batch CP5 | Kiểm tra pipeline end-to-end |
| Integration Result | `reports/cp6_integration.json` | batch_rows=20000, stream_rows=20000, passed=true | Bằng chứng integration |
| Quality | `reports/cp6_quality.json` | null_keys=0, dup_keys=0, grain_unique=true, passed=true | Rà soát chất lượng streaming |
| Streaming Result | `reports/cp6_streaming_result.json` | silver_output, gold_output, status | Thông số streaming output |
| Design | `EO_CP6_DESIGN.md` | Kiến trúc luồng streaming | Tài liệu kỹ thuật |

---

## 4. KẾT QUẢ CÓ Ý NGHỈ GÌ ĐỂ THUYẾT TRÌNH

| Chỉ số | Giá trị | Ý nghĩa khi thuyết trình |
|--------|---------|--------------------------|
| Streaming mode | file (mô phỏng Kafka) | Chạy được mà không cần Kafka server thật |
| Limit records | 20.000 | Giới hạn để tránh OOM trên local (4g driver) |
| Batch rows | 20.000 | Số records batch CP5 dùng để so sánh |
| Stream rows | 20.000 | Số records streaming consume được |
| Null keys | 0 | Không mất dữ liệu quan trọng |
| Duplicate keys | 0 | Mỗi video/nước/ngày chỉ 1 dòng — không double-count |
| Grain unique | true | Pipeline streaming duy trì tính nhất quán grain |
| Integration passed | true | Pipeline end-to-end chạy được từ producer → streaming → sink |
| Gold rows | 3.479 | Số nhóm KPI (date × country) từ streaming |
| Silver output | 3 files, 2.66 MB | Kích thước streaming Silver |
| Gold output | 1 file, 0.14 MB | Kích thước streaming Gold |

**Lời khuyên thuyết trình:** Nhấn mạnh vào (1) Structured Streaming chạy được trên local với mô phỏng Kafka, (2) Deduplication trong streaming tránh double-count, (3) Pipeline end-to-end integration passed.

---

## 5. GHỈ NHẬN QUAN TRỌNG

1. **Không có Kafka server thật** → Sử dụng mode `file` (đọc Silver Parquet như stream) để demo. Nếu có Kafka server thật, chuyển sang `--mode kafka`.
2. **Giới hạn records** → Chỉ stream 20.000 records để tránh OutOfMemoryError trên local (4g driver). Để chạy toàn bộ dataset cần cluster Spark lớn hơn.
3. **Streaming output** → Ghi ra `data/streaming/` (không commit lên git, tạo lại bằng pipeline).
4. **Kế thừa CP5** → Sử dụng cùng schema Silver, cùng grain `video_id × country_code × trending_date`.

---

## 6. LỆNH CHẠY LẠI (từ `E:\bigdata-project`)

```powershell
# Chạy producer (tạo mock Kafka)
.venv\Scripts\python.exe src\cp6_kafka_producer.py --mode file --limit 20000

# Chạy streaming (consume + ghi Silver + Gold)
.venv\Scripts\python.exe src\cp6_streaming.py --mode file --trigger "5 seconds" --limit-records 20000

# Chạy integration test (producer + streaming + so sánh CP5)
.venv\Scripts\python.exe src\cp6_integration.py
```
