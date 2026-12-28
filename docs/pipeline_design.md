# Thiết kế pipeline, chốt dần khi thảo luận với người dùng

Chỉ ghi điều đã bàn; chưa viết code cho phần nào ở đây. Mốc: 28/12/2026.

## Phần 1. Harness gồm gì (đã chốt)
Sáu thành phần: trí nhớ, ngữ cảnh, vòng lặp, chính sách công cụ, công cụ, kiểm tra và chốt đáp án. Pipeline được sửa mọi thứ của harness, kể cả thêm tool và skill. Không đụng tới: mô hình, kho tài liệu, bài toán, cách chấm.

## Phần 2. Tìm chỗ cần sửa (người dùng chốt: kết hợp chẩn đoán từ lượt sai và thử nhanh rồi dồn sức)
1. Chạy harness hiện tại trên tập train, lưu kết quả. Mỗi bài cần nhiều lượt thì mới chia nhóm được.
2. Chia bài theo kết quả:
   - chưa lần nào thành công: tăng năng lực;
   - có lần thành công, có lần không: phát lại từ các điểm mốc trong lượt, xem từ mốc nào tỉ lệ thành công tụt;
   - (đề xuất thêm, chờ người dùng đồng ý) lần nào cũng thành công: làm hàng rào, bản sửa không được làm hỏng.
