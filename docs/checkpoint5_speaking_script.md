# KỊCH BẢN THUYẾT TRÌNH — ĐỒ ÁN 5 (CHECKPOINT 5: STORAGE & SERVING)

> Thời lượng dự kiến: ~5 phút (khoảng 45–50 giây / slide).

---

## Slide 1: Kiến trúc lưu trữ
- Chào thầy/cô và các bạn, hôm nay nhóm em trình bày **Checkpoint 5: Storage & Serving** cho đề tài **YouTube Trending Analytics**.
- Về kiến trúc tổng thể, nhóm tổ chức dữ liệu theo mô hình 3 tầng **Bronze → Silver → Gold → Serving**:
  - **Bronze:** giữ nguyên dữ liệu CSV gốc kèm manifest và SHA-256.
  - **Silver:** làm sạch, loại trùng lặp và lưu dạng Parquet nén Snappy.
  - **Gold:** tổng hợp thành 4 bảng KPI phục vụ phân tích.
  - **Serving:** truy vấn trực tiếp bằng Spark SQL.
- Toàn bộ pipeline chạy trên **Spark 3.5.1** (`local[*]`), Python 3.12, định dạng **Parquet + Snappy**.

---

## Slide 2: Silver & Gold
- Nguồn dữ liệu đầu vào là file CSV gốc **8,59 GB**, gồm **6,09 triệu bản ghi** từ **113 quốc gia**.
- Ở tầng **Silver**:
  - Nhóm áp dụng quy tắc lọc `views >= 0`, không cho phép null ở `video_id`, `trending_date`, `country_code`, và dedup theo khóa `video_id × country_code × trending_date`.
  - Kết quả thu được **6.074.658 dòng**, chia thành **37 file Parquet** theo partition `year_month`, dung lượng khoảng **662 MB**.
- Ở tầng **Gold**:
  - Nhóm xây dựng 4 bảng KPI, tiêu biểu là `daily_channel` theo grain `date × country × channel_title` với các chỉ số như `total_views`, `unique_videos`, `engagement_rate`, `views_per_hour`, `retention_days`.
  - *Lưu ý:* do dataset gốc thiếu `category_id`, nhóm dùng `daily_channel` để thay thế cho phân tích theo nhóm kênh.

---

## Slide 3: Serving Query
- Tầng **Serving** hướng tới người dùng là analyst và dashboard, trả lời các câu hỏi nghiệp vụ như: top quốc gia nhiều lượt xem, kênh có tương tác cao nhất, và video trụ hạng lâu nhất.
- Trên slide là câu truy vấn Spark SQL mẫu trên bảng `daily_country` cho tháng `2026-10`, lọc ra top 10 quốc gia theo `total_views`.
- Kết quả của 3 truy vấn serving đều đã được xuất ra file CSV trong thư mục `reports/` (`cp5_serving_market_overview.csv`, `cp5_serving_top_channels.csv`, `cp5_serving_top_retention_videos.csv`), với độ trễ trung vị từ **0,09 đến 0,36 giây**.

---

## Slide 4: Benchmark
- Để chứng minh hiệu quả lưu trữ, nhóm benchmark so sánh 3 định dạng trên cùng tập dữ liệu: **CSV**, **Parquet**, và **Partitioned Parquet**.
- Điều kiện đo: chạy trên `local[*]`, `4g` driver, `shuffle_partitions = 8`, có 1 lần warm-up và đo **3 lần** mỗi định dạng theo thứ tự luân phiên.
- Kết quả median:
  - **CSV:** `0,8544 giây` (~512 MB).
  - **Parquet:** `0,2383 giây` (~213 MB) — nhanh hơn **3,59 lần** so với CSV.
  - **Partitioned Parquet:** `0,1712 giây` (~133 MB) — nhanh hơn **4,99 lần** so với CSV nhờ **partition pruning** trên `year_month`, đồng thời tiết kiệm **58,28%** dung lượng.
- Về correctness, kết quả truy vấn trên cả 3 định dạng đều khớp nhau hoàn toàn (`True`).

---

## Slide 5: Correctness & Rerun
- Để đảm bảo độ tin cậy dữ liệu, nhóm kiểm tra 2 phần: **Quality Gate** và **Rerun**.
- Về **Quality Gate**:
  - Đối soát số dòng: `6.094.047` input = `6.074.658` accepted + `19.389` rejected → **PASS**.
  - Không có duplicate key ở Silver (`0`), grain ở Silver và Gold đều unique (`True`), và tổng views từ Silver sang Gold khớp hoàn toàn.
- Về **Rerun**:
  - Nhóm chạy lại tầng Gold 2 lần độc lập và so sánh từng bảng (`daily_country`, `daily_channel`, `channel_monthly`, `video_lifetime`).
  - Kết quả `diff = 0`, `all_equal = True` → chứng minh pipeline chạy ổn định và định kiến (deterministic).

---

## Slide 6: Kết luận & Bước tiếp
- Tóm lại, nhóm quyết định giữ nguyên kiến trúc **Bronze → Silver → Gold → Serving** của CP5 vì đã vượt qua toàn bộ quality gate, rerun định kiến, và Parquet giúp tăng tốc 3,59× cũng như giảm 58% dung lượng so với CSV.
- Rủi ro thiếu `category_id` đã được ghi nhận rõ trong báo cáo.
- Bước tiếp theo, nhóm sẽ chuyển sang **Đồ án 6** để tích hợp Kafka và Spark Structured Streaming kế thừa trực tiếp từ tầng Silver của CP5.
- Phần trình bày của nhóm đến đây là hết, cảm ơn thầy/cô và các bạn đã lắng nghe.
