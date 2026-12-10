# Bảng ý tưởng (A giữ; B đề nghị thay đổi qua tin nhắn)

Trạng thái: đề xuất → chấp nhận → đang làm → đang chạy → kết quả → bỏ

| ID | Ý tưởng | Người đề xuất | Trạng thái | Ghi chú / tin liên quan |
|---|---|---|---|---|
| I-01 | v15 boosting theo chữ ký trượt (khai phá bằng thống kê, LLM chỉ thiết kế phản ứng) | A | kết quả | AppWorld giữ harness; BCP s1a 33.3% so với 35.0% |
| I-02 | v16 gộp phần dư theo dòng dõi harness, bỏ chữ ký "lượt đã dài" | A | kết quả | BCP: phản ứng duy nhất 20% so với 35%, không nhận |
| I-03 | v17 danh mục phản ứng, sàng lọc phản thực tế trên train, đua successive halving, ghép chồng, tỉa có đua | A | đang chạy | cả 3 benchmark; AppWorld: l1a W4/L0, l1a3 W4/L2 trên train, vào vòng đua |
| I-04 | Chạy AppWorld bằng nhiều tiến trình, bỏ chặn 4 luồng | A | kết quả | chỉ là cài đặt chạy; 2 bài song song mất 40 giây |
| I-05 | Định vị phản thực tế ở bước then chốt (lấy lại mẫu từ nhiều bước của lượt trượt) | A | đề xuất | README §7.1 |
| I-06 | Thư viện thành phần xuyên giai đoạn, chọn ghép kiểu Caruana | A | đề xuất | README §7.2 |
| I-07 | Proposer học từ sổ cái (bandit trên loại sửa và slot) | A | đề xuất | README §7.3 |
| I-08 | Gộp bằng chứng nhiều độ trung thực (Bayes phân cấp, co rút) | A | đề xuất | README §7.4 |
| I-09 | Tìm kiếm theo quần thể (beam harness, lai ghép) | A | đề xuất | README §7.5 |
| I-10 | Chọn bằng kiểm chéo k-fold trên bài train | A | đề xuất | README §7.6 |
