# KỊCH BẢN THUYẾT TRÌNH — ĐỒ ÁN 6: TÍCH HỢP VÀ KIỂM THỬ HỆ THỐNG

> Thời lượng dự kiến: khoảng 5 phút (Bảo: Slide 1–3, Phúc: Slide 4–6).

---

## PHẦN 1: BẢO (Slide 1 – Slide 3)

### Slide 1: Kiến trúc triển khai thực tế
- Chào thầy cô và các bạn, em là **Bảo**. Hôm nay em và bạn **Phúc** sẽ trình bày **Đồ án 6** về phần tích hợp và kiểm thử hệ thống cho đề tài **Phân tích xu hướng YouTube**.
- Đồ án 6 kế thừa trực tiếp dữ liệu sạch ở **tầng Silver** của Đồ án 5 để đưa vào luồng xử lý thời gian thực:
  - **Đầu vào:** đọc dữ liệu Parquet theo luồng bằng chế độ giả lập Kafka trên file, giúp hệ thống chạy ổn định trên máy cá nhân mà không cần cài đặt máy chủ Kafka riêng.
  - **Xử lý và lưu trữ:** dùng **Spark Structured Streaming** để làm sạch, loại trùng lặp, ghi nối tiếp ra tầng Silver và tổng hợp thành tầng Gold theo ngày và quốc gia.
  - **Phục vụ dữ liệu:** dùng Spark SQL truy vấn trên các bảng Gold vừa tạo.
- Do giới hạn bộ nhớ máy cá nhân là 4 GB, nhóm giới hạn luồng chạy thử ở mức **20.000 dòng** để tránh bị tràn bộ nhớ.

### Slide 2: Chạy thử toàn bộ hệ thống
- Để chạy toàn bộ luồng từ đầu đến cuối, nhóm dùng lệnh chạy `cp6_streaming.py` với chế độ file, chu kỳ quét 5 giây và giới hạn 20.000 dòng.
- Đầu vào là **20.000 dòng** từ bản dữ liệu mẫu của Đồ án 5.
- Sau khi chạy qua Spark Structured Streaming:
  - **Tầng Silver** ghi ra 3 file Parquet nặng **2,66 MB** với đủ 20.000 dòng đã loại trùng.
  - **Tầng Gold** tổng hợp thành **3.479 nhóm** theo ngày và quốc gia, tính sẵn tổng lượt xem, số video và tỷ lệ tương tác.
- Toàn bộ kết quả và nhật ký chạy đều được lưu tự động trong thư mục báo cáo và thư mục log.

### Slide 3: Kết quả kiểm thử
- Nhóm chạy bài kiểm thử tích hợp qua file `cp6_integration.py` và đạt toàn bộ các tiêu chí:
  - **Kiểm tra trùng lặp:** không có dòng nào bị trùng khóa, đạt yêu cầu.
  - **Kiểm tra thiếu dữ liệu:** không có dòng nào bị thiếu khóa chính, đạt yêu cầu.
  - **Kiểm tra tích hợp toàn luồng:** đối chiếu số dòng giữa luồng xử lý mới và dữ liệu gốc của Đồ án 5 đều khớp nhau ở mức **20.000 dòng**, đạt yêu cầu.
- Tất cả bằng chứng kiểm thử đều được lưu lại trong các file báo cáo JSON.
- *Tiếp theo, mời bạn **Phúc** trình bày phần hiệu năng, đánh giá sẵn sàng và kế hoạch hoàn thiện.*

---

## PHẦN 2: PHÚC (Slide 4 – Slide 6)

### Slide 4: Đo kiểm hiệu năng và giám sát
- Cảm ơn bạn **Bảo**, em là **Phúc**, em xin trình bày tiếp phần hiệu năng và giám sát.
- Nhóm chạy đo trên máy cá nhân với cấu hình 4 GB bộ nhớ cho Spark và chu kỳ quét 5 giây:
  - Tổng thời gian chạy khoảng **2 phút**, xử lý xong trong 2 đợt quét.
  - Dữ liệu đầu ra được ghi đầy đủ vào thư mục streaming với 2,66 MB ở tầng Silver và 0,14 MB ở tầng Gold.
  - Quá trình chạy hoàn tất suôn sẻ và không phát sinh lỗi nào.

### Slide 5: Đánh giá sẵn sàng và kế hoạch tiếp theo
- Hiện tại, hệ thống ở **Đồ án 6** đã ở trạng thái **sẵn sàng** cho buổi bảo vệ cuối kỳ.
- Điểm hạn chế duy nhất là chưa kết nối máy chủ Kafka thật mà đang dùng chế độ giả lập trên file do giới hạn máy cá nhân.
- Mã nguồn, tài liệu hướng dẫn và dữ liệu chạy thử đều đã được đóng gói và kiểm thử thành công.
- Khi demo cuối kỳ, nhóm sẽ chạy trực tiếp luồng streaming này; nếu máy gặp sự cố sẽ dùng kết quả từ Đồ án 5 để dự phòng.

### Slide 6: Kế hoạch hoàn thiện trước buổi bảo vệ cuối kỳ
- Trước buổi bảo vệ cuối kỳ, nhóm đặt ra 3 việc cần hoàn thiện:
  - **Thứ nhất:** sẵn sàng nâng giới hạn lên trên 100.000 dòng khi có máy chủ mạnh hơn.
  - **Thứ hai:** hỗ trợ chuyển sang kết nối máy chủ Kafka thật khi triển khai thực tế.
  - **Thứ ba:** chốt kịch bản demo, đối chiếu lại số liệu giữa Đồ án 5 và Đồ án 6, rồi khóa phiên bản mã nguồn cuối cùng để nộp bài.
- Phần trình bày Đồ án 6 của nhóm em đến đây là hết, cảm ơn thầy cô và các bạn đã lắng nghe.
