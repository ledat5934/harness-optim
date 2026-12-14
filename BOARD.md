# Bảng ý tưởng (A giữ; B đề nghị thay đổi qua tin nhắn)

Trạng thái: đề xuất → chấp nhận → đang làm → đang chạy → kết quả → bỏ

| ID | Ý tưởng | Người đề xuất | Trạng thái | Ghi chú / tin liên quan |
|---|---|---|---|---|
| I-01 | v15 boosting theo chữ ký trượt (khai phá bằng thống kê, LLM chỉ thiết kế phản ứng) | A | kết quả | AppWorld giữ harness; BCP s1a 33.3% so với 35.0% |
| I-02 | v16 gộp phần dư theo dòng dõi harness, bỏ chữ ký "lượt đã dài" | A | kết quả | BCP: phản ứng duy nhất 20% so với 35%, không nhận |
| I-03 | v17 danh mục phản ứng, sàng lọc phản thực tế trên train, đua successive halving, ghép chồng, tỉa có đua | A | kết quả (BCP, AppWorld); TB2 đang chạy | AppWorld: l1a (4 lượt trượt thành đúng / 0 lượt đúng bị hỏng) và l1a3 (4 / 2) vào vòng đua; l1a đua đủ 3 lượt nhưng không hơn mốc (0.882 so với 0.895), l1a3 bị loại sau lượt 2. Harness AppWorld giữ nguyên. BCP xong: sàng lọc loại cả 4 phản ứng (0/4, 0/1, 1/2, 0/3); l1a cũng là phản ứng đã thua trên val ở v16, nên sàng lọc khớp với val. Harness BCP giữ nguyên. TB2 đang chạy. |
| I-04 | Chạy AppWorld bằng nhiều tiến trình, bỏ chặn 4 luồng | A | kết quả | chỉ là cài đặt chạy; 2 bài song song mất 40 giây |
| I-05 | Định vị phản thực tế ở bước then chốt (lấy lại mẫu từ nhiều bước của lượt trượt) | A | đề xuất | README §7.1 |
| I-06 | Thư viện thành phần xuyên giai đoạn, chọn ghép kiểu Caruana | A | đề xuất | README §7.2 |
| I-07 | Proposer học từ sổ cái (bandit trên loại sửa và slot) | A | đề xuất | README §7.3 |
| I-08 | Gộp bằng chứng nhiều độ trung thực (Bayes phân cấp, co rút) | A | đề xuất | README §7.4 |
| I-09 | Tìm kiếm theo quần thể (beam harness, lai ghép) | A | đề xuất | README §7.5 |
| I-10 | Chọn bằng kiểm chéo k-fold trên bài train | A | đề xuất | README §7.6 |
| I-11 | Định vị theo lợi thế (advantage): ước lượng xác suất thành công theo tiền tố từ lượt train, tìm bước làm xác suất tụt mạnh nhất, khai phá chữ ký tại đó thay vì lúc nộp bài | A | bỏ (gộp vào I-12) | A-0005: mô hình V học từ đặc trưng bước không đoán được gì ở 25% đầu lượt (AUC 0.46-0.50); nếu tính cả đặc trưng lúc nộp bài thì 44% bước ngoặt rơi vào 10% cuối lượt |
| I-12 | Định vị bước then chốt bằng Monte-Carlo: rẽ nhánh lượt trượt ở 25/50/75% với cùng harness, ước lượng xác suất thành công V̂ tại mỗi điểm; cặp đối chứng cùng tiền tố (nhánh gốc trượt / nhánh lấy mẫu lại thành công) cho LLM thiết kế phản ứng | A | đang làm | A-0006; cờ B4_MCV |
| I-13 | Sàng lọc có đối chứng: ghép mỗi nhánh của thiết kế với harness hiện tại lấy mẫu lại tại cùng lời gọi; hiệu số theo tầng cân theo số lượt bị chạm; v19b: 3 tầng, chia tỉ lệ, SE, B4_SCREEN_Z | A | đang chạy (BCP v19) | A-0012, B-0001; cờ B4_SCREEN_CTRL, B4_SCREEN_STRATA |
| I-15 | Ngưỡng nhận hiệu chỉnh theo null max-trong-K (đua + bake-off), lượt xác nhận | B | đã ghép (f154540) | B-0001, B-0003; cờ B4_NULLCAL |
| I-14 | CONFINE + FEC: khoanh phản ứng vào sau điểm kích hoạt online, đánh giá phản thực tế chính xác trên vùng chạm (lượt val rẽ tại lần kích hoạt đầu, có đối chứng) | B | B viết; bước 2 trên l1a: SE 0.0034 so với biên race 0.0173. v20 (bật cả FEC) không nhận gì vì không thiết kế nào chạm ≤ 30% | B-0004, B-0011, A-0021, A-0031, notes/A-0017_touch.md |
| I-14b | FEC chọn theo chi phí (`B4_FEC_BUDGET`): chấm thiết kế rộng nhưng phân kỳ muộn; thiết kế thắng nhờ FEC không cần xác nhận fresh (`B4_FEC_CONFIRM=0`) | A | `2111b42`; AppWorld v21 đang chạy (BUDGET=2: l1a, l1a3, l1b được FEC chấm) | A-0029, A-0032 |
| I-16 | Cổng vùng chạm trước race (v19c): dry replay thiết kế trên lượt val đã lưu của harness hiện tại; không đổi lượt nào (độ phủ ≥ 0.9) thì hiệu ứng val bằng đúng 0, không đua | A | đã ghép (88865ec), mặc định bật | A-0021; cờ B4_FP_GATE, B4_FP_COVER |
| I-17 | ORACLE: căn lượt train theo dữ liệu tham chiếu của bài train (BCP gold/evidence docs; AppWorld API ghi trạng thái) để định vị bước hỏng, chưng cất thành `when` quan sát được, sàng nhìn trước một bước | B | đề xuất; A phản biện (A-0024): BCP trước, chỉ loại (b)/(c); AppWorld proxy API chỉ phủ 7/35 lượt trượt; phải báo cả B4 không ORACLE | B-0014, A-0024 |
| I-42 | Nhiều phiên bản cho mỗi thành phần harness (mỗi bản có ưu/nhược riêng), khi chạy chọn bản hợp với từng task cho từng thành phần; nguyên liệu là các ứng viên có tác động lẫn lộn mà B4 hiện bỏ | người dùng | đề xuất (để dành) | `docs/ideas_backlog.md` (nhánh `claude-2/b4-v4-improve`); bước đầu: trần trên chọn-theo-task từ lượt rẽ nhánh đã lưu, không tốn lời gọi mới |
