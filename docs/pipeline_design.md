# Thiết kế pipeline, chốt dần khi thảo luận với người dùng

Chỉ ghi điều đã bàn; chưa viết code thêm cho phần nào ở đây. Mốc: 28/12/2026. Cột "đã chạy" nói phần nào đã có trong thực nghiệm.

**Phạm vi (đã chốt).** Harness gồm sáu thành phần: trí nhớ, ngữ cảnh, vòng lặp, chính sách công cụ, công cụ, kiểm tra và chốt đáp án. Pipeline được sửa mọi thứ của harness, kể cả thêm tool và skill (tool thuộc "công cụ", skill thuộc "trí nhớ"). Không đụng tới: mô hình, kho tài liệu, bài toán, cách chấm. Bắt đầu từ H0; một model cho mọi vai.

| Bước | Làm gì | Đã chạy |
|---|---|---|
| 1. Chạy và lưu | Chạy harness hiện tại trên tập train, mỗi bài vài lượt; lưu mọi lời gọi, kết quả công cụ, điểm, kiểm tra không qua | cả ba bộ |
| 2a. Bài chưa lần nào thành công (người dùng) | Tăng năng lực: tìm thứ còn thiếu; không rõ thì thử nhanh từng thành phần rồi dồn sức vào chỗ có điểm | chia nhóm: TB2; tự dồn sức giữa các thành phần: chưa |
| 2b. Bài lúc được lúc không (người dùng) | Phát lại từ các điểm mốc của lượt không thành công, đo tỉ lệ thành công từ mỗi mốc, tìm chỗ tụt | MCV: AppWorld (có bản sửa được nhận), TB2 và BCP (không) |
| 2c. Bài luôn thành công (đề xuất, chờ đồng ý) | Hàng rào: bản sửa không được làm hỏng | TB2 |
| 3a. Bản sửa nhỏ | Một thành phần, "khi thấy X thì làm Y", kèm giả thuyết | cả ba bộ |
| 3b. Bản sửa lớn | Phiên agent viết tool, skill, vòng lặp mới, khâu chốt, chương trình đi kèm; được đọc bài báo | BCP (tool, vòng lặp, khâu chốt), TB2 (chương trình đi kèm), AppWorld (bài học, quy trình) |
| 4a. Chấm bản sửa nhỏ | Phát lại tới lời gọi đầu tiên bị đổi, rẽ nhánh mới và cũ từ đó | cả ba bộ |
| 4b. Chấm tool | Gửi lại truy vấn đã lưu | BCP |
| 4c. Chấm khâu chốt | Gắn vào lượt đã lưu | BCP |
| 4d. Chấm bản sửa đổi cả lượt | Chạy trọn trên bài của 2a, 2b và hàng rào; có điểm từng phần | BCP, TB2 |
| 5. Nhận hoặc loại | Hơn mức nhiễu, không giảm số bài giải trọn; ghi sổ; quay lại bước 1 với harness mới | cả ba bộ (3a); chưa nối cho 3b |
| 6. Ghép và tỉa | Đo tổ hợp các bản tốt nhất trên bài chưa thấy; bỏ thử từng phần | BCP; TB2 đang chờ chạy (I-109) |
| 7. Test | Đo harness cuối, không quay lại bước nào | cả ba bộ |
