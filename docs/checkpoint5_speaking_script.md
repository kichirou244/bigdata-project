# KỊCH BẢN THUYẾT TRÌNH — ĐỒ ÁN 5: LƯU TRỮ VÀ PHỤC VỤ DỮ LIỆU

> Thời lượng dự kiến: khoảng 5 phút (Châu: Slide 1–3, Linh: Slide 4–6).

---

## PHẦN 1: CHÂU (Slide 1 – Slide 3)

### Slide 1: Kiến trúc lưu trữ
- Chào thầy cô và các bạn, em là **Châu**. Hôm nay em và bạn **Linh** sẽ đại diện nhóm trình bày **Đồ án 5** về phần lưu trữ và phục vụ dữ liệu cho đề tài **Phân tích xu hướng YouTube**.
- Nhóm em tổ chức dữ liệu theo mô hình 4 tầng:
  - **Tầng Bronze:** giữ nguyên dữ liệu CSV gốc, kèm theo mã kiểm tra toàn vẹn để đối chiếu.
  - **Tầng Silver:** làm sạch dữ liệu, loại bỏ các dòng trùng lặp và lưu dưới dạng Parquet nén Snappy.
  - **Tầng Gold:** tổng hợp thành 4 bảng chỉ số nghiệp vụ để phục vụ phân tích.
  - **Tầng Serving:** dùng Spark SQL để truy vấn trực tiếp trên các bảng này.
- Toàn bộ hệ thống chạy trên Spark 3.5.1, Python 3.12 và định dạng Parquet.

### Slide 2: Tầng Silver và tầng Gold
- Dữ liệu đầu vào là tập CSV gốc nặng **8,59 GB**, gồm **6,09 triệu dòng** từ **113 quốc gia**.
- Ở **tầng Silver**:
  - Nhóm lọc bỏ các dòng có lượt xem âm, bỏ các dòng thiếu mã video, ngày hoặc mã quốc gia, rồi loại trùng theo bộ 3 khóa: mã video, mã quốc gia và ngày lên xu hướng.
  - Kết quả còn lại **6.074.658 dòng**, chia thành **37 file Parquet** theo từng tháng, dung lượng giảm xuống còn khoảng **662 MB**.
- Ở **tầng Gold**:
  - Nhóm tạo 4 bảng chỉ số, tiêu biểu là bảng theo kênh hằng ngày với các chỉ số như tổng lượt xem, số video, tỷ lệ tương tác, lượt xem mỗi giờ và số ngày giữ xu hướng.
  - Vì dữ liệu gốc bị thiếu cột mã danh mục, nên nhóm dùng tên kênh để phân tích thay thế.

### Slide 3: Truy vấn phục vụ dữ liệu
- Tầng phục vụ dữ liệu hướng đến người phân tích và bảng điều khiển, giúp trả lời các câu hỏi như: quốc gia nào nhiều lượt xem nhất, kênh nào tương tác cao nhất, và video nào trụ hạng lâu nhất.
- Trên slide là câu lệnh Spark SQL mẫu lấy ra 10 quốc gia có tổng lượt xem cao nhất trong tháng 10 năm 2026.
- Kết quả của cả 3 truy vấn mẫu đều đã được xuất ra file CSV trong thư mục báo cáo, với thời gian phản hồi trung bình từ **0,09 đến 0,36 giây**.
- *Tiếp theo, mời bạn **Linh** trình bày phần đo kiểm hiệu năng và kiểm tra tính đúng đắn của hệ thống.*

---

## PHẦN 2: LINH (Slide 4 – Slide 6)

### Slide 4: Đo kiểm hiệu năng
- Cảm ơn bạn **Châu**, em là **Linh**, em xin tiếp tục phần đo kiểm hiệu năng.
- Để kiểm chứng hiệu quả lưu trữ, nhóm đo tốc độ đọc trên cùng một tập dữ liệu với 3 định dạng: **CSV**, **Parquet**, và **Parquet có phân vùng**.
- Nhóm chạy làm nóng 1 lần, sau đó đo 3 lần cho mỗi định dạng theo thứ tự luân phiên để đảm bảo công bằng.
- Kết quả thời gian chạy trung vị như sau:
  - **CSV:** mất `0,8544 giây`, dung lượng khoảng `512 MB`.
  - **Parquet:** mất `0,2383 giây`, dung lượng `213 MB` — nhanh hơn **3,59 lần** so với CSV.
  - **Parquet có phân vùng theo tháng:** chỉ mất `0,1712 giây`, dung lượng `133 MB` — nhanh hơn **4,99 lần** so với CSV và tiết kiệm được **58,28%** dung lượng.
- Kết quả trả về của cả 3 định dạng đều giống nhau hoàn toàn.

### Slide 5: Kiểm tra tính đúng đắn và chạy lại
- Để đảm bảo dữ liệu không bị sai lệch, nhóm kiểm tra 2 bước:
  - **Kiểm tra chất lượng:** tổng số dòng đầu vào (`6.094.047`) bằng đúng số dòng hợp lệ (`6.074.658`) cộng số dòng bị loại (`19.389`). Tầng Silver và Gold không có dòng trùng lặp, và tổng lượt xem từ Silver sang Gold khớp nhau hoàn toàn.
  - **Chạy lại hệ thống:** nhóm chạy lại phần tạo bảng Gold 2 lần độc lập rồi so sánh từng bảng. Kết quả sai khác bằng 0, chứng minh hệ thống chạy ổn định và nhất quán.

### Slide 6: Kết luận và bước tiếp theo
- Tóm lại, nhóm giữ nguyên kiến trúc 3 tầng của **Đồ án 5** vì đã vượt qua toàn bộ bài kiểm tra chất lượng, chạy lại không sai lệch, và định dạng Parquet giúp tăng tốc gần 4 lần cũng như giảm hơn một nửa dung lượng.
- Hạn chế về việc thiếu cột danh mục đã được ghi nhận rõ trong báo cáo.
- Bước tiếp theo, nhóm sẽ chuyển sang **Đồ án 6** để tích hợp xử lý luồng dữ liệu thời gian thực, kế thừa trực tiếp từ tầng Silver này.
- Phần trình bày Đồ án 5 của nhóm em đến đây là hết, cảm ơn thầy cô và các bạn đã lắng nghe.
