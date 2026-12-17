# KỊCH BẢN THUYẾT TRÌNH — ĐỒ ÁN 6 (CHECKPOINT 6: INTEGRATION & TESTING)

> Thời lượng dự kiến: ~5 phút (khoảng 45–50 giây / slide).

---

## Slide 1: Kiến trúc triển khai thực tế
- Chào thầy/cô và các bạn, hôm nay nhóm em trình bày **Checkpoint 6: Tích hợp & Kiểm thử hệ thống** cho đề tài **YouTube Trending Analytics**.
- Về kiến trúc end-to-end, CP6 kế thừa trực tiếp tầng **Silver Parquet** từ CP5 làm nguồn đầu vào:
  - **Ingest:** đọc dữ liệu Silver qua `FileStreamSource` (chế độ `file` mô phỏng Kafka để chạy ổn định trên môi trường local không cần Kafka server).
  - **Process & Storage:** dùng **Spark Structured Streaming** để dedup, làm sạch, ghi ra **Streaming Silver** (Parquet append) và tổng hợp thành **Streaming Gold** theo grain `date × country`.
  - **Serving:** dùng Spark SQL truy vấn trên các bảng Gold phục vụ analyst và dashboard.
- Do giới hạn tài nguyên máy local (`4g` driver), nhóm giới hạn luồng demo ở mức **20.000 records** để tránh OOM.

---

## Slide 2: Demo End-to-End
- Để chạy toàn bộ luồng streaming end-to-end, nhóm sử dụng lệnh:
  `python src\cp6_streaming.py --mode file --trigger "5 seconds" --limit-records 20000`
- Đầu vào là **20.000 bản ghi** từ snapshot `run_20261020T143013Z`.
- Sau khi xử lý qua Structured Streaming:
  - Tầng **Streaming Silver** ghi ra **3 file Parquet** (tổng dung lượng **2,66 MB**) với đầy đủ **20.000 dòng** đã dedup.
  - Tầng **Streaming Gold** tổng hợp thành **3.479 nhóm** (`date × country`) với các KPI: `total_views`, `unique_videos`, `engagement_rate`.
- Toàn bộ kết quả và log được lưu tại `reports/cp6_integration.json`, `reports/cp6_quality.json`, `reports/cp6_streaming_result.json` và `logs/cp6_streaming.log`.

---

## Slide 3: Kết quả kiểm thử
- Nhóm thực hiện kiểm thử tích hợp thông qua script `src/cp6_integration.py` và đối chiếu với các tiêu chí chất lượng:
  - **T02 — Grain unique:** kỳ vọng 0 bản ghi trùng lặp, thực tế **0** → **PASS**.
  - **T04 — No null keys:** kỳ vọng 0 khóa bị null, thực tế **0** → **PASS**.
  - **T06 — Integration end-to-end:** kiểm tra toàn bộ luồng từ producer → streaming → sink và đối chiếu số dòng với batch CP5 (`20.000 = 20.000`), kết quả **True** → **PASS**.
- Tất cả bằng chứng kiểm thử đều được lưu tự động trong `reports/cp6_integration.json` và `reports/cp6_quality.json`.

---

## Slide 4: Benchmark & Monitoring
- Về hiệu năng và giám sát, nhóm đo trên cùng môi trường `local[*]`, `4g` driver, Spark 3.5.1 với trigger **5 giây**:
  - Thời gian chạy thực tế khoảng **2 phút** (2 micro-batch).
  - Đầu ra ghi vào `data/streaming/silver/` (3 file, **2,66 MB**) và `data/streaming/gold/` (1 file, **0,14 MB**).
  - Quá trình chạy hoàn tất (`completed`), **không phát sinh lỗi** (`Error: none`).
- Thông số chi tiết được ghi nhận trong `reports/cp6_streaming_result.json` và `logs/cp6_streaming.log`.

---

## Slide 5: Nghiệm thu thử & Kế hoạch P7
- Đánh giá hiện trạng hệ thống ở mốc CP6: **READY** cho buổi bảo vệ cuối kỳ.
- Rủi ro lớn nhất đã được ghi nhận là **chưa dùng Kafka server thật** (đang dùng `file` mode mô phỏng) do giới hạn môi trường local.
- Về bàn giao: repo đã cập nhật README, commit `cp6-streaming-integrated`, dữ liệu streaming nằm trong `data/streaming/`, và `cp6_integration.py` đã chạy **PASSED**.
- Kịch bản demo cuối kỳ: chạy trực tiếp `cp6_streaming.py --mode file`; phương án dự phòng là dùng kết quả batch CP5 nếu môi trường gặp sự cố.

---

## Slide 6: Kế hoạch hoàn thiện trước Buổi 15
- Trước buổi Final Defense (Buổi 15), nhóm đặt ra các đầu việc hoàn thiện:
  - **Việc 1:** sẵn sàng nâng `limit_records` lên `100.000+` khi có môi trường cluster lớn hơn.
  - **Việc 2:** hỗ trợ chuyển sang `mode kafka` để kết nối Kafka server thật khi triển khai thực tế.
  - **Chuẩn bị Final Defense:** chốt kịch bản demo end-to-end, kiểm tra chéo số liệu giữa CP5 và CP6, và freeze commit/tag bản cuối.
- Phần trình bày Checkpoint 6 của nhóm đến đây là hết, cảm ơn thầy/cô và các bạn đã lắng nghe.
