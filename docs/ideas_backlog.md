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

### I-42, thử nghiệm với phiên bản chuyên (người dùng duyệt 2026-12-17). Ghi trước, trước khi có số.

**Benchmark:** AppWorld. Lý do: đây là nơi bước 1 thấy "phiên bản hợp với bài" là có thật, và lượt chạy b4v8i có nhiều
ứng viên kết quả lẫn lộn rõ (thắng và thua cùng lớn trên 64 nhánh train). Mỗi lượt chạy khoảng 50 giây, nên chạy được
song song với v9 trên TB2.

**Thư viện phiên bản (pipeline tự làm, không chọn tay):**
- Mặc định: `c2_a2`, harness hiện tại của b4v8i sau vòng 1 (H0 + c2).
- Phiên bản chuyên: các ứng viên vòng 2–3 của b4v8i dựng trên cùng gốc đó, có sàng lọc ≥32 nhánh. Xếp theo
  min(W, L) giảm dần, rồi W+L giảm dần, lấy 5 đầu: `c12_rev_a3` (W16 L16), `c10_a2` (W15 L15), `c17_a3` (W16 L13),
  `c14_a2` (W13 L13), `c11_a3` (W13 L11).

**Giai đoạn A (train, 50 bài, mỗi phiên bản 2 lượt, 600 lượt):** `scripts/i42_runs.py`. Đo trên train:
- (a) độ lặp lại của "phiên bản hợp bài" giữa hai lượt (`i42_interact.py`), p hoán vị;
- (b) chọn theo bài bằng 1 lượt, chấm bằng lượt kia, trừ một phiên bản tốt nhất (`i42_oracle.py`);
- (c) bộ chọn đọc đề bài (kNN, k=5, giấu cả kịch bản) trừ một phiên bản tốt nhất, chia theo lượt (`i42_select.py`).
- **Qua** nếu (a) p<0.05 **và** (c) trung bình ≥ +0.03 điểm. Nếu không qua: dừng, ghi kết quả âm, không chạy val.

**Giai đoạn B (val, 30 bài, chỉ khi A qua):**
- Bộ chọn học trên toàn bộ lượt train, chọn một phiên bản cho mỗi bài val chỉ từ đề bài.
- So với phiên bản đơn tốt nhất trên train, mỗi bên 3 lượt trên mọi bài val, ghép cặp theo bài.
- **Nhận** nếu hiệu ≥ +0.03 và p hoán vị một phía < 0.10. Chỉ khi nhận mới bàn tới test.

Ghi chú: đây là phép thử cơ chế của ý tưởng. Gốc `c2_a2` không phải harness cuối của AppWorld (b4v8i cuối là bản ghép
l1a2+l1b2 sau vòng chữ ký), nên số ở đây không so trực tiếp với bảng §38.

### I-42, kết quả giai đoạn A (2026-12-17): **không qua, dừng, không chạy val**

600/600 lượt, 0 lỗi máy. Số bài giải được (lượt 1 / lượt 2, trên 50): mặc định 36/41, c12 43/37, c10 40/35, c17 41/45,
c14 41/40, c11 41/39. Cùng một phiên bản mà hai lượt lệch tới 6 bài.

| Phép đo (ghi trước) | Kết quả | Ngưỡng | Đạt? |
|---|---|---|---|
| (a) "phiên bản hợp bài" lặp lại giữa hai lượt | cov −0,0017, p≈0,88 | p<0,05 | không |
| (b) chọn theo bài bằng 1 lượt, chấm bằng lượt kia, trừ một phiên bản tốt nhất | −0,031 [−0,068; +0,010] | (chỉ báo) | — |
| (c) bộ chọn đọc đề bài kNN k=5, trừ một phiên bản tốt nhất | −0,010 (giấu kịch bản); +0,001 (chia theo lượt) | ≥ +0,03 | không |

Bản thận trọng (chỉ đổi khi hàng xóm nghiêng rõ) luôn trùng với một phiên bản tốt nhất (+0,000).

**Kết luận.** Với các phiên bản pipeline tự làm và có kết quả lẫn lộn trên train, không thấy "phiên bản này hợp với
nhóm bài kia" vượt qua nhiễu giữa các lượt. Kết quả "thắng nhiều, thua nhiều" ở sàng lọc là nhiễu của từng lượt, không
phải ưu/nhược riêng theo bài. Điều này khớp với bước 1–2 (AppWorld b4v8i: −0,040) và với đo độc lập của B (B-0104: thua
một phiên bản đơn ở 21/23 phép đo). Ý tưởng I-42 dừng ở đây cho các thành phần pipeline hiện tạo ra.

Phát hiện phụ, không phải kết luận: trên train, cả 5 phiên bản chuyên đều hơn bản mặc định (điểm graded 0,918–0,953 so
với 0,911; c17 cao nhất). Các phiên bản này đã được chọn từ sàng lọc trên chính các bài train, nên đây là số trong mẫu.
Nó gợi ý rằng ngưỡng nhận ở vòng lõi có thể đang bỏ sót vài ứng viên tốt, nhưng cần đo trên val mới nói được.

### I-42b. Chọn phiên bản theo nhóm bài, trên bộ trộn ba benchmark (người dùng đề xuất thử lại, 2026-12-18)

Sửa đúng chỗ làm I-42 thất bại (§I-42 giai đoạn A: chênh lệch theo từng bài chủ yếu là may rủi của mỗi lượt):
- Chọn theo **nhóm** bài (pipeline tự gom từ chữ của đề bài), không theo từng bài: mỗi nhóm có vài chục bài nên may rủi
  của từng lượt bị trung bình bớt.
- Giữ cả bản "chuyên nhóm": sửa thắng rõ trên các nhánh rẽ train của một nhóm dù không thắng trung bình, kiểm trên val
  của chính nhóm đó.
- Nhận theo cùng luật với vòng đua cuối của B4 (ngưỡng hiệu chỉnh theo null, không giải trọn ít hơn), rồi xác nhận
  trên lượt mới.
- Thử ở nơi nhóm bài khác nhau thật: train một harness cho cả BCP + AppWorld + TB2 (bộ trộn). Ghi trước ở
  `docs/luna_results.md` §40; code `scripts/i42b_route.py`, `h0/route.py`.
- Kiểm offline trước khi chạy: nhóm học từ chữ đề bài ra k = 3 và trùng đúng ba bộ bài. Vậy trên bộ trộn, I-42b thực
  chất là "chọn phiên bản theo loại bài", học tự động.

### I-42c. Ghép, không định tuyến: F làm thân chung + một sửa đổi chỉ bật cho một nhóm (2026-12-18)

Hình thành qua phản biện với Gemini 4 Neon (3 vòng). Gemini bác 4 hướng đầu (gom bài theo kết quả, chọn giữa chừng,
khử nhiễu từng ô, thưởng bản chuyên) vì đều chia theo may rủi hoặc cần quá nhiều lượt. Hướng còn lại:
- Giữ harness cuối F của B4 cho mọi bài; ghép một sửa đổi B4 đã sàng, chỉ bật cho bài thuộc một nhóm.
- Nhận theo cặp nhánh rẽ / nguồn trên lượt val mới, kiểm dấu chính xác, chia ngưỡng cho số ứng viên, đòi lên ở nhiều
  bài và nhiều lượt.
- Đối chứng: cùng sửa đổi nhưng bật cho mọi bài, để biết việc chặn theo nhóm có cần thật không.
- Tên Gemini gợi ý: "Scoped Counterfactual Synthesis". Ghi trước ở `docs/luna_results.md` §41; code
  `scripts/i42c_graft.py`.

### I-42d (dự phòng, nếu I-42c không nhận nhóm nào). Tách một chỗ của harness ngay trong lúc tìm (gợi ý của Gemini, vòng 4)

- Khi một sửa đổi vừa sàng xong thắng rõ ở một nhóm (thắng − thua ≥ 2) mà thua ở nhóm khác (≤ −1), pipeline yêu cầu
  bộ đề xuất viết lại đúng chỗ đó chỉ cho nhóm thắng (câu nhắc chỉ nói sửa đổi áp dụng ở đâu, không nói phản ứng thế
  nào), rồi kiểm ngay "harness hiện tại + sửa đổi chỉ bật cho nhóm đó" như B4 đang kiểm.
- Kiểm loại trước, không gọi model, trên log B4 trộn đã xong: chỉ làm nếu tỉ lệ xung đột (bước 7 của §41) có ≥ 3 sửa
  đổi hoặc ≥ 10%; nếu không, bỏ hướng tách theo nhóm.

### I-42e. Cứu sửa đổi bị loại: thành phiên bản thứ hai, chỉ bật ở nơi nó thắng (phản biện vòng 5–7 với Gemini, 2026-12-18)

Từ kết quả §42: trong một bộ bài, sửa đổi duy nhất đổi dấu thật là một sửa đổi B4 đã loại vì có hại trung bình, nhưng
mạnh đúng ở chỗ harness hiện tại yếu. Ý tưởng của người dùng ("nhiều phiên bản cho một thành phần, chọn theo bài")
trở thành: giữ sửa đổi đó như phiên bản thứ hai, kèm một điều kiện bật do pipeline tự viết và tự kiểm.
- **Quan hệ với ý tưởng gốc:** nếu sửa đổi rẽ ở lần gọi model đầu tiên, điều kiện chỉ đọc được đề bài, tức là chọn
  phiên bản theo bài (I-42 gốc). Rẽ giữa chừng thì điều kiện là công tắc theo trạng thái. Trên dữ liệu đã có, mọi sửa
  đổi được kiểm đều rẽ giữa chừng (tỉ lệ rẽ ở lần gọi đầu = 0), nên chưa được nói là đã làm được trường hợp theo bài.
- **Các bước (đều tự động, không viết tay):**
  1. Kiểm đổi dấu (§42, chia theo lượt đã lưu) trên các sửa đổi bị loại, dùng nhánh rẽ trên **train**. Cần q ≤ 0,10,
     A ≥ 0,03, ≥ 4 bài "lên" khác nhau.
  2. Giữ nguyên phần phản ứng của sửa đổi; bộ đề xuất chỉ viết điều kiện bật (đúng/sai), được xem trạng thái ở bước rẽ
     của các lượt "lên" và "xuống" (câu nhắc chỉ nói nơi cần bật, không nói phản ứng). Tối đa 3 vế; cấm chữ chỉ xuất
     hiện ở ≤ 2 bài train. Thêm một điều kiện thứ hai không cần bộ đề xuất: ngưỡng trên độ yếu dự đoán của harness hiện
     tại tại trạng thái đó.
  3. Kiểm chéo theo bài, không gọi model: viết điều kiện trên 2/3 số bài train, phát lại trên 1/3 còn lại. Giá trị dự
     tính = trung bình (có chạm) × d cũ ≥ +0,03; tỉ lệ chạm nhầm bài "xuống" ≤ 0,10; Fisher p ≤ 0,05. Không viết lại điều
     kiện sau khi qua.
  4. Xác nhận trên lượt val mới của F (dùng chung nguồn với I-42c): ≥ 6 cặp chạm, ≥ 3 bài; kiểm dấu chính xác
     p ≤ 0,05 / M (M ≤ 3); D ≥ 0,04 (≥ 0,10 khi bộ có 10 bài val); bài lên ≥ 3, lên − xuống ≥ 2, xuống ≤ 1 (= 0 khi 10
     bài); d dương ở ≥ một nửa số lượt. Qua thì vào vòng đua cuối như mọi bản dự thi.
- **Luật dừng:** dừng nếu < 2 sửa đổi bị loại qua bước 1 (gộp ba bộ bài), hoặc không điều kiện nào qua bước 3 (khi đó
  chưa tốn lượt chạy val nào); dừng nếu không bản nào qua bước 4 hoặc không bản nào sống qua vòng đua và cắt tỉa.
- **Chạy thử trên log B4 trộn khi xong:** FEC của B4 chạy trên val, nên bước 1 cần nhánh rẽ train mới: khoảng 120 nhánh
  ngắn cho mỗi sửa đổi, tối đa 2 sửa đổi; bước 4 khoảng 30–60 nhánh ngắn.
- **Bổ sung sau vòng 8 (ghi trước khi chạy):**
  - **Điều kiện chỉ đọc đề bài** (sửa đổi rẽ ở lần gọi đầu): không được dùng chữ của đề bài hay tên công cụ (đó là
    thực thể của benchmark). Chỉ dùng đặc trưng cấu trúc: số từ, số câu, số dòng, số dấu hỏi, số con số; số công cụ, độ
    dài mô tả công cụ; tối đa 5 trục SVD của chữ đề bài, học trên train rồi đóng băng. Tối đa 2 vế dạng ngưỡng một
    phía (không dùng khoảng hẹp a < x < b). Phải bật ở ≥ 15% và ≥ 5 bài train. Với dạng này pipeline tự dò ngưỡng,
    không cần bộ đề xuất.
  - **Nguồn train chọn theo kết quả** (sàng của B4 cố ý lấy cả lượt trượt và lượt giải): phép kiểm đổi dấu vẫn đúng vì
    chỉ so nhánh sửa với nhánh đối chứng cùng trạng thái. Nhưng A và giá trị dự tính phải cân lại theo tỉ lệ thật của
    từng nhóm (trượt / giải). Khi chia nửa theo lượt đã lưu thì chia ngẫu nhiên trong từng nhóm, không để một nửa toàn
    lượt trượt.
  - **Muốn nói là "chọn theo bài" thật (mịn hơn chọn theo bộ bài)** thì phải đủ cả 3 điều: (1) trong một bộ bài, điều
    kiện bật ở 15–85% số bài; (2) trên riêng bộ bài đó, F + sửa đổi có điều kiện qua bước 4 và hơn F trên test; (3) trên
    bộ bài đó, nó hơn chính sửa đổi ấy bật cho cả bộ bài (tức là hơn I-42c).
  - **Nếu mọi điều kiện ở lần gọi đầu đều chỉ là nhận biết bộ bài:** báo thẳng là chọn theo bài trong một bộ bài không
    làm được ở lần gọi đầu. Khi đó kết luận: xung đột giữa các loại bài tách được ngay từ đầu (I-42c), còn khác biệt
    trong một loại bài chỉ phát hiện và bật được giữa chừng, theo trạng thái lượt chạy.
- **Tên gợi ý (Gemini):** "Counterfactual Harness Optimization: Verifying Code Edits and Contrastive Component Gates
  Under Rollout Noise". Gemini lưu ý: nếu chỉ cứu được 1 sửa đổi ở 1 bộ bài, người phản biện sẽ coi đây là biến thể nhỏ
  của GUARD.

### I-42f/g. Router "co về trung bình" và router "bật nơi F yếu": kiểm offline (phản biện vòng 35–36, 2026-12-20)

Mục tiêu (người dùng, 2026-12-20): giữ đúng ý "mỗi thành phần một pool nhiều candidate, lúc infer chọn cho từng bài".
Mọi phép đo dưới đây không gọi model. AppWorld: 600 lượt train ở giai đoạn A (6 phiên bản × 50 bài × 2 lượt); 148 trạng
thái rẽ trên val (27 bài, 6 sửa đổi, mỗi trạng thái có 3–6 nhánh đối chứng mới của F). Nhánh đối chứng được chia làm hai
nửa: 2 nhánh làm nửa "cổng", còn lại làm nửa "chấm", để việc bật/tắt và việc chấm không dùng chung mẫu nào.
Script: `scripts/i42_eb.py`, `scripts/i42g_weak.py`.

- **(a) Router co về trung bình (empirical Bayes)**, nhãn là kết quả cả lượt:
  - Phần khác biệt thật theo bài: tau²/var(d) = −0,05..+0,24 tuỳ phiên bản.
  - Router trừ một phiên bản tốt nhất: −0,004 (khoảng qua các cách chia: −0,040..+0,040).
  - **Bỏ.** Không có tín hiệu thì co về trung bình chỉ trả về F.
- **Trần của "bật nơi F yếu"** (dùng nhãn, nên không triển khai được):
  - Độ yếu của F gắn với trạng thái: tỉ lệ trượt của nửa cổng và nửa chấm tương quan +0,90 (TB2: +0,88, chỉ 10 trạng thái).
  - Sửa đổi chuyên bật cho mọi trạng thái được −0,209. Chỉ bật nơi nửa cổng trượt thì được +0,054 (tính đều theo bài: −0,219
    thành +0,056). Các sửa đổi khác: khoảng 0.
- **Các tín hiệu không cần nhãn, dùng để đoán chỗ F yếu lúc infer, đều thất bại:**

| Tín hiệu (chi phí lúc infer) | Tương quan với độ yếu (val) | Lợi ích ngoài mẫu của sửa đổi chuyên |
|---|---|---|
| Đặc trưng trạng thái kiểu GUARD, logistic L2, CV theo bài (0) | — | −0,008 |
| Hai mẫu hành động kế tiếp khác nhau (≈ 2 lần gọi) | −0,11 / +0,08 (bước +1 / +2) | −0,003 |
| Hai lượt tiếp diễn khác nhau, cả phần sau / hành động cuối / độ dài (≈ 2 lượt) | +0,08 / −0,13 / −0,00 | — (dưới ngưỡng +0,35 ghi trước) |
| Nội dung 3 kết quả công cụ gần nhất + lời model, TF-IDF → SVD + cây nông, học trên 9.221 trạng thái train (0) | −0,01 (train, bỏ theo kịch bản: +0,24 theo bài, dưới ngưỡng +0,25) | −0,003 |
| Dấu hiệu bế tắc đã xảy ra (lỗi ≥ 2, lặp kết quả, lặp lệnh), tức kiểu "leo thang khi có lỗi" (0) | độ yếu khi bật 0,11 so với khi không bật 0,20 | −0,008..+0,000 |
| Độ khó theo bài từ chữ đề bài, kNN học trên train (0) | train bỏ theo kịch bản −0,02; train → val +0,21 (≈ 1σ, p ≈ 0,3) | +0,033 ở top 20%, nhưng ngưỡng chọn sau khi xem số: không tin |

- **Kết luận cho AppWorld:**
  - Pool có candidate mạnh đúng nơi F yếu, và chỗ yếu đó ổn định.
  - Nhưng chỗ F yếu là chỗ F *trượt im lặng*: không có lỗi, không bế tắc, hành động không dao động. Mọi tín hiệu không cần
    nhãn đã thử đều không thấy nó.
  - Vì vậy, trong AppWorld, chọn theo bài hay theo trạng thái chưa có đường đi. Điểm nghẽn là thiếu tín hiệu, không phải
    thiếu candidate hay thiếu phép kiểm.
- **Còn mở:**
  - Chọn theo loại bài trên bộ trộn (I-42b; chờ B4 trộn chạy xong).
  - TB2: lỗi thường lộ ra (lệnh báo lỗi, test chạy được trong lượt), nên kiểu "leo thang khi có lỗi" có thể dùng được. Cần
    thêm dữ liệu nhánh rẽ (hiện chỉ có 10 trạng thái).
- **Vòng 37: thêm hai phép kiểm, rồi đóng hướng AppWorld.**
  - Bỏ phiếu đáp án giữa các candidate của pool trên BCP (30 bài val, 20 phiên bản; F có 5 lượt mỗi bài). So với bỏ phiếu
    giữa K lượt của chính F, cùng ngân sách: K = 3 được 0,374 so với 0,372; K = 5 được 0,375 so với 0,372; khớp mờ cho
    +0,002..+0,005. Lý do: hai lượt của F cho cùng đáp án (đã chuẩn hoá) chỉ 1% số lần, vì đáp án là câu tự do.
  - So hành động của F và của sửa đổi chuyên ở bước mới đầu tiên sau điểm rẽ, có hướng (đọc / ghi / kết thúc):
    - Ở mọi kiểu khác nhau, hiệu trung bình của sửa đổi chuyên đều âm (−0,29..−0,08).
    - Không kiểu nào khoanh được chỗ F yếu.
    - Ghi chú dữ liệu: ở đúng lần gọi rẽ, hành động được phát lại; hành động mới bắt đầu từ bước sau.
  - Theo luật dừng của Gemini (lợi ích ngoài mẫu < +0,02): **đóng hướng chọn trong một benchmark ở AppWorld.**
  - TB2: Gemini nhắc rằng không có sửa đổi nào đổi dấu (§42), nên có thấy lỗi cũng không có chuyên gia để chuyển sang.
- **Hướng còn lại, theo vòng 37:** I-42c trên bộ trộn, gọi là "pool thành phần thân chung và nhánh có cổng".
  - Pipeline giữ một thân chung cho mọi loại bài. Chỉ ở thành phần nào có tương tác âm giữa các loại bài (đã kiểm ghép cặp)
    thì mới mở pool nhiều candidate.
  - Chọn candidate từ chữ đề bài, không dùng nhãn benchmark.
  - Ba đối chứng bắt buộc, cùng bộ test:
    1. Thân F.
    2. F cộng sửa đổi bật cho mọi bài.
    3. I-42b (chọn cả harness theo nhóm), và nếu đủ ngân sách: ba lượt B4 riêng cho từng benchmark, tổng ngân sách bằng nhau.
  - I-42c phải hơn cả 1 và 2. Nó hơn 3 thì mới không bị coi là "nhận diện benchmark rồi chọn harness".
- **Cách viết kết quả âm:** pool có chuyên gia thật và chỗ F yếu ổn định, nhưng ở AppWorld F trượt im lặng, nên mọi tín
  hiệu không cần nhãn đều không thấy chỗ yếu. Pool theo bài chỉ dùng được khi khác biệt quan sát được từ đầu (bộ trộn),
  hoặc khi môi trường biến lỗi im lặng thành lỗi lộ ra. Gemini có nêu vài bài arXiv về "lỗi im lặng" của tác tử, nhưng
  chưa kiểm là có thật, chưa được trích.
- **Luật ghi trước cho mọi tín hiệu cấp bài sau này** (Gemini vòng 36):
  - Trên train, bỏ theo kịch bản, tương quan phải ≥ +0,25 thì mới được chạm val.
  - Chốt một ngưỡng duy nhất trên train.
  - Kiểm trên lượt val mới của F: chỉ chạy các bài bị bật, R = 5, kiểm chính xác ghép cặp. Nhận khi p ≤ 0,05, số bài thắng
    ≥ 3, số bài thua ≤ 1, và router hơn cả F lẫn bản bật cho mọi bài.

### I-42h. Pool theo nhóm trên bộ trộn: precondition đã tự định tuyến? (phản biện vòng 38, 2026-12-20)

Ba kiểm offline, không gọi model, trên lượt B4 trộn đang chạy (chỉ train/val):

| Kiểm | Dữ liệu | Kết quả |
|---|---|---|
| Xung đột giữa nhóm (bước 7a của I-42c) | 10 sửa đổi giữa lượt ở screen vòng 1–2; nhóm = cụm văn bản đề, k=3 trùng 3 benchmark | 1/10 xung đột theo luật cũ; nhưng sửa đổi đó chỉ thua 1 fork ở mỗi nhóm kia (dưới tung xu, xác suất ít nhất một ô 1-fork ra 0/1 là 75%). Không sửa đổi nào có W−L ≥ 2 ở một nhóm và ≤ −2 ở nhóm khác. 5/10 chỉ chạm 1 nhóm; 2 sửa đổi mạnh nhất chạm 2 nhóm và dương ở cả hai. |
| Chọn candidate theo benchmark | bake-off val, 7 candidate × 70 bài chung, 2 lượt/bài | tốt nhất một bản 0,571; trần theo nhóm 0,579; chọn trên nửa bài, chấm nửa kia: −0,021 [−0,086, +0,029]. |
| Xung đột nhóm × candidate, tách thành phần bước 0 (bài học, quy trình) và giữa lượt | như trên; kiểm hoán vị nhãn nhóm (5.000 lần), 12 kiểm | không kiểm nào qua sau hiệu chỉnh bội (p nhỏ nhất 0,038). Hai sửa đổi giữa lượt mạnh ở A (c6, c9) thấp hơn incumbent ở nhóm tìm kiếm −0,10; các lượt val riêng của c6 so với incumbent cùng hướng (−0,092, 8 bài kém / 2 bài hơn, p 0,12). Gợi ý nhưng chưa đủ. Bước 0 và giữa lượt không khác nhau. |
| Chọn bản theo đặc trưng tĩnh bước 0 trong một benchmark (cây độ sâu 1: độ dài, số chữ số, số câu, dấu phẩy, dấu hỏi) | AppWorld giai đoạn A, 6 bản × 50 bài × 2 lượt; 5-fold theo bài, 200 lần chia | trong mẫu +0,020; ngoài mẫu −0,042 [−0,080, +0,010]. Script `scripts/i42h_static.py`. |

Kết luận:
- Luật dừng 1 của Gemini thoả: với sửa đổi giữa lượt, precondition đã làm việc định tuyến; router nhóm thừa.
- Thành phần bước 0 cũng chưa thấy xung đột nhóm (70 bài, 2 lượt/bài).
- Đính chính (vòng 39): bản đầu của mục này đọc bake-off chỉ 1 lượt/bài (lượt thứ hai bị ghi đè khi gom) và gộp lượt val của hai harness khác nhau, nên kết luận "mốc incumbent lệch +0,2 ở nhóm tìm kiếm" là SAI. Với đủ 2 lượt, incumbent ở nhóm tìm kiếm 0,317, khớp các lượt val riêng của nó (0,283, 120 lượt). Câu C của vòng 39 dựa trên tiền đề sai này.
- Định tuyến bước 0 bằng đặc trưng tĩnh trong một benchmark: đóng (ngoài mẫu < +0,02).
- I-42c vẫn chạy khi có F (đã đăng ký trước, rẻ), nhưng thu hẹp theo vòng 38: chỉ xét sửa đổi KHÔNG vào F, qua `compose(e, F)`, dry-replay trên lượt lưu của F chạm ≥ max(3, ⌈0,1·n_g⌉) bài của nhóm g; chọn g* = argmax (W_g − 1,5·L_g) với sàn W−L ≥ 2 và W ≥ 3; tối đa 2 ứng viên/nhóm; nhận bằng cổng exact phân tầng (Bonferroni 0,033/M_g), kèm F + e* không cổng ở hai nhóm còn lại. Nếu không sửa đổi nào qua sàn thì dừng ở 0 lượt mới.
- Control rẻ cho "3 lượt B4 riêng cùng tổng ngân sách": dùng harness trung gian ở khoảng 1/3 ngân sách của 3 lượt B4 riêng đã có, ghép theo benchmark, 1 lượt chấm. Không hiệu chỉnh bằng công thức.
- I-42e offline (vòng 39): học cổng riêng cho từng sửa đổi từ 22 đặc trưng bước không nhãn, 866 cặp (sửa đổi, trạng thái fork), 18 sửa đổi, 199 trạng thái (A và C); ridge + hiệu ứng cố định theo sửa đổi, 5-fold theo bài × 50: lợi ích so với max(0, luôn bật) −0,007 [−0,010, −0,004].
- Vòng 39, Gemini: (A) pool biến thể precondition cho cùng một hành động chỉ thử nếu sửa đổi gốc qua kiểm đổi dấu trên train (q ≤ 0,10, A ≥ +0,03, ≥ 4 bài mỗi phía); proposer xem 2/3 bài train, 1/3 giữ kín; dừng ở 0 fork nếu không biến thể nào đạt trên phần giữ kín: giá trị dry-replay ≥ +0,03, rò sang phía âm ≤ 10%, Fisher p ≤ 0,05, chạm ≥ 3 bài. Hiện chưa có sửa đổi nào ở bộ trộn qua điều kiện kích hoạt này, nên chưa chạy. (B) Nhóm terminal: dừng hẳn định tuyến/pool (không có sửa đổi đổi dấu). Đoạn kết luận Gemini viết có hai số sai (p của sửa đổi đổi dấu ở A là q 0,045, không phải < 0,0001; và tiền đề "nhiễu mốc một lượt" đã bị đính chính), cần viết lại trước khi dùng.
- Vòng 40: Gemini đồng ý biến thể ngược "tắt theo nhóm" và viết lại đoạn kết luận chỉ bằng số đã kiểm (dùng được). Biến thể này đã được ghi trước vào `docs/luna_results.md` §41 (bổ sung vòng 38–40), chạy sau khi có F.
- F đã đông lạnh (= H0 + c7 ở khe vòng lặp agent). I-42c `--plan`: 0 ứng viên vì c6, c9 cùng khe với c7 (không ghép được); I-42c = F theo luật. Dạng "đổi biến thể của khe theo nhóm" có trần +0,008 trên bake-off val. Câu hỏi mở cho vòng 41: cho nhiều biến thể cùng khe cùng tồn tại, mỗi biến thể chỉ chạy khi precondition của nó bật (điều phối theo trạng thái), thay vì chọn một biến thể cho cả bài.
- Hệ quả cho ý tưởng gốc: "pool nhiều candidate cho một thành phần, chọn theo bài lúc infer" chỉ có giá trị khi khác biệt giữa bài quan sát được (trên bộ trộn: theo benchmark) VÀ precondition của sửa đổi chưa tự giới hạn phạm vi. Ở dữ liệu hiện có, cả hai điều kiện chưa cùng xảy ra.

### I-64. SLOT-NEST: nhiều biến thể cùng khe cùng tồn tại, mỗi cái chỉ chạy khi precondition của nó bật (phản biện vòng 41, 2026-12-20)

Dạng còn sống của ý tưởng "pool nhiều candidate cho một thành phần, chọn lúc infer": chọn theo TRẠNG THÁI bằng
precondition, không chọn theo bài.

- Vấn đề pipeline đo được: khi hai sửa đổi cùng khe (vd. cùng `agent_loop` hoặc cùng `tool_policy`), `compose` trả None,
  nên ứng viên mới chỉ được so "đứng riêng" (H0 + e) với incumbent, tức phải bỏ sửa đổi incumbent đang có. Đếm trên log:
  5 lần ở 4 lượt B4 (BCP b4v8: c4; TB2 b4v8, b4tb2v8j: c8, c3; bộ trộn: c6, c9). Cả 5 đều đã thắng ròng trên fork
  (net_on_forks 2..9) và đều thua incumbent ở bake-off khi đứng riêng (vd. bộ trộn: c6 0,557 và c9 0,548 so với 0,595
  điểm có trọng số).
- Ở lượt trộn đã đông lạnh: c6, c7, c9 là cả vòng lặp hoàn chỉnh, precondition nằm lẫn trong code, không tách cơ học
  được. Theo luật dừng 1 của Gemini: dừng, 0 lượt mới (không nhờ LLM viết lại, vì sẽ thành ứng viên khác).
- Đề xuất cho lượt pipeline sau (thay đổi pipeline, không sửa harness): pipeline đã có dạng lồng được là GUARD (I-18:
  model chỉ viết phản ứng, pipeline viết "ở đâu" quanh vòng lặp của incumbent, và `compose_guard` lồng được nhiều lớp),
  nhưng hiện chỉ áp cho thiết kế ở giai đoạn chữ ký (l1*). Mở rộng: mọi ứng viên khe `agent_loop` ở giai đoạn giả thuyết
  có precondition `when` đo được thì cũng dựng ở dạng GUARD; giữ dạng thay cả khe chỉ khi GUARD không biểu diễn được.
  Thứ tự lồng: biến thể đã vào F ở trong cùng (ưu tiên giữ hành vi của F).
- Kiểm offline trước khi chạy (0 lượt gọi), trên lượt val lưu của F: tỉ lệ chồng lấn trạng thái bật giữa biến thể mới
  và biến thể của F (Jaccard); dừng nếu > 0,50, hoặc chạm < 3 bài mới, hoặc không qua sàn khả kiểm I-58 (p_min > α/M,
  M ≤ 2).
- Luật nhận: như mọi ứng viên trên thân F: fork ghép cặp trên val tươi (2+2 rồi 4+4), exact phân tầng một phía, Holm
  qua M ≤ 2, α 0,05; sign-flip theo bài p ≤ 0,10 khi chạm ≥ 6 bài; veto hại bài đã giải (p ≤ 0,10) và veto token I-61.
- **Đã cài sau cờ `B4_SLOT_NEST` (mặc định tắt), 2026-12-20:**
  - (a) Trong `trial`: ứng viên giai đoạn giả thuyết có `when` đo được và `GD.spec` dựng được thì dựng ở dạng GUARD
    (chỉ khi B4_GUARD=1). Kiểm trên 10 ứng viên của lượt trộn: 8 dựng được (gồm c7, c1, c3, c4, c8, c10); c6 và c9
    KHÔNG (chúng thêm công cụ, "harness tool"/"composite tool", mà GUARD không thêm công cụ được).
  - (b) Trong `compose`: nếu vòng lặp của incumbent là các lớp GUARD bọc một vòng lặp mã tự do L, và ứng viên mã tự do
    được dựng trên L, thì ứng viên thay chỗ L, các lớp GUARD giữ nguyên bên ngoài (`compose_under_guards`).
  - Kiểm offline: với F hiện tại (c7 là vòng lặp mã tự do) ghép c6 vẫn trả None như cũ; với một incumbent có lớp GUARD
    bọc vòng lặp gốc, ghép c6 cho ra harness GUARD(c6) và qua cổng tĩnh.
  - Hệ quả cho lịch sử: nếu bật (a), c7 đã được dựng dạng GUARD, nên c6/c9 ghép được theo (b); các va chạm tool_policy
    (c3, c4, c8) thành GUARD nên lồng được. Cả 5 va chạm đều có đường ghép. Lợi ích thật chưa đo: cần một lượt B4 đầy
    đủ với cờ bật, so với lượt cùng cấu hình tắt cờ.
  - Rủi ro: dựng c7 dạng GUARD làm nó chỉ hành động ở chỗ `when` bật, có thể khác hành vi bản mã tự do đã thắng.
- **Vòng 42 (Gemini) và sửa cài đặt:** chuyển sang "lồng lười": không dựng GUARD mặc định (có thể làm yếu bản mã tự do
  khi không va chạm), chỉ khi bake-off gặp va chạm cùng khe. Đã sửa: bỏ (a) ở `trial`; thêm `nest_as_guard` ở bake-off
  (một lần gọi implementer GUARD của pipeline, không thử lại; hỏng thì về đường "đứng riêng" như cũ). Ghi `nested` vào
  log bake-off. Nhánh 2 của Gemini (dựng lại sửa đổi của incumbent thành GUARD để bọc ứng viên thêm công cụ, kèm cổng
  khớp hành vi ≥ 80%) CHƯA cài, nên c6/c9 của lượt trộn vẫn không cứu được.
- Thử thật 1 lần gọi (9router): ứng viên c3 của TB2 b4tb2v8j được dựng lại thành GUARD bọc vòng lặp của incumbent
  (c6_diagnostic_helper_call) và qua cổng tĩnh.
- **Ghi trước giao thức "lượt cứu" (trước mọi số fork của nó):** áp cho MỌI ứng viên trong các lượt B4 cũ thỏa cả hai:
  đã qua sàn screen của lượt đó và bị `compose = None` vì va chạm khe ở bake-off (danh sách `standalone` trong log):
  BCP b4v8 c4; TB2 b4tb2v8j c3, c8 (b4v8 TB2 trùng cùng hai ứng viên, chỉ tính một lần); trộn c6, c9.
  - Tầng 1 (0 fork): dựng lại bằng `nest_as_guard` trên incumbent đông lạnh; dry-replay trên lượt val lưu của incumbent:
    chạm ≥ 3 bài, qua sàn I-58 (p_min ≤ α/M), chồng lấn trạng thái bật với lớp GUARD có sẵn ≤ 0,50. Dừng cả nhánh nếu
    < 2 ứng viên qua.
  - Tầng 2: fork ghép cặp trên val TƯƠI của incumbent (đối chứng lấy mẫu mới, không dùng kết quả lưu), cổng exact I-49c,
    Holm qua M ứng viên cứu của từng lượt, α 0,05, veto hại 0,10, veto token I-61. Đóng nhánh nếu 0 ứng viên qua.
  - Tầng 3: chỉ lượt nào có ứng viên qua Tầng 2 mới chạy test, đúng 1 lần, xen kẽ cùng F của lượt đó. Báo là kiểm hồi tố
    (5 va chạm đã biết trước khi thiết kế I-64). Chỉ bật I-64 mặc định nếu test hơn F rõ và không vượt trần token.
- **Kết quả Tầng 1 (2026-12-20, `scripts/i64_rescue.py`, `results/i64/tier1.json`, 0 fork):** 2/5 qua, nhánh tiếp tục.
  - TB2 b4tb2v8j c8 và c3: dựng lại thành GUARD bọc vòng lặp của incumbent, qua cổng tĩnh; dry-replay trên 40 lượt val
    lưu (33 tái hiện đúng): mỗi cái chạm 12 lượt / 5 bài, p_min 0,0002 ≤ 0,025. Hai cái chạm đúng cùng 12 lượt, nên gần
    như cùng chỗ kích hoạt; ở Tầng 2 chúng gần trùng nhau.
  - BCP b4v8 c4: dựng được nhưng chạm 0/150 lượt (điều kiện không bao giờ bật trên lượt của incumbent): trượt.
  - Trộn c6, c9: không dựng được dạng GUARD (thêm công cụ; nhánh 2 chưa cài): trượt.
  - Tầng 2 cần lượt val TƯƠI của incumbent TB2 (20 bài) và fork tại 5 bài chạm, tức phải kéo image val TB2 (đĩa còn
    khoảng 7 GB, container TB2 hay phình). Chưa chạy.
- **Kết quả Tầng 2 (2026-12-21, `scripts/i64_tier2.py`, `results/i64/tier2.json`):** 0/2 qua, ĐÓNG nhánh cứu
  theo luật ghi trước; Tầng 3 không chạy, `B4_SLOT_NEST` giữ tắt mặc định.
  - Mỗi bài val TB2: 4 lượt F tươi; fork tại các lượt bị chạm (11 lượt / 11 tầng), đối chứng lấy mẫu mới từ cùng điểm.
  - c8: fork 5/22 so với đối chứng 6/22, dừng sau lần nhìn 1; p 0,917, D −0,013, veto hại [1,3,0,875], token ×1,10.
  - c3: qua lần nhìn 1, lần nhìn 2 fork 15/43 so với đối chứng 14/44; thắng/thua theo tầng 7/7; p 0,367, D +0,013,
    token ×1,10. Không qua Holm (α 0,025).
  - Đọc: hai ứng viên thắng fork lúc chạy B4 gốc, khi lồng dưới dạng GUARD trên F thì gần như trung tính. "Tranh khe"
    là nút thật về cơ chế (đã gỡ được), nhưng trên dữ liệu hiện có nó không che giấu lợi ích đo được nào.
- Cách nói trung thực (Gemini): về thực thi đây là `compose` có cấu trúc cho nhiều biến thể cùng khe, không phải bộ
  định tuyến mới. Phần đóng góp là chỉ ra và gỡ nút "tranh khe" đã loại 5 ứng viên thắng fork.

### I-65. Trần độ phủ của pool: nhiễu hay chuyên môn hoá? (phản biện vòng 43, 2026-12-21, 0 lượt gọi)

- Câu hỏi: biến thiên theo bài giữa các candidate là chuyên môn hoá thật hay nhiễu lấy mẫu? Và nếu chọn hoàn hảo giữa
  F và một candidate v ở cùng 2 lần chạy, hơn được bao nhiêu so với chạy F hai lần rồi chọn?
- Cách đo (`scripts/i65_cover.py`, dữ liệu val/train đã lưu, ≥ 2 lượt mỗi ô):
  - ICC_spec = σ²(bài×phiên bản) / (σ²(bài×phiên bản) + σ²(lượt)), σ² tương tác lấy từ tích chéo phần dư lượt 1 × lượt 2.
  - D_cov(v) = pass@2(F, v) − pass@2(F, F) trên giải được (0/1): trần của mọi bộ chọn giữa {F, v} ở 2× compute.
- Luật ghi trước (Gemini vòng 43): nếu mọi v có D_cov < +0,03 thì chỉ được thử 1 vòng proposer nhắm bài F trượt; nếu
  bản mới vẫn D_cov < +0,03 trên val tươi thì dừng hướng pool + bộ chọn.
- Kết quả:

| Dữ liệu | bài × bản | ICC_spec | ICC trên hiệu so với F | pass@1(F) → pass@2(F,F) | D_cov lớn nhất |
|---|---|---|---|---|---|
| Bộ trộn, bake-off val | 70 × 7 | 0,044 | 0,023 | 0,507 → 0,600 | +0,007 [−0,025, +0,039] |
| AppWorld giai đoạn A (train) | 50 × 6 | 0,010 | 0,000 | 0,770 → 0,900 | +0,010 [−0,035, +0,065] |
| TB2 b4tb2v8j, bake-off val | 10 × 11 | 0,000 | 0,000 | 0,500 → 0,700 | +0,025 [−0,050, +0,125] (1 bài lên, 1 xuống) |

- Đọc: dưới 5% biến thiên theo bài là thật; chạy lại chính F một lần nữa đã mở trần +0,09..+0,20, còn thay lần chạy thứ
  hai bằng candidate khác chỉ thêm tối đa +0,007..+0,025 (khoảng tin cậy chứa 0). Với pool hiện có, mọi bộ chọn theo
  bài đều bị chặn bởi trần này: lợi ích của "chọn" gần như hoàn toàn là lợi ích của "chạy thêm lần nữa".

- **Vòng 44 (Gemini):** dữ liệu đủ để đóng hướng "pool nhiều candidate + bộ chọn theo bài" trên các benchmark này.
  Lý do: muốn Pool-Bo2 thắng Self-Bo2 (F chạy 2 lần cùng bộ chọn) ≥ +0,03 sau sai số bộ chọn, cần một bản có trần
  D_cov khoảng +0,05..+0,06, gấp 5–8 lần bản tốt nhất trong 24 bản đã có. Còn một thí nghiệm "chốt sổ" tuỳ chọn, ghi
  trước nếu chạy: trên bộ trộn, proposer chỉ nhìn bài train F trượt 2/2 lượt, sinh K = 6 ứng viên (token ≤ 1,15× F);
  Luật dừng 1: không bản nào có D_cov train ≥ +0,05 và ≥ 4 bài F-trượt giải được 2/2 thì dừng (0 lượt val); Luật dừng 2:
  tối đa M = 2 bản, 3 lượt val tươi × 70 bài cùng F, cần D_cov val ≥ +0,04, cận dưới bootstrap 97,5% > 0, token ≤ 1,15×
  F; chỉ khi qua mới dựng bộ chọn và so Pool-Bo2 với Self-Bo2.
- Ghi nhận phụ (cả Gemini và tôi đồng ý): "chạy lại chính F khi một bộ kiểm báo thất bại" có trần +0,09..+0,20 nhưng là
  ý tưởng khác (tăng compute lúc test cho một harness đơn), không gắn nhãn "pool chọn theo bài".

- **Kiểm tiền đề cho thí nghiệm chốt sổ (vòng 45, 0 lượt):** F có 2 lượt train trên 138 bài; F trượt cả 2/2 ở 62 bài
  (tìm kiếm 35, terminal 20, AppWorld 7). Chạy lại chính F trên các bài đó giải 7/108 lượt (6,5%: lượt incumbent 4/90,
  lượt screen 3/18). Các ứng viên khác của cùng lượt B4 trên cùng tập bài giải 5/117 (4,3%). Tức ứng viên khác không
  giải bài F trượt nhiều hơn F chạy lại. Luật dừng 1 ở vòng 44 thiếu nhánh đối chứng F chạy lại (bỏ qua hồi quy về trung
  bình, nền ≈ +0,03 D_cov); Gemini nhận lỗi. Luật sửa (nếu chạy): thêm nhánh F chạy lại xen kẽ, exact theo bài ghép cặp,
  Holm qua K = 6, hiệu tỉ lệ giải ≥ +0,06, ≥ 4 bài v giải 2/2 mà F chạy lại 0/2; bỏ nhóm terminal (588 lượt thay 868).
- **Vòng 45 (Gemini): khuyến nghị đóng hướng ở 0 lượt** (xác suất tiên nghiệm qua luật mới ≈ 5%). Đoạn kết luận cho
  báo cáo (số đã đối chiếu với tài liệu này) lưu ở phần ghi chú phiên; phạm vi: 3 benchmark, 1 mô hình nền mức suy luận
  thấp, pool sinh bởi pipeline tối ưu trung bình.

- **Vòng 46: phản biện ngược trước khi đóng.** Gemini: (B) sinh theo cụm lỗi rồi chọn ở bước 0 đã bị bác (đoán bài trượt
  ở bước 0 còn thất bại); (C) còn kẽ hở ngoài phạm vi 3 benchmark; (A) "tương tác theo thành phần bị triệt tiêu khi gộp
  cả harness" cần kiểm trong từng khe.
- **Kiểm (A), 0 lượt (`scripts/i65_fork_icc.py`):** dùng fork FEC đã lưu, hai fork độc lập k0, k1 của cùng ứng viên tại
  cùng trạng thái; nguồn được ≥ 2 ứng viên cùng khe vòng lặp agent fork; tích chéo phần dư giữa hai nửa, null hoán vị.

| Lượt | trạng thái × ứng viên | σ² tương tác (p hoán vị) | ICC | chọn theo trạng thái bằng 1 fork, chấm fork kia, trừ ứng viên tốt nhất |
|---|---|---|---|---|
| Bộ trộn | 88 × 5 (195 ô) | +0,013 (0,030) | 0,24 | −0,006 |
| AppWorld b4v8g (g2, g3 trùng dữ liệu) | 148 × 3 (315 ô) | +0,030 (< 0,001) | 0,21 | +0,041 |
| AppWorld b4v8i | 154 × 4 (346 ô) | +0,026 (0,001) | 0,18 | +0,055 |
| AppWorld b4v8 | 148 × 3 (444 ô) | +0,002 (0,26) | 0,10 | 0,000 |
| TB2 b4tb2v8j / v9 | 19 × 4 / 39 × 9 | ≤ 0 (0,83) | 0 | − / −0,026 |

- Đọc: khác với mức cả bài (ICC ≤ 0,044), ở mức TRẠNG THÁI trong một khe có tương tác thật trên AppWorld (và yếu ở bộ
  trộn): ở cùng một điểm rẽ, ứng viên này hợp hơn ứng viên kia, lặp lại giữa hai fork độc lập. Trần chọn đúng theo trạng
  thái (cần biết kết quả 1 fork ở chính trạng thái đó, nên chưa triển khai được) khoảng +0,04..+0,055 trên các điểm rẽ.
  Nhưng I-42e (vòng 39) đã thử học bộ chọn này từ 22 đặc trưng bước không nhãn: −0,007 [−0,010, −0,004]. Vậy (A) sống
  ở dạng "có tương tác theo trạng thái", chết ở dạng "đoán được bằng đặc trưng bước rẻ".

- **Vòng 47 (Gemini) và kiểm độ vững, 0 lượt:**
  - Tính đều theo bài (27 bài AppWorld): chọn theo trạng thái hơn ứng viên tốt nhất +0,043 [−0,006, +0,108], hơn đối
    chứng F +0,047 [−0,010, +0,118]. Ở mức trạng thái p < 0,001, nhưng ở mức bài khoảng tin cậy chứa 0 (giả lặp:
    148 trạng thái chỉ từ 27 bài).
  - Bỏ từng ứng viên: toàn bộ tín hiệu đến từ một cặp cùng khe, l1b (trung bình 0,611, tức hại so với đối chứng 0,794)
    và l1b3 (0,797). l1b chỉ hợp ở 4 bài, l1b3 ở 20 bài. Đây đúng là "ngoại lệ đổi dấu" đã biết (một sửa đổi hại trung
    bình nhưng giúp vài bài), không phải hai bản tốt bổ trợ nhau. Bộ trộn so với đối chứng F: −0,014.
- **I-66 PAIRWISE-WHEN (pool {A, B} trong một khe, bộ chọn theo trạng thái là precondition `when` do pipeline viết):**
  - Luật ghi trước (Gemini vòng 47): Cổng 0 (≥ 20 trạng thái bất đồng trên ≥ 10 bài, ≥ 4 bài mỗi phía, trần ≥ +0,03 so
    với max(A, B) và F): cặp l1b/l1b3 qua sát nút (87 trạng thái bất đồng trên 25 bài, 4/20 bài). Cổng 1: cross-fit 5
    fold theo bài, `when` ≤ 2 mệnh đề; đóng nếu lợi ích ngoài mẫu < +0,025 hoặc cận dưới ≤ 0.
  - Thay vì hỏi proposer, `scripts/i66_pairwise_when.py` duyệt HẾT lớp `when` của pipeline (mọi ngưỡng một đặc trưng
    bước, và and/or của 25 ngưỡng tốt nhất trên fold train), nên là cận trên cho proposer trong cùng lớp.
  - Kết quả (5 fold theo bài × 50 lần): −0,014 [−0,035, +0,006] so với bản tốt hơn của cặp. **Đóng I-66 ở 0 fork.**
- Tổng kết (A): có tương tác trạng thái × ứng viên trong một khe, nhưng nó chỉ là một ngoại lệ đã biết, và không lớp
  bộ chọn rẻ nào (ridge 22 đặc trưng: −0,007; mọi `when` ≤ 2 mệnh đề: −0,014) đoán được nó ngoài mẫu.

- **Vòng 48 (Gemini):** hai lỗ hổng của "duyệt hết lớp" (quá khớp do duyệt nhiều; bỏ sót phi tuyến/tỉ số); đề xuất
  bịt bằng AUC ngoài mẫu từng đặc trưng, logistic L1 và GBDT nông. Mở rộng `when` sang nội dung quan sát: không nên (đã
  thử TF-IDF ở vòng 37: −0,003; chỉ 4 bài dương). Chỉ mở lại khi có cặp mới ≥ 8 bài mỗi phía trên train.
- **Kiểm bịt (`i66_pairwise_when.py --ml`, 22 đặc trưng + 2 tỉ số, 5 fold theo bài × 20):** AUC ngoài mẫu tốt nhất
  history_chars 0,72, reply_chars 0,70 (2 đặc trưng ≥ 0,65; chấm trên trạng thái nên còn giả lặp theo bài); nhưng lợi
  ích chọn: logistic L1 +0,000 (luôn về bản tốt hơn), GBDT độ sâu 2 −0,026. Có tín hiệu xếp hạng yếu, nhưng không đủ để
  bù việc chọn nhầm l1b (hại trung bình) ở 20 bài nghiêng l1b3. Giữ kết luận: I-66 đóng.

### I-67. Thí nghiệm chốt sổ cho ý tưởng pool: proposer nhắm độ phủ (bắt đầu 2026-12-21, ghi trước mọi số)

- Lý do chạy: mục tiêu hiện tại của người dùng là tiếp tục cải tiến ý tưởng pool; đây là bước ghi trước duy nhất còn
  lại (vòng 44–45). Chi phí $0 (cùng đường gọi model như các lượt gần đây), chỉ dùng train.
- Thay đổi pipeline (không sửa harness): một vòng proposer của B4 từ F đông lạnh của lượt trộn, ngữ cảnh lấy từ 200 lượt
  train của F ở nhóm tìm kiếm + AppWorld, digests/báo cáo lỗi từ các lượt của 42 bài F trượt 2/2 (tìm kiếm 35, AppWorld
  7), kèm một dòng nói rõ tiêu chí: chỉ tính số bài trong 42 bài đó được giải, so với F chạy lại; bản mới dùng làm phương
  án thay thế cho F, không thay F. Proposer viết precondition + mã như thường; K = 6 bản; mỗi bản tối đa IMPL_TRIES lần
  qua cổng tĩnh. Không duyệt lại bằng tay. Phạm vi thu hẹp: bỏ nhóm terminal (theo vòng 45).
- Chạy: F (chạy lại) và mọi bản dựng được, 2 lượt × 42 bài, xen kẽ thứ tự nhánh giữa hai lượt (`scripts/i67_cover.py`).
- Luật dừng 1: mỗi bản, exact một phía phân tầng theo bài (bản vs F chạy lại), Holm qua K, α 0,05, VÀ hiệu tỉ lệ giải
  ≥ +0,06, VÀ ≥ 4 bài bản giải 2/2 mà F chạy lại 0/2. Không bản nào qua thì đóng hướng pool (0 lượt val). Có bản qua:
  tối đa M = 2 bản, 3 lượt val tươi × bài val của hai nhóm cùng F, cần D_cov val ≥ +0,04, cận dưới bootstrap 97,5% > 0,
  token ≤ 1,15× F; chỉ khi qua mới dựng bộ chọn và so Pool-Bo2 với Self-Bo2.

### I-26b. Nhận sửa đổi có tính chi phí, không tự đặt giá token (gợi ý của Gemini, vòng 9; cho vòng chạy sau)

Điểm yếu đã biết (§37.10): B4 tốn khoảng 3,4 lần token so với baseline mạnh nhất ở AppWorld, vì các cổng nhận chỉ xét tỉ
lệ giải. Mỗi lần nhận một sửa đổi tốn thêm vài chục phần trăm, cộng dồn qua nhiều vòng; còn sửa đổi giúp rẻ hơn thì
không bao giờ được nhận.
- (a) Nhận cả sửa đổi rẻ hơn ≥ 10% mà tỉ lệ giải không kém hơn có ý nghĩa (phép kiểm không kém hơn trên nhánh rẽ ghép
  cặp). Khi tỉa, bỏ thành phần nào bớt được ≥ 10% token mà không mất tỉ lệ giải có ý nghĩa.
- (b) Sửa đổi tốn thêm gấp m lần phải thắng mức mà chính F đạt được nếu dùng số token đó để chạy lại, ước từ tỉ lệ
  giải từng bài của F trên val: 1 − (1 − p)^m. Lưu ý của tôi: công thức này giả định biết lần chạy lại nào đúng, nên
  là cận trên, quá khắt khe với bài không tự kiểm được đáp án. Còn phải phản biện thêm.
- **Sau vòng 10:** bỏ (b) vì đó là "chạy lại và biết lần nào đúng", cả ba benchmark đều không có cách kiểm đáp án lúc
  chạy. So với "F được cho thêm token" cũng không dùng được: tăng giới hạn bước vô ích khi F tự dừng sớm, còn chọn giữa
  nhiều lần chạy thì cần viết tay một câu nhắc chấm điểm (trái luật). Hướng chọn: giữ một tập Pareto (tỉ lệ giải, token)
  trên val. Nhận cả sửa đổi rẻ hơn ≥ 10% mà điểm val không giảm. Để chọn một harness chính: bắt đầu từ bản chính xác
  nhất, lần lượt bỏ thành phần tốn token nhất nếu bỏ đi bớt ≥ 10% token mà điểm val không giảm. Không dùng luật "bản rẻ
  nhất không kém có ý nghĩa": với 10–30 bài val, kém 6–10 điểm vẫn "không có ý nghĩa", nên luật đó sẽ quay về H0.
- **Sau vòng 11, luật nhận một sửa đổi giúp rẻ hơn (trên các cặp nhánh rẽ ghép cặp):**
  - Không tính phần tiết kiệm ở cặp bị kém đi (đang giải thành không giải). Nhờ vậy sửa đổi "bỏ cuộc sớm" không được
    cộng điểm tiết kiệm.
  - Chi phí: kiểm hoán vị lật dấu theo bài, một phía, trên phần tiết kiệm hợp lệ, p ≤ 0,05 / M, và tiết kiệm ≥ 5% toàn
    harness.
  - Tỉ lệ giải: số cặp lên ≥ số cặp xuống; số cặp xuống ≤ 1 (= 0 khi bộ chỉ có 10 bài val); cận dưới 95% của thay đổi
    tỉ lệ giải > −δ. δ = 0,2 × (điểm val của F − điểm val của H0), tức giữ ít nhất 80% phần F đã thắng H0 (quy ước
    quen dùng trong kiểm không kém hơn; vẫn là một con số chọn trước, ghi rõ). Lưu ý: với N cặp tổng cộng, cận dưới
    không thể tốt hơn khoảng −3/N, nên cần đủ lượt để 3/N < δ.
- **Khi tỉa lần lượt:** so với bản chưa tỉa cố định (không chỉ với bước trước) và dừng khi tổng thay đổi < 0 hoặc cận
  dưới ≤ −δ; Bonferroni theo số thành phần đã thử; phát lại khô lại sau mỗi lần bỏ; cuối cùng kiểm lại một lần trên val
  mới. Giới hạn đã biết: không bắt được cặp thành phần chỉ thừa khi đi cùng nhau.
- **Câu nói điểm mới (Gemini đồng ý là công bằng):** chi phí kiểm chứng mỗi sửa đổi tỉ lệ với vùng nó chạm, cho cả tỉ lệ
  giải lẫn chi phí. Phải nói "mỗi sửa đổi", không nói tổng ngân sách tìm kiếm (tổng của B4 vẫn cao hơn baseline).
- Trên test (lần sau): vẽ đường tỉ lệ giải theo token cho H0, bản đã tỉa, bản chính xác nhất, B1–B3, và H0 với mức suy
  nghĩ cao hơn, để biết B4 có hơn việc chỉ cho model nghĩ nhiều hơn không.
- Không đổi cấu hình của B4 trộn đang chạy; chỉ dùng cho lần chạy sau.

### Công trình gần nhất (Gemini nêu, đã tra arXiv có thật, 2026-12-18; chưa đọc toàn văn)

- Meta-Harness (2603.28052), VERSE (2610.02616): sửa harness rồi chạy lại cả lượt; VERSE có phát lại lỗi để chẩn đoán.
- Causal Agent Replay (2606.08275), AgenTracer, Who&When: phát lại phản thực tế để tìm bước gây lỗi, không dùng làm
  phép kiểm chấp nhận sửa đổi.
- The Replay Gap (2608.08239): nhánh rẽ có đối chứng, nhưng để kiểm bộ đánh giá bộ chuyển model.
- Đã đọc tóm tắt và phần phương pháp (2026-12-18):
  - Causal Improvement Graph (2610.05039): đồ thị bằng chứng, giả thuyết, can thiệp, kết quả thay cho lịch sử trong
    prompt. Nhãn kết quả chỉ dẫn hướng lập kế hoạch; harness cuối chọn theo điểm val. Trung bình 5 lần chạy, không có
    phép kiểm thống kê, tác giả tự nói chênh lệch cỡ 1–2 điểm so với độ lệch cỡ 1 điểm. Có AppWorld và TB2.
  - HarnessEvolve (2609.00829): so lượt lỗi với lượt mẫu đúng làm sẵn bằng đáp án (cần đáp án), tìm bước lệch đầu tiên,
    gom lỗi theo nguyên nhân, cổng chặn rò đáp án, cổng nhận: không giảm trên lô 40 bài hiện tại và giảm ≤ 2,5 điểm trên
    2 lô trước. Mỗi ô chỉ một con số, không có độ dao động.
  - Rethinking the Evaluation (2607.12227): bài phê bình. Cùng ngân sách, lấy mẫu song song K=5 (84,8) và sửa tuần tự
    (83,1) hơn tiến hoá harness (73,0) trên TB 2.1; trên bài giữ lại, tiến hoá harness gần như không tăng.
- Khác biệt của B4: bước lệch của B4 không cần đáp án hay lượt mẫu (so cùng một lượt đã lưu dưới harness cũ và mới);
  quyết định nhận dựa trên cặp nhánh sửa đổi và nhánh đối chứng từ cùng một điểm, có phép kiểm, không dựa trên điểm val
  trung bình. Bài (2607.12227) là mối đe doạ trực tiếp: cần một nhánh cùng ngân sách trên test (đang hỏi Gemini vòng 12).
- Điểm khác của B4 cần giữ khi viết: mỗi sửa đổi chỉ được đánh giá bằng nhánh rẽ ghép cặp từ bước đầu tiên nó gửi
  khác, có nhánh đối chứng và ngưỡng hiệu chỉnh theo null.

### I-48 SUFFIX-JUDGE (ý của B), kiểm offline trên dữ liệu TB2 của A (2026-12-17): **không qua luật giữ của B**

Script của B (`scripts/suffix_judge.py`, từ 24f3d7d), luật giữ B ghi trước trong B-0111: (i) tỉ lệ hoà gộp giảm ≥ 0,20
tuyệt đối so với chấm cả lượt trên chính các cặp đó; (ii) null cân với từng thước đo (|đúng hướng − ngược hướng| < 3 và
p > 0,2). Dữ liệu: các ứng viên `mode:` của b4tb2v8j (c1, c4, c10) và b4tb2v9 (c3, c5), tối đa 32 cặp mỗi lần dựng,
24 cặp null mỗi thước đo. Khoảng 500 lần chấm, không chạy agent.

- b4tb2v8j (cùng cặp cho cả hai cách chấm): hoà 27/30 = 0,90 khi chấm phần sau chỗ rẽ, so với 29/30 = 0,97 khi chấm cả
  lượt. Giảm 0,07.
- b4tb2v9: hoà 43/61 = 0,70 (phần sau chỗ rẽ), so với 23/26 = 0,88 (cả lượt; bộ nhớ đệm chỉ có 26 cặp). Gộp hai run,
  kể cả khi số cặp không trùng: giảm khoảng 0,16. Dưới 0,20 → (i) không đạt.
- Null: `unvalidated_heuristic_revision` trên b4tb2v8j cho 0 đúng hướng / 6 ngược hướng → (ii) không đạt.
- Ở những cặp không hoà, không ứng viên nào nghiêng về hướng dự đoán (ví dụ c3: 2 đúng / 5 ngược; c5: 4 / 5). Trên dữ
  liệu của A, các kết luận INEFFECTIVE của ứng viên `mode:` không phải do thước đo mù với phần sau chỗ rẽ: code thật sự
  không làm đổi hành vi.
- Chỉ có 1–3/32 lượt gốc mắc lỗi *chỉ* ở trước chỗ rẽ, nên cơ chế "hoà do dựng phép đo" mà B nghi ngờ hiếm trên dữ liệu
  này.

Kết luận: không bật I-48 ở lượt TB2 kế tiếp của A. Chờ số của B trên b4B8/b4B1.

### I-49 EXACT-FEC: quyết định của FEC bằng kiểm dấu chính xác trên cặp ghép 1:1 (2026-12-18, cho lượt sau)

- Vấn đề (đo ở §43): FEC dùng phép z trên hiệu "trung bình 4 nhánh sửa trừ 1 nhánh đối chứng". Khi chỉ vài điểm rẽ có
  kết quả khác nhau, phép z hơi lỏng (nhận nhầm tới 0,15 ở mức danh nghĩa 0,10). Hiệu đó cũng không đối xứng khi không có
  tác dụng (4 nhánh so với 1 nhánh ở điểm rẽ hay giải được cho dấu âm nhiều hơn dấu dương), nên không dùng kiểm dấu trên nó được.
- Đổi trong pipeline: mỗi điểm rẽ chạy k nhánh sửa và k nhánh đối chứng, ghép 1:1, rồi kiểm dấu chính xác một phía trên các
  cặp khác kết quả, ở mức 0,10 / số sửa đổi được chấm. Trong mô phỏng §43: nhận nhầm 0,04–0,07, nhận ra +2 điểm 0,70–0,97
  (FEC z hiện tại: 0,52–0,89).
- Chi phí: thêm k − 1 nhánh đối chứng mỗi điểm rẽ. Có thể dùng chung nhánh đối chứng giữa các sửa đổi rẽ cùng chỗ (như
  B4_FEC_POOL đang làm).
- Không chạm harness; chỉ đổi luật nhận. Kiểm trước bằng `scripts/sham_rules.py` với k = 2 để xem có giữ được độ nhạy không.
- Cập nhật sau §43b (cùng tập bài, chi phí đo thật): kiểm dấu cặp 1:1 nhận nhầm 0,06, nhận ra +2 điểm 0,72; FEC z 0,10 và
  0,57; lật dấu theo điểm rẽ 0,05 và 0,65. Giữ kiểm dấu cặp; dùng lật dấu theo điểm rẽ nếu thấy tác dụng đổi dấu giữa các
  điểm rẽ (cảnh báo của Gemini vòng 14).
- Cập nhật sau §43d (vòng 16):
  - Thay kiểm dấu cặp bằng phép kiểm chính xác phân tầng (Cochran-Mantel-Haenszel chính xác). Mạnh ngang hoặc hơn chút,
    không phụ thuộc cách ghép, dùng được số nhánh đối chứng khác số nhánh sửa (nên dùng được cả nhánh đối chứng đã lưu).
  - Giữ 4 nhánh mỗi bên. Nhiều nhánh hơn làm tăng nhận nhầm khi sửa đổi chỉ ăn may trên vài bài val.
  - Xếp hạng theo tác dụng trên toàn bộ lượt val. Kiểm "làm hỏng bài đang giải được" giữ mức 0,10, không chia.
  - Chưa chốt: có thêm kiểm theo bài hay không. Kiểm theo bài giữ đúng mức nhưng mất độ nhạy ở sửa đổi chạm ≤ 4 bài.
- Cập nhật sau §43e (vòng 17):
  - Không thêm kiểm theo bài. Phép kiểm chỉ tuyên bố "có lợi thật trên các bài val này"; bộ test giữ quyết định cuối.
  - Chia mức theo Holm.
  - Chọn nhánh rẽ hay chạy lại cả lượt bằng độ lệch chuẩn ở cùng chi phí, ước từ dữ liệu đã lưu (`cost_x_var` trong
    `scripts/sham_same_pop.py`), thay cho ngưỡng "chạm quá nhiều" cố định.
- Đã cài (2026-12-19), nhánh `claude-2/i49-exact`, tắt mặc định. Chưa gộp vào nhánh đang chạy; gộp khi các lượt chạy hiện
  tại xong.
  - Cờ: `B4_FEC_EXACT=1` (phép kiểm chính xác trên kết quả giải/không giải, Holm, kiểm "làm hỏng bài đang giải được" ở mức
    `B4_FEC_HARM`, không chia); `B4_FEC_CTRL_K=4` (số nhánh đối chứng mỗi điểm rẽ).
  - Bên đối chứng ở một điểm rẽ gồm: kết quả của lượt đã lưu, mọi nhánh đối chứng mà bất kỳ sửa đổi nào rẽ ở cùng lần gọi của
    cùng lượt đã lưu, và các nhánh đối chứng thêm. Kiểm "làm hỏng" bỏ kết quả lượt đã lưu ra, vì chính kết quả đó dùng để chọn
    lượt.
  - Kiểm `tests/test_b4_fec.py` (12 kiểm).
- Phát lại trên bản ghi FEC đã lưu (`scripts/i49_replay.py` trên nhánh đó, chỉ đếm):
  - AppWorld, 12 sửa đổi khác nhau: phép z nhận 3, phép chính xác nhận 1. Phép chính xác bác 1 sửa đổi có hại (z cũng bác).
  - Hai sửa đổi z nhận mà phép chính xác không nhận: nhánh sửa giải 6/50, đối chứng 0/25. Chỉ có 1 đối chứng mỗi điểm rẽ
    (kết quả lượt đã lưu), và chỉ 5 điểm rẽ cho kết quả khác. Phép chính xác cho p = 0,066, trên mức 0,033 (0,10 chia 3).
    Phép z coi 5 điểm rẽ đó là bằng chứng chắc hơn mức thật.
  - TB2 12, BCP 3 sửa đổi: cả hai phép đều bác hết.
  - Vì vậy I-49 cần nhiều nhánh đối chứng mỗi điểm rẽ (`B4_FEC_CTRL_K`); chỉ dùng kết quả lượt đã lưu thì quá yếu.

### I-51 MISS-TRACE: dò dòng code trên đúng các lượt sửa đổi bỏ lỡ (2026-12-19, cho lượt sau; vòng 18)

- Điều kiện chạy được (precondition): sửa đổi có điều kiện đo được (`when`). Lượt chạy mà điều kiện đúng và yêu cầu gửi model
  không đổi chiếm phần lớn số lượt điều kiện đúng (thông báo "quá hẹp" của `reach_gap`).
- Hành động: phát lại đúng các lượt đó dưới sửa đổi với `line_trace` (đã có, đang chỉ dùng khi sửa đổi không đổi gì). Báo
  người viết dòng nào không chạy, hàm nào không được gọi, hoặc "mọi dòng đều chạy nhưng không đến được yêu cầu". Không báo
  chỉ tiêu % (Gemini: chỉ tiêu dẫn tới chèn chữ thừa).
- Chi phí: không gọi model. Chỉ đổi phản hồi cho bước dựng sửa đổi, không chạm harness.

### I-52 SPLIT-REFINE: học lại điều kiện của sửa đổi từ kết quả nhánh rẽ, chấm trên nửa còn lại (2026-12-19; vòng 18)

- Điều kiện: sửa đổi chưa kết luận hoặc có hại; nửa học có ≥ 8 điểm rẽ thắng và ≥ 8 điểm thua, mỗi bên ≥ 4 bài.
- Hành động: tìm điều kiện ngắn trên đặc trưng sẵn có của lượt chạy tách điểm thắng khỏi điểm thua; thu hẹp sửa đổi; chấm
  bằng nhánh rẽ mới trên nửa lượt còn lại (chia theo bài), phép kiểm chính xác của I-49.
- Dữ liệu hiện có: chỉ 1 sửa đổi khác nhau đạt ngưỡng (§43f). Làm sau I-49 và I-51.

### I-49b SHARED-CTRL: số nhánh đối chứng chung theo số sửa đổi rẽ cùng chỗ (2026-12-19; vòng 19)

- Điều kiện chạy được: phát lại khô cho biết m_s, số sửa đổi được chấm rẽ ở cùng lần gọi của cùng lượt đã lưu.
- Hành động: rẽ chung ⌈√m_s × k⌉ nhánh đối chứng ở điểm đó, thay cho k nhánh đối chứng riêng cho mỗi sửa đổi. Mỗi sửa đổi vẫn
  rẽ k nhánh sửa.
- Phép kiểm vẫn chính xác, vì số nhánh chỉ phụ thuộc phát lại khô.
- Mức có ích: AppWorld 70%, TB2 58% điểm rẽ có ≥ 2 sửa đổi rẽ cùng chỗ; BCP 0% (§43g).

### I-49c TASK-GATE: thêm kiểm đảo dấu theo bài trên các bài bị chạm (2026-12-19; vòng 22, đã cài trên nhánh I-49)

- Điều kiện chạy được: phép kiểm chính xác (I-49) cho qua theo Holm, và sửa đổi chạm ≥ 6 bài val (có lượt rẽ so được).
- Hành động: tính tổng (trung bình nhánh sửa − trung bình đối chứng) của mỗi bài bị chạm. Kiểm đảo dấu một phía trên các tổng
  đó ở α = 0,10 không chia. Không qua thì không nhận.
- Mô phỏng (§43l): giữ độ nhạy khi chấm 8 sửa đổi (0,922). Với sửa đổi rộng, "lợi riêng vài bài" giảm từ 0,24 xuống 0,09.
  Mất 0,10 độ nhạy khi chỉ chấm 1 sửa đổi rộng.
- Cờ `B4_FEC_TASKGATE`, `B4_FEC_TASK_MIN`. Dùng cùng I-49 trong lượt B4 gọn.

### I-53 TRAIN-BREADTH: sửa đổi phải đổi yêu cầu trên ≥ 3 bài train rồi mới lên val (2026-12-19; vòng 21)

- Điều kiện chạy được: phát lại khô trên các lượt train đã lưu cho biết, với mỗi sửa đổi, những bài train mà yêu cầu gửi model
  bị đổi.
- Hành động: dưới 3 bài thì không đưa lên val; trả về bước dựng với thông báo "quá hẹp" kèm dò dòng (I-51) để nới điều kiện.
- Chi phí: không gọi model. Lý do: ở TB2, phần lớn sửa đổi bị "không thử được" vì điều kiện khớp một chuỗi lỗi duy nhất.
- Cần đo trước trên log đã lưu: bao nhiêu sửa đổi cũ qua sàn này, và trong số sửa đổi từng được nhận có cái nào bị sàn chặn.

### I-54 MORE-VAL-ROLLS: thêm lượt val đã lưu của harness đang giữ khi bộ val nhỏ (2026-12-19; vòng 21)

- Điều kiện chạy được: số bài val ít (TB2: 10) và tỉ lệ sửa đổi "không thử được" cao trong vòng trước.
- Hành động: chạy thêm 6–8 lượt val của harness đang giữ một lần, dùng lại cho mọi vòng sau (FEC rẽ trên các lượt đó).
- Giới hạn: không thêm bài mới; chỉ làm tăng số lượt chạm tới. Giữ m nhỏ mỗi vòng.
- Kiểm offline (§43m): 12/15 sửa đổi TB2 chạm 16–60% lượt train nhưng thiếu lượt val. Đây là cách sửa chính cho TB2.
- Đã cài trên nhánh I-49: `B4_VAL_MIN_RUNS` (0 = tắt). Lúc bắt đầu, nếu H0 có ít lượt val đã lưu hơn mức này thì chạy
  thêm đủ số vòng val của H0 (nhãn `val_pool`) và dùng chung cho mọi vòng. Với TB2, mức 60 nghĩa là thêm 4 vòng × 10 bài.

### I-55 TWO-LOOK: đo hai đợt ở bước rẽ val, bỏ sớm sửa đổi trông vô ích (2026-12-19; vòng 24–25)

- Điều kiện chạy được: một vòng FEC có ≥ 2 sửa đổi được chấm bằng phép kiểm chính xác (I-49).
- Hành động:
  1. Đợt 1: mọi sửa đổi có 2 nhánh + 2 lượt đối chứng ở mỗi bước rẽ.
  2. Sửa đổi có hiệu đợt 1 ≤ 0 (số thắng quan sát trừ số kỳ vọng khi không có hiệu) thì dừng, tính p = 1.
  3. Sửa đổi còn lại thêm 4 + 4 (đối chứng riêng), kiểm trên toàn bộ.
  4. Holm trên số sửa đổi ban đầu.
- Mô phỏng (§43n): cùng chi phí với cổng hiện tại, nhận đúng +2 điểm tăng 0,505 → 0,642 (K = 4) và 0,427 → 0,568 (K = 8).
  Nhận nhầm vẫn dưới α. Ở α = 0,05 vẫn hơn cổng hiện tại ở α = 0,1, nên cho phép chia α theo vòng để có cam kết cho cả lượt.
- Đã cài trên nhánh I-49: `B4_FEC_LOOKS=2`, `B4_FEC_LOOK1`, `B4_FEC_LOOK2` (mặc định tắt). Đề xuất gốc của Gemini (đợt 2 chỉ
  2 + 2) chỉ tiết kiệm nhánh, không tăng sức kiểm.

### I-56 RUN-GATE: mọi đường nhận sửa đổi đều qua phép kiểm chính xác (2026-12-19; vòng 26)

- Điều kiện chạy được: một quyết định nhận sửa đổi dựa trên lượt chạy (không qua cổng nhánh rẽ I-49).
- Hành động: thêm phép kiểm chính xác như một điều kiện **thêm** (giao với luật cũ, chỉ bớt số lần nhận).
  - Vòng chính: nhánh val của sửa đổi so với lượt đối chứng mới tại đúng lần gọi đó. Bonferroni trên số ứng viên của vòng
    (thử lần lượt).
  - Đua trong giai đoạn chữ ký lỗi và tổ hợp của nó: lượt trọn so với lượt mới của harness đang giữ, bài làm tầng. Holm
    trên các ứng viên đua, cộng tổ hợp.
  - Đấu loại cuối và tổ hợp: lượt trọn so với lượt val đã lưu của harness đang giữ, bài làm tầng. Holm trên các ứng viên
    vào chung kết, cộng tổ hợp.
  - Sửa bài học: lượt của bản sửa so với lượt của bản nó sửa.
  - Với `B4_FEC_EXACT`, tổ hợp được chấm bằng nhánh rẽ cũng phải tự qua phép kiểm. Trước đây nó chỉ cần lớn hơn sửa đổi
    đơn lẻ, một lỗ hổng.
- Cam kết cho cả lượt: P(harness cuối có sửa đổi được nhận vì giải nhiều hơn mà thật ra không có hiệu tại chỗ được kiểm)
  ≤ tổng mức α của các quyết định trong lượt.
- Đã cài trên nhánh I-49: `B4_RUN_EXACT=1`, `B4_RUN_ALPHA` (mặc định bằng `B4_FEC_ALPHA`), mặc định tắt. Có kiểm thử cho
  phép kiểm theo bài, phép kiểm nhánh val, và đấu loại cuối. 437 kiểm thử qua.
- Chưa kiểm: trên log cũ, các lần đấu loại cuối đã nhận có qua phép kiểm này không (cần dựng lại lượt đối chứng).

### I-57 PLACEBO: đo sai lệch do cách chạy bằng sửa đổi giả trên hệ thống thật (2026-12-19; vòng 28–29)

- Điều kiện chạy được: có lượt val đã lưu của harness đang giữ; máy rảnh (không chạy cùng lượt khác).
- Đã có kiểm A/A miễn phí (§43r): đối chứng của một sửa đổi so với đối chứng của sửa đổi khác, rút vào giờ khác. 24 sửa
  đổi, không thấy trôi theo giờ. Máy chủ không trả lời từ bộ nhớ đệm. Còn lại hai chỗ chưa kiểm được: nạp harness từ thư
  mục khác, và thứ tự chạy nhánh rồi mới tới đối chứng.
- Hành động (kiểm pipeline, không đổi harness):
  1. 8 sửa đổi giả, mỗi cái là bản sao y hệt harness đang giữ ở thư mục khác.
  2. Mỗi sửa đổi giả lấy 20–30 lần gọi giữa lượt có kết quả lẫn lộn trong đối chứng đã lưu, ép rẽ ở đó qua đúng đường code
     của nhánh sửa đổi. Đối chứng lấy qua đường đối chứng như thật. Cổng hai đợt I-55.
  3. 4 sửa đổi giả chạy xen kẽ nhánh và đối chứng theo thời gian, 4 cái chạy tuần tự như pipeline.
- Ghi trước:
  - (a) chính: phép kiểm chính xác hai phía gộp mọi tầng của 8 sửa đổi giả. Qua nếu p > 0,05 và |hiệu trung bình| ≤ 0,02.
  - (b) phụ: hiệu trung bình nhóm tuần tự trừ nhóm xen kẽ, kiểm hoán vị hai phía, p > 0,05.
  - Số sửa đổi giả bị nhận chỉ để mô tả, không phải ước lượng tỉ lệ.
- Sửa sau vòng 31: sửa đổi giả không được tính vào số đếm m của Holm. Nó được chấm theo ngưỡng α/m của vòng, nhưng
  không làm m tăng, để không lấy bớt α của sửa đổi thật.
- Giới hạn đã biết: 6–8 sửa đổi giả không đủ để thấy cổng nhận sai gấp 3 lần mức danh nghĩa (0,91^6 = 57% khả năng
  không có cái nào bị nhận). Chúng chỉ dùng để kiểm đường chạy, qua phép kiểm gộp.
- Chưa cài.

### I-58 FLOOR: không rẽ nhánh và không đếm trong Holm sửa đổi không thể qua (2026-12-19; vòng 29)

- Điều kiện chạy được: một vòng FEC có cổng chính xác (I-49), trước khi rút nhánh.
- Hành động:
  - Từ lần chạy khô, tính p nhỏ nhất mà sửa đổi có thể đạt (mọi nhánh giải, mọi đối chứng trượt), dùng số lượt dự định.
  - Nếu p đó > α: không rẽ nhánh và bỏ khỏi số đếm của Holm.
- Hợp lệ vì nhóm được kiểm chốt trước khi có kết quả, và sửa đổi bị bỏ không bao giờ qua được.
- Đã cài trên nhánh I-49: `B4_FEC_FLOOR=1` (mặc định tắt). Đưa vào cấu hình lượt gọn kế tiếp.

### I-59 SPLIT: chia lại bài ngoài test giữa đề xuất và xác nhận (2026-12-19; vòng 29–30): **người dùng đã đồng ý, đã cài**

- Điều kiện chạy được: bước đầu của pipeline, trên tập bài ngoài test (train + val) mà mọi phương pháp đều có.
- Quy tắc, cho từng benchmark: khi val có ít hơn `--val-min` bài, chuyển bài từ train sang val.
  - Thứ tự chuyển là ngẫu nhiên, có hạt giống cố định.
  - Dừng ở bài đầu tiên mà nếu chuyển thì train còn lại ít hơn `--keep-fail` lượt trượt dự kiến của H0.
  - Không bỏ qua bài nào, nên kết quả chạy không quyết định bài nào được chuyển.
- Đã cài trên nhánh I-49: `scripts/resplit_mixed.py`. Script ghi một bảng bài **mới** (`MIXED_TASKS=.../tasks_i59.json`);
  bảng đang dùng không bị đổi.
  - Bài đã chuyển vẫn chạy theo cách chia gốc của benchmark.
  - `mixed_exec` chạy lần lượt các nhóm của cùng một benchmark, nên không chạy nhiều lượt cùng lúc hơn trước.
  - Có kiểm thử; 442 kiểm thử qua.
- Kết quả trên dữ liệu trộn (người dùng đã đồng ý 28/20):
  - TB2: train 38 / val 10 thành 28 / 20. AppWorld và BCP giữ nguyên. Bộ test giữ nguyên.
  - Với ngưỡng 15 lượt trượt, quy tắc dừng ở 29 / 19. Tôi hạ ngưỡng xuống 14 để khớp cách chia người dùng đã đồng ý; chỉ
    dùng kết quả H0 trên train, không dùng test.
- Báo cho công bằng:
  - chạy lại B3 với cùng bảng bài;
  - báo riêng AppWorld + BCP (hai bộ giữ nguyên cách chia).
- Dấu hiệu sai: tỉ lệ đề xuất TB2 qua sàng lọc giảm hơn 25% so với các lượt TB2 trước.

### I-60 STACK-MEMBERS: tổ hợp các sửa đổi đã qua chỉ cần kiểm "không tệ rõ" (2026-12-19; vòng 30)

- Điều kiện chạy được: một tổ hợp (giai đoạn chữ ký lỗi hoặc đấu loại cuối) mà mọi thành phần đã tự qua phép kiểm chính
  xác (I-56 bật).
- Hành động:
  - Tổ hợp không cần phép kiểm tăng riêng và không chiếm chỗ trong nhóm Holm của quyết định đó.
  - Thay vào đó là kiểm "không tệ rõ" không chia α, ở mức `B4_FEC_HARM`: bằng nhánh rẽ nếu tổ hợp được chấm bằng nhánh
    rẽ, bằng lượt trọn chia tầng theo bài nếu không.
  - Các luật cũ giữ nguyên.
- Cam kết cho cả lượt không đổi, vì tổ hợp không thêm sửa đổi nào chưa kiểm. Mục đích là tăng tổng lợi của harness cuối.
- Đã cài trên nhánh I-49: `B4_STACK_MEMBERS=1` (mặc định tắt). Có kiểm thử.

### I-61 COST-GUARD: không nhận harness tốn token rõ hơn 1,25 lần harness gốc (2026-12-19; vòng 31)

- Điều kiện chạy được: mọi chỗ nhận một sửa đổi (vòng chính, sửa đổi chấm bằng nhánh rẽ, đua, tổ hợp, đấu loại cuối, sửa
  bài học), khi có số token của các lượt val.
- Hành động:
  - Với mỗi bài val, lấy số token trung bình mỗi lượt của harness mới. Với sửa đổi chấm bằng nhánh rẽ, lượt nó chạm lấy
    token của nhánh rẽ, lượt khác giữ token của lượt đã lưu.
  - So với số token của harness gốc (H0) trên cùng bài: kiểm lật dấu một phía theo bài, tổng (E − 1,25·C) > 0.
  - Nếu p ≤ 0,10 (không chia α): không nhận.
- Hợp lệ vì luật này chỉ bỏ bớt sửa đổi, không tốn α, không nằm trong Holm (giống kiểm "không tệ rõ").
- Mốc là harness gốc, không phải harness đang giữ, nên giới hạn áp cho harness cuối và không cộng dồn qua các lần nhận.
- Ngưỡng 1,25 lấy từ mốc báo cáo token đã ghi trước ở vòng 5, không chỉnh theo dữ liệu.
- Lý do: lượt trộn đang chạy đã nhận một sửa đổi làm lượt chạy dài tới giới hạn bước. Trên train: số bước 9,4 → 84,6
  (32/32 nhánh tăng), số lần gọi mô hình 9,5 → 147. Trên val, cả harness tốn 5,5 lần token của H0 (BCP 16,8 lần, TB2 7,3
  lần, AppWorld không bị chạm). Luật này chặn nó với p ≈ 0.
- Kiểm trên 27 sửa đổi đã chấm ở các lượt cũ: tỉ lệ token ở lượt bị chạm có trung vị 1,16; luật chặn 6 cái. Cái duy nhất
  có p tăng ≤ 0,1 có tỉ lệ 0,92, không bị chặn.
- Đã cài trên nhánh I-49: `B4_COST_GUARD=1` (mặc định tắt; `B4_COST_R=1.25`, `B4_COST_P=0.1`). Có kiểm thử (445 qua).
- **Trạng thái: để tắt trong lượt gọn kế tiếp (người dùng quyết định, 2026-12-19).** Vẫn báo token cạnh điểm khi so sánh.

### I-61b COST-SCREEN: bỏ sửa đổi quá tốn token ngay ở bước lọc train (2026-12-19; vòng 32)

- Điều kiện chạy được: một sửa đổi vừa được nhận ở bước lọc train (vòng chính), có số token của các nhánh rẽ train và
  của lượt train đã lưu.
- Hành động:
  - Với mỗi bài train, so token trung bình của nhánh rẽ với token của lượt đã lưu mà nó rẽ ra.
  - Quy ra cả harness: khoảng ρ·(1 + độ phủ·(tỉ lệ ở lượt bị chạm − 1)), với ρ là harness đang giữ tốn bao nhiêu lần H0
    trên train.
  - Kiểm lật dấu một phía theo bài: cả harness tốn hơn 1,5 lần H0 rõ ràng (p ≤ 0,10) thì bỏ, không đưa sang val.
- Ngưỡng 1,5 lỏng hơn I-61 (1,25) có chủ ý: bước này chỉ để đỡ tốn nhánh rẽ val; I-61 trên val vẫn là luật quyết định.
- Hợp lệ vì chỉ bỏ bớt ứng viên trước val, dùng dữ liệu train, không tốn α.
- Lý do (đo offline trên lượt trộn): hai sửa đổi duy nhất "được ủng hộ trên train" là hai cái tốn token nhất (lượt bị
  chạm tốn 15 và 19 lần, cả harness ước khoảng 4,5 và 12 lần). Luật này bỏ cả hai với p ≈ 0; không bỏ sửa đổi nào khác.
- Đã cài trên nhánh I-49: `B4_COST_SCREEN=1` (mặc định tắt; `B4_COST_SCREEN_R=1.5`, dùng chung `B4_COST_P`). Có kiểm
  thử (447 qua).
- **Trạng thái: để tắt trong lượt gọn kế tiếp**, cùng với I-61 (người dùng quyết định, 2026-12-19).

### I-50 VAR-ALLOC: dồn nhánh rẽ vào chỗ kết quả hay đổi (2026-12-18): **loại sau thử offline** (§43c)

- Với nửa chi phí, độ nhạy chỉ ngang FEC hiện tại. Ngoài ra nó nhận nhầm sửa đổi có hại kiểu "giúp chỗ hay trượt, hại chỗ
  hay giải" tới 0,08–0,18. Chỉ xem lại nếu có cách giữ cả độ nhạy lẫn tỉ lệ nhận nhầm.

### I-67: dừng theo yêu cầu người dùng (2026-12-21), không có kết luận

- Dừng ở 336/588 lượt, 0 lỗi. Chưa đủ lượt để áp luật dừng đã ghi trước, nên không kết luận.
- Người dùng dừng cả hướng "một thành phần có nhiều ứng viên, chọn lúc chạy" (I-64 đến I-67). `B4_SLOT_NEST` để tắt.

### I-68 INVESTIGATOR: agent điều tra thay cho một lời gọi proposer (2026-12-21; vòng 49-51 với Gemini): **dừng ở bước 0 (2026-12-22)**

**Chỗ mất ứng viên** (đếm bằng code, 5 lượt pipeline riêng biệt; 69 ứng viên, thêm 28 giả thuyết bị loại sớm):
- 32/69 (46%) không cho kết quả đo được: 8 lỗi kỹ thuật (không dựng được, code không đổi gì), 12 chạy được nhưng chạm
  dưới 5% số lượt, 12 chạm đủ nhưng hành vi không nhích.
- 37 ứng viên đo được: 27 (73%) có hành vi không đổi như proposer đoán. Đoán đúng hay sai không báo trước lợi ích
  (thắng ròng ≥ 3 nhánh: 6/10 so với 12/27, Fisher một phía p = 0,32), nên không dùng nó làm số đo chính.
- 5/69 (7%) được nhận.
- Proposer là một lời gọi, không có công cụ. Ở lượt trộn nó đọc khoảng 53 nghìn ký tự bằng chứng trong 57,9 MB lượt train.

**Kiểm lại trên dữ liệu có sẵn** (`scripts/i68_pairs_retro.py`, 0 lượt gọi): cho người thiết kế xem cặp "cùng trạng thái,
hai tương lai" có giúp không?
- Được xem: 25/29 dựng được, lọc nhỏ 49 thắng/23 thua. Không được xem: 47/70, 51/57.
- So trong cùng lượt: lọc nhỏ +0,98 [+0,38; +1,79] thắng ròng mỗi thiết kế, nhưng đo lớn có đối chứng +0,07 đpt
  [−2,16; +1,70] (7 lượt). Được nhận: 0 so với 2. Tương quan lọc nhỏ với đo lớn 0,19 (n = 28).
- Giới hạn: không ngẫu nhiên hoá, đo lớn chỉ có ở thiết kế qua lọc. Đọc là "chưa thấy lợi ích", không phải "đã bác bỏ".
- Hệ quả: bỏ phương án "chỉ đưa cặp vào prompt proposer", dù Gemini xếp nó số 1 ở vòng 50.

**Đã có sẵn, không làm lại:** vòng sửa code bằng phát lại khô (tối đa 4 lần), thử hành vi trên 12-16 nhánh, kiểm hành động
ra ngoài điểm kích hoạt (giai đoạn design), truy hồi code ngoài bằng BM25 (I-29, đoạn liên quan 3-7%).

**Thiết kế:** agent chỉ đọc lượt TRAIN nửa bài A, tối đa 8 lần gọi công cụ mỗi ứng viên: tìm bước theo điều kiện, đọc một
đoạn lượt chạy, so lượt đạt với lượt trượt, đo `when`. Nộp cơ chế, `when` và các bước thật nơi sửa đổi phải và không được
hành động. Nửa B chấm một lần, không phản hồi. Mọi cổng phía sau giữ nguyên.
Agent không viết luật cho harness ngoài những gì pipeline tự tìm ra; prompt của nó chỉ nói cách điều tra.

**Điểm mới, nói trung thực:** agent đọc trace bằng công cụ đã có ở Meta-Harness (arXiv 2603.28052). Phần có thể khác là
giả thuyết phải lặp lại trên nửa bài chưa thấy trước khi được viết code. Chưa kiểm kỹ tài liệu về phần này.

**Thử trước khi tin (ghi trước):** ba nhánh cùng tổng token proposer + coder, cùng lượt H0 đã lưu:
S = một lời gọi, nhiều mẫu; A = agent điều tra; H = một lời gọi, suy luận cao hơn (chỉ để chẩn đoán, không báo cáo).
- Bước 0 (0 lượt agent chạy bài). "Dùng được" = dựng được, chạm ≥ 5% lượt trượt nửa B, tỉ lệ chạm ở lượt trượt ≥ ở lượt
  đạt, và tập bước chạm không trùng ứng viên khác (Jaccard < 0,70). A đi tiếp khi tỉ lệ dùng được hơn S ≥ 20 đpt.
- Bước 1: mỗi nhánh lấy 8 ứng viên đứng đầu theo cùng bộ lọc, đo có đối chứng trên nửa B. Chỉ là sàng lọc: với 8 ứng
  viên mỗi nhánh, sai số khoảng 4,5 đpt (Gemini ước), không phân biệt được hiệu nhỏ. A trung bình kém S thì dừng.
- Bước 2: pipeline đầy đủ từ H0 với nhánh thắng, so với pipeline hiện tại trên val.
- Khác Gemini: Gemini chỉ cho làm A nếu H hơn S. Không theo, vì H đo thiếu khả năng suy luận còn A đo thiếu thông tin.

**Đã cài; chốt chi tiết bước 0 trước khi chạy thật (2026-12-21)** (`baselines/b4_investigate.py`, `scripts/i68_step0.py`,
`scripts/i68_run.sh`). Mới chạy thử nhỏ để bắt lỗi và ước lượng token (4 lượt, 5 ứng viên, không dùng lại kết quả).
- Dữ liệu: 150 lượt H0 train mỗi benchmark (AppWorld, tìm kiếm; 50 bài × 3), chia đôi theo bài, cân theo số lần giải được.
  Nửa A: 76,0% và 16,0%; nửa B: 77,3% và 18,7%. Cả 300 lượt phát lại khớp hoàn toàn. Mọi nhánh chỉ đọc nửa A.
- Ngân sách: 3 triệu token mỗi nhánh mỗi benchmark, đếm mọi token gửi và nhận của proposer và coder, kể cả phần lặp lại
  (bất lợi cho A vì A gửi lại cả hội thoại). Phần đánh giá lượt chạy dùng chung không tính. Bản thử: A khoảng 190 nghìn
  token mỗi ứng viên, S khoảng 43 nghìn, nên dự kiến khoảng 30 ứng viên A và 140 ứng viên S.
- Mọi nhánh thấy danh sách ý đã đề xuất trong nhánh mình. Mọi giả thuyết hợp lệ đều được viết code (không xếp hạng trước).
- Sửa luật: tỉ lệ dùng được tính TRƯỚC khi bỏ trùng, vì nhánh nhiều mẫu tự nhiên trùng nhiều hơn. Số ứng viên dùng được
  không trùng báo riêng. **Đi tiếp khi A hơn S ≥ 20 đpt và A có ≥ 8 ứng viên dùng được không trùng (gộp 2 benchmark).**
- Số này chỉ nói sửa đổi có chạm đúng chỗ, không nói nó giúp giải bài. S rẻ hơn mỗi ứng viên nên có thể vẫn có nhiều ứng
  viên dùng được hơn với cùng token; báo cả hai.
- Phần "bước phải/không được hành động": máy kiểm `when` ở các bước đó rồi đưa đặc trưng của bước (không kèm nội dung bài)
  cho người viết code; chưa thành cổng loại code.

**Kết quả bước 0 (2026-12-22): DỪNG, theo đúng luật đã ghi trước.** A và S chạy hết ngân sách; mọi ứng viên dựng được đều
phát lại đủ 75/75 lượt nửa B, 0 lỗi. A thêm 2 giả thuyết bị loại sớm (không tính vào mẫu số).

| Nhánh | Token | Ứng viên | Dựng được | Dùng được | Tỉ lệ dùng được | Dùng được, không trùng |
|---|---|---|---|---|---|---|
| S (hiện tại) AppWorld | 3,02 tr | 64 | 54 | 47 | 73,4% | 17 |
| A (điều tra) AppWorld | 3,04 tr | 16 | 10 | 6 | 37,5% | 4 |
| S tìm kiếm | 3,02 tr | 62 | 54 | 52 | 83,9% | 6 |
| A tìm kiếm | 3,09 tr | 19 | 17 | 17 | 89,5% | 7 |
| **S gộp** | 6,04 tr | 126 | 108 | 99 | **78,6%** | **23** |
| **A gộp** | 6,13 tr | 35 | 27 | 23 | **65,7%** | **11** |

- A - S = -12,9 đpt (khoảng 95% xấp xỉ -30,1 đến +4,4, coi các ứng viên là độc lập; thực tế chúng trùng nhau nhiều nên
  khoảng này còn hẹp hơn thật). Cần +20 đpt. Điều kiện ≥ 8 ứng viên không trùng thì A đạt (11).
- Với cùng token, S cho gấp 4 lần ứng viên dùng được và gấp 2 lần ứng viên không trùng. Không làm bước 1.
- Nhánh H (như S nhưng cho model suy luận nhiều hơn; chỉ chẩn đoán, không nằm trong luật quyết định; xong sau A và S, bị
  ngắt một lần do container khởi động lại rồi chạy tiếp, phần token của ứng viên đang làm dở lúc đó không được tính):
  6,03 triệu token, 118 ứng viên, 106 dựng được, 94 dùng được (79,7%; AppWorld 45/60, tìm kiếm 49/58), 27 không trùng.
  Gần như bằng S (78,6%, 23). 52/94 vẫn chạm gần như mọi lượt; chạm lượt trượt nhiều hơn ≥ 10 đpt: 26/118 (22%).
  Vậy suy luận nhiều hơn không giải quyết được chuyện trùng ý hay chạm tràn lan.

**Phân tích thêm sau khi đã thấy kết quả (không đổi quyết định, không dùng làm bằng chứng cho A):**
- Thước "dùng được" quá dễ: 59/99 ứng viên dùng được của S chạm gần như mọi lượt, cả đạt lẫn trượt (A: 3/23).
- Đếm ứng viên chạm lượt trượt nhiều hơn lượt đạt ≥ 10 đpt: S 20/126 (16%), A 20/35 (57%). Nhưng cùng token thì số lượng
  bằng nhau (20 và 20), số không trùng cũng gần nhau (S 8, A 9). Nhiều ứng viên tìm kiếm của S dùng số bước làm điều kiện
  (14/16), nên một phần chênh lệch có thể chỉ do lượt trượt dài hơn.
- A cũng lặp ý: 16 ứng viên tìm kiếm trúng đích của A chỉ xoay quanh hai điều kiện (gọi lặp một công cụ, trả lời rào đón).
- Chạm đúng chỗ chưa nói lên có giúp giải bài hay không; bước 0 không đo điều đó.

### I-69 BIG-MOVE: agent tìm tài liệu + sửa đổi lớn nhiều thành phần, chấm bằng chạy cả lượt (2026-12-22): **ghi trước khi chạy thật**

**Vì sao** (chỉ số liệu train/val):
- Sửa đổi nhỏ tại một điểm gần như vô hiệu (27 sửa đổi, I² = 0 khi bỏ nhóm kéo dài lượt). Vài sửa đổi từng cho lợi lớn đều
  tác động lên cả lượt (đi tiếp sau câu trả lời rào đón; bài học và quy trình).
- Pipeline chưa bao giờ hỏi xin một cơ chế gồm nhiều thành phần, chưa nhìn ra ngoài lượt chạy của chính nó, và không chỉnh
  tiếp một sửa đổi sau khi nhận.
- Khoảng trống lớn nhất ở bộ tìm kiếm: H0 dừng ở trung vị 5/25 bước; 39/50 bài train trượt cả 3 lượt.
- Chạy cả lượt giờ rẻ: khoảng 1 phút mỗi lượt, 16 lượt song song.

**Các bước** (`baselines/b4_bigmove.py`, `scripts/i69_run.py`), tất cả từ H0:
1. Code tóm tắt lượt train của H0 thành số liệu trung tính.
2. Agent tìm tài liệu (nhánh R): tối đa 16 lần gọi `search_papers` / `read_paper` (arXiv, Hugging Face Papers), tối đa 3 lần
   mỗi lượt trả lời. Mỗi thẻ cơ chế phải lấy từ một bài agent đã mở đọc. Tên benchmark bị chặn trong truy vấn và che trong kết quả.
3. Dựng: một thẻ thành một harness đầy đủ, nhiều thành phần; qua cổng nạp, cổng lộ bài, 3 lượt chạy thật.
4. Chấm bằng chạy cả lượt trên 50 bài train; ba ứng viên dẫn đầu được đo đủ 3 lần.
5. Chỉnh tiếp: cơ chế dẫn đầu + kết quả đo + lượt trượt của nó → bản sửa của CHÍNH cơ chế đó.
- 3 đợt: 6 thẻ mới; 3 mới + 3 bản sửa; 2 mới + 4 bản sửa (18 ứng viên mỗi nhánh). Bản thắng: trung bình train cao nhất
  trong các ứng viên đủ 3 lần đo; hoà thì chọn ít token.
- Nhánh N: y hệt, nhưng không có công cụ tìm, viết thẻ từ hiểu biết của model.
- Luật môi trường do code giữ: tối đa số hành động của bài (25), tối đa 4 lần gọi model cho mỗi hành động (100). Harness chỉ
  thấy `step` và `chat`, không thấy đáp án.
- Lời nhắc chỉ nói cách điều tra và các mục phải điền, không nêu hay gợi ý cơ chế nào.

**Đo xác nhận, một lần:** 150 bài tìm kiếm chưa nằm trong train/val/test của thí nghiệm nào (lấy ngẫu nhiên từ khoảng 650 bài,
hạt giống 69), mỗi bài 2 lượt, cho H0, harness cuối của pipeline hiện tại, bản thắng R, bản thắng N. Không đụng bộ test.
- **GO** cho một nhánh khi nó hơn harness hiện tại, hoán vị theo bài một phía p < 0,025 (Holm cho 2 nhánh). Không nhánh nào đạt: STOP.
- R so với N chỉ báo cáo: mỗi bên là một lượt pipeline nên không kết luận chung được về "tìm tài liệu có ích".
- Báo kèm token mỗi lượt. Các bản chạy thử 6 bài trước đó chỉ để bắt lỗi, không dùng lại.
- Nếu GO: chạy AppWorld, rồi ghép vào pipeline đầy đủ và mới xét bộ test.

**Tự phản biện (Gemini hết hạn mức tới khoảng 2026-12-25, chưa phản biện được vòng 52; bản hỏi đã soạn):**
- Điểm train của bản thắng bị thổi phồng do chọn 1/18; chỉ số trên 150 bài mới có giá trị.
- Bài báo tìm được có thể từng đo trên chính benchmark này. Tên bị che, nhưng cơ chế thì vẫn là kiến thức công khai; phải nói rõ
  khi báo cáo.
- Harness mới có thể thắng chỉ vì tốn nhiều lần gọi model hơn. Vì vậy phải báo token cạnh điểm.
- Harness hiện tại được chọn từ nhiều lượt chạy cũ, có cả val; hai nhánh mới chỉ dùng train. Lệch này bất lợi cho nhánh mới.

### I-70 MILESTONE: đo lượt train trượt ở đoạn nào, bằng đáp án của bài train (2026-12-22): **ghi trước khi chạy, trước mọi số xác nhận**

**Phát hiện** (chỉ đếm, train/val tìm kiếm; đáp án từ 4 ký tự trở lên xuất hiện nguyên văn trong một kết quả công cụ):

| Harness | Lượt | Đáp án từng xuất hiện | Đạt nếu có xuất hiện | Đạt nếu không |
|---|---|---|---|---|
| H0 (train + val) | 169 | 23% | 69% | 4% |
| Harness hiện tại (val) | 140 | 45% | 54% | 22% |

- Lượt trượt của harness hiện tại: 73/94 là câu trả lời rào đón, trung vị 21 bước, 0 tài liệu được mở.
- Chỗ nghẽn là **gặp được bằng chứng**. Pipeline chưa bao giờ biết điều này: nó chỉ thấy đạt hay trượt.

**Thay đổi pipeline** (`baselines/b4_milestone.py`): với bài TRAIN, code dùng đáp án tham chiếu để đo mốc trung gian "đáp án đã từng
xuất hiện trong kết quả công cụ chưa". Bước đề xuất và bước chỉnh nhận tỉ lệ đó; mỗi lượt trượt được gắn nhãn trượt trước hay sau
mốc. Đáp án không được đưa cho model nào, không ghi ra file, không vào harness; code chặn mọi bài ngoài train.
Chọn ứng viên để đo thêm và chỉnh tiếp theo tổng (tỉ lệ đạt + tỉ lệ tới mốc); bản thắng cuối vẫn chọn theo tỉ lệ đạt.

**Nhánh thêm vào I-69:** M = N + mốc; MR = R + mốc. Cùng 18 ứng viên, cùng 50 bài train, cùng mọi luật khác.
**Sửa bước xác nhận (chưa có số nào):** chạy một lần khi cả 4 nhánh xong, trên cùng 150 bài, 2 lượt. Holm cho 4 so sánh với
harness hiện tại, một phía, mức 0,05. M − N và MR − R chỉ báo cáo.
**Giới hạn:** cần đáp án dạng chuỗi ngắn; bộ khác cần mốc khác (số phép kiểm đạt đã có ở AppWorld và Terminal-Bench).
Giữa chừng khi ghi mục này, R và N đã có một phần số train (8 đến 18%, gần H0); chưa bản nào vượt H0 rõ.

**Ghi thêm cho I-70 (2026-12-22 09:25 UTC, chỉ bài train, chỉ đếm; các nhánh vẫn đang chạy):**
- Gộp 2.131 lượt của H0 và mọi ứng viên I-69/I-70 trên 47 bài đo được: 24 bài từng có đáp án trong kết quả công cụ, 18 bài từng đạt.
  23 bài chưa lượt nào chạm tới, dù trung vị 42 lượt mỗi bài. Tỉ lệ chạm tới khi gộp k lượt bất kỳ: 23% (k=1), 31% (3), 37% (8), 41% (15).
  Chạy lặp thêm chỉ mở được một phần.
- Đường tìm kiếm có tồn tại không? Truy vấn có sẵn đáp án + câu hỏi đưa tài liệu chứa đáp án vào top 5 ở 13/23 bài chưa chạm tới và
  22/24 bài đã chạm tới. Dùng nguyên câu hỏi làm truy vấn: 1/23 và 5/24.
- Đọc dè dặt: truy vấn chứa đáp án gần như chắc chắn tìm ra tài liệu nhắc tới đáp án, nên đây là chặn trên, và khớp chuỗi có thể
  trùng ngẫu nhiên. Nó chỉ cho biết ở khoảng 13/23 bài kho dữ liệu và công cụ không phải là vật cản; vật cản là truy vấn agent viết.
- **Ứng viên I-71 (chưa chạy, chưa có luật):** tối ưu riêng bước viết truy vấn trên bài train, điểm là "tài liệu chứa đáp án có lên top k",
  rẻ vì không cần chạy cả lượt. Chỉ viết luật sau khi có kết quả I-69/I-70, vì nhánh M/MR đã thử phiên bản đơn giản hơn của ý này.

**Tiến độ I-69/I-70 (2026-12-22 11:05 UTC):** nhánh N xong, bản thắng `tool_choice_diversification` 19,3% trên train (150 lượt; H0 17,3%).
R, M, MR còn chạy. Nhánh M được chạy lại với 16 luồng thay vì 8 (chỉ đổi tốc độ; kết quả đã lưu được giữ, các lượt đang dở chạy lại).
Chẩn đoán cho I-71 (chỉ train, câu lệnh chẩn đoán không vào harness): một lần gọi viết 20 truy vấn, khoảng 3 nghìn token, 94 lượt:
đáp án có trong phần trích top 5 ở 21%, có trong toàn văn các tài liệu đó ở 37%. H0 cả lượt: 23% (tính trên những gì agent thấy).
Vậy có một phần bài mà tài liệu đúng đã lên top 5 nhưng đáp án nằm ngoài phần trích; khớp chuỗi trên toàn văn cũng dễ trùng ngẫu nhiên hơn.

### I-71 LAB: agent có phòng thí nghiệm cho đoạn trước mốc (2026-12-22 11:35 UTC): **ghi trước khi chạy**

**Vì sao.** Chẩn đoán I-70 cho thấy đoạn trước mốc (chưa gặp được đáp án) là chỗ mất nhiều nhất. Các nhánh I-69/I-70 chỉ có 18 lần thử, mỗi lần
50 lượt đầy đủ, và agent đề xuất không bao giờ được thử, xem kết quả rồi sửa trong cùng một phiên.
Hai kiểu viết truy vấn chẩn đoán còn lại (chỉ train, 94 lượt mỗi kiểu, không vào harness): 20 truy vấn theo tên thực thể có thể đúng: 23% phần trích;
4 vòng, mỗi vòng 8 truy vấn: 19 → 29 → 35 → 36% phần trích, 19 nghìn token. H0 23%. Vậy đoạn này còn chỗ để tăng với chi phí thấp.
**Sửa một nhận định trước đó:** trên chính 50 bài train này, harness hiện tại đạt 25,3% (số lưu trong `final.json`), nên bản thắng của R và MR
(khoảng 26%) đang ngang nó trên train.

**Thay đổi pipeline** (`baselines/b4_lab.py`, `scripts/i71_run.py`, nhánh L):
1. *Phòng thí nghiệm:* 3 phiên độc lập, mỗi phiên 20 lần thử. Agent viết `explore(task_text, act, ask, budget)`; code chạy nó trên 47 bài train đo được mốc,
   trả về tỉ lệ tới mốc, đường cong theo số lần gọi công cụ, chi phí; agent xem được 2 lượt mỗi lần thử. Trần 25 lần gọi công cụ và 100 lần gọi mô hình.
2. *Đo lại:* 3 chương trình dẫn đầu được đo đủ 3 lượt; giữ 2 chương trình tốt nhất.
3. *Dựng harness đầy đủ từ H0:* mỗi chương trình 3 bản dựng độc lập, chạy cả lượt trên 50 bài train; sau đó 2 vòng chỉnh (3 + 1). Tổng 14 ứng viên.
   Bản thắng: tỉ lệ đạt cao nhất trong các bản đủ 3 lượt.

**Phần do tôi biết trước:** tôi đã thấy truy vấn theo lô có ích trước khi viết I-71. Câu lệnh cho agent không nêu cơ chế, ví dụ hay kết quả này; nó chỉ nói cách đo.
**Dữ liệu:** cùng 50 bài train như các nhánh khác. Đáp án chỉ dùng để tính mốc.
**Xác nhận, một lần:** 150 bài mới (hạt giống 71), không trùng train/val/test và không trùng 150 bài của I-69/I-70; 2 lượt cho H0, harness hiện tại, L.
**GO** nếu L hơn harness hiện tại với p một phía < 0,025 (hoán vị theo bài). Báo token cạnh điểm. Không đạt thì STOP trên bộ này.
**Rủi ro đã biết:** tối ưu "đáp án xuất hiện" có thể chỉ đổ thêm nhiều tài liệu mà mô hình không nhận ra đáp án; khớp chuỗi có thể trùng ngẫu nhiên.
Bước chạy cả lượt là chỗ phát hiện việc này.

**I-71, kết quả phòng thí nghiệm (12:57 UTC 2026-12-22; chỉ train, không phải kết luận GO/STOP).** 60 lần thử xong,
13,3 triệu token, luật không đổi. Ba chương trình được đo 3 lượt (141 lượt chạy mỗi cái):

| Chương trình | Lượt gặp đáp án | Sau 4 / 8 lần gọi công cụ | Lần gọi công cụ | Lần gọi model | Token |
|---|---|---|---|---|---|
| s2t18 | 24,8% | 11% / 14% | 24,0 | 1 | 2.777 |
| s2t5 | 23,4% | 14% / 21% | 11,4 | 1 | 2.703 |
| s2t4 | 22,0% | 9% / 19% | 23,4 | 1 | 2.666 |

- Mức gặp đáp án chỉ ngang H0 (23%, đo trên train+val nên không so chặt được), nhưng phần tìm kiếm rẻ. Phòng thí nghiệm
  chưa tìm ra cách tìm tốt hơn, mới tìm ra cách tìm rẻ hơn.
- Cả ba chương trình đều từ phiên 2. Điểm một lượt (47 task) dao động nhiều nên thứ hạng trong 60 lần thử không chắc.
- Phần lớn lần thử chỉ gọi model một lần; ít lần thử nhiều vòng (đọc kết quả rồi viết truy vấn mới), và các lần đó
  không hơn ở đây.
- Bước dựng harness đầy đủ (14 bản, từ H0) đã tự chạy tiếp.

**I-71, bản dựng đầu tiên l1n1 đúng 0/50 (13:05 UTC, chỉ train, chỉ đếm).** Không có lượt nào lỗi; bản dựng làm đúng chương trình s2t18.
- 22/50 lượt hết 25 lần gọi công cụ trước khi nộp đáp án. 28/50 lượt có nộp nhưng cả 28 đều nói không đủ bằng chứng,
  25 lượt trong đó nộp ngay ở lần gọi model đầu tiên sau khi tìm.
- Đây là lỗ hổng trong thiết kế phòng thí nghiệm của tôi (pipeline): phần tìm được chấm với đủ 25 lần gọi, trong khi lượt chạy
  đầy đủ cần chừa chỗ cho phần sau. Chương trình dùng hết ngân sách vì thế được chấm cao hơn mức dùng được.
- Không sửa giữa chừng: luật, chương trình và số bản dựng của I-71 giữ nguyên. Hai vòng sửa nhận được số liệu này
  (kiểu kết thúc, tỉ lệ gặp đáp án). Nếu làm phòng thí nghiệm lần nữa thì phải chấm phần tìm với ngân sách đã trừ phần sau,
  và đăng ký luật mới trước khi chạy.

**I-71, phần tìm kiếm xong (17:11 UTC 2026-12-22; chỉ train, không phải kết luận GO/STOP).** Bản thắng là l3v4 (tên do pipeline đặt:
`two_queries`, sửa từ l2v3): 24,7% trên 150 lượt train, gặp mốc 31,9%. Để so trên cùng tập train: H0 17,3%, harness DiffFork hiện tại 25,3%.
Bước xác nhận đã đăng ký (150 task mới, seed 71, 2 lượt cho H0, hiện tại, L) bắt đầu lúc 17:12 UTC.

**Tạm dừng do hạn mức.** Mọi nhánh I-69 đến I-72 đứng chờ từ 15:29 đến 17:0x UTC vì cổng mô hình báo hết lượt dùng, và lại hết lúc
17:11 UTC. Các tiến trình tự chờ rồi chạy tiếp; không lượt nào bị ghi là lỗi vì lý do này trong số liệu đã kiểm tra của I-72.

**I-71, xác nhận xong (23:45 UTC 2026-12-22): STOP.** 150 task mới (seed 71), 2 lượt mỗi harness, 900 lượt, không lượt nào lỗi.

| Harness | Đúng | So với hiện tại (khoảng tin 95%) |
|---|---|---|
| H0 | 20,0% | |
| DiffFork hiện tại | 27,7% | |
| L (I-71, l3v4) | 19,0% | -8,7 điểm [-13,3; -4,0], p một phía 1,00 |

- L không hơn H0 (-1,0 điểm [-5,0; +3,0]). Theo luật, dừng hướng I-71 trên benchmark này.
- Chỉ mô tả, không nằm trong luật: harness hiện tại hơn H0 +7,7 điểm [+3,7; +12,0], p một phía 0,0005, trên task chưa từng dùng.
- L đạt 24,7% trên train nhưng 19,0% trên task mới; H0 đi ngược lại (17,3% lên 20,0%). Điểm train của bản thắng được chọn từ nhiều
  bản nên bị thổi lên. I-72 chọn từ 90 lần thử trên cùng 50 task nên cũng có nguy cơ này: con số trên train của I-72 không được coi là
  mức tăng, chỉ bước xác nhận mới tính.

## I-72 PHÒNG THÍ NGHIỆM CẢ LƯỢT CHẠY (đăng ký 2026-12-22, trước lần thử đầu tiên)

**Yêu cầu của người dùng (2026-12-22):** «Không quan tâm đến số token mỗi lượt, chỉ cần kết quả tốt hơn». Từ đây chi phí chỉ
được báo cáo, không dùng để chọn hay loại bản nào. Ở I-69, I-70, I-71 token chỉ phân định khi điểm bằng nhau, nên giữ nguyên.

**Vì sao.** (1) Số liệu train: một lượt H0 gặp đáp án 23%, gộp 15 lượt được 41%; tìm nhiều hơn thì gặp nhiều hơn, mà mỗi lượt
chỉ được 25 lần gọi công cụ. (2) I-71 chấm riêng phần tìm nên chương trình tốt nhất dùng hết ngân sách, và phải dựng lại
harness từ đầu (2/3 bản dựng từ s2t18 đúng 0%).

**Pipeline đổi gì** (`baselines/b4_solve.py`, `scripts/i72_run.py`):
- Mỗi lần thử là một lượt chạy hoàn chỉnh `solve(...) -> đáp án`. Code ghép nó vào H0 làm agent loop, phần còn lại là H0. Cái
  được đo chính là harness cuối, không dựng lại.
- Agent thấy tỉ lệ giải được, tỉ lệ gặp đáp án, và tối đa 2 lượt chạy mẫu mỗi lần thử. Đề bài nói rõ chi phí không tính.
- Hai vòng: 3 phiên độc lập x 15 lần thử; 4 bản đầu được đo đủ 3 lượt; 3 phiên mới x 15 lần thử được đọc code và số liệu của
  vòng một; 4 bản đầu toàn cục được đo đủ 5 lượt. Bản thắng: tỉ lệ giải được cao nhất trong các bản đủ 5 lượt.
- Giới hạn mỗi lượt chạy: **100 lần gọi công cụ, 200 lần gọi model, như nhau cho mọi harness được so** (trước: 25 và 100).
- 50 task train như mọi pipeline khác, bắt đầu từ H0. Không dùng val, test.

**Xác nhận, một lần:** 150 task mới (seed 72, ngoài train/val/test và ngoài hai tập xác nhận của I-69, I-71), 3 lượt cho H0,
harness hiện tại, bản thắng, cùng giới hạn 100/200. **GO** nếu bản thắng hơn harness hiện tại với p một phía < 0,025 (hoán vị
theo task); ngược lại STOP.

**Giới hạn khi đọc kết quả:** harness hiện tại được tìm ra dưới trần 25 nên có thể chưa tận dụng trần 100. Bảng test cũ (H0,
B1, B2, B3, DiffFork) đo ở trần 25: nếu GO, phải đo lại mọi phương pháp ở trần mới trước khi đặt cạnh nhau.

**Công khai:** trước khi viết I-72 tôi đã biết từ các phép chẩn đoán trên train rằng viết nhiều truy vấn và nhiều vòng tìm giúp gặp
đáp án nhiều hơn. Đề bài cho agent không nêu cơ chế, ví dụ hay kết quả nào của tôi; `chat_many` (gọi model song song) là giao diện
để rút thời gian chờ. Chạy thử trước khi đăng ký: 6 task train, 2 chương trình, không dùng lại. Chưa bàn được với Gemini (hết hạn mức tới
khoảng 25/12).

**I-72, chạy lại từ đầu (15:02 UTC 2026-12-22), trước khi có lần thử nào hoàn tất.** Lần khởi chạy đầu (14:30) bị tôi dừng khi mới có
43 lượt chạy của hai chương trình, chưa lần thử nào trả số liệu cho agent; dữ liệu để riêng ở `results/i72_aborted`, không dùng.
- Lỗi cấu hình: `LLM_CONCURRENCY` mặc định 4 nên mỗi tiến trình chỉ gọi model 4 lượt cùng lúc, bất kể số luồng. Độ trễ thật là
  1,5-3 giây. Đặt 20 cho I-72. Ghi chú cũ "nhánh M chậm do nhà cung cấp" là sai nguyên nhân. Chỉ ảnh hưởng tốc độ.
- Thêm hai luật: (a) trước mỗi lần thử có 4 lượt kiểm tra; nếu ít nhất một nửa báo lỗi hoặc trả lời rỗng thì trả chương trình lại cho agent,
  không tính là lần thử; (b) lần thử không giải được task nào trong 20 task đầu thì dừng ở đó và vẫn tính. Agent được báo cả hai.
  Mọi luật khác giữ nguyên.

**I-72, sửa mô tả giao diện giữa chừng (22:55 UTC 2026-12-22; 22/90 lần thử đã có dữ liệu).** Phiên 1 đúng 0/20 và 0/14 ở hai lần thử đầu.
Đọc chương trình (do agent viết) thấy hai lỗ hổng của phần mô tả, không phải của khung chạy:
- Không có câu nào nói công cụ nộp đáp án không nằm trong `tools`; hai chương trình đi tìm nó, không thấy, và lặp đến hết giới hạn.
- Lịch sử tin nhắn sai định dạng làm cổng trả tin rỗng (không báo lỗi). Số liệu trả cho agent chỉ ghi "0 lượt lỗi".
Sửa: thêm một câu "lượt chạy chỉ kết thúc khi `solve` trả về"; báo số lần gọi trả tin rỗng. Không thêm gợi ý cơ chế, không đổi luật
chọn, ngưỡng, số lần thử hay giới hạn. Vòng 1 (ba phiên đang chạy) giữ nguyên mô tả cũ; chỉ vòng 2 dùng mô tả mới, nhờ khởi động lại tiến trình
của tôi giữa hai vòng. Ngoài ra sửa một lỗi tiềm ẩn (chưa xảy ra; 938/938 lượt khớp chương trình): nếu tiến trình bị ngắt giữa một lần thử,
lượt của chương trình cũ có thể bị gộp với chương trình mới; nay lần thử dở được chạy tiếp và chỉ tính lượt đúng chương trình.

**I-72, test sớm theo yêu cầu người dùng (đăng ký 01:1x UTC 2026-12-23, trước lượt chạy đầu tiên).** Người dùng muốn chạy test ngay thay
vì đợi đủ 90 lần thử. Luật:
- Bản được test: s2t1, bản cao nhất trên train lúc yêu cầu (40%, 1 lượt x 50 task; 24/90 lần thử đã có dữ liệu). Mã băm `56aa9988facf`.
- 100 task mới (seed 721), ngoài train/val/test, ngoài ba tập xác nhận của I-69, I-71, I-72. 2 lượt cho H0, harness hiện tại, s2t1, cùng
  giới hạn 100/200. Chỉ phân tích khi đủ 600 lượt.
- Vì nay có hai lần test cho cùng hướng, mức 0,025 được chia đôi: test sớm đạt nếu p một phía < 0,0125, và **ngưỡng của bước xác nhận
  cuối I-72 cũng siết từ 0,025 xuống 0,0125**. Tập 150 task của bước cuối không bị đụng tới.
- Kết quả không được đưa lại cho agent, không dùng để chọn bản, và I-72 chạy tiếp theo luật cũ dù kết quả ra sao.
- Phòng thí nghiệm I-72 tạm dừng trong lúc test để nhường hạn mức, rồi chạy tiếp.

**I-69/I-70, bắt đầu xác nhận trước khi MR xong (cùng thời điểm).** Bản cuối của R, N, M đã cố định, nên H0, harness hiện tại, R, N, M được chạy trước
trên đúng 150 task đã đăng ký; MR nối vào khi xong. Vẫn chỉ phân tích một lần, khi đủ cả bốn nhánh, luật Holm giữ nguyên.

**Đổi thứ tự chạy vì thiếu hạn mức (06:1x UTC 2026-12-23).** Các tài khoản cổng gọi hết hạn mức từ 05:05 UTC. Test sớm I-72 (đang có 213/600
lượt) tạm dừng để bước xác nhận I-69/I-70 (377 lượt, tốn ít hơn nhiều mỗi lượt) chạy xong trước, rồi test sớm chạy tiếp từ chỗ dừng. Chỉ đổi thứ
tự: bộ task, số lượt, ngưỡng và luật phân tích giữ nguyên, và chưa ai xem tỉ lệ giải đúng của hai phép đo.

**Lượt hỏng do cổng gọi (ghi 10:1x UTC 2026-12-23, trước khi phân tích).** Ở mọi phép đo xác nhận, lượt dừng vì cổng gọi mô hình từ chối
(lỗi `LLMError` của cổng, không phải lỗi của harness) được chạy lại một lần nữa cho đủ số lượt, với mọi harness như nhau. Bản ghi cũ giữ ở tệp riêng.
Tới lúc ghi có 2 lượt như vậy (đều của R, lượt 0). Lỗi do chính harness gây ra vẫn tính là trượt.

## I-73 ĐỘI (đăng ký 2026-12-23, trước lần thử đầu tiên): agent viết cách ghép nhiều chương trình đã đo

**Vì sao (số liệu train, 0 token mới).** I-72 giữ một chương trình và bỏ các bản còn lại. 20 bản đã đo đủ 50 task giải được những câu khác nhau:
bản cao nhất 40%, trung bình 24%, gộp lại 52%. Chọn n bản tốt nhất trên một nửa số task rồi chấm trên nửa kia: 5 bản có ít nhất một bản đúng ở 45,9%
số câu, bản tốt nhất một mình 37,4%, **bỏ phiếu theo đáp án 37,5%**. Đáp án đúng thường là thiểu số, nên đếm phiếu không dùng được phần chênh.

**Pipeline đổi gì** (`baselines/b4_team.py`, `scripts/i73_run.py`):
- Agent viết `solve(messages, programs, act, chat, chat_many, tools, budget)`. `programs[tên]()` chạy một chương trình có sẵn trên chính task
  đó và trả đáp án cùng mọi lần gọi công cụ của nó. Dùng bản nào, khi nào, và ghép ra sao là do agent tìm; đề bài không gợi ý cách ghép.
- Trong phòng thí nghiệm, chương trình được gọi không chạy lại mà lấy một lượt đã lưu của nó trên task đó (mỗi lượt đo lấy lượt lưu khác). Một lần
  thử chỉ tốn phần gọi model của đoạn mới. Bản giao đi chạy thật các chương trình, mỗi bản trong giới hạn đã đo (100 / 200).
- Agent thấy tỉ lệ giải được, và tỉ lệ lượt mà một chương trình nó đã gọi giải đúng.
- Điều kiện dùng: công cụ chỉ đọc. Không áp dụng nguyên dạng cho AppWorld hay TB2, nơi hai lượt chạy trên cùng môi trường ảnh hưởng nhau.

**Luật.** Bắt đầu sau vòng một của I-72. Nhóm được chọn: 8 bản cao nhất vòng một, đo đủ 3 lượt mỗi bản. Tối đa 5 bản mỗi lượt chạy. 3 phiên x 15 lần thử; 4 bản đầu
đo đủ 6 lượt; bản thắng là bản giải được nhiều nhất. **Xác nhận một lần** trên 100 task cuối cùng chưa ai dùng, 2 lượt cho H0, harness hiện tại, đội (L), và
chương trình đơn tốt nhất trong nhóm (S). **GO** nếu đội hơn harness hiện tại, p một phía < 0,025. Đội so với S được báo cáo kèm: chỉ khi đội hơn S mới được nói rằng bước ghép có ích.
**Giới hạn khi đọc:** đội được dùng tới 6 lần giới hạn của một lượt chạy; các harness khác không dùng nhiều đến thế. Phải nói rõ khi so.
**Gần nhất trong tài liệu:** AggAgent (arXiv 2604.11753) dùng một agent do người viết để đọc nhiều lượt chạy song song. Khác: ở đây chương trình thành viên và cách ghép đều do
pipeline tìm, và cách ghép được thử bằng lượt đã lưu. Chưa đọc toàn văn, chưa bàn với Gemini.

## I-74 TRUY VẤN NHÌN LẠI (ý tưởng, chưa đăng ký)

**Số liệu train** (91 chương trình, 6.961 lượt, nhãn tài liệu bằng chứng của 50 task train, chỉ tính tổng hợp): 61% lượt không gặp tài liệu bằng chứng nào và giải đúng 0,00;
gặp dưới một phần tư: 28%; từ nửa trở lên: 68-72%. Trong 20 câu chưa bản nào giải được, 80% lượt không gặp tài liệu nào. Nút thắt là **chỗ bám đầu tiên**.
Dùng tỉ lệ này để CHỌN bản thay cho tỉ lệ giải được thì không tốt hơn (tương quan với nửa task còn lại 0,56 so với 0,70).
**Ý tưởng:** trên train, code biết thứ hạng của tài liệu bằng chứng với mọi truy vấn mà không tốn model. Cho agent một công cụ trả thứ hạng đó, để nó học kiểu truy vấn nào tới được tài liệu, rồi viết
thành luật chung trong chương trình; lint chặn nội dung task. Rủi ro: học thuộc 50 câu như I-71; nhãn bằng chứng là thông tin mà baseline không dùng, phải công khai.

**I-74, đo thêm trên train (01:43 UTC 2026-12-23, không gọi model).** Với mỗi task lấy ngẫu nhiên 30 truy vấn mà các lượt đã viết, tra sâu 200 kết quả (công cụ chỉ cho agent thấy 5):

| Task | Có truy vấn đưa tài liệu bằng chứng vào top 5 | top 20 | top 50 | top 200 | Tỉ lệ truy vấn có tài liệu trong top 5 / 50 / 200 |
|---|---|---|---|---|---|
| 18 câu chưa bản nào giải được | 4 | 8 | 12 | 16 | 0,06 / 0,20 / 0,41 |
| 32 câu có bản giải được | 25 | 25 | 28 | 32 | 0,32 / 0,49 / 0,63 |

- Câu chưa giải được phần lớn là **trượt gần**: tài liệu nằm ngay ngoài 5 kết quả agent thấy, không phải ở ngoài tầm công cụ.
- Lấy nguyên đề bài làm truy vấn gần như không tới (top 5: 1/50 câu).
- (18 ở đây so với 20 ở trên vì tính cả các lượt của chương trình chưa đủ 50 task.)
**Thiết kế nháp:** phòng thí nghiệm chấm từng quyết định viết truy vấn. Dừng ở một trạng thái đã lưu của lượt train, để chương trình của agent viết truy vấn tiếp theo, chấm bằng thứ hạng tài liệu
bằng chứng. Mỗi trạng thái chỉ cần một vài lần gọi model thay cho cả lượt chạy (khoảng 60), và thứ hạng là tín hiệu dày hơn đúng/sai. Phần còn mở: ghép kết quả vào harness ra sao mà không lặp
lại lỗi dựng lại của I-71. Bàn với Gemini, và xem I-72, I-73 ra sao, trước khi đăng ký.

### Kết quả xác nhận I-69/I-70 (10:50 UTC 2026-12-23): không bản nào đạt → DỪNG theo luật
150 task chưa từng dùng, 2 lượt mỗi harness, giới hạn 25 lần gọi công cụ, 1800 lượt, 0 lỗi (2 lượt cổng gọi từ chối đã chạy lại theo luật ghi trước).

| Harness | Đúng | Token mỗi lượt | So với harness hiện tại | p một phía |
|---|---|---|---|---|
| H0 | 12,7% | 19k | | |
| Hiện tại (DiffFork) | 22,3% | 240k | | |
| N: sửa đổi nhỏ, không tài liệu | 12,3% | 28k | −10,0 điểm | 1,000 |
| R: thêm agent tìm tài liệu | 22,3% | 164k | 0,0 điểm | 0,561 |
| M: thêm sửa đổi lớn | 16,0% | 53k | −6,3 điểm | 0,994 |
| MR: cả hai | 27,0% | 494k | +4,7 điểm (KTC 95%: −0,3 đến +10,0) | 0,046 |

- Luật Holm với 4 phép so sánh cần p nhỏ nhất ≤ 0,0125; MR có 0,046 nên **không đạt**. Không thay harness hiện tại.
- Mô tả (không phải kết luận xác nhận): R − N +10,0 điểm (KTC +6,0 đến +14,3); MR − R +4,7 (+0,3 đến +9,0); M − N +3,7 (+0,3 đến +7,3). Cả hai phần thêm
  đều cùng chiều có lợi, phần tìm tài liệu lớn hơn. Mỗi cách mới chỉ chạy tìm kiếm một lần, nên đây là so sánh bốn harness cuối, chưa phải bốn cách tìm.
- Điểm train của bản thắng lại cao hơn điểm trên task mới ở R (26,7 → 22,3), M (24,7 → 16,0), N (19,3 → 12,3); MR gần như giữ nguyên (26,7 → 27,0). H0 cũng
  thấp hơn trên bộ mới (17,3 → 12,7), nên một phần chênh lệch là do bộ task khó hơn.

### I-74, phép thử loại sớm (17:3x UTC 2026-12-23, chỉ train, không gọi model): tín hiệu có nhưng yếu → hạ ưu tiên
Câu hỏi: đặc điểm đo được nào của truy vấn dự đoán nó tới gần tài liệu bằng chứng, và có đúng trên task không dùng để học không? 50 task, khoảng 60 truy vấn mỗi
task, 11 đặc điểm (độ dài, độ hiếm của từ, từ lấy từ đề hay từ kết quả đã xem, dấu ngoặc kép, số bước...), học trên 49 task và chấm trên task còn lại.

| Truy vấn được xét | Xếp đúng cặp truy vấn trên task mới (đoán bừa = 0,50) | Trúng top 5: 10% được chấm cao nhất / tất cả |
|---|---|---|
| mọi truy vấn | 0,61 | 0,39 / 0,23 (t = 5,0) |
| chỉ truy vấn viết trước khi lượt gặp tài liệu bằng chứng đầu tiên | 0,60 | 0,23 / 0,17 (t = 2,0) |

- Dòng đầu bị thổi phồng: khi đã tìm thấy tài liệu, truy vấn sau lặp lại tên trong đó và trúng lại. Dòng sau mới là chỗ cần cải thiện.
- Ở dòng sau, truy vấn ngắn hơn, từ hiếm hơn và có ngoặc kép thì tốt hơn một chút (tương quan trong task −0,12; +0,17; +0,11). Đây là mô tả, không được viết tay vào harness.
- Kết luận: hình thức truy vấn chỉ giải thích một phần nhỏ. I-74 không hứa hẹn mức tăng lớn nếu chỉ học hình thức; phần còn lại là chọn đúng *nội dung* để hỏi, phép thử này không đo được.

## I-75 TÀI LIỆU TRƯỚC, SỬA NHỎ SAU (nháp, chưa đăng ký, chờ bàn với Gemini)
**Lý do:** ở I-69/I-70 agent tìm tài liệu là phần giúp nhiều nhất, và một vòng tìm đơn giản từ H0 (MR) đã ngang hoặc hơn cả pipeline hiện tại. Hai cách này chưa bao giờ được ghép.
1. Giai đoạn 1, từ H0: agent tìm tài liệu + sửa đổi lớn, chọn bằng lượt chạy đủ trên train (như MR).
2. Giai đoạn 2: pipeline hiện tại (định vị lỗi, sửa nhỏ, rẽ nhánh có đối chứng, xác nhận val) chạy tiếp trên bản thắng của giai đoạn 1.
3. Bake-off trên val giữa bản sau giai đoạn 1, bản sau giai đoạn 2 và bản của pipeline hiện tại chạy thẳng từ H0.
**Đo đúng cấp pipeline:** một lần tìm quá nhiễu để nói về cách tìm. Chạy giai đoạn 1 ba lần độc lập (hạt giống khác nhau) và báo cáo cả ba bản thắng, không chọn bản đẹp nhất.
**Điểm phải giữ:** mọi nhánh từ H0; không đưa sẵn thiết kế của MR lần trước vào, agent phải tự tìm lại.

**I-75, phần nối đã viết và kiểm tra (23/12/2026, không gọi model).** `scripts/i75_stage2.py` cho pipeline chính chạy tiếp từ bản thắng của giai đoạn 1 (`B4_START_ROOT`), chạy mới lại
train và val của bản đó, và không chạm tập test (`B4_NO_TEST=1`).
- **Lỗi tìm ra:** vòng điều khiển do pipeline tự viết ghi lần gọi kiểm tra phụ như một lượt của agent. Khi phát lại, câu trả lời kiểm tra bị đưa cho agent: MR và R phát lại trên chính nó mà 16/16 lượt bị
  tính là rẽ nhánh. Nếu ghép luôn thì mọi phép rẽ nhánh ở giai đoạn 2 đều sai.
- **Sửa ở phần ghi nhật ký, không ở harness:** câu trả lời mang nhãn của lần gọi, bản ghi tự tách lần gọi phụ. Sau khi gán đúng nhãn cho lượt cũ: 64/64 lượt (MR, R, M, N, mỗi bản 16) phát lại không đổi.
- Giai đoạn 2 tự dừng nếu dưới 90% lượt của harness gốc phát lại không đổi.
- Lỗi này không ảnh hưởng kết quả I-69/I-70 (đo bằng lượt chạy đủ, không rẽ nhánh). Ở pipeline chính, đề bài cho coder đã yêu cầu ghi nhãn từ trước.

## I-76 AGENT XÂY CÔNG CỤ TÌM KIẾM (nháp 2026-12-23, chưa đăng ký, chờ bàn với Gemini)

**Chỗ pipeline chưa làm được.** Mọi bản tới nay chỉ sửa vòng lặp, lời nhắc và cách gọi công cụ. Công cụ tìm kiếm luôn là BM25 trả 5 tài liệu, mỗi tài liệu 2000 ký tự đầu. Không agent nào được
đọc kho tài liệu trước, dựng dữ liệu phụ, hay viết công cụ mới.

**Phép thử loại sớm** (`scripts/i76_tool_headroom.py`, chỉ train, không gọi model): 698 lượt đã lưu, 50 task, 4.930 truy vấn. Mỗi lượt lấy các truy vấn tới khi gặp tài liệu bằng chứng đầu tiên, giữ nguyên
câu chữ, chỉ đổi công cụ. Tỉ lệ tính trung bình theo task.

| Công cụ trả về | Lượt gặp tài liệu bằng chứng | Chênh (sai số chuẩn) | Trong các lượt vốn không gặp |
|---|---|---|---|
| BM25, 5 kết quả (hiện nay) | 40% | | 0% |
| BM25, 10 / 20 / 50 kết quả | 48 / 54 / 65% | +8 (2) / +14 (3) / +25 (4) | 13 / 24 / 42% |
| 5 kết quả, xếp lại theo đoạn khớp nhất trong 100 tài liệu đầu | 52% | +12 (4) | 32% |
| 5 kết quả, bỏ tài liệu đã thấy | 44% | +4 (2) | 7% |
| 5 kết quả, bỏ tài liệu đã thấy + trộn hai cách xếp hạng | 53% | +13 (3) | 24% |
| như trên, 20 kết quả | 66% | +26 (4) | 44% |

- Trong các lần gặp tài liệu bằng chứng, 52% có đoạn khớp nhất nằm sau khoảng 300 từ đầu, tức nhiều khả năng ngoài phần 2000 ký tự agent thấy (quy đổi từ sang ký tự là ước lượng).
- Lượt bị cắt ở lần gặp đầu tiên của công cụ cũ, nên phép so nghiêng về phía công cụ cũ. Ngược lại, gặp tài liệu chưa phải là giải được, và truy vấn sau đó sẽ đổi theo kết quả mới: phải đo bằng lượt chạy thật.
- **Các biến thể trên do tôi viết để đo khoảng trống. Không đưa chúng, số liệu này hay cách làm của chúng vào harness hay vào đề bài của agent.**

**Thiết kế nháp.** Bắt đầu từ H0. Một agent được đọc kho tài liệu, công cụ gốc và các lượt train; nó viết dữ liệu phụ dựng một lần, công cụ và mô tả công cụ. Chấm hai tầng: (1) chạy lại truy vấn đã lưu trên công cụ
mới, không tốn model, nên thử được rất nhiều bản; (2) lượt chạy thật trên train cho vài bản đầu. Công cụ chạy trong tiến trình không thấy nhãn, đáp án hay đề của task khác; lint chặn nội dung task. Tầng 1 học trên
35 task, chọn trên 15 task còn lại, vì I-71 cho thấy điểm chấm riêng phần tìm dễ bị học thuộc.

**Phải công khai:** tầng 1 dùng nhãn tài liệu bằng chứng của train, baseline không dùng; quyền viết công cụ là quyền mà B1, B2, B3 không có. Cần một nhánh đối chứng có cùng quyền viết công cụ nhưng không có tầng 1.
**Phạm vi:** kho tài liệu cố định. AppWorld và TB2 cần dạng khác (hàm phụ trợ), chưa thiết kế.

**Gần nhất trong tài liệu:** SearchWeaver (arXiv 2610.29250) để agent viết dữ liệu phụ, công cụ và hướng dẫn: BrowseComp-Plus 71,6 → 78,4 (800 câu test, 30 câu tối ưu, 10 bản, không có khoảng tin cậy); chỉ tối ưu lời nhắc: 75,6;
chuyển sang model khác 60,9 → 73,9. Vậy ý "agent viết công cụ" không còn mới. Phần có thể mới: chấm công cụ bằng truy vấn đã lưu trước khi chạy thật, và nối với pipeline chính. HarnessFlow (2611.06254) tìm trên cả
harness: hơn Meta-Harness 4,0 điểm trung bình sáu bộ nhưng chỉ 0,3 điểm trên BrowseComp-Plus (76,9 so với 76,6, trong sai số). Đọc bản HTML; phần phụ lục chưa kiểm chứng.

### Các phép xác nhận sắp tới phát hiện được mức tăng bao nhiêu (tính từ phương sai của I-69, `scripts/i69_min_effect.py`)

| Phép đo | Sai số chuẩn | Phải quan sát thấy ít nhất | Mức tăng thật để có 80% cơ hội đạt |
|---|---|---|---|
| Test sớm I-72 (100 task x 2, p < 0,0125) | 2,8 | 6,3 | 8,7 điểm |
| Xác nhận I-72 (150 x 3, p < 0,0125) | 2,0 | 4,4 | 6,1 điểm |
| Xác nhận I-73 (100 x 2, p < 0,025) | 2,8 | 5,5 | 7,9 điểm |

Ước lượng dùng trung vị phương sai của 15 cặp harness ở trần 25; ở trần 100 có thể khác. Luật đã đăng ký giữ nguyên. Hệ quả: một bản hơn thật 4-5 điểm thường sẽ trượt test sớm, nên "không đạt" ở đó không có nghĩa là
không có ích. Bài 2609.19799 (40 lần tìm x 200 vòng) cũng cho thấy so các cách tìm bằng một lần chạy có thể xếp sai thứ hạng: ủng hộ việc I-75 lặp lại tầng đầu với 3 hạt giống.

**I-76, đã dựng phần không phụ thuộc quyết định thiết kế (2026-12-23):** bộ chấm tầng 1 (`baselines/b4_tool.py`, `scripts/i76_replay_set.py`, 4 kiểm thử). Công cụ chạy trong tiến trình riêng, chỉ nhận mã và truy vấn;
nhãn, đáp án, mã task ở lại phía bộ chấm. Mỗi lần gọi hiện tối đa 10.000 ký tự như công cụ gốc, và tài liệu phải hiện ít nhất 200 ký tự (hoặc trọn vẹn) mới tính, để không ăn điểm bằng cách in hàng loạt.
Chấm công cụ gốc khớp 698/698 lượt đã lưu, mất 76 giây; duyệt hết 100.195 tài liệu mất 21 giây.
Chia theo task (hạt giống 76): 35 task để học đạt 46%, 15 task để chọn đạt 25%. Hai phần khó khác nhau và 15 task cho sai số khoảng 5-6 điểm, nên có thể cần chia chéo thay vì một lần chia. Hỏi Gemini.
Chưa có: đề bài cho agent, nối công cụ vào harness, luật chọn và luật xác nhận. Các phần này chờ buổi bàn.

### I-76, ĐĂNG KÝ (03:1x UTC 2026-12-24, trước phiên agent đầu tiên)
Người dùng yêu cầu tiếp tục nghĩ và chạy thực nghiệm; Gemini hết hạn mức tới 25/12 nên chưa bàn trước được. Thay các phần nháp ở trên khi có khác biệt.

**Thay đổi so với bản nháp**
- Truy vấn đã lưu chỉ lấy từ lượt train của H0 (3 lượt mỗi task) và của chính pipeline chính (5 lượt mỗi task), không lấy từ thí nghiệm khác: 400 lượt, 2.942 truy vấn.
- Chấm theo phần mô hình **thật sự đọc được**: H0 cắt mỗi kết quả còn 8.000 ký tự và bỏ phần giữa, nên tài liệu thứ 3 trong 5 kết quả của công cụ gốc gần như biến mất. Công cụ gốc: 46,1% lượt gặp
  tài liệu bằng chứng trên 35 task học, 22,5% trên 15 task chọn; đáp án có trong phần đọc được: 26,4% và 10,8%.
- Agent được chạy chương trình phân tích trên kho tài liệu và truy vấn đã lưu (không thấy đáp án, chỉ thấy tài liệu bằng chứng của 35 task học).
- Khi công cụ mới báo lỗi, lần gọi đó do công cụ gốc trả lời; số lần như vậy được báo cáo.

**Luật** (`baselines/b4_tool.py`, `scripts/i76_run.py`)
1. Phòng thí nghiệm: 3 phiên độc lập, mỗi phiên tối đa 30 chương trình phân tích và 12 lần chấm công cụ. Cùng model và mức suy nghĩ như mọi pipeline khác.
2. Mỗi phiên lấy 2 công cụ cao nhất theo (gặp tài liệu bằng chứng + thấy đáp án) trên 35 task, bản nào không hơn công cụ gốc trên 15 task còn lại thì bỏ.
3. Lượt chạy thật trên 50 task train: H0 và mọi bản còn lại, 2 lượt; H0 và 3 bản đầu, đủ 5 lượt. Bản thắng: tỉ lệ giải đúng cao nhất, và phải hơn H0 đo cùng lúc. Không có thì DỪNG.
4. Xác nhận một lần: 300 task ngoài train/val/test (hai tập xác nhận của I-69 và I-71; chúng từng dùng để đo harness khác, không có gì được đưa lại cho tìm kiếm này), 2 lượt, giới hạn 25 lần gọi công cụ như bảng chính,
   bốn harness đo cùng đợt: H0, H0 + công cụ, hiện tại, hiện tại + công cụ. Hai phép so đăng ký, Holm ở mức một phía 0,025: (a) hiện tại + công cụ > hiện tại; (b) H0 + công cụ > H0. **GO** nếu (a) đạt. Lượt bị cổng gọi từ chối được chạy lại như luật cũ.
5. Ghép công cụ vào harness hiện tại là chép tệp công cụ, không sửa gì khác. Cả hai phần đều do pipeline tự tìm từ H0.

**Phải nói khi báo cáo:** B1, B2, B3 không có quyền viết công cụ; tầng 1 dùng nhãn tài liệu bằng chứng của task train. Hướng này do tôi chọn sau khi đo khoảng trống trên train bằng các biến thể tôi tự viết; đề bài của agent
không nêu biến thể nào, kết quả nào hay cơ chế nào trong đó (có kiểm thử chặn từ khoá). Chỉ dùng được khi kho tài liệu cố định.

**Thứ tự chạy:** phòng thí nghiệm I-72 và I-73 chờ I-76 xong để nhường hạn mức; test sớm I-72 vẫn chạy song song. Luật của chúng không đổi.

**Sửa cách chạy (05:20 UTC 2026-12-24, luật không đổi):** một công cụ chậm hơn mức 3 giây mỗi lần gọi vốn bị từ chối, nhưng chỉ sau khi chạy hết mọi truy vấn (một công cụ đã chạy 100 phút). Nay dừng ngay khi thời gian đã dùng cho thấy
trung bình chắc chắn vượt mức. Phiên của agent chạy tiếp từ chỗ đã lưu.

**Thêm một bảng mô tả khi phân tích (08:1x UTC 2026-12-24, trước mọi lượt chạy đầy đủ; không thêm phép kiểm định, không đổi luật GO):** mức tăng được tách theo task mà
bản nền chưa bao giờ giải được và task đã từng giải được. Nhóm được chia bằng 2 lượt cũ của bản nền ở phép xác nhận I-69/I-71, không bằng các lượt đang so: chia bằng chính các lượt đang so thì nhóm
"chưa bao giờ" luôn trông như có tăng. Cỡ nhóm: H0 236 chưa bao giờ, 64 đã từng; hiện tại 203 và 97. Mục đích: biết công cụ mở ra task mới hay chỉ làm chắc hơn các task vốn làm được lúc được lúc không.

## I-77 AGENT VIẾT KHÂU CHỐT ĐÁP ÁN (đăng ký 03:3x UTC 2026-12-24, trước phiên agent đầu tiên)
**Vì sao.** I-76 nhắm vào lượt chưa từng gặp đáp án. Đếm trên lượt train cho thấy còn một chỗ mất khác: đáp án đúng đã nằm trong kết quả tìm kiếm mà lượt vẫn trả lời sai (12% lượt của H0, 19% lượt của harness hiện tại;
số đúng tương ứng 17% và 24%). Pipeline hiện chưa có bước nào tách riêng hai chỗ mất này.

**Phép thử trước của tôi (chỉ trên train).** Một lần gọi mô hình đọc lại toàn bộ những gì lượt đã đọc rồi trả lời: 45% lượt mất đáp án trở thành đúng (60 lượt), 97% lượt đúng vẫn đúng (60 lượt), 7% lượt chưa gặp đáp án
thành đúng (15 lượt). Đây là lý do mở hướng này. Biến thể đó, các con số đó và cơ chế đó **không** được đưa cho agent, không được đưa vào harness; có kiểm thử chặn từ khoá trong đề bài.

**Cách làm** (`baselines/b4_answer.py`, `scripts/i77_run.py`). Agent viết hàm `answer(question, results, draft, chat, chat_many)`, chạy sau lần gọi công cụ cuối, tối đa 20 lần gọi mô hình. Vì phần này không gọi công cụ, áp nó lên
lượt đã lưu cho đúng kết quả của một lượt chạy trọn có nó, nên so được có và không có trên **cùng một lượt**, sai số nhỏ hơn nhiều so với chạy lại.

**Luật**
1. 3 phiên độc lập, mỗi phiên 10 lần thử. Mỗi lần thử: 80 lượt đã lưu của 35 task học (40 mất đáp án, 24 đúng, 16 chưa gặp), quy về tỉ lệ tự nhiên của ba nhóm. Chia task như I-76. Cùng model và mức suy nghĩ như mọi pipeline khác.
2. Mỗi phiên lấy 2 bản cao nhất, bỏ bản không hơn "giữ nguyên bản nháp" trên 80 lượt của 15 task chọn.
3. Các bản còn lại chạy trên mọi lượt train đã lưu của H0 (150) và của harness hiện tại (100). Bản thắng: mức tăng trung bình trên hai harness lớn nhất và phải dương. Không có thì DỪNG.
4. Xác nhận một lần trên lượt **đã lưu** của 300 task xác nhận I-69 và I-71 (2 lượt mỗi harness, chạy trước khi có ý tưởng này): mỗi lượt có và không có khâu mới. Kiểm định đổi dấu theo task, một phía 0,025, lần lượt: harness hiện tại
   (quyết định **GO**), rồi H0. Lượt không nộp đáp án giữ nguyên kết quả.
5. Nếu GO: đo lại bằng lượt chạy trọn, vì con số ở bước 4 bỏ qua khác biệt ngẫu nhiên giữa hai lần chạy.

**Phải nói khi báo cáo:** hướng này do tôi chọn sau phép thử ở trên; phòng thí nghiệm dùng đáp án của task train để chia ba nhóm; 300 task này cũng dùng cho I-76, nên hai kết quả không độc lập và là hai họ kiểm định riêng, mỗi họ 0,025;
khâu mới có thêm tối đa 20 lần gọi mô hình ngoài giới hạn của vòng lặp (số lần gọi công cụ không đổi).

**Sửa lỗi trong lúc chạy (03:41 UTC, trước lần chọn nào):** mã của agent có thể tự bắt lỗi, nên khi cổng gọi từ chối, lượt đó sẽ bị ghi thành "giữ nguyên bản nháp". Bộ chấm nay báo lỗi của cổng dù mã của agent đã nuốt nó, và lượt được
chạy lại. Kiểm tra 649 dòng đã ghi: không dòng nào dính lỗi này. Phiên của agent chạy tiếp từ chỗ đã lưu, kết quả cũ giữ nguyên.

**Sự cố vận hành (07:08 UTC 2026-12-24).** Trong lúc chờ phiên hạn mức mở lại, cổng thử sang hai tài khoản đã bị đăng xuất
và trả lỗi 401; sau 30 lần chờ, tiến trình lab của I-77 dừng. Không có lượt đo nào bị ghi sai (vẫn 649 dòng). Cả lab I-76 và
I-77 được chạy lại từ trạng thái đã lưu, với giới hạn chờ dài hơn (`LLM_AUTH_WAIT_MAX_N=900`). Luật và số lượt thử không đổi.

## I-78 AGENT LẬP BẢN ĐỒ CHỖ MẤT ĐIỂM (nháp 2026-12-24, chưa đăng ký, bàn với Gemini ở vòng 52)
**Vấn đề.** Ở I-76 và I-77, chính tôi đếm lượt train rồi chọn nơi mở phòng thí nghiệm. Bước chọn đó là việc của pipeline mà pipeline chưa làm được, và phải ghi chú khi báo cáo. I-78 để pipeline tự làm.

**Cách làm**
1. Một agent được chạy chương trình phân tích trên lượt train đã lưu của harness gốc (bước, lệnh gọi, kết quả, đúng/sai, đáp án hoặc kiểm tra của task train). Nó viết hàm `checkpoints(run)`: một dãy mốc theo thứ tự mà lượt đúng phải đi qua,
   tính được bằng mã. Mỗi lượt sai được gán vào mốc đầu tiên không qua.
2. Pipeline kiểm từng mốc bằng máy, không tin lời agent: lượt đúng phải qua mốc (ít nhất 90%); trong cùng một task, lượt qua mốc phải đúng nhiều hơn lượt không qua (khoảng tin cậy trên 0); mốc phải tính được trên task mà agent chưa thấy.
3. Trần của mỗi chỗ mất = tỉ lệ lượt mất ở đó x tỉ lệ đúng của lượt đã qua mốc.
4. Mở phòng thí nghiệm cho phần của harness nằm giữa hai mốc: công cụ (I-76), chương trình vòng lặp (I-72), khâu cuối (I-77). Số lần thử chia theo trần. Phần nào chấm được trên lượt đã lưu thì chấm ở đó, phần còn lại chạy thật.
5. Ghép bằng cách chép tệp, xác nhận một lần.

**Phép thử rẻ để quyết định đi tiếp:** 5 lần chạy bước 1-3 trên mỗi benchmark (chỉ lượt train của H0). Đi tiếp nếu ít nhất 4/5 lần cho cùng một thứ tự chỗ mất và các mốc qua được phép kiểm ở bước 2. AppWorld và TB2 không có "đáp án nằm trong kết quả"
nên đây cũng là phép thử xem ý tưởng có ra khỏi được bài tìm kiếm hay không.

**Điểm phải cẩn thận:** agent này chạy sau khi tôi đã biết câu trả lời trên BrowseComp-Plus, nên đề bài không được gợi ý hai chỗ mất đó (kiểm thử chặn từ khoá), và bằng chứng mạnh hơn phải đến từ AppWorld và TB2.

### I-78, ĐĂNG KÝ PHÉP THỬ ĐẦU (05:4x UTC 2026-12-24, trước phiên agent đầu tiên; thay các phần nháp khi có khác biệt)
Đã dựng: `baselines/b4_lossmap.py`, `scripts/i78_run.py`, 15 kiểm thử.
- **Dữ liệu:** lượt train trọn vẹn của H0 (tối đa 3 mỗi task) và của chính pipeline chính (tối đa 5 mỗi task). 70% task cho agent, 30% giữ lại:
  BrowseComp-Plus 270/112 lượt, AppWorld 275/117, TB2 174/73. Hàm `checkpoints(run, others)` không thấy đúng/sai và không thấy câu trả lời đã nộp; `others` là các lượt khác của cùng task, có đúng/sai.
- **Mốc hợp lệ** trên task của agent: ít nhất 90% lượt đúng đi qua, và trong cùng một task lượt đi qua đúng nhiều hơn (cận dưới 5% theo task trên 0, ít nhất 3 task). Trên task giữ lại: ít nhất 80% và chênh lệch dương. Mốc không hợp lệ thì không
  định vị gì.
- **Trần của mỗi phần** (công cụ, vòng lặp, bước cuối) = tỉ lệ lượt mất ở đó x tỉ lệ đúng của lượt đã qua mốc đó.
- **Phiên:** 5 phiên độc lập mỗi benchmark, 20 chương trình tìm hiểu, 8 lần đo bản đồ; lấy bản đồ định vị được nhiều lượt sai nhất.
- **Luật:** một phiên "giữ được" nếu ít nhất nửa số mốc hợp lệ vẫn hợp lệ trên task giữ lại. Một benchmark "rõ" nếu 4/5 phiên giữ được và 4/5 phiên nêu cùng một phần đứng đầu. **GO** nếu ít nhất 2/3 benchmark rõ. Khi đó mới nối vào các phòng thí nghiệm.
- **Hạn chế biết trước:** chỉ 8 (BrowseComp-Plus), 19 (AppWorld), 7 (TB2) task của agent có cả lượt đúng lẫn sai, nên phép kiểm yếu ở hai bài. Bản đồ rỗng dồn hết vào "bước cuối", nên đồng thuận về "bước cuối" chỉ có nghĩa khi phiên giữ được mốc.
  Tôi đã thử máy đo bằng một mốc tự viết trên BrowseComp-Plus (đáp án có trong kết quả tìm kiếm): hợp lệ ở cả hai tập. Mốc đó không có trong đề bài của agent.

### Tài liệu gần nhất cho I-76, I-77, I-78 (đọc 05:4x UTC 2026-12-24)
Bản HTML bị cắt khi đọc; chỗ ghi (*) đã được đối chiếu với toàn văn, còn lại lấy từ bản tóm của trình đọc và phải kiểm trước khi trích.
- **Self-Index (2609.19656), gần I-76 nhất về kết quả** (*): chỉ viết lại khoá chỉ mục của tài liệu, giữ nguyên agent, trên BrowseComp-Plus đủ câu. Với BM25: GPT-5.4-nano 36,5 lên 64,9; GPT-OSS-120B 31,1 lên 58,9; Gemini-3.7-Flash 61,9 lên 76,0.
  Làm giàu cả kho một lượt (SPIKE) chỉ lên 47,6 với GPT-5.4-nano. Nghĩa là phần tìm kiếm còn khoảng trống rất lớn, đúng chỗ I-76 nhắm. Khác I-76: LLM viết lại chỉ mục theo truy vấn tự sinh, không viết chương trình, không ghép với tối ưu harness;
  không thấy lặp lại hay khoảng tin cậy cho BrowseComp-Plus.
- **AT-AT (2610.34679)**: agent viết lại mã và mô tả công cụ từ lượt đã lưu, chấm bằng chạy lại. Telecom +7,3 (p 0,003), hai miền còn lại không rõ. Không có bài tìm kiếm, không ghép với sửa vòng lặp.
- **2611.30243 (I-77)**: đoạn chứa đáp án đưa thẳng vào ngữ cảnh mà mô hình vẫn thường trả lời sai hoặc không trả lời. Bài đo hiện tượng, không thấy thử khâu sửa cuối lượt nào ngoài bước xin lại câu trả lời.
- **2610.27889 (mọi thí nghiệm)**: tối ưu harness chủ yếu làm câu "lúc được lúc không" thành "luôn được", ít mở ra câu chưa từng giải. Nên báo thêm: phần tăng đến từ câu H0 từng giải được hay từ câu H0 chưa bao giờ giải.
- **2610.37276 (I-78)**: chia ngân sách chấm giữa lúc tìm và lúc chọn, không chia theo phần của harness. Chưa thấy bài nào cho agent viết mốc rồi kiểm mốc bằng kết quả đúng/sai để chọn phần cần sửa. HarnessCompass (2608.01918) gán nguyên nhân bằng lời của LLM.

## I-79 CÔNG CỤ ĐƯỢC PHÉP GỌI MÔ HÌNH (nháp 2026-12-24, chưa đăng ký, chỉ làm sau khi I-76 có kết quả)
Ở I-76 công cụ chỉ là mã thuần. Self-Index cho thấy phần LLM làm trong khâu tìm có thể đáng nhiều điểm hơn. I-79 giữ nguyên phòng thí nghiệm I-76, chỉ thêm quyền: công cụ được gọi mô hình cố định, có giới hạn số lần mỗi truy vấn. Dùng quyền đó
làm gì là việc của agent.
- **Đối chứng:** bản thắng của I-76 (cùng phòng thí nghiệm, không có quyền gọi mô hình), để biết quyền này đáng bao nhiêu.
- **Giới hạn thực tế:** kho có 100.195 tài liệu nên gọi mô hình cho cả kho là quá hạn mức; chỉ gọi lúc truy vấn. Chấm tầng 1 cũng tốn lượt gọi, nên phải dùng ít truy vấn hơn (khoảng 500) và ít lần chấm hơn (6). Con số chốt khi biết I-76 dùng bao nhiêu.
- **Hỏi Gemini:** số lần gọi trong công cụ có làm so sánh "25 lần gọi công cụ" mất công bằng không, và phải báo thế nào.

## I-80 ĐO CÁC PHIÊN BẢN TIỀM NĂNG TRÊN TEST CHÍNH THỨC (đăng ký 09:2x UTC 2026-12-24, trước mọi lượt test)
**Vì sao.** Người dùng yêu cầu: «Chạy các phiên bản tiềm năng trên tập test đi». Đây là phép đo thêm; luật và phép xác nhận trên 300 câu của I-76 và I-77 giữ nguyên.

**Đo cái gì.** BrowseComp-Plus, đúng 100 câu test của bảng chính, 3 lượt mỗi câu, giới hạn 25 lần gọi công cụ, cùng model và mức suy nghĩ (`scripts/i80_test.py`).
| Phần | Phiên bản | Lượt chạy |
|---|---|---|
| 1 | khâu chốt đáp án (I-77) gắn sau H0 và sau DiffFork | 600 lượt test đã lưu của bảng chính, mỗi lượt có và không có khâu này |
| 2 | H0; H0 + công cụ (I-76); hiện tại; hiện tại + công cụ | chạy mới, xen kẽ theo từng lượt |
| 3 | MR (I-70, bản cao nhất ở phép xác nhận I-69/I-70) | chạy mới, sau phần 2 |

Khâu chốt đáp án cũng được gắn lên mọi lượt chạy mới, nên có luôn bản ghép cả hai (hiện tại + công cụ + khâu chốt).

**Bản nào được đo.** Lấy theo điểm mà mỗi phòng thí nghiệm đã đăng ký, không chọn bằng tay:
- Công cụ: điểm (gặp tài liệu bằng chứng + thấy đáp án) cao nhất tính đến lúc này và hơn công cụ gốc trên 15 câu agent chưa thấy. Phòng thí nghiệm I-76 **chưa xong** (phiên 2 được 11/12 lần chấm, phiên 3 chưa bắt đầu), nên đây là bản tạm.
- Khâu chốt: bản có điểm cao nhất trong các bản qua được bước kiểm của phòng thí nghiệm I-77, lấy ngay khi phòng thí nghiệm xong. Bước `choose` chưa chạy, nên đây cũng là bản tạm.
Hai bản này được chép ra và không đổi nữa. Nếu sau này pipeline chọn bản khác thì phải nói rõ và báo cả hai.

**So sánh đăng ký** (đảo dấu theo task, một phía, Holm ở mức 0,025 trên cả bốn): (1) DiffFork + khâu chốt > DiffFork trên lượt của bảng chính; (2) hiện tại + công cụ > hiện tại; (3) hiện tại + công cụ + khâu chốt > hiện tại;
(4) MR > hiện tại. Chỉ kết luận khi đủ cả bốn; số giữa chừng chỉ là mô tả. Các so sánh với H0 là mô tả. "Hiện tại" là harness DiffFork sau bước tỉa; hàng DiffFork 32,0% của bảng chính là bản trước bước tỉa.

**Không được làm.** Không đưa kết quả test cho agent nào, không dùng để chọn, sửa hay dừng một phiên bản, không bỏ phiên bản thua khỏi báo cáo. Vì nhiều phiên bản cùng được đo trên test, con số cao nhất ở đây bị lệch lên; kết luận chính vẫn dựa vào
phép xác nhận trên 300 câu.

**Không đo ở đây: bản chạy dài s2t1 (I-72).** Nó dùng gần 100 bước mỗi lượt, tức không cùng giới hạn 25 lần gọi, và một lượt test 100 câu tốn khoảng 400 triệu token. Test sớm của nó trên 100 câu mới đã có 523/600 lượt và sẽ chạy nốt.

**Thứ tự hạn mức.** Phòng thí nghiệm I-77 và I-76 chạy nốt (rẻ), rồi tới I-80. `choose` của I-77, I-78, lượt chạy đầy đủ của I-76 và test sớm I-72 chờ I-80 xong.

**Phải nói khi báo cáo:** như I-76 và I-77 (hướng do tôi chọn, có dùng nhãn train, B1–B3 không có quyền viết công cụ, khâu chốt thêm lần gọi mô hình).

**Bản công cụ đã chốt (09:13 UTC 2026-12-24, trước mọi lượt test):** `s2t9`. Trên 35 câu học: gặp tài liệu bằng chứng 46,1% → 58,9%, đáp án có trong phần đọc được 26,4% → 30,0%. Trên 15 câu agent chưa thấy: gặp tài liệu 22,5% → 32,5%, nhưng đáp án
trong phần đọc được **giảm** 10,8% → 2,5%. Tổng hai điểm (33,3 → 35,0) vẫn hơn công cụ gốc nên qua được bước kiểm đã đăng ký, chỉ qua sát nút.

### I-80, phần 1: khâu chốt đáp án trên các lượt test đã lưu (13:10–14:05 UTC 2026-12-24)
**Bản đã chốt lúc 13:10:** `s3t3` (I-77). Trên 35 câu học 27,8% → 34,2%, trên 15 câu agent chưa thấy 13,0% → 19,6%. Đó là một lần gọi mô hình: đọc lại mọi kết quả đã tìm cùng câu trả lời nháp rồi viết lại câu trả lời, được phép suy đoán khi bằng chứng
không nói thẳng.

**Lỗi ghép dữ liệu, tìm ra và sửa sau khi đã thấy số đầu tiên.** File quá trình chạy của lượt 1 hàng DiffFork (nhãn `b4v8_browsecomp_plus_test`) đã bị ghi đè ngày 12-10 bởi lượt test của harness sau bước tỉa, vì trùng nhãn. Điểm "trước" là của lượt cũ, còn khâu
chốt chạy trên lượt mới, nên số in ra đầu tiên (32,0% → 36,3%, tốt hơn 14 câu, kém hơn 6 câu) **không dùng được**. Phát hiện nhờ chấm lại cả hai phía (`scripts/i80_rejudge.py`): câu trả lời nháp của riêng nhóm này lệch điểm đã lưu 5,3% số lượt, các nhóm khác 0–0,2%.
- Mọi dữ liệu khác khớp: 300 lượt H0, lượt 2 và 3 của DiffFork, 1.200 lượt dành cho phép xác nhận I-77, 1.400 lượt train của phòng thí nghiệm I-77. Điểm 32,0% của bảng chính không đổi (lấy từ dòng kết quả, không lấy từ file bị ghi đè).
- `b4_answer.case` nay từ chối file không cùng lượt với dòng kết quả.
- **Sửa phép so sánh (1):** lượt hỏng được thay bằng một lượt chạy mới của đúng harness đó (`i80_test.py replace`). Quyết định này có sau khi thấy số của hai lượt hợp lệ, nhưng lượt mới là ngẫu nhiên và được dùng dù ra sao.

| Lượt chạy | Trước | Có khâu chốt | Chênh (khoảng 95%) | Sai thành đúng / đúng thành sai |
|---|---|---|---|---|
| H0, 3 lượt | 23,7% | 27,3% | +3,7 (+1,7 đến +5,7) | 11 / 0 |
| DiffFork, 2 lượt hợp lệ | 31,5% | 37,0% | +5,5 (+2,5 đến +8,5) | 11 / 0 |
| DiffFork sau bước tỉa, lượt test duy nhất đã lưu | 33/100 | 35/100 | +2,0 (0 đến +5,0) | 2 / 0 |

**Bộ chấm có tạo ra chênh lệch này không.** Không: chấm lại hai lần nữa cho H0 ra +3,5 (+1,5 đến +5,7). Coi câu trả lời nêu nhiều đáp án là sai thì H0 còn +2,8 (+0,3 đến +5,3). DiffFork, 2 lượt hợp lệ: chấm lại +5,5 (+2,5 đến +9,0); coi nêu nhiều đáp án là sai thì +6,5 (+3,0 đến +10,5).

**Phải nói khi báo cáo.** Khâu này làm agent chịu đoán hơn, và bộ chấm của BrowseComp-Plus không phạt đoán sai. H0: số lượt không đưa ra đáp án giảm 215 → 151, số lượt đưa đáp án sai tăng 14 → 67, số lượt đúng tăng 71 → 82. DiffFork (200 lượt): 116 → 78, 21 → 48, 63 → 74.
Số trên là số giữa chừng, chưa phải kết luận: chờ đủ bốn phép so sánh.

**DiffFork đủ 3 lượt (18:14 UTC, gồm lượt chạy thay; thay cho dòng "2 lượt hợp lệ" ở bảng trên).** 32,0% → 36,7%, +4,7 (+2,0 đến +7,7); lượt sai thành đúng 15, đúng thành sai 1; theo câu: hơn ở 13, kém ở 1. Chấm lại hai lần nữa cho cả hai phía: +4,8 (+2,3 đến +7,8); coi nêu nhiều đáp án là sai: +5,5 (+2,5 đến +8,8). Không đưa ra đáp án 173 → 115, đưa đáp án sai 32 → 75, đúng 96 → 110 (một lượt đúng nằm trong nhóm không cam kết đáp án, nên ba số trước cộng dư 1).

**Phần 2 và lượt thay thế, số giữa chừng lúc 16:00 UTC (hết hạn mức từ 14:43, 18:00 mở lại).** Lượt mới thay lượt hỏng của DiffFork: 33/100 (lượt cũ 33/100), chưa chạy khâu chốt. Mỗi bản mới một lượt, chỉ để mô tả: H0 19/100, H0 + công cụ tìm kiếm 29/100, DiffFork sau bước tỉa 29/100, bản đó + công cụ đang ở câu 62/100. Mỗi bản còn hai lượt nữa.

**18:14 UTC.** Bốn bản mới xong lượt đầu, mỗi bản 100 câu, chỉ để mô tả: H0 19, H0 + công cụ 29, DiffFork sau bước tỉa (`current`) 29, bản đó + công cụ 32. Chưa kết luận.

**18:50 UTC.** Hai lượt mỗi bản (200 lượt chạy), chỉ để mô tả: H0 21,0%, H0 + công cụ 27,0%, `current` 29,5%, `current` + công cụ 35,0%. Khâu chốt mới có trên lượt đầu (100 lượt chạy): H0 + công cụ 32, `current` 31, `current` + công cụ 36. Còn lượt 3 và bản MR.

**19:36 UTC, đủ 3 lượt cho bốn bản mới (300 lượt chạy mỗi bản), còn thiếu MR.** Chưa kết luận: phép so sánh thứ ba phụ thuộc vào MR qua phép sửa Holm.
| Bản | Không khâu chốt | Có khâu chốt |
|---|---|---|
| H0 | 23,0% | 27,7% |
| H0 + công cụ | 26,0% | 29,0% |
| DiffFork sau bước tỉa (`current`) | 29,7% | 33,3% |
| `current` + công cụ | 35,7% | 41,0% |

| So sánh | Chênh (khoảng 95%) | Câu hơn / kém | p một phía |
|---|---|---|---|
| `current` + công cụ + khâu chốt, so với `current` (đăng ký) | +11,3 (+6,3 đến +16,7) | 29 / 4 | < 0,0001 |
| DiffFork bảng chính + khâu chốt, so với không có (đăng ký) | +4,7 (+2,0 đến +7,7) | 13 / 1 | 0,0008 |
| `current` + công cụ, so với `current` (đăng ký) | +6,0 (+0,7 đến +11,7) | 21 / 10 | 0,0227 |
| `current` + khâu chốt, so với `current` (mô tả) | +3,7 (+1,3 đến +6,3) | 10 / 1 | |
| H0 + công cụ, so với H0 (mô tả) | +3,0 (−1,7 đến +8,0) | 14 / 10 | |
| H0 + cả hai, so với H0 (mô tả) | +6,0 (+1,3 đến +11,0) | 18 / 8 | |

Dự đoán ghi trước ("`s2t9` nhiều khả năng không tăng") hiện không đúng. H0 chạy cùng đợt 23,0%, sát 23,7% của bảng chính, nên hai đợt so được với nhau. I-82 giữ nguyên thiết kế đã commit ở `303535e`, trước khi có các số này; không sửa theo số test.

**Phần tăng đến từ đâu** (chỉ để mô tả, không đưa lại cho agent hay bước chọn nào; xếp loại câu bằng 3 lượt H0 cũ của bảng chính, đo bằng lượt mới nên không bị lệch do chọn):
| Loại câu | Số câu | H0 | `current` | `current` + công cụ | thêm khâu chốt |
|---|---|---|---|---|---|
| H0 chưa từng đúng (0/3) | 67 | 2,5% | 7,0% | 14,9% | 19,9% |
| lúc được lúc không | 19 | 38,6% | 64,9% | 64,9% | 73,7% |
| luôn đúng (3/3) | 14 | 100% | 90,5% | 95,2% | 97,6% |

Khoảng hai phần ba mức tăng của bản ghép đến từ câu H0 chưa từng đúng (11,7 trên 18,0 điểm), khác nhận xét chung của 2610.27889 rằng tối ưu harness chủ yếu làm ổn định câu đã từng giải được. Trong 62 câu mà H0 sai cả 6 lượt, bản ghép đủ giải được 19 câu ít nhất một lần, `current` 5 câu.

### I-76, điểm của phòng thí nghiệm có đoán được câu mới không (09:55 UTC 2026-12-24, chỉ train, không gọi mô hình; `scripts/i76_transfer.py`)
Chấm lại 12 công cụ đã có trên 15 câu agent chưa thấy (bỏ 1 bản chậm hơn 1 giây mỗi lần gọi). Agent không được thấy các số này, luật I-76 không đổi.
| Chỉ số | Công cụ gốc | 9 bản cuối của phiên 2 (t3–t11), câu đã học | cùng 9 bản, câu chưa thấy | Tương quan hạng đã học / chưa thấy (12 bản) |
|---|---|---|---|---|
| gặp tài liệu bằng chứng | 46,1% / 22,5% | 50,7–60,4% | 32,5–36,7% (cả 9 bản đều tăng) | +0,47 |
| đáp án có trong phần đọc được | 26,4% / 10,8% | 20,0–30,0% | 2,5–11,7% (8/9 bản giảm) | −0,58 |
| tổng hai điểm (điểm dùng để chọn) | | | | −0,15 |

- **Tìm đúng tài liệu thì chuyển được sang câu mới; chọn đoạn nào để hiện ra thì không.** Điểm tổng đang dùng để chọn gần như không đoán được câu mới.
- **Giới hạn:** ở 15 câu này công cụ gốc chỉ hiện đáp án ở 4 câu, nên cột thứ hai dựa trên rất ít câu. Bản `s2t9` giảm ở cả 4 câu đó. Đây là dấu hiệu, chưa phải kết luận.
- **Dự đoán ghi trước I-80:** `s2t9` nhiều khả năng không tăng, có thể giảm tỉ lệ trả lời đúng trên test.

### I-80, KẾT LUẬN (04:17 UTC 2026-12-25; đủ 300 lượt cho cả năm bản, phân tích đúng một lần)
| Bản | Không khâu chốt | Có khâu chốt |
|---|---|---|
| H0, lượt của bảng chính | 23,7% | 27,3% |
| DiffFork, lượt của bảng chính | 32,0% | 36,7% |
| H0, chạy mới | 23,0% | 27,7% |
| H0 + công cụ | 26,0% | 29,0% |
| DiffFork sau bước tỉa (`current`) | 29,7% | 33,3% |
| `current` + công cụ | 35,7% | 41,0% |
| MR | 34,3% | 37,7% |

| So sánh đăng ký (xếp theo p) | Chênh (khoảng 95%) | Câu hơn / kém | p một phía | Ngưỡng Holm | |
|---|---|---|---|---|---|
| `current` + công cụ + khâu chốt > `current` | +11,3 (+6,3 đến +16,7) | 29 / 4 | < 0,0001 | 0,0063 | **đạt** |
| DiffFork + khâu chốt > DiffFork (bảng chính) | +4,7 (+2,0 đến +7,7) | 13 / 1 | 0,0008 | 0,0083 | **đạt** |
| MR > `current` | +4,7 (+0,7 đến +8,7) | 19 / 5 | 0,0220 | 0,0125 | không đạt |
| `current` + công cụ > `current` | +6,0 (+0,7 đến +11,7) | 21 / 10 | 0,0227 | 0,0250 | không đạt (phép trước đã trượt) |

Mô tả, không phải kết luận: H0 + công cụ so với H0 +3,0 (−1,7 đến +8,0); H0 + công cụ + khâu chốt so với H0 +6,0 (+1,3 đến +11,0); `current` + khâu chốt so với `current` +3,7 (+1,3 đến +6,3); MR + khâu chốt so với `current` +8,0 (+3,7 đến +12,7).

**Nói được gì.** Khâu chốt do agent viết làm tăng tỉ lệ đúng trên test. Bản ghép cả công cụ và khâu chốt hơn `current` 11,3 điểm. Riêng công cụ và riêng MR chưa đủ bằng chứng.

**Chưa nói được gì.** Đây chưa phải kết quả của pipeline trọn vẹn:
- Công cụ và khâu chốt là bản tạm, lấy khi phòng thí nghiệm chưa chạy xong bước chọn. Tôi chọn hướng tìm (công cụ, khâu cuối) và cách ghép; bước I-82 mới để pipeline tự ghép.
- Bảy bản cùng được đo trên test, nên con số cao nhất (41,0%) lệch lên. Kết luận chính vẫn là phép xác nhận trên 300 câu khác.
- Khâu chốt làm agent đoán nhiều hơn, và BrowseComp-Plus không phạt đoán sai. Khâu này thêm một lần gọi mô hình. B1–B3 không có quyền viết công cụ hay khâu cuối.
- Nếu pipeline sau này chọn bản khác thì báo cáo cả hai. Không đưa số nào ở đây cho agent, không sửa hay dừng phòng thí nghiệm nào vì chúng.

## I-81 PHÒNG THÍ NGHIỆM TỰ BIẾT KHI ĐANG HỌC THUỘC (nháp 2026-12-24, chưa đăng ký, bàn với Gemini ở vòng 52)
**Vấn đề.** Trong mọi phòng thí nghiệm (I-72, I-76, I-77), agent thử nhiều lần trên cùng một nhóm câu và nhìn điểm sau mỗi lần. Câu chưa thấy chỉ được dùng một lần, ở cuối, để loại. Tới lúc đó cả phiên có thể đã đi theo tín hiệu chỉ đúng với nhóm câu đã học.
**Thay đổi ở pipeline** (không nói cho agent nên làm công cụ kiểu gì):
1. Mỗi phiên có cách chia câu học / câu giấu riêng, sao cho mỗi câu train là câu giấu của ít nhất một phiên.
2. Mỗi lần chấm đều chấm cả nhóm giấu. Agent chỉ được báo khi hai nhóm lệch nhau quá một ngưỡng có nhiễu, theo kiểu "holdout dùng lại được" (Dwork và cộng sự, Science 2015), nên nhóm giấu không bị học theo.
3. Chọn bản thắng bằng mức hơn bản gốc theo từng câu trên nhóm giấu, gộp mọi phiên, và từng chỉ số phải không giảm rõ rệt. Không cộng hai chỉ số thành một.
**Phép thử loại sớm, không gọi mô hình** (`scripts/i81_choice.py`, chốt luật 16:0x UTC 2026-12-24, trước khi chấm bất kỳ công cụ nào trên câu xác nhận; script từ chối chạy khi phép xác nhận I-76 chưa xong, nên không ảnh hưởng tới I-76):
- **Dữ liệu:** mọi công cụ mà ba phiên I-76 đã đo, chạy lại trên truy vấn cũ của H0 ở 300 câu xác nhận (600 lượt của I-69 và I-71). Lần đầu đọc nhãn tài liệu bằng chứng của 300 câu này, chỉ để chấm, không agent nào được thấy.
- **Luật A (I-76 đang dùng):** hai bản tốt nhất mỗi phiên theo tổng hai điểm trên câu đã thấy, bỏ nếu tổng trên câu giấu không hơn bản gốc, rồi lấy tổng cao nhất. I-76 còn chọn tiếp bằng lượt chạy đủ; phép thử này không mô phỏng bước đó.
- **Luật B (I-81):** chỉ nhìn câu giấu, không cộng điểm. Với mỗi công cụ, lấy chỉ số kém hơn trong hai chỉ số (mức hơn bản gốc chia cho sai số chuẩn), rồi chọn công cụ có số này cao nhất, nếu trên 0.
- **Cách so:** rút lại 2.000 lần các câu học và câu giấu, mỗi lần cho hai luật chọn, lấy mức hơn bản gốc trung bình trên 300 câu xác nhận của bản được chọn.
- **Đi tiếp nếu** B hơn A ít nhất 1 điểm ở một chỉ số và không kém quá 1 điểm ở chỉ số kia. Nếu không thì bỏ I-81.
- **Giới hạn:** ba phiên I-76 dùng chung một cách chia 35/15, nên phép thử chỉ kiểm phần chọn (3), chưa kiểm phần chia riêng (1) và phần báo cho agent (2). Tôi đã biết trước từ `i76_transfer.py` rằng tổng hai điểm trên câu đã thấy không đoán được 15 câu giấu.

## I-82 BƯỚC GHÉP CỦA PIPELINE (nháp 16:06 UTC 2026-12-24; đăng ký sau vòng 52 với Gemini, trước lượt chạy đầu tiên; `scripts/i82_merge.py`)
**Vấn đề.** Các phần được tìm riêng, đều bắt đầu từ H0: harness (pipeline chính, I-69), công cụ tìm kiếm (I-76), khâu chốt đáp án (I-77). Chưa có bước nào quyết định phần nào ở chung được với phần nào. Trong I-80, chính tôi chọn cách ghép. Bước này để pipeline tự chọn bằng số đo.
**Cách làm** (chỉ dùng 50 câu train):
1. Ba harness nền: H0, DiffFork sau bước tỉa, MR. Mỗi nền chạy có và không có công cụ của I-76: 6 bản, 3 lượt mỗi câu, chạy xen kẽ. Phần nào chưa có bản thắng thì bỏ khỏi bảng.
2. Khâu chốt của I-77 chạy sau lần gọi công cụ cuối, nên đo ngay trên các lượt đó: tổng cộng 12 cách ghép.
3. Ba bản đứng đầu chạy thêm 3 lượt. Cách ghép giải đúng nhiều nhất thắng; bằng nhau thì lấy bản ít phần hơn. H0 cũng nằm trong bảng, nên bước này có thể trả về H0.
4. **Xác nhận một lần:** bản thắng và DiffFork sau bước tỉa, chạy mới xen kẽ trên 300 câu xác nhận, 2 lượt mỗi câu. **GO** nếu p một phía ≤ 0,025.
5. Nếu GO: đo một lần trên 100 câu test chính thức, 3 lượt, và báo cáo dù kết quả ra sao.

**Phải nói khi báo cáo:** 50 câu train đã được mọi khâu tìm trước dùng, nên điểm train của mọi bản đều cao hơn thật; chỉ số xác nhận mới tính. 300 câu xác nhận đã dùng để đo I-69, I-71, I-76, I-77, nhưng không kết quả nào ở đó quyết định phần nào được vào bảng ghép. B1, B2, B3 không có quyền viết công cụ hay khâu chốt.
**Chưa gồm:** chương trình cả lượt của I-72, vì nó được viết cho 100 lần gọi công cụ, còn mọi bản ở đây chỉ có 25.
**Hỏi Gemini (Q86):** chọn trong 12 cách ghép bằng 50 câu có quá nhiễu không; có nên cho một agent tìm tiếp trên bản đã ghép thay vì chỉ chọn.

**Mô phỏng trước khi chạy** (`scripts/i82_sim.py`, 300 lần mỗi dòng, độ lớn tác dụng là số giả định, không phải số đo; 3 lượt rồi thêm 3 lượt cho 3 bản đầu):
| Tình huống giả định | Bản được chọn | Bản tốt nhất có thể | Ghép hết mọi phần | Nền tốt nhất, không ghép |
|---|---|---|---|---|
| phần nào cũng giúp | 44,4% | 45,3% | 45,3% | 34,5% |
| công cụ gây hại | 39,3% | 40,3% | 36,3% | 34,5% |
| công cụ chỉ gây hại khi đi với MR | 40,4% | 40,8% | 34,2% | 34,5% |
| chỉ nền có tác dụng | 34,5% | 35,2% | 35,2% | 34,5% |

- Chọn bằng 50 câu mất khoảng 1 điểm so với chọn đúng tuyệt đối. Khi có phần gây hại, nó hơn cách "ghép hết" 3–6 điểm. Tăng lên 5 + 5 lượt chỉ thêm khoảng 0,4 điểm, nên giữ 3 + 3.
- **Mô phỏng chưa tính:** công cụ và khâu chốt đã được viết khi nhìn 35 trong 50 câu này, nên bước chọn sẽ hơi thiên về việc giữ chúng. Vì vậy vẫn cần bước xác nhận trên 300 câu khác.

**Tài liệu liên quan tới I-82** (tìm và đọc 2026-12-24; các bài đánh dấu (†) đọc từ chữ trích trong PDF, 2605.05716 và 2609.02889 đọc qua một agent đọc trang, phần đầu nguyên văn, phần cuối chỉ có tóm tắt):
- **HarnessBank (2607.13683) (†), quan trọng nhất và trước đây chưa có trong ghi chú:** tự cải tiến harness, đo trên cả ba benchmark của ta. Một kho giữ các bản tốt theo cơ chế, agent (Claude Opus 4.8) tạo bản mới hoặc ghép lại cơ chế của các bản khác nhau, cổng lọc là kiểm định theo cặp z ≥ 1,96 trên câu train. Model Qwen3.6-27B, 3 lượt mỗi câu, tập test tách riêng: TB2 36,1 → 45,4; BrowseComp+ 16,9 → 30,8; AppWorld 41,3 → 56,7. Model, cách chia câu và cách chạy đều khác ta nên không đặt số cạnh nhau được, nhưng phải nêu trong phần liên quan của báo cáo.
- **HarnessCompass (2608.01918) (†):** hai nhánh tìm song song trong mỗi vòng (cấu trúc / hướng dẫn) rồi ghép vào bản thắng. Agent đọc và giữ sửa đổi "có ích độc lập", không đo từng cách ghép. SWE-bench Verified, 50 câu học, 450 câu giữ lại: 51,6 → 60,4.
- **HarnessX (2606.14249) (†):** ghép qua giao diện có kiểu; tác giả nói rõ mọi mức tăng đo trên chính tập dùng để tìm.
- **2605.05716:** thử đủ 32 cách ghép của 5 phần có sẵn: ở mọi thiết lập, có một tập con bằng hoặc hơn bản ghép hết (HotpotQA, Llama-8B, 10 seed: 0,233 so với 0,177; các model khác chỉ có một seed). Không có khâu tìm, chọn trên chính tập đo.
- **2609.02889 (ALFWorld, WebShop):** tối ưu riêng bốn phần của lời nhắc: tổng mức tăng riêng lẻ +0,164 nhưng bản đủ bốn phần chỉ +0,015. Phần tốt nhất được nhận ra bằng số đo trên test.
- **Điều rút ra:** ghép hết thường không phải cách tốt nhất, nên I-82 đáng làm. Phần có thể mới của I-82 hẹp: các phần **khác loại** (vòng lặp, công cụ tìm kiếm, khâu chốt) do các phiên tìm riêng viết ra từ cùng H0; đo **mọi** cách ghép trên câu train; khâu chốt đo miễn phí trên cùng lượt chạy; một lần xác nhận trên câu khác. Không được nói "bài đầu tiên ghép harness".

## I-83 AGENT VIẾT KHÂU CUỐI CÓ CÔNG CỤ (ý tưởng và đăng ký 19:5x UTC 2026-12-24, trước phiên agent đầu tiên; `baselines/b4_close.py`, `scripts/i83_run.py`)
**Vì sao.** I-77 chỉ làm được ở bài kết thúc bằng một câu trả lời (chữ vào, chữ ra). Đếm lượt **train** đã lưu trên cả ba benchmark cho thấy lượt trượt nào cũng đi qua một chỗ chung: chính agent tự kết thúc, khi còn rất nhiều lượt gọi công cụ.
| Lượt train | Số lượt trượt | Do agent tự kết thúc | Số bước trung vị của lượt trượt / giới hạn |
|---|---|---|---|
| AppWorld, H0 | 35/150 | 35 | 13/40 |
| AppWorld, pipeline chính | 34/312 | 34 | 15/40 |
| TB2, H0 | 41/76 | 41 | 9/100 |
| BrowseComp-Plus, H0 | 124/150 | 124 | 5/25 |
| BrowseComp-Plus, pipeline chính | 224/273 | 224 | 21/25 |

**Cách làm.** Agent phòng thí nghiệm viết `close(task, steps, act, chat, chat_many, tools, left)`, chạy sau khi vòng lặp của harness kết thúc, trong môi trường còn mở; được gọi tiếp công cụ trong phần giới hạn còn lại, được nộp lại, hoặc không làm gì. Đề bài không nêu cơ chế nào.
- **Đo rẻ và ghép cặp:** một lượt đã lưu được dựng lại bằng cách thực hiện lại đúng các lệnh gọi công cụ của nó (không gọi mô hình), rồi khâu mới chạy tiếp từ đó. Đối chứng là kết quả đã lưu của chính lượt ấy. Lượt nào môi trường không dựng lại đúng thì bỏ từ đầu (`base`).
- **Giới hạn giữ nguyên:** tổng số lần gọi công cụ của cả lượt không vượt giới hạn của benchmark. Khâu mới có tối đa 60 lần gọi mô hình.
- Bản giao ra là harness của pipeline chính cộng tệp `closing_part.py`.

**Luật, benchmark đầu tiên là AppWorld:**
1. Vật liệu: lượt train của H0 và của các harness mà pipeline chính từng giữ (bỏ các lượt của `end_giveup`, vì luật đó do người viết). 70% task cho agent, 30% giấu, chia riêng nhóm task có lượt trượt.
2. 3 phiên, mỗi phiên 8 lần thử, mỗi lần 40 lượt trượt và 60 lượt đúng. Điểm = tỉ lệ đúng khi hai nhóm có cỡ tự nhiên. Mỗi phiên đưa 2 bản đi tiếp nếu hơn "không làm gì" cả trên task đã học lẫn task giấu.
3. Chọn: chạy các bản còn lại ở cuối mọi lượt train của H0 và của harness cuối; bản có mức tăng trung bình lớn nhất thắng, phải trên 0.
4. **Xác nhận một lần:** harness cuối của pipeline chính chạy mới trên 250 task chưa dùng (mọi task train, dev, test_normal ngoài các tập của dự án, thêm task test_challenge chọn ngẫu nhiên cho đủ 250), 2 lượt; khâu mới chạy ở cuối chính các lượt đó. Lượt không dựng lại được tính là không đổi. **GO** nếu p một phía ≤ 0,025.
5. Nếu GO: chạy khâu mới ở cuối 5 lượt test đã lưu của DiffFork trên 99 task test chính thức (cách ghép cặp của I-80 phần 1), báo cáo dù ra sao. Nội dung task test không được in hay xem.

**Phải nói khi báo cáo:** chỗ mở phòng thí nghiệm (cuối lượt) do tôi chọn sau khi đếm lượt train, chưa phải pipeline tự chọn (đó là việc của I-78). Agent được xem các kiểm tra bị trượt của **task train**; B1, B2, B3 chỉ được biết đúng/sai. Bản v12 cũ (end review) là luật viết tay và đã bị loại; ở đây nội dung do agent viết.
**Đã kiểm tra trước khi chạy:** môi trường AppWorld vẫn dùng được sau khi nộp và lần nộp sau thay lần trước (thử trên một lượt train bằng đoạn mã thử, không đưa cho agent). 9 kiểm thử mới; toàn bộ 533 kiểm thử qua.
**Hỏi Gemini (Q88).**

**Dựng lại lượt cũ (20:17 UTC, 535 lượt train AppWorld, 31 phút, không gọi mô hình).** Điểm chấm khớp ở cả 535 lượt. Có 516 lượt khớp cả từng kết quả công cụ và được dùng, trong đó 66 lượt trượt: H0 149/150 (35 trượt), harness cuối 94/100 (6 trượt), các bản trên đường đi 273/285 (25 trượt). Task cho agent: 35 (20 task có lượt trượt); giấu: 15 (8 task có lượt trượt).
**Sửa luật trước phiên đầu (20:2x UTC):** nâng số lượt đúng mỗi lần thử từ 24 lên 60. Lượt đúng chiếm 85% nên làm hỏng 1 trên 24 lượt đã trừ 3,6 điểm, còn sửa được 1 trên 40 lượt trượt chỉ cộng 0,4 điểm; với 24 lượt thì sai số át hết tín hiệu.

**Kiểm tra máy đo (20:26 UTC, không gọi mô hình).** Chạy trọn một lần thử với khâu "giả dược" chỉ in số 1: 100/100 lượt không đổi kết quả, 5,9 phút. Vậy mọi thay đổi đo được về sau là do khâu cuối.

### I-83 trên Terminal-Bench 2 (đăng ký 20:5x UTC 2026-12-24, trước phiên agent đầu tiên trên TB2)
- **Dựng lại được:** 58 lượt train của 13 task có sẵn image: 57 lượt đúng điểm chấm cũ; 93% kết quả lệnh giống hệt (phần khác là thời gian chạy, kích thước tệp). Vì đây là máy thật nên trên TB2 chỉ đòi **đúng điểm chấm**, không đòi giống từng kết quả. Đồng hồ của task được đặt lại đúng thời gian mà lượt cũ đã dùng, nên khâu cuối không được thêm giờ.
- **Vật liệu:** 32 trong 38 task train (6 task còn lại có image quá lớn so với ổ đĩa), 149 lượt đã lưu, 76 lượt trượt. Task và lượt đều là train.
- **Mỗi lần thử:** 30 lượt trượt và 24 lượt đúng (trên TB2 hai nhóm gần bằng nhau). Còn lại như AppWorld: 3 phiên × 8 lần, 70/30 task, 2 bản mỗi phiên, chọn theo mức tăng trung bình ở cuối mọi lượt train của H0 và của harness cuối.
- Người chấm của TB2 chỉ cho biết số kiểm tra đạt và trượt, không cho nội dung; agent cũng chỉ thấy vậy.
- **Đo một lần:** TB2 chỉ còn 8 task chưa dùng nên không có bước xác nhận riêng. Bản thắng chạy ở cuối 8 lượt test đã lưu của harness cuối (lượt 2–9, 33 task, 264 lượt, trung bình 44,3%). **GO** nếu p một phía ≤ 0,025. Lượt 1 và 10 không dùng vì thiếu tệp lượt chạy.
- AppWorld: lệnh `test` dùng 5 lượt test đã lưu (495 lượt, 83,8%) và chỉ chạy sau khi có kết luận của bước xác nhận.
- **Dựng lại đủ (21:38 UTC):** 149 lượt train, dùng được 140 lượt của 31 task, trong đó 74 lượt trượt. Trong 9 lượt bị bỏ, 7 lượt do hết ổ đĩa (bài ghi ra hơn 2 GB) và 2 lượt máy thật cho điểm khác. 94% kết quả lệnh giống hệt lượt cũ.
- **Thêm 5 task (00:36 UTC 2026-12-25, vẫn trước phiên agent đầu tiên):** tải được thêm image nên vật liệu là 37 trong 38 task train: 174 lượt, dùng được 165 lượt của 36 task, 92 lượt trượt. Bỏ 9 lượt: 7 do hết ổ đĩa, 2 do điểm khác.
- **Sửa trước phiên đầu tiên (01:15 UTC 2026-12-25):** thời gian chờ hạn mức bên trong `chat_many` không được trừ khỏi đồng hồ của task TB2, nên một lần hết hạn mức sẽ làm lượt chạy bị tính là hết giờ. Đã sửa (`llm.pooled`) và có test.
- **Thứ tự chạy vì hạn mức tuần (không đổi luật):** MR còn 76 lượt (khoảng 5% hạn mức tuần), I-77 chọn và xác nhận (khoảng 10%), rồi mới đến I-78 và I-83.
- **Trần trên AppWorld (train, chỉ đếm, không đưa vào prompt nào):** 66 lượt sai của 28 task. 51 lượt (77%) chỉ bị chê vì đáp án hoặc nội dung thay đổi còn thiếu/sai; 15 lượt (23%) trượt cả kiểm tra "những loại dữ liệu nào đã đổi", kiểm tra này trượt khi sửa thừa lẫn khi sửa thiếu nên chưa biết bao nhiêu lượt khó hoàn lại. 42 lượt chỉ trượt đúng một kiểm tra. Con số chỉ nói lỗi thuộc loại nào, không phải khả năng sửa được: hiểu sai đề vẫn có thể lặp lại ở khâu cuối.
- **Giả dược trên TB2 (22:13 UTC):** 0/54 lượt đổi kết quả, 32 phút với 2 lượt chạy cùng lúc. Máy thật không tự gây nhiễu trên các lượt đã chọn. Một phòng thí nghiệm 24 lần thử sẽ mất khoảng 8–9 giờ riêng phần dựng lại.

**Công trình gần nhất với I-83 (đã đọc tóm tắt gốc 21:40 UTC).**
- [HarnessFix 2606.06324](https://arxiv.org/abs/2606.06324) và [AutoSaddler 2608.23041](https://arxiv.org/abs/2608.23041): tìm lỗi trong lượt trượt rồi vá harness; AutoSaddler báo tăng 10,0 điểm trên TB2 so với harness gốc của họ (mô hình khác, không so trực tiếp được).
- [Mixture of Self-Improving Branches 2609.37834](https://arxiv.org/abs/2609.37834): nhiều nhánh cải tiến, mỗi nhánh giữ một phần tập phát triển, có bộ chọn harness theo task.
- [CreditBench 2612.35807](https://arxiv.org/abs/2612.35807), [Counterfactual Rollout Replay 2609.33875](https://arxiv.org/abs/2609.33875): rẽ nhánh từ một điểm của lượt cũ, để chấm công từng bước hoặc để huấn luyện mô hình, không phải để viết một khâu của harness.
- [Termination Lag 2611.14960](https://arxiv.org/abs/2611.14960): agent viết mã làm tiếp sau khi đã đúng thì 1–8% số lượt tự phá kết quả. Nhóm "lượt đúng" trong mỗi lần thử đo đúng rủi ro này.
- Chưa thấy bài nào cho agent viết một khâu chạy **sau** khi nộp, môi trường còn mở, đo ghép cặp trên lượt cũ. Hỏi lại Gemini (Q89).

**Độ nhạy của phép đo (mô phỏng trên lượt đã lưu).** AppWorld, 250 task × 2 lượt: sửa 20% lượt trượt và làm hỏng 1% lượt đúng (+2,4 điểm) thì phát hiện được với xác suất 71%; hỏng 2% (+1,6 điểm) chỉ còn 24%. TB2, 33 task × 8 lượt: +7,7 điểm được 74%, +3,6 điểm được 40%. Vậy một kết quả "không đạt" không chứng minh rằng khâu cuối vô ích.

**Công trình liên quan tới hướng "mỗi chỗ một phòng thí nghiệm" (I-76, I-77, I-83; đọc bản gốc 21:41 UTC, đưa vào phần liên quan của báo cáo nếu được yêu cầu cập nhật).**
- [MultiLoop 2611.15754](https://arxiv.org/abs/2611.15754): một vòng tối ưu harness chung cho bài tìm kiếm. Bản tốt nhất giảm lỗi soạn đáp án, nhưng lỗi điều phối và lỗi dùng công cụ "không giảm", và tác giả cho rằng cần "cách tối ưu chuyên biệt hơn". Đây là lý do tốt nhất từ bên ngoài cho một phòng thí nghiệm riêng về công cụ (I-76). Số tạm của I-80 (chỉ mô tả, chưa kết luận): thêm công cụ +6,0 điểm, thêm khâu chốt +3,7 điểm, cả hai +11,3 điểm.
- [HARDE 2609.38291](https://arxiv.org/abs/2609.38291): thử riêng từng mô-đun trước rồi mới tối ưu chung; bài toán là an toàn, không phải tỉ lệ giải đúng. Gần nhất về cách tổ chức.
- [RiseHarness 2610.27435](https://arxiv.org/abs/2610.27435): tìm cách làm trong mã của harness khác rồi chuyển về, gần với nhánh MR/MH của ta; chỉ dùng task lúc đúng lúc sai.
- [DarwinX 2608.07545](https://arxiv.org/abs/2608.07545), [AHE 2604.25850](https://arxiv.org/abs/2604.25850), [JIT-Agent 2608.25593](https://arxiv.org/abs/2608.25593): sửa toàn harness, chấm bằng lượt chạy trọn.
- Khác biệt của ta cần nêu: mỗi phòng thí nghiệm có **thước đo rẻ riêng cho chỗ đó** (bằng chứng tìm được; đáp án từ kết quả đã lưu; làm tiếp từ lượt đã lưu), nên một phiên thử được hàng chục bản mà không chạy trọn lượt nào.

## Đối chứng cùng lượng tính toán cho I-77 (ghi 01:20 UTC 2026-12-25, trước phép xác nhận)

`scripts/i77_run.sh control browsecomp_plus`: một lời gọi đọc lại toàn bộ kết quả, đúng câu chữ của phép thử tay ngày 24/12 (`scripts/i77_plain.py`), chạy trên cùng 600 lượt của harness hiện tại đã dùng ở phép xác nhận. Chỉ chạy sau `analyse`. Báo hiệu số "khâu do agent viết trừ lời gọi đơn giản" kèm khoảng tin cậy 95%; không đổi kết luận đã đăng ký của I-77. Đọc kết quả như sau: nếu khoảng tin cậy nằm trên 0, phòng thí nghiệm tìm được nhiều hơn cách làm hiển nhiên; nếu không, giá trị của I-77 nằm ở chỗ mở phòng, không ở nội dung agent viết, và phải nói rõ như vậy. Lời gọi này do người viết nên không bao giờ vào harness hay prompt.

## I-84 (nháp, 2026-12-25): nối các phòng thí nghiệm thành một pipeline

Hiện mỗi agent (công cụ I-76, khâu chốt I-77, khâu cuối I-83, bản đồ I-78, bước ghép I-82) chạy riêng và tôi là người chọn mở phòng nào. Bản nháp để pipeline tự làm hết, bắt đầu từ H0:

1. Lượt train đầy đủ của harness đang có.
2. Agent lập bản đồ (I-78) viết các mốc; code kiểm tra mốc và tính trần của từng chỗ mất điểm.
3. Mở phòng thí nghiệm ở chỗ có trần cao nhất mà chưa mở; mỗi chỗ có dụng cụ đo rẻ riêng trên lượt đã lưu.
4. Phần viết ra chỉ được giữ nếu hơn "không làm gì" trên các task agent không thấy; sau đó chạy lại lượt train với harness mới rồi lập bản đồ lại, vì chỗ mất điểm đã dời đi. Dừng khi không phòng nào có phần được giữ hoặc hết ngân sách.
5. Bước ghép I-82, rồi một lần xác nhận trên task chưa dùng.

Đối chứng cùng ngân sách: (a) một agent sửa cả harness, chỉ đo bằng lượt chạy đầy đủ; (b) chia đều ngân sách thay cho bản đồ; (c) không lập bản đồ lại. Chưa đăng ký, chờ kết quả phép thử đầu của I-78 và phản biện của Gemini. Không dùng số liệu test để chọn thiết kế.

**Công trình gần I-84 (đã đọc tóm tắt trên arXiv 2026-12-25):**
- HarnessEvo (2609.02889): chia harness thành bốn ô chữ, đo từng ô bằng thêm-một và bớt-một, thấy giá trị nằm ở một ô; chia đều ngân sách làm mọi ô đứng yên, dồn vào ô đó thì tăng. Vậy "tìm chỗ có giá trị rồi dồn ngân sách" không còn mới. Khác: họ phải tối ưu từng ô mới biết ô nào có giá trị, chỉ sửa chữ, một mô hình 7B; I-84 đoán chỗ từ lượt đã lưu trước khi mở phòng và sửa cả công cụ lẫn chương trình.
- Optimas (2507.03041): mỗi thành phần có một điểm thưởng cục bộ được chỉnh cho khớp với kết quả chung. Gần với "mỗi chỗ một dụng cụ đo". Khác: dụng cụ của I-77 và I-83 là chính kết quả cuối, không phải điểm thưởng học được; riêng I-76 dùng số đo gián tiếp nên phải kiểm tra nó có khớp kết quả cuối không.
- Harness-Delta Attribution (2610.22466): trung bình 54% mức tăng trên tập tìm kiếm là khớp quá mức và 14% là do tính toán thêm lúc chạy. BiPA (2610.37201): mức tăng trên tập nhỏ biến mất ở test. Vậy cần thêm **đối chứng cùng lượng tính toán**: khâu cuối do agent viết phải hơn một lời gọi đọc lại đơn giản, hoặc hơn việc cho harness gốc thêm chừng ấy lời gọi. Đối chứng chỉ để đo, không vào harness nào.
- HarnessPro (2610.26770), HarnessDev (2609.01437): cả harness, không chia chỗ; HarnessDev thấy tiến hoá harness không ổn định và chỉ chuyển một phần sang task mới.


## Vòng 52 với Gemini và các luật được sửa (02:37–02:50 UTC 2026-12-25, trước mọi bước chọn và mọi lượt xác nhận của I-76, I-77, I-82, I-83)

Gemini nhận bản tóm tắt ý tưởng và số gộp, không nhận dữ liệu test từng câu. Mọi bài báo Gemini nhắc đều là bài đã kiểm chứng trong tài liệu này.

**Điều tôi biết khi sửa luật.** Tôi đã thấy số tạm của I-80 trên test cho đúng hai phần: công cụ `s2t9` và khâu chốt `s3t3`. Các sửa đổi dưới đây dựa trên số đo train (`i76_transfer.py`) và phản biện, không nhắm vào hai phần đó. Nếu pipeline chọn phần khác thì báo cáo cả hai.

**1. Mọi bước chọn chỉ dùng câu mà không phiên nào thấy.** Trước đây I-76, I-77, I-82, I-83 chọn bản thắng trên toàn bộ 50 câu train, trong đó 35 câu agent đã thấy đáp án hoặc kết quả. Nay:
| Bước | Luật cũ | Luật mới |
|---|---|---|
| I-76, vào vòng chạy trọn | mỗi phiên 2 bản có tổng hai điểm cao nhất trên 35 câu đã thấy | mỗi phiên tối đa 3 bản trên 45 câu chưa thấy: cao nhất theo điểm bằng chứng, theo điểm đáp án, theo tổng; phải gặp tài liệu bằng chứng nhiều hơn công cụ gốc (`rank`, không gọi mô hình) |
| I-76, chạy trọn | 50 câu train, 2 lượt rồi 5 lượt cho 3 bản đầu | 45 câu chưa thấy, 3 lượt rồi 6 lượt cho 3 bản đầu |
| I-77, chọn | 250 lượt đã lưu của 50 câu train | 255 lượt đã lưu của 45 câu chưa thấy (H0 75, harness hiện tại 180) |
| I-82, ghép | 50 câu train | 45 câu chưa thấy, vẫn 3 + 3 lượt |
| I-83 trên AppWorld, chọn | mọi lượt train của H0 và harness cuối | lượt của task train giấu và 30 task val (tối đa 3 lượt mỗi task mỗi harness) |

45 câu = 15 câu train giấu khỏi mọi phiên + 30 câu val. Val vốn là tập để chọn, và B1, B2, B3 cũng dùng nó để chọn. TB2 giữ luật cũ vì image của task val không vừa ổ đĩa; ở đó hai bản vào vòng chọn vẫn phải hơn "không làm gì" trên task giấu.
Mô phỏng `i82_sim.py` với 45 câu: bản được chọn 44,4 / 39,4 / 40,4 / 34,7% ở bốn tình huống, thấp hơn bản tốt nhất có thể 0,5–1,0 điểm, như với 50 câu.

**2. Không điểm rẻ nào được tự quyết định công cụ thắng.** Gemini đề nghị bỏ điểm "chữ đáp án có trong phần hiện ra" (ngược chiều giữa câu đã thấy và câu giấu, −0,58, chỉ dựa trên 4 câu) và chỉ dùng điểm "gặp tài liệu bằng chứng". Tôi đã ghi như vậy, rồi đọc mã các bản điểm cao nhất (02:50 UTC, trước khi `rank` chấm bản nào của agent): chúng chỉ trả về 25–500 tài liệu, mỗi tài liệu khoảng 200 ký tự đầu, tức là vừa đủ mức sàn của thước đo. Điểm bằng chứng tăng 46% → 67–72% mà không hề tìm giỏi hơn. Vì vậy mỗi phiên đưa đi cả bản tốt nhất theo từng điểm lẫn theo tổng (tối đa 9 bản), và **lượt chạy trọn trên câu chưa thấy** quyết định; H0 chỉ tốn khoảng 25 nghìn token mỗi lượt nên bước này rẻ.

**3. I-76 và I-82 dùng chung một lần xác nhận.** Bốn nhánh của I-76 (H0, H0 + công cụ, hiện tại, hiện tại + công cụ) và bản của bước ghép chạy xen kẽ, 300 câu × 2 lượt. Bản ghép thường trùng một trong bốn nhánh nên đỡ được 600 lượt. Hai họ kiểm định giữ nguyên: I-76 có hai phép so (Holm, một phía 0,025), I-82 có một (một phía 0,025, so với hiện tại).
Gemini đề nghị bỏ hẳn phép xác nhận I-76 vì đắt; tôi không bỏ, vì gộp lại thì phần thêm chỉ là hai nhánh H0 rất rẻ.

**4. I-82 được ĐĂNG KÝ** với luật ở mục I-82 cộng các thay đổi 1 và 3. MR vẫn ở trong bảng: loại nó vì kết quả xác nhận I-69 sẽ là dùng 300 câu xác nhận để chọn.

**5. Đối chứng "một agent sửa cả harness, chỉ chấm bằng lượt chạy trọn".** Gemini coi đây là đối chứng quan trọng nhất. Bốn nhánh của I-69 đã đúng là như vậy: cùng H0, cùng model, cùng 50 câu train, mỗi nhánh một phiên tìm, tốn 66 (N), 106 (M), 203 (R), 317 (MR) triệu token cho lượt chạy. Phòng thí nghiệm I-77 tốn 112 triệu; I-76 cho tới vòng chạy trọn chỉ tốn token của chính agent phòng thí nghiệm. Sau phép xác nhận chung, lập một bảng mô tả trên 150 câu của I-69: H0, bốn nhánh, và H0 cộng các phần của phòng thí nghiệm. Bảng này **không** phải kiểm định: các lượt chạy khác ngày, và mỗi cách tìm chỉ có một lần chạy.

**6. Báo cáo của mọi khâu chốt phải có ba nhóm** đúng / sai / không trả lời, tỉ lệ đúng trong số câu có trả lời, và điểm khi trừ câu sai với hệ số 0, 0,5 và 1.

**7. Nhãn tài liệu bằng chứng và kiểm tra bị trượt là thông tin B1–B3 không có.** Giữ, nhưng nêu ngay cạnh kết quả. Phép thử bỏ nhãn (một phòng I-76 chỉ biết đúng/sai) là việc sau khi có xác nhận.

**Thứ tự chạy mới:** MR của I-80 → I-77 chọn, xác nhận → I-78 bản đồ → I-76 chạy trọn → I-82 ghép → xác nhận chung → phần còn lại của test sớm I-72. I-83 bắt đầu ngay khi bước ghép xong.

**Không theo Gemini ở các điểm sau:**
- *Chặn cứng số lượt đúng bị hỏng ≤ 0,5% trong I-83.* Điểm của phòng thí nghiệm đã tính theo cỡ tự nhiên: hỏng một lượt đúng trừ khoảng 1,4 điểm, sửa một lượt sai cộng khoảng 0,3 điểm. Thêm mức chặn sẽ loại cả bản có lợi.
- *Kiểm định TB2 theo task thay vì theo lượt:* đã làm sẵn, đơn vị là 33 task.
- *Đối chứng "bắt đoán" riêng cho I-77:* lời gọi đọc lại ở `i77_plain.py` đã yêu cầu đưa đáp án tốt nhất kể cả khi chưa kiểm được mọi điều kiện.

**I-84 thu gọn theo góp ý:** một lượt đi, không lập bản đồ lại sau mỗi phần; bản đồ I-78 một lần → mở phòng ở một hoặc hai chỗ → bỏ bớt phần không giúp trên câu chưa thấy → một lần xác nhận. "Trần cao nhất" chưa phải "sửa được nhiều nhất", nên mỗi chỗ được thử ngắn trước, chỗ nào có tiến bộ trên câu chưa thấy mới được thêm lượt thử.

**I-81:** giữ dòng mô tả "chỉ điểm bằng chứng, chỉ câu giấu" và báo thêm số lần mỗi luật không chọn bản nào. Luật quyết định cũ không đổi.

**I-75 và I-79:** để sau. I-79 (công cụ được gọi mô hình) đáng làm trước hơn việc viết lại chỉ mục, và khi đó phải báo tổng số lần gọi mô hình.

## I-85 AGENT VIẾT MỘT AGENT TÌM KIẾM (nháp 02:58 UTC 2026-12-25, chưa đăng ký, vòng 53 với Gemini; thay cho I-79)

**Vấn đề.** Trong I-76, công cụ là một hàm tìm kiếm thuần và được chấm trên truy vấn đã lưu. Bản điểm cao nhất chỉ in danh sách dài hơn. Công cụ không thể tự đọc, tự hỏi lại hay tự loại kết quả, vì nó không được gọi mô hình.
**Thay đổi.** Agent viết `search(query, state, corpus, data, chat, chat_many)`; mã được gọi chính mô hình đang dùng, bên trong một lần gọi công cụ. Đề bài chỉ nêu giao diện, cách đo và điều cấm, không nêu cơ chế nào. Đây là phần gần nhất với yêu cầu "thêm agent cho việc tìm kiếm": pipeline tự viết ra agent đó.
**Thiết kế sau phản biện:**
1. Giới hạn **theo từng lần gọi công cụ**: tối đa 3 lần gọi mô hình bên trong và 10.000 ký tự trả về (mức đang có). Giới hạn theo cả lượt sẽ khiến công cụ học trên H0 (5 lần tìm) hết lượt giữa chừng trong harness hiện tại (21 lần tìm).
2. Phòng thí nghiệm chạy trọn H0 với công cụ mới trên 35 câu đã thấy. Điểm mỗi lần thử: một khâu đọc cố định (khâu chốt của I-77) trả lời từ đúng phần chữ mô hình đã đọc, ít nhiễu hơn tỉ lệ đúng của H0 và không bị lừa bằng danh sách dài. Tỉ lệ đúng của lượt chạy vẫn được cho agent xem.
   Khâu chốt I-77 được viết từ đúng 35 câu này, nhưng bản thắng được chọn trên 45 câu chưa thấy; vì vậy dùng nó làm thước đo sẽ để lộ một phần thông tin của 45 câu. Khi đăng ký phải dùng bản tốt nhất trên 35 câu, không phải bản được chọn.
3. Ba phiên × 6 lần thử; hai phiên bắt đầu từ công cụ tốt nhất của I-76, một phiên từ công cụ gốc.
4. Chọn trên câu chưa thấy với **harness của bước ghép**, không với H0. 45 câu này đã được I-76, I-77, I-82 dùng để chọn, nên cần một tập chọn khác hoặc chấp nhận nêu rõ.
5. Xác nhận một lần trên 250 câu chưa dùng cho việc gì. Đối chứng cùng lượng tính toán: bản ghép I-82 với giới hạn vòng ngoài được nâng tới cùng tổng số lần gọi mô hình. Bảng phải in tổng số lần gọi mô hình, token và số truy vấn xuống chỉ mục.
**Thứ tự:** sau phép xác nhận chung I-76/I-82 và sau I-83 trên AppWorld và TB2. Lý do: bảy thí nghiệm gần nhất đều trên BrowseComp-Plus, còn hai benchmark kia chưa có kết quả mới nào.

**Loại ngay (02:50 UTC): tự chỉnh hằng số trong phần đã được nhận.** 32 công cụ đã đo chỉ có 1–4 hằng số mỗi bản; không có gì để chỉnh.

**Baseline nên thêm: HarnessBank (2607.13683).** Cùng ba benchmark với ta. Gemini coi đây là điều kiện để bài được nhận. Việc cần làm: xem mã có công khai không; nếu không thì viết lại từ mô tả, cùng H0, cùng mô hình, cùng cách chia câu và cùng ngân sách lượt chạy.

### Đặc tả để viết lại HarnessBank (đọc bản đầy đủ trên arXiv 02:53 UTC 2026-12-25; không thấy liên kết mã trong bài)
- **Ngân hàng:** bảng theo ô (sửa ở đâu: lời nhắc / kiến thức / lúc chạy / cấu hình) × (sửa vì sao: loại lỗi do mô hình đặt tên). Mỗi ô giữ một harness, bản mới phải có tỉ lệ đúng trên train cao hơn.
- **Mỗi vòng:** cha = bản có tỉ lệ đúng trên train cao nhất trong H0 và ngân hàng. Agent tiến hoá đọc kết quả, lượt chạy của cha và cả ngân hàng, rồi đưa ra một loạt bản con: mới, hoặc ghép từ nhiều ô.
- **Lọc:** chạy trên một tập con ngẫu nhiên của train, 3 lượt mỗi câu; phải chạy hợp lệ, phần sửa phải thực sự kích hoạt ít nhất một lần, và z theo cặp so với cha ≥ 1,96. N bản đầu tiên qua cổng được chạy trên toàn bộ train rồi vào ngân hàng.
- **Dừng:** tối đa R vòng hoặc P vòng liền không ô nào đổi. Kết quả = bản cao nhất trên train.
- **Bài không cho biết:** số bản con mỗi vòng, cỡ tập con, N, P. Bài nêu 780–2.310 lượt chạy mỗi benchmark, trần 20 vòng, dừng sớm nhất ở vòng 10. Mô hình tiến hoá của họ là một mô hình mạnh hơn mô hình đang chạy; ở ta mọi baseline dùng cùng một mô hình.
- **Chi phí ước tính ở ta:** khoảng 1.500 lượt chạy mỗi benchmark, tức khoảng 40–150 triệu token trên BrowseComp-Plus và nhiều hơn trên hai benchmark kia. Chưa làm; đây là quyết định của người dùng vì nó thêm một dòng vào bảng chính.

### I-85, bản lập trình được (03:25 UTC 2026-12-25, vòng 54 với Gemini). Mã xong, chạy khô thông từ đầu đến cuối bằng mô hình giả; CHƯA đăng ký, chưa có lượt thật nào
Mã: `baselines/b4_seeker.py`, `scripts/i85_run.py` (`base`, `lab`, `choose`, `confirm`, `analyse`, `control`), `tests/test_b4_seeker.py`.

**Khác bản nháp (thay mục 1–5 ở trên khi mâu thuẫn):**
| Phần | Bản nháp | Bây giờ | Vì sao |
|---|---|---|---|
| Chỗ sửa | `search(query, state, …)` | thêm `question` (câu hỏi như agent nhận) | không có câu hỏi thì mô hình bên trong không biết đoạn nào có ích |
| Lần gọi mô hình bên trong | 3 mỗi lần tìm | 8 mỗi lần tìm, 60 mỗi lượt; agent viết mã được báo trước cả hai số | đủ để đọc từng tài liệu riêng; trần cả lượt giữ cho đối chứng cùng lượng tính toán còn chạy được |
| Lần thử | 6 lần × 70 lượt | 14 lần × 35 lượt; sau lần cuối, 4 bản tốt nhất của phiên chạy thêm 35 lượt; 2 bản tốt nhất đi tiếp | mô phỏng `scripts/i85_sim.py`: số vòng thiết kế quan trọng hơn số lượt lặp. Bản thật sự tốt hơn trong hai bản đi tiếp: 6×70 đạt 32,2–40,9%; đua kiểu Gemini (10 lần, thêm lượt nếu kém dưới 10 điểm) 32,9–45,9%; cách này 33,2–50,4%, với lượng dùng gần bằng cách đua (18 so với 16–18 vòng 35 lượt) |
| Mã lỗi | tính là một lần thử | chạy thử 3 câu; có lỗi thì trả về kèm lỗi và số dòng, không tính (tối đa 3 lần) | lỗi bị công cụ gốc che đi thì lần thử chỉ đo mã chết |
| Mã tài liệu | không kiểm | phải có thật trong bộ sưu tập | tránh bằng chứng bịa |
| Nơi chạy phòng thí nghiệm | H0 | phiên 1: harness của bước ghép; phiên 2, 3: H0 | xem điểm mở bên dưới |
| Chọn | 3 lượt + 3 lượt | mỗi phiên 2 bản; 1 lượt trên 45 câu, 3 bản tốt nhất thêm 3 lượt; phải hơn harness của bước ghép | ít lượt hơn cho bản kém |
| Xác nhận | 3 nhánh cùng lúc | bước 1: có / không có agent tìm kiếm (250 câu × 2). Chỉ khi đạt mới chạy bước 2: đối chứng cùng số lần gọi mô hình | bước 2 đắt nhất và vô nghĩa nếu bước 1 trượt; đổi lại, nhánh đối chứng chạy sau chứ không xen kẽ |

**Không nhận từ Gemini:** che nhãn bằng chứng của 10 trong 35 câu (bước chọn đã dùng câu chưa thấy, che bớt chỉ làm agent biết ít hơn); cắt 30 câu từ 250 câu xác nhận để chọn (45 câu được dùng lại nhiều lần có thể làm lựa chọn kém đi, nhưng không làm hỏng phép xác nhận).

**Điểm mở, quyết định trước khi đăng ký, chỉ dựa trên bước ghép I-82 (câu train và val, không dựa vào số trên tập test):** nếu mức tăng của công cụ trên H0 và trên harness hiện tại cùng dấu và gần nhau thì phòng thí nghiệm trên H0 là đủ đại diện (cả ba phiên trên H0, rẻ hơn); nếu khác nhau rõ thì cả ba phiên chạy trên harness của bước ghép.

**Ước tính lượng dùng:** phòng thí nghiệm 400–800 triệu token, chọn khoảng 400 triệu, xác nhận bước 1 khoảng 450 triệu. Hạn mức một tài khoản mỗi tuần khoảng 725 triệu, nên I-85 cần gần trọn một tuần của hai tài khoản.

**Lỗi tự tìm thấy khi viết:** (a) ba phiên song song làm hỏng việc chuyển hướng đầu ra nên mã câu có thể bị in: đã chuyển hướng một lần cho mọi phiên; (b) bản bị trả về và bản viết lại từng dùng chung tên nên có thể lẫn lượt chạy: tên giờ chứa mã băm của chương trình. I-72, I-73, I-77, I-83 không dính lỗi (b).

**Bài gần nhất, đọc phần phương pháp:** SearchWeaver ([2610.29250](https://arxiv.org/abs/2610.29250)) để agent viết cả giao diện tìm kiếm (dữ liệu dựng sẵn, công cụ, hướng dẫn) và chọn bằng tỉ lệ đúng của agent vòng ngoài trên cùng benchmark (71,6% → 78,4%, 30 câu để tối ưu, 10 vòng, mô hình đề xuất mạnh hơn mô hình chạy). Công cụ của họ không gọi mô hình: phán đoán do agent vòng ngoài đưa vào. Họ chọn bằng điểm trên chính các câu tối ưu, không có câu giữ riêng và không có đối chứng cùng lượng tính toán. Điểm khác của I-85: công cụ do pipeline viết tự gọi mô hình, chọn trên câu chưa thấy, xác nhận trên câu mới. Điểm họ rộng hơn: được thêm nhiều công cụ và viết cả hướng dẫn; ta chỉ có một công cụ, một đối số.
**I-86 (ý, chưa làm):** cho mô-đun tự khai báo thêm công cụ của nó (tên, đối số, mô tả), để pipeline quyết định agent có những thao tác nào. Chỉ xét khi I-85 có kết quả.

**I-83, thay đổi nhỏ trước khi phòng thí nghiệm bắt đầu (03:40 UTC 2026-12-25):** lỗi của phần do agent viết nay kèm số dòng. Không đổi luật chọn, số lần thử hay phép xác nhận.

## I-87 GỘP NHIỀU LƯỢT LÀM BÀI (ý tưởng, đo trần 05:0x UTC 2026-12-25, vòng 55 với Gemini): HOÃN
**Ý tưởng.** Agent viết `combine(question, runs, chat, chat_many)`: nhận k lượt làm bài trọn vẹn của cùng một câu, trả một câu trả lời. Chấm được trên lượt đã lưu. Chỉ dùng khi mọi công cụ chỉ đọc.

**Đo trần, không gọi mô hình** (`i87_headroom.py`, `i87_union.py`, `i87_mixed.py`; 30 câu val, harness hiện tại, 5 lượt mỗi câu):
| Số lượt gộp | Ít nhất một lượt đúng | Đáp án có trong phần đã đọc | Phần tài liệu bằng chứng đã gặp |
|---|---|---|---|
| 1 | 37,3% | 45,3% | 18,6% |
| 2 | 41,7% | 53,0% | 23,6% |
| 3 | 43,7% | 56,0% | 27,1% |
| 5 | 46,7% | 56,7% | 31,8% |

- Chọn hoàn hảo trong 3 lượt chỉ thêm 6 điểm. Đọc gộp 3 lượt thêm tối đa khoảng 11 điểm so với đọc một lượt. Quá 3 lượt gần như không thêm gì: hơn 40% số câu không lượt nào gặp đáp án.
- **Thành viên khác nhau không hơn bản sao.** 29 harness của pipeline chính và baseline có lượt val. Chọn 3 thành viên trên nửa số câu, chấm trên nửa còn lại (200 lần chia): đáp án có trong phần đã đọc 57,0%, so với 55,9% của ba lượt cùng một harness; ít nhất một lượt đúng 44,5% so với 44,5%.
  Trên nửa dùng để chọn thì trông rất tốt (63,5% và 53,7%), tức là phần hơn đó chỉ do chọn. Gemini nêu ngưỡng +4 điểm trước khi đo; mức đo được là +1,1 và 0,0.

**Quyết định.**
- Hoãn I-87 tới sau I-85. Chỗ kẹt là khâu tìm kiếm; nếu khâu này đổi thì các lượt đã lưu cũng đổi.
- **Thêm điều kiện cho I-73 (đội), trước khi phòng thí nghiệm đó bắt đầu:** chỉ mở nếu, trên câu không dùng để chọn thành viên, ba chương trình khác nhau có ít nhất một bản đúng nhiều hơn ba lượt của bản tốt nhất ít nhất 4 điểm. Con số 45,9% so với 37,4% trong phần đăng ký I-73 so năm bản khác nhau với **một** lượt của bản tốt nhất, chưa so với năm lượt của nó, nên chưa chứng minh được "đội" có ích. Đã đưa vào mã (`b4_team.gap`, chạy trước phiên đầu tiên của I-73): chia đôi số câu 200 lần, chọn tham lam 3 chương trình khác nhau trên nửa này, chấm trên nửa kia, so với 3 lượt của chương trình đầu tiên. Không đạt thì phòng thí nghiệm không mở và ghi lại hai con số.
- Lượt sau dùng tiếp tài liệu của lượt trước (nối tiếp): không đo được trên lượt đã lưu. Test sớm I-72 (chương trình chạy khoảng 100 bước) và nhánh "thêm số lần gọi" của I-85 trả lời câu gần giống, nên chưa mở thí nghiệm riêng.

**Góp ý khác của Gemini, nhận:** nếu làm I-87 thì k = 3 cố định; so trên đúng các lượt đó; đối chứng là một lượt có gấp ba số lần gọi công cụ, không phải bỏ phiếu; báo trong bảng riêng "nhiều lượt". Không dùng lại 45 câu chưa thấy cho bước chọn thứ tư mà không có mức hơn tối thiểu.
**Áp dụng cho I-85:** I-85 cũng chọn trên 45 câu đó sau I-76, I-77, I-82; phép xác nhận trên 250 câu mới là thứ quyết định, nên giữ luật "phải hơn bản ghép" và ghi rõ số lần 45 câu đã được dùng.

**I-77, bước chọn, số tạm lúc 04:50 UTC (câu chưa phiên nào thấy; H0 75 lượt, hiện tại 180 lượt; còn `s3t5` chưa chấm):**
| Bản | H0 15,6% → | Hiện tại 29,3% → | Tăng trung bình |
|---|---|---|---|
| s1t7 | 19,3 | 29,3 | +1,9 |
| s1t2 | 19,3 | 31,1 | +2,8 |
| s2t2 | 23,7 | 34,2 | +6,5 |
| s2t10 | 21,5 | 31,1 | +3,9 |
| s3t3 (bản đã đo ở I-80) | 19,3 | 36,0 | +5,2 |

Nếu `s2t2` thắng, bản được xác nhận khác bản đã đo trên test; khi đó báo cáo cả hai như đã hẹn ở I-80.

## I-85 AGENT TÌM KIẾM, ĐĂNG KÝ (05:1x UTC 2026-12-25, trước lượt chạy thật đầu tiên; thay các bản nháp ở trên khi có khác biệt)
**Pipeline thêm gì.** Một agent viết chương trình đứng sau công cụ `search` của harness; chương trình đó được gọi mô hình. Đề bài chỉ nói giao diện, giới hạn và cách đo, không gợi ý cơ chế.

**Giới hạn của phần được viết.** 8 lần gọi mô hình mỗi lần tìm, 60 mỗi lượt; trả tối đa 10.000 ký tự; tài liệu trả về phải có thật trong kho; lần gọi bị lỗi thì công cụ gốc trả lời thay.

**Phòng thí nghiệm.** 3 phiên × 14 lần thử, mỗi lần thử là lượt chạy trọn trên 35 câu train đã dùng ở I-76, I-77; chạy thử trước trên 3 câu, bản lỗi được trả lại (tối đa 3 lần, không tính lần thử). Sau lần cuối, 4 bản tốt nhất mỗi phiên chạy thêm một lượt. Hai bản tốt nhất đã chạy hai lượt và hơn harness nền được đi tiếp. Phiên 1, 2 được xem công cụ của I-76, phiên 3 chỉ xem công cụ gốc. Khâu chốt cố định: bản I-77 tốt nhất trên 35 câu này.

**Harness nền của các phiên, luật tính bằng mã (`i85_run.hosts`, chốt trước khi bước ghép I-82 chạy lượt nào).** Từ lượt chạy của bước ghép trên 45 câu chưa phiên nào thấy: công cụ I-76 thêm bao nhiêu cho H0 (a) và cho harness của pipeline chính (b), lấy trung bình có và không có khâu chốt.
- b ≥ a/2: phiên 1 làm trong harness đã ghép, phiên 2 và 3 trong H0 (rẻ hơn khoảng 8 lần).
- b < a/2: lợi ích đo ở H0 không mang sang được, cả ba phiên làm trong harness đã ghép.
- I-76 không đưa ra công cụ nào: như trường hợp đầu.

**Chọn.** Các bản đi tiếp được gắn vào harness đã ghép, trên 45 câu chưa phiên nào thấy: một lượt, 3 bản đầu và harness đã ghép thêm 3 lượt. Bản cao nhất thắng và phải hơn harness đã ghép. Đây là bước chọn thứ tư dùng 45 câu này (sau I-76, I-77, I-82), nên con số ở bước này không phải kết quả.

**Xác nhận, 250 câu chưa dùng × 2 lượt, chạy xen kẽ:**
1. Harness đã ghép + agent tìm kiếm > harness đã ghép (đảo dấu theo câu, một phía 0,025). Phân tích một lần khi đủ lượt.
2. Chỉ khi (1) đạt: > harness đã ghép với giới hạn số bước nhân lên để được dùng chừng ấy lần gọi mô hình (0,025). Không đạt (2) thì chỉ được nói "tăng điểm", không được nói "hơn cách dùng thêm tính toán".
3. Cả hai đạt: đo một lần trên test chính thức.

**Câu xác nhận:** 150 trong 250 câu từng để dành cho phép xác nhận I-72, chưa chạy. Phòng thí nghiệm I-72 không thấy chúng, nên vẫn dùng được cho I-72 sau này; khi đó phải ghi là câu đã dùng cho một phép xác nhận khác.

**Thứ tự chạy (chỉ đổi thứ tự):** ghép I-82 → xác nhận chung → I-85 → phần còn lại của I-72 (76 lượt test sớm, rồi phòng thí nghiệm). Lý do: I-72 tốn khoảng 4 triệu token mỗi lượt và chưa ai xem tỉ lệ đúng của nó, còn I-85 nhắm vào chỗ kẹt đã đo được ở I-87.

**Phải nói khi báo cáo:** hướng "viết lại khâu tìm kiếm" do tôi chọn, chưa phải pipeline tự chọn (việc của I-78, I-84); có dùng nhãn train; B1–B3 không có quyền này; thêm lần gọi mô hình.

## I-89 PHÒNG THÍ NGHIỆM CHỈ MỤC (06:0x UTC 2026-12-25)
**Vì sao.** Self-Index ([2609.19656](https://arxiv.org/abs/2609.19656), bảng 3, đọc toàn văn) giữ nguyên agent, câu lệnh và bộ tìm kiếm, chỉ viết lại chỉ mục của kho: BM25 trên BrowseComp-Plus, GPT-5.4-nano 36,5 → 64,9, GPT-OSS-120B 31,1 → 58,9. Pipeline của ta chưa có quyền đụng vào chỉ mục.

**Đo trước, không gọi mô hình, chỉ 35 câu train của phòng thí nghiệm.**
1. Bảng xếp hạng gốc đặt tài liệu bằng chứng ở đâu (`scripts/i89_ranks.py`, tối đa 30 truy vấn cũ mỗi câu): trong 5 kết quả đầu 26% số truy vấn, 50 đầu 43%, 100 đầu 51%, 300 đầu 66%, 1000 đầu 84%. Tài liệu hay được trả về rất dài (trung vị 59.000 ký tự).
2. Phép thử trần do tôi làm: cùng truy vấn, cùng BM25, cùng 5 kết quả × 2.000 ký tự, chỉ đổi chỉ mục:

| Chỉ mục | Lượt gặp tài liệu bằng chứng | Đáp án có trong phần chữ được đọc | Truy vấn có bằng chứng trong 5 kết quả đầu |
|---|---|---|---|
| cả tài liệu (gốc) | 46,1% | 26,1% | 26% |
| từng đoạn 2.000 ký tự, đưa ra đoạn tìm được | 73,2% | 46,1% | 46% |
| từng đoạn, đưa ra 2.000 ký tự đầu | 73,2% | 48,6% | 46% |
| gộp hai bảng xếp hạng | 61,4% | 40,7% | 34% |

3. 32 công cụ mà ba phiên I-76 đã viết, trên cùng 35 câu: gặp tài liệu bằng chứng tới 72% nhưng nhờ liệt kê nhiều đoạn rất ngắn; đáp án có trong phần chữ được đọc **không bản nào quá 30%**.

**Kết luận.** Giới hạn nằm ở quyền mà pipeline trao cho agent: I-76 chỉ cho sắp xếp lại 1.000 kết quả đầu của bảng xếp hạng gốc. Phép thử trần ở trên (cách chia đoạn, độ dài, con số) **không bao giờ được đưa vào đề bài của agent hay vào harness**.

### I-89, ĐĂNG KÝ (06:0x UTC 2026-12-25, trước phiên agent đầu tiên)
**Pipeline thêm gì.** Phòng thí nghiệm I-76, thêm một hàm: `corpus.index(items)` dựng một bảng xếp hạng cùng loại (BM25, cùng cách tách từ) trên các cặp (khoá, chữ) do chương trình đưa ra. Đề bài chỉ nói giao diện, giới hạn và cách đo; không nói nên đưa gì vào (`baselines/b4_index.py`, có kiểm thử). Không gọi mô hình, cả lúc chuẩn bị lẫn lúc tìm.
**Giới hạn.** Chuẩn bị tối đa 60 phút, 1 GB đĩa, 6 triệu mục. Mỗi kết quả tối đa 5 tài liệu × 2.000 ký tự, bằng đúng công cụ gốc, nên không thể nâng điểm bằng cách liệt kê nhiều đoạn ngắn. Bản mới được chuẩn bị thử trên 1.000 tài liệu trước; hỏng hoặc ước tính quá giới hạn thì trả lại, không tính lần đo.
**Các bước.**
1. 4 phiên độc lập × 12 lần đo rẻ, trên truy vấn cũ của 35 câu train (dữ liệu của I-76).
2. Mỗi phiên một bản: tổng (gặp bằng chứng + thấy đáp án) cao nhất trên truy vấn cũ của 45 câu chưa phiên nào thấy, và phải hơn công cụ gốc.
3. Lượt chạy đầy đủ của H0 trên 45 câu đó: H0, các bản ở bước 2, và **một** bản tốt nhất của I-76 (cùng cách tính tổng); mỗi bản 3 lượt; H0 và 2 bản đầu thêm 3 lượt. Tỉ lệ đúng cao nhất thắng và phải hơn H0.
4. Bản thắng là "công cụ" của bước ghép I-82, phép xác nhận chung và I-85. **Bước này thay `full` của I-76** (chưa chạy lượt nào), nên luật chọn cuối của I-76 đổi từ đây; ba bản lấy từ mỗi phiên I-76 rút còn một bản tốt nhất.
5. **Đối chứng "viết một lần":** 4 lần, cùng đề bài, không có phòng thí nghiệm, tính cả bản hỏng (bằng công cụ gốc). Chấm rẻ trên 45 câu. Phòng thí nghiệm chỉ được nói là có ích nếu bản đi tiếp hơn trung bình 4 bản này.
6. **Ngưỡng dừng cho giai đoạn 2** (mô hình viết mục cho chỉ mục, 200–300 triệu token): chỉ mở nếu bản thắng của I-89 hơn H0 ít nhất 6 điểm và hơn bản tốt nhất của I-76 ít nhất 3 điểm ở bước 3.

**Dự đoán ghi trước.** Gemini (vòng 57): H0 23% → 29–34%, harness đã ghép 33–36% → 41–50%. Truy vấn cũ được viết khi nhìn kết quả của công cụ cũ, nên mức tăng khi chạy thật có thể khác.

**Thứ tự chạy (chỉ đổi thứ tự).** I-89 → `choose` của I-77 (còn 255 lượt) → xác nhận I-77 → ghép I-82 → xác nhận chung → I-85 → I-72. Lý do: rẻ (khoảng 35 triệu token), và mọi bước sau đều chạy trên công cụ thắng.

**Phải nói khi báo cáo.** Tôi mở quyền này sau khi tự đo trần; agent tự tìm cách dùng. Kết quả thuộc **bảng riêng "được sửa công cụ và chỉ mục"**: B1–B3 không có quyền này, và số đã công bố trên BrowseComp-Plus dùng chỉ mục gốc. Muốn nói pipeline hơn baseline trong bảng đó thì phải cho ít nhất một baseline cùng quyền. Ghi kèm thời gian dựng, dung lượng, số token chuẩn bị (0).

**Góp ý khác của Gemini (vòng 56, 57), chưa làm:** giới hạn giao diện cùng kiểu ở hai benchmark kia: AppWorld chưa có bước chuẩn bị trên tài liệu API và chưa có cách xem trạng thái đã đổi; TB2 chưa có công cụ bọc `bash` và so sánh thư mục làm việc. Để dành cho I-90.

**I-89, bổ sung trước khi chạy (06:3x UTC 2026-12-25):**
- **Công cụ mở tài liệu không phải chỗ kẹt** (đếm trên lượt train đã lưu của 35 câu, không gọi mô hình). Khi agent mở một tài liệu có chứa đáp án, phần chữ được đưa ra cũng chứa đáp án ở 16/17 lần (H0) và 69/75 lần (lượt của pipeline chính). Vì vậy không mở quyền sửa công cụ này.
- Tài liệu chứa đáp án nằm trong kết quả tìm kiếm ở 34/105 lượt H0 nhưng đáp án chỉ lộ ra ở 24/105 (pipeline chính: 109/330 và 78/330). Khoảng 10 điểm này cũng thuộc khâu tìm: đưa ra sai đoạn của đúng tài liệu.
- Dựng một chỉ mục 1,84 triệu mục trên máy này mất 6 phút, 563 MB; đọc hết kho một lượt mất 44 giây.

**I-85 nhận cùng hàm `corpus.index` (trước lượt chạy thật đầu tiên).** Các phiên của I-85 xuất phát từ công cụ thắng ở I-89, nên chương trình của chúng cũng phải dựng được chỉ mục. Luật chọn, số lần thử và phép xác nhận không đổi.

## I-90 AGENT KIỂM TRA QUYỀN (nháp 06:3x UTC 2026-12-25, chưa đăng ký)
**Vấn đề.** Ở I-89 chính tôi nhận ra rằng pipeline thiếu một quyền, đo trần, rồi mở quyền đó. Ba phiên I-76 (32 công cụ) không thể tự nói ra điều này: đề bài không hỏi, và agent không có chỗ để thử. Đây là việc của pipeline mà pipeline chưa làm được.
**Ý tưởng.** Một agent nhận: lượt chạy train đã lưu, bản đồ mất điểm (I-78), và một danh sách quyền chưa mở, mỗi quyền là một hàm thử được ngay trong chương trình phân tích (dựng chỉ mục, gọi mô hình trong công cụ, sửa công cụ mở tài liệu, gộp nhiều lượt, viết khâu chốt, thêm bước). Agent tự viết phép đo trần cho từng quyền trên lượt đã lưu, rồi xếp hạng. Phòng thí nghiệm mở theo thứ hạng đó.
**Phép thử loại sớm.** Trên BrowseComp-Plus đã có số đo thật cho năm quyền: tự dựng chỉ mục (đáp án được đọc +20 điểm ở phép thử trần), khâu chốt (I-77), sắp xếp lại kết quả gốc (I-76), gộp lượt (I-87), sửa công cụ mở tài liệu (≤2 điểm). Agent không được thấy các số này. Đạt nếu nó xếp quyền có mức tăng thật lớn nhất vào hai vị trí đầu ở ít nhất 3 trong 4 phiên.

**Phản biện của Gemini (vòng 58) về I-90.** Như bản nháp thì chỉ là một lớp bọc quanh các phép đo có sẵn. Muốn thành đóng góp phải là: ước lượng trần **bằng tỉ lệ giải đúng**, không cần lượt chạy mới, trên một danh sách quyền dùng chung cho mọi benchmark, và có kiểm chuẩn. Phép thử loại sớm phải thêm: 3–4 quyền mồi có trần bằng 0; quyền lớn nhất phải đứng đúng hạng 1 ở ít nhất 3/4 phiên; một bộ lượt chạy bị sửa (ví dụ cắt công cụ mở tài liệu còn 300 ký tự) để quyền lớn nhất đổi sang quyền khác và agent phải đổi theo. Quyền nằm ngoài danh sách thì agent chỉ được đề nghị theo mẫu (tài nguyên, giao diện, bằng chứng trượt, phép thử bác bỏ được). Các mã bài báo Gemini nêu ở vòng này chưa kiểm, không trích dẫn. Vẫn chưa đăng ký.

**TB2: đếm dấu hiệu bề mặt trên lượt train đã lưu (không gọi mô hình).** Phần trăm số lượt có dấu hiệu, trượt / đúng:

| Dấu hiệu | H0 (41 / 35 lượt) | Harness của pipeline (126 / 116 lượt) |
|---|---|---|
| không có lệnh nào sau lần ghi cuối | 83 / 86 | 45 / 49 |
| có "không tìm thấy" trong kết quả lệnh | 80 / 63 | 74 / 57 |
| kết quả lệnh bị cắt | 2 / 0 | 0 / 0 |
| lỗi ở 2 kết quả cuối | 12 / 9 | 13 / 5 |
| lỗi dấu nháy hay lỗi sửa tệp | 2 / 0 | 10 / 2 |
| lệnh quá giờ | 15 / 11 | 21 / 11 |
| dưới 15 bước | 76 / 86 | 51 / 77 |

Không dấu hiệu nào tách được lượt trượt khỏi lượt đúng. Bọc lại lệnh sửa tệp hay cách hiện kết quả vì vậy có trần thấp trên TB2; lượt trượt là lượt nộp bài trong khi tưởng đã xong. I-83 (khâu cuối có công cụ) vẫn là hướng chính ở đó.

### I-89, sửa dụng cụ đo thời gian khi phòng thí nghiệm đang chạy (10:04 UTC 2026-12-25; mới có 4/48 lần đo)
- **Lỗi.** Giới hạn "tối đa 3 giây mỗi lần tìm" và "600 giây mỗi chương trình" tính theo đồng hồ, trong khi hai phòng thí nghiệm (I-76, I-89) cùng chạy 8 tiến trình trên 4 nhân. Mỗi tiến trình của I-89 chỉ được khoảng 38% một nhân, nên giới hạn thật chỉ còn hơn 1 giây tính toán. Một công cụ của phiên 1 bị trả lại vì "quá chậm", một chương trình của phiên 4 bị dừng ở giây thứ 600.
- **Sửa** (`b4_tool.slot`, có kiểm thử): cả máy có 4 suất, mỗi lần chuẩn bị, mỗi lần tìm và mỗi chương trình phân tích phải giữ một suất rồi đồng hồ mới chạy. Giới hạn, cách chấm, số lần đo và đề bài không đổi.
- **Quy tắc quay lại, chỉ dựa vào đồng hồ, không dựa vào điểm:** phiên nào từng nhận câu trả lời do đồng hồ gây ra thì quay về ngay trước câu đó và chạy lại đúng lời gọi đó. Phiên 1 lùi một lượt trao đổi, phiên 4 lùi hai lượt; không mất lần đo nào. Phiên 2, 3 giữ nguyên. Bản trước khi lùi lưu ở `results/i89/browsecomp_plus/L/before_slot/`.
- **I-76 không sửa lại:** phiên 1 của nó có 6 lần bị trả lại vì quá chậm, không biết bao nhiêu lần là oan; phiên 2, 3 không có lần nào. Phiên này đã đo 9/12 công cụ nên chạy tiếp, không quay lại. Khi so công cụ I-89 với công cụ I-76 phải nói điều này.

### I-89, bước 1 xong (12:41 UTC 2026-12-25): 48/48 lần đo, 0,56 triệu token
Số dưới đây là trên 35 câu mà các phiên được chấm điểm khi viết, nên bị lệch lên; bước 2 (45 câu chưa phiên nào thấy) mới quyết định bản đi tiếp.

| | Lượt gặp bằng chứng | Đáp án có trong phần chữ được đọc | Có dựng chỉ mục mới |
|---|---|---|---|
| công cụ gốc | 46,1% | 26,1% | |
| phiên 1, bản tốt nhất | 72,9% | 48,9% | 7/12 công cụ |
| phiên 2, bản tốt nhất | 46,1% | 26,4% | 0/12 |
| phiên 3, bản tốt nhất | 72,1% | 46,1% | 10/12 |
| phiên 4, bản tốt nhất | 46,1% | 27,9% | 0/12 |

- Hai phiên dùng quyền dựng chỉ mục đều lên ngang mức trần tôi đo tay (73,2% / 46,1–48,6%). Hai phiên không dùng quyền này gần như không hơn công cụ gốc. Con số trần và cách làm của tôi không có trong đề bài.
- 2 trong 4 phiên bỏ qua hẳn quyền này, nên chỉ chạy một phiên thì dễ trượt. "Bản tốt nhất" ở bảng là bản có tổng hai cột cao nhất của phiên.

### I-89, sửa lỗi treo khi dựng chỉ mục (14:47 UTC 2026-12-25; bước 2 mới chấm 3 công cụ)
- **Lỗi.** Thư viện dựng chỉ mục mở một nhóm luồng Java mới cho mỗi lô; ở một lô không luồng nào khởi động và tiến trình chờ mãi (14:14 → 14:47, máy nhàn rỗi). Giới hạn 60 phút không ngắt được vì lời gọi nằm trong Java.
- **Sửa** (`b4_tool`, có kiểm thử): (a) dùng 3 luồng riêng của mình thay nhóm luồng đó; trên 19.188 mục, 20/20 truy vấn cho cùng điểm và cùng thứ tự; (b) tiến trình nào đứng yên 3 phút trong thư viện thì tự thoát và được chạy lại, không tính là lỗi của công cụ.
- Công cụ đang dựng dở được dựng lại từ đầu; không điểm nào của nó đã bị ghi.
- **Hai công cụ I-76 (s1t6, s1t7) được đo lại.** Chúng bị ghi "trung bình hơn 3 giây mỗi lần tìm" ở lần chấm 06:0x, khi 8 tiến trình tranh 4 nhân. Quy tắc giống lần sửa đồng hồ: chỉ đo lại những gì do đồng hồ gây ra, không nhìn điểm. Bản cũ: `rank_scores_before_slot.json`.

**Bổ sung (15:0x UTC): gốc rễ của lỗi trên.**
- Khi một chỉ mục bị dọn để lấy chỗ, tệp ghi nhớ của nó vẫn còn. Tiến trình dựng lại vì thế tưởng chỉ mục còn, không xin bộ nhớ 3 GB mà dùng 1 GB, rồi hết bộ nhớ: lần đầu treo, lần sau báo lỗi. Lần báo lỗi để lại một chỉ mục dở dang, và công cụ kế tiếp dùng luôn nó.
- Hai điểm sai đã bị ghi ở bước 2: s1t7 ("hỏng") và s1t8 (chỉ mục dở dang). Cả hai bị xoá và đo lại; bản cũ ở `rank_scores_before_fix.json`. Bốn điểm khác của bước 2 thuộc công cụ không dựng chỉ mục, giữ nguyên. Mọi chỉ mục được dựng lại từ đầu.
- **Bước 1 không bị ảnh hưởng theo những gì kiểm tra được:** không phiên nào nhận lỗi bộ nhớ, và cùng một chỉ mục được dùng ở nhiều lần đo của phiên 3 vẫn cho đúng cùng điểm.
- Sửa ở `b4_tool`, `b4_seeker` (I-85), có kiểm thử: chỉ mục thiếu thì được dựng lại với đủ bộ nhớ; dựng hỏng thì xoá phần dở dang.

### I-91 ĐO TEST SỚM (người dùng yêu cầu; đăng ký 10:27 UTC 2026-12-25, khi I-89 mới có 4/48 lần đo và chưa bản nào được chọn)
**Đổi gì.** Trước đây test chính thức chỉ đo sau các phép xác nhận. Giờ đo ngay khi bước chọn đã có bản thắng; các phép xác nhận vẫn chạy sau, luật không đổi.
1. **BrowseComp-Plus** (`scripts/i91_test.py`): bản thắng ở bước 3 của I-89 được gắn vào H0 và vào harness của pipeline chính; mỗi bản 3 lượt × 100 câu test, cộng khâu chốt đã đóng băng ở I-80. So với các lượt I-80 đo ngày 24–25/12 (không đo lại). Nếu không công cụ nào hơn H0 ở bước 3, hoặc bản thắng trùng công cụ của I-80, thì không đo.
   - Ba phép so (đảo dấu theo câu, một phía, Holm 0,025): pipeline chính + chỉ mục + khâu chốt > H0; H0 + chỉ mục > H0; pipeline chính + chỉ mục + khâu chốt > pipeline chính + công cụ I-76 + khâu chốt (41,0%).
   - Chỉ kết luận khi đủ mọi lượt. Tỉ lệ đúng của bản đã đủ lượt được xem trước.
2. **AppWorld, Terminal-Bench 2** (I-83): `test` chạy ngay sau `choose`, trước phép xác nhận trên AppWorld. Cách đo và ngưỡng như đã đăng ký. I-83 bắt đầu khi hạn mức mở lại (22:00 UTC 26/12), không chờ bước ghép I-82.
3. **Luật giữ nguyên từ I-80:** kết quả test không quay lại bất kỳ agent nào, không dùng để chọn, sửa hay dừng bản nào; bản thua vẫn phải báo.
**Phải nói khi báo cáo.** Đây là lần thứ hai nhiều phiên bản được đo trên cùng 100 câu test, nên con số cao nhất trong nhiều phiên bản bị lệch lên. H0 của phép so được đo trước khoảng 1–2 ngày. Kết luận chính vẫn dựa vào phép xác nhận trên câu chưa dùng.

### I-89, bước 2 xong (18:02 UTC 2026-12-25): 53/53 công cụ, 45 câu không phiên nào thấy
Phát lại câu tìm đã lưu, chưa phải lượt chạy trọn. "Bằng chứng" là tỉ lệ lượt có gặp tài liệu bằng chứng, "đáp án" là tỉ lệ lượt mà đáp án nằm trong phần chữ hiện ra.

| | Bằng chứng | Đáp án |
|---|---|---|
| Công cụ gốc | 38,4 | 22,2 |
| Phiên 1, bản tốt nhất (s1t8, có dựng chỉ mục) | 60,0 | 31,3 |
| Phiên 2, bản tốt nhất (s2t1) | 47,1 | 17,2 |
| Phiên 3, bản tốt nhất (s3t8, có dựng chỉ mục) | 57,9 | 36,7 |
| Phiên 4, bản tốt nhất (s4t5) | 39,9 | 22,1 |
| Trung bình bốn bản trên | 51,2 | 26,8 |
| Viết một lần: o1 / o2 / o3 | 35,3 / 38,4 / 34,2 | 12,3 / 18,8 / 11,7 |
| Viết một lần: o4 (không dựng được, tính bằng công cụ gốc) | 38,4 | 22,2 |
| Trung bình bốn bản viết một lần | 36,6 | 16,3 |
| Công cụ I-76 đi tiếp (s3t7, không có chỉ mục) | 64,6 | 24,9 |

- **Phép so đã đăng ký** (bản đi tiếp so với trung bình bốn bản viết một lần): cả bốn bản đi tiếp đều hơn về tổng hai điểm. Theo thước đo rẻ này, phòng thí nghiệm có ích. Kết luận bằng lượt chạy thật nằm ở I-89b.
- **Giới hạn của phép so:** mỗi bản đi tiếp là bản tốt nhất trong 12 bản của phiên, chọn trên chính 45 câu này, nên điểm của nó thiên cao. Bản viết một lần không được chọn.
- **Chỉ hai trong bốn phiên tìm ra hướng dựng chỉ mục.** Hai phiên kia chỉ quanh mức công cụ gốc.
- **So với công cụ I-76 không có chỉ mục:** chỉ mục không giúp gặp thêm tài liệu bằng chứng (57,9 so với 64,6), nhưng phần chữ hiện ra chứa đáp án nhiều hơn (36,7 so với 24,9). Phiên 1 của I-76 từng có 6 lần bị báo "quá chậm" oan và không làm lại, nên phía I-76 có thể thấp hơn thực lực.
- **o4 chết là lỗi của chính nó, không phải của máy:** nó giữ mọi đoạn văn bản trong một danh sách trước khi dựng chỉ mục. Ước từ 2.004 tài liệu: khoảng 5,9 GB trên cả kho, giới hạn là 5 GB. Bước nhận chỉ thử trên một phần kho và ước thời gian, số mục, dung lượng đĩa, không ước bộ nhớ nên để lọt. Trong phòng thí nghiệm, agent thấy lỗi kiểu này và sửa được; bản viết một lần thì không. o4 là bản viết một lần duy nhất có dựng chỉ mục, nên điểm của nhóm này có thể cao hơn nếu o4 dựng được.
- **Đi tiếp vào lượt chạy trọn:** s1t8, s2t1, s3t8, s4t5, cộng I-76 s3t7 và H0 (bắt đầu 18:03 UTC).

### I-89, bước 3 xong (19:09 UTC 2026-12-25): công cụ có chỉ mục hơn H0 rõ rệt trên 45 câu chưa thấy
1.215 lượt chạy trọn, 31,2 triệu token, không lượt nào có lỗi công cụ. Mọi bản chỉ khác H0 ở công cụ tìm kiếm.

| Bản | Lượt | Đúng (%) | Token mỗi lượt |
|---|---|---|---|
| H0 | 270 | 15,6 | 23,1 nghìn |
| **s3t8 (thắng, có chỉ mục)** | 270 | **30,7** | 23,9 nghìn |
| s1t8 (có chỉ mục) | 270 | 25,9 | 24,6 nghìn |
| I-76 s3t7 (không có chỉ mục) | 135 | 19,3 | 23,7 nghìn |
| s2t1 | 135 | 18,5 | 13,7 nghìn |
| s4t5 | 135 | 15,6 | 23,6 nghìn |

- **s3t8 − H0: +15,2 điểm**, khoảng tin cậy 95% từ +8,5 đến +22,6; 18 câu tăng, 0 câu giảm (đảo dấu theo câu, p < 0,0001). Tăng ở cả hai nhóm câu: 15 câu train giấu (6,7 → 17,8) và 30 câu val (20,0 → 37,2).
- s3t8 − công cụ I-76: +11,5 điểm (p = 0,002). s1t8 − H0: +10,4 (p = 0,007).
- **Các p này tính sau khi chọn**, chỉ để mô tả: s3t8 được chọn trên chính 45 câu này, nên mức +15,2 thiên cao. Con số không thiên lệch là test (I-91) và 300 câu xác nhận.
- **Thước đo rẻ xếp hạng thế nào:** thứ tự theo "đáp án có trong phần chữ hiện ra" (s3t8 36,7; s1t8 31,3; I-76 24,9) trùng với thứ tự đúng thật ở ba bản đầu. "Gặp tài liệu bằng chứng" thì không: I-76 cao nhất (64,6) nhưng chỉ đúng 19,3.
- **Công cụ thắng làm gì** (agent tự viết, 456 ký tự; không chứa nội dung riêng của benchmark): cắt mỗi tài liệu thành đoạn 7.500 ký tự gối nhau, dựng chỉ mục trên các đoạn, lấy đoạn khớp nhất của mỗi tài liệu, hiện 2.000 ký tự từ đầu đoạn đó. Công cụ gốc chấm điểm cả tài liệu.
- **Phần không do pipeline tự làm:** tôi mở quyền sửa công cụ và cho agent hàm `corpus.index`. Nội dung công cụ do agent tìm ra.

### I-89b, HAI PHÉP SO SÁNH ĐỂ BIẾT CÁI GÌ TẠO RA MỨC TĂNG, ĐĂNG KÝ (06:4x UTC 2026-12-25, trước mọi kết quả của I-89)
**Vì sao.** Nếu I-89 thắng lớn, câu hỏi đầu tiên sẽ là "mức tăng đến từ quyền mới hay từ pipeline?". Có hai cách trả lời, cả hai dùng đúng giao diện và giới hạn của I-89.

**1. B1 với cùng quyền** (`B1_TOOL=1`, `scripts/b1t_run.sh`, mặc định tắt nên bảng cũ không đổi). Một ứng viên của B1 được có thêm `search_tool.py`; phần mô tả lấy nguyên chữ từ đề bài của phòng thí nghiệm, bỏ phần phòng thí nghiệm. Xuất phát từ H0. Theo góp ý của Gemini (vòng 59), B1 không bị bỏ đói: **20 vòng** thay vì 5, mỗi câu val **2 lượt** thay vì 1 (H0 cũng 2 lượt), khoảng 35–40 triệu token mỗi lần. **3 lần lặp độc lập, tính cả ba, lấy trung bình**, không chọn lần tốt nhất. Còn lại y như B1 cũ.
**2. Công cụ viết một lần.** 4 bản "viết một lần" của I-89 chạy thật: mỗi câu gặp 2 trong 4 bản, chia đều theo số ngẫu nhiên cố định; bản bị từ chối tính bằng công cụ gốc.

**Đo** (`scripts/i89_ladder.py`): trên 300 câu xác nhận, sau khi phép xác nhận chung của I-82 đã phân tích xong (đoạn mã từ chối chạy nếu chưa).
- (a) harness mà pipeline giao ra − trung bình ba bản B1; (b) H0 + công cụ của phòng thí nghiệm − H0 + công cụ viết một lần. Đảo dấu theo câu, một phía, mỗi phép 0,025. Phân tích một lần khi đủ lượt.
- Các lượt của pipeline lấy từ phép xác nhận chung, nên chạy lại H0 + công cụ thắng một lượt để xem mô hình có trôi giữa hai thời điểm không (chỉ báo cáo).
- Nếu I-89 không có bản thắng: vẫn chạy (a), bỏ (b).

**Cách nói, định trước.** (b) không đạt: phòng thí nghiệm không hơn viết một lần, mức tăng đến từ quyền mới. (a) không đạt: không được nói pipeline hơn baseline khi cùng quyền. Cả hai không đạt: nói thẳng rằng việc mở quyền làm nên kết quả.

**Chỗ còn lệch, phải nêu.** Phòng thí nghiệm thấy nhãn tài liệu bằng chứng và đáp án của 35 câu train; B1 chỉ thấy đúng/sai và lượt chạy, vì đó là cách của phương pháp gốc. B1 chọn trên 30 câu val, pipeline trên 45 câu chưa thấy. Pipeline chỉ có một lần chạy trọn, B1 có ba. Báo cáo kèm: bao nhiêu bản B1 có dựng chỉ mục, điểm val khi được chọn, bản tốt nhất sau 5, 10, 20 vòng, token của mỗi bên.

### Đếm trên lượt train, không gọi mô hình (06:2x–06:3x UTC 2026-12-25)
**AppWorld, lượt trượt kết thúc thế nào** (đọc lệnh nộp cuối, train + val):

| | Lượt | Trượt | Tự báo "không làm được" (đều sai trừ 3) | Bước khi bỏ cuộc (trung vị / 40) |
|---|---|---|---|---|
| H0 | 240 | 62 | 22 | khoảng 11 |
| Harness cuối của pipeline | 497 | 76 | 21, có 3 lượt vẫn đúng | 40 |

Pipeline đã tự xử lý được kiểu bỏ cuộc sớm. Khoảng 3/4 lượt trượt còn lại nộp sai mà tưởng đúng. 33/50 bài train có cả lượt đúng lẫn lượt sai (tính mọi harness pipeline từng thử), không bài nào luôn sai.

**"Dừng sớm" hay "quay lại" có trần bao nhiêu?** (`scripts/i83_earlier.py`: dựng lại lượt trượt, chấm sau từng bước.) AppWorld: 66 lượt trượt, **0** lượt từng đúng ở bước trước, **0** lượt từng đạt nhiều kiểm tra hơn lúc kết thúc; 42 lượt chỉ trượt một kiểm tra. Không mở hướng này trên AppWorld.

### I-89, đóng giai đoạn 2 (06:3x UTC 2026-12-25, trước mọi kết quả của I-89)
Giai đoạn 2 (mô hình viết mục cho chỉ mục) **không mở, dù I-89 thắng bao nhiêu**. Lý do (Gemini vòng 60, tôi đồng ý): Self-Index đã công bố đúng cách làm này trên đúng benchmark này; tốn hàng trăm triệu token cho một trong ba benchmark; phép thử trên kho con 4–5 nghìn tài liệu thiên về phía có lợi vì thiếu 95 nghìn tài liệu gây nhiễu. Hạn mức dành cho B1 cùng quyền, AppWorld và TB2.

### I-83, sửa trước phiên agent đầu tiên (06:3x UTC 2026-12-25)
- **Nguồn tín hiệu mới:** hai trong bốn phiên AppWorld được thêm `show_pair(n)`: một lượt sai và một lượt đúng của **cùng một bài** (cùng harness nếu có), đặt cạnh nhau, tối đa 12 cặp. Hai lượt như vậy chỉ khác nhau do ngẫu nhiên nên chỗ khác nhau là chỗ quyết định. Trong phần bài dành cho agent có 19 cặp, 18 cặp cùng harness. Đề bài không nói phải tìm gì.
- **AppWorld từ 3 lên 4 phiên** (hai có cặp, hai không), mọi luật còn lại giữ nguyên. TB2 giữ 3 phiên, không có cặp (chỉ có 4 bài như vậy).
- So phiên có cặp với phiên không cặp chỉ để mô tả: hai phiên mỗi bên không đủ để kết luận.
- **Không nhận góp ý thêm bài train** (Gemini đề nghị lấy khoảng 100 bài chưa dùng): B1–B3 chỉ có 50 bài train và 30 bài val, thêm bài cho riêng pipeline làm lệch so sánh. Góp ý phạt nặng khi làm hỏng lượt đúng cũng không cần: điểm của mỗi lần thử đã tính hai nhóm theo cỡ tự nhiên, nên một lượt đúng bị hỏng đã nặng hơn khoảng sáu lần một lượt sai được sửa.

### Đính chính về quyền của baseline (06:4x UTC 2026-12-25)
Các mục trước (I-77, I-80) ghi "B1–B3 không có quyền viết khâu chốt / khâu cuối". Đọc lại mã thì **câu đó sai với B1 và B2**: ô `agent_loop` nhận cả môi trường lẫn mô hình, và B1 được viết lại ô này tuỳ ý (đề bài của B1 nói rõ "arbitrary Python code inside the slot files"), B2 được viết biến thể mới cho từng ô. Vậy một khâu chốt (I-77) hay một khâu cuối có công cụ (I-83) nằm trong không gian tìm kiếm của B1 và B2 từ đầu; chúng không tìm ra. Câu đó chỉ đúng với B3 (chỉ sửa cấu hình và ghi nhớ).
- **Điểm khác của pipeline ở I-77 và I-83 là cách đo**, không phải quyền: thử hàng chục bản trên cùng những lượt đã lưu, ghép cặp, không chạy lại từ đầu; agent cũng thấy đáp án hay kiểm tra bị trượt của bài train.
- **Quyền mới thật sự chỉ có ở công cụ và chỉ mục** (I-76, I-85, I-89). Vì vậy chỉ các kết quả có công cụ mới cần bảng riêng và cần B1 cùng quyền (I-89b).

**"Dừng sớm / quay lại" trên TB2 (07:37 UTC 2026-12-25, cùng phép đo).** 23 lượt trượt, mỗi bài một lượt: **0** lượt từng đúng ở bước trước; 2 lượt từng đạt nhiều kiểm tra hơn lúc kết thúc; 1 lượt hết giờ chấm nên có bước bị bỏ qua. Với 0/23, tỉ lệ thật vẫn có thể tới khoảng 12% (cận trên 95%); với 0/66 của AppWorld là khoảng 4%. Kết luận: không mở quyền "chụp trạng thái và quay lại" (một trong các quyền dự kiến của I-90 cho TB2). Trong các lượt đo được, chưa lượt trượt nào đi qua trạng thái đúng, nên cái thiếu là việc làm tiếp hoặc làm khác đi, đúng chỗ I-83 mở. Lưu ý: ở 1 trong 23 container, một tiến trình trình duyệt bị dừng vì chạm giới hạn bộ nhớ của chính container (5 lần, 06:57–07:04 UTC), nên kết quả chấm lại của bài đó kém chắc hơn.

## I-92 VÒNG HAI: TÌM LẠI VÒNG LẶP SAU KHI ĐÃ THAY CÔNG CỤ (đăng ký 19:3x UTC 2026-12-25, trước lượt chạy đầu tiên; `scripts/i92_run.py`)

**Bản thắng của I-89 còn trượt ở đâu** (`scripts/i89_where.py`, 45 câu chưa thấy, 270 lượt mỗi bản, không dùng test):

| Nhóm lượt | H0: tỉ lệ lượt / đúng | H0 + công cụ mới: tỉ lệ lượt / đúng |
|---|---|---|
| Không gặp tài liệu bằng chứng | 65% / 0,6% | 45% / 0% |
| Gặp, nhưng đáp án không nằm trong chữ đã đọc | 12% / 26% | 16% / 28% |
| Có cả hai | 23% / 52% | 39% / 68% |

Trung bình 4 lần tìm trên 25 lần được phép. 24/45 câu đúng ít nhất một trong 6 lượt (H0: 11/45), 7 câu đúng cả 6 lượt.

**Ý tưởng.** Vòng lặp của pipeline chính được tìm khi công cụ còn yếu. Đổi công cụ thì chỗ trượt đã dời đi, nên thay vì chỉ ghép hai phần (I-82), pipeline tìm lại vòng lặp từ H0 + công cụ mà chính nó đã tìm ra. Gemini (vòng 61) xếp hướng này đầu bảng, trên việc cho cả hai benchmark kia quyền sửa giao diện, chia sẻ phát hiện giữa các phiên, thế hệ hai của phòng công cụ và tự chọn phòng.

**Cách làm.** Phòng thí nghiệm I-72 (agent viết trọn `solve`), chỉ đổi:
1. Điểm xuất phát: H0 + công cụ thắng của I-89. Mọi thứ agent được nghe (mã, số liệu) là của điểm xuất phát này, trên 35 câu dành cho phòng thí nghiệm (`base`: 3 lượt mỗi câu).
2. Trần mỗi lượt như mọi bản khác trong bảng: 25 lần gọi công cụ, 100 lần gọi mô hình (I-72 dùng 100/200).
3. 4 phiên độc lập × 10 lần thử, mỗi lần 35 câu × 1 lượt, một vòng. Đề bài không nói các số trong bảng trên, không gợi ý cơ chế.
4. Sức chứa: 40 triệu token mỗi phiên cho mọi lần thử. Đây là giới hạn vật lý do hạn mức, agent được báo rõ; không bản nào bị chấm theo token. Bản cần nhiều hơn phần còn lại thì bị trả về sau 4 lượt kiểm tra.
5. `choose`: bản đúng nhiều nhất của mỗi phiên và điểm xuất phát, 45 câu chưa thấy × 3 lượt, chạy xen kẽ. Không bản nào hơn điểm xuất phát thì I-92 dừng ở đây.

**Sửa I-82 trước lượt chạy đầu tiên của nó:** bản thắng của I-92 thành một nền nữa của bước ghép (`lap2`, chỉ có dạng kèm công cụ). Mọi luật khác của I-82 giữ nguyên. Bước ghép chờ I-92 xong.

**Phép so đăng ký (một phép, một phía 0,025).** Chỉ khi bước ghép giao ra bản dựa trên `lap2`: `lap2` + công cụ − pipeline chính + công cụ, cùng có hoặc cùng không có khâu chốt như bản được giao, trên 300 câu xác nhận của lần chạy chung. Đạt: tìm lại vòng lặp hơn ghép với vòng lặp cũ. Bước ghép không chọn `lap2`: nói thẳng vòng hai không thêm được gì.

**Nếu đạt, trước khi nói "nhờ tìm lại":** chạy đúng phòng này (cùng số phiên, lần thử, sức chứa) từ H0 với công cụ cũ, rồi gắn công cụ mới vào bản thắng. Vòng lặp của pipeline chính do một cách tìm khác tạo ra, nên so với nó chưa tách được "tìm lại" khỏi "cách tìm khác".

**Giới hạn đã biết.** 45 câu chọn đã dùng để chọn công cụ nên điểm của điểm xuất phát trên đó thiên cao, và điều này làm vòng hai khó thắng hơn. Tôi đã thấy bảng ở trên khi đặt luật. I-85 (công cụ được gọi mô hình) có thể đạt cùng mức tăng bằng đường khác; bản cuối do bước ghép quyết định, không phải tôi.

**Vòng 61 với Gemini, điều nhận và không nhận.** Nhận: đối chứng cùng cách tìm từ công cụ cũ; chỉ mở sau khi biết công cụ thắng. Không nhận: chờ kết quả ghép rồi mới mở (hai việc chạy song song, bước ghép vẫn là nơi quyết định). Gemini đoán hai kiểu tiện ích cụ thể cho AppWorld và Terminal-Bench 2; tôi không đưa vào đề bài nào vì đó là cơ chế, phải do agent tự tìm. Điểm người phản biện sẽ hỏi đầu tiên là quyền dựng lại chỉ mục mà baseline không có và 45 câu dùng lại nhiều lần; I-89b và 300 câu xác nhận trả lời việc đó.

### Dư địa còn lại sau I-89 (19:4x UTC 2026-12-25, `scripts/i89_room.py`, lượt đã lưu trên 45 câu chưa thấy, không gọi mô hình, không dùng test, không đưa cho agent nào)

| Gộp k lượt của cùng một harness | H0: ít nhất một lượt đúng | H0 + s3t8: ít nhất một lượt đúng | H0 + s3t8: đáp án có trong chữ đã đọc | H0 + s3t8: câu trả lời hay gặp nhất đúng |
|---|---|---|---|---|
| 1 | 15,6% | 30,7% | 44,1% | 30,7% |
| 2 | 18,8% | 38,8% | 53,8% | 29,0% |
| 3 | 20,6% | 44,0% | 57,6% | 31,1% |
| 6 | 24,4% | 53,3% | 62,2% | 33,3% |

- Với công cụ cũ, làm lại 3 lượt chỉ mở thêm 5 điểm trần (lý do I-87 bị hoãn). Với công cụ mới, trần tăng 13 điểm ở 3 lượt và 23 điểm ở 6 lượt. Bỏ phiếu gần như không lấy được phần này, nên cần một cách khác, và cách đó phải do pipeline tự tìm.
- Một lượt dùng trung vị 4 lần gọi công cụ, 90% số lượt không quá 6, trần là 25. Tức là phần dư địa này nằm trong trần sẵn có của benchmark, và `solve` của I-92 đủ quyền để lấy nó. Vì vậy **không mở I-87 riêng**; I-92 là phép thử của chính phần dư địa này. Số trong bảng không được đưa vào đề bài.
- 122/270 lượt không gặp tài liệu bằng chứng nào. Trong các lượt đó, tài liệu bằng chứng nằm trong 10 kết quả đầu của ít nhất một câu truy vấn ở 25% số lượt, trong 50 kết quả đầu ở 57%, trong 300 ở 89% (công cụ hiện chỉ trả 5). Nên cả hai phía còn chỗ: câu truy vấn khác đi (I-92) và xếp hạng sâu hơn (I-85).

### I-92, SỬA THIẾT KẾ TRƯỚC LƯỢT CHẠY ĐẦU TIÊN (19:4x UTC 2026-12-25; `results/i92` còn trống)
**Chia lượt trong phiên có quan trọng không?** Mô phỏng (`scripts/i92_sim.py`, tỉ lệ đúng từng câu lấy từ lượt đã lưu của điểm xuất phát, chương trình giả): chạy lại các bản đầu, cho nhiều bản hơn vào vòng chọn, hay thêm lần thử chỉ thay đổi mức tăng thật khoảng 0,5 đến 2 điểm. Mức tăng phụ thuộc chủ yếu vào việc các bản được đề xuất khác nhau đến đâu.

**Chênh lệch nằm ở đâu?** Điểm từng lần thử của năm phòng đã chạy (thước đo riêng của từng phòng, train):

| Phòng | Bản tốt nhất của từng phiên | Một phiên dài so với hai phiên dài một nửa (trung bình bản tốt nhất) |
|---|---|---|
| I-76, công cụ | 48 / 45 / 47 | 46,5 và 46,4 |
| I-89, công cụ và chỉ mục | 61 / 36 / 59 / 37 | 48,3 và 48,2 |
| I-77, khâu chốt | 29 / 31 / 34 | 31,4 và 33,1 |
| I-71, nửa đầu lượt làm bài | 19 / 23 / 21 | 21,3 và 22,7 |
| I-72, trọn vòng lặp (mới 3, 8, 11 lần thử) | 10 / 40 / 32 | chưa đủ để so |

Sau một bước nhảy, phiên chỉ chỉnh nhỏ. Có tìm ra ý quyết định hay không là chuyện giữa các phiên. Ở bốn phòng so được, hai phiên dài một nửa ngang (−0,1 điểm, hai phòng) hoặc hơn (+1,4 và +1,7 điểm) một phiên dài.

**Sửa:**
1. 4 phiên không biết gì về nhau × 7 lần thử, rồi 2 phiên được đọc sổ ghi: mã và số đo của bản tốt nhất mỗi phiên đầu, tên và số đo của các bản còn lại. Tổng 42 lần thử (cũ: 4 × 10). Sổ ghi do mã lập từ lời của chính các agent, tôi không viết gì thêm.
2. Sức chứa 30 triệu token mỗi phiên, tổng 180 triệu (cũ: 4 × 40).
3. `choose`: bản tốt nhất của cả 6 phiên và điểm xuất phát chạy một lượt trên 45 câu chưa thấy; 3 bản đầu và điểm xuất phát chạy thêm 2 lượt. Chọn trên 3 lượt, hoà thì giữ điểm xuất phát.

Phép so đăng ký, đối chứng và ràng buộc khác của I-92 giữ nguyên. Đối chứng "cùng cách tìm" dùng đúng thiết kế mới này.
**Báo thêm, chỉ mô tả:** hai phiên đọc sổ ghi có hơn bốn phiên đầu trên câu chưa thấy không. Sáu phiên là quá ít để kết luận.

**Vòng 62 với Gemini.** Nhận: nhiều phiên ngắn trước. Bỏ hai ý của tôi:
- *Agent phân hướng* (một agent viết danh sách hướng rồi phát cho từng phiên): nó có cùng điểm mù với các phiên, nên có thể kéo cả lô vào hướng yếu.
- *Khởi động lại khi đứng yên*: thước đo của phòng này nhiễu khoảng ±6 điểm, nên một lần may ở đầu phiên sẽ giết phiên đang tốt.
Không nhận: bắt phiên sau phải dùng một phần giao diện chưa ai dùng; đó là luật thêm mà chưa có số đo nào ủng hộ. Phép so "có và không có sổ ghi" trên phòng công cụ cần khoảng 10 phiên mỗi bên mới có ý nghĩa thống kê; để sau, khi máy và hạn mức rảnh.

**Bổ sung lúc 20:0x UTC, vẫn trước lượt chạy đầu tiên: agent được xem lượt chạy của điểm xuất phát.** Trong phòng I-72, agent viết bản đầu tiên khi chỉ có bảng số trung bình, chưa mở được lượt nào của harness xuất phát. Sửa cho I-92:
- Mọi phiên: `show_run(0, kind)` mở lượt chạy của điểm xuất phát (105 lượt train), tối đa 6 lượt.
- Phiên 2, 4, 6: thêm `show_pair(n)`, một lượt sai và một lượt đúng của điểm xuất phát trên **cùng một câu**, tối đa 12 cặp (Gemini vòng 63 đề nghị; I-83 đã dùng cách này ở phiên 2 và 4 của AppWorld).
- Đây là quyền xem, đề bài không nói phải tìm gì trong đó. Báo thêm, chỉ mô tả: phiên có cặp so với phiên không có cặp (ba với ba, quá ít để kết luận).

### I-85, SỬA CÙNG LÝ DO, TRƯỚC LƯỢT CHẠY ĐẦU TIÊN (19:5x UTC 2026-12-25; `results/i85` chưa có)
6 phiên × 7 lần thử thay cho 3 phiên × 14 (tổng vẫn 42), chạy 3 phiên một lúc. Phiên 4, 5, 6 lặp lại điều kiện của phiên 1, 2, 3 (harness nền, có hay không được xem công cụ đã thắng). Mỗi phiên: 2 bản tốt nhất chạy thêm một lượt (cũ 4), bản tốt nhất đi tiếp (cũ 2), 12 chương trình phân tích (cũ 20). Số lượt chạy lại và số bản đi tiếp tối đa không đổi. Mọi luật chọn, xác nhận và đối chứng khác giữ nguyên.

### I-91, thêm một phép đo: BẢN DO BƯỚC GHÉP GIAO RA (đăng ký 19:4x UTC 2026-12-25; bước ghép I-82 và I-92 chưa chạy lượt nào)
**Vì sao.** Các bản đã đo trên test ở I-80, I-91 do tôi chỉ định cách ghép. Bản do bước ghép của pipeline chọn (trên 45 câu chưa thấy) mới là kết quả của pipeline trọn vẹn. Luật cũ của I-82 chỉ đo test sau phép xác nhận chung; người dùng cần số trên test sớm, nên đo ngay khi bước ghép xong.
**Cách làm** (`scripts/i91_test.py merged`): đóng băng bản đó, chạy 100 câu test × 3 lượt, một lần duy nhất. Nếu nó trùng một bản đã có đủ lượt thì dùng lại lượt đó, không chạy lại.
**Hai phép so, Holm, một phía 0,025:** hơn H0 (23,0%); hơn `current+tool+answer` của I-80 (41,0%).
**Ràng buộc.** Kết quả không quay lại bước nào, không đổi bản giao, không quyết định có chạy xác nhận chung hay không: 300 câu xác nhận vẫn chạy và vẫn là kết luận chính. Đã có nhiều phiên bản được đo trên 100 câu test này, nên báo cáo phải kèm danh sách đủ mọi bản đã đo, kể cả bản thua.

## Dư địa trên hai benchmark kia và I-93 (20:0x UTC 2026-12-25, lượt train/val đã lưu, không gọi mô hình, không dùng test, không đưa cho agent nào)
`scripts/room.py`:

| | Một lượt đúng | Ít nhất 1 trong 2 lượt | Ít nhất 1 trong 3 lượt | Số bước trung vị, lượt đúng / lượt sai (trần) |
|---|---|---|---|---|
| AppWorld train, H0 | 76,7% | 88,7% | 92,0% | 13 / 13 (40) |
| AppWorld train, pipeline chính | 90,0% | 96,0% | | 11 / 19 |
| AppWorld val, pipeline chính | 90,0% | 94,5% | 95,8% | 11 / 13 |
| TB2 train, H0 | 46,1% | 55,3% | | 8 / 9 (100) |
| TB2 train, pipeline chính | 44,3% | 51,8% | | 8 / 14 |
| TB2 val (10 task), pipeline chính | 52,5% | 65,0% | 67,5% | 5 / 18 |

- **TB2 train:** qua khoảng 90 lượt mỗi task với khoảng 46 phiên bản harness, 24/38 task từng được giải, 14 task chưa bao giờ. Trên train, pipeline chính không hơn H0. **AppWorld train:** cả 50 task từng được giải.
- **Tỉ lệ kiểm tra con đạt được** có ở cả hai benchmark mà pipeline chưa dùng. Phương sai giữa các lượt của cùng một task: đúng/sai 0,092 và 0,075 (TB2, H0 và pipeline chính), 0,120 và 0,060 (AppWorld); tỉ lệ kiểm tra con 0,024 / 0,023 / 0,023 / 0,019. 62% số lượt sai ở cả hai benchmark chỉ trượt đúng một kiểm tra.

**I-93 (phòng "trọn vòng lặp" như I-92 cho TB2 và AppWorld): CHƯA MỞ.** Gemini (vòng 63) phản đối thiết kế đầu của tôi và tôi nhận:
- Trên TB2, 28/38 task gần như không nhúc nhích (14 chưa ai giải, 14 đã từ 80%), mà mỗi lần thử mất khoảng 35–60 phút máy. Gemini đoán −2 đến +4 điểm trên test, thấp hơn khâu cuối I-83 (+2 đến +6).
- Trên AppWorld, bắt đầu lại từ H0 thì phần lớn công sức chỉ để đuổi kịp mức 90% đã có.
- Vậy chờ kết quả I-83 trước. Nếu mở lại thì: chia task theo ba nhóm (chưa ai giải / lúc đúng lúc sai / gần như luôn đúng), dồn lượt chạy vào nhóm giữa, chạy nhóm cuối chỉ để kiểm tra không làm hỏng, nhóm đầu chỉ cho bản vào chung kết.
**Dùng điểm kiểm tra con thế nào, nếu dùng:** chỉ để agent xem và để phân định khi hoà, không làm điểm chọn. Công thức Gemini đề nghị, trừ phần đã đạt sẵn khi chưa làm gì: tiến bộ = (số kiểm tra ban đầu trượt mà cuối lượt đạt) / (số kiểm tra ban đầu trượt); nhân với 1 − tỉ lệ kiểm tra ban đầu đạt mà bị làm hỏng. Chưa cài.

## I-83, sửa phép đo trước phép thử đầu tiên (2026-12-25, 20:3x UTC; chưa phiên nào của I-83 chạy)

Chạy thử cả chuỗi lab → choose → test bằng mô hình giả (không gọi GPT) cho thấy chuỗi AppWorld thông, còn Terminal-Bench 2 có một lỗi đo và một
chỗ quá chậm. Không số nào về đúng/sai của một khâu cuối được nhìn (chưa có khâu cuối nào).

1. **Lỗi đo: lượt đã hết giờ được phát thêm giờ.** 14/264 lượt test đã lưu và 3/174 lượt train bị giới hạn thời gian của task cắt. Khi phát lại,
   đồng hồ không được đặt vào lúc hết giờ và lời gọi bị từ chối lại được thực thi, nên khâu cuối có thời gian mà một lượt chạy thật không có: số
   test sẽ cao giả. Sửa: lời gọi mà giới hạn đã từ chối không được thực thi, đồng hồ đặt vào cuối lượt gốc, khâu cuối không còn giờ thì mọi lời
   gọi đều bị từ chối. Các lượt train dính lỗi được phát lại.
2. **Lượt mất vì máy.** Một lượt mà container bị dừng do hết đĩa được chạy lại tới 5 lần. Vẫn mất thì tính như không có khâu cuối (`lost`), không
   tính là khâu cuối làm hỏng; số lượt mất in trong báo cáo.
3. **Giữ trạng thái cuối (`keep`).** Phát lại lệnh cũ tốn trung bình 147 giây một lượt, tức khoảng 55 giờ máy cho 24 phép thử. Trạng thái cuối của
   một lượt train được giữ thành ảnh đĩa nếu không còn tiến trình nào chạy, không có volume, phần ghi thêm ≤ 200 MB, và bộ chấm cho đúng kết quả đã
   lưu cả trên lượt phát lại lẫn trên container mở từ ảnh đó. Phép thử và bước chọn bắt đầu từ ảnh. Lượt không giữ được thì phát lại như cũ. Bước
   test không dùng ảnh.
4. **Đối chứng của bước test chạy trước (`testbase`).** Các lượt test đã lưu được phát lại không có khâu cuối, đúng như bước `test` đã đăng ký. Bước
   này không gọi mô hình, chỉ in số lượt xong, không đi vào phòng thí nghiệm hay bước chọn.
5. **Thứ tự**: Terminal-Bench 2 chạy song song ngay khi phòng thí nghiệm AppWorld xong. Phép so sánh, ngưỡng và số lượt không đổi.

**Đã chạy xong phần không cần mô hình (22:43 UTC 2026-12-25):**
- `keep` trên Terminal-Bench 2 (78 phút): giữ được 81/165 trạng thái cuối, tổng 954 MB. Phát lại cả bộ giảm từ 7,3 giờ xuống 2,3 giờ máy. Không giữ:
  17 trạng thái quá 200 MB, 27 trạng thái nhỏ nhưng nhanh (24–87 giây) vì đã hết ngân sách đĩa 900 MB, 15 còn tiến trình đang chạy, 1 bị bộ chấm cho kết quả khác.
- `testbase` trên AppWorld: đủ 495 lượt (99 task × 5 lượt test của harness cuối), 52 phút. Terminal-Bench 2 (264 lượt) đang chạy.
- **Chỉnh ngân sách đĩa (22:53 UTC):** giữ theo thứ tự chậm nhất trước là chọn kém: 6 trạng thái chiếm 474 MB mà chỉ bớt 0,22 giờ, và đĩa đầy làm bộ canh
  đĩa dừng 22 lượt test nặng đang phát lại trong 9 phút (các lượt này tự chạy lại). Đã bỏ 6 trạng thái đó. 25 trạng thái ≤ 5 MB bị loại vì hết ngân sách được giữ bù sau
  khi `testbase` xong (bớt thêm 0,34 giờ). Việc này chỉ đổi tốc độ: lượt không có ảnh vẫn được phát lại bằng lệnh cũ.

### I-91, bản thứ nhất đủ 300 lượt test: H0 + công cụ của phòng thí nghiệm chỉ mục (22:56 UTC 2026-12-25)
Hạn mức GPT mở lại sớm (khoảng 22:50 UTC). Tỉ lệ đúng trên 100 câu test chính thức của BrowseComp-Plus, 3 lượt mỗi câu:

| | Không có khâu chốt | Có khâu chốt (đóng băng ở I-80) |
|---|---|---|
| H0 | 23,0 | 27,7 |
| H0 + công cụ I-76 | 26,0 | 29,0 |
| Pipeline chính | 29,7 | 33,3 |
| Pipeline chính + công cụ I-76 | 35,7 | 41,0 |
| **H0 + công cụ I-89 (chỉ mục)** | **35,7** | **42,7** |
| **Pipeline chính + công cụ I-89** | **44,0** | **51,0** |

- So với H0 cùng đợt: +12,7 điểm khi chỉ thay công cụ, +19,7 điểm khi thêm khâu chốt. Mức tăng của riêng công cụ gần với +15,2 đo trên 45 câu chưa thấy (con số đó thiên cao vì đo sau khi chọn).
- Kết luận theo luật đã đăng ký (ba phép so, Holm) chỉ có khi đủ lượt của "pipeline chính + công cụ I-89".
- **Phải nói khi báo cáo:** quyền sửa công cụ và dựng lại chỉ mục do tôi mở cho phòng thí nghiệm, B1–B3 không có quyền này (I-89b đo B1 có cùng quyền); việc gắn khâu chốt vào H0 do tôi chỉ
  định; nhiều phiên bản đã đo trên cùng 100 câu nên con số cao nhất bị lệch lên.
- I-83 chạy ngay từ 22:59 UTC 25/12 thay vì 22:00 UTC 26/12, vì điều kiện "khi hạn mức mở lại" đã đến. Không gì khác đổi.

**I-83, Terminal-Bench 2: chạy thử cả chuỗi xong (23:11 UTC 2026-12-25).** Mô hình giả, một phiên một phép thử: lab (từ trạng thái đã giữ và từ lượt phát lại) → choose → test đều thông, dữ liệu giả đã xoá. Phần thật tự chạy khi phòng thí nghiệm AppWorld xong.

### I-91, KẾT LUẬN trên test chính thức của BrowseComp-Plus (23:16 UTC 2026-12-25): cả ba phép so đã đăng ký đều ĐẠT
100 câu × 3 lượt mỗi bản, đảo dấu theo câu, một phía, Holm ở mức 0,025:

| So sánh | Chênh lệch (95%) | Câu tốt lên / kém đi | p | Ngưỡng | |
|---|---|---|---|---|---|
| Pipeline chính + chỉ mục + khâu chốt (51,0) so với H0 (23,0) | +28,0 (+21,0 đến +35,3) | 46 / 2 | < 0,0001 | 0,0083 | đạt |
| H0 + chỉ mục (35,7) so với H0 (23,0) | +12,7 (+7,0 đến +18,7) | 30 / 8 | < 0,0001 | 0,0125 | đạt |
| Pipeline chính + chỉ mục + khâu chốt (51,0) so với pipeline chính + công cụ I-76 + khâu chốt (41,0) | +10,0 (+3,7 đến +17,0) | 28 / 14 | 0,0025 | 0,025 | đạt |

- **Kiểm tra số:** không lượt nào lỗi. Từng lượt: H0 + chỉ mục 35 / 35 / 37, pipeline chính + chỉ mục 42 / 45 / 45. Trước và sau khi hạn mức mở lại không lệch (35,8 và 35,4). Cùng một mô hình.
- **Ba phần cộng dồn gần đủ:** vòng lặp của pipeline chính, công cụ, khâu chốt. Khâu chốt sửa đúng 22 lượt và làm hỏng 1 lượt ở mỗi bản có chỉ mục.
- **Token mỗi lượt (chỉ ghi lại):** H0 + chỉ mục khoảng 25 nghìn, pipeline chính + chỉ mục khoảng 159 nghìn (với công cụ gốc khoảng 225 nghìn).
- **Những gì không phải pipeline tự làm:** quyền sửa công cụ và dựng lại chỉ mục do tôi mở; việc ghép ba phần này với nhau do tôi chỉ định. Bản do bước ghép của pipeline tự chọn sẽ được đo riêng (I-91, phép đo thêm).
- **So với B1–B3 (22,0 / 23,3 / 18,3 ở bảng chính):** các phương pháp đó không có quyền sửa công cụ, nên chênh lệch chưa chỉ nói về cách tìm. I-89b đo B1 có cùng quyền.
- **Số phiên bản đã đo trên 100 câu này:** 12 bản ở bảng trên, cùng MR (34,3 và 37,7) và các bản của bảng chính. Con số cao nhất bị lệch lên một ít; phép xác nhận trên 300 câu chưa dùng vẫn chạy như đã đăng ký.

### I-77, KẾT LUẬN: khâu chốt đáp án ĐẠT phép xác nhận trên 300 câu chưa dùng (23:43 UTC 2026-12-25)
Bước chọn (45 câu chưa phiên nào thấy, tăng trung bình trên hai harness): s2t2 +6,5; s3t3 +5,2; s3t5 +4,3; s2t10 +3,9; s1t2 +2,8; s1t7 +1,9. Bản thắng: **s2t2**.
Xác nhận một lần, 300 câu × 2 lượt đã lưu, cùng một lượt có và không có khâu này, đảo dấu theo câu, một phía 0,025:

| | Không có | Có | Chênh lệch (95%) | p | Sai → đúng / đúng → sai |
|---|---|---|---|---|---|
| Pipeline chính (quyết định GO) | 25,0 | 28,2 | +3,2 (+1,5 đến +5,0) | 0,0001 | 22 / 3 lượt |
| H0 | 16,3 | 19,0 | +2,7 (+1,5 đến +4,2) | 0,0001 | 16 / 0 lượt |

- **GO.** Đây là phép xác nhận đầu tiên đạt trên bộ 300 câu này. Mức tăng nhỏ hơn ở bước chọn (+6,5), đúng như dự kiến vì bước chọn thiên cao.
- Khâu đang gắn ở các lượt test I-80 và I-91 là s3t3 (đóng băng trước bước chọn), không phải s2t2. Bước ghép I-82 dùng s2t2.
- **Phải nói:** hướng này do tôi chọn sau phép thử của tôi; bộ 300 câu này cũng dùng cho phép xác nhận của I-76/I-82.

### I-78, KẾT LUẬN phép thử đầu: DỪNG (23:55 UTC 2026-12-25, 1/3 benchmark "rõ", luật cần 2/3)
| | Phiên giữ được mốc | Phần đứng đầu (5 phiên) | Tỉ lệ lượt sai định vị được |
|---|---|---|---|
| BrowseComp-Plus | 5/5 | công cụ, 5/5 | 67% số lượt (82% lượt sai) |
| AppWorld | 0/5 | không có mốc hợp lệ, mặc định "bước cuối" | 0% |
| Terminal-Bench 2 | 3/5 | gần như không định vị được, mặc định "bước cuối" | 4% số lượt |

- Trên BrowseComp-Plus, cả năm phiên độc lập đều tự chỉ ra công cụ tìm kiếm là chỗ mất lớn nhất (trần +32 điểm, bước cuối +15). Đó cũng là nơi phòng thí nghiệm I-89 cho mức tăng lớn nhất trên test, và là chỗ trước đây tôi tự chọn. Kết quả này cho thấy trên bài
  này pipeline tự chọn được đúng chỗ; các con số test không đi vào phép thử.
- Trên AppWorld và Terminal-Bench 2, agent không viết được mốc trung gian nào phân biệt được lượt đúng với lượt sai. Lượt sai ở đó trông giống lượt đúng cho tới khi nộp. Vì vậy chưa nối I-78 vào pipeline chung (I-84); khâu cuối I-83 là cách đang thử cho hai bài này.

### I-83, nhanh hơn: nạp sẵn AppWorld (23:40 UTC 2026-12-25)
Hai phần ba thời gian của một lượt phát lại là nạp thư viện của AppWorld. Giờ một tiến trình nạp sẵn (chưa mở thế giới nào, chưa đọc task nào) rồi mỗi lượt là một bản nhân của nó (`EPISODE_WARM=1`, `baselines/episode_proc.py`). Đối chiếu 67 lượt train: 0 lượt khác
(đúng/sai, từng bước, danh sách kiểm tra trượt). Phòng thí nghiệm đi từ khoảng 5 lên khoảng 25–50 lượt mỗi phút. Phép đo không đổi.

### I-77, hai phép đo mô tả sau phép xác nhận (00:0x UTC 2026-12-26, cùng 600 lượt của pipeline chính)
- **Đối chứng: một lần gọi đọc lại do tôi viết (`scripts/i77_plain.py`)** 25,0 → 29,3; khâu do agent viết 28,2; chênh lệch −1,2 (95% −3,0 đến +0,7), hơn ở 11 câu, kém ở 18 câu. Vậy **chưa có bằng chứng phòng thí nghiệm viết ra khâu tốt hơn một lần gọi đơn giản**.
  Phần tăng đến từ việc có khâu này ở đúng chỗ, không phải từ lời giải riêng của agent. Bản của tôi không vào harness nào.
- **Đúng / sai / không trả lời:** pipeline chính 25,0 / 12,7 / 62,3; có khâu chốt 28,2 / 25,7 / 46,2. Khâu này trả lời thêm 16% số lượt, trong đó khoảng 1/5 là đúng. Nếu một câu trả lời sai bị trừ 0,5 điểm thì khâu này làm giảm điểm (−3,3; 95% −5,8 đến −0,8). Bảng điểm của
  BrowseComp-Plus không trừ điểm câu sai, nên kết luận GO giữ nguyên, nhưng phải nêu điều này khi báo cáo.

## Vòng 64 với Gemini (00:05 UTC 2026-12-26): I-94, I-95 không mở; đăng ký đối chứng I-96
**I-94, phòng thí nghiệm ghép nhiều lần thử: KHÔNG MỞ, chưa chạy gì.** Ý tưởng: H0 + công cụ mới đúng 30,7% một lượt nhưng ít nhất một trong ba lượt đúng là 44,0% (45 câu chưa thấy), và một lượt chỉ dùng 4–5 trong 25 lần gọi; agent sẽ viết
chương trình ghép ba lần thử. Tôi đã đăng ký một phép thử loại sớm (một lần gọi đọc lại trên ba lượt so với trên một lượt) rồi bỏ trước khi chạy, vì phản biện sau đúng: phép thử đó chỉ cho biết ba lượt có hơn một lượt không, không cho biết **agent**
có viết được gì hơn chính lời gọi đơn giản ấy không; I-77 vừa cho thấy là không (28,2% so với 29,3%). Thêm nữa, I-92 đã được quyền viết cả vòng lặp, gồm cả việc thử nhiều lần. Chỉ xem lại nếu I-92 không chọn được bản nào.

**Vì sao phòng I-77 không hơn một lời gọi đơn giản (Gemini, tôi đồng ý, chưa kiểm tra):** chỉ khoảng 6–7 câu trong 35 câu là câu có thể sửa được; phòng bắt đầu từ "không có gì" nên bản nào cũng trông như tiến bộ. Đề nghị cho mọi phòng mở sau này: bắt đầu
từ bản đơn giản nhất làm được việc, và chỉ tính là đóng góp phần hơn bản ấy.

**I-95, phòng "bọc công cụ + chuẩn bị tài liệu API" cho AppWorld: KHÔNG MỞ.** Gemini đề nghị nếu I-83 thất bại, với phép thử không tốn token: mở nếu dấu hiệu quan sát được ở công cụ chiếm ít nhất 35–40% lượt trượt. Đo bằng `scripts/i95_count.py` trên 535 lượt **train**
đã lưu (78 lượt trượt; 26 task có cả lượt đúng và lượt trượt). Cột cuối cùng cần thiết, vì dấu hiệu mà lượt đúng cũng có thì không giải thích được gì:
| Dấu hiệu | Lượt trượt, 26 task | Lượt đúng, cùng task |
|---|---|---|
| API có nhiều trang nhưng không bao giờ truyền số trang | 35% | 39% |
| Gọi API chưa từng xem tài liệu | 60% | 72% |
| Có bước báo lỗi | 48% | 46% |
| Ghi xong không đọc lại gì trước khi nộp | 37% | 27% |
| Thiếu một API ghi mà mọi lượt đúng đều dùng | 18% | – |
| Dùng một API ghi mà không lượt đúng nào dùng | 8% | – |

Không dấu hiệu nào đạt ngưỡng (thiếu hoặc thừa API: 25%). Lượt trượt làm việc giống hệt lượt đúng ở mọi thứ công cụ có thể thấy; cái sai nằm ở nội dung (22/78 chỉ sai đáp án, 28/78 sai đúng một kiểm tra trạng thái). Kết quả này trùng với I-78 (0/5 phiên tìm
được mốc). Giới hạn: đọc mã tĩnh, không thấy vòng lặp qua biến; mẫu nhỏ. Các số này là của tôi, không đưa cho agent nào.

**I-96 ĐỐI CHỨNG CÙNG LƯỢNG TÍNH TOÁN (đăng ký 00:2x UTC 2026-12-26, trước khi có bản do bước ghép giao ra và trước mọi lượt xác nhận chung; `scripts/i96_compute.py`).**
Phản biện mạnh nhất với kết quả test 23,0% → 51,0% là: phần vượt trên H0 + công cụ (35,7%) có thể chỉ do gọi nhiều hơn (khoảng 159 nghìn token một lượt so với 25 nghìn). Ba đối chứng đang chờ không trả lời câu này.
- **Đối chứng (tôi viết, không vào harness nào):** H0 + công cụ thắng thử lại từ đầu tối đa 4 lần, tổng không quá 25 lần gọi công cụ như mọi lượt khác, rồi một lần gọi đơn giản (`scripts/i77_plain.py`) đọc hết những gì các lần thử đã đọc và trả lời. Bốn lần thử = 2 lượt của
  lần xác nhận chung + 2 lượt mới; mỗi câu trả lời hai lần, bắt đầu từ lần thử khác nhau.
- **So sánh đăng ký duy nhất:** harness do bước ghép giao ra trừ đối chứng, 300 câu xác nhận, một phía 0,025. Các nhánh khác chỉ mô tả.
- **Đọc kết quả:** đạt thì vòng lặp/khâu do pipeline tìm ra có giá trị ngoài việc gọi nhiều hơn. Không đạt thì phải nói rõ trong báo cáo rằng phần tăng ngoài công cụ chưa được chứng minh là hơn gọi thêm. Kết quả không dùng để sửa hay chọn harness.

**Dự đoán của Gemini, ghi trước khi đo:** bản ghép trên 100 câu test 47–52%; trên 300 câu xác nhận 41–46%.

**I-83, sửa phòng thí nghiệm giữa chừng: bản không làm gì không còn là một lần thử (00:1x UTC 2026-12-26, trước mọi bước chọn; tôi chỉ mới thấy số train của 6 lần thử đầu trên AppWorld).** Phiên 1 và 3 nộp liên tiếp hai bản rỗng (`return None`, hoặc điều kiện không bao
giờ đúng); máy đo vẫn phát lại 100 lượt cho mỗi bản, trả về đúng con số "không làm gì" đã biết, và trừ một trong 8 lần thử. Nay `b4_close.silent` chạy khô khâu mới trên các bước đã lưu, dừng ở lời gọi công cụ hay mô hình đầu tiên:
- bản không gọi gì ở cuối **mọi** lượt thì trả lại agent kèm lý do, không tính là lần thử; phiên đang chạy được trả lại các lần thử đã mất như vậy (phiên 1: 2, phiên 3: 2);
- bản chỉ hành động ở một số lượt thì chỉ phát lại các lượt đó, các lượt khác giữ kết quả đã lưu (nhanh hơn, không đổi số đo).

Kiểm tra trên 798 lượt đã phát lại của các bản đã thử: chạy khô và phát lại đồng ý ở 798/798 lượt (417 lượt không làm gì, 381 lượt có). Đây là luật đo, không gợi ý cho agent cơ chế nào. Áp dụng như nhau cho Terminal-Bench 2.

**I-97, nháp nhiều phương án rồi mới ghi (AppWorld, Terminal-Bench 2): KHÔNG MỞ (01:0x UTC 2026-12-26, `scripts/i97_room.py`, lượt train và val đã lưu, không gọi mô hình).** Câu hỏi: cùng một task có lượt đúng có lượt sai, vậy nếu pipeline được quyền cho harness nháp ba lần, so với nhau, rồi mới thay đổi môi trường thì còn bao nhiêu chỗ? Dùng ba lượt độc lập của cùng harness thay cho ba bản nháp:
| | Số task | Một lượt | Đa số trong 3 lượt | Có ít nhất 1 trong 3 lượt đúng |
|---|---|---|---|---|
| AppWorld train, H0 | 50 | 76,7% | 82,0% | 92,0% |
| AppWorld val, H0 | 30 | 70,0% | 73,3% | 83,3% |
| AppWorld val, pipeline chính | 30 | 88,9% | 90,0% | 96,7% |
| TB2 train, pipeline chính | 19 | 49,1% | 47,4% | 52,6% |
| TB2 val, pipeline chính | 10 | 50,0% | 60,0% | 60,0% |

Với harness pipeline chính, đa số chỉ hơn khoảng 1 điểm trên AppWorld; trên TB2 phần lớn task hoặc luôn đúng hoặc luôn sai (9 và 9 trong 19 task train), nên thử lại cùng một cách không giúp được. Muốn tăng nhiều hơn phải có bước chọn biết lượt nào đúng, và I-78, I-95 không tìm thấy dấu hiệu nào như vậy. Số TB2 ít task nên chỉ là gợi ý.

**I-92, nhiễu của một lần thử (01:0x UTC 2026-12-26, trước bước chọn, 36 lần thử đủ 35 câu).** Trung bình các bản 35,3% (thấp hơn mức nền 40,0%), độ lệch giữa các bản 8,4 điểm. Nhiễu do chạy lại cùng câu, tính từ 3 lượt của mức nền, chỉ khoảng 4 điểm, nên khoảng 3/4 khác biệt giữa các bản là thật **trên 35 câu này**; bản 57,1% kéo về trung bình còn khoảng 52%. Điều chưa biết là nó có đúng trên câu khác không; bước chọn trên 45 câu chưa thấy sẽ trả lời. Đa số bản viết lại kém hơn điểm xuất phát, nên phải giữ điểm xuất phát làm một ứng viên (đã có trong luật).

**I-92, phòng thí nghiệm xong (01:52 UTC 2026-12-26; số train trên 35 câu đã thấy, chỉ mô tả).** Mức nền H0 + công cụ mới 40,0%.
| | Số bản đủ 35 câu | Trung bình | Cao nhất | Số bản trên nền |
|---|---|---|---|---|
| 4 phiên tự do | 26 | 36,5% | 57,1% | 8 |
| 2 phiên đọc sổ ghi của các phiên trước | 14 | 32,2% | 37,1% | 0 |

Đọc sổ ghi không giúp, có vẻ còn hại: không bản nào của hai phiên này vượt nền, dù sổ có cả bản 57,1%. Chỉ 2 phiên nên chưa phải kết luận, nhưng không có lý do mở thêm phiên đọc sổ. Cả hai mức tốt (54,3% và 57,1%) đều thuộc phiên 1.

**I-83 AppWorld, bốn phiên xong (01:5x UTC).** 32 lần thử có hiệu lực, thêm 4 bản rỗng được trả lại. Bản tốt nhất 86,4% so với 85,3%. Phiên 1 và 4 không sửa được lượt sai nào ở bất kỳ lần thử nào; chỉ phiên 2 (có xem cặp lượt sai/đúng) sửa được tới 15% lượt sai nhưng thường làm hỏng số lượt đúng tương đương. Phiên 4 cũng có cặp mà không sửa được gì, nên chưa thể nói nhờ cặp.

### I-83 trên AppWorld: KẾT LUẬN, KHÔNG THÀNH CÔNG (02:3x UTC 2026-12-26)
- **Phòng thí nghiệm:** 36 bản đo (4 bản rỗng), 2 bản đi tiếp, đều của phiên 2. `s2t3`: 85,3 → 86,4% trên task đã thấy, 81,2 → 82,7% trên task giấu, không làm hỏng lượt nào.
- **Chọn** (task không phiên nào thấy): `s2t3` H0 72,2 → 73,7%, harness cuối 91,3 → 91,3%; `s2t8` 72,2 → 71,5% và 91,3 → 92,1%. `s2t3` thắng, trung bình +0,7.
- **Test chính thức, đo một lần, ghép cặp trên 495 lượt đã lưu của DiffFork: 83,8% → 83,8% (+0,0).** Đã kiểm tra máy đo: khâu cuối gọi mô hình ở 465 lượt và có trả lời, nhưng chỉ hành động ở 8 lượt, không lượt nào đổi kết quả. 419/495 lượt dựng lại giống hệt; lượt không dựng lại được tính là không đổi.
- **Vì sao:** bản thắng là một lời gọi đọc lại hỏi mô hình có gì cần sửa; nó chỉ hành động khi lượt chạy để lộ là chưa xong (trên train: 20 trong 22 lần hành động là ở lượt trượt, sửa được 5, phần tăng nằm ở các lượt H0 bỏ cuộc). Harness cuối gần như không còn lượt như vậy; lượt trượt còn lại trông như đã đúng.
  Trùng với I-78 (không có mốc), I-95 (công cụ không thấy khác biệt) và I-97 (đa số không hơn).
- **Bỏ bước xác nhận trên 250 task** đã đăng ký: hiệu ứng trên test là 0 nên không còn gì để xác nhận. Đây là bỏ một bản thua, vẫn báo cáo nguyên kết quả trên. AppWorld giữ 83,8%.

**Thứ tự cho TB2 (02:35 UTC):** dừng phần dựng lại 264 lượt test đối chứng ở 94 lượt (chạy tiếp được, chỉ cần khi có bản thắng), mở phòng thí nghiệm ngay.

### I-92: bước chọn xong (02:38 UTC 2026-12-26), bản thắng `s3t2`, vào bước ghép I-82 với tên `lap2`
45 câu không phiên nào thấy, cùng công cụ chỉ mục của I-89; 6 bản vào, 3 bản đi tiếp tới 3 lượt. Chênh lệch ghép cặp với điểm xuất phát, chỉ mô tả (chọn bản cao nhất trong 6 nên lệch lên; so sánh đăng ký nằm ở 300 câu xác nhận):
| | Train, 35 câu đã thấy | 45 câu chưa thấy | Hơn điểm xuất phát | Câu tốt hơn / kém hơn | Token mỗi lượt |
|---|---|---|---|---|---|
| H0 + công cụ (điểm xuất phát) | 40,0% | 30,4% | | | 23 nghìn |
| **s3t2** | 48,6% | **39,3%** | +8,9 (+2,2..+16,3) | 10 / 2 | 37 nghìn |
| s1t5 | 57,1% | 37,8% | +7,4 (−4,4..+18,5) | 12 / 4 | 204 nghìn |
| s2t6 | 42,9% | 35,6% | +5,2 (−6,7..+16,3) | 13 / 6 | 117 nghìn |
| s4t6, s5t1, s6t3 (một lượt) | 42,9 / 37,1 / 37,1% | 24,4 / 31,1 / 24,4% | −5,9 / +0,7 / −5,9 | | |

- Bản cao nhất trên train (57,1%) mất 19 điểm khi sang câu mới, trong khi điểm xuất phát mất 10 điểm; bản thắng là bản đứng thứ ba trên train. Chọn trên câu không phiên nào thấy đã đổi người thắng.
- Bản thắng ngắn (khoảng 1.100 ký tự) và dùng trung vị 4 lần gọi công cụ, không dùng nhiều tính toán. Đây là phần pipeline tự tìm từ H0 + công cụ của chính nó.
- Hai bản của phiên đọc sổ ghi không bản nào đi tiếp.

## Vòng 65 với Gemini và hai phép kiểm tra không tốn token (02:4x–02:5x UTC 2026-12-26)
**AppWorld: dừng tìm thêm.** Ba phòng thí nghiệm và ba phép đếm không tìm thêm được gì trên 83,8%. Gemini và tôi cùng kết luận: không còn ý tưởng ở mức pipeline có khả năng thực tế cho +3 điểm. Kết quả giữ nguyên: H0 74,5% → 83,8%.

**Vòng lặp mới trượt ở đâu** (`scripts/i89_where.py BENCH .../i92/.../unseen.jsonl`, 45 câu chưa thấy, 135 lượt mỗi bản):
| | Đúng | Gặp tài liệu bằng chứng | Có đáp án trong chữ đã đọc | Đúng khi đã có đáp án trong chữ |
|---|---|---|---|---|
| H0 + công cụ | 30,4% | 54,8% | 44,4% | 62% |
| s3t2 (thắng) | 39,3% | 55,6% | 47,4% | 80% |
| s1t5 | 37,8% | 66,7% | 49,6% | 80% |
| s2t6 | 35,6% | 66,7% | 55,6% | 67% |

Bản thắng tăng nhờ kết luận đúng hơn từ những gì đã đọc, không nhờ tìm được nhiều hơn. 44% số lượt của nó không gặp bằng chứng nào và sai hết.

**Bằng chứng nằm ở hạng mấy trong những lượt không gặp nó** (`scripts/i98_depth.py`; công cụ chỉ trả về 5 tài liệu đầu; lấy hạng tốt nhất qua mọi câu truy vấn của lượt):
| | Số lượt không gặp | Hạng 6–20 | 21–50 | 51–200 | Ngoài 200 |
|---|---|---|---|---|---|
| H0 + công cụ | 61/135 | 44% | 16% | 25% | 15% |
| s3t2 | 60/135 | 37% | 13% | 25% | 25% |
| s1t5 | 45/135 | 53% | 20% | 20% | 7% |

Luật dừng của Gemini cho vòng ba của chỉ mục: bỏ nếu dưới 15% lượt trượt có bằng chứng ở hạng 6–50. Đo được 50% số lượt không gặp bằng chứng, tức 22% mọi lượt của bản thắng. Vậy còn chỗ lớn ở khâu xếp hạng, và đó là việc của **I-85** (công cụ được gọi mô hình), không cần mở phòng mới.
Mọi số ở trên là phép đo của tôi, không đưa cho agent nào.

**Đổi thứ tự (chỉ thứ tự, trước lượt chạy đầu tiên của I-85 và của phép xác nhận chung):** ghép I-82 → đo test bản ghép → **I-85 (phòng, chọn)** → xác nhận chung I-76/I-82 → I-96 và xác nhận I-85. Lý do: phép xác nhận chung tốn hơn một cửa sổ hạn mức và không quyết định gì trong I-85.

**TB2, task không bao giờ giải được là gần đúng hay là bức tường** (`scripts/i98_tb2_walls.py`, 174 lượt train đã lưu, 37 task): 15 task chưa lượt nào giải, 13 luôn giải, 9 lúc được lúc không. Trong 15 task: 7 task chưa lượt nào qua được kiểm tra nào, 7 task có lượt qua từ một nửa số kiểm tra trở lên, 1 task dưới một nửa. Trong 20 lượt trượt của nhóm lúc được lúc không, 13 lượt qua ít nhất một nửa. Vậy khoảng một nửa còn chỗ để làm tiếp; phòng khâu cuối đang nhắm đúng nhóm đó.
**Điều kiện để tin khâu cuối trên TB2 (Gemini, nhận):** phải hành động ở ít nhất 15–20% lượt trượt của harness cuối. AppWorld cho thấy bản chỉ sửa lượt H0 bỏ cuộc thì vô dụng ở harness cuối. Chỉ dùng để đọc kết quả, không đổi luật chọn.

**Phiên đọc sổ ghi: bỏ** ở các phòng mở sau này. Không chuyển sang 8 phiên × 4 lần: các bản thắng của phòng công cụ xuất hiện ở lần thử 6–8.
**Dự đoán của Gemini ghi trước khi đo:** bản ghép trên test 48–52% (điểm giữa 50,0%); khâu cuối TB2 44–48% (45,5%).

### I-83, bước chạy khô bắt thêm lỗi lập trình (04:5x UTC 2026-12-26, giữa phòng TB2; luật không dùng kết quả của lượt nào)
- **Chuyện gì xảy ra:** lần thử 1 của phiên 2 quên `import json`. Nó hỏng ở 52/54 lượt dựng lại, vẫn bị tính là một lần thử, tốn khoảng một giờ container. Luật cũ chỉ trả lại khi hỏng ở mọi lượt.
- **Sửa** (`b4_close.dry`, `b4_close.unfit`): chạy khô chương trình ở cuối từng lượt đã lưu. Nếu nó hỏng **trước lệnh gọi đầu tiên** ở hơn nửa số lượt thì trả lại kèm tên lỗi và số dòng, không tính là lần thử. Hỏng sau lệnh gọi đầu tiên thì chỉ thấy được khi dựng lại, nên vẫn tính như cũ.
- **Áp dụng cho mọi phiên như nhau.** Chạy luật trên các lần đã nộp: phiên 1 lần 1 không bị bắt; phiên 2 lần 1 bị bắt (54/54) và được trả lại lượt thử. Các lượt dựng lại đã xong được giữ.
- Kiểm thử: `tests/test_b4_close.py`, 21 qua.

### I-82, BƯỚC GHÉP: PIPELINE GIAO RA `MR + công cụ + khâu chốt` (05:5x UTC 2026-12-26)
45 câu train chưa phiên nào thấy; ba lượt cho mọi bản, ba bản đầu thêm ba lượt; bản cao nhất thắng (luật đã đăng ký, không có người chọn):

| Vòng lặp | Công cụ gốc | + khâu chốt | + công cụ | + công cụ + khâu chốt |
|---|---|---|---|---|
| H0 | 16,3 | 20,0 | 33,3 | 37,8 |
| Pipeline chính (DiffFork) | 24,4 | 28,9 | 42,2 | 44,8 |
| MR: agent tìm tài liệu + sửa đổi lớn, từ H0 (I-69/I-70) | 28,1 | 35,6 | 43,7 | **49,3** |
| Vòng hai (I-92) | | | 39,3 | 41,1 |

- **MR thắng dù từng "không đạt"** phép xác nhận riêng ở I-69/I-70 (+4,7 điểm, p = 0,046, ngưỡng 0,0125). Bước ghép vẫn đưa nó vào vì so mọi vòng lặp đã tìm được trên cùng câu.
- **Vòng hai không vào bản cuối:** ở đây 39,3% (bước chọn I-92 cũng 39,3%), thua hai vòng lặp cũ có cùng công cụ. Vì vậy phép so đã đăng ký của I-92 trên 300 câu không mở.
- **Công cụ mang sang được:** thêm 17,4 điểm cho H0 và 16,9 điểm cho pipeline chính, nên các phiên I-85 giữ harness nền như đăng ký.

### I-91, BẢN DO BƯỚC GHÉP GIAO RA TRÊN TEST CHÍNH THỨC: 56,0% (06:5x UTC 2026-12-26), CẢ HAI PHÉP SO ĐẠT
100 câu × 3 lượt, đóng băng trước khi chạy, phân tích một lần, đảo dấu theo câu, một phía, Holm ở mức 0,025:

| So sánh | Chênh lệch (95%) | Câu tốt lên / kém đi | p | Ngưỡng | |
|---|---|---|---|---|---|
| Bản ghép (56,0) so với H0 (23,0) | **+33,0 (+25,7 đến +40,3)** | 52 / 1 | < 0,0001 | 0,0125 | đạt |
| Bản ghép (56,0) so với pipeline chính + công cụ I-76 + khâu chốt của I-80 (41,0) | +15,0 (+8,0 đến +22,3) | 33 / 11 | < 0,0001 | 0,025 | đạt |

- **Kiểm tra:** 300 lượt, 0 lỗi; số lần gọi công cụ trung vị 17, cao nhất 22 (giới hạn 25). Không có khâu chốt: 53 / 48 / 48 (trung bình 49,7); khâu chốt thêm 6,3 điểm.
- **Phần nào do pipeline tự làm:** cả ba phần (vòng lặp, công cụ, khâu chốt) đều do agent của pipeline viết từ H0, và lần này **cách ghép cũng do pipeline chọn**, trên câu train, không dùng test.
- **Phần nào không phải:** việc mở quyền sửa công cụ/chỉ mục và mở phòng cho khâu chốt là do tôi. B1–B3 không có quyền này; I-89b đo B1 có cùng quyền.
- **Số phiên bản đã đo trên 100 câu này:** 12 bản ở I-80/I-91, MR (34,3 và 37,7), bản ghép, cùng các bản ở bảng chính. Bản ghép không được chọn bằng test nên con số của nó không bị chọn lệch lên; phép xác nhận trên 300 câu chưa dùng vẫn chạy như đăng ký.
- **Dự đoán đã ghi của Gemini** (48–52%, điểm giữa 50,0): thấp hơn kết quả.
- Kết quả này không quay lại bước nào.

### I-83 TB2: NGHE TRƯỚC, DỰNG SAU (06:5x UTC 2026-12-26, giữa phòng; không đổi cách chấm)
- **Chuyện gì xảy ra:** từ 03:00 tới 06:45, bộ canh đĩa phải dừng 205 container vì hết chỗ, các lượt đó chạy lại. Trong 7 lần thử đã xong và không hỏng khi chạy khô, 5 lần chỉ hỏi mô hình rồi thôi: không gọi công cụ ở lượt nào, vẫn dựng đủ 54 container.
- **Sửa** (`b4_close.rehearse`, `Forks.hear`): chương trình chạy trước với mô hình thật nhưng không có container, tới lệnh gọi công cụ đầu tiên. Lượt không hành động giữ kết quả đã lưu. Lượt hành động mới dựng container, và nhận lại đúng các câu trả lời đã có, nên quyết định không đổi giữa hai lần.
- **Đối chiếu trên 416 lượt đã dựng thật:** khớp 416/416 về việc có hành động hay không và số lần gọi mô hình.
- **Lần thử không hành động ở lượt nào thì không tính** (mở rộng luật cũ, vốn chỉ áp dụng khi cũng không hỏi mô hình). Agent vẫn được xem mô hình đã trả lời gì. Tối đa bằng số lần thử của phiên, sau đó vẫn tính. Áp dụng cho mọi phiên, kể cả các lần đã qua; bước chọn vẫn trên task chưa phiên nào thấy.
- Kiểm thử: `tests/test_b4_close.py`, 24 qua.
- **Bước test của TB2 theo cùng cách** (trước khi có bản thắng nào): nghe mọi lượt test đã lưu, chỉ dựng lại (có và không có khâu cuối) những lượt mà khâu cuối hành động. Lượt không hành động giữ điểm đã lưu, nên phép so đã đăng ký không đổi. Cờ "lượt đã kết thúc" suy từ lượt đã lưu, khớp 168/168 lượt train và 90/94 lượt test đã dựng. Chạy lại báo cáo AppWorld bằng mã mới cho đúng kết quả cũ (83,8 → 83,8).

## I-99 GHÉP CHÉO HAI VÒNG LẶP: KHÔNG MỞ (07:0x UTC 2026-12-26, lượt đã lưu của bước ghép, 45 câu train chưa thấy, không tốn token)
**Ý.** MR gặp bằng chứng nhiều nhất (75,6% lượt), vòng hai I-92 kết luận tốt nhất khi đã đọc được đáp án (84% so với 69%). Một chương trình có cả hai điểm mạnh có thể cao hơn cả hai.
**Phép thử** (`scripts/i99_cross.py`): so trên **cùng câu**, vì vòng hai chỉ gặp bằng chứng ở câu dễ hơn.
- 24 câu mà cả hai đều có lượt đã đọc được đáp án: MR 66,7%, vòng hai 71,2%, chênh +4,6 điểm (−6,5 đến +16,5). Phần lớn chênh lệch 84/69 là do chọn câu.
- Trần của một chương trình gặp bằng chứng như MR và kết luận như vòng hai trên từng câu: 47,0% so với 43,7% (chưa có khâu chốt). Khâu chốt đã thêm 5,6 điểm ở đúng chỗ này.
**Kết luận:** bỏ. Chỗ còn mất của MR + công cụ: 24,4% lượt không gặp bằng chứng (0% đúng), 21,9% gặp nhưng không có đáp án trong chữ đã đọc (30,5% đúng), 53,7% có đáp án (69% đúng). I-85 nhắm vào hai nhóm đầu.

## Vòng 66 với Gemini (07:0x UTC 2026-12-26)
- Đồng ý bỏ I-99. Đề nghị thử nhánh thắng ở BrowseComp-Plus trên hai benchmark kia, sau một phép loại sớm. Ước tính của Gemini: TB2 +1 đến +4 điểm, xác suất tăng thật từ 3 điểm trở lên khoảng 35%; AppWorld +0,5 đến +2, xác suất 15–20%.
- Cảnh báo: mốc "số kiểm tra qua được" dễ đánh lừa.
- Phản biện mạnh nhất với con số 56,0%: B1–B3 không có quyền đổi công cụ; MR mới chạy một lần; khâu chốt có thể chỉ là ép đoán; các mảnh đã được đo trên 100 câu test. Trả lời bằng các phép đã đăng ký: xác nhận 300 câu, I-89b (B1 cùng quyền, ba lần lặp), I-96 (đối chứng cùng lượng tính toán, có lệnh đọc lại). **Thêm khi báo cáo:** ba tỉ lệ đúng / sai mà vẫn khẳng định / bỏ trống.

**Mốc trung gian có dẫn đường được không** (`scripts/i100_guide.py`, lượt train đã lưu, không tốn token). Tương quan giữa điểm của một phiên bản harness trên một nửa số task với tỉ lệ giải trên nửa kia:
| | Dùng tỉ lệ giải | Dùng tỉ lệ kiểm tra qua được |
|---|---|---|
| AppWorld, 19 phiên bản, 1695 lượt | +0,39 (+0,09 đến +0,64) | +0,32 (−0,01 đến +0,59) |
| Terminal-Bench 2, 6 phiên bản, 320 lượt | −0,05 (−0,76 đến +0,70) | −0,03 (−0,80 đến +0,72) |

Mốc không hơn tỉ lệ giải ở AppWorld; TB2 quá ít phiên bản để nói gì. Vậy bỏ phần mốc, chỉ dùng nhánh R.

## I-100 AGENT TÌM TÀI LIỆU + SỬA ĐỔI LỚN TRÊN TERMINAL-BENCH 2, ĐĂNG KÝ (07:08 UTC 2026-12-26, trước lượt chạy đầu tiên)
**Vì sao.** Bước ghép trên BrowseComp-Plus chọn vòng lặp của nhánh này, không chọn vòng lặp của pipeline chính. Nhánh này chưa từng chạy ở nơi khác. Đề bài, giới hạn, bước dựng và chỉnh **giữ nguyên như I-69 nhánh R**; bắt đầu từ H0.
**Đổi gì so với I-69** (`scripts/i100_run.py`):
- **Task để đo:** các task train mà không phải lượt đã lưu nào cũng giải được (mã tự chọn): 24/37 task có image trên máy. H0 giải 18,8% trong số đó (48 lượt), harness của pipeline chính 16,0%. 13 task luôn giải chỉ quay lại ở bước chọn.
- Hai vòng (6 ứng viên mới; rồi 3 mới, 2 bản sửa của bản đầu, 1 của bản nhì) thay cho ba. Ba bản đầu mỗi vòng đủ 3 lượt.
- **Luật dừng sau vòng một:** bản đầu (đủ 3 lượt) phải hơn H0 trên cùng task ít nhất 5 điểm, nếu không thì dừng.
- Lượt hỏng do cổng gọi hay do hết chỗ đĩa thì chạy lại. Hoà điểm thì lấy bản có trước, không xét token.
**Chọn:** hai bản đầu (đủ 3 lượt và hơn H0) cùng harness của pipeline chính chạy cạnh nhau trên cả 37 task train × 3 lượt mới. Bản cao nhất thắng; hoà thì giữ harness cũ. Bước này đo lại nên bỏ được phần may rủi của lượt chạy, nhưng vẫn trên task đã dùng để tìm (image của task val không vừa máy).
**Test:** chỉ khi có bản mới thắng. 33 task test chính thức × 5 lượt, so một lần với các lượt test đã lưu của pipeline chính, đảo dấu theo task, một phía 0,025.
**Biết trước:** tập đo nhỏ (24 task, 9 task lúc được lúc không), nên khả năng chọn nhầm là lớn; Gemini cho 20–25% khả năng qua được phép kiểm trên 33 task test. Chạy vì container sẽ rảnh sau I-83 và không chiếm chỗ của việc nào khác.
**Thứ tự:** sau khi I-83 TB2 xong hẳn. AppWorld chỉ xét sau khi có kết quả ở đây.

**Ghi chú vận hành (09:0x UTC 2026-12-26).** Đĩa còn 500–650 MB, dưới mức 800 MB của bộ canh, nên container TB2 của phòng khâu cuối bị ngắt liên tục (609 lần từ đầu). Mỗi lượt bị ngắt được chạy lại tối đa 5 lần; 38/1165 lượt (4 task, gần hết ở một task nặng) vẫn không chạy được và tính là "không đổi" ở mọi bản. Cách xử lý: nén không mất dữ liệu nhật ký AppWorld cũ (`results/medium_luna6low/trajectories/appworld`, 48.171 tệp, 2,9 GB) thành `appworld.tar.xz`, so từng tệp với bản nén rồi mới bỏ bản gốc. Cách khôi phục ghi trong `appworld.RESTORE.txt` cạnh đó. Muốn chạy lại phân tích AppWorld cũ thì giải nén trước.

**Tiếp (11:1x UTC 2026-12-26).** Nguyên nhân gốc của việc đầy đĩa: phần chấm của một task train cài torch vào container (4,3 GB). Đĩa về 0 lúc 10:58, tiến trình lab I-85 dừng (4 tệp nhật ký ghi dở, không dòng kết quả nào dùng; chạy tiếp từ chỗ dừng), và các chỉ mục agent dựng bị xoá để lấy chỗ. Hai lượt của task này không chạy được ở 41 trong 49 lần thử, và luôn được tính là "không đổi". **Đổi trong phép đo của I-83** (`Forks.too_big`): lượt nào đã không chạy được ở ít nhất 3 bản và nhiều hơn số bản chạy được thì ghi "không đổi" ngay, không thử nữa; agent thấy ghi chú này. Áp dụng cho 2/54 lượt, giống nhau ở mọi bản, không đụng tới các dòng đã có.

## I-83 TB2: phòng thí nghiệm xong (12:02 UTC 2026-12-26)
33 bản đã đo (10 bản không hành động ở lượt nào nên không tính là lần thử), 2 bản đi tiếp vào bước chọn: `s1t5` và `s3t4`. Trên nhóm lượt dùng lúc viết: 42,2% và 43,9% so với 42,0%. Trên nhóm giữ riêng: 56,1% và 54,2% so với 52,3% (cứu 2 và 1 trong 25 lượt trượt, không làm hỏng lượt đúng nào). Đa số bản còn lại không đổi gì hoặc làm hỏng 4–58% lượt đang đúng.

## I-101 NGƯỜI THIẾT KẾ MẠNH HƠN MODEL LÀM BÀI: phát hiện, vòng 67 với Gemini, ĐĂNG KÝ (12:10 UTC 2026-12-26, trước lượt chạy đầu tiên)
**Phát hiện (chỉ từ phòng I-85, lượt train).** Trong mọi phòng thí nghiệm, agent viết chương trình cũng là `gpt-6-luna-low`, đúng model và mức suy nghĩ của model làm bài. Nhìn vào 6 phiên I-85: chương trình dài khoảng 440 ký tự; ý tưởng và mã hay lệch nhau (ghi "nhờ mô hình viết lại truy vấn" nhưng mã không gọi mô hình); `show_run` dùng 0 lần; bản cuối của hai phiên nối nguyên câu hỏi vào mọi truy vấn nên 0/27 và 0/21. Lượt mở đầu, cùng đề bài, 3 mẫu mỗi mức: chương trình điều tra dài 51–134 ký tự ở `low`, 241–299 ở `xhigh`.
**Bằng chứng ngược chiều đã có:** nhánh H của I-68 (đề xuất một ý nhỏ bằng một lần gọi) không hơn khi suy luận nhiều hơn (79,7% so với 78,6% dùng được). Nhánh đó không viết chương trình qua nhiều lượt.
**Gemini vòng 67:** cho đây là điểm nghẽn thật của các phòng viết công cụ; 60% khả năng hơn từ 8 điểm trở lên trên câu train, 35–40% trên câu chưa thấy; ít tác dụng hơn ở khâu cuối của TB2/AppWorld. Khuyên đưa thẳng lượt trượt cho agent sau mỗi lần thử. Phản biện công bằng: đây là "người thiết kế mạnh, model làm bài nhỏ cố định", không còn là "model nhỏ tự cải tiến"; phải cho B1 cùng người thiết kế, và có đối chứng viết một lần không qua phòng thí nghiệm.
**Đổi gì:**
- Thêm phiên 7, 8, 9 vào phòng I-85, trong H0, cùng đề bài, cùng 7 lần thử và 35 câu. Người thiết kế: `gpt-6.2-sol`, mức `xhigh`. Model làm bài, model bên trong công cụ và model của các chương trình phân tích vẫn là `gpt-6-luna-low`. Phiên 7, 8 thấy công cụ của I-76 như phiên 2, 5; phiên 9 không thấy, như phiên 3, 6.
- Ba phiên này được đưa thẳng, sau mỗi lần thử: số câu được/mất so với khi chưa có chương trình, và một lượt trượt mỗi loại (chưa đọc được đáp án / đã đọc mà vẫn sai). Vì đổi hai thứ cùng lúc nên không tách được phần của từng thứ; mục tiêu là kết quả.
- **Dừng sớm:** phiên nào sau ít nhất 4 lần thử mà bản tốt nhất vẫn thấp hơn harness chủ của nó từ 15 điểm trở lên thì dừng. Hiện áp dụng cho phiên 1 (37,1%) và phiên 4 (34,3%) trong bản ghép (58,6%).
- **Vào bước chọn:** bản viết trong H0 phải hơn cả H0 + công cụ I-76 (40,0%, hai lượt), không chỉ hơn H0. Bản ghép đã có công cụ tốt hơn mức đó.
**Đo:** trung bình của bản tốt nhất mỗi phiên (hai lượt), 3 phiên mới so với 4 phiên cũ trong H0. Từ +8 điểm trở lên thì dùng người thiết kế này cho các phòng còn lại (vòng lặp, khâu cuối) và chạy lại B1 với cùng người thiết kế trước khi so sánh. Lần thử đầu tiên của mỗi phiên mới coi như đối chứng "viết một lần". Mọi báo cáo phải nói rõ người thiết kế là model khác.
**I-100 đổi theo (chưa chạy lượt nào):** agent tìm tài liệu, thiết kế và viết mã dùng cùng người thiết kế này. Luật dừng, chọn, test giữ nguyên.

### I-101: bản đầu tiên của người thiết kế mạnh, và ĐĂNG KÝ đo sớm (13:01 UTC 2026-12-26, trước lượt chạy đầu tiên của phép đo này; `scripts/i101_run.py`)
**Số trong phòng (35 câu agent đã xem, một lượt).** Bản đầu tiên của phiên 7 (`s7t1`) đúng 29/35 = 82,9%, trong harness H0 (24,3%; H0 + công cụ I-76 40,0%; bản ghép 58,6%). Tài liệu bằng chứng hiện ra ở 91% số lượt, đáp án có trong chữ đã đọc ở 78%. Trung vị 2 lần tìm mỗi lượt, 3 lần gọi mô hình trong mỗi lần tìm, 90 nghìn token mỗi lượt.
**Đã kiểm tra:** chương trình là quy trình chung (cắt tài liệu thành đoạn và dựng chỉ mục; mô hình lập tối đa 12 truy vấn ngắn; đọc đoạn, ghi phát hiện, lập truy vấn tiếp theo các tên vừa gặp; chọn đoạn trích trả về). Không có đáp án, tên riêng hay câu hỏi nào trong mã. Mọi lời gọi khi làm bài là `gpt-6-luna-low`. Người thiết kế không thấy đáp án trong lúc làm bài, nhưng thấy 35 câu này, nên số trên cao hơn thực tế ở mức chưa biết.
**Phép đo:**
1. `unseen`: bản đầu tiên của mỗi phiên 7, 8, 9, trong đúng harness của phiên, trên 45 câu chưa phiên nào thấy, 2 lượt. Đây cũng là đối chứng "viết một lần, không có phòng thí nghiệm" của Gemini (vòng 67).
2. `test`: chỉ khi `s7t1` hơn số đã lưu của bản ghép trên cùng 45 câu (49,3%). Khi đó đo `s7t1`, đóng băng, trên 100 câu test chính thức × 3 lượt như I-91. So với H0 (23,0%) và bản ghép (56,0%), Holm trên hai phép so, một phía 0,025.
**Ràng buộc:** không số nào ở đây quay lại phòng thí nghiệm. Kết quả test không dùng để chọn, sửa hay dừng bản nào; bản cuối của I-85 vẫn chọn trên 45 câu. Trên 100 câu test này đã đo nhiều phiên bản, nên báo cáo phải kể hết, và phép xác nhận trên câu mới vẫn phải chạy.
**Phải nói khi so với B1–B3:** người thiết kế là model khác và được đổi công cụ. Chưa được nói "pipeline hơn B1" trước khi B1 có cùng người thiết kế và cùng quyền.

**Sửa bước `choose` của I-85 (trước khi phòng xong, chưa chạy lượt nào).** Mỗi bản vào chung kết được đo ở hai nơi: trong bản ghép (như đã đăng ký) và trong chính H0 của phiên. Lý do: vòng lặp của bản ghép được tìm cho công cụ yếu hơn, gọi tìm kiếm nhiều lần, có thể không hợp với công cụ mới. Số bản đi tiếp sau lượt đầu: 4 thay vì 3. Luật thắng giữ nguyên: đúng nhiều nhất trên 45 câu và phải hơn bản ghép.

### I-83 TB2: bước chọn xong (12:49 UTC 2026-12-26)
Bản thắng `s1t5`, trung bình +0,7 điểm: trên H0 44,4 → 45,8%, trên harness hiện tại 45,8 → 45,8%. `s3t4` cũng 45,8% và 45,8%. Theo luật (trung bình > 0) `s1t5` sang bước test. Mức tăng rất nhỏ, không kỳ vọng đạt ngưỡng.

### I-101: kết quả trên 45 câu chưa thấy (13:22 UTC 2026-12-26) và vòng 68 với Gemini
**`s7t1`, bản đầu tiên của phiên 7, trong H0: 68,9% (90 lượt; lượt một 30/45, lượt hai 32/45).** Cùng 45 câu, số đã lưu: bản ghép 49,3%, H0 16,3%. Đạt điều kiện để đo test (hơn bản ghép), nên phép đo test chính thức bắt đầu 13:22 UTC. Mỗi lượt: 15 lần gọi mô hình, 146 nghìn token, 4 lần gọi công cụ.

**Gemini vòng 68, phần tôi nhận:**
- Nếu bản đầu tiên đã gần bằng bản tốt nhất sau 7 lần thử thì phần vòng lặp của phòng thí nghiệm gần như không đóng góp. Khi đó thứ pipeline làm được là: mở đúng chỗ cho người thiết kế (công cụ tìm kiếm được gọi mô hình và có chỉ mục riêng), và chọn an toàn trên câu chưa thấy. Phải báo cáo đúng như vậy.
- Đối chứng quan trọng nhất: bản ghép cũ với cùng số truy vấn và cùng số lần gọi mô hình. Một lần gọi `search` mới chạy tới khoảng 20 truy vấn và 3 lần gọi mô hình. I-85 đã đăng ký nhánh `control` (bản ghép được thêm lần gọi mô hình và công cụ); I-96 làm tương tự cho I-82.
- B1 với cùng người thiết kế, cùng quyền viết công cụ có gọi mô hình và chỉ mục, ba lần lặp.
- Đối chứng viết một lần khi KHÔNG được xem câu train: `s7t1` đã chạy 6 chương trình phân tích và xem 1 lượt trước khi viết, nên chưa phải "không dữ liệu".
- Ở 83%, sai số chuẩn của một lượt trên 35 câu là khoảng 6 điểm, nên các lần thử sau khó phân biệt với nhiễu. Hướng xử lý: vòng sau dùng thêm câu train mới thay vì đo lại 35 câu cũ.
**Phần đã kiểm tra lại:** mốc H0 24,3% trên 35 câu và `s7t1` đều có cùng khâu đọc lại cuối (H0 của phòng); số do chính vòng lặp viết ra cũng là 82,9%, nên khâu đó không góp phần. Người thiết kế có thể đã biết các bài báo về đúng loại benchmark này từ trước; không loại trừ được, phải nêu.
**Hai benchmark còn lại:** Gemini đề nghị cho người thiết kế mạnh viết cả vòng lặp (`solve`), xem cặp lượt đúng/lượt trượt của cùng một bài, phép thử rẻ nhất là bản đầu tiên của 3 phiên. I-100 (nghiên cứu tài liệu + sửa đổi lớn trên TB2) chạy trước với cùng người thiết kế.

**Vận hành.** Dựng chỉ mục trong cùng tiến trình với các lượt chạy mất 12–20 phút và có khoá chung bắt mọi phiên chờ. Đã sửa: khoá riêng cho từng chương trình, lấy tài liệu theo lô, dựng trong tiến trình riêng. Nội dung chương trình nhận được không đổi.

### I-101: B1 với cùng quyền và cùng người thiết kế, ĐĂNG KÝ (13:39 UTC 2026-12-26, chưa chạy lượt nào; `scripts/b1k_run.sh`)
**Thay cho I-89b** (B1 chỉ được viết công cụ không gọi mô hình, người thiết kế là model nhỏ; chưa chạy lượt nào), vì pipeline giờ giao ra một thứ khác.
- B1 giữ nguyên thuật toán (20 vòng, mỗi vòng một ứng viên, 2 lượt trên tập val, xuất phát từ H0). Được thêm: file `search_agent.py` với đúng chữ mô tả giao diện và đúng giới hạn của phòng I-85; hai lời gọi của người đề xuất dùng `gpt-6.2-sol` mức `xhigh`. Model làm bài vẫn là `gpt-6-luna-low`.
- Ba lần lặp, chạy sau bước chọn của I-85. Không lần nào bị bỏ khỏi báo cáo.
- **Phép so:** bản do I-85 giao ra so với trung bình ba lần lặp của B1, trên 100 câu test × 3 lượt, một phía 0,025. Đọc một lần khi đủ cả ba.
- Nếu B1 bằng hoặc hơn thì phải kết luận: phần tăng đến từ quyền mới và người thiết kế mạnh, không phải từ cách tìm của pipeline.

### I-101: TEST CHÍNH THỨC BrowseComp-Plus, 75,3% (14:10 UTC 2026-12-26; đọc một lần, đúng đăng ký)
Chương trình đầu tiên của phiên 7 (người thiết kế `gpt-6.2-sol` mức `xhigh`; model làm bài và mọi lời gọi bên trong công cụ vẫn là `gpt-6-luna-low`), 100 câu × 3 lượt, 300 lượt không lỗi, một bản đóng băng duy nhất.

| Bản | Đúng | Sai | Không trả lời | Đúng trong số có trả lời |
|---|---|---|---|---|
| H0 | 23,0% | 8,3% | 68,7% | 73,4% |
| bản ghép (I-91) | 56,0% | 15,0% | 29,0% | 78,9% |
| **I-101, chương trình đầu** | **75,3%** | 14,3% | 10,3% | 84,0% |

- So với H0: **+52,3 điểm** (95% +44,0..+60,7), hơn ở 71 câu, kém ở 3 câu: đạt. So với bản ghép: **+19,3 điểm** (95% +11,3..+27,7), hơn ở 39, kém ở 10: đạt (Holm trên hai phép, một phía 0,025).
- Không phải do ép đoán: số câu sai không tăng so với bản ghép, và phần tăng so với H0 vẫn là +46,3 điểm nếu mỗi câu sai bị trừ một điểm.
- Mỗi lượt: 3,6 lần gọi công cụ, 13,1 lần gọi mô hình, 122 nghìn token. Bản ghép dùng khoảng 443 nghìn token mỗi lượt (đo trên câu train của phòng I-85), nên phần hơn không đến từ việc tính nhiều hơn.
- Đã kiểm tra chương trình: 6.267 ký tự, chỉ dùng json, re, math, Counter; các số từ bốn chữ số đều là giới hạn độ dài; không có tên model, đáp án hay mã tài liệu.
- Chuỗi ba tập khớp nhau: 82,9% trên 35 câu của phòng (câu đã dùng để đo), 68,9% trên 45 câu chưa thấy, 75,3% trên test.

**Phần không phải do pipeline tự làm:** quyền thay công cụ tìm kiếm bằng một chương trình được gọi mô hình, và việc đổi người thiết kế sang model mạnh, đều do tôi mở. B1, B2, B3 trong bảng chính không có hai thứ này. Vì vậy **chưa được nói "pipeline của ta hơn B1"** trước khi có ba lần lặp B1 cùng quyền, cùng người thiết kế (đã đăng ký, `scripts/b1k_run.sh`).
**Chưa biết:** vòng lặp của phòng thí nghiệm có thêm gì so với chương trình viết lần đầu không. Lượt thử thứ hai của phiên 7 được 74,3% trên 35 câu, không hơn lượt đầu.
Các bản đã đo trên cùng 100 câu này, kể hết: H0; H0+công cụ I-76; bản chính; bản chính+công cụ; H0+chỉ mục; bản chính+chỉ mục; MR; mỗi bản có và không có khâu chốt; bản ghép; và bản này. Phép xác nhận trên 300 câu khác vẫn phải chạy.

### I-85: sửa đăng ký của bước xác nhận (14:10 UTC, trước khi có lượt xác nhận nào)
- Thêm H0 làm mốc thứ nhất. Thứ tự: bản giao ra > H0; > bản ghép; > bản ghép với cùng số lần gọi mô hình. Phép sau chỉ đọc khi phép trước đạt.
- Phép thứ ba bỏ qua nếu bản ghép vốn đã gọi mô hình nhiều hơn: khi đó các lượt của chính bản ghép là đối chứng.
- Xác nhận chung I-76/I-82 và phép thử sớm I-72 lùi lại sau, vì các bản đó đã kém xa. Chúng không bị bỏ khỏi báo cáo.

### I-100 trên AppWorld, ĐĂNG KÝ (14:13 UTC 2026-12-26, trước lượt chạy đầu tiên)
**Đổi thứ tự.** Đăng ký cũ để AppWorld sau kết quả Terminal-Bench 2. Nay mở song song, vì phép đo trên 45 câu train chưa thấy của BrowseComp-Plus (68,9% so với 49,3%) cho thấy đòn bẩy là người thiết kế mạnh, và AppWorld không tranh chỗ đĩa với container của TB2.
- Giữ nguyên mọi luật của I-100: bắt đầu từ H0, hai vòng (6 ứng viên mới; rồi 3 mới, 2 bản sửa của bản đầu, 1 của bản nhì), ba bản đầu đủ 3 lượt, dừng sau vòng một nếu bản đầu không hơn H0 ít nhất 5 điểm. Người đọc tài liệu, thiết kế và viết mã là `gpt-6.2-sol` mức `xhigh`; model làm bài vẫn là `gpt-6-luna-low`.
- **Task để đo:** 28/50 task train mà không phải lượt đã lưu nào cũng giải được (mã tự chọn). H0 giải 58,3% trong số đó (84 lượt), harness của pipeline chính 82,1% (56 lượt).
- **Chọn:** hai bản đầu cùng harness của pipeline chính, chạy cạnh nhau trên cả 50 task train × 3 lượt mới. Bản cao nhất thắng; hoà thì giữ harness cũ.
- **Test:** chỉ khi có bản mới thắng. So một lần với các lượt test đã lưu của harness pipeline chính (83,8%), một phía 0,025.
- **Biết trước:** harness của pipeline chính đã giải 90% task train, nên trên cả 50 task chỉ còn khoảng 10 điểm để hơn.

### Gemini vòng 69 và đối chứng "viết không nhìn dữ liệu", ĐĂNG KÝ (14:18 UTC 2026-12-26, trước bản nháp đầu tiên)
**Gemini:** ba điểm yếu lớn nhất của con số 75,3%: (1) luật chơi khác H0 và B1–B3 cũ (một lần gọi `search` chạy nhiều truy vấn bên trong và gọi mô hình), (2) mới có một chương trình của một phiên, và 100 câu test đã được đọc nhiều đợt, (3) chưa tách được phần của pipeline khỏi khả năng viết mã một lần của model mạnh. Đề nghị cho bước sau: ghép công cụ mới với các vòng lặp đã có (bước chọn của I-85 đã làm việc này trong bản ghép và trong H0; bước ghép I-82 lần hai sẽ làm đủ), và luật tự dừng khi số câu train còn sai quá ít.
**Đối chứng `blind`** (`scripts/i101_run.py blind`): cùng người thiết kế, cùng chữ mô tả giao diện và giới hạn mà phiên 9 nhận, nhưng **không** có câu hỏi, lượt chạy, số đo hay công cụ có sẵn nào. Viết ba bản độc lập; bản bị từ chối được gửi lại kèm lý do, nhiều nhất ba lần, như trong phòng. Cả ba bản đo trong H0 (cùng khâu cuối như phiên 7) trên 45 câu chưa phiên nào thấy × 2 lượt. Tính cả ba, không bỏ bản nào; bản bị từ chối đến cùng tính như không có công cụ mới.
**Cách đọc, định trước** (mỗi bản 90 lượt, sai số khoảng ±6 điểm, nên đây là mô tả):
- Trung bình ba bản thấp hơn trung bình các bản đầu của phiên 7, 8, 9 từ 8 điểm trở lên: xem dữ liệu trước khi viết có ích.
- Trung bình ba bản không kém bản cuối I-85 giao ra quá 5 điểm: phải viết rõ rằng phòng thí nghiệm không thêm được gì đo được, phần tăng đến từ quyền mới cộng kiến thức sẵn có của người thiết kế.

**Ghi nhanh (14:40 UTC 2026-12-26).** Phiên 8, độc lập với phiên 7, có chương trình đầu tiên cũng đạt 29/35 = 82,9% trên câu của phòng. Vậy mức này không phải do may mắn của một phiên. Bản đó sẽ đo trên 45 câu chưa thấy cùng bản đầu của phiên 9 (`unseen`). Còn 250 câu train của BrowseComp-Plus chưa dùng ở bất kỳ bước nào, đủ cho một vòng phòng thí nghiệm mới mà không đụng tới 300 câu xác nhận.
**Nhật ký cũ** của các thí nghiệm đã xong (b4mix, I-67, I-68) trên BrowseComp-Plus đã được nén không mất dữ liệu (19.404 tệp còn 164 MB, đối chiếu từng tệp trước khi bỏ bản gốc); cách khôi phục nằm trong `results/trajectories/browsecomp_plus_old.RESTORE.txt`.

**Ghi nhanh (16:55 UTC 2026-12-26).**
- **Phép so với B1 đã có mã** (`scripts/i101_run.py versus`, viết trước khi có lần lặp B1 nào): bản I-85 giao ra và bản cuối của ba lần lặp B1 chạy cạnh nhau, 100 câu test × 3 lượt mỗi bản; ba lần lặp được tính ngang nhau; thiếu bất kỳ bản nào thì không chạy, thiếu bất kỳ lượt nào thì không in kết quả.
- **Đối chứng `blind`** bị máy dừng lúc 16:33 vì hết bộ nhớ, khi đã có hai bản nháp và chưa có lượt đo nào. Hai bản nháp được giữ; hàng đợi chạy tiếp bản thứ ba. Các kịch bản của công cụ tìm kiếm nay cho Java trả lại bộ nhớ khi rảnh; cách đo không đổi.
- **Phòng I-85**, trên 35 câu của phòng: phiên 7 (5 lượt thử) 82,9 / 74,3 / 85,7 / 91,4 / 80,0%; phiên 8 (3 lượt) 82,9 / 82,9 / 80,0%; phiên 9 (3 lượt; phiên này không được thấy công cụ I-76) 48,6 / 77,1 / 85,7%. Đây là số trên câu dùng để tìm, một lượt mỗi câu; chưa kết luận được gì trước bước chọn trên 45 câu chưa thấy.

### I-83, test Terminal-Bench 2: chạy lại các lượt mất vì máy (17:24 UTC 2026-12-26, trước khi có ai đọc kết quả)
- Đăng ký ban đầu: lượt mà container bị dừng 5 lần do hết đĩa thì tính như không có khâu cuối. Đến nay 15 trong 264 lượt (4 bài) rơi vào trường hợp này.
- Đĩa cạn hôm nay là do lỗi của tôi, không do bài làm: tiến trình của phòng I-85 giữ mở 7,6 GB chỉ mục đã xoá. Đã sửa và lấy lại 7 GB.
- **Thay đổi duy nhất:** bỏ dấu "mất" của đúng 15 lượt đó và chạy lại một lần, theo cùng luật. Lượt nào vẫn mất thì tính như không có khâu cuối, như cũ. Tôi mới chỉ xem số lượt mất, chưa xem đúng/sai của lượt nào. Các lượt khác giữ nguyên. Bản gốc của bảng được giữ để đối chiếu; khi báo cáo sẽ nêu cả hai cách tính.

**Ghi chú vận hành (tối 2026-12-26 UTC).** Nhật ký của các thí nghiệm Terminal-Bench 2 đã xong (b4mix, b4tb2v8i, b4tb2v8j, b4tb2v8k) đã được nén không mất dữ liệu và đối chiếu từng tệp trước khi bỏ bản gốc; cách khôi phục nằm trong `results/trajectories/terminal_bench2_old.RESTORE.txt`. Không bước nào đang chạy đọc các nhật ký này.

**Ghi nhanh (19:30 UTC 2026-12-26).**
- **Phòng I-85** (35 câu của phòng, mỗi câu một lượt): phiên 7 đã hết 7 lượt thử, tốt nhất 91,4% (hai chương trình cùng mức; lượt cuối 88,6%); phiên 8 sau 5 lượt vẫn là 82,9% của chương trình đầu; phiên 9 sau 5 lượt là 85,7%. Chỉ phiên 9 cho thấy mức tăng rõ sau chương trình đầu (48,6 → 85,7%).
- **I-100 AppWorld**, vòng một: ứng viên thứ tư 71,4%, thứ năm 67,9% (28 bài train khó, một lượt; H0 58,3%, harness của pipeline chính 82,1%). Còn một ứng viên.
- **Hạn mức:** từ lúc hạn mức tuần được làm mới (25/12 22:50 UTC) đã dùng khoảng 1.420 triệu token đầu vào, tức khoảng 9 triệu cho mỗi điểm phần trăm; còn 145 điểm trên ba tài khoản, khoảng 1.250 triệu. Ước lượng cho các bước đã đăng ký (chọn và xác nhận I-85, ba lần lặp B1K, phép so `versus`) là 1.300 đến 1.900 triệu. Vậy lần lặp cuối của B1K và phép so với B1 có thể phải chờ hạn mức mới (2027-01-01 22:50 UTC). Thứ tự và số lượt đã đăng ký không đổi.

### I-101, đối chứng "viết một lần, không nhìn dữ liệu": XONG (20:50 UTC 2026-12-26)
45 câu train chưa phiên nào thấy, 2 lượt mỗi câu, cùng harness H0 + khâu đọc cố định:

| Bản | Đúng |
|---|---|
| Viết một lần, bản 1 / 2 / 3 | 72,2 / 67,8 / 68,9% (trung bình 69,6%) |
| Chương trình đầu của phiên 7 (đã xem dữ liệu) | 68,9% |
| Bản ghép cũ | 49,3% |
| H0 | 16,3% |

- Trung bình ba bản trừ bản đầu phiên 7: +0,7 điểm, 95% −4,8 đến +6,7. **Ở chương trình đầu, xem dữ liệu trước khi viết không cho thấy ích lợi nào.** Cách đọc đã đăng ký (so với trung bình các bản đầu của phiên 7, 8, 9, và với bản cuối I-85 giao ra) chờ hai phép đo còn lại.
- **Phải nói khi báo cáo 75,3%:** phần tăng so với H0 đến từ quyền viết công cụ gọi mô hình cộng khả năng viết mã của người thiết kế mạnh. Chưa có bằng chứng rằng phòng thí nghiệm thêm được gì.
- Câu nào trượt gần như không phụ thuộc chương trình (`scripts/i101_where.py`, bốn bản × 2 lượt): 30 câu đúng 97,1% số lượt, 15 câu đúng 14,2%. Trong 103 lượt trượt ở 15 câu khó: 48 lượt không gặp tài liệu bằng chứng lẫn đáp án, 26 lượt có liệt kê tài liệu nhưng đáp án không nằm trong chữ đọc được, 22 lượt có cả hai mà vẫn sai, 7 lượt gặp đáp án ở tài liệu khác. Số này chỉ để chẩn đoán và viết báo cáo, không đưa cho agent nào.
- **Bài học cho pipeline:** khi bản hiện tại đã làm đúng phần lớn câu của phòng, hai phần ba số lượt đo rơi vào câu mà bản nào cũng làm được; bảy lượt thử của phiên 8 không tách nổi nhau (77 đến 89%) là vì vậy.
- **Đính chính ghi nhanh 14:40:** 250 câu "chưa dùng" chính là bộ câu của phép xác nhận I-85, nên không thể vừa làm câu train mới vừa làm câu xác nhận.

### I-102, phòng thí nghiệm trên câu còn trượt: phép thử sớm, ĐĂNG KÝ (20:56 UTC 2026-12-26, trước khi chạy)
**Ý tưởng cho pipeline.** Sau mỗi vòng, bộ câu xác nhận đã đọc và chốt trở thành nguồn câu train của vòng sau (không tốn thêm lượt chạy). Vòng sau đo chủ yếu trên những câu mà bản hiện tại còn trượt, thay vì trên câu bất kỳ, nên một lượt đo cho nhiều thông tin hơn. Bộ phận được mở do số liệu quyết định: đa số lượt trượt không có đáp án trong chữ đọc được thì mở công cụ tìm, ngược lại mở khâu chốt.

**Gemini vòng 70** (chỉ gửi ý tưởng và số tổng):
- Lỗi nặng nhất: một điểm số có trọng số theo tầng bị 15 câu dễ chi phối. Một câu dễ trượt ngẫu nhiên trừ 4,8 điểm, một câu khó cứu được chỉ cộng 0,7 điểm. Tôi tính lại: tầng dễ chiếm khoảng 3/4 phương sai. **Nhận:** chấm hai số riêng, tối ưu trên câu khó, kèm điều kiện không thoái lui trên ít nhất 35 câu dễ.
- Trước khi mở, kiểm xem câu khó có cứu được không. **Nhận**, thành phép thử dưới đây.
- Lần lặp đầu của B1 nên chạy trước I-102, vì nó quyết định điều được phép kết luận. **Nhận.**
- Dự đoán của Gemini: I-102 với tìm kiếm theo từ khoá thêm khoảng +2,5 điểm trên câu bất kỳ; xác suất đạt từ +4 điểm là 25 đến 30%.

**Phép thử sớm** (`scripts/i102_probe.py`, chỉ để chẩn đoán, không đưa vào harness hay cho agent nào), trên 45 câu chưa thấy, tách 15 câu khó và 30 câu dễ như ở mục trước:
1. `ceiling`: mô hình nhỏ nhận thẳng câu hỏi và toàn văn các tài liệu bằng chứng, trả lời 2 lần. Chỉ mở I-102 nếu nó đúng từ 50% trở lên ở câu khó.
2. `wall`: thứ hạng tốt nhất của một tài liệu bằng chứng khi tìm bằng các truy vấn mà các lượt chạy đã viết và bằng chính câu hỏi, sâu tới 1.000. Nếu quá nửa số câu khó không có tài liệu nào trong 1.000 kết quả đầu thì vấn đề là lệch từ vựng, viết lại chương trình tìm khó cứu được.

**Kết quả `ceiling` (20:59 UTC):** nhận thẳng tài liệu bằng chứng, mô hình nhỏ đúng 66,7% ở 15 câu khó (10 câu đúng cả hai lần, 5 câu sai cả hai lần) và 98,3% ở 30 câu dễ. **Qua ngưỡng 50%.** Nếu tìm và đọc được hết bằng chứng, trần trên 45 câu này vào khoảng 88%, so với khoảng 70% hiện nay.

### I-102, thiết kế đầy đủ, ĐĂNG KÝ (21:18 UTC 2026-12-26, trước mọi lượt chạy của phòng)
Mã: `scripts/i102_run.py`, `tests/test_i102_run.py`. Chỉ mở khi (a) cả hai phép thử sớm không loại nó, và (b) phép xác nhận I-85 đã chạy đủ và phán quyết đã được in, ghi.
- **Bản hiện tại** = bản I-85 giao ra, do chính pipeline tìm ra từ H0.
- **Chia câu:** từ các lượt đã lưu của bản hiện tại trên 250 câu xác nhận I-85. "Trượt" = sai cả hai lượt; còn lại là "câu khác". Chia ngẫu nhiên, không trùng: phòng nhận tối đa 40 câu trượt và 35 câu khác; bước chọn nhận tối đa 35 câu trượt và 50 câu khác. Nếu ít câu trượt hơn dự kiến thì chia theo cùng tỉ lệ.
- **Bộ phận nào được mở:** ở các lượt trượt, nếu từ 50% trở lên không có đáp án trong chữ mô hình đọc được thì mở công cụ tìm; ngược lại mở khâu chốt (khi đó dừng để viết phòng cho khâu chốt).
- **Phòng:** 3 phiên, mỗi phiên 7 lượt thử, cùng người thiết kế mạnh. Mỗi lượt thử chạy 2 lượt trên câu trượt; chỉ khi hơn bản hiện tại (đo lại bằng 2 lượt mới) mới chạy thêm trên 35 câu khác. Bản nào mất quá 5 điểm ở câu khác thì không đi tiếp. Hai bản đầu mỗi phiên đo đủ 4 lượt câu trượt và 2 lượt câu khác; bản tốt nhất của phiên đi tiếp nếu vẫn hơn.
- **Chọn:** bản hiện tại, tối đa 3 bản của phòng và 3 bản **viết lại một lần** (đối chứng: cùng người thiết kế, cùng mã xuất phát, không thấy câu hỏi, lượt chạy hay con số nào) chạy cạnh nhau, 3 lượt câu trượt và 2 lượt câu khác. Điểm = trung bình hai nhóm theo tỉ lệ thật trong 250 câu. Đối chứng không được chọn. Bản thắng phải hơn bản hiện tại từ 2 điểm.
- **Xác nhận:** bản thắng so với bản hiện tại trên 300 câu khác × 2 lượt, đọc một lần, một phía 0,025. Đạt mới được đo test chính thức.
- **Phòng có ích hay không:** so trung bình các bản của phòng với trung bình ba bản viết lại ở bước chọn; báo cáo dù kết quả ra sao.
- **Điều đã biết và phải nói:** ý tưởng này đến từ số tổng trên 45 câu train chưa thấy, không từ câu test. 250 câu của I-85 từ nay là câu train; không báo cáo điểm nào của I-102 trên chúng như một kết quả. Bộ 300 câu đã dùng một lần cho phép xác nhận khâu chốt I-77, chưa bản nào của hướng agent tìm kiếm chạy qua.
- **Thứ tự dùng hạn mức:** chọn và xác nhận I-85, lần lặp đầu của B1, rồi I-102 cùng hai lần lặp còn lại của B1 (phần lớn sau khi hạn mức được làm mới 01/01 22:50 UTC).

### I-85, phòng thí nghiệm XONG (21:47 UTC 2026-12-26) và phần còn lại của I-101
**Phòng** (35 câu, 2 lượt mỗi câu cho hai bản đầu của mỗi phiên): 58 chương trình đã đo. Bản tốt nhất của từng phiên:

| Phiên | Người thiết kế | Bản tốt nhất |
|---|---|---|
| 7 / 8 / 9 | mô hình mạnh | 91,4 / 90,0 / 87,1% (trung bình 89,5%) |
| 2 / 3 / 5 / 6 | mô hình nhỏ, cùng harness H0 | 38,6 / 24,3 / 35,7 / 17,1% (trung bình 28,9%) |

- Luật đã đăng ký (chênh từ 8 điểm): **chênh 60,6 điểm, đạt.** Người thiết kế mạnh là điều kiện quyết định của phòng này. Phòng vòng lặp với người thiết kế mạnh được phép mở, nhưng xếp sau I-102.
- Ba bản của phiên 7, 8, 9 vào bước chọn (45 câu chưa thấy, cả trong H0 lẫn trong bản ghép); bước chọn bắt đầu 21:48 UTC.

**Chương trình đầu của mỗi phiên trên 45 câu chưa thấy** (2 lượt): phiên 7 68,9%, phiên 8 66,7%, phiên 9 45,6%; trung bình 60,4%.
**Đối chiếu với ba bản viết một lần không thấy dữ liệu** (69,6%): bản viết một lần **hơn** 9,3 điểm (95% +4,4 đến +14,1). Cách đọc đã đăng ký là "thấp hơn từ 8 điểm thì xem dữ liệu có ích"; kết quả ngược chiều, nên **xem dữ liệu không giúp chương trình đầu tiên tốt hơn.** Chênh lệch đến từ phiên 9 (chương trình đầu rất đơn giản); chỉ tính phiên 7 và 8 thì chênh 1,9 điểm (95% −2,4 đến +6,1). Nhận xét chỉ tính hai phiên này là sau khi thấy số. Câu hỏi còn lại, các lượt thử sau có giúp gì không, do bước chọn trả lời.

**I-100 AppWorld:** ứng viên thứ tư tụt từ 71,4% (một lượt) xuống 60,7% sau 3 lượt (84 lượt chạy); thứ hai 66,1% và thứ năm 66,1% sau 2 lượt. H0 58,3%.
**I-102, phép thử `wall`:** lần chạy đầu bị chính giới hạn 25 phút của tôi cắt trước khi in kết quả; đang chạy lại, chỉ đổi cách đọc để không nạp toàn văn tài liệu.

**I-102, kết quả `wall` (22:15 UTC 2026-12-26):** số câu có ít nhất một tài liệu bằng chứng trong các kết quả đầu, theo truy vấn tốt nhất:

| Nhóm câu, truy vấn | 5 kết quả đầu | 50 | 200 | 1.000 |
|---|---|---|---|---|
| Khó (15), truy vấn các lượt chạy đã viết | 10 | 12 | 14 | 15 |
| Khó (15), chính câu hỏi | 0 | 1 | 2 | 7 |
| Dễ (30), truy vấn các lượt chạy đã viết | 28 | 29 | 30 | 30 |
| Dễ (30), chính câu hỏi | 1 | 2 | 6 | 15 |

- **Không bị loại:** câu khó nào cũng có tài liệu bằng chứng trong 1.000 kết quả đầu của một truy vấn nào đó. Tìm theo từ khoá vẫn tới được tài liệu; phần còn thiếu là viết đúng truy vấn ổn định và lấy đúng đoạn. Dự đoán của Gemini rằng lệch từ vựng là nguyên nhân chính không được ủng hộ.
- Giới hạn: đây là tài liệu bằng chứng bất kỳ, chưa chắc là tài liệu chứa đáp án; truy vấn gộp từ 8 lượt chạy nên một lượt riêng lẻ khó đạt mức này.
- Cả hai phép thử sớm đều qua, nên I-102 mở khi phép xác nhận I-85 đã được đọc.

**I-100 AppWorld:** ứng viên thứ hai 64,3% sau 3 lượt (H0 58,3%), qua ngưỡng +5 điểm để có vòng hai; ứng viên thứ năm còn thiếu một lượt.

### I-100 AppWorld, vòng một XONG (22:22 UTC 2026-12-26)
28 bài train phân biệt được; H0 58,3%, harness của pipeline chính 82,1%:

| Ứng viên | Lượt 1 | Sau 2 lượt | Sau 3 lượt |
|---|---|---|---|
| Chia nhỏ việc khi cần | 67,9% | 66,1% | **64,3%** |
| Bộ nhớ rút từ cặp đúng/sai | 67,9% | 66,1% | 64,3% |
| Kiểm tra trước khi ghi | 71,4% | 67,9% | 60,7% |
| Sửa mã theo lỗi khi chạy | 53,6% | | |
| Ô làm việc trong trình thông dịch | 53,6% | | |
| Ẩn bớt kết quả cũ | 39,3% | | |

- Bản tốt nhất hơn H0 6,0 điểm, vừa qua ngưỡng đã đăng ký (5 điểm), nên vòng hai chạy. Cả ba bản đứng đầu đều giảm khi đo thêm, đúng như khi chọn bản cao nhất từ một lượt.
- Khoảng cách tới harness của pipeline chính vẫn là 18 điểm. Trên AppWorld, người thiết kế mạnh viết lại cả vòng lặp trong một bước **không** cho mức tăng như ở công cụ tìm kiếm của BrowseComp-Plus.

### Tình trạng lúc 23:51 UTC 2026-12-26
- Cả ba tài khoản cùng chạm hạn mức 5 giờ, mở lại lần lượt 23:52, 00:17 và 01:46 UTC. Hạn mức tuần còn 22/35/49% (tổng 106 điểm, lúc 22:16 là 121).
- I-85 bước chọn: xong 3 trong 7 cách của lượt đầu. I-83 trên Terminal-Bench 2: khâu cuối can thiệp ở 117 trong 264 lượt test, còn thiếu 15 lượt đối chứng. I-100 AppWorld: ứng viên đầu của vòng hai 50,0% trên 28 lượt, dưới H0 (58,3%).

### Máy khởi động lại lúc 01:29 UTC 2026-12-27; đổi thứ tự vì hạn mức
- Mọi hàng đợi chạy tiếp từ chỗ dở, không lượt đã ghi nào bị lỗi.
- Hạn mức tuần còn 7/35/49% (91 điểm; khoảng 9 triệu token vào mỗi điểm). Ước tính từ lượt đã đo (0,17-0,93 triệu token mỗi lượt): phần còn lại của bước chọn I-85 khoảng 30 điểm, phép xác nhận 250 câu khoảng 55-85 điểm.
- Vì thế ba lần lặp B1 (B1K) **chờ phép xác nhận của I-85 xong** thay vì bắt đầu ngay sau bước chọn. Chỉ đổi thứ tự; luật, số câu, số lượt và ngưỡng giữ nguyên, và lúc đổi chưa đọc kết quả nào của bước chọn. Hạn mức tuần mới (01/01, 22:50 UTC) đủ cho cả B1K, phép so với B1 và I-102.
- I-100 AppWorld, vòng hai: ứng viên thứ hai 50,0% (28 lượt), dưới H0 (58,3%); ứng viên thứ ba đang đo.

### I-83, khâu cuối có công cụ trên Terminal-Bench 2: TEST XONG, KHÔNG ĐẠT (01:37 UTC 2026-12-27)
264 lượt đã lưu của 33 task test chính thức (8 lượt mỗi task), cùng lượt đó có và không có khâu cuối `s1t5`:

| Cách tính 15 lượt bị máy ngắt | Không khâu cuối | Có khâu cuối | Chênh (95%) | Task tốt lên / xấu đi | p một phía |
|---|---|---|---|---|---|
| Đã chạy lại (cách chính, sửa ngày 26/12) | 44,3% | 45,5% | +1,1 (−3,0 đến +5,7) | 4 / 4 | 0,38 |
| Tính như không có khâu cuối (cách gốc) | 44,3% | 45,8% | +1,5 (−2,3 đến +6,1) | 4 / 4 | 0,32 |

- Ngưỡng đã đăng ký là p ≤ 0,025: cả hai cách đều không đạt. Khâu cuối can thiệp ở 117 lượt; trong 111 lượt môi trường dựng lại được, nó cứu 9 lượt trượt và làm hỏng 6 lượt đúng.
- Cùng với AppWorld (83,8 → 83,8%), kết luận của I-83: cho agent viết khâu cuối có công cụ **không** cải thiện được hai benchmark hành động. Harness của pipeline trên hai benchmark này giữ nguyên.
- 6 lượt môi trường không dựng lại được đúng trạng thái cũ, tính như không đổi theo luật.

### Gemini vòng 71 (01:40 UTC 2026-12-27) và I-103, ĐĂNG KÝ (01:43 UTC, trước lượt chạy đầu tiên)
**Hỏi:** có nên chạy lại cả vòng lặp chính từ H0 với người thiết kế mạnh không. **Gemini:** chưa. Dự đoán trên test: AppWorld +1,2 điểm (15–20% khả năng từ +3 trở lên), TB2 +2,5 (35–40%). Phép thử sớm phải đo trên lượt của bản hiện tại, cả lượt trượt lẫn lượt đúng, và tính hiệu ứng ròng. Gemini đề nghị cho người thiết kế mạnh viết lại phần bài học và quy trình (bộ phận từng cho điểm lớn nhất trên AppWorld), và dừng I-100 TB2 để nhường hạn mức. Tôi nhận ý thứ nhất làm việc kế tiếp. Ý thứ hai thì không: vòng một của I-100 TB2 chỉ khoảng 25 triệu token (3 điểm hạn mức) và chạy lúc container rảnh.

**I-103: phòng khâu cuối I-83, thay người thiết kế.** Đúng phép đo Gemini yêu cầu đã có sẵn ở I-83: chương trình chạy ở cuối các lượt đã lưu, cả lượt trượt lẫn lượt đúng, chấm bằng số lượt cứu trừ số lượt phá.
- **Vì sao có thể khác I-83:** 36 chương trình của người thiết kế nhỏ trên AppWorld dài 70–1.600 ký tự, bản đi tiếp gọi model 1–2 lần mỗi lượt dù được phép 60, đa số không đổi gì ở lượt nào (85,3 → 85,3%). Ở I-85, cùng kiểu chương trình ngắn này cho 28,9%, còn người thiết kế mạnh cho 89,5%.
- **Giữ nguyên** (`scripts/i83_run.py`, `baselines/b4_close.py`): đề bài, giới hạn, số phiên (AppWorld 4, TB2 3), 8 lần thử, tập lượt đã lưu, cách chia task, luật vào bước chọn. Model làm bài và model mà khâu cuối gọi vẫn là model nhỏ. Kết quả ghi ở `results/i103`.
- **Thay đổi 1:** người viết là `gpt-6.2-sol`, mức `xhigh` (`I83_DESIGNER`).
- **Thay đổi 2, luật chọn:** bản thắng còn phải tăng trên lượt của harness hiện tại, không chỉ trên lượt H0. Ở I-83, bản thắng chỉ giúp H0 rồi không làm gì trên test.
- **Test:** chỉ khi có bản thắng, đo một lần trên các lượt test đã lưu của harness hiện tại (AppWorld 99 bài × 5 lượt, TB2 33 task × 8 lượt), đảo dấu theo task, một phía 0,025, như I-83. Đây là lần thứ hai đo chỗ này trên cùng các lượt test, và khi báo cáo phải kể cả lần thứ nhất.
- **Phải nói khi báo cáo:** khâu cuối được thêm lần gọi model (tối đa 60) và phần lần gọi công cụ agent chưa dùng; B1–B3 không có quyền này và không có người thiết kế này.
- **Thứ tự:** AppWorld ngay (phòng I-83 tốn 2,4 triệu token, không cần container). TB2 sau I-100 TB2.
- **Dự đoán của tôi trước khi chạy:** AppWorld test +1 đến +3 điểm, khoảng 35% khả năng đạt ngưỡng; TB2 +1 đến +4, khoảng 25%.
- **Ước tính lại hạn mức (01:48 UTC, từ 69 lượt đo đầu tiên):** chương trình của người thiết kế mạnh gọi model 2–7 lần mỗi lượt, khoảng 70 nghìn token, gấp 3–4 lần ở I-83. Cả phòng 32 lần thử × 100 lượt vào khoảng 220 triệu token (25 điểm hạn mức), không phải vài triệu như tôi đoán. Vẫn chạy: phần thiếu hụt rơi vào phép xác nhận 250 câu của I-85, việc này sẽ chạy nốt sau khi hạn mức tuần mở lại (01/01, 22:50 UTC).


### Hết hạn mức 5 giờ, đổi thứ tự chạy (03:45 UTC 2026-12-27)
- Từ 02:50 UTC cả ba tài khoản hết hạn mức 5 giờ (mở lại lúc 04:52, 05:27, 06:47). Hạn mức tuần còn 6/19/33% (58 điểm), giảm 30 điểm trong một giờ khi bốn việc chạy cùng lúc.
- **Thứ tự mới**, chỉ đổi thứ tự, luật và cỡ mẫu giữ nguyên: (1) I-103 AppWorld (phòng, chọn, test); (2) I-103 TB2 cùng lúc với phần còn lại của bước chọn I-85; (3) I-100 AppWorld, I-100 TB2 và mọi việc khác sau khi có hạn mức tuần mới. Lý do: chỉ I-103 có thể cho số test mới trong 58 điểm này; phép xác nhận của I-85 (55–85 điểm) dù thế nào cũng phải chờ tuần mới.
- I-100 TB2 dừng giữa vòng một để nhường container. Lúc dừng mới có một ứng viên đo xong: 12,5% (H0 18,8%). Việc này giữ nguyên dữ liệu và sẽ chạy tiếp từ chỗ dừng.
- Trong lúc chờ, bước `keep` của I-103 TB2 chạy trước, vì bước này không gọi model.

**I-103 AppWorld, giữa chừng (10 lần thử xong, đo trên 40 lượt trượt và 60 lượt đúng của tập huấn luyện; trước khi có khâu cuối là 85,3%):**

| Phiên | Tỉ lệ đúng qua các lần thử | Tốt nhất: cứu lượt trượt / giữ lượt đúng |
|---|---|---|
| 1 | 85,0 · 87,1 | 12% / 100% |
| 2 | 86,8 · 84,6 · 85,7 · 87,5 | 15% / 100% |
| 3 | 84,2 | 2% / 98% |
| 4 | **90,1** · 84,6 · 89,7 | 32% / 100% |

Người thiết kế nhỏ ở I-83: tốt nhất 86,4% sau 36 lần thử. Đây là điểm trên lượt mà phiên được xem, chưa qua bước chọn, nên chưa kết luận.

### Gemini vòng 72 (04:05 UTC 2026-12-27): đọc số giữa chừng của I-103, việc sau I-103
**Dự đoán của Gemini cho test AppWorld của I-103:** 85,3–87,3% (điểm giữa 86,3; bản hiện tại 83,8), 55–65% khả năng đạt ngưỡng. Lý do co lại từ 90,1: đó là số lớn nhất trong 10 lần thử trên 40 lượt trượt.

**Hai đề nghị đổi luật chọn của I-103, tôi không đổi:**
- Giữ hai lần thử tốt nhất mỗi phiên và đo lại: luật đã đăng ký vốn làm đúng thế (`PER_SESSION = 2`, bước chọn đo trên bài chưa phiên nào thấy).
- Loại thẳng bản phá hơn 1% lượt đúng: không nhận. Luật đã đăng ký xét hiệu ứng ròng, và đổi luật khi đã thấy số giữa chừng là sai.

**Sau I-103, Gemini so ba phương án:**

| Phương án | Benchmark | Dự đoán test | Khả năng tăng từ 3 điểm |
|---|---|---|---|
| A. Phòng bài học: người thiết kế mạnh viết lại đoạn bài học và quy trình | AppWorld | +1,5 đến +3,5 (chỉ còn +1 đến +2 nếu I-103 đã thắng) | 30–35% (15%) |
| B. Phòng chương trình chính có dữ liệu, từ bản hiện tại | TB2 | +2 đến +6 | 45–50% |
| C. Phòng "giữa lượt": chương trình được gọi model ở mỗi lần gọi công cụ, đặt lên bản hiện tại | cả hai | Gemini cho là mạnh nhất, không nêu số | — |

- **A:** Gemini chỉ ra lỗi nặng nhất là bản hiện tại đã đúng 90% trên tập huấn luyện, nên 36 bài chỉ còn khoảng 4 bài trượt để đo. Tôi đồng ý. Nếu chạy A thì tập đo phải gồm các bài từng trượt, lấy thêm từ 67 bài công khai chưa dùng, và phải nói rõ B1–B3 không có số bài này.
- **C hợp lý nhất để làm trước:** `close` của I-83/I-103 chỉ là trường hợp riêng (lần gọi cuối cùng). Quyền "được gọi model ngay trong công cụ" là thứ đã cho điểm lớn nhất trên BrowseComp-Plus. Vòng lặp chính hiện chỉ cho sửa giữa lượt bằng luật không gọi model.
- **Chưa đăng ký phương án nào.** Hạn mức tuần này chỉ đủ cho I-103, nên quyết định sau khi có số của I-103 và trước 01/01.

**Chuẩn bị cho phương án C (I-104), chưa đăng ký, chưa chạy (03:52 UTC 2026-12-27):**
- Đã có phần chạy `baselines/b4_beside.py` (12 phép kiểm tra trong `tests/test_b4_beside.py`): một chương trình do pipeline viết, được gọi lúc bắt đầu, sau mỗi lần gọi công cụ và khi agent định kết thúc. Nó được gọi model và công cụ; lần gọi công cụ tính chung vào giới hạn của benchmark.
- **Đếm chỗ còn để tăng (chỉ số đếm):** bản hiện tại trên AppWorld chỉ có 8/50 bài huấn luyện và 6/30 bài kiểm tra từng trượt ít nhất một lần. Quá ít để đo, trừ khi lấy thêm từ 67 bài công khai chưa dùng. Trên TB2 bản hiện tại trượt hơn nửa số lượt, nên nếu chạy C thì TB2 trước.

### Hạn mức tuần được đặt lại sớm; máy khởi động lại (04:35 UTC 2026-12-27)
- 04:23 UTC nhà cung cấp đặt lại hạn mức tuần của cả ba tài khoản về 100% (trước đó 6/19/33%, lịch cũ là 01/01). Lần đặt lại kế tiếp: 03/01, 04:23 UTC.
- 04:29 UTC container khởi động lại; các hàng đợi chạy tiếp từ dữ liệu đã ghi, 80 lượt AppWorld ghi sát lúc đó không có lỗi.
- **Thứ tự:** bước chọn I-85 chạy lại cùng lúc với I-103 AppWorld. I-103 TB2 vẫn sau I-103 AppWorld; I-100 AppWorld sau I-103 AppWorld; I-100 TB2 sau I-103 TB2. Sau bước chọn I-85 là phép xác nhận 250 câu, rồi B1K, I-102 như đã đăng ký. Chỉ đổi thứ tự.

### I-104, phòng chương trình đi kèm suốt lượt: ĐĂNG KÝ (04:38 UTC 2026-12-27, trước lượt chạy đầu tiên)
**Câu hỏi:** nếu pipeline được viết một chương trình đi kèm agent suốt lượt chạy, được gọi model ở mọi bước, thì AppWorld và TB2 có tăng như BrowseComp-Plus đã tăng không? Các phòng trước chỉ mở từng điểm: công cụ tìm kiếm (I-85), câu trả lời (I-77), khâu cuối (I-83, I-103). Vòng lặp chính được sửa giữa lượt nhưng chỉ bằng luật không gọi model.

**Chỗ mở** (`baselines/b4_beside.py`): hàm `beside(event, ...)` được gọi lúc bắt đầu, sau mỗi lần gọi công cụ (trước khi agent đọc kết quả) và khi agent kết thúc. Chữ nó trả về là thứ agent đọc; ở lúc kết thúc, nó có thể cho agent làm tiếp (tối đa 6 lần). Tối đa 120 lần gọi model mỗi lượt. Lần gọi công cụ tính chung với agent vào giới hạn của benchmark. Vòng lặp và mọi phần pipeline đã nhận giữ nguyên.

**Harness nền:** bản hiện tại của vòng lặp chính. Nếu bước chọn của I-103 (chỉ dùng lượt huấn luyện và kiểm tra) giao ra một khâu cuối thì cộng thêm khâu đó.

**Người thiết kế:** `gpt-6.2-sol`, mức `xhigh`; model làm bài và model mà chương trình gọi vẫn là `gpt-6-luna-low`. Đề bài nói chỗ tác động, cách điều tra, cách đo; không nêu cơ chế hay kết quả nào của chúng ta. Công cụ mới so với các phòng trước: liệt kê mọi lượt, đọc trọn một lượt, tìm trong các lượt.

**Phòng** (`scripts/i104_run.py`): 3 phiên độc lập × 4 lần thử. Mỗi lần thử là lượt chạy trọn:
- bài mà bản nền từng trượt: 2 lượt mỗi bài (1 lượt nếu chưa từng giải được);
- một số bài bản nền luôn đúng: 15 bài AppWorld, 7 task TB2, 1 lượt mỗi bài.

Điểm là trung bình trên mọi bài huấn luyện, mỗi nhóm giữ đúng tỉ trọng của nó.

| | Bài của phòng | Bài của bước chọn | Test |
|---|---|---|---|
| AppWorld | 90 bài train công khai (50 bài cũ + 40 bài chưa dùng) | 57 bài dev công khai, chưa phiên nào thấy | 99 bài × 5 lượt |
| TB2 | 37 task train có trên máy | chính 37 task đó, lượt chạy mới | 33 task × 8 lượt |

- **Dừng sớm:** cả ba phiên đã có 2 lần thử mà không bản nào hơn bản nền từ 3 điểm trở lên.
- **Chọn:** bản tốt nhất mỗi phiên (nếu hơn bản nền) và bản nền, chạy song song 3 lượt mỗi bài; bản cao nhất thắng, hoà thì giữ bản nền.
- **Test:** chỉ khi có bản thắng, một lần, so với lượt test đã lưu của bản nền; đảo dấu theo bài, một phía, ngưỡng 0,025.
- **Phải nói khi báo cáo:** chương trình có thêm tối đa 120 lần gọi model mỗi lượt; người thiết kế mạnh; trên AppWorld dùng thêm 67 bài công khai mà B1–B3 không dùng; TB2 chọn trên chính task đã luyện.
- **Dự đoán của tôi:** AppWorld test +1 đến +4 so với bản nền (30% đạt ngưỡng); TB2 +2 đến +6 (25%). Trên TB2, 13 trong 37 task huấn luyện chưa từng được giải trong 40–175 lượt của mọi harness, nên phần tăng được có thể nhỏ.
- **Ước tính hạn mức:** AppWorld khoảng 37 điểm, TB2 khoảng 40 điểm nếu đi hết; khoảng 6 và 10 điểm nếu dừng sớm.
- **Thứ tự:** AppWorld ngay sau I-103 AppWorld; TB2 ngay sau I-103 TB2. I-100 lùi xuống sau cả hai.
- **Sửa thứ tự (05:12 UTC 2026-12-27):** bước giữ trạng thái TB2 của I-103 xong (81 trên 165 lượt giữ được; dựng lại mọi lượt còn 2,3 giờ thay vì 7,3 giờ). Phòng TB2 của I-103 chạy ngay, song song với AppWorld, vì máy còn rảnh và hai phòng không dùng kết quả của nhau. Luật, cỡ mẫu và cách chọn không đổi. Giữa chừng AppWorld I-103: 19 trên 32 lần thử, cao nhất 90,1% (phiên 1 và phiên 4), trước khi có khâu cuối là 85,3%.

### I-85: bước chọn XONG (06:29 UTC 2026-12-27); đăng ký phép đo `blindwide` trước khi xem số xác nhận nào
Trên 45 câu huấn luyện chưa phiên nào thấy, 4 lượt mỗi câu (phiên 8: 1 lượt, bị dừng sớm theo luật):

| Bản | Trong vòng lặp hiện tại | Trong H0 | Chương trình đầu tiên của phiên, trong H0 |
|---|---|---|---|
| Phiên 9, lần thử 7 (**thắng**) | **79,4%** | 71,7% | 45,6% |
| Phiên 7, lần thử 4 | 77,8% | 75,6% | 68,9% |
| Phiên 8, lần thử 7 | 71,1% | 73,3% | 66,7% |
| Bản của bước ghép cũ | 51,1% | | |

- **Bản thắng so với bản ghép cũ:** +28,3 điểm (95% +16,7 đến +39,4), hơn ở 21 câu, kém ở 1 câu.
- **So với ba bản viết một lần không thấy dữ liệu** (69,6%): bản thắng +9,8 điểm (95% +0,9 đến +18,7). Theo cách đọc đã đăng ký (kém không quá 5 điểm thì phải viết là phòng không thêm được gì), điều kiện đó không xảy ra. Nhưng con số này là bản cao nhất trong 7 bản đo trên chính 45 câu đó, và bản viết một lần đo trong H0. Đặt cả hai trong H0: bản thắng chỉ +2,0 (95% −2,6 đến +7,0); trung bình bản cuối của ba phiên +3,9 (95% −0,7 đến +9,1). **Vậy chưa có bằng chứng chắc rằng các lần thử của phòng hơn việc viết một lần.**
- **So với chương trình đầu của chính phiên đó:** trung bình ba phiên +13,1 (95% +7,6 đến +19,3). Các lần thử có cải thiện chương trình, phần lớn ở phiên 9, vốn bắt đầu bằng một chương trình đơn giản.

**`blindwide`, ĐĂNG KÝ (06:31 UTC 2026-12-27; bước xác nhận mới có 14 lượt, chưa đọc kết quả nào):** ba bản viết một lần chạy trên đúng 250 câu xác nhận của I-85, mỗi bản một lượt mỗi câu, trong H0. So bản I-85 giao ra (2 lượt mỗi câu) với trung bình ba bản đó: đảo dấu theo câu, một phía, ngưỡng 0,025, đọc một lần khi đủ lượt. Đạt: toàn bộ pipeline (các lần thử, bước chọn, vòng lặp đã tìm trước đó) hơn hẳn việc nhờ model mạnh viết một lần. Không đạt: phải viết rõ là chưa chứng minh được. Kết quả không dùng để chọn hay sửa bản nào. Chạy sau `DONE confirm`. Khoảng 24 điểm hạn mức.
- **Dự đoán:** +4 đến +8 điểm; 65% đạt.
- **Bổ sung (06:36 UTC, vẫn trước khi xem số xác nhận nào; theo góp ý của Gemini vòng 73):** bản thắng đo trong vòng lặp hiện tại còn ba bản viết một lần đo trong H0, nên phép so trên gộp cả công của vòng lặp. Thêm một bản: chương trình thắng đặt trong đúng H0 đó, 250 câu × 1 lượt (khoảng 6 điểm). Phép so thứ hai: bản này với trung bình ba bản viết một lần, cùng ngưỡng, chỉ tính nếu phép so thứ nhất đạt. Dự đoán +1 đến +5 điểm; 35% đạt.

**Nhường hạn mức:** 06:29 UTC hai trong ba tài khoản lại hết hạn mức 5 giờ. Khi tổng phần còn lại của ba cửa sổ 5 giờ dưới 40% và một phòng của I-103 hay I-104 đang chạy, các phép đo BrowseComp-Plus (xác nhận I-85, `blindwide`, `versus`, I-102) tự dừng chờ. Chỉ đổi thứ tự.

### Gemini vòng 73 và phép đếm trên dữ liệu đã lưu: vì sao các lần thử không cộng dồn (06:33 UTC 2026-12-27)
**Câu hỏi:** trong một phiên, điểm không tăng dần theo số lần thử (I-103 AppWorld: bản tốt nhất ở lần 1, 3, 7 hoặc 8). Gemini xếp nguyên nhân: (1) mỗi lần viết lại quá rộng nên mất phần đã được, (2) nhiễu của một lần đo, (3) trần của chỗ mở, (4) agent không được cho thấy những lượt nó vừa làm hỏng, (5) kẹt ở khung đầu tiên.

**Đếm trên 27 lần thử đã lưu của I-103 AppWorld** (`scripts/i105_where.py`, không chạy lượt nào; số này không đưa cho agent nào):
- Hai chương trình liên tiếp chỉ giống nhau 12–48% số dòng. Phòng I-85 cũng vậy (9–27% ở ba phiên cuối). **Mỗi lần thử gần như là một chương trình mới.**
- Trong 40 lượt trượt, một lần thử cứu trung bình 6,2 lượt, tốt nhất 15; ít nhất một lần thử cứu được: 24. Hai bản trong năm bản tốt nhất gộp lại cứu 15–20. **Chưa chạm trần.**
- So với bản tốt nhất trước đó, một lần thử cứu thêm 0–9 lượt nhưng mất 1–13 lượt nó đã cứu. Số lượt vốn đúng bị làm hỏng ít (trung bình 0,8 trên 60).
- Vậy nguyên nhân (1) có bằng chứng rõ, (3) bị bác bỏ; (2) và (4) chưa tách được.

**Góp ý về cách so:** đặt bản viết một lần và bản thắng trong cùng một harness (đã thêm vào `blindwide` ở trên).

### I-104: SỬA ĐĂNG KÝ (06:36 UTC 2026-12-27, trước lượt chạy đầu tiên; chưa có lượt nào kể cả `base`)
Đổi cách tổ chức phòng, vì kết quả đếm ở trên. Chỗ mở, người thiết kế, bài, cách tính điểm, test và ngưỡng giữ nguyên.
1. **Rộng trước:** 4 phiên độc lập × 2 lần thử (thay cho 3 phiên × 4).
2. **Dừng sớm:** nếu không bản nào trong 8 bản hơn bản nền từ 3 điểm thì dừng, không sang bước chọn.
3. **Đo lại:** hai bản cao nhất được chạy thêm một bộ lượt mới, tính gộp với bộ cũ. Mục đích: không neo vào một bản cao nhờ may mắn.
4. **Sâu sau:** một phiên mới nhận ba bản tốt nhất (mã, điểm, mọi lượt chạy) và có 4 lần thử, nhưng chỉ được **thay từng đoạn** của một bản đã có, mỗi lần không quá 40% chương trình.
5. **Sau mỗi lần thử, mọi phiên thấy** bản mới đúng nhiều hơn ở bài nào và ít hơn ở bài nào so với bản tốt nhất trước đó. Phiên tự do cũng được sửa từng đoạn nếu muốn.
6. **Sang bước chọn:** bản sửa tốt nhất, bản cao nhất trong hai bản đo lại, và bản tốt nhất của một phiên khác (TB2: chỉ hai bản đầu, vì mỗi lượt gần 5 phút); chỉ những bản hơn bản nền.
Tổng số lần đo tương đương 14 lần thử, so với 12 trước đây. **Cách biết bước 4 có ích không** (mô tả, không quyết định gì): trên bài của bước chọn, bản sửa tốt nhất có hơn bản nó xuất phát không.

## QUYẾT ĐỊNH CỦA NGƯỜI DÙNG (07:25 UTC 2026-12-27): MỘT MODEL DUY NHẤT CHO MỌI VAI
Nguyên văn: «dùng cùng 1 backbone model trên thực nghiệm». Từ đây model làm bài, agent đọc lỗi, agent viết chương trình, agent chọn đều là `cx/gpt-6-luna-low`, đúng model của B1–B3. Không nâng mức suy luận của vai nào.

**Kết quả chính để so sánh (mọi phần do luna-low viết, xuất phát từ H0):** BrowseComp-Plus 56,0%, AppWorld 83,8%, Terminal-Bench 2 43,0%. Con số 75,3% (test) và 79,4% (45 câu chưa thấy) có người thiết kế mạnh, chỉ được nhắc như kết quả phụ, không bao giờ là kết quả của pipeline.

**Dừng lúc 07:26 UTC, không chạy tiếp:**

| Thí nghiệm | Dừng ở đâu |
|---|---|
| I-103 AppWorld (khâu cuối, người thiết kế mạnh) | 29 lần thử, cao nhất 90,1% trên bài của phòng, trước đó 85,3%; chưa chọn, chưa đo test |
| I-103 TB2 | 508 lượt, cao nhất 43,9%, trước đó 42,0%; chưa chọn, chưa đo test |
| I-85 xác nhận, `blindwide`, `versus`, B1 với người thiết kế mạnh | xác nhận có 16 lượt, không đọc; còn lại chưa chạy |
| I-100, I-102 | bỏ |

**Sửa một dòng của bảng `scripts/i84_scout.py`:** dòng "công cụ tìm, model nhỏ +7,6" so cả phiên 1 và 4 (chạy trong harness đã ghép) với nền H0, nên sai. Chỉ tính bốn phiên trong H0: không bản nào hơn H0 + công cụ chỉ mục (40,0%).

**Gemini vòng 74 (trước quyết định trên):** luật thăm dò 4 phiên × 2 lần thử × 40 lượt không phân biệt được +3 với 0 (sai số 7,9 điểm ở TB2, 4,7 ở AppWorld; lấy số cao hơn trong hai lần đã tự tạo +2,5 đến +4,2). Nên tách việc sinh chương trình và việc đo. Nguyên tắc: một chỗ mở có trần cao khi lượt trượt là do thiếu thông tin tại chỗ đó, và cách sửa không đòi model nhỏ tự nhận ra lỗi mà nó đang tin là đúng.

## I-105 NHIỀU BƯỚC NHỎ, MỘT MODEL CHO MỌI VAI
**Vì sao luna-low viết công cụ tìm kém (đếm từ dữ liệu huấn luyện đã lưu của I-85, 28 chương trình ở bốn phiên trong H0):**
- Chương trình dài 160–870 ký tự; mỗi lần tìm chỉ gọi model 0–1 lần (một phiên 2 lần) trong khi được phép 8.
- Mỗi lần thử viết lại gần hết, nên mất luôn công cụ chỉ mục đang tốt: trong harness đã ghép, nền 58,6% mà bản tốt nhất chỉ 37%.
- Agent hầu như không điều tra: 1 lần chạy mã phân tích trên 12 lần được phép, không xem lượt nào.
- Cũng model đó, ở phòng chỉ mục (I-89) có 12 lần thử rẻ mỗi phiên thì tìm ra công cụ tăng 16–18 điểm.
- Một lượt trong H0 chỉ tốn 21 nghìn token, nên có thể đo hàng trăm chương trình thay vì 7 mỗi phiên.
- Qua 49 chương trình đã đo trọn, tỉ lệ lượt đúng đi sát tỉ lệ lượt mà agent đọc được đáp án (tương quan 0,96 trong nhóm luna-low).

**Pipeline đổi gì** (`baselines/b4_evolve.py`):
1. **Mỗi lần gọi một việc ngắn, ngữ cảnh sạch.** Ba vai: nêu ý tưởng, viết chương trình, sửa chương trình. Trí nhớ nằm ở bộ tìm kiếm, không nằm trong một cuộc trò chuyện dài.
2. **Không làm mất phần đã có.** Phần chỉ mục do pipeline tìm ra ở I-89 được giữ cố định; mọi chương trình đều bắt nguồn từ nó.
3. **Giữ bản tốt nhất ở mỗi mức dùng quyền.** Pipeline đo số lần gọi model mỗi lần tìm lúc chạy, chia bốn mức (0; đến 2; đến 5; đến 8), xin ý tưởng đều cho từng mức còn trống. Pipeline không nói mức nào tốt hơn.
4. **Ý tưởng từ hai nguồn, luân phiên:** đọc lượt trượt, hoặc tìm và đọc bài báo (agent tìm tài liệu).
5. **Chạy thử trước khi đo:** 3 lượt truy vấn đã lưu; người viết thấy chương trình của mình đã hỏi gì, nhận gì, trả gì, rồi sửa, tối đa 4 lượt trả lời.
6. **Sửa từng đoạn:** ít nhất 60% bản cha phải còn; người sửa thấy 3 lượt trượt của bản cha, các thay đổi đã thử trên nó cùng số câu tốt lên và kém đi; một nửa số lần thấy thêm một chương trình khác giải được câu mà bản cha không giải.
7. **Đo theo chặng:** 25 câu, rồi đủ 50, rồi thêm lượt cho bản dẫn đầu. Điểm là chênh lệch với bản xuất phát trên cùng câu, kéo về điểm của bản cha khi còn ít lượt. Bản được chọn làm cha phải được đo lại trước.

**ĐĂNG KÝ (07:44 UTC 2026-12-27, trước lượt chạy đầu tiên; ba cửa sổ 5 giờ đang cạn, mở lại lúc 09:23 UTC):**
- **Tìm:** đúng 50 câu huấn luyện của B1–B3, trong H0 có khâu chốt cố định (bản luna-low của I-77). Bản xuất phát: công cụ chỉ mục của I-89, 4 lượt mỗi câu. 112 bước: 48 bước đầu là chương trình mới (3 mức × 16), 64 bước sau là sửa. 6 bước chạy cùng lúc. Cuối cùng 8 bản dẫn đầu được đo đủ 6 lượt mỗi câu.
- **Chọn:** 30 câu validation, chưa vai nào thấy. 4 bản đầu và bản xuất phát trong H0, 4 lượt mỗi câu; hai bản cao nhất vào harness đã ghép, cạnh harness đã ghép cũ, 4 lượt. Giao bản cao nhất trong tất cả; hoà thì giữ bản cũ.
- **Test:** 100 câu × 3 lượt, một lần, chỉ khi bản giao ra là bản mới. So với H0 (23,0) và bản ghép cũ (56,0): đảo dấu theo câu, một phía, 0,025, Holm cho hai phép so. Kết quả không quay lại bước nào.
- **Dự đoán của tôi:** bản tốt nhất trong H0 vượt 50% trên 50 câu huấn luyện: 55%; vượt 60%: 20%. Test hơn 56,0 ít nhất 5 điểm: 25%. (Gemini: 65–75%, 25–35%, 30–40%.)
- **Phải nói khi báo cáo:** đây là lần đo thứ nhiều trên cùng 100 câu test; bộ tìm kiếm dùng nhiều lượt chạy hơn B1–B3 (khoảng 5.000 lượt H0); quyền viết công cụ có gọi model là do tôi mở; B1–B3 chưa có quyền này. Cần B1 cùng quyền, cùng model, cùng ngân sách (nhiệm vụ riêng, chạy sau).
- **Ước tính:** 50–60 điểm hạn mức cho bước tìm, khoảng 25 cho bước chọn, 15 cho test; tổng còn khoảng 250 điểm đến 3/1.

**Gemini vòng 75, nhận và không nhận:**
- Nhận: khoá phần chỉ mục; chia chương trình theo mức dùng quyền đo lúc chạy; bỏ vai điều tra riêng, đẩy thẳng lượt trượt vào ngữ cảnh; bỏ bước đo 5–6 câu; hạn chế việc ghép hai chương trình (chỉ cho xem bản khác, không ép ghép); B1 phải có cùng ngân sách.
- Không nhận: dùng 135 câu để tìm. B1–B3 chỉ có 50 câu huấn luyện và 30 câu validation; giữ đúng số đó để bảng chính công bằng về dữ liệu.
- Điểm mới, theo Gemini: phần lớn là ghép các ý đã có (GEPA, AlphaEvolve, successive halving). Phần có thể đứng riêng là tiến hoá theo mức dùng quyền của giao diện cộng với lõi cố định, dành cho trường hợp người thiết kế chính là model nhỏ.

**B1 CÙNG QUYỀN, CÙNG MODEL, CÙNG SỐ LƯỢT CHẠY, ĐĂNG KÝ (07:46 UTC 2026-12-27, thay mọi bản đăng ký B1 trước đó có người thiết kế mạnh; chưa chạy lượt nào):** `scripts/b1k_run.sh`.
- B1 giữ nguyên thuật toán, xuất phát từ H0, được viết thêm công cụ tìm có gọi model và chỉ mục (đúng giao diện của I-85), mọi vai là luna-low. 75 vòng, khoảng 65 lượt mỗi vòng, tổng gần 5.000 lượt như bước tìm của I-105; ghi lại bản tốt nhất sau từng số vòng để có đường cong theo ngân sách (20 vòng là thiết lập gốc).
- Chạy sau bước chọn của I-105. Một lần lặp trước; thêm hai lần nếu hạn mức còn đủ. Lần nào đã chạy đều phải báo cáo.
- Test 100 câu × 3 lượt, một lần. So bản I-105 giao ra với trung bình các lần lặp: đảo dấu theo câu, một phía, 0,025.
- Nếu B1 bằng hoặc hơn: phải viết rằng phần tăng đến từ quyền mới, không phải từ cách tìm của pipeline.

---

# I-106 và I-107: cùng một cách tìm cho chỗ thứ hai, "chương trình đi kèm cả lượt" (08:05 UTC 2026-12-27)

**Ý chính:** động cơ của I-105 (`baselines/b4_evolve.py`) không gắn với công cụ tìm. Mỗi chỗ mở của harness chỉ cần nói: chương trình được viết ra sao, kiểm tra ra sao, thử ra sao, đo ra sao. Pipeline tìm lần lượt từng chỗ, chỗ sau bắt đầu từ phần chỗ trước đã giữ.

**Chỗ thứ hai:** chương trình đi kèm (`baselines/b4_beside.py`, dựng ở I-104, chưa chạy lần nào): được gọi trước lượt nghĩ đầu tiên, sau mỗi kết quả công cụ, và khi agent muốn nộp bài. Nó được gọi model và công cụ, dùng chung giới hạn số lần gọi công cụ với agent. Prompt không gợi ý cơ chế nào. Bốn mức dùng: 0; đến 3; đến 15; đến 120 lần gọi model mỗi lượt.

**Đã sửa trong pipeline:**
- Hai lần đo AppWorld cùng lúc trước đây có thể dùng chung thư mục tạm; nay không thể.
- Một chương trình đi kèm có vòng lặp không dừng, hoặc cứ gọi công cụ khi đã hết lượt, bị dừng ở sự kiện đó, không làm treo lượt chạy.
- Sau lượt đầu, câu mà cả bản xuất phát (4 lượt) và chương trình đều luôn đúng thì không chạy lại ở các lượt sau (bước chọn vẫn chạy mọi câu).

**Gemini vòng 76 (về AppWorld):**
- Nhận: AppWorld chỉ còn khoảng 16 điểm để tăng, mỗi lượt đắt gấp 5; xác suất thêm được 3 điểm chỉ 5–10%. Dùng hạn mức cho BrowseComp-Plus trước. Giữ cổng: động cơ phải tìm ra được gì đó ở I-105 rồi mới chạy AppWorld.
- Không nhận: mở rộng tập huấn luyện AppWorld ra ngoài 50 + 30 câu của B1–B3.
- Để ngỏ: tìm trong harness của vòng chính hay trong H0 cho AppWorld; quyết định sau I-105.

**I-106 (AppWorld): đã dựng và chạy khô (`scripts/i106_run.py`), CHƯA đăng ký, chưa chạy.**

**I-107 (BrowseComp-Plus), ĐĂNG KÝ trước lượt chạy đầu tiên:**
- **Khi nào chạy:** sau bước chọn của I-105, dù I-105 có ra bản mới hay không.
- **Bản xuất phát:** H0 + công cụ tìm tốt nhất của I-105 trên 30 câu validation (hoà hoặc không có bản mới thì là công cụ chỉ mục I-89) + khâu chốt bản luna-low của I-77. Chương trình xuất phát là chương trình rỗng.
- **Tìm:** đúng 50 câu huấn luyện của B1–B3; 80 bước: 32 chương trình mới (4 mức × 8, một nửa ý tưởng từ lượt trượt, một nửa từ bài báo), 48 lần sửa; đo 25 câu → 50 câu → thêm lượt; 6 bản dẫn đầu đo đến 5 lượt. Chạy thử của người viết: 2 lượt trọn vẹn trên câu mà bản xuất phát không phải lúc nào cũng đúng.
- **Chọn:** 30 câu validation × 4 lượt: 3 bản đầu và bản xuất phát; hai bản cao nhất vào harness mà I-105 giao, cạnh harness đó, 4 lượt. Giao bản cao nhất; hoà thì giữ harness của I-105.
- **Test:** 100 câu × 3 lượt, một lần, chỉ khi bản giao ra là bản mới. So với H0 và với harness của I-105: một phía, 0,025, Holm. Không quay lại bước nào.
- **Dự đoán của tôi:** ra bản mới ở bước chọn: 50%; test hơn harness của I-105 ít nhất 3 điểm: 25%.
- **Phải nói khi báo cáo:** lần đo thứ nhiều trên cùng 100 câu test; validation 30 câu được dùng ở cả I-105 lẫn I-107; quyền viết chương trình đi kèm do tôi mở, B1–B3 không có.
- **Ước tính:** 40–60 điểm hạn mức cho bước tìm, 20 cho chọn, 15 cho test. Thứ tự hàng đợi: I-105 → I-107 → B1 cùng quyền → AppWorld (nếu qua cổng).

---

# I-108: tìm bằng nhiều bước nhỏ cho Terminal-Bench 2, đăng ký trước lượt chạy đầu tiên (2026-12-27, 08:4x UTC)

**Vì sao bây giờ:** người dùng yêu cầu làm TB2 trước, nhanh nhất có thể, xong trước chiều 28/12 giờ Việt Nam. I-105, I-107 và B1 cùng quyền tạm dừng (chưa có lượt nào chạy). Mục tiêu: khoảng tăng H0 → bản pipeline giao ra lớn hơn hiện nay (test 35,2% → 43,0%).

**Tình trạng, chỉ từ bài huấn luyện:** qua các lượt cũ của pipeline, 37 bài có image trên máy chia ba nhóm: khoảng 14 bài gần như luôn đúng, 17 bài còn chỗ (lúc đúng lúc sai, hoặc chưa ai giải nhưng đã qua một phần kiểm tra), 6 bài chưa qua được kiểm tra nào. Trước đây mọi lần thử đều chạy cả 38 bài và chỉ nhận tín hiệu đúng/sai, nên hơn nửa số lượt không cho biết gì.

**Pipeline làm gì khác (`scripts/i108_run.py`); mọi vai là một model `luna-low`, bắt đầu từ H0:**
1. **Chỗ mở:** chương trình đi kèm cả lượt (`b4_beside.py`), cùng động cơ I-105 (`b4_evolve.py`). Prompt không gợi ý cơ chế nào.
2. **Chọn bài để tìm:** 12 bài còn chỗ + 4 bài luôn đúng làm hàng rào. 5 bài còn chỗ và 10 bài luôn đúng được giữ riêng: không người thiết kế nào thấy chúng, chỉ dùng ở bước chọn. 6 bài chưa lượt nào qua được kiểm tra nào thì bỏ hẳn (mất khoảng 5 phút mỗi lượt mà không cho biết gì). Việc chia nhóm tính tự động từ các lượt huấn luyện đã lưu.
3. **Điểm khi tìm:** 0,75 × đúng + 0,25 × phần kiểm tra qua thêm so với trạng thái chưa ai làm gì (chấm một lần, không gọi model). Bước chọn và test chỉ tính đúng/sai.
4. **Định vị lỗi tốt hơn:** ở bài huấn luyện, người thiết kế đọc được kiểm tra nào trượt và thông báo ngắn của nó; một lượt sai được đặt cạnh một lượt đúng của cùng chương trình trên cùng bài, nếu có.
5. **Chặn học thuộc:** chương trình và ý tưởng bị từ chối nếu chứa tên kiểm tra, hoặc tên file/đường dẫn mà chỉ một hai bài nhắc tới, cộng với bộ lọc cũ.
6. **Đo:** mỗi chương trình chạy trọn 16 bài một lượt; thêm lượt nếu không kém bản tốt nhất cùng mức quá 5 điểm (dừng ngay nếu kém quá 12 điểm). 6 bản đầu đo đến 6 lượt.

**Quy tắc:**
- **Tìm:** dừng theo giờ (không mở bước mới sau 20:30 UTC 27/12), tối đa 120 bước, 32 bước đầu là chương trình mới.
- **Chọn:** 3 bản đầu trong H0, 2 trong số đó đặt vào harness hiện tại, cùng H0 và harness hiện tại; 15 bài huấn luyện chưa ai thấy + 10 bài validation, 4 lượt mới mỗi bài. Giao bản có tỉ lệ đúng cao nhất; hoà thì giữ harness hiện tại.
- **Test:** 33 bài × 8 lượt, một lần, chỉ khi bản giao ra là bản mới. So với 8 lượt đã lưu của harness hiện tại (43–44%), đảo dấu theo bài, một phía, 0,025. Ghi kèm khoảng tăng so với H0 (35,2%). Không quay lại bước nào, kết quả thế nào cũng báo cáo.
- Nếu trễ giờ, chỉ được giảm số lượt test từ 8 xuống 5 trước khi lượt test đầu tiên chạy.

**Phải nói khi báo cáo:**
- B1–B3 không có: thông báo kiểm tra trượt của bài huấn luyện, điểm từng phần, quyền viết chương trình đi kèm, và chừng này lượt chạy.
- Một bài huấn luyện (thứ 38) không dùng vì image không có trên máy.
- Cùng 33 bài test đã được đo cho nhiều phiên bản trước.

**Gemini vòng 77 (xác suất đạt từ 46% trên test: 30–40%; từ 50%: 5–10%):**
- Nhận: tách bài mà người thiết kế không thấy cho bước chọn; trọng số từng phần thấp, trừ phần có sẵn lúc đầu; tìm trong H0 (nhanh gấp 1,8 lần, tỉ lệ đúng trên bài huấn luyện như nhau); bỏ vòng nửa số bài vì một lượt trên 8 bài quá nhiễu; lọc tên riêng trong thông báo kiểm tra.
- Không nhận: giảm còn 34 chương trình. Thay bằng dừng theo giờ, vì số lượt máy chạy được chưa biết.

**Dự đoán của tôi:** bước chọn giao bản mới: 55%; test từ 46%: 35%; đạt ngưỡng 0,025: 15%.

**I-108, sửa phép đo (09:50 UTC 27/12), ngay sau 64 lượt đầu của H0, trước khi có chương trình nào:** bộ chấm của một bài huấn luyện tải thư viện khoảng 5 GB; đĩa đầy, bộ gác đĩa xoá container giữa lúc chấm, và cả 4 lượt của bài đó bị ghi là "sai". Đã sửa: lần chấm bị máy cắt ngang là lỗi, phải chạy lại, không phải lượt sai; bài có bộ chấm nặng được chấm từng bài một và chờ đủ đĩa trống. 4 dòng hỏng bỏ ra (`p0.not_graded.txt`), chạy lại. Đã kiểm tra các lượt test cũ của TB2 (chỉ đếm tình trạng chấm, không xem đúng sai): 5 trong khoảng 1.700 lượt không có kết luận, không bài nào quá 2 lượt, nên các con số test đã báo cáo không bị ảnh hưởng đáng kể.

**I-108, sửa trong lúc tìm (10:3x UTC 27/12), chưa chương trình nào đo xong một lượt:**
- Một chương trình gửi tin nhắn sai dạng cho model làm cổng trả lỗi 500; trước đây bị coi là cổng hỏng nên lượt chạy cứ lặp lại. Nay đó là lỗi của chương trình và người viết được báo.
- Câu trả lời bị từ chối vì luật (câu quá dài, tên riêng) không còn tính vào số lần chạy thử của người viết: bước đầu tiên đã mất trắng vì thế.
- Chạy song song nhiều hơn: 13 bước, 18 container cùng lúc (trước là 8 và 12), vì CPU rảnh một nửa và hạn mức gần như không tốn. Bước test vẫn theo số lượt đã đăng ký.
- (11:29 UTC) Thêm luật cho mọi chương trình: chữ trông như mã (có gạch dưới, dấu chấm, số) mà các lượt H0 chỉ gặp ở một hai bài huấn luyện thì không được nằm trong lời nhắc. Lý do: một chương trình (p8) đã chép tên kiểu dữ liệu của đúng một bài vào lời nhắc, trái quy tắc "khái quát hoá". p8 bị bỏ theo luật này, bước của nó làm lại; luật không dùng tới điểm. Lúc đó mới 4 chương trình có lượt đo.
- (13:09 UTC) Chia lại lượt chạy, vì sau 95 phút chỉ có 3 bước xong: trung bình mỗi lượt chờ chỗ 10–20 phút, chạy thật 3–10 phút. Sửa trong pipeline, không nhìn vào chương trình nào:
  - bài mà mọi lượt của ít nhất 5 chương trình (ít nhất 10 lượt) đều cùng kết quả (toàn đúng hoặc toàn sai) thì chỉ chạy cho chương trình đang gần bản tốt nhất; với chương trình khác, bài đó tính là "không chênh";
  - lượt chạy thử của người viết được xếp trước các lượt đo;
  - sau 16 bước đầu viết mới (4 mức × 4), cứ 4 bước thì 3 bước sửa một chương trình đã đo, 1 bước viết mới từ bài báo (trước là 32 bước đầu viết mới). Với tốc độ này, giữ 32 thì sẽ không kịp có bước sửa nào;
  - được chạy tiếp phần bài "đã ngã ngũ" và thêm lượt nếu không kém bản tốt nhất cùng mức quá 5 điểm (trước là 12 điểm cho phần đầu).
- (13:53 UTC) Bỏ khỏi bước tìm và bước chọn những bài mà bộ chấm cài thư viện học máy (5–7 GB trong container): 2 trong 16 bài tìm, 2 trong 25 bài chọn. Lý do là đĩa của máy: các lượt chấm này phải đi từng cái, chờ tới 20 phút, giữ chỗ của lượt khác và hay bị ngắt vì đầy đĩa. Còn 14 bài tìm, 23 bài chọn (14 bài huấn luyện chưa ai xem + 9 bài validation). Bước test vẫn đủ 33 bài. Điểm H0 trên 14 bài tìm: 41,7. Quyết định này lấy theo yêu cầu đĩa của bộ chấm, không theo kết quả của chương trình nào; nó có làm mất 1 lượt đúng của p13 và 1 lượt đúng của H0 trên hai bài đó.
- Lỗi cú pháp của chương trình nay được báo kèm dòng sai (bước 16 hỏng cả 4 lần vì chuỗi chữ bị ngắt dòng). Số container cùng lúc: 20.
- (14:48 UTC) Đo lại hạn mức: Terminal-Bench 2 dùng khoảng 9 điểm tuần mỗi giờ, không phải 1 như ước lượng ban đầu; cửa sổ 5 giờ của ba tài khoản cho tối đa khoảng 9–10 điểm mỗi giờ. Vì vậy:
  - 26 container cùng lúc (số này nay đọc từ một file, đổi được mà không phải chạy lại);
  - bước chọn, đăng ký lại trước khi có lượt chọn nào: 7 bản chạy 2 lượt trên cả 23 bài, rồi chỉ harness hiện tại và 3 bản khác tốt nhất chạy thêm 2 lượt; bản thắng lấy trong 4 bản đủ 4 lượt, bằng nhau thì giữ harness hiện tại. Bớt được khoảng 140 lượt chạy.
- (15:42 UTC) Hai lỗi của pipeline làm mất 4 bước (16, 17, 22, 28), các bước này được làm lại:
  - mã có chuỗi ba dấu nháy ngược bị cắt cụt khi đọc câu trả lời, nên chương trình đúng bị báo "sai cú pháp" (bước 28 thấy rõ cả 4 lần; bước 16 nhiều khả năng cũng vậy, vì cùng kiểu lỗi nhưng khi đó chưa ghi dòng sai);
  - khi người sửa viết lại gần hết chương trình (giữ dưới 60%), nó bám vào bản viết lại đó cả 4 lần; nay được hỏi lại từ đầu. Hỏi thử 12 lần trên 4 chương trình: 11 lần giữ đủ.
- (17:11 UTC) Dừng mở bước mới sớm hơn giờ đã đăng ký (20:30), trước khi có lượt chọn nào. Lý do là hạn mức: từ 15:39 đến 17:05 bước tìm dùng 26 điểm tuần (khoảng 17 điểm mỗi giờ), hai trong ba tài khoản hết cửa sổ 5 giờ tới 19:23 và 20:25; ba tài khoản cộng lại chỉ có khoảng 47 điểm mỗi 5 giờ, trong khi bước chọn cần khoảng 60 điểm và bước test 30–70 điểm. Nếu tìm tới 20:30 thì test xong sau 15:00 giờ VN. Lúc dừng: 35 bước đã mở, 30 chương trình đã đo; cả 8 bản sửa đo được đều dưới bản gốc của nó ở lượt đầu, nên thêm bước sửa cũng ít hứa hẹn. Chương trình đã viết xong mà chưa đo vẫn được đo.
  - Lượt thêm cho 6 bản dẫn đầu, và hai lượt của cùng một bước chọn, nay chạy cùng lúc (trước là lần lượt). Số lượt và quy tắc chọn không đổi.
  - Ghi nhận: 17:1x UTC một lệnh kiểm tra dung lượng của tôi in ra tên ảnh của 9 bài kiểm định (chỉ tên). Không dùng vào việc gì, không đưa vào lời nhắc nào.
- (19:30 UTC) Hai thay đổi trước khi có lượt chọn nào, đều vì hạn mức:
  - Bộ nhớ đệm lời nhắc của nhà cung cấp: cổng gọi GPT gửi chung một mã hội thoại cho mọi hội thoại của một tài khoản, nên các hội thoại song song đẩy nhau ra khỏi bộ đệm. Đo bằng 20 hội thoại giả chạy song song: phần đầu vào lấy lại từ bộ đệm là 71%, có mã riêng cho từng hội thoại là 81%; thời gian trả lời trung bình 2,25 → 1,83 giây. Từ nay `llm.py` gửi mã riêng. Nội dung lời nhắc và model không đổi; các lượt test cũ của harness hiện tại đã chạy trước thay đổi này (chênh khoảng 0,4 giây mỗi lần gọi, phải nêu khi so sánh vì vài bài có giới hạn giờ).
  - Bước chọn: sau 2 lượt đầu, giữ harness hiện tại và 2 bản tốt nhất chạy tiếp (trước là 3). Bớt 46 lượt của các bản tốn nhất.
- (19:30–19:50 UTC) Bản dẫn đầu mới p19 (sửa từ p10, 55,3 điểm, 7 lượt) nhắc tên một công nghệ chỉ có trong một bài huấn luyện; luật cũ chỉ bắt chữ trông như mã nên lọt. Sửa trong pipeline, áp cho mọi chương trình:
  - luật thêm: từ viết hoa kiểu tên riêng/viết tắt mà lời đề và lượt chạy H0 chỉ gặp ở một hai bài huấn luyện, và không phải từ thường trong các bài báo pipeline đã đọc (chữ thường ở ít nhất 2 bài), thì không được nằm trong lời nhắc. Hai chương trình vi phạm: p12 (bỏ), p19;
  - vai mới "mender" (cùng luna-low): một bản trong nhóm dẫn đầu mà vi phạm luật thì được viết lại đúng đoạn vi phạm (giữ ít nhất 90%), chạy thử, rồi đo lại từ đầu như chương trình mới. p19 thành p19m: hai đoạn lời nhắc được viết lại không còn tên riêng, phần còn lại giữ nguyên. Điểm cũ của p19 không được tính cho p19m.
- (20:40 UTC) Cuối bước tìm chỉ còn vài lượt nối tiếp nhau, 20 chỗ chạy bỏ trống. Phần của bước chọn không phụ thuộc kết quả tìm (H0 lượt 1–2, harness hiện tại lượt 1–4 trên 14 bài huấn luyện chưa thấy) được chạy trước ngay lúc này, ghi vào cùng file; bước chọn dùng lại các lượt đó. Số lượt và quy tắc chọn không đổi. Hạn mức sau khi có mã hội thoại riêng: 1 giờ 10 phút dùng khoảng 8 điểm tuần (trước đó 17 điểm mỗi giờ).
- (21:30 UTC) Vài bài huấn luyện mới của bước chọn dùng tới 3 GB đĩa mỗi container; bộ gác đĩa đã ngắt 2 lượt (được chạy lại). Từ bước chọn, container mới chỉ mở khi đĩa còn từ 3,5 GB trống. Không đổi gì ở lượt chạy.

**I-108, bước tìm xong (22:07 UTC 27/12):** 32 chương trình, 833 lượt. Trên 14 bài tìm (H0: 34% đúng, 41,7 điểm): p10 46% đúng, 52,9 điểm (ước lượng 50,1); p28 (sửa từ p1) 44%, 50,6 (49,7); p7 44%, 50 (48,1); p4 43% (47,5); p1 42% (46,8); p3 42% (46,5). Vào bước chọn: p10, p28, p7; p10 và p28 còn được ghép vào harness hiện tại.
- Đăng ký thêm trước khi các bản mới có lượt chọn nào (22:10 UTC):
  - bỏ khỏi bước chọn, cho mọi bản, bài có ít nhất 5 lượt bị ngắt vì đầy đĩa và số lượt bị ngắt nhiều hơn số lượt xong: 1 bài (14 lượt bị ngắt, 2 lượt xong; container phình tới gần 4 GB). Còn 22 bài: 13 bài huấn luyện chưa thấy, 9 bài kiểm định;
  - số lượt test do đồng hồ quyết định, không do kết quả: ít nhất 3, nhiều nhất 8, không mở lượt mới sau 06:00 UTC 28/12 (13:00 giờ VN).
- Đính chính về mã hội thoại riêng: tính lại từ 19:23 tới 22:08, số token gửi đi trên mỗi điểm hạn mức không tăng (tài khoản 1: 1,6 triệu mỗi 1% phiên, trước đó 1,9; tài khoản 2: 0,7, trước đó 0,9). Mức dùng chậm lại lúc đầu là do ít lượt chạy hơn và do tài khoản 1 có hạn mức gấp đôi hai tài khoản kia. Thay đổi này chỉ còn lợi ở thời gian trả lời.
- Sửa đăng ký lượt test (23:15 UTC 27/12, trước lượt test đầu tiên và khi bước chọn chưa xong; chưa xem điểm nào của bước chọn): giờ ngừng mở lượt mới dời từ 06:00 sang 12:00 UTC 28/12, vẫn ít nhất 3, nhiều nhất 8 lượt. Lý do: từ 22:20 tới 00:23 chỉ một tài khoản còn hạn mức, bước chọn sẽ xong khoảng 03:30–05:00 UTC; dừng lúc 06:00 thì chỉ có 3 lượt, sai số khoảng ±4,7 điểm. Con số có được vào buổi chiều giờ VN (từ 3 lượt trọn trở lên) được báo là số tạm; so sánh đã đăng ký chỉ làm một lần, trên mọi lượt xong. Số tạm không làm thay đổi gì: không dừng sớm, không chạy thêm.

**I-108, đổi cách đo test cho công bằng (đăng ký 01:50 UTC 28/12; bước chọn chưa xong, chưa có lượt test nào của bản mới, chưa xem điểm nào của bước chọn).** Người dùng yêu cầu: cố định cấu hình chung.
- **Điểm không công bằng đã thấy:** H0 35,2% là trung bình 5 lượt test ngày 6–9/12. Cùng H0, cùng model, 4 lượt ngày 18/12 được 39,4 / 48,5 / 36,4 / 45,5%, trung bình 42,4%. Harness hiện tại: 43,0% (5 lượt đầu), 8 lượt được dùng làm mốc là 44,3%; riêng 4 lượt ngày 18/12 là 44,7%. Tức là đo cùng ngày 18/12, harness hiện tại chỉ hơn H0 khoảng 2 điểm, không phải 8. Gộp mọi lượt trọn: H0 38,4% (9 lượt), harness hiện tại 44,3% (8 lượt), hơn khoảng 6 điểm. Chưa biết lý do: có thể nhà cung cấp đổi, máy bận khác nhau, hoặc chỉ là nhiễu.
- **Bước test mới (`scripts/fair_test.py`):** năm bên chạy xen kẽ trong cùng khoảng giờ: H0, B1, B3, harness hiện tại, bản mới. B2 trên TB2 kết thúc ở đúng H0 (các file giống hệt, không có bộ chọn theo bài), nên số của B2 là số của H0. Mỗi lượt đổi bên đứng đầu hàng. Một lượt chỉ được tính khi cả năm bên xong đủ 33 bài. Lượt test cũ không dùng để so nữa, chỉ nêu kèm.
- **Khoá cấu hình (`results/i108/fair/settings.json`):** model, địa chỉ cổng, nhiệt độ và số token trả lời mặc định, thời gian chờ, số lần gọi lại, trần 100 bước, giới hạn giờ của lệnh, số lời gọi model mỗi lượt, số container, danh sách bài, mã của các file chạy chung, và mã của từng harness. Kiểm tra trước mỗi lần chạy; khác một mục là dừng, không chạy tiếp. Mỗi dòng kết quả ghi mã cấu hình.
- **So sánh:** như đã đăng ký, bản mới với harness hiện tại, đảo dấu theo bài, một phía, 0,025, nhưng cả hai bên đều là lượt mới. Báo thêm bản mới với H0, B1, B3 cùng cách tính. Số lượt vẫn do đồng hồ: ít nhất 3, nhiều nhất 8, không mở lượt mới sau 12:00 UTC.
- **Nếu không bản mới nào thắng ở bước chọn:** vẫn đo bốn bên còn lại theo cách này, để có bảng công bằng.
- **Vẫn không bằng nhau, phải nói khi báo cáo:** quyền sửa và ngân sách tìm của các pipeline (B1–B3 không có thông báo kiểm tra trượt, điểm từng phần, chương trình đi kèm, và số lượt chạy như I-108). Khoá cấu hình chỉ làm cho phép đo công bằng, không làm cho ngân sách tìm bằng nhau.
- **Hai bộ bài kia:** các số so sánh của BrowseComp-Plus và AppWorld cũng gồm những lượt đo khác ngày; sẽ đo lại bằng cùng bước này sau TB2.

**I-108, bước test theo yêu cầu mới của người dùng (02:00 UTC 28/12; bước chọn chưa xong, chưa có lượt test nào):** "vì ít thời gian nên tạm dùng số 43% luôn, và đo các ý tưởng mới đi". Thay cho cách đo năm bên ghi ở trên:
- Chỉ chạy bản mới trên 33 bài test, vẫn dưới khoá cấu hình (`results/i108/fair/settings.json`). Không đo lại H0, B1, B3 và harness hiện tại lúc này.
- So sánh đã đăng ký: với 8 lượt đã lưu của harness hiện tại (44,3%; 43,0% là trung bình 5 lượt trong bảng), đảo dấu theo bài, một phía, 0,025. Nêu kèm khoảng tăng so với H0: 5 lượt trong bảng (35,2%) và mọi lượt đã lưu (38,4%).
- **Kết quả là số tạm:** lượt mới và lượt cũ đo khác ngày, mà H0 đã cho thấy hai đợt đo chênh khoảng 7 điểm. Kết luận chắc cần đo năm bên cùng lúc (`fair_test.py` đã sẵn), làm khi có thời gian.
- Số container khi test là 12, không phải 26 như lúc tìm và chọn: các lượt đã lưu chạy 2–3 container cùng lúc, và máy bận làm hết giờ của bài. 12 vẫn nhiều hơn lúc trước, nên phần lệch còn lại (nếu có) là bất lợi cho bản mới.
- Nếu bước chọn giữ harness hiện tại: đo bản mới tốt nhất của bước chọn (trong các bản có đủ lượt), và báo rõ là pipeline không giao bản đó.
- Thêm một tài khoản GPT lúc 01:54 UTC; không đổi mục nào của cấu hình.

**I-108, lỗi phép đo tìm thấy và sửa khi bước chọn đang chạy (02:23 UTC 28/12, chưa xem điểm của bản nào):** lượt bị ngắt vì đầy đĩa trong lúc chấm được ghi là lỗi, nhưng bộ lọc `LOST` không nhận ra câu báo lỗi này nên vẫn tính là lượt sai.
- **Bước chọn:** 4 lượt như vậy, 2 của H0 và 2 của harness hiện tại, không lượt nào của bản mới. Tức là bản mới được lợi khoảng 2 điểm. Đã đưa 4 dòng ra (`choice.not_graded.txt`), sửa bộ lọc, chạy lại 4 lượt trước khi tính kết quả.
- **Bước tìm:** 6 lượt ở 5 chương trình (p7 hai lượt; p1, p6, p19m, p34 mỗi bản một). Mỗi lượt kéo điểm của chương trình đó xuống khoảng 1 điểm. Ba bản vào bước chọn không đổi (p7 vốn đã vào, p1 vẫn dưới p7). Không chạy lại bước tìm.
- **Bước test:** `fair_test.py` chạy lại mọi lượt có lỗi, nên không bị ảnh hưởng.
- **Nhanh hơn:** nửa sau của bước chọn trên bài huấn luyện chạy song song (`second`), vì bước chọn đi lần lượt từng nhóm bài và để máy trống. Cùng bản, cùng quy tắc, cùng số lượt.
- **Dòng của bài đã bỏ:** 2 lượt xong của H0 trên bài bị bỏ vì đầy đĩa vẫn nằm trong file kết quả và sẽ bị tính vào điểm riêng của H0. Đã đưa ra (`choice.left_out_task.txt`); mọi bản giờ có đúng 22 bài.

**I-108, bước chọn xong (≈03:15 UTC 28/12; ghi lúc 03:20, khi mới 4 bài test chạy xong, chưa trọn lượt nào và chưa xem điểm):** 22 bài (13 bài huấn luyện chưa dùng khi tìm, 9 bài validation). Bản thắng: **p7** (chương trình đi kèm đặt trên H0).

| Bản | Điểm chọn | Bài huấn luyện chưa thấy | Validation | Số lượt |
|---|---|---|---|---|
| p7 | 71,6% | 71,2% | 72,2% | 4 |
| p10 + harness hiện tại | 69,3% | 71,2% | 66,7% | 4 |
| harness hiện tại | 61,4% | 65,4% | 55,6% | 4 |
| p10 | 68,2% | 69,2% | 66,7% | 2 |
| p28 + harness hiện tại | 63,6% | 65,4% | 61,1% | 2 |
| p28 | 59,1% | 69,2% | 44,4% | 2 |
| H0 | 54,5% | 65,4% | 38,9% | 2 |

- Điểm của bản thắng bị thổi lên vì nó là bản cao nhất trong 7 bản; mức hơn thật trên test nhiều khả năng nhỏ hơn 10 điểm.
- 22 bài là ít: 4 lượt × 22 bài, 1 bài đổi kết quả ở mọi lượt là 4,5 điểm.
- Test của p7 đang chạy trên 33 bài chính thức, so với 8 lượt đã lưu của harness hiện tại (44,3%; bảng chính 43,0%).

**I-108, số tạm (05:41 UTC 28/12, mới 2 lượt trọn; người dùng hỏi nên xem sớm hơn mốc 3 lượt đã định):** p7 đạt 50,0% trên 33 bài test (14/33 và 19/33).
- So với harness hiện tại (8 lượt đã lưu, 44,3%): +5,7 điểm, khoảng 95% từ −6,1 đến +17,4, hơn ở 12 bài, kém ở 7 bài, p một phía 0,198. Chưa đạt ngưỡng 0,025.
- So với H0: +14,8 điểm với 5 lượt trong bảng (35,2%), +11,6 điểm với mọi lượt đã lưu (38,4%).
- Việc xem sớm không đổi gì trong phép đo: vẫn chạy bản p7, tối đa 8 lượt, không mở lượt mới sau 12:00 UTC, so sánh đã đăng ký tính lại một lần trên mọi lượt trọn. Kết quả không quay lại bước nào của pipeline.

**I-108, đính chính số của bước chọn (07:0x UTC 28/12):** p7 được 72,7% (64/88), không phải 71,6%. Một lượt của p7 bị ngắt vì đầy đĩa lúc chấm, bị tính là sai khi bước chọn ra kết quả (03:12), và đã được chạy lại lúc 03:18 (đúng). Bản thắng không đổi.

**Đếm trên 88 lượt của p7 ở bước chọn (bài huấn luyện chưa thấy + validation, không có bài test):** khâu soát cuối gửi tác tử quay lại làm tiếp ở 79/88 lượt, trung bình 5,7 lần mỗi lượt; số lần gọi công cụ mỗi lượt 10,9 (H0) → 36,8 (p7). Chưa có phép đo nào tách ba khâu của p7 (danh sách việc lúc đầu, góp ý sau hai kết quả đầu, soát lúc nộp), nên chưa biết khâu nào tạo ra mức tăng.

# I-109: làm nốt bước ghép và bước tỉa cho Terminal-Bench 2, đăng ký trước lượt chạy đầu tiên (2026-12-28, 07:0x UTC)

**Vì sao:** I-108 mới ghép p10 và p28 vào harness hiện tại (hơn khi đứng riêng 1,1 và 4,5 điểm), chưa ghép bản thắng p7. Bước tỉa của pipeline cũng chưa chạy cho chương trình đi kèm.
- **Năm bản:** p7; p7 đặt vào harness hiện tại; p7 tắt từng khâu (lúc đầu, sau kết quả công cụ, lúc nộp). Tắt khâu là thao tác máy móc của pipeline: chương trình không được gọi ở loại sự kiện đó. Không sửa câu chữ nào.
- **Đo:** 22 bài của bước chọn, 3 lượt mới mỗi bản, chạy xen kẽ. Lượt cũ của p7 không dùng, vì p7 được chọn nhờ chính các lượt đó.
- **Chọn:** tỉ lệ đúng cao nhất; bằng nhau thì giữ bản ít khâu hơn, rồi tới p7.
- **Khi nào:** sau khi test của I-108 chạy xong, để không tranh máy với lượt test. Kết quả test của I-108 không đổi thiết kế này.
- **Test:** chỉ khi bản giao ra khác p7 và người dùng đồng ý đo thêm một phiên bản nữa trên cùng 33 bài.
- **Phải nói khi báo cáo:** 22 bài này đã dùng để chọn p7; 66 lượt mỗi bản chỉ thấy được chênh lệch lớn (khoảng 10 điểm).
- **Đã dựng (07:1x UTC 28/12):** `scripts/i109_run.py`, xếp hàng chờ dòng "DONE test" của I-108. Thứ tự khi bằng điểm: tắt khâu đầu, tắt khâu sau kết quả, tắt khâu nộp, nguyên bản, nguyên bản + harness hiện tại.

**Nhắc lại về quyền của baseline (07:1x UTC 28/12), sửa câu trong đăng ký I-108 và trong câu trả lời cho người dùng cùng ngày:** "B1–B3 không có quyền viết khâu chốt / chương trình đi kèm" là sai với B1 và B2 (xem "Đính chính về quyền của baseline" ở trên): hai phương pháp này được viết lại ô `agent_loop` tuỳ ý, nên cả hai thứ đó nằm trong phạm vi của chúng. Quyền mà baseline thật sự không có là sửa công cụ tìm kiếm và chỉ mục của BrowseComp-Plus. Vì vậy phép so cùng quyền trên BrowseComp-Plus là bản không có công cụ mới: vòng lặp viết lại + khâu chốt, 37,7% (H0 cùng đợt 23,0%; bảng chính B1 22,0 / B2 23,3 / B3 18,3). Với I-108, khác biệt còn lại là thông báo kiểm tra trượt của bài huấn luyện, điểm từng phần và số lượt chạy.

## Vòng 78 với Gemini (07:42 UTC 28/12): phản biện bản thiết kế 7 bước, chưa viết code
Chỉ gửi ý tưởng và số tổng hợp trên bài train.
- **Nhận, chờ người dùng đồng ý (bước 2a):** mỗi thành phần được thử đủ rộng trước khi bị loại. Nếu một phiên có 50% khả năng vô ích thì 2 phiên bỏ lỡ thành phần tốt 25% số lần, 4 phiên chỉ còn 6,25%. Đo lại hai bản đầu của mỗi thành phần bằng lượt mới rồi mới chia lượt thử, để không chọn nhầm bản may mắn. Khoảng 45% lượt cho thử rộng, 55% dồn vào thành phần dẫn đầu.
- **Nhận:** tín hiệu trước khi bài đầu tiên được giải: (a) phần kiểm tra qua thêm so với trạng thái ban đầu, trừ điểm nếu làm hỏng kiểm tra vốn đã qua; (b) chạy 8 lượt trên bài chưa từng giải, xem có lượt nào giải được không (tỉ lệ thật 15% thì 8 lượt thấy ít nhất một lần đúng với xác suất 73%).
- **Nhận:** điểm yếu lớn nhất là nhận bản sửa trên chính các bài dùng để chẩn đoán và viết nó. Cần một nhóm bài train giữ kín, chỉ dùng ở bước 5.
- **Không nhận:** bỏ 2b, 3a, 4a. Lý do trái với số đã đo: trên AppWorld, hai bản sửa đi qua đúng các bước này đưa test từ 77,6 lên 83,8. Người dùng cũng đã chọn giữ 2b.
- **Chưa quyết:** bỏ bước tỉa. Trước đây tỉa bỏ 0/11 phần trên AppWorld và TB2, nhưng từng bỏ 2 phần trên BrowseComp-Plus; I-109 sẽ cho thêm số liệu.

## I-108, KẾT QUẢ TEST (09:16 UTC 28/12): KHÔNG hơn harness hiện tại
33 bài test × 8 lượt của p7 (264 lượt, 116 lượt giải trọn), tính một lần theo phép so đã đăng ký:

| So với | Trước | p7 | Chênh (95%) | Bài hơn / kém | p một phía |
|---|---|---|---|---|---|
| harness hiện tại, 8 lượt đã lưu (đăng ký, ngưỡng 0,025) | 44,3% | 43,9% | −0,4 (−10,2 đến +10,6) | 9 / 7 | 0,549 |
| H0, 5 lượt của bảng | 35,2% | 43,9% | +8,8 (+0,5 đến +17,8) | 15 / 6 | 0,029 |
| H0, mọi lượt đã lưu | 38,4% | 43,9% | +5,6 (−3,6 đến +14,9) | 15 / 7 | 0,119 |

- Từng lượt: 42,4 / 57,6 / 39,4 / 42,4 / 51,5 / 36,4 / 45,5 / 36,4%. Số tạm 50,0% báo lúc 05:41 là trung bình hai lượt đầu, trong đó có lượt cao nhất; nó không đứng vững.
- Bước chọn cho p7 hơn harness hiện tại 11,3 điểm trên 22 bài huấn luyện và validation (72,7 so với 61,4); trên test không còn.
- Ba lượt chạy lại là lượt lỗi máy, không phải lượt sai.
- **Phải nói khi báo cáo:** lượt đối chứng chạy ở ngày khác, 2–3 container một lúc; p7 chạy 12 container một lúc. 51/264 lượt của p7 chạm giới hạn thời gian của bài, harness hiện tại 15/264; không tách được phần do p7 gọi công cụ nhiều hơn và phần do máy bận hơn. B1–B3 không có thông báo kiểm tra không qua, điểm từng phần và chừng này lượt chạy. Cùng 33 bài test đã đo nhiều phiên bản trước.
- Số này không quay lại bước nào của pipeline. Đề nghị đo lại các bản đầu bằng lượt mới và giữ kín một nhóm bài train (vòng 78 với Gemini) có trước khi biết kết quả này.
- I-109 chạy tiếp như đã đăng ký; bản của nó chỉ được đo test nếu người dùng đồng ý.


**Sửa quy tắc giữa chừng (2026-12-28, 11:2x UTC; lúc này có 312/330 lượt, chưa ai xem tỉ lệ của bản nào).** Quy tắc cũ: lượt hỏng do cổng gọi
mô hình hoặc do máy thì chạy lại. Mã nhận diện (`spoiled` trong `scripts/i100_run.py`) bỏ sót lỗi `ChunkedEncodingError` (cổng ngắt kết nối khi
đang trả lời; trong mã chỉ `llm.py` gọi mạng nên lỗi này luôn là của cổng). Có 2 lượt như vậy, thuộc bản "whole" và "whole main", đang bị tính là không
thành công. Đã thêm lỗi này vào `spoiled`; hai lượt đó được chạy lại, bản thắng tính sau khi đủ 330 lượt sạch. Test của I-108 không có lượt nào bị lỗi này.

## I-109, KẾT QUẢ (2026-12-28; số trên 22 bài train và validation, không phải test)

| Bản | Giải được | Lượt | Lệnh gọi mỗi lượt |
|---|---|---|---|
| bỏ mốc đầu lượt ("start") | **72,7%** | 48/66 | 34,4 |
| bỏ mốc sau mỗi lệnh ("result") | 71,2% | 47/66 | 30,4 |
| đủ ba mốc, ghép vào harness đang dùng | 71,2% | 47/66 | 37,1 |
| đủ ba mốc (bản đã đo test 43,9%) | 69,7% | 46/66 | 39,4 |
| bỏ mốc lúc định nộp ("end") | 57,6% | 38/66 | 14,9 |

- Đủ 330 lượt sạch (xong 12:23 UTC). Hai lượt bị cổng ngắt kết nối đã chạy bù, cả hai được giải; bản thắng không đổi so với trước khi chạy bù.
- So với bản đủ ba mốc: bỏ "end" −12,1 điểm (95% −21,2..−4,5; hơn ở 0 bài, kém ở 6 bài); bỏ "start" +3,0 (−4,5..+10,6); bỏ "result" +1,5 (−4,5..+7,6);
  ghép với harness đang dùng +1,5 (−6,1..+10,6). Chỉ khác biệt của mốc "end" vượt mức ngẫu nhiên.
- Nghĩa là phần làm tăng điểm nằm ở lúc agent định nộp bài. Hai mốc kia không cho thấy tác dụng, ghép với harness đang dùng cũng không thêm gì rõ rệt.
- Bản do pipeline giao ra sau bước ghép và tỉa: **bỏ mốc đầu lượt**. Chưa đo test; chỉ đo nếu người dùng đồng ý, và khi đó con số nào ra cũng là số của bản cuối.

**Vòng 80 với Gemini (28/12, chỉ gửi ý tưởng và số trên train/validation).** Gemini nghi điểm tăng của chương trình đi kèm chỉ là khớp với 22 bài, đề nghị đo trên bài chưa thấy
(66 lượt). Số đã lưu trả lời được: cả 22 bài đều không được dùng khi tìm (13 bài huấn luyện để riêng, 9 bài validation). Bỏ mốc "end" tụt ở cả hai phần: 71,8 → 59,0 trên bài
huấn luyện, 66,7 → 55,6 trên validation. Vậy không cần 66 lượt đó. Điều chưa loại trừ được: 22 bài này đã dùng để chọn bản, nên con số tuyệt đối vẫn lạc quan. Hai quyết định về
luật nhận và về cách dùng kết quả tỉa ghi ở `docs/pipeline_design.md`.

## I-110, PIPELINE THỐNG NHẤT, bảy bước của `docs/pipeline_design.md` trên cả ba benchmark (đăng ký 2026-12-29, trước lượt chạy thật đầu tiên)

**Vì sao.** Người dùng đồng ý với bản thiết kế và yêu cầu viết mã đúng như vậy rồi chạy trên BrowseComp-Plus, AppWorld và Terminal-Bench 2. Trước đây mỗi phần là một thực
nghiệm riêng, có chỗ tôi tự chọn mở phần nào trước; lần này một runner làm cả bảy bước từ H0, cùng luật cho ba benchmark, một mô hình (luna-low) cho mọi vai.

**Mã.** `pipeline/tasks.py` (bước 1, 2: chia bài, điểm), `small.py` (2b, 3a, 4a, 5), `explore.py` + `places.py` (2a.2, 3b, 4b, 4c, 4d), `decide.py` (5, 6), `run.py` (vòng chính, 7).

**Luật (cố định cho cả ba benchmark).**
1. Chia một lần, theo tỉ lệ giải được của H0: phần để tìm và phần để riêng (validation + 10 bài train). Người thiết kế không thấy gì của phần để riêng.
2. Điểm một lượt: giải được = 1; không thì 0,25 × phần kiểm tra mới qua so với lúc chưa làm gì, trừ phần làm hỏng.
3. Mỗi vòng chạy song song hai nhánh. Nhánh nhỏ: phát lại từ các điểm mốc của lượt không thành công, 4 bản sửa một thành phần, đo bằng phát lại rồi rẽ nhánh trên lượt của phần để
   riêng (ngưỡng Bonferroni 0,1; số bài giải được không giảm); bản đổi quá 30% lượt hoặc phát lại đúng dưới 70% thì đua lượt đầy đủ 3 lần, mỗi lần loại nửa, phải hơn 90% mức
   tăng do ngẫu nhiên. Nhận tối đa 2 bản mỗi vòng, mỗi thành phần một bản.
4. Nhánh lớn: ba nhóm (A công cụ; B vòng lặp, ngữ cảnh, trí nhớ, chính sách công cụ; C kiểm tra, chốt đáp án, chương trình đi kèm). Mỗi nhóm 4 chương trình viết độc lập, 1 lượt; 2 bản đầu
   mỗi nhóm thêm 2 lượt mới, giá trị nhóm chỉ tính từ 2 lượt này trừ harness hiện tại chạy cùng lúc; 12 bản nữa cho hai nhóm tốt nhất (8 viết mới, 4 sửa bản dẫn đầu có từ 3 lượt); chọn
   nhiều nhất 2 bản có ước lượng cao hơn harness hiện tại (co về harness hiện tại bằng sức nặng 25 lượt).
5. Trước khi chạy đầy đủ: công cụ tìm và khâu chốt đáp án của BrowseComp-Plus thử trên câu truy vấn và lượt đã lưu (nháp gấp đôi số cần, chỉ giữ bản hơn cái đang có). AppWorld và
   Terminal-Bench 2 không có công cụ cũ tương ứng để gửi lại truy vấn nên công cụ mới đi thẳng tới lượt đầy đủ.
6. Phần để riêng: 4 lượt mỗi bản, chạy xen kẽ với harness hiện tại; nhận khi giải thêm từ 3 điểm. Nhiều nhất 8 bản được nhìn phần này, tính cả bước ghép. Nhiều nhất 2 vòng.
7. Ghép: mọi tổ hợp của các phần đã nhận, có H0 trong bảng, bằng nhau thì lấy bản ít phần hơn. Tỉa bằng lượt mới, bỏ phần nào mà bỏ đi điểm và số bài giải được không giảm.
8. Đóng băng rồi đo test một lần, cùng cài đặt đã khoá (`scripts/fair_test.py`): BrowseComp-Plus 3 lượt × 100, AppWorld 5 × 99, Terminal-Bench 2 8 × 33, so với H0 theo từng bài. Kết quả
   nào ra cũng báo; không sửa lại pipeline theo số test. Không phần nào được nhận thì harness cuối là H0 và nói rõ như vậy.

**Phải nói khi báo cáo.** Baseline chưa được quyền viết công cụ tìm trên BrowseComp-Plus. Prompt của pipeline chỉ nói sửa ở đâu, điều tra thế nào, đo thế nào và giao diện của phần được viết.
Terminal-Bench 2 bỏ các bài train có image không vừa đĩa của máy này. Trước lượt chạy thật có một bản chạy thử nhỏ (6 bài, số bé) chỉ để kiểm tra mã; kết quả của nó không dùng.

**Tạm dừng 2026-12-29 10:16 UTC theo yêu cầu của người dùng; chỉ chạy tiếp khi người dùng bảo.** Cả ba benchmark đang ở vòng 1, nhánh lớn; chưa phần nào
được nhận, chưa đo phần để riêng, chưa đo test. Trạng thái nằm trong `results/v30/` (chỉ có trên máy này, không commit); chạy lại đúng lệnh cũ thì pipeline
đi tiếp từ các lượt đã xong, các lượt đang dở lúc dừng được chạy lại từ đầu. Luật đã đăng ký ở trên giữ nguyên.

**Chạy tiếp 2026-12-30 02:05 UTC theo yêu cầu của người dùng**, từ đúng trạng thái đã lưu, không đổi luật hay mã nào.

**Thay đổi về cách chạy, 2026-12-30 04:17 UTC (không đổi luật, không đổi nội dung lượt chạy nào).** Công cụ tìm kiếm do agent viết chạy trong tiến trình riêng cho
từng lượt, mỗi tiến trình chiếm 300–570 MB; khi hai bản cùng đo, tới 16 tiến trình chạy song song làm hết bộ nhớ, một số lượt AppWorld và một lần cả tiến trình
chính của BrowseComp-Plus bị ngắt (lượt dở được chạy lại). Từ nay `SEEK_SEATS=8`, `SEEK_MIN_MB=3000`: lượt mới chờ khi đã có 8 bản hoặc bộ nhớ trống dưới 3 GB
(`Seats` trong `baselines/b4_seeker.py`, kiểm tra ở `tests/test_seek_seats.py`). Thời gian chờ không tính vào giới hạn thời gian của chương trình.

**Kết quả từng phần, BrowseComp-Plus, hết vòng 1 (2026-12-30 04:55 UTC).** Trên phần để riêng (40 câu, 4 lượt mỗi phiên bản, mỗi phiên bản 160 lượt, chạy cạnh nhau):
H0 24,4%; H0+c1bsr0 35,6% (+11,2 điểm, khoảng tin cậy 95% theo câu hỏi 1,9 đến 21,9; hơn ở 10 câu, kém ở 4 câu); H0+c1bsr3 33,1% (+8,8 điểm, 1,2 đến 16,9; hơn 11,
kém 4). Cả hai được nhận theo luật đã đăng ký; harness vào vòng 2 là H0+c1bsr0; còn 6 lần đo phần để riêng. Cả hai là công cụ tìm kiếm do agent luna-low viết từ đầu:
c1bsr0 tìm bằng cả câu truy vấn lẫn câu hỏi gốc, cắt tài liệu dài thành đoạn, xếp hạng lại theo từ khoá rồi cho model đọc và lọc đoạn có bằng chứng; c1bsr3 tìm nhiều
bước, giữ sổ bằng chứng và đặt truy vấn mới từ câu trích. Nhánh nhỏ không nhận sửa đổi nào ở vòng 1. Baseline chưa được viết công cụ này. Chưa đo test.

**Thay đổi về cách chạy, 2026-12-30 07:19 UTC (không đổi luật, không đổi nội dung lượt chạy nào).** Tiến trình chính của BrowseComp-Plus giữ 5,5 GB, trong đó khoảng 3 GB là
bộ nhớ đã giải phóng nhưng còn nằm trong vùng cấp phát riêng của từng luồng; vì vậy AppWorld chỉ còn 2 lượt chạy cùng lúc. Đặt `MALLOC_ARENA_MAX=2` và
`MALLOC_MMAP_THRESHOLD_=131072` cho BrowseComp-Plus (`scripts/pipeline_run.sh`), khởi động lại từ trạng thái đã lưu: tiến trình còn khoảng 2 GB, AppWorld trở lại 7 lượt.

**Kết quả từng phần, AppWorld, hết vòng 1 (2026-12-30 08:15 UTC).** Trên phần để riêng (40 bài, 4 lượt mỗi phiên bản, mỗi phiên bản 160 lượt, chạy cạnh nhau): H0 71,9%;
H0+c1dbr1 70,0%; H0+c1btp0 70,6%. Không bản nào hơn H0 ít nhất 3 điểm nên không nhận gì, dù trên các bài dùng để tìm cả hai có điểm ước lượng cao hơn (74,6 và 72,0
so với 71,3). Nhánh nhỏ cũng không nhận sửa đổi nào. Vòng 2 bắt đầu lại từ H0; còn 6 lần đo phần để riêng. Chưa đo test.

**KẾT QUẢ AppWorld (2026-12-30 15:40 UTC): pipeline thống nhất không tìm được bản nào giữ được mức tăng; harness cuối là H0.** Theo luật đã đăng ký, không đo lại test: số test của lần
chạy này là số của H0, 74,5% (5 lượt × 99 bài). Trên phần để riêng (40 bài × 4 lượt = 160 lượt mỗi bản; H0 71,9%, chạy một lần ở vòng 1 rồi dùng lại cho vòng 2):

| Bản | Giải được | So với H0 (khoảng tin cậy 95% theo bài) | Bài hơn / kém |
|---|---|---|---|
| H0+c1btp0 (công cụ) | 70,6% | −1,2 (−7,5 đến 4,4) | 7 / 6 |
| H0+c1dbr1 (đi kèm, kiểm tra) | 70,0% | −1,9 (−8,1 đến 4,4) | 5 / 8 |
| H0+c2dtr1 (công cụ) | 70,0% | −1,9 (−7,5 đến 3,1) | 6 / 7 |
| H0+c2bcr0 (vòng lặp) | 68,8% | −3,1 (−9,4 đến 3,1) | 7 / 11 |

Cả bốn đều có ước lượng cao hơn H0 trên các bài dùng để tìm (hơn 0,7 đến 4,3 điểm sau khi co), tức là mức tăng ở khâu tìm là do chọn bản may nhất trong nhiều bản. Nhánh nhỏ có 8 bản thiết kế
trong hai vòng: 4 bản không đổi gì trên các lượt đã lưu, 2 bản đo bằng phát lại không có lợi, 2 bản đua lượt đầy đủ (−3,3 và +1,7, cần 2,3 và 2,2). Kết quả này **kém bản pipeline cũ của
chính chúng ta (83,8%)**, phải nói rõ khi báo cáo.

**Kết quả từng phần, Terminal-Bench 2, hết vòng 1 (2026-12-30 20:01 UTC).** Trên phần để riêng (19 bài, 4 lượt mỗi phiên bản, mỗi phiên bản 76 lượt, chạy cạnh nhau):
H0 43,4%; H0+c1dbp1 55,3% (+11,8 điểm, khoảng tin cậy 95% theo bài −2,6 đến 27,6; hơn ở 5 bài, kém ở 2 bài); H0+c1rC1 52,6% (+9,2 điểm, −5,3 đến 25,0; hơn 5, kém 2). Cả hai
được nhận theo luật đã đăng ký (hơn từ 3 điểm); với 19 bài thì khoảng tin cậy còn rộng và chứa số 0, nên chưa phải bằng chứng chắc. Harness vào vòng 2 là H0+c1dbp1; còn 6 lần đo phần
để riêng. Cả hai là chương trình đi kèm (nhóm kiểm tra, chốt đáp án) do agent luna-low viết: đầu lượt rút yêu cầu của đề thành danh sách điều kiện, sau mỗi kết quả công cụ đối chiếu điều
kiện nào đã có bằng chứng, trước khi kết thúc thì đòi kiểm tra phần còn thiếu; c1rC1 còn tự chạy thêm một lệnh kiểm tra. Chưa đo test.

**Terminal-Bench 2, vòng 2, đo xong trên 16 bài để tìm (22:57 UTC 31/12; 3 lượt mỗi chương trình; chưa có số của phần niêm phong).** Host của vòng 2 (H0+c1dbp1): ước lượng 27,0%, giải được 20,8%.
Bốn chương trình đứng đầu: c2rC0 (sửa từ bản dẫn đầu) 32,2% / 29,2%; c2bcr1 (từ lượt chạy) 30,7% / 27,1%; c2bcp0 (từ bài báo) 30,1% / 27,1%; c2rB0 (sửa từ bản dẫn đầu) 29,6% / 25,0%. Hai phần khác loại
đi tiếp sang phần niêm phong: c2rC0 (chương trình đi kèm) và c2bcr1 (mã lõi). Đây là số đã qua chọn lọc trên 16 bài; quyết định chỉ dựa vào 19 bài niêm phong.

**Kết quả từng phần, Terminal-Bench 2, hết vòng 2 (09:20 UTC 1/1/2027).** Trên phần để riêng (19 bài, 4 lượt mỗi phiên bản, 76 lượt), so với harness đang dùng H0+c1dbp1 (55,3%):
H0+c1dbp1+c2bcr1 **61,8%** (+6,6 điểm, khoảng tin cậy 95% theo bài −3,9 đến 18,4; hơn ở 4 bài, kém ở 1); H0+c2rC0 56,6% (+1,3 điểm, không đạt ngưỡng 3 điểm). So với H0 (43,4%), bản
61,8% hơn 18,4 điểm (5,3 đến 34,2; hơn ở 7 bài, kém ở 1). c2bcr1 được nhận theo luật đã đăng ký. Đây là phần ngữ cảnh do agent luna-low viết: trước mỗi bước, mã tách đề bài thành danh sách yêu cầu,
tìm trong kết quả công cụ gần đây dòng nào là bằng chứng cho từng yêu cầu, rồi nhắc yêu cầu đầu tiên chưa có bằng chứng. Các lượt của H0 và H0+c1dbp1 đo ở vòng 1, của hai bản mới đo ở vòng 2, nên không chạy
cạnh nhau hoàn toàn; 61,8% là số cao nhất trong năm bản nên có phần may mắn. Chưa đo test. Đang ghép (đo thêm H0+c2bcr1), sau đó tỉa bằng lượt mới, rồi test 8 lượt × 33 bài.

Ghi chú vận hành (06:30–09:20 UTC 1/1): một bài nặng làm đầy ổ đĩa và bộ nhớ (một container tới khoảng 3 GB đĩa và 7 GB bộ nhớ); 24 lượt của bài này bị ngắt giữa chừng và chạy lại, không tính là chưa giải được.
Từ 09:19 UTC số container tự đổi: 6, và 2 khi bài đó đang chạy. Cài đặt chung của các lượt chạy không đổi.

**Bước ghép, Terminal-Bench 2 (13:57 UTC 1/1/2027).** Đo thêm hai tổ hợp của các phần đã nhận, mỗi bản 76 lượt trên phần để riêng. Bảng chọn (chưa phải test):

| Phiên bản | Giải được | So với H0 (khoảng tin cậy 95% theo bài) | Hơn / kém H0 (số bài) |
|---|---|---|---|
| **H0+c1dbp1+c2bcr1** (được chọn) | **61,8%** | +18,4 (5,3 đến 34,2) | 7 / 1 |
| H0+c1rC1+c2bcr1 | 59,2% | +15,8 (5,3 đến 28,9) | 6 / 0 |
| H0+c1dbp1 | 55,3% | +11,8 (−2,6 đến 27,6) | 5 / 2 |
| H0+c1rC1 | 52,6% | +9,2 (−5,3 đến 25,0) | 5 / 2 |
| H0+c2bcr1 | 44,7% | +1,3 (−6,6 đến 10,5) | 3 / 2 |
| H0 | 43,4% | | |

Phần ngữ cảnh c2bcr1 đứng một mình gần như không giúp gì (+1,3), nhưng đi cùng một chương trình đi kèm thì tăng thêm 6,6 điểm ở cả hai cặp. Khoảng cách 2,6 điểm giữa hai bản đầu bảng (−3,9 đến 11,8)
không nói được bản nào hơn. Bản thắng là số cao nhất trong bảy bản nên số này có phần may mắn; bước tỉa đo lại bằng lượt mới: 6 phiên bản (bản thắng, bỏ c1dbp1, bỏ c2bcr1, và bỏ từng thời điểm đầu lượt /
sau mỗi kết quả / cuối lượt của c1dbp1) × 19 bài × 4 lượt = 456 lượt. Sau đó mới đo test.

**Lỗi đo đã sửa (14:00 UTC 1/1/2027, trước khi có số test nào).** Khi container mất đúng lúc đang chấm (máy hết chỗ), bộ chấm báo "the container was gone before the grading ended" để lượt đó được chạy lại, nhưng
danh sách lỗi phải chạy lại (`LOST` trong `scripts/i83_run.py`) thiếu câu này, nên lượt bị tính là chưa giải được. Trong v30 có 3 lượt như vậy: H0+c1rC1 và H0+c2bcr1 mỗi bản một lượt trên phần để riêng (bỏ lượt đó
thì là 53,3% và 45,3%), c2btp0 một lượt trên phần để tìm (10/48). Dù cả ba đều giải được thì các quyết định vẫn như cũ, nên giữ nguyên bảng. Tiến trình được khởi động lại lúc bước tỉa mới có 10 lượt; các lượt đó không có
lỗi này và được giữ. Từ đây bước tỉa, test v30 và v31 đều chạy lại loại lượt này. I-108 có 7 dòng như vậy ở phần tìm, 0 ở test.

**Ghi vận hành, bước tỉa trên Terminal-Bench 2 (02:15 UTC 2/1/2027).** Một bài của phần để riêng tốn tới khoảng 7 GB đĩa và 8 GB bộ nhớ mỗi
lượt. Khi hai lượt của bài này chạy cùng lúc, máy (16 GB bộ nhớ) không chứa nổi: bộ canh đĩa dừng container lớn nhất, lượt đó được ghi là lỗi
máy và chạy lại. Đến lúc này có 28 lượt bị dừng như vậy, tất cả thuộc đúng bài đó, và 19/24 lượt của nó đã trọn vẹn. Từ 20:12 UTC 1/1 nhật ký
của nhân còn cho thấy 3 lần cả máy hết bộ nhớ, mỗi lần dừng một tiến trình nằm trong container (container vẫn còn, lượt vẫn được chấm). Việc này
có thể làm vài lượt của bài đó khó hơn bình thường; nó không phụ thuộc phiên bản đang đo, và không sửa lại được cho các lượt đã xong. Từ bây giờ,
khi chỉ còn bài này thì chạy từng lượt một. Cài đặt của các lượt chạy không đổi.

**Bước tỉa trên Terminal-Bench 2, vòng 1 xong (03:42 UTC 2/1/2027).** 456 lượt mới trên phần để riêng (19 bài × 4 lượt cho mỗi phiên bản; đây không phải test). Chênh lệch tính so với bản
thắng đo lại trong cùng đợt này, khoảng tin cậy 95% lấy mẫu lại theo bài.

| phiên bản | giải được | so với bản thắng | bài hơn / kém |
|---|---|---|---|
| H0+c1dbp1+c2bcr1 (bản thắng, đo lại) | 60,5 | | |
| bỏ c1dbp1 ở thời điểm sau mỗi kết quả | 61,8 | +1,3 (−5,3 đến 9,2) | 2 / 2 |
| bỏ c2bcr1 (phần ngữ cảnh) | 59,2 | −1,3 (−9,2 đến 6,6) | 3 / 3 |
| bỏ c1dbp1 ở cuối lượt | 51,3 | −9,2 (−15,8 đến −2,6) | 0 / 6 |
| bỏ hẳn c1dbp1 (chương trình đi kèm) | 48,7 | −11,8 (−21,1 đến −3,9) | 1 / 8 |
| bỏ c1dbp1 ở đầu lượt | 44,7 | −15,8 (−28,9 đến −3,9) | 1 / 7 |

Bản thắng đo lại bằng lượt mới được 60,5%, gần như lần chọn (61,8%), nên số lúc chọn không phải do may mắn nhiều. Theo luật đã có sẵn (bỏ thứ mà thiếu nó vẫn giải được ít nhất bằng), pipeline bỏ thời điểm "sau mỗi
kết quả" của chương trình đi kèm. Hai thời điểm đầu lượt và cuối lượt là phần đem lại mức tăng. Phần ngữ cảnh c2bcr1 ở lần này hầu như không thêm gì (1,3 điểm, không phân biệt được với 0), nhưng chưa chạm luật bỏ nên
còn giữ. Vòng 2 đang chạy: bản mới và bốn bản bớt tiếp một thứ, 380 lượt.

**Bước tỉa, vòng 2 xong, pipeline giao ra harness cuối (09:51 UTC 2/1/2027).** 380 lượt mới trên phần để riêng (không phải test). c1dbp1′ là chương trình đi kèm đã bỏ thời điểm "sau mỗi kết quả".

| phiên bản | giải được | so với bản đang giữ | bài hơn / kém |
|---|---|---|---|
| **H0+c1dbp1′+c2bcr1 (bản đang giữ, đo lại)** | 59,2 | | |
| bỏ c1dbp1′ ở cuối lượt | 56,6 | −2,6 (−10,5 đến 5,3) | 1 / 3 |
| bỏ hẳn c1dbp1′ | 53,9 | −5,3 (−17,1 đến 5,3) | 3 / 6 |
| bỏ c2bcr1 (phần ngữ cảnh) | 51,3 | −7,9 (−15,8 đến −1,3) | 1 / 6 |
| bỏ c1dbp1′ ở đầu lượt | 50,0 | −9,2 (−21,1 đến 2,6) | 1 / 6 |

Không còn thứ nào bỏ đi mà vẫn giải được ít nhất bằng, nên bước tỉa dừng. Harness cuối của v30 trên Terminal-Bench 2: H0 + chương trình đi kèm (chạy ở đầu lượt và cuối lượt) + phần ngữ cảnh c2bcr1. Ba lần đo
trên phần để riêng (lúc chọn bản chưa tỉa 61,8; hai lần đo bản đã tỉa 61,8 và 59,2) nằm gần nhau; H0 là 43,4 (đo ở đợt chọn, không đo lại trong bước tỉa). Các khoảng tin cậy của từng phần rộng: phần ngữ cảnh ở
vòng 1 chỉ kém 1,3 điểm khi bỏ, ở vòng 2 kém 7,9 điểm; bỏ hẳn chương trình đi kèm kém 11,8 rồi 5,3 điểm. Test 8 lượt × 33 bài bắt đầu 09:51 UTC.

**Kết quả từng phần, BrowseComp-Plus, hết vòng 2 và bước ghép (2026-12-30 21:00 UTC).** Trên phần để riêng, so với harness đang dùng H0+c1bsr0 (35,6%, các lượt đo ở vòng 1 được dùng lại):
thêm c2bbr0 (chương trình đi kèm để kiểm tra) 38,1% (+2,5, khoảng tin cậy 95% theo câu −0,6 đến 5,6; hơn 5, kém 1); thêm c2bap0 (chốt đáp án) 33,8% (−1,9, −8,1 đến 3,1; hơn 4, kém 4).
Không bản nào đạt ngưỡng 3 điểm đã đăng ký nên không nhận; c2bbr0 chỉ thiếu 1 lượt trong 160, nhưng luật giữ nguyên. Vòng 2 có quá ít trạng thái để làm sửa nhỏ. Bước ghép: hai phần đã nhận
(c1bsr0, c1bsr3) cùng là công cụ tìm kiếm nên không đứng chung được; bảng chọn H0+c1bsr0 (35,6; c1bsr3 33,1; H0 24,4). Đang tỉa bằng lượt mới, sau đó đo test một lần. Còn 4 lần đo phần để riêng.

**BrowseComp-Plus, bước tỉa (2026-12-30 21:39 UTC).** 160 lượt mới mỗi bản trên phần để riêng: H0+c1bsr0 35,6% (điểm 35,8), bỏ c1bsr0 (tức H0) 19,4% (điểm 20,5). Phần này được giữ; harness cuối của
pipeline trên BrowseComp-Plus là H0+c1bsr0, đóng băng, đo test một lần từ 21:40 UTC (3 lượt × 100 câu).

**KẾT QUẢ TEST BrowseComp-Plus (2026-12-30 22:50 UTC), đo một lần, 100 câu × 3 lượt, 0 lỗi, mọi vai cùng cx/gpt-6-luna-low.** Harness cuối H0+c1bsr0: 32,7% (32 / 35 / 31) so với H0 23,7% (lượt đã lưu):
**+9,0 điểm (khoảng tin cậy 95% +2,7 đến +15,7), hơn ở 29 câu, kém ở 11 câu, p một phía 0,0057.** Mức tăng trên phần để riêng là +11,2 rồi +16,2 (lượt mới). Baseline chưa được quyền viết công cụ tìm
kiếm này. Kết quả **thấp hơn nhiều so với bản pipeline cũ của chính chúng ta (56,0%)**, phải nói rõ khi báo cáo.

**Vì sao thấp hơn bản cũ (đếm trên phần để tìm, sau khi đã đo test; không đổi gì ở lần chạy này).** Bản 56,0% có ba phần (công cụ, vòng lặp viết lại, khâu chốt), bản mới chỉ giữ được một phần. Phần công
cụ cũng yếu hơn: 22 công cụ tìm kiếm viết trong hai vòng đều không dùng bước chuẩn bị (`prepare`) dù đề bài có nói tới quyền đó (0/22). Ở I-89 mỗi phiên agent có phòng thí nghiệm, được đo 12 lần và nhìn lại
kết quả (53 công cụ); hai trong bốn phiên tìm ra cách dùng quyền này, và bốn bản "viết một lần" thua các bản của phòng thí nghiệm theo thước đo rẻ. Pipeline thống nhất viết mỗi chương trình một lần rồi
đem đo, chỉ 4 chương trình của mỗi vòng là sửa từ bản dẫn đầu. Giả thuyết để bàn với người dùng, chưa kiểm chứng: mất vòng "thử, xem kết quả, viết lại" bên trong một phiên là lý do chính. Quan sát này về
cơ chế cụ thể không được đưa vào đề bài của agent.

---

# I-111: PIPELINE v31, GIỮ PHẦN ĐÃ TÌM ĐƯỢC VÀ TÌM TIẾP TỪ ĐÓ, ĐĂNG KÝ (2026-12-31, trước lượt chạy đầu tiên)

**Yêu cầu của người dùng (31/12):** bản thống nhất phải cho kết quả ít nhất bằng pipeline trước. v30 trên test: BrowseComp-Plus 32,7 (bản trước 56,0), AppWorld 74,5 (83,8), Terminal-Bench 2 đang chạy (43,9; harness đang dùng 44,3).

**Vì sao v30 thấp hơn (chỉ dùng số trên train và validation):**
1. **Không có bước rút kinh nghiệm.** Trên AppWorld, bỏ phần bài học và quy trình rút từ lượt train làm validation giảm từ 82,2 xuống 73,3. v30 không có bước này.
2. **Nhánh sửa nhỏ chỉ còn một trong hai cách tìm chỗ sửa** (mốc then chốt), không còn dấu hiệu rút từ lượt chạy và các vòng tiến hoá.
3. **Không có phòng thí nghiệm.** Công cụ tìm kiếm của bản trước đến từ 4 phiên × 12 lần viết, đo, viết lại; v30 viết một lần rồi đo.
4. **Mỗi lần chạy bắt đầu lại từ đầu:** phần tốt đã tìm được ở lần chạy trước không được giữ, nên lần sau có thể kém hơn.

**v31 đổi gì** (`pipeline/laps.py`, `scripts/pipeline_laps.py`; không sửa tệp nào của v30 khi Terminal-Bench 2 còn chạy):
- **Giá phần đã tìm.** Mọi phần do các bước của pipeline tìm ra từ H0, cùng một model, và đã được chọn bằng luật đăng ký riêng trên train/validation, đều được giữ. Harness hiện tại là bản mà bước ghép đã giao. Kết quả test không được dùng để đưa phần nào lên giá.
- **Vòng tiếp theo bắt đầu từ harness hiện tại.** Pipeline đo xem harness hiện tại mất lượt ở đâu, mở phòng thí nghiệm ở chỗ mất nhiều nhất, và agent bắt đầu từ chính phần đang dùng ở đó, không viết lại từ đầu.
- **Chỉ thay khi hơn rõ.** Bản mới phải giải thêm ít nhất 3 điểm trên phần niêm phong, trong các lượt chạy cạnh nhau. Không đạt thì harness hiện tại ở lại. Vì vậy kết quả không thể tụt chỉ vì chạy thêm, ngoài sai số của phép chọn.

**Vòng đầu trên BrowseComp-Plus, luật đặt trước:**
- **Harness hiện tại:** vòng lặp MR (I-69/I-70) + công cụ chỉ mục (I-89) + khâu chốt (I-77), do bước ghép I-82 giao; tất cả tìm từ H0 bằng luna-low.
- **Chia bài:** giữ nguyên của v30: 40 bài để tìm, 40 bài niêm phong. 10 trong 40 bài niêm phong là bài train mà các bước cũ từng thấy; điều này có lợi cho harness hiện tại, không có lợi cho bản mới.
- **Chỗ mở:** harness hiện tại chạy 2 lượt trên 40 bài tìm. Nếu số lượt không gặp bằng chứng nhiều hơn số lượt thấy đáp án mà vẫn sai thì mở công cụ tìm kiếm.
- **Phòng thí nghiệm:** 6 phiên × 12 lần đo, đề bài của I-89, chỉ khác là "công cụ hiện tại" thay cho "công cụ gốc". Đo bằng cách gửi lại câu truy vấn của lượt đã lưu; không gọi model.
- **Chọn:** 3 chương trình tốt nhất mỗi phiên được đo bằng câu truy vấn trên phần niêm phong; mỗi phiên giữ 1, tối đa 4 bản. Các bản này cùng phần của v30 (c1bsr0, c1bsr3, c2bbr0) chạy trọn trong H0, 3 lượt; 2 bản đầu và công cụ hiện tại thêm 3 lượt. Bản nào hơn ít nhất 3 điểm thì được đặt vào harness hiện tại và chạy cạnh nó 4 lượt. Hơn ít nhất 3 điểm nữa thì thay.
- **Test:** 100 câu × 3 lượt, một lần, chỉ khi harness thay đổi. Nếu không thay đổi, kết quả 56,0 giữ nguyên.
- **AppWorld:** harness hiện tại là bản 83,8 (vòng tiến hoá + bài học và quy trình + hai sửa đổi nhỏ). v30 không tìm được gì mới. Vòng tiếp theo chờ hạn mức.
- **Terminal-Bench 2:** chờ v30 chạy xong, rồi so phần của v30 với harness đang dùng trên phần niêm phong theo cùng luật.

**Dự đoán của tôi:** phòng tìm ra công cụ hơn ít nhất 3 điểm trong H0: 45%; thay được harness hiện tại: 25%; test hơn 56,0 ít nhất 3 điểm: 15%.

**Phải nói khi báo cáo:**
- v31 được thiết kế sau khi thấy kết quả test của v30 thấp hơn bản trước. Khi harness không đổi, số của v31 chính là số của bản trước, không phải một phép đo mới.
- Đây không phải lần chạy lại từ đầu. Muốn biết pipeline có lặp lại được mức 56,0 từ H0 hay không thì cần một lần chạy riêng, khoảng 0,5–1 tỉ token cho mỗi benchmark; làm khi có hạn mức và nếu người dùng muốn.
- Baseline chưa có quyền viết công cụ tìm kiếm.

## I-111, ghi chép giữa vòng 1 (31/12, 10:00 UTC; luật đã đăng ký không đổi)

- **BrowseComp-Plus, phòng công cụ:** 41/72 lần đo. Công cụ hiện tại gặp bằng chứng 62,5% số lượt, gặp đáp án 33,1%; bản tốt nhất đến lúc này 68,8% / 36,9%. Các lần đo sau phần lớn chỉ đổi tham số của cùng một chương trình và không hơn nữa.
- **Sai số của luật thay (mô phỏng, 40 bài × 4 lượt cạnh nhau, ngưỡng +3 điểm):** bản mới thật ra ngang bằng vẫn được thay 20–26%; bản kém 5 điểm được thay 1–3%; bản hơn 5 điểm bị bỏ lỡ 26–30%. Nghĩa là luật này chặn tốt việc tụt điểm, nhưng "đã thay" không có nghĩa là "đã chứng minh tốt hơn". Khi báo cáo phải nói vậy.
- **Gemini vòng 81** (chỉ gửi số trên train và validation). Các ý đáng giữ cho vòng SAU, không áp vào vòng đang chạy:
  1. Dừng sớm phiên đã chững và chuyển số lần đo còn lại cho phiên mới; lần thử chỉ đổi tham số không tính là chương trình mới.
  2. Dành một phần lượt chạy cho loại chương trình không đo được bằng cách phát lại (có gọi model, có trạng thái).
  3. Kiểm tra phép phát lại có xếp hạng đúng như lượt chạy trọn hay không. Vòng 1 cho số này miễn phí: so thứ hạng phát lại với thứ hạng chạy trọn trong H0 của các bản vào vòng cuối.
  4. Không dùng mãi 40 bài niêm phong: càng nhiều vòng nhìn vào cùng một phần, khả năng chọn nhầm càng tăng. Cần giới hạn số lần nhìn hoặc đổi phần niêm phong giữa các vòng.
  5. AppWorld: không có phép đo rẻ, nên bỏ lượt chạy vào các bài còn mở và một ít bài canh, để dành trước lượt chạy cho phần niêm phong.

**Ghi tiếp, 14:30 UTC 31/12 (vẫn đang chạy; chưa đo test):**

- **Phòng công cụ xong:** 72 lần đo, khoảng 39 triệu token. Trên câu truy vấn của phần niêm phong (gặp bằng chứng / gặp đáp án): công cụ hiện tại 50,0 / 28,3; bốn bản vào vòng cuối là s6t9 60,8 / 30,8, s4t2 55,8 / 32,5, s3t3 55,0 / 30,8, s2t12 53,3 / 30,8.
- **Lượt chạy trọn trong H0, 40 bài niêm phong × 3 lượt đầu (120 lượt mỗi bản, 0 lỗi):** công cụ hiện tại 34,2%; s2t12 41,7%; s3t3 40,8%; s4t2 38,3%; s6t9 34,2%; phần của v30: c1bsr0 35,0%, c2bbr0 35,0%, c1bsr3 31,7%. Hai bản đi tiếp: s2t12 và s3t3.
- Đây là số đã qua chọn lọc (2 bản cao nhất trong 7), nên mức hơn 7 điểm nhiều khả năng cao hơn thực tế. 3 lượt nữa của s2t12, s3t3 và công cụ hiện tại đang chạy; quyết định theo cả 6 lượt như đã đăng ký.
- **Phát lại và chạy trọn không xếp hạng giống nhau:** s6t9 gặp bằng chứng nhiều nhất khi phát lại (+10,8 điểm) nhưng chạy trọn bằng công cụ hiện tại; s2t12 thấp nhất trong bốn bản khi phát lại mà cao nhất khi chạy trọn. Chỉ có 4 bản nên chưa kết luận được, nhưng đủ để vòng sau không loại bản nào chỉ dựa vào thứ hạng phát lại sát nhau.

**Ghi tiếp, 14:43 UTC 31/12, đủ 6 lượt trong H0 (240 lượt mỗi bản):** công cụ hiện tại 36,2%; **s3t3 40,4% (+4,2)**; s2t12 38,3% (+2,1, rơi từ 41,7% của 3 lượt đầu). Theo luật +3 điểm chỉ s3t3 được đặt vào harness hiện tại; đang chạy cạnh harness hiện tại, 40 bài niêm phong × 4 lượt mỗi bên.

**Kết quả vòng 1 trên BrowseComp-Plus, 17:15 UTC 31/12 (ghi trước khi có kết quả test):** harness được thay.

- **Trong harness hiện tại, chạy cạnh nhau, 40 bài niêm phong × 4 lượt mỗi bên (0 lỗi):** công cụ cũ 50,0%; s3t3 **56,9% (+6,9 điểm)**; khoảng 95% theo bài −1,2 đến +15,0; 10 bài tốt hơn, 5 bài kém hơn; p một phía 0,029. Trong H0 cùng hướng: +4,2 (khoảng 95% −5,4 đến +14,2). Số token mỗi lượt gần như nhau.
- **Mức hơn này có thể cao hơn thực tế:** s3t3 là bản tốt nhất qua nhiều lần chọn trên cùng 40 bài, và luật +3 điểm vẫn thay nhầm một bản ngang bằng 20–26% số lần. Số để báo cáo là số test.
- **Agent đã đổi gì** (tự viết, bắt đầu từ công cụ đang dùng): chia tài liệu thành các đoạn 2.500 ký tự, chồng nhau 1.000, thay cho 7.500 ký tự, chồng nhau 1.500; mỗi truy vấn xét 300 đoạn đầu thay cho 120. Số kết quả và độ dài trích đoạn trả về giữ nguyên (5 kết quả, 2.000 ký tự). Mã không chứa tên riêng, đáp án hay mã bài.
- **Chi phí vòng 1:** khoảng 261 triệu token, 635 phút.
- **Test:** 100 câu × 3 lượt, một lần, bắt đầu 17:15 UTC; không xem tỉ lệ trước khi đủ 300 lượt. Số 56,0 của bản cũ được đo ở ngày khác, không chạy cạnh.
- **Dự đoán cập nhật của tôi trước khi có kết quả:** test cao hơn 56,0: 70%; từ 59 trở lên: 45%. (Dự đoán đăng ký lúc đầu cho mức sau là 15%.)

**Kết quả test vòng 1 trên BrowseComp-Plus, 21:04 UTC 31/12 (đủ 300 lượt, 0 lỗi, phân tích một lần):** harness mới **68,7%** (ba lượt 70 / 69 / 67).

| So sánh trên cùng 100 câu test | Chênh lệch (95% theo câu) | Câu tốt lên / kém đi | p một phía |
|---|---|---|---|
| Harness mới (68,7) so với H0 (23,7) | **+45,0 (+36,7 đến +53,3)** | 63 / 2 | < 0,0001 |
| Harness mới (68,7) so với bản cũ của chính pipeline (56,0, đo 26/12) | **+12,7 (+5,7 đến +20,0)** | 30 / 11 | 0,0006 |

- **Chỉ công cụ tìm kiếm khác nhau:** vòng lặp, khâu chốt và cấu hình giống hệt bản 56,0 (đối chiếu từng tệp). Mỗi lượt trung bình 13,6 bước và 378 nghìn token; bản cũ 15,7 bước và 433 nghìn.
- **Không phải do model chấm dễ tay:** so chuỗi chữ, không qua model, đáp án đúng nằm trong câu trả lời ở 58,7% lượt của bản mới và 48,3% của bản cũ (+10,4). Dạng câu trả lời và độ dài của hai bên như nhau.
- **Cao hơn dự đoán của tôi và cao hơn mức trên phần niêm phong (+6,9).** Khoảng tin cậy của hai phép đo chồng lên nhau, nên mức tăng thật có thể nằm giữa 7 và 13 điểm. Không dùng riêng con số 12,7 như mức tăng đã chắc chắn.
- **Còn thiếu:** hai bản được đo cách nhau 5 ngày. Mã của `llm.py` và `baselines/common.py` có đổi giữa hai lần đo (mã phiên cho bộ nhớ đệm, thời gian chạy cho loại phần mới), và nhà cung cấp có thể đã đổi gì đó. **Đăng ký phép đo lại:** H0, bản cũ và bản mới chạy cạnh nhau, cùng 100 câu × 3 lượt, sau khi hạn mức tuần mở lại ngày 6/1. Báo cáo cả hai lần đo; harness không đổi theo kết quả. Dự đoán: bản mới hơn bản cũ ít nhất 3 điểm: 85%; điểm giữa +9.
- **Phép đo lại bắt đầu 01:4x UTC 1/1/2027** (`scripts/i111_again.py`), không chờ tới 6/1 vì hạn mức tuần của cả 5 tài khoản được mở lại sớm. Ba bản H0 / bản cũ / bản mới, 100 câu × 3 lượt, cùng giờ, cùng một khóa cấu hình, đổi thứ tự bản chạy trước sau mỗi lượt. Tỉ lệ chỉ được đọc một lần khi đủ 900 lượt; báo cáo cạnh số đo lần đầu, không thay số nào.

**Kết quả phép đo lại, 03:28 UTC 1/1/2027 (đủ 900 lượt, 0 lỗi, một bộ cấu hình, đọc một lần):** số đo lần đầu được xác nhận.

| Harness | Lần đầu | Đo lại cạnh nhau, 3 lượt × 100 câu | Từng lượt |
|---|---|---|---|
| H0 | 23,7 | 21,0 | 21 / 19 / 23 |
| Bản cũ của pipeline | 56,0 (26/12) | 57,0 | 57 / 59 / 55 |
| **Bản mới (v31)** | **68,7** (31/12) | **68,7** | 68 / 72 / 66 |

- **Bản mới so với bản cũ, cùng giờ:** +11,7 điểm (95% theo câu +4,3 đến +18,7); 33 câu tốt lên, 10 câu kém đi; p một phía 0,0015. **So với H0:** +47,7 (+40,0 đến +55,3); 68 câu tốt lên, 0 câu kém đi.
- **Dự đoán đã đăng ký** (bản mới hơn ít nhất 3 điểm: 85%; điểm giữa +9): đúng. Chênh lệch ngày đo và phần mã đổi giữa hai lần không giải thích được mức tăng.
- **So chuỗi chữ, không qua model chấm:** đáp án đúng nằm trong câu trả lời ở 59,3% lượt của bản mới, 49,3% của bản cũ (+10,0), 15,3% của H0.
- **Số bước / token mỗi lượt:** H0 5,8 / 26 nghìn; bản cũ 16,0 / 482 nghìn; bản mới 14,0 / 403 nghìn.
- **Cách báo cáo:** nêu cả hai lần đo. Mức hơn bản cũ nói là khoảng 12 điểm, khoảng tin cậy 4 đến 19. Cùng 100 câu test ở cả hai lần, nên phép đo lại bỏ được nhiễu do model và do ngày đo, không bỏ được nhiễu do chọn câu.
- Harness không đổi theo kết quả này và không có gì quay lại agent.

**Ghi vận hành, 03:45 UTC 1/1:** từ 01:26 đến 03:25 UTC Terminal-Bench 2 gần như đứng yên vì đĩa chỉ còn khoảng 2,5 GB, chỉ mở được một container, và bộ canh đĩa đã dừng chính container đó (lượt ấy được ghi là lỗi máy và chạy lại, không tính là trượt). Dữ liệu thô của các thí nghiệm đã xong được nén bằng `scripts/pack_runs.py` (gói, đọc lại, so mã băm từng tệp rồi mới bỏ bản gốc; `restore` đưa về chỗ cũ); các tệp mà v30, v31, I-83, I-108 và I-109 còn đọc được giữ nguyên. Cài đặt của các lượt chạy không đổi, chỉ số container chạy cùng lúc đổi theo đĩa.
- **Phần do pipeline tự làm:** vòng lặp, công cụ, khâu chốt và cách ghép đều do agent luna-low và luật đếm số bài giải được, từ H0. **Phần không phải:** việc mở quyền viết công cụ, chỉ mục và khâu chốt là do người; v31 được thiết kế sau khi đã thấy kết quả test của v30; B1–B3 chưa có quyền viết công cụ.
- Kết quả này không quay lại bước nào. Bản nháp vòng 2 bên dưới được viết trước khi có nó và giữ nguyên.

## I-111, vòng 2: BẢN NHÁP (31/12, trước khi có kết quả test của vòng 1; chưa đăng ký, chưa có mã, chưa chạy)

**Vòng 1 cho thấy gì về chính pipeline (chỉ số trên train và validation):**
- Phòng thí nghiệm chững từ khoảng lần thứ năm của mỗi phiên. Các bản tốt đều cùng một kiểu chương trình với công cụ đang dùng, khác tham số; khoảng một phần ba số lần thử rơi về mức của công cụ không có chỉ mục.
- Bản đứng đầu khi phát lại câu truy vấn (s6t9) không thêm gì khi chạy trọn; bản thắng đứng thứ ba khi phát lại.
- 40 bài niêm phong đã bị nhìn nhiều lần trong cùng một vòng (4 bản mới, 3 phần của v30, rồi vòng cuối).

**Gemini vòng 82** (chỉ gửi số trên train và validation). Nhận, nhận một phần, không nhận:
1. **Nhận: luật chọn chỗ mở phải tính cả việc chỗ đó đã được tìm tới đâu.** Điểm ưu tiên của một chỗ = phần lượt mất ở chỗ đó × độ mới. Độ mới là 1 nếu phần nằm trước nó vừa đổi; nếu không thì bằng mức phòng trước còn tăng ở nửa sau so với nửa đầu. Theo luật này vòng 2 mở vòng lặp (công cụ nằm dưới nó vừa đổi), không mở lại công cụ tìm kiếm.
2. **Nhận: giữ nguyên cách chia 40/40.** Đổi hai nửa thì mọi bài đều đã có agent nhìn thấy. Đổi lại, các bản mới chỉ được so với nhau trên 40 bài tìm; mỗi vòng chỉ một bản được chạy trên bài niêm phong; dừng sau tối đa 3 vòng.
3. **Nhận một phần: đo bằng lượt chạy trọn ngay trong phòng**, vì phép phát lại không xếp hạng đúng và không đo được chương trình có gọi model. Phần đang dùng được đưa cho agent dưới dạng một hàm gọi được, để bản mới không phải viết lại từ đầu.
4. **Không nhận: buộc một số phiên phải viết loại chương trình có gọi model.** Đó là gợi ý cơ chế; giao diện chỉ được nói agent có quyền gọi model.
5. **Không nhận: nâng ngưỡng thay lên 1,3 lần sai số.** Với 40 bài, ngưỡng đó bỏ lỡ phần lớn mức tăng thật 5 điểm. Giữ +3 điểm và báo cáo tỉ lệ thay nhầm.
6. **AppWorld: dừng.** Harness hiện tại chỉ còn 8/50 bài train và 6/30 bài validation từng có lượt không thành công, ba phòng thí nghiệm trước không tìm thêm được gì. Cho agent tự ra thêm bài luyện thì không công bằng với baseline, và cùng model nhỏ khó viết được bài khó hơn kèm phép chấm đúng. Kết quả AppWorld giữ nguyên bản 83,8 theo luật "giữ phần đã tìm được"; đây là số của bản cũ, không phải phép đo mới.

**Dự đoán của Gemini cho vòng 2 (mở vòng lặp): thêm từ 3 điểm trở lên, 25–35%.** Tôi đoán 25%.

**Hạn mức:** mỗi lần thử vòng lặp cần khoảng 40 lượt chạy trọn (khoảng 18 triệu token), 28 lần thử khoảng 0,5 tỉ token. Chỉ chạy được sau ngày 6/1.

## I-111, Terminal-Bench 2: luật đặt trước (31/12, 15:12 UTC; v30 chưa xong, chưa có lượt nào của phép so này)

- **Ba bản, chạy cạnh nhau trên 19 bài niêm phong của v30:** (1) harness đang dùng (test 44,3%); (2) harness v30 giao ra; (3) harness đang dùng, thêm những phần của v30 lắp được vào nó. Không model nào viết gì ở bước này và không sửa chữ nào bằng tay. Nếu v30 không giao phần nào thì harness đang dùng ở lại.
- **8 lượt mỗi bài thay vì 4.** Đây là chỗ khác với luật chung, đổi trước khi chạy, vì ở đây chỉ có 19 bài chứ không phải 40. Mô phỏng với hai bản mới cùng mức hơn thật: 4 lượt thì hai bản kém 5 điểm vẫn được thay 8–15% số lần, 8 lượt còn 2–6%; hai bản ngang bằng được thay 31–38%; hai bản hơn 5 điểm được thay 82–86%.
- **Thay khi hơn ít nhất 3 điểm;** nếu thay thì đo test 8 lượt × 33 task, một lần. Nếu không, số 44,3% của harness đang dùng giữ nguyên.
- **Thiên lệch đã biết:** harness đang dùng từng được chọn trên các bài train và validation, có cả các bài niêm phong này, nên phép so có lợi cho nó.
- Chạy sau khi v30 đo test xong trên Terminal-Bench 2; kết quả test của v30 không ảnh hưởng tới luật nào ở đây.
- Mã: `pipeline/laps_tb2.py`, `scripts/pipeline_laps_tb2.py`.

**Dự đoán của tôi:** thay được harness đang dùng 40%; nếu thay, test hơn 44,3 ít nhất 3 điểm 25%.
