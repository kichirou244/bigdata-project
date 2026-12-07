# THIẾT KẾ ĐỒ ÁN 6 — KAFKA + STRUCTURED STREAMING

## 1. Mục tiêu
Xây dựng luồng dữ liệu thời gian thực (near real-time) cho YouTube Trending Analytics, kế thừa Silver/Gold từ Đồ án 5. Sử dụng kiến thức Buổi 13 (Kafka/Structured Streaming) + Buổi 14 (Integration & Testing).

## 2. Kiến trúc luồng

```
Silver Parquet (batch từ CP5)
      ↓ (batch read, chia thành micro-batch)
Kafka Topic: youtube-trending-silver
      ↓ (consume)
Spark Structured Streaming
      ↓ (transform: dedup, schema, aggregate)
Sink:
  - Console (log)
  - Parquet (streaming output)
  - Delta table (nếu có)
      ↓
Dashboard / Serving (kết nối với Gold CP5)
```

## 3. Thành phần chi tiết

### 3.1 Kafka Producer (`src/cp6_kafka_producer.py`)
- Đọc Silver Parquet từ `data/silver/youtube_trending/daily/`
- Chia thành micro-batch (mỗi batch = 1 tháng hoặc 1000 records)
- Gửi từng record lên Kafka topic `youtube-trending-silver`
- Mỗi record là JSON chứa: video_id, trending_date, country_code, views, likes, comment_count, views_per_hour, year_month, ...
- Có option `--mode` (batch/stream) và `--limit` (số record tối đa)

### 3.2 Structured Streaming Consumer (`src/cp6_streaming.py`)
- Đọc từ Kafka topic `youtube-trending-silver` (hoặc từ file stream để demo nếu không có Kafka server)
- Áp dụng schema Silver (giống CP5)
- Transform: dedup theo key `video_id × country_code × trending_date` trong mỗi micro-batch
- Aggregate: tính toán KPI theo `year_month × country_code` (total_views, unique_videos, engagement_rate)
- Ghi sink:
  - `data/streaming/silver/` (Parquet, append mode)
  - `data/streaming/gold/` (Parquet, complete mode)
  - Console (log theo batch)
- Có option `--mode` (kafka/file) và `--trigger` (thời gian micro-batch)

### 3.3 Integration Test (`reports/cp6_integration.json`)
- Chạy producer + consumer cùng lúc
- So sánh tổng views từ streaming vs batch (CP5 Silver)
- Kiểm tra số record khớp, không missing, không duplicate
- Kiểm tra latency micro-batch

### 3.4 Quality Gate (`reports/cp6_quality.json`)
- Grain unique: không có duplicate key trong streaming output
- Views khớp: tổng views streaming ≈ tổng views batch (CP5)
- Không null key: video_id, country_code, trending_date không null

## 4. Cách chạy (ưu tiên local, không cần Kafka server thật)

### Tùy chọn A: File Stream (không cần Kafka)
```powershell
.venv\Scripts\python.exe src\cp6_streaming.py --mode file --trigger 10 seconds
```
Đọc Silver Parquet như stream, ghi ra `data/streaming/`.

### Tùy chọn B: Kafka thật (nếu có server)
```powershell
.venv\Scripts\python.exe src\cp6_kafka_producer.py --mode stream --limit 5000
.venv\Scripts\python.exe src\cp6_streaming.py --mode kafka --trigger 10 seconds
```

## 5. File đầu ra
| File | Mô tả |
|------|-------|
| `src/cp6_kafka_producer.py` | Script producer Kafka |
| `src/cp6_streaming.py` | Script Structured Streaming consumer |
| `data/streaming/silver/` | Streaming Silver output (Parquet) |
| `data/streaming/gold/` | Streaming Gold output (Parquet) |
| `reports/cp6_integration.json` | Kết quả integration test |
| `reports/cp6_quality.json` | Quality gate streaming |
| `docs/Checkpoint6_Report_YouTube_Trending.pptx` | Slide 6 trang |

## 6. Giới hạn
- Nếu không có Kafka server thật, sử dụng file stream để mô phỏng
- Structured Streaming trên `local[*]` có giới hạn resource (4g driver)
- Streaming output được ghi ra `data/streaming/` (không commit lên git, tạo lại bằng pipeline)
