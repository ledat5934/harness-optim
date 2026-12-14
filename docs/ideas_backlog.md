# Ý tưởng để dành (chưa thực nghiệm)

Mỗi mục ghi: ý tưởng, chỗ nó khác những gì đã có, ràng buộc phải giữ, cách thử rẻ nhất trước.

## I-42. Nhiều phiên bản cho mỗi thành phần, chọn theo từng task khi chạy (ý tưởng của người dùng, 2026-12-14)

**Ý tưởng.**
- Trong lúc train, với mỗi thành phần harness (ví dụ vòng lặp agent, verifier, quản lý context, prompt), lưu nhiều phiên bản. Mỗi phiên bản có ưu và nhược điểm riêng.
- Khi chạy (infer), với từng task, chọn cho từng thành phần phiên bản hợp với task đó.

**Khác gì với hiện tại.**
- B4 hiện giữ một harness duy nhất cho mọi task. Ứng viên có tác động lẫn lộn (thắng ở nhóm task này, thua ở nhóm khác, ví dụ kết luận `INCONCLUSIVE` hoặc W3 L4) bị bỏ. Đây chính là nguyên liệu cho ý tưởng này: một kết quả lẫn lộn có thể là dấu hiệu của ưu/nhược riêng chứ không phải vô dụng.
- B1, B2, B3 cũng ra một harness cho mọi task. B3 có truy hồi theo task, nhưng thứ được truy hồi là bộ nhớ, không phải phiên bản thành phần.
- Ý gần nhất đã có là I-06 (thư viện thành phần, chọn ghép kiểu Caruana), nhưng I-06 chọn một tổ hợp cố định. Ý này chọn theo từng task. `docs/idea_v3.md` P5 (router theo task) mới chỉ dừng ở mức bật/tắt cơ chế, chưa có nhiều phiên bản cho cùng một thành phần.

**Ràng buộc phải giữ.**
- Mọi phiên bản do pipeline tự tạo, bắt đầu từ H0. Không viết tay phiên bản nào.
- Bộ chọn chỉ dùng thông tin có lúc chạy: văn bản đề bài và/hoặc tín hiệu ở vài bước đầu của lượt chạy. Không dùng ID task, tên test hay tên file benchmark. Luật chọn có dạng `điều kiện -> phiên bản`.
- Bộ chọn học trên train, được chọn và kiểm trên val. Không chạm test.
- Khi không chắc, dùng phiên bản mặc định (harness hiện tại).

**Cách thử, rẻ nhất trước.**
1. **Trần trên, không tốn lời gọi mới.** Từ các lượt rẽ nhánh đã lưu (mỗi ứng viên so với H0 trên cùng task), tính: nếu mỗi task được chọn đúng phiên bản tốt nhất thì điểm val tăng bao nhiêu. Nếu trần này nhỏ, dừng ở đây.
2. **Bộ chọn đơn giản.** So ba cách: (a) task gần nhất theo văn bản đề bài; (b) tín hiệu ở vài bước đầu; (c) LLM đọc mô tả ưu/nhược của từng phiên bản (pipeline tự viết từ thắng/thua đã đo) rồi chọn. So với phiên bản đơn tốt nhất trên val, ghép cặp theo task.
3. Nếu thắng rõ trên val: chạy test, so ghép cặp theo task với H0, B1, B2, B3 như §38 của `docs/luna_results.md`.

**Rủi ro.**
- Ít dữ liệu cho mỗi task (TB2 có ít task), nên bộ chọn dễ học nhầm nhiễu. Một lần thắng trên một task có thể là may. Cần nhiều lượt cho mỗi cặp (task, phiên bản).
- Nếu chọn dựa vào vài bước đầu thì phải đổi phiên bản giữa chừng hoặc chạy lại từ đầu, làm tăng chi phí.
- Số tổ hợp tăng nhanh theo số thành phần. Nên chọn từng thành phần một, hoặc chỉ giữ vài phiên bản mỗi thành phần.
