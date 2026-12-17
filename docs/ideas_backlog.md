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

### Kết quả thử I-42, bước 1–2 (2026-12-17, không gọi model)

Dữ liệu: các phiên bản harness mà pipeline B4 đã tự tạo từ H0 và đã chạy đủ trên val (các "ứng viên vòng đấu cuối":
thay đổi vòng lặp agent, verifier, văn bản bài học, bản đã tỉa, bản ghép) cùng với H0. Bỏ các cơ chế viết tay
(`control_n*`, `giveup_*`, `end_review`, `metacog`). Chỉ giữ phiên bản có ít nhất 2 lượt trên mọi bài val.
Script: `scripts/i42_oracle.py`, `scripts/i42_interact.py`, `scripts/i42_select.py`.

| | TB2 (v9) | AppWorld (b4v8i) | BCP (b4v8) |
|---|---|---|---|
| số bài val / số phiên bản | 10 / 15 | 30 / 24 | 30 / 14 |
| H0 | 0.680 | 0.841 | (H0 chỉ có 1 lượt val) |
| Một phiên bản tốt nhất (chọn trên chính val) | 0.774 | 0.967 | 0.373 |
| Trần chọn theo bài, chọn trên chính val (lạc quan) | 0.849 | 0.991 | 0.513 |
| **Chọn theo bài bằng 1 lượt, chấm bằng lượt khác, trừ "một phiên bản tốt nhất" chấm cùng cách** | +0.030 [−0.073..+0.128] | **−0.040** [−0.081..−0.001] | +0.043 [−0.017..+0.117] |
| Có thật "phiên bản hợp với bài" không (độ lặp lại giữa hai lượt) | yếu (p≈0.05) | có (p<0.01) | chưa thấy (p≈0.16) |
| Bộ chọn đọc đề bài (k bài gần nhất theo chữ), trừ "một phiên bản tốt nhất" | +0.01 [−0.10..+0.12] | −0.09..−0.11 (bản thận trọng: 0) | +0.02..+0.03 [−0.04..+0.10] |

Cách đọc:
- Trần lạc quan trông lớn (TB2 +0.17 so với H0) nhưng phần lớn là nhiễu: chọn "phiên bản thắng trên bài này" bằng một
  lượt rồi chấm bằng lượt khác thì gần như không hơn việc dùng một phiên bản tốt nhất cho mọi bài.
- Ở AppWorld có ưu/nhược theo bài thật, nhưng phiên bản tốt nhất đã ở khoảng 0.95 nên không còn chỗ.
- Bộ chọn đọc đề bài không học được bài nào hợp phiên bản nào với 10–30 bài val.
- Theo luật dừng ghi ở trên ("nếu trần này nhỏ, dừng ở đây"): **dừng với các phiên bản hiện có.**

Vì sao có thể chưa công bằng với ý tưởng:
- Các phiên bản đem thử đều là ứng viên vòng đấu cuối, tức là đã được chọn vì *trung bình* tốt, nên chúng giống
  nhau. Ý tưởng cần các phiên bản *chuyên* (thắng ở nhóm bài này, thua ở nhóm kia). Pipeline hiện bỏ đúng những ứng
  viên như vậy (kết quả lẫn lộn) trước khi chạy đủ trên val, nên chưa có dữ liệu cho chúng.
- Cơ chế GUARD của B4 đã là một dạng "chọn theo tín hiệu ở giữa lượt chạy" (trigger quyết định lúc nào dùng phản
  ứng khác), nên cách (b) trong kế hoạch phần lớn đã có sẵn trong harness.

Thử tiếp (tốn lượt chạy, chỉ làm nếu người dùng muốn): cho pipeline giữ các ứng viên có kết quả lẫn lộn rõ trên train
(thắng nhiều và thua nhiều), chạy đủ chúng trên train và val, rồi lặp lại bước 1–2. Nếu bước 1 làm lại cho thấy trần
trung thực rõ hơn 0, mới làm bộ chọn.
