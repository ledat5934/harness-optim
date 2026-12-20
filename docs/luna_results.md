# Chạy lại MEDIUM với `gpt-6-luna` (Codex qua 9router): kết quả và so sánh với ling

Cùng giao thức MEDIUM như `docs/medium_results.md`: 1 seed, 5 vòng tiến hóa, 50 tác vụ train × 3 lượt, 30 val (chỉ B1 dùng), tập test cố định 100 tác vụ (AppWorld 99). Khác biệt duy nhất là model: `cx/gpt-6-luna` (tài khoản ChatGPT Plus, gọi qua gateway 9router tại `127.0.0.1:20128`) thay cho `inclusionai/ling-3.0-flash` (OpenRouter). Cùng một model đóng cả ba vai: agent, proposer và giám khảo của BrowseComp-Plus.

Số liệu đầy đủ (khoảng tin cậy Wilson 95%, McNemar, token, theo loại tác vụ, diễn biến tiến hóa) nằm trong `results/medium_luna/analysis.md`, tính lại bằng `RESULTS_SUFFIX=luna python3 scripts/analyze_medium.py`.

## 1. Kết quả test

| benchmark | H0 | B1 Meta-Harness | B2 ModularRSI | B3 MemoHarness |
|---|---|---|---|---|
| ALFWorld (100) | 87,0% | 90,0% (+7/−4, p = 0,55) | 90,0% ¹ (+6/−3, p = 0,51) | **94,0%** (+8/−1, **p = 0,039**) |
| AppWorld TGC (99) | 74,7% | **77,8%** (+8/−5, p = 0,58) | 74,7% ¹ (+6/−6, p = 1,0) | 75,8% (+7/−6, p = 1,0) |
| BrowseComp-Plus (100) | 24,0% | **28,0%** (+10/−6, p = 0,45) | 23,0% ¹ (+8/−9, p = 1,0) | 21,0% (+7/−10, p = 0,63) |

¹ B2 không thăng cấp thay đổi nào trên cả ba benchmark (mục 3), nên harness test của nó chính là H0. Chênh lệch giữa B2 và H0 chỉ là nhiễu giữa hai lần chạy cùng một harness: khoảng ±3 điểm.

Chỉ một kết quả khác H0 có ý nghĩa thống kê: B3 trên ALFWorld (thắng 8, thua 1). Các chênh lệch còn lại đều nhỏ hơn biên độ nhiễu ±3–4 điểm đo được qua B2.

**Token trung bình mỗi episode test:**

| benchmark | H0 | B1 | B2 | B3 |
|---|---|---|---|---|
| ALFWorld | 52,5k | 48,9k | 45,0k | 115,2k |
| AppWorld | 85,2k | 98,9k | 87,6k | 139,4k |
| BrowseComp-Plus | 24,3k | 48,8k | 23,4k | 39,3k |

B3 luôn tốn token nhất, vì nó chèn bundle kinh nghiệm vào prompt và gọi thêm bước thích nghi theo từng ca. Chi phí tính bằng tiền là $0, vì mọi lệnh gọi đều nằm trong gói ChatGPT Plus. Toàn bộ lần chạy dùng khoảng 1/5 quota tuần của Codex, và quota tuần ở mức 48% khi kết thúc. Thời gian chạy khoảng 11 giờ, trong đó khoảng 3 giờ là chờ cửa sổ quota 5 giờ được đặt lại; các tiến trình tự chờ lỗi 429 rồi chạy tiếp.

**AppWorld chi tiết:**

| | H0 | B1 | B2 | B3 |
|---|---|---|---|---|
| TGC | 74,7% | **77,8%** | 74,7% | 75,8% |
| SGC (33 scenario) | 63,6% | **66,7%** | 57,6% | 63,6% |
| tỉ lệ unit test đạt trung bình | 89,2% | **90,5%** | 89,4% | 88,1% |

**BrowseComp-Plus:** luna chỉ gọi `search` khoảng 4 lần mỗi câu (B1 khoảng 5,5 lần), và `get_document` dưới 0,5 lần. Không có câu nào bỏ trống đáp án. Nhưng nhiều câu kết thúc bằng một đáp án kiểu "không xác định được", sau khoảng 5 bước.

## 2. So sánh với ling (`docs/medium_results.md`)

| benchmark | H0 ling → luna | B1 ling → luna | B2 ling → luna | B3 ling → luna |
|---|---|---|---|---|
| ALFWorld | 73 → 87 | 86 → 90 | 60 → 90 | 65 → 94 |
| AppWorld TGC | 6,1 → 74,7 | 6,1 → 77,8 | 2,0 → 74,7 | 8,1 → 75,8 |
| BrowseComp-Plus | 17 → 24 | 21 → 28 | 23 → 23 | 18 → 21 |

- **Model mạnh hơn nâng mặt bằng nhiều hơn mọi baseline.** Chỉ riêng việc đổi model đã đưa H0 từ 6% lên 75% trên AppWorld và từ 73% lên 87% trên ALFWorld. Mức tăng do tiến hóa harness với luna chỉ khoảng 0–7 điểm.
- **Với ling, harness kém có thể kéo kết quả xuống dưới H0.** B2 ALFWorld giảm 13 điểm, B3 ALFWorld giảm 8 điểm. Với luna thì không baseline nào làm hại có ý nghĩa: model đủ mạnh để bỏ qua hướng dẫn thừa.
- **Thứ hạng thay đổi theo model.**
  - ALFWorld: ling xếp B1 nhất; luna xếp B3 nhất, B1 và B2 hòa nhau.
  - BrowseComp-Plus: ling xếp B2 nhất; luna xếp B1 nhất và B3 cuối.
  - Không baseline nào thắng ổn định trên cả hai model.
- **Lượng token khác hẳn trên BrowseComp-Plus:** ling khoảng 500k mỗi câu với khoảng 20 lần search, luna khoảng 24k với khoảng 4 lần search. Ling tìm kiếm dai dẳng hơn nhiều; luna dừng sớm và trả lời "không xác định được".

## 3. Diễn biến tiến hóa và nhận xét từng baseline

### B1 Meta-Harness

Tìm được bản tốt hơn H0 trên val ở cả ba benchmark, và bản đó cũng cao nhất hoặc gần cao nhất trên test:

- **ALFWorld:** vòng 2 thắng (val 80%) với gợi ý lấy và đặt từng vật một cho tác vụ cần nhiều vật. Loại "two obj" đạt 13/13 (H0 10/13).
- **AppWorld:** vòng 1 thắng (val 73,3%) với hướng dẫn chung: xác định yêu cầu, hành động theo bằng chứng quan sát được, kiểm tra hậu điều kiện trước khi gọi `complete_task`.
- **BrowseComp-Plus:** vòng 2 ưu tiên đọc toàn văn tài liệu (val 26,7%). Vòng 3 **từ chối đáp án "bỏ cuộc" khi còn bước** và buộc agent tìm tiếp (val 30%). Thay đổi này nhắm đúng điểm yếu lớn nhất của luna; số lần search tăng từ 4,1 lên 5,5 và độ chính xác test đạt 28%.

Điểm yếu vẫn như với ling: val chỉ 30 tác vụ nên nhiễu. Ví dụ AppWorld vòng 5 rơi xuống 60% mà không rõ do thay đổi hay do ngẫu nhiên. Các bản thắng đều là những thay đổi nhỏ, dạng thêm câu hướng dẫn.

### B2 ModularRSI

**Không có đề xuất nào được mở trong cả 15 vòng** (3 benchmark × 5 vòng), nên harness cuối là H0. Nguyên nhân nằm ở bước điều tra "module nào là thủ phạm": với mỗi tác vụ thất bại, model phải chỉ ra rằng sửa một module cụ thể sẽ biến lần fail thành pass. Luna gần như luôn trả lời "không":

| benchmark | finding | là thủ phạm (luna) | thủ phạm và sửa được ngay (luna) | thủ phạm và sửa được ngay (ling) |
|---|---|---|---|---|
| ALFWorld | 85 | 2 | 1 (bị chuyển sang module khác) | 9 / 145 |
| AppWorld | 160 | 1 | 1 | 31 / 245 |
| BrowseComp-Plus | 215 | 0 | 0 | 25 / 245 |

Các ghi chú của luna đều có dạng: "Chỉ có lượt thất bại, không có lượt thành công để đối chiếu, nên không xác định được điểm phân kỳ; thay đổi module này sẽ không giúp tìm ra đáp án." Luna từ chối ngay cả trường hợp agent bỏ cuộc sớm trên BrowseComp-Plus, dù đó chính là điểm B1 sửa thành công.

Đây không phải lỗi mã: cổng kiểm soát nhiều tầng của ModularRSI làm đúng thiết kế. Nhưng nó cho thấy B2 rất nhạy với mức độ "dễ dãi" của model điều tra. Ling dễ dãi nên B2 đề xuất nhiều và gây hại trên ALFWorld; luna khắt khe nên B2 đứng yên. Tôi giữ nguyên prompt gốc, không nới tiêu chí.

### B3 MemoHarness

Controller viết lại bundle ở mọi vòng, và canary gần như luôn cho qua. Ngoại lệ là AppWorld vòng 4 và 5, bị từ chối vì reward giảm 0,5. Bundle được chọn theo điểm train:

- **ALFWorld:** vòng 4 (train 90%) với chiến lược tìm theo vị trí khả dĩ, ghi nhớ chỗ đã tìm, xác nhận bước chuẩn bị (làm nóng, làm lạnh, rửa) trước khi đặt vật. Kết quả test 94%, thắng H0 có ý nghĩa thống kê. Đây là kết quả tốt nhất của cả lần chạy.
- **AppWorld:** vòng 2 (train 83,3%) với hướng dẫn trích yêu cầu chính xác, duyệt hết các trang kết quả, kiểm tra trạng thái cuối. Test 75,8%, gần bằng H0.
- **BrowseComp-Plus:** vòng 2 (train 26,7%, trên 30 tác vụ train) với chiến lược tách bước xác định ứng viên và bước kiểm chứng. Test chỉ 21%, thấp hơn H0. Train 30 tác vụ với tỉ lệ đúng thấp quá nhiễu để chọn đúng bundle.

Nhược điểm: tốn token nhất, gấp khoảng 1,6–2,2 lần H0.

### Nhận xét chung

1. Với một model mạnh, mức tăng do tiến hóa harness nhỏ so với nhiễu. Chỉ 1/9 so sánh với H0 có ý nghĩa thống kê. Muốn phân biệt các baseline cần nhiều seed hoặc tập test lớn hơn.
2. Baseline nào thắng phụ thuộc vào model. Báo cáo chỉ với một model dễ dẫn đến kết luận sai.
3. B1 (sửa mã tự do, chọn trên val) ổn định nhất qua cả hai model: luôn ở top 2 và không bao giờ làm hại có ý nghĩa.

## 4. Lỗi phát hiện và đã sửa trong lần chạy này

| # | lỗi | ảnh hưởng | sửa |
|---|---|---|---|
| 1 | `llm.py` gửi `reasoning.enabled` và `tool_choice` lồng theo kiểu OpenRouter tới gateway OpenAI-compatible | HTTP 400; ép gọi tool bị bỏ qua | dùng `reasoning_effort` và `tool_choice` phẳng khi base URL không phải OpenRouter (`96edb85`) |
| 2 | gọi `/generation` để tra giá trên gateway | thêm khoảng 5 giây mỗi lệnh gọi | gateway không tính giá: chi phí 0, không tra cứu |
| 3 | lỗi 429 dạng "reset after 1m 48s" không được phân tích | chờ mặc định 300 giây hoặc thất bại sau 5 lần thử | đọc thời gian reset và ngủ đúng khoảng đó, không tính vào số lần thử (`15ca649`) |
| 4 | B1 `extract_json` lấy nhầm một dict `config_schema` trong code của câu trả lời phân tích | 3/5 vòng B1 BrowseComp-Plus mất phần phân tích | `extract_json(..., key="candidates")`; chạy lại B1 BrowseComp-Plus từ đầu (bản dở lưu ở `results/medium_luna/aborted_jsonparse/`) |
| 5 | B1 gate không bắt được file `.py` không đăng ký variant nào | thay đổi "chết" vẫn được đánh giá | đánh dấu "registers no variant" |
| 6 | B2 cho phép ghi đè tên variant đã có | variant cũ bị thay thế âm thầm | regex loại tên đã tồn tại |
| 7 | **ALFWorld rò đĩa:** textworld/fast_downward chép một bản `libdownward.so` (32 MB) cho mỗi env và không bao giờ giải phóng; file đã xóa vẫn chiếm đĩa đến khi process thoát | 82 episode test lỗi ENOSPC (B1 28, B2 8, B3 46), kết quả ban đầu 66/83/52% | tái sử dụng các bản thư viện qua pool trong `benchmarks/alfworld/adapter.py` (`dlclose` gây segfault khi nạp lại cùng game); chạy lại đúng các episode lỗi bằng `scripts/redo_test_errors.py` với harness cuối đã đóng băng (`06032ff`) |
| 8 | B3 `bank.save("bank.json")` ghi pickle rồi ghi đè bằng JSON vào cùng file | không nạp lại được experience bank | lưu `bank.pkl` và `bank.json`; thêm `BM25ExperienceBank.from_snapshot` (dựng lại khớp hoàn toàn với bản gốc) |
| 9 | `analyze_medium.py` cố định tên model ling và đọc `spend.json` của ling | báo cáo luna ghi sai model và sai chi phí proposer | hỗ trợ `RESULTS_SUFFIX` |

Lỗi 7 không xảy ra trong lần chạy ling (không có episode lỗi ENOSPC), nên `docs/medium_results.md` không bị ảnh hưởng. Sau khi chạy lại, không còn episode lỗi hạ tầng nào trong `results/medium_luna/`.

Tiến trình B3 AppWorld treo ở bước thoát sau khi đã ghi xong kết quả (chỉ còn 1 luồng, chiếm CPU), nên phải kill thủ công. Vì vậy `/root/bench/luna_appworld.out` ghi "FAILED b3", nhưng kết quả trong `baseline_runs.jsonl` đã đầy đủ. Tôi chưa tìm ra nguyên nhân; nhiều khả năng do phần dọn dẹp server AppWorld.

Ghi chú nhỏ, chưa sửa vì không ảnh hưởng: `baselines/b3_memo.py` vẫn ghi `MODEL = "inclusionai/ling-3.0-flash"`, nhưng `ChatShim` bỏ qua tham số model nên mọi lệnh gọi đều đi tới model cấu hình trong `.env`.

## 5. Dữ liệu

- `results/medium_luna/*.jsonl`: bản ghi từng episode (H0 train/val/test; B1/B2/B3 tiến hóa và test).
- `results/medium_luna/baseline_runs.jsonl`: dòng tóm tắt mỗi baseline. Với ALFWorld, dòng cuối là sau khi chạy lại các episode lỗi (`redo_test_errors`).
- `results/medium_luna/runs/<method>/<bench>/`: workspace tiến hóa (log, candidate, bundle, bank).
- `results/medium_luna/logs/`: log từng tiến trình, gồm cả `alfworld_<method>_redo.log`.
- Trajectory và thư mục `runs/` lớn không được commit (gitignore), giống lần chạy ling.

## 6. B4 – repertoire cơ chế có cổng kiểm định (ý tưởng v2, `baselines/b4_repertoire.py`)

Cùng model luna, cùng protocol medium (5 vòng, 50 train × 3 roll của H0, 30 val, 100/99 task test), cùng bản ghi H0 dùng chung.
B4 thêm các cơ chế khai báo `precondition -> action` (guidance / inject / annotate_obs / reject_finish) vào vòng ReAct của H0;
mỗi vòng: gắn nhãn failure mode từ tín hiệu hành vi → blind/hindsight report → đề xuất 2 nhánh (structural + guidance)
→ cổng khái quát hóa (lint) → sàng lọc từng ứng viên trên 10 task mục tiêu + 6 task "an toàn" (ghép cặp với H0)
→ gộp R³ và kiểm định trên val. Thiết kế: `docs/idea_v2.md`.

| Benchmark (test) | H0 | B1 | B2 | B3 | **B4** | B4 vs H0 (thắng/thua, sign test) | B4 vs B1 |
|---|---|---|---|---|---|---|---|
| BrowseComp-Plus acc (100) | 24 | 28 | 23 | 21 | **33** | +13/−4, p = 0,05 | +11/−6, p = 0,33 |
| AppWorld TGC (99) | 74,7 | **77,8** | 74,7 | 75,8 | 71,7 | +4/−7, p = 0,55 | +5/−11, p = 0,21 |

Chi phí: luna qua 9router miễn phí ($0). B4 dùng nhiều episode hơn B1 (BCP 410, AppWorld 469 episode tiến hóa + test),
vì mỗi ứng viên được sàng lọc riêng trên 16 task train.

**BrowseComp-Plus.** Bộ cuối {m1, m2} được chọn ngay vòng 1 (val 0,13 → 0,43). m1 là `reject_finish` khi câu trả lời
mang tính "không xác định được" mà vẫn còn bước (kích hoạt ở 70/100 task test); m2 là guidance về chiến lược tìm kiếm.
Đây đúng là failure mode chính của H0 trên luna (75% câu trả lời bị hedge, không câu hedge nào đúng). Vòng 2–5 đều nhắm
"early_stop"; vài ứng viên qua sàng lọc nhưng không cải thiện val nên không được gộp. Đây là kết quả tốt nhất trên BCP
và là cải thiện duy nhất so với H0 có ý nghĩa thống kê (p = 0,05).

**AppWorld.** Bộ cuối {m1 annotate_obs khi observation dài, m2 guidance kiểm tra đầy đủ trước khi kết thúc,
m6 guidance dùng ít tool call nhất}. Val tăng 0,70 → 0,80 → 0,833 nhưng test giảm 3 điểm so với H0 (không có ý nghĩa thống kê).
Phân tích pool (`runs/b4/appworld/pool.json`):
- Cổng "không gây hại" quá lỏng: m2 được nhận dù dS = −0,167 trên task an toàn (ngưỡng hiện tại cho phép tổng −1 trên 6 task);
  m7, m10 cũng có dS âm. Trên AppWorld H0 đã giải 75%, nên tác hại lên task dễ quan trọng hơn lợi ích trên task khó.
- Val 30 task quá nhỏ cho chênh lệch 1–4 task; chọn theo `C.better` (chỉ cần lớn hơn) nên dễ overfit val.
  Đây cũng là vấn đề chung của B1–B3 (đã ghi ở mục trên), nhưng B4 gộp tới 3 cơ chế.
- Hai guidance m2, m6 kích hoạt ở mọi task (precondition True), tức là thay đổi toàn cục, đúng loại thay đổi mà
  ý tưởng v2 khuyên hạn chế.

**Đề xuất sửa (khái quát, chưa chạy lại):** (1) cổng an toàn chặt hơn: loại ứng viên nếu dS < 0 (hoặc LCB của dS < 0),
nhất là với guidance; (2) chỉ gộp khi val tăng ≥ 2 task hoặc LCB ghép cặp > 0, thay cho "lớn hơn"; (3) với benchmark mà H0
đã mạnh, ưu tiên cơ chế có precondition hẹp thay cho guidance toàn cục; (4) tăng số task an toàn khi sàng lọc.

**Lỗi pipeline phát hiện khi chạy debug** (đã sửa): `Recorder.note()` trùng tham số `kind` khi log cơ chế kích hoạt
(đổi thành `mkind`); container khởi động lại làm mất pyserini/pyjnius và appworld (cài lại; adapter BCP tìm fatjar
cả trong `dist-packages`; AppWorld chạy bằng venv Python 3.12 vì SQLAlchemy cũ không build trên Python 3.13);
chế độ `--debug` giờ chỉ chạy 1 vòng. Calibration: blind confidence của luna không phân biệt được run đúng/sai
(BCP: 0,35 với run đúng, 0,43 với run sai) nên chỉ được ghi lại, không dùng làm tín hiệu chọn.

## 7. B4 v2 – cổng chặt hơn (chạy lại cả hai benchmark)

Thay đổi so với v1 (đều là nguyên tắc chung, `baselines/b4_repertoire.py`):
1. **Ngân sách gây hại theo phạm vi tác động:** cơ chế luôn bật (guidance hoặc precondition `True`) không được làm hỏng
   task an toàn nào; cơ chế có điều kiện được phép hỏng tối đa 1 (nhiễu). Số task an toàn khi sàng lọc 6 → 10.
2. **Gộp theo biên ghép cặp trên val:** số task thắng − số task thua so với bộ hiện tại ≥ 2, thay cho "val cao hơn".
3. Proposer được dặn ưu tiên precondition hẹp; guidance chỉ dùng cho lời khuyên không viết được thành điều kiện.

Kết quả v1 giữ ở `results/medium_luna/b4v1_*.jsonl`, `runs/b4v1/`; v2 ở `b4_*.jsonl`, `runs/b4/`.

| Test (luna) | H0 | B1 | B2 | B3 | B4 v1 | **B4 v2** | v2 vs H0 | v2 vs B1 | v2 vs v1 |
|---|---|---|---|---|---|---|---|---|---|
| BrowseComp-Plus acc (100) | 24 | 28 | 23 | 21 | **33** | 28 | +9/−5, p = 0,42 | +7/−7 | +6/−11, p = 0,33 |
| AppWorld TGC (99) | 74,7 | 77,8 | 74,7 | 75,8 | 71,7 | **78,8** | +9/−5, p = 0,42 | +6/−5 | +12/−5, p = 0,14 |

- **AppWorld:** bộ cuối chỉ còn **một** cơ chế có điều kiện: m3 `inject` khi `n_errors >= 3 and steps_left > 1`
  (nhắc dùng chi tiết lỗi để sửa cách làm và tiếp tục; kích hoạt ở 87/99 task test). Các guidance luôn bật bị cổng mới
  loại vì làm hỏng task H0 luôn giải (m4) hoặc không thắng đủ trên val. Test từ 71,7 (v1) lên 78,8, cao nhất trong
  các phương pháp, và không còn bị overfit val (val 0,767 ≈ test 0,788).
- **BrowseComp-Plus:** cả v1 và v2 đều chọn {reject_finish khi trả lời hedge, guidance tìm kiếm} ở vòng 1 và không gộp
  thêm gì; v2 đạt 28 thay vì 33. Cổng mới không ảnh hưởng vòng 1 (cả hai đều qua), nên chênh lệch đến từ cách proposer
  diễn đạt cơ chế và nhiễu (+6/−11, p = 0,33).
- Không có khác biệt nào có ý nghĩa thống kê ở mức 0,05 với 100 task; B4 v2 là phương pháp duy nhất không thua H0 trên
  cả hai benchmark và đứng đầu/ngang đầu ở cả hai.

**Nhận xét về ý tưởng.** (1) Cơ chế có điều kiện hẹp tổng quát tốt hơn guidance toàn cục: lợi ích nằm ở các episode mà
precondition đúng, còn các episode khác gần như không bị đụng tới. (2) Với model mạnh trên benchmark mà H0 đã cao, rủi ro
chính là làm hỏng task dễ, nên ngân sách gây hại phải phụ thuộc phạm vi kích hoạt. (3) Val 30 task là nút thắt: biến
động giữa hai lần chạy cùng cấu hình (BCP 33 vs 28) cỡ bằng hiệu ứng cần đo; muốn kết luận chắc cần nhiều seed hoặc val lớn hơn.

## 8. B4 v3 (sàng lọc cận biên, đóng băng mode, dừng sớm, chọn lại 2 lượt val)

| | BCP acc | AppWorld TGC |
|---|---|---|
| H0 | 24 | 74.7 |
| B1 | 28 | 77.8 |
| B4 v1 | 33 | 71.7 |
| B4 v2 | 28 | 78.8 |
| **B4 v3** | **29** | **80.8** |

- Ghép cặp trên test, v3 so với H0: AppWorld 8 thắng / 2 thua (sign test p = 0.11); BCP 12/7 (p = 0.36). So với v2: AppWorld 7/5, BCP 7/6.
- Bộ cuối mỗi benchmark là 1 cơ chế có điều kiện:
  - AppWorld: `inject` khi `n_errors >= 1 and err_streak == 0 and step_frac < 0.5 and steps_left > 2`, tức là gợi ý khôi phục lỗi khi còn nhiều ngân sách. Cơ chế kích hoạt trên 99/99 task test.
  - BCP: `reject_finish` khi câu trả lời né tránh, đã search ít nhất 3 lần và còn bước. Kích hoạt trên 66/100 task.
- Dừng sớm: BCP dừng sau vòng 3, AppWorld sau vòng 4. Chi phí ngoài test: BCP 268 episode (v2: 290). AppWorld 390 episode (v2: 320) do phải chạy lại bộ mới trên train để làm mốc so sánh và chạy val lượt 2.
- Chọn lại cuối: ở cả hai benchmark, bộ hai cơ chế không vượt được bộ một cơ chế qua hai lượt val (AppWorld −2, BCP +1), nên bộ một cơ chế được giữ.
- So sánh kích hoạt / không kích hoạt bị lệch do chọn mẫu: m1 trên BCP chỉ kích hoạt ở task khó (8/66 đúng so với 21/34). Chỉ số này cần được so với H0 trên cùng task trước khi dùng làm bằng chứng.
- Hạn chế: mỗi phiên bản mới chạy 1 seed, và chưa có kết quả nào đạt mức có ý nghĩa thống kê.

## 9. B4 v3, 2 seed (thêm `MIN_ROUNDS = 3`)

Lần chạy seed 1 đầu tiên (`b4s1a_*`) dừng sau vòng 2 mà không gộp được cơ chế nào, nên test chỉ là H0 chạy lại: BCP 26, AppWorld 77,8. Lần này cho thấy chạy lại H0 đã lệch 2–3 điểm chỉ do nhiễu. Đã thêm luật phải chạy ít nhất 3 vòng mới được dừng sớm, rồi chạy lại seed 1.

| | H0 | seed 0 | seed 1 | Thắng/thua so với H0, gộp 2 seed |
|---|---|---|---|---|
| BCP | 24 | 29 | 28 | 22 / 13 (p = 0,18) |
| AppWorld TGC | 74,7 | 80,8 | 81,8 | 17 / 4 (p = 0,007) |

- Hai seed độc lập tìm ra **cùng loại cơ chế**:
  - AppWorld: `inject` khi đã có nhiều lỗi tool (gợi ý khôi phục, kiểm tra việc còn lại).
  - BCP: `reject_finish` khi câu trả lời né tránh mà vẫn còn bước.
  Precondition khác nhau về ngưỡng nhưng cùng nguyên tắc. Đây là bằng chứng cơ chế tìm được tổng quát, không phải may rủi.
- So với H0 trên chính các task có cơ chế kích hoạt (seed 1): AppWorld 7 thắng / 1 thua trên 80 task, BCP 4 thắng / 2 thua trên 65 task. Phép so kích hoạt / không kích hoạt thô cho kết quả ngược (BCP 4/65 so với 24/35), vì cơ chế chủ yếu kích hoạt trên task khó.
- Lưu ý về p-value: hai seed dùng chung kết quả H0 trên test nên không hoàn toàn độc lập.

## 10. B4 v3 so với B1, mỗi bên 2 seed

| | H0 | B1 (seed 0 / 1) | B4 v3 (seed 0 / 1) | B4 so với B1, ghép theo seed (thắng/thua) |
|---|---|---|---|---|
| AppWorld TGC | 74,7 | 77,8 / 77,8 | 80,8 / 81,8 | 13 / 6 (p = 0,17) |
| BCP | 24 | 28 / 19 | 29 / 28 | 20 / 10 (p = 0,10) |
| Gộp 2 benchmark | | | | 33 / 16 (p = 0,02) |

- B4 cao hơn B1 trên cả 4 cặp (benchmark × seed). Riêng từng benchmark thì chưa có ý nghĩa thống kê, nhưng gộp lại có (p = 0,02).
- B4 ổn định hơn: trên BCP, B1 dao động 28 → 19 giữa hai seed, còn B4 chỉ 29 → 28.

## 11. Ablation v3 vs v4 (mode do LLM tìm + graph), BCP, seed 0

Chạy lại cả hai cấu hình cùng seed, cùng H0 luna (`scripts/run_b4_cmp.py`, tag `b4v3cmp` / `b4v4cmp`).

| cấu hình | mode được chọn | bộ cuối | val | test |
|---|---|---|---|---|
| H0 | – | – | – | 24% |
| v3 (`B4_LLM_MODES=0`) | `early_stop` (luật) | m3: `reject_finish` khi `is_finish and answer_hedged and n('search') >= 3 and steps_left > 1` | 0.267 | 24% |
| v4 (`B4_LLM_MODES=1`) | `weak_search_abandonment` (LLM gom cụm) | m2: `guidance` luôn bật, "đổi manh mối khi kết quả lặp/không liên quan" | 0.200 | 23% |

Ghép cặp trên 100 task test: v4 vs H0 7W/8L, v3 vs H0 8W/8L, v4 vs v3 8W/9L (sign test p=1.0 cả ba).

**Nhận xét**
- Không cấu hình nào hơn H0 ở lần chạy này. Lần chạy v3 seed 0 trước (§8) đạt 29% với một cơ chế cùng loại; chênh lệch giữa hai lần chạy cùng cấu hình (24% vs 29%) lớn hơn chênh lệch v3/v4, nên trên BCP kết quả 1 seed không đủ để so v3 với v4.
- Mode do LLM tìm ra cụ thể và dễ hiểu hơn (`weak_search_abandonment` 9 run, `unsupported_candidate_commitment` 5 run, mode sau được đánh dấu không sửa được bằng harness), nhưng proposer v4 vẫn đề xuất cùng loại cơ chế như v3. Ứng viên `inject` của v4 vòng 1 không kích hoạt lần nào (precondition quá hẹp) → cần P3 (precondition hai tầng).
- Val 30 task không phân biệt được: m2 vào bộ với dT=+0.067 trên sàng lọc nhưng test không đổi.
- Việc cần làm tiếp: chạy thêm seed (≥2) cho cả hai, và chạy AppWorld, trước khi kết luận về P1/P2.

## 12. B4 v5 (precondition hai tầng, kiểm tra trước bằng replay, tính điểm trên task có kích hoạt), BCP, 2 seed

**Thay đổi so với v4** (nhánh `claude-2/b4-v4-improve`; tắt bằng `B4_V5=0 B4_LLM_CHECK=0`):
- **Precondition hai tầng (idea_v3 P3):** cơ chế có thể kèm `llm_check`, một câu hỏi yes/no chỉ được hỏi khi tầng tín hiệu đúng, tối đa 3 lần mỗi episode.
- **Kiểm tra trước bằng replay:** trước khi sàng lọc, precondition được chạy lại trên trajectory đã lưu của harness hiện tại.
  - Đếm số run thất bại mục tiêu và số run thành công mà nó sẽ kích hoạt.
  - Nếu dự đoán là 0, proposer được sửa 1 lần. Vẫn 0 thì loại, không tốn episode.
- **Tính điểm chỉ trên task có kích hoạt:** cơ chế có cổng không đổi gì cho tới khi kích hoạt. Vì vậy dT/dS khi sàng lọc và margin khi gộp trên val chỉ tính trên task mà cơ chế kích hoạt; task không kích hoạt chỉ là nhiễu.

**Thiết lập**
- H0 mới cho train/val (`results/medium_luna5`, cùng `h0_hash` `7afc5eefa6e3`): train 19,3%, val 26,7%.
- H0 test lấy lại từ `medium_luna` (24%).
- Bốn run song song qua `scripts/run_b4_cmp.py`, mỗi run 1 tag:
  - v4: `b4v4c` (seed 0), `b4v4cs1` (seed 1);
  - v5: `b4v5` (seed 0), `b4v5s1` (seed 1).

| run | bộ cuối | val | test | vs H0 (ghép cặp) | task kích hoạt: W/L | task không kích hoạt: W/L |
|---|---|---|---|---|---|---|
| H0 | – | 0.267 | 24% | – | – | – |
| v4 s0 | (rỗng, dừng sau vòng 3) | 0.267 | 18% | 5W/11L | – | 5W/11L |
| v4 s1 | (rỗng; m3, m4 qua sàng lọc nhưng thua trên val) | 0.267 | 23% | 9W/10L | – | 9W/10L |
| v5 s0 | (rỗng; m6 qua sàng lọc nhưng thua trên val) | 0.267 | 27% | 8W/5L | – | 8W/5L |
| v5 s1 | m1: `reject_finish` khi `is_finish and answer_hedged and n('search') >= 2 and steps_left > 0` | 0.367 | **33%** | 14W/5L (p=0.06) | 61 task: 5W/3L (p=0.73) | 39 task: 9W/2L |

Bảng do `python scripts/b4_paired.py results/medium_luna5 browsecomp_plus b4v4c b4v4cs1 b4v5 b4v5s1` sinh ra.

**Nhận xét**
- **Nhiễu test của BCP rất lớn.** Ba run có bộ rỗng dùng đúng harness H0 nhưng được 18%, 23% và 27% (H0 gốc 24%). Hai run cùng harness có thể chênh 4W/13L (p=0.05).
  - Hệ quả: một run 1 seed vượt H0 vài điểm không chứng minh được gì.
  - Từ nay nên báo cáo kèm cột tách task có/không kích hoạt.
- **33% của v5 s1 phần lớn không do m1.**
  - Trên 39 task m1 không kích hoạt, episode giống H0 trừ nhiễu lấy mẫu, nhưng vẫn được 9W/2L.
  - Trên 61 task m1 kích hoạt, chỉ được 5W/3L.
  - Hiệu ứng có thể quy cho m1 là khoảng +2 task/100, chưa có ý nghĩa thống kê.
- **Cơ chế được chọn ổn định qua các lần chạy:** `reject_finish` khi trả lời lấp lửng sau vài lần search.
  - Cùng loại với v3 (§8, §11), v4 s1 (m3) và v5 s0 (m3).
  - Mode do LLM gom cụm cũng ổn định: `weak_search_abandonment` / `unproductive_search_abandonment`.
- **Kiểm tra trước bằng replay hoạt động đúng.**
  - v5 s0 m5 (`inject` khi `steps_left == 1 and n_actions == 0`) được dự đoán kích hoạt 0/121, vẫn 0 sau khi sửa, nên bị loại mà không tốn episode sàng lọc.
  - Với v4, loại lỗi này chỉ lộ ra sau khi đã chạy xong sàng lọc ("never fired", v4 s1 m5).
  - Dự đoán khớp thực tế: m1 của v5 s1 dự đoán 31/35 run mục tiêu, 0/24 run thành công; khi sàng lọc kích hoạt 10/10 task mục tiêu, 0 task an toàn.
- **`llm_check` ít được proposer dùng:** 1/12 ứng viên v5 (v5 s0 m1).
  - Ứng viên đó hỏi 18 lần (12 YES, 6 NO). Tầng 1 một mình được dự đoán kích hoạt trên 13/24 run thành công (54%); khi sàng lọc, có thêm tầng 2 thì chỉ kích hoạt trên 2/8 task an toàn được lấy mẫu.
  - Nhưng vẫn không cải thiện task mục tiêu. Chưa đủ dữ liệu để đánh giá P3.
- **Guidance luôn bật** (tầng 1 = `True`, 12 ứng viên ở 4 run):
  - 9 bị loại khi sàng lọc, trong đó 6 vì làm hỏng task H0 luôn giải được;
  - 3 qua sàng lọc nhưng không vào bộ cuối (thua trên val).
- **Replay còn sửa được precondition:** v5 s1 m5 (`inject`) được proposer sửa sau kiểm tra trước, rồi qua sàng lọc (dT=+0.1, nhưng dS=−0.167), và không vào bộ cuối.
- **Chi phí:** qua 9router (Codex OAuth, `cx/gpt-6-luna`) các lời gọi được ghi `unpriced_gateway` ($0).

**Việc tiếp theo**
- Tăng số seed hoặc dùng 2 lần lặp test cho mỗi run để giảm nhiễu trước khi so v4/v5.
- Báo cáo test theo cột có/không kích hoạt.
- Khuyến khích proposer dùng `llm_check` cho `inject` (đang ít được chọn).
- Chạy AppWorld (cần `aw-venv` Python 3.12 và dữ liệu appworld).

## 13. B4 v7 (sửa thành phần bằng code + rẽ nhánh tại điểm phân kỳ + LLM tham gia duyệt), BCP, seed 0

Run `b4v7d` (`results/medium_luna5/b4v7d_browsecomp_plus.jsonl`, log `results/medium_luna5/logs/b4v7d.log`).
Khác v5/v6: ứng viên không còn là luật `precondition -> inject/reject` mà là **một variant code mới của một slot**
(`tool_policy`, `context_mgmt`, `verifier`, `agent_loop`) kèm giả thuyết hành vi đo được. Precondition không do
proposer khai mà được **đo**: phát lại run đã lưu dưới harness mới, bước đầu tiên request khác đi là điểm rẽ nhánh
(`baselines/b4_diff.py`). Không có prompt/hook được chèn.

**Quy trình mỗi vòng** (`baselines/b4_comp.py`): 5 giả thuyết → code cho 3 ứng viên → cổng (tĩnh, tổng quát hoá,
phát lại khô phải chạm ≥ 1 run; 2 lần viết) → thăm dò hành vi (16 nhánh) → sàng lọc kết quả (64 nhánh) → 3 phiếu LLM
duyệt (adopt/reject/revise, lợi ích = thành công hoặc hiệu quả) → xác nhận trên val (3 lần lặp) → gộp tối đa 1 ứng viên.

**Kết quả test (100 task)**

| Hệ | Test | So với H0 (từng task) |
|---|---|---|
| H0 | 24% | – |
| B1 | 28% | +10 / −6, p = 0.45 |
| B2 | 23% | – |
| B3 | 21% | – |
| **B4 v7, chạy lại toàn bộ** | **33%** | **+15 / −6**, sign test hai phía p ≈ 0.08 |
| B4 v7, ước lượng rẽ nhánh (k = 2) | 36% | task +20 / −5 (p = 0.002); nhánh 29W / 5L trên 200 |

- Hai cách đo cùng hướng; lần chạy lại toàn bộ là một mẫu độc lập (33%), ước lượng rẽ nhánh là trung bình 2 lần (35%, 37%).
- Chi phí: 166k token và 15.7 bước mỗi task, so với 24k token và 5.6 bước của H0 (khoảng 7 lần token).
- Mới 1 seed. Chưa đủ để khẳng định hơn B1 một cách có ý nghĩa thống kê.

**Harness cuối: 4 sửa đổi do pipeline tự tìm**

| Vòng | Ứng viên | Slot | Tác dụng đo được | Train (nhánh) | Val |
|---|---|---|---|---|---|
| 1 | c2 `delay_early_finish` | tool_policy | ẩn finish tới khi đã dùng 2 tool khác nhau; n_actions 4.4 → 13.7 | 4W / 0L của 64 | 4W / 2L của 90 |
| 2 | c5 `compact_old_observations` | context_mgmt | token 289k → 131k (gộp vì hiệu quả) | 5W / 0L của 64 | 5W / 1L của 90 |
| 3 | c9 `dedupe_old_results` | context_mgmt | token 209k → 83k trên run bị chạm (cover 0.1) | 0W / 0L của 30 | 1W / 0L |
| 5 | c20 `cap_unexecuted_call_waste` | agent_loop | bước mất vào lời gọi không được thực thi 6.3 → 0 | 4W / 0L của 64 | đồng ý |

Ước lượng train 19.3% → 30.7%; val in ra 30.0% (chỉ dùng nhánh k = 0, xem "Hạn chế").

**20 ứng viên qua 5 vòng**
- 4 được gộp (bảng trên).
- 4 bị loại dù hành vi đổi đúng dự đoán: c3 (hội đồng từ chối: 2W/0L không đủ tin, chi phí tăng); c15 rút gọn kết
  quả search (3W/5L); c18 và c19 cho finish sớm hơn (0W/7L và 1W/4L trên 40).
- 12 hỏng ở code: không dựng được, không chạm run nào (dead code), hoặc không gây ra hành vi dự đoán.

**Bài học**
- **Rẽ nhánh loại được sửa đổi "hợp lý nhưng có hại".** c18/c19 làm đúng điều dự đoán nhưng thua rõ; nghĩa là việc c2
  buộc tìm thêm trước khi trả lời có ích thật, dù nó để 78/150 run train kết thúc không có câu trả lời.
- **Facts đưa cho proposer phải đúng.** Bản đầu của `_endings` nói các run không trả lời "dừng trước ngân sách bước";
  thực ra cả 78 run dùng hết ngân sách, mất trung vị 6 bước vào lời gọi finish bị từ chối. Bốn ứng viên agent_loop
  (c6, c10, c14, c16) nhắm sai và chết. Sau khi sửa facts (`loop_frac`, `unexecuted_calls`), vòng 5 đề xuất ngay c18–c20
  và c20 được gộp.
- **Implementer cần thấy hình dạng dữ liệu thật**, không phải nội dung: cấu trúc kết quả tool (`obs_shapes`), dạng
  câu trả lời không kèm tool call (`reply_shapes`), code của các variant đã gộp ở slot khác. Thiếu chúng thì code đoán
  tên field / thẻ markup và thành dead code (c8, c14).
- **Các sửa đổi trong lúc chạy đều là sửa pipeline tổng quát** (prompt implementer, facts, cache), không có ID task,
  tên tool hay nội dung benchmark. Tuy vậy chúng được thêm giữa run sau khi xem lỗi, và c14 được cho viết lại hai lần;
  một seed mới chạy từ đầu bằng pipeline cuối mới là phép đo sạch.

**Hạn chế đã biết**
- Điểm val in sau khi gộp chỉ dùng nhánh k = 0 của mỗi run val (quyết định gộp thì dùng cả 3).
- 60% ứng viên hỏng ở khâu viết code: nút thắt hiện tại là implementer, không phải proposer hay khâu đánh giá.
- Chi phí token tăng khoảng 7 lần so với H0; chưa có ràng buộc chi phí trong tiêu chí gộp theo "thành công".

**Hạ tầng thêm trong đợt này**
- Resume: cache tuần tự các lời gọi `b4:` (đuôi lệch được cắt khỏi file), nhánh đã chạy đọc lại từ jsonl, kết quả phát
  lại khô được lưu theo hash code của hai harness (resume từ ~80 phút còn vài phút).

## 14. B4 v7, seed 1 chạy sạch từ đầu (`b4v7e`), BCP

Chạy bằng pipeline cuối cùng, không sửa gì giữa chừng (chỉ resume sau giới hạn 2 giờ của tác vụ nền). Cùng H0, cùng giao thức MEDIUM.

| Run | Sửa đổi được gộp | Test (chạy lại toàn bộ) | So với H0 từng task | Ước lượng rẽ nhánh (k = 2) | Token / task | Bước / task |
|---|---|---|---|---|---|---|
| H0 | – | 24% | – | – | 24k | 5.6 |
| v7 seed 0 (`b4v7d`) | 4 (c2, c5, c9, c20) | 33% | +15 / −6, p = 0.078 | 36%, task +20 / −5 | 166k | 15.7 |
| v7 seed 1 (`b4v7e`) | 1 (c3 `verifier/verify_answer_evidence`) | 32% | +12 / −4, p = 0.077 | 31%, task +12 / −3 (p = 0.018) | 151k | 10.9 |

- **Diễn biến seed 1:** vòng 1 gộp c3 (val 26.7%; trên đủ 3 nhánh 28.9%). Vòng 2 và 3 không nhận ứng viên nào (1 REFUTED, 3 DEAD CODE, 5 INEFFECTIVE; c2 SUPPORTED trên train nhưng không được chọn gộp), nên pipeline dừng sớm theo quy tắc "2 vòng không gộp". 10 ứng viên: 1 gộp.
- **Hai seed cho kết quả test gần nhau (33% và 32%) dù harness cuối khác nhau.** Điểm chung của hai harness là buộc agent làm việc lâu hơn trước khi chấp nhận câu trả lời (seed 0: hoãn kết thúc sớm; seed 1: kiểm tra bằng chứng của câu trả lời). 8 task sai ở H0 đều đúng ở cả hai seed.
- **Thống kê:** từng seed riêng chưa đạt p < 0.05 (≈ 0.08). Gộp hai seed theo task (trung bình 2 lần chạy so với 1 lần chạy H0): 19 task tốt hơn, 8 kém hơn, p = 0.052. So sánh này dùng chung một lần chạy H0 cho cả hai seed, và H0 từng dao động 18–27% giữa các lần chạy, nên kết luận hợp lý là "cải thiện khoảng 8 điểm, nhất quán qua 2 seed, chưa khẳng định chắc về thống kê".
- **Chi phí:** cả hai seed tốn gấp 6–7 lần token của H0.
- **Điểm yếu lộ rõ ở seed 1:** 9/10 ứng viên hỏng ở khâu code (không đổi hành vi hoặc đổi sai hướng), tức khâu viết code vẫn là chỗ nghẽn; và quy tắc dừng sớm cắt run sau 3 vòng.

## 15. B4 v7 + bản đồ nhân quả của sổ kết quả (`baselines/b4_graph.py`, `B4_CGRAPH=1`), BCP, seed 1 (`b4v7g`)

**Thêm gì.** Một view dẫn xuất từ `ledger.json` (không phải nguồn dữ liệu mới), dựng lại mỗi vòng, ghi ra `graph.json`, đưa vào prompt đề xuất giả thuyết:
- **A. hành vi → kết quả:** mỗi đặc trưng mà một sửa đổi làm thay đổi rõ, kèm thắng/thua gộp của các sửa đổi đã gây ra nó. Các đặc trưng do đúng cùng một tập sửa đổi gây ra được gộp thành một nút (thí nghiệm không tách được chúng).
- **B. ý tưởng còn mở:** giả thuyết mà hành vi dự đoán chưa từng được tạo ra (NOT BUILT, DEAD CODE, INEFFECTIVE), kèm lý do hỏng. Người viết code cũng nhận các lần hỏng trước của cùng hành vi.
- **C. tác dụng phụ của sửa đổi đã gộp:** thay đổi ngoài mục tiêu, còn tồn tại hay đã được sửa đổi sau đưa về.
- `B4_CGRAPH=0` cho lại pipeline cũ. Test: `tests/test_b4_graph.py` (4).

**Kết quả** (mọi thiết lập khác như §14):

| Run | Sửa đổi được gộp | Ứng viên vòng 2–3 tạo được hành vi dự đoán | Test (chạy lại toàn bộ) | So với H0 | Ước lượng rẽ nhánh | Token / task |
|---|---|---|---|---|---|---|
| H0 | – | – | 24% | – | – | 24k |
| seed 1, không graph (`b4v7e`) | c3 `verifier/verify_answer_evidence` (vòng 1) | 1 / 7 | 32% | +12 / −4 | 31% | 151k |
| seed 1, có graph (`b4v7g`) | c4 `agent_loop/inspect_before_finish` (vòng 1) | 1 / 10 | 22% | +7 / −9 | 26% (task +3 / −0) | 54k |

**Đọc kết quả**
- **Lượt chạy này không cho thấy graph có ích, và cũng không đo được graph có hại trên test.** Khác biệt test (32% so với 22%) đến từ vòng 1, khi sổ còn rỗng nên hai cấu hình giống hệt nhau: hai lượt chạy gộp hai sửa đổi khác nhau, và c4 yếu hơn hẳn (train 2 thắng / 0 thua trên 64 nhánh, val 1 / 0). Đây là độ dao động giữa các lần chạy của chính pipeline, lớn hơn mọi hiệu ứng của graph.
- **Ở vòng 2–3, nơi graph có nội dung, tỉ lệ ứng viên hỏng ở code không đổi** (9/10 so với 6/7). Proposer có dùng graph (phân tích vòng 2 nhắc đúng hai hướng có lợi và tránh cách đã thất bại), nhưng chỗ nghẽn là bước viết code: 5 DEAD CODE, 2 NOT BUILT (ghi cứng tên tool), 4 INEFFECTIVE trên 14 ứng viên.
- **Tiêu chí gộp còn lỏng với lợi ích nhỏ:** c4 được gộp với tổng 3 thắng / 0 thua trên 121 nhánh train + val (p = 0.125, vừa qua ngưỡng 0.15); chạy lại toàn bộ trên test cho 7 thắng / 9 thua. Ước lượng rẽ nhánh (26%) và chạy lại toàn bộ (22%) chênh nhau 4 điểm, đúng cỡ nhiễu ±5 đã biết.
- **Hệ quả cho ba lượt v7:** test 33%, 32%, 22%. Kết luận "cải thiện khoảng 8 điểm, nhất quán" ở §14 phải hạ xuống: 2 trên 3 lượt hơn H0, 1 lượt không hơn; trung bình 29%.

## 16. B4 v7: vòng sửa code có phản hồi, tiêu chí gộp chặt hơn, đủ 5 vòng — BCP, seed 1 (`b4v7h`)

**Sửa gì** (`baselines/b4_comp.py`, test ở `tests/test_b4_build.py`)
- **Khâu viết code:** 4 lần thử thay vì 2 (`B4_IMPL_TRIES`); mỗi lần sửa được xem file trước và lý do bị loại. Sửa đổi "không đổi gì" được chạy lại trên 12 run dài nhất dưới line trace, báo hàm không được gọi và câu lệnh không bao giờ chạy (chỉ nhánh do chính sửa đổi thêm vào). Sửa lại vì hành vi không xuất hiện: kèm các hiệu ứng đo được và code trước.
- **Tiêu chí gộp vì tăng thành công:** val không thua ròng, và bằng chứng gộp train + val phải hơn ít nhất 3 thắng và qua sign test p ≤ 0.1 (`B4_MERGE_ALPHA`); bỏ ngoại lệ "fork cuối". Ngưỡng được chọn sau khi đã thấy c4 của `b4v7g` (3/0) không giúp gì trên test.
- **Xác nhận theo độ mạnh bằng chứng train**; sau một lần gộp, ứng viên đã được nhận ở slot khác được ghép lên harness mới và xác nhận tiếp (`B4_MULTI_MERGE`).
- **Bỏ dừng sớm** (`B4_EARLY_STOP=1` để bật lại).

**Kết quả** (seed 1, cùng H0, cùng model)

| Lượt | Gộp | Test chạy lại | So H0 từng bài | Ước lượng nhánh | Token/bài |
|---|---|---|---|---|---|
| H0 | – | 24% | – | – | 24k |
| `b4v7e` (không graph, dừng vòng 3) | c3 verifier | 32% | +12/−4 | 31% | 151k |
| `b4v7g` (graph, dừng vòng 3) | c4 agent_loop | 22% | +7/−9 | 26% | 54k |
| `b4v7h` (bản này, 5 vòng) | c9 context_mgmt (vì hiệu quả) | 21% | +4/−7 | 26.5%, bài +7/−4 | 18k |

**Khâu viết code** (ứng viên không qua được khâu code / tổng số)

| | NOT BUILT + DEAD CODE | Chạy được nhưng không gây hành vi | Đo được giả thuyết |
|---|---|---|---|
| `b4v7e` | 3/10 | 4/10 | 3/10 |
| `b4v7g` | 7/14 | 4/14 | 3/14 |
| `b4v7h` | 4/18 (vòng 1–4: 1/13) | 6/18 | 8/18 |

**Đọc kết quả**
- **Khâu viết code tốt lên rõ:** 8 trên 18 giả thuyết được đo thật (trước: 3). 3 DEAD CODE còn lại đều ở vòng 5 và ít nhất một cái (sửa lệnh gọi sai định dạng) có điều kiện không hề xảy ra trong các run đã lưu: lỗi của ý tưởng, không phải của code.
- **Nhưng không có sửa đổi nào làm tăng tỉ lệ đúng.** 5 giả thuyết bị bác (hành vi xuất hiện, thành công không tăng), 3 không kết luận được. Sửa đổi duy nhất được gộp (c9) là vì giảm token: test 21% so với 24% của H0 (+4/−7, trong vùng nhiễu), token/bài giảm 25%.
- **Tiêu chí gộp mới làm đúng việc:** không sửa đổi nào có lợi ích nhỏ lọt qua với lý do "tăng thành công".
- **Một lỗi cổng kiểm tra làm mất ứng viên đáng chú ý nhất.** c2 (verifier, hoãn chấp nhận câu trả lời còn do dự — cùng họ với c3 đã cho 32% ở `b4v7e`) bị loại 4 lần vì một regex dài 468 ký tự: người viết đã chia thành các đoạn ngắn nối liền nhau nhưng `ast` gộp lại thành một hằng. Đã sửa: mẫu truyền thẳng vào `re` không tính là văn bản hướng dẫn. Lượt `b4v7h` chạy với cổng còn lỗi.
- **Điều còn thiếu là ý tưởng tốt, không phải code chạy được.** Bốn lượt v7 cho test 33%, 32%, 22%, 21%; hai lượt tốt đều nhờ một sửa đổi ở verifier/kiểm chứng câu trả lời tìm thấy ở vòng 1–2. Pipeline chưa tìm lại được hướng đó một cách ổn định.

## 17. B4 v7 + kiểm tra tiền điều kiện trên run đã lưu — BCP, seed 1 (`b4v7i` dở dang, `b4v7j` đủ 5 vòng)

**Sửa gì** (`baselines/b4_comp.py`, `baselines/b4_diff.py`, `baselines/common.py`, test ở `tests/test_b4_build.py`)
- **Tiền điều kiện (`when`) cho mỗi giả thuyết** (`B4_WHEN`, `B4_WHEN_MIN`): người đề xuất phải viết một biểu thức trên các đặc trưng từng bước của trajectory (`STEP_FEATURES`: bước, kích thước kết quả, lỗi, gọi lặp, câu trả lời còn do dự, …) mô tả tình huống mà sửa đổi nhắm tới. Trước khi viết code, biểu thức được đo trên 150 run H0 train đã lưu; giả thuyết bị loại nếu tình huống xuất hiện ở dưới 5% số run. Người đề xuất được xem bảng tần suất nền của các đặc trưng (chia theo run đúng/sai).
- **Bốn bản sửa sau `b4v7i`** (commit 2fb393c): (1) luật "số dài" của cổng khái quát hoá nêu rõ hằng nào vi phạm và bỏ qua số đã có trong harness; (2) run thử offline có đủ câu trả lời giả cho sửa đổi kéo dài vòng lặp; (3) tách `no_call_replies` (model trả lời không gọi tool) khỏi `refused_calls` (finish bị từ chối); (4) **token của nhánh giờ tính cả phần phát lại** — trước đó nhánh chỉ tính token sau điểm rẽ, nên mọi so sánh token nhánh/gốc ở §13–§16 đều thiên về phía "tiết kiệm" (ví dụ c9 của `b4v7h`: val báo 27k→15.7k, test chạy lại thật là 24k→18k).

**Tần suất nền trên 150 run H0 train:** câu trả lời cuối còn do dự ở 88% run sai và 0% run đúng; không có lỗi tool, không có lệnh gọi lặp, không có run bỏ trả lời; run dùng 3–5 trên 25 bước.

**Kết quả**

| Lượt | Ứng viên | Gộp | Test chạy lại |
|---|---|---|---|
| H0 | – | – | 24% |
| `b4v7i` (tiền điều kiện, cổng cũ; bị dừng ở vòng 4 do giới hạn 2 giờ, chưa chấm test) | 12 | vòng 1: c2 verifier/từ chối finish còn do dự (train 5 thắng/0 thua trên 64 nhánh, val xác nhận; token/run trên nhánh bị chạm ~24k→250k) | – |
| `b4v7j` (tiền điều kiện + bốn bản sửa, chạy lại từ đầu) | 17 | **không gộp gì** | **24% (= H0)** |

`b4v7j` theo ứng viên: 8 INEFFECTIVE (code chạy nhưng không gây hành vi dự đoán), 3 INCONCLUSIVE, 1 REFUTED, 2 NOT CONFIRMED trên val (c8 giảm token; c13 3 thắng/0 thua train), 2 DEAD CODE, 1 NOT BUILT.

**Đọc kết quả**
- **Kiểm tra tiền điều kiện làm đúng một việc:** nó đưa đặc trưng phân biệt mạnh nhất (câu trả lời còn do dự: 88% run sai, 0% run đúng) ra trước mắt người đề xuất, và ở cả hai lượt ý tưởng verifier được đề xuất ngay vòng 1.
- **Nhưng nó không chọn giả thuyết theo độ phân biệt.** Ở `b4v7j`, 9/17 giả thuyết dùng tiền điều kiện luôn đúng (`result_chars > 8000` 7 lần, `step >= 1`, …): qua ngưỡng 5% nhưng không nói gì về run sai. Ngưỡng tối thiểu loại được ý tưởng "không bao giờ xảy ra", không loại được ý tưởng "lúc nào cũng xảy ra".
- **Cùng một ý tưởng, hai bản cài đặt, hai kết cục.** c2 ở `b4v7i` từ chối kiên trì (5 thắng/0 thua, tốn gấp 10 token); c2 ở `b4v7j` chỉ từ chối một lần và chỉ chạm 18 run trong khi tiền điều kiện đúng ở 106 run (1 thắng/0 thua trên 36 nhánh) → không kết luận được và bị bỏ. Pipeline đo được khoảng cách "tiền điều kiện đúng ở 106 run, code chạm 18" (`when_touched`) nhưng chưa dùng nó để yêu cầu viết lại.
- **Kết quả phụ thuộc may rủi của khâu viết code**, không ổn định qua các lượt: năm lượt v7 đủ vòng cho test 33%, 32%, 22%, 21%, 24%.
- **Việc nên làm tiếp (chưa làm):** (a) khi code chạm ít run hơn hẳn số run có tiền điều kiện, trả lại cho người viết sửa; (b) xếp hạng/ưu tiên giả thuyết theo độ phân biệt (tỉ lệ ở run sai trừ tỉ lệ ở run đúng), không chỉ ngưỡng tối thiểu; (c) không áp luật "số dài" lên chuỗi mô tả trong `reg.register` (model không bao giờ thấy chuỗi này; c11 mất vì nó).

## 18. B4 v7 + ba cải tiến sau §17 (viết lại khi sửa đổi chạm ít run, ưu tiên theo độ phân biệt, nới luật số dài) — BCP, seed 1 (`b4v7k`)

**Sửa gì** (`baselines/b4_comp.py`, test ở `tests/test_b4_build.py`, 15 test)
- **(a) Viết lại khi sửa đổi chạm quá ít run** (`B4_REACH_MIN`=0.5, `B4_REACH_TRIES`=2): sau khi code qua các cổng, số run đã lưu mà nó thật sự thay đổi được so với số run có tiền điều kiện. Nếu dưới một nửa, người viết nhận phản hồi "sửa đổi đúng nhưng hẹp: chạm X trên N run" và viết lại; bản chạm rộng nhất được giữ.
- **(b) Ưu tiên giả thuyết theo độ phân biệt** (`B4_WHEN_DISC`=0.2): độ phân biệt = tỉ lệ run sai có tình huống − tỉ lệ run đúng có tình huống. Giả thuyết có độ phân biệt ≥ 0.2 được viết code trước, ≤ −0.2 xếp cuối. Bảng tần suất nền cho người đề xuất nay ghi rõ hai tỉ lệ này.
- **(c) Luật "số dài"** bỏ qua chuỗi mô tả trong `reg.register(...)` (model không bao giờ thấy chuỗi này).
- **(d) Phát hiện trong lúc chạy thử:** bản viết lại của (a) vẫn chỉ chạm 11/150 run, vì người viết phải tự đoán pipeline đo "câu trả lời còn do dự" thế nào (regex của họ khớp 3 trên 37 câu mà pipeline đánh dấu). Đã thêm **định nghĩa cách đo của từng đặc trưng** vào prompt viết code và vào phản hồi "chạm ít". Lượt `b4v7k` chạy lại từ đầu với bản này.

**Kết quả theo vòng** (thắng/thua = số nhánh train đổi từ sai→đúng / đúng→sai, trên 64 nhánh)

| Vòng | Ứng viên | Kết cục |
|---|---|---|
| 1 | c1 tool_policy | INEFFECTIVE |
| 1 | **c2 verifier/reject_hedged_finish** — chạm 43% run, 6 thắng/0 thua (p=0.016), hành vi đúng dự đoán | **GỘP** (val xác nhận; train 23.3%, val 30.0%) |
| 1 | c3 agent_loop | DEAD CODE |
| 1 | **c4 context_mgmt/trim_long_history** — chạm 88% run, 5 thắng/0 thua (p=0.031), hành vi **ngược** dự đoán (token/run 23.8k→72.7k) | **GỘP** (val xác nhận; train 25.3%, val 33.3%) |
| 2 | c5 tool_policy (3/0), c6 context_mgmt, c7 agent_loop (2/0) | c5 không được val xác nhận; INEFFECTIVE; INCONCLUSIVE |
| 3 | c8 agent_loop (3/0), c9 context_mgmt (4/2), c10 tool_policy (0/0) | NOT CONFIRMED; INCONCLUSIVE; REFUTED |
| 4 | c11 tool_policy (0/0), c12 tool_policy (3/8), c13 agent_loop (0/4) | cả ba REFUTED |
| 5 | c14 agent_loop (2/0), c15 agent_loop (0/0) | INCONCLUSIVE; REFUTED |

**Test (100 bài)**

| | Test chạy lại | Thắng/thua theo bài so với H0 | Ước lượng nhánh | Token/bài | Bước/bài |
|---|---|---|---|---|---|
| H0 | 24% | – | – | 24k | 5.6 |
| `b4v7k` = H0 + c2 + c4 | **36%** | **+16/−4** (dấu, hai phía p=0.012) | 33.5%, bài +14/−2 (p=0.002) | **72k** | 14.5 |

**Đọc kết quả**
- **Đây là kết quả test cao nhất của v7** (các lượt đủ vòng trước: 33%, 32%, 22%, 21%, 24%), và là lượt đầu tiên mà ước lượng nhánh lẫn chạy lại đầy đủ đều khác H0 có ý nghĩa thống kê. H0 chạy lại dao động 18–27%, nên 36% nằm ngoài vùng nhiễu, nhưng vẫn chỉ là một seed.
- **Cải tiến (a)+(d) là thứ tạo khác biệt.** Cùng ý tưởng "từ chối câu trả lời còn do dự": `b4v7j` chạm 18 run và bị bỏ (1 thắng/0 thua); bản chạy thử `b4v7k` đầu chạm 11 run; sau khi người viết được cho biết cách đo, chạm 65 run, 6 thắng/0 thua, được gộp ngay vòng 1.
- **Cái giá: token gấp 3, số bước gấp 2.6.** Cả hai sửa đổi đều làm agent tìm kiếm lâu hơn thay vì bỏ cuộc sớm. c4 được đề xuất để *giảm* ngữ cảnh nhưng hành vi đo được là ngược lại (nhánh dài hơn); pipeline ghi nhận "hành vi KHÔNG như dự đoán" và vẫn gộp vì kết quả tăng ở cả train lẫn val. Tức là lợi ích của c4 không đến từ cơ chế mà giả thuyết nêu; phần đóng góp riêng của c4 so với "cho agent chạy lâu hơn" chưa được tách.
- **Chưa so với một H0 được ép chạy lâu tương đương.** H0 tự dừng ở ~5.6 bước trên ngân sách 25 bước, nên phần tăng không phải do nới ngân sách; nhưng một phép so cùng chi phí (ví dụ H0 với lời nhắc "tiếp tục tìm") là đối chứng còn thiếu.
- **(b) đưa ra tình huống mới nhưng chưa tình huống nào thắng:** sau khi c2+c4 được gộp, các đặc trưng mới xuất hiện (kết quả trùng lặp, chuỗi dài cùng một tool, run hết bước chưa trả lời: 21% run sai, 0% run đúng). Các ứng viên vòng 2–5 nhắm vào đó đều gây đúng hành vi nhưng không tăng thành công (5 REFUTED, 3 INCONCLUSIVE, 2 không được val xác nhận; 1 INEFFECTIVE).
- **Vận hành:** lượt này bị gián đoạn hai lần bởi giới hạn 2 giờ của tiến trình nền và một lần ~2.5 giờ do tài khoản model hết hạn mức; mỗi lần đều chạy tiếp từ điểm lưu (kết quả các vòng đã xong được phát lại, không chạy lại).

## 19. B4 v7 chạy một lượt trên nhiều benchmark — seed 0 (`b4v7l`)

Cùng code với §18 (không đổi pipeline), seed 0, giao thức MEDIUM. ALFWorld được bỏ khỏi lượt chạy giữa chừng theo yêu cầu.

**Tổng hợp**

| Benchmark | H0 (test) | B4 v7 (test) | Sửa đổi được gộp | Ghi chú |
|---|---|---|---|---|
| BrowseComp-Plus (100 bài) | 24% | **39%** | c1 verifier/reject_hedged_finish (vòng 1), c6 agent_loop/bound_no_call_retries (vòng 2) | đủ 5 vòng; token/bài 24k → 233k |
| AppWorld (99 bài) | 55.6% (55/99) | 55.6% (= H0) | không có | đủ 5 vòng, 21 ứng viên đều bị loại |
| ALFWorld (100 bài) | 91% | chưa có | không có (tới lúc dừng) | dừng ở vòng 3/5; 7 ứng viên đã chấm đều bị loại |

**BrowseComp-Plus — so từng bài trên test** (thắng/thua = số bài B4 đúng mà bên kia sai / ngược lại; kiểm định dấu hai phía)

| So với | Test | Token/bài | Thắng/thua | p |
|---|---|---|---|---|
| `b4v7l` | 39% | 233k | – | – |
| H0 (lượt này) | 24% | 24k | 17/2 | 0.0007 |
| B1 seed 0 | 28% | 49k | 14/3 | 0.013 |
| B1 seed 1 | 19% | 21k | 21/1 | <0.001 |
| B2 | 23% | 23k | 19/3 | 0.0009 |
| B3 | 21% | 39k | 20/2 | 0.0001 |

Ước lượng nhánh trên test: 35.5% (bài +16/−0), sửa đổi chạm 69/100 bài, toàn bộ ở cuối run (lúc agent định kết thúc).

Theo vòng: vòng 1 gộp c1 (chạm 71% run, 6 thắng/0 thua, p=0.016; val 30.0%); vòng 2 gộp c6 vì **tiết kiệm** chứ không vì đúng hơn (token nhánh 542k → 339k, 0 thắng/0 thua; val giữ 30.0%); vòng 3–5 không gộp gì (3 INEFFECTIVE; 1 REFUTED + 2 INEFFECTIVE; 2 DEAD CODE + 1 INEFFECTIVE).

**AppWorld** — vòng 1: 2 REFUTED, 1 DEAD CODE, 1 INEFFECTIVE; vòng 2: 3 INEFFECTIVE, 1 DEAD CODE, 1 NOT BUILT; vòng 3: 3 INEFFECTIVE, 1 DEAD CODE; vòng 4: 2 INEFFECTIVE, 1 REFUTED, 1 DEAD CODE; vòng 5: 2 INEFFECTIVE, 1 DEAD CODE, 1 HARMFUL. Tổng 21 ứng viên: 11 INEFFECTIVE, 5 DEAD CODE, 3 REFUTED, 1 HARMFUL, 1 NOT BUILT. Harness cuối = H0 nên test không chạy lại.

**Đọc kết quả**
- **BCP: cao nhất từ trước tới nay (39%), lần thứ hai liên tiếp thắng rõ H0 và cả B1–B3** (lượt trước 36%, seed 1). Cùng một ý tưởng thắng ở cả hai seed: không cho kết thúc bằng câu trả lời còn lấp lửng.
- **Nhưng đắt gấp ~10 lần token** (233k so với 24k; lượt trước 72k vì có gộp thêm sửa đổi cắt lịch sử). Số bước 5.6 → 14.0. Vẫn chưa có đối chứng "H0 bị ép tìm lâu tương đương", nên chưa tách được phần lợi do ý tưởng với phần lợi do tìm lâu hơn.
- **Lỗi đo ở bước chấm, cần sửa:** với c6, 12 nhánh thực ra là 6 nhánh lặp lại hai lần với số token giống hệt nhau (các lượt lặp k không độc lập khi model trả lời y hệt). p=0.0002 của "token giảm" vì thế bị thổi phồng; c6 được gộp trên bằng chứng yếu hơn con số báo ra. Cần gộp các nhánh trùng trước khi kiểm định.
- **AppWorld và ALFWorld: pipeline không tìm ra sửa đổi nào.** Ở AppWorld hơn nửa số ứng viên (11/21) chạy được nhưng không làm hành vi đổi theo hướng dự đoán, 5/21 là code không bao giờ được chạy tới. Tức là khâu "đề xuất + viết code" chưa khái quát sang benchmark có công cụ là API: các giả thuyết rút ra được trên BCP (kết thúc sớm, câu trả lời lấp lửng) không có tương ứng rõ ở đây. ALFWorld thì H0 đã 91% nên gần như không còn chỗ.
- **H0 AppWorld của lượt này thấp hơn hẳn lượt cũ: 55/99 so với 74/99** (`results/medium_luna/h0_appworld.jsonl`; theo bài: 24 bài chỉ lượt cũ đúng, 5 bài chỉ lượt mới đúng; train 91/150 so với 108/150). Cùng harness, cùng tên model; khác nhau ở môi trường AppWorld cài mới trong phiên này và thời điểm gọi model. Chưa rõ nguyên nhân. Vì vậy **không so được B4 lượt này với B1–B3 cũ trên AppWorld** (B1 77/99, B2 74/99, B3 75/99 đều đo trong môi trường cũ).
- **Vận hành:** một lần model hết hạn mức ~3 giờ khi chạy ba việc song song; nhiều lần chạm giới hạn 2 giờ của tiến trình nền, mỗi lần nối lại từ kết quả đã lưu.

## 20. Ba việc kiểm tra sau §19: H0 AppWorld tụt điểm, lỗi đếm trùng, đối chứng cùng chi phí

### 20.1 Vì sao H0 AppWorld tụt từ 74/99 xuống 55/99

**Kết luận: nguyên nhân nằm ở phía model đang được phục vụ (mức "suy nghĩ" trước khi trả lời), không phải môi trường AppWorld hay harness.**

| Giả thuyết | Cách kiểm tra | Kết quả |
|---|---|---|
| Môi trường AppWorld cài mới bị hỏng (lệch phiên bản thư viện) | `appworld verify tests`; `appworld verify tasks` (chạy lời giải mẫu) | 1553 + 138 bài tự kiểm tra đều qua; 147/147 lời giải mẫu đúng → **loại** |
| Chạy song song làm hỏng trạng thái | đọc mã | AppWorld luôn chạy tuần tự → **loại** |
| Harness khác | `h0_hash` | giống hệt → **loại** |
| Lỗi hạ tầng | đếm lỗi | 0 lỗi; các bài sai đều là "làm xong nhưng sai" → **loại** |
| Model trả lời khác trước | H0 trên 50 task train, ghim mức suy nghĩ `high` (`LLM_REASONING_EFFORT=high`, kết quả ở `results/medium_luna5_high/`) | **40/50**; mặc định hiện nay 30.3/50 (trung bình 3 lượt); lượt cũ 36.0/50 |

Harness không gửi mức suy nghĩ nào nên dùng mặc định của gateway. Cùng 50 task, chỉ đổi mức suy nghĩ đã chênh ~10 bài, lớn hơn cả khoảng tụt cần giải thích (~6 bài). Token mỗi lần gọi: cũ 6455, nay 6046, ghim `high` 7092 — lượt cũ nằm giữa hai mức hiện nay, đúng như điểm số. Tôi **không chứng minh được** chính xác mặc định đã đổi lúc nào (không còn trajectory cũ trong máy này); đây là giải thích khớp nhất với số liệu.

Hệ quả: (a) không so AppWorld chéo giữa `results/medium_luna/` và `results/medium_luna5/`; (b) so sánh trong cùng `medium_luna5` (B4 = H0 = 55/99) vẫn hợp lệ; (c) muốn kết quả lặp lại được thì nên ghim mức suy nghĩ khi chạy, thay vì để mặc định.

### 20.2 Sửa lỗi đếm trùng nhánh

Khi một sửa đổi chỉ làm run **kết thúc sớm hoặc cắt bớt** (không phát sinh lần gọi model mới), nhánh hoàn toàn do run đã lưu quyết định; chạy lặp nhánh đó (k = 0, 1, 2) cho ra đúng một kết quả, nhưng trước đây mỗi lần lặp được tính là một mẫu độc lập trong kiểm định dấu.

Sửa: `b4_branch.distinct()` chỉ giữ lần đầu của các nhánh lặp không gọi model; dùng trong `tally` (thắng/thua), `behaviour_shift` và `effects`. `b4_diff` ghi thêm cờ `live`; bản ghi cũ suy ra từ `tokens == tokens_replayed`. Nhánh lặp **có** gọi model vẫn tính riêng. Test mới: `tests/test_b4_branch.py::test_repeats_without_a_model_call_are_one_sample` (93 test qua).

Tính lại trên `b4v7l` (BCP): chỉ c6 bị ảnh hưởng — train 12 nhánh → 6 mẫu (p của "token giảm" 0.0002 → 0.016), val 6 nhánh → **2 mẫu**, không đủ ngưỡng xác nhận (cần chênh ≥ 3). **Với cách đếm đúng, c6 không được gộp.** c1 (sửa đổi tạo ra phần tăng điểm) không đổi: 6 thắng/0 thua trên 64 mẫu. Kết quả test 39% không đổi về bản chất vì c6 không thắng/thua bài nào, chỉ giảm token.

### 20.3 Đối chứng cùng chi phí trên BrowseComp-Plus

Đối chứng (`baselines/controls/min_steps_finish.py`, `scripts/run_control.py`): H0 + một verifier **từ chối mọi lần kết thúc trước bước N**, bất kể câu trả lời nói gì, với đúng câu nhắc trung tính mà c1 dùng. Nó không có "ý tưởng" nào về lúc nào cần tìm thêm; chỉ ép tìm lâu.

| Harness | Test | Bước/bài | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|
| H0 | 24% | 5.5 | 24k | 18/3 (p=0.001) |
| Đối chứng N=11 | 36% | 15.3 | 215k | 10/7 (p=0.63) |
| **B4 `b4v7l`** | **39%** | 14.0 | 233k | – |
| Đối chứng N=14 | 40% | 17.8 | 289k | 7/8 (p=1.0) |

Đối chứng N=11 so với H0: 15/3 (p=0.008); N=14 so với H0: 19/3 (p=0.001).

**Đọc kết quả:** phần tăng 24% → 39% của B4 trên BCP **gần như hoàn toàn do tìm lâu hơn**. Một luật mù "chưa đến bước N thì chưa được kết thúc" đạt 36–40% ở mức chi phí 215–289k token, kẹp hai bên điểm của B4 (39% ở 233k); không có khác biệt nào giữa B4 và hai đối chứng vượt nhiễu. Ý "chỉ ép tìm tiếp khi câu trả lời còn lấp lửng" của c1 không cho thấy lợi thế đo được so với ép mù ở cùng chi phí.

Điều này không phủ nhận việc pipeline tự tìm ra được một sửa đổi làm tăng điểm thật so với H0 và B1–B3; nhưng "tính mới" của sửa đổi đó yếu: nó tương đương một nút vặn ngân sách. Muốn chứng minh pipeline tìm ra ý tưởng thật sự thì từ nay mọi kết quả cần so với **đường đối chứng cùng chi phí** này, không chỉ với H0.

### 20.4 Ghim mức suy nghĩ: `cx/gpt-6-luna-low`

Đọc mã 9router (v0.5.111, phần Codex): mức suy nghĩ của luna được chọn theo thứ tự (1) `reasoning_effort` trong request, (2) **hậu tố tên model** `-none|-minimal|-low|-medium|-high|-xhigh` (gateway cắt hậu tố rồi gửi mức đó), (3) mặc định — với luna là **`medium`**. Với luna, `none`/`minimal` bị nâng thành `low`.

Kiểm tra bằng một câu tính nhẩm: `cx/gpt-6-luna` và `-medium`, `-high` trả lời đúng với ~90–100 token; `-low` trả lời ngay 5 token và sai. Nếu request có `reasoning_effort` thì nó thắng hậu tố.

Hệ quả:
- **Mọi kết quả trong `results/medium_luna5/` cho tới §20.3 chạy ở mặc định = `medium`.**
- Từ đây ghim **`LLM_MODEL=cx/gpt-6-luna-low`** trong `.env` (theo yêu cầu). Trường `model` của mỗi bản ghi sẽ mang hậu tố, nên phân biệt được với các lượt cũ.
- Harness và pipeline không gửi `reasoning_effort`; ngoại lệ duy nhất là lần thử lại khi câu trả lời rỗng (`fallback_no_reasoning`, gửi `none` → gateway đổi thành `low`), khớp với mức ghim. Không đặt `LLM_REASONING_EFFORT` (chỉ để chẩn đoán) vì nó sẽ thắng hậu tố.
- Kết quả ở `low` **không so được** với H0/B1–B3/B4 đã có (đều ở `medium`): cần chạy lại H0 ở `low` trước khi so bất cứ thứ gì.

## 21. Chạy lại một lượt ở mức suy nghĩ `low` (`cx/gpt-6-luna-low`), seed 0 (`b4v7m`)

Cùng code với §20 (gồm sửa lỗi đếm trùng §20.2), giao thức MEDIUM, kết quả ở `results/medium_luna5low/`. Chạy lại H0, B4 v7 và (trên BCP) hai đối chứng cùng chi phí của §20.3. ALFWorld đã bỏ khỏi benchmark; B1–B3 không chạy lại ở mức này. Mọi so sánh dưới đây là **trong cùng mức `low`**; không so chéo với các mục trước (mức `medium`).

### 21.1 BrowseComp-Plus

H0 ở `low`: train 8/50, 7/50, 8/50 (3 lượt), val 7/30, test 20/100 (ở `medium`: test 24/100).

| Harness | Test | Bước/bài | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|
| H0 | 20% | 5.7 | 26k | 15/2 (p=0.002) |
| Đối chứng N=11 | 32% | 16.1 | 237k | 8/7 (p=1.0) |
| **B4 `b4v7m`** | **33%** | 14.3 | 238k | – |
| Đối chứng N=14 | 35% | 17.9 | 287k | 9/11 (p=0.82) |

Đối chứng so với H0: N=11 14/2 (p=0.004), N=14 16/1 (p<0.001). Ước lượng nhánh trên test của B4: 29.5% (bài +15/−0), chạm 70/100 bài.

Theo vòng: vòng 1 gộp **c2** `agent_loop/defer_hedged_finish` và **c3** `verifier/hedge_verification` (mỗi cái 7 thắng/0 thua trên 64 nhánh, p=0.008; val 23.3% → 43.3%). Hai cái là **cùng một ý** đặt ở hai chỗ khác nhau: khi câu trả lời cuối còn lấp lửng ("không xác định được") mà còn bước thì không nhận, bắt tìm tiếp. Vòng 2–5 không gộp gì. Trong 16 ứng viên của vòng 2–5: 3 bị chặn ở cổng khái quát vì ghi cứng tên công cụ `search`, 1 không qua bước kiểm tra build; 3 là code không bao giờ chạy tới; 5 không làm hành vi đổi như dự đoán; 2 làm hành vi đổi nhưng điểm giảm; 1 làm hành vi đổi nhưng lợi quá nhỏ so với nhiễu (5 thắng/2 thua); 1 thắng 7/thua 2 trên train nhưng hành vi không đổi như dự đoán nên không được xác nhận.

**Đọc kết quả:** lặp lại đúng §20.3 ở mức suy nghĩ khác. B4 tìm lại đúng ý tưởng cũ (từ chối câu trả lời lấp lửng), thắng H0 rõ ràng, nhưng **không hơn một luật mù "chưa đến bước N thì chưa được nộp" ở cùng chi phí** (237k so với 238k token, 32% so với 33%). Cổng khái quát đã chặn đúng các sửa đổi ghi cứng tên công cụ.

### 21.2 AppWorld

H0 ở `low`: train 35/50, 27/50, 33/50 (3 lượt), val 21/30, test **47/99** (14.3 bước, 83k token mỗi bài). Ở `medium` (§19) test là 55/99.

B4 `b4v7m`: đủ 5 vòng, **không gộp sửa đổi nào**, harness cuối = H0, test 47/99 (= H0).

| Vòng | Ứng viên | Kết quả |
|---|---|---|
| 1 | c1 phá vòng lặp hành động, c2 giữ kết quả lớn, c3 thử lại khi model trả lời mà không gọi công cụ | c1 hành vi đổi nhưng điểm giảm (2/5); c2 không đổi hành vi; c3 thắng 7/thua 2 trên train, LLM duyệt "nhận", nhưng val 0/2 → không xác nhận |
| 2 | c4 giữ nguyên kết quả công cụ lớn, c5 bỏ kết quả trùng khỏi ngữ cảnh, c6 | c4 điểm giảm (3/11); c5 điểm giảm mạnh (0/25); c6 code không chạy tới |
| 3 | c7, c8, c9 | c7, c9 không đổi hành vi; c8 10/9 (nhiễu) |
| 4 | c10, c11 gắn nhãn lỗi gần nhất cạnh lời gọi gây lỗi, c12 | c11 hành vi đổi như dự đoán, 8/3 trên train, LLM duyệt "nhận", nhưng **trên val không có nhánh nào bị chạm** → không xác nhận; c12 12/8 (nhiễu), LLM duyệt "bỏ" vì tốn token hơn; c10 không đổi hành vi |
| 5 | c13–c16 | 2 code không chạy tới; 2 không đổi hành vi (0/3, 1/5) |

Tổng 16 ứng viên: 6 không đổi hành vi, 3 code không chạy tới, 3 hành vi đổi nhưng điểm giảm, 2 nhiễu, 2 có dấu hiệu tốt trên train nhưng không qua val.

**Đọc kết quả:**
- Giống §19 (mức `medium`): pipeline **không tìm được sửa đổi nào cho AppWorld**. Tín hiệu tốt nhất là c3 và c11, cả hai đều về **xử lý lỗi/phản hồi** (thử lại khi không có lời gọi công cụ; gắn lỗi vào đúng lời gọi gây ra nó), nhưng mẫu nhỏ và không lặp lại trên val.
- c5 là ví dụ pipeline đề xuất **ngược với bằng chứng quan sát** của chính nó (số liệu cho thấy run thành công dùng nhiều token hơn, điểm −0.69, mà ứng viên vẫn đi theo hướng giảm token) và bị bác mạnh (0/25). Khâu đề xuất nên chặn sớm những giả thuyết có điểm quan sát âm.
- Không có đối chứng cùng chi phí cho AppWorld, vì B4 = H0 nên không có gì để so.

### 21.3 Tóm tắt lượt `low`

| Benchmark | H0 test | B4 test | Đối chứng cùng chi phí | Sửa đổi được gộp |
|---|---|---|---|---|
| BrowseComp-Plus | 20% (26k tok) | 33% (238k tok) | N=11: 32% (237k); N=14: 35% (287k) | c2 + c3, cùng ý "không nhận câu trả lời lấp lửng" |
| AppWorld | 47/99 | 47/99 (= H0) | – | không có |

Mức `low` hạ điểm H0 ở cả hai benchmark so với `medium` (BCP 24 → 20; AppWorld 55 → 47), nhưng **kết luận về B4 không đổi**: trên BCP lợi ích đến từ việc tìm lâu hơn, ngang luật mù cùng chi phí; trên AppWorld không tìm ra gì.

## 22. B4 v7 + công cụ harness + giao loại sửa mỗi vòng, 3 vòng — BCP, seed 0 (`b4v7p`)

Mức `low`, giao thức MEDIUM như §21. Code lúc bắt đầu: commit 998fe66. Thay đổi so với §21:
- thêm loại sửa "harness tool" (công cụ mới do harness tự trả lời bằng code, không gọi môi trường);
- mỗi vòng giao 5 loại sửa ít thử nhất trong 12 loại, 3 loại đầu là loại lớn;
- prompt đề xuất có 7 câu hỏi gợi ý và thêm trường `novelty`.

Ba bản sửa pipeline (quote_tools, gửi lại ý bị loại để sửa, hoãn thay vì bỏ khi một chỗ sửa đã đủ ý) được làm sau khi lượt chạy bắt đầu. Lượt chạy được tiếp tục bằng đúng code lúc bắt đầu, nên **không** có ba bản sửa này.

| Harness | Test | Bước/bài | Token/bài | So từng bài với `b4v7p` (b4v7p thắng/thua) |
|---|---|---|---|---|
| H0 | 20% | 5.7 | 26k | 14/1 (p=0.001) |
| Đối chứng N=11 | 32% | 16.1 | 237k | 7/6 (p=1.0) |
| B4 `b4v7m` (§21) | 33% | 14.3 | 238k | 5/5 (p=1.0) |
| **B4 `b4v7p`** | **33%** | 16.0 | 280k | – |
| Đối chứng N=14 | 35% | 17.9 | 287k | 8/10 (p=0.82) |

Ước lượng nhánh trên test: 30% (chạm 70/100 bài, 140 nhánh: 20 thắng, 0 thua; theo bài +14/−0).

| Vòng | Ứng viên (loại) | Kết quả |
|---|---|---|
| 1 | c1 ghi chú bằng chứng (working notes) | số kết quả khác nhau được xem 4.8 → 11.6, thắng 6/thua 2, hội đồng bỏ vì tốn |
| 1 | c2 giữ bằng chứng trực tiếp (context) | không đổi hành vi |
| 1 | **c3 `verifier/reject_unsupported_hedge` (acceptance)** | **8/0, p=0.004, gộp** (train 0.233, val 0.367) |
| 2 | c4 tìm rồi mở luôn (composite tool) | không đổi hành vi |
| 2 | c5 gọi model kiểm tra câu trả lời (helper call) | bác bỏ, 4/5 |
| 3 | c6 chuyển sang giai đoạn mở tài liệu (phases) | bác bỏ, 0/2 |
| 3 | c7 sửa mô tả công cụ (tool set) | không đổi hành vi |
| 3 | c8 khởi động lại sau khi bị từ chối (restart) | token 379k → 194k, 3/2, hội đồng nhận 2–1 vì tiết kiệm, không qua val |

Ý bị loại trước khi viết code: vòng 1 "restart" (điều kiện chỉ đúng ở 4/150 run) và "phases" (viết `n(get_document)` thiếu dấu nháy). Vòng 2: hai ý có điều kiện quá hiếm, còn ý công cụ harness `evidence_lookup` bị bỏ vì agent_loop đã có 2 ý.

**Đọc kết quả:**
- Giao loại sửa làm các ý **đa dạng hơn hẳn**: 8 ý thuộc 8 loại, trong đó 4 loại lớn. Các lượt trước gần như chỉ có chỉnh ngưỡng hay sửa thông báo.
- Nhưng **kết quả không đổi**: bản sửa duy nhất được gộp lại là ý "không nhận câu trả lời lấp lửng" như §21, test 33% = `b4v7m`, ngang đối chứng cùng chi phí.
- Các loại lớn chưa thắng. Công cụ gộp không được agent dùng; gọi thêm model và chia giai đoạn đổi đúng hành vi nhưng không tăng độ đúng.
- Công cụ harness chưa được thử lần nào, vì ba lỗi pipeline nói trên.

## 23. Thử nhánh trước trên bài "lúc được lúc không" + cổng chặn hồi quy, 3 vòng — BCP và AppWorld, seed 0 (`b4v7q`)

Mức `low`, giao thức MEDIUM như §21–22. Code: commit c3503ba, có ba bản sửa pipeline mà `b4v7p` thiếu (nên so với §22 có lẫn yếu tố). Hai thay đổi mới, chỉ dùng thống kê kết quả của 3 lần chạy đã lưu, không dùng ID hay nội dung bài:
- **Mục 1 — thử trước bài học được (`B4_LEARN=1`).** Khi rẽ nhánh, xếp trước các bài harness hiện tại giải được ở một số lần (không phải 0/3, không phải 3/3). Đây là nơi một thay đổi dễ làm lật kết quả nhất, nên 16 nhánh thăm dò đầu tiên có nhiều thông tin hơn.
- **Mục 3 — cổng chặn hồi quy (`B4_SENTINEL=1`).** Ngay sau thăm dò, chạy thêm tối đa 8 nhánh trên các bài harness giải được cả 3/3. Nếu số nhánh hỏng ≥ 2 và vượt rõ tỉ lệ hỏng ngẫu nhiên 10% (kiểm định nhị thức, p ≤ 0.05), dừng sàng lọc và không cho gộp, kể cả khi hội đồng đồng ý.

Mô phỏng lại trên các lượt cũ trước khi chạy: với các ý tốt, thăm dò đạt thắng − thua ≥ 2 ở 71% lần (thứ tự ngẫu nhiên: 50%). Cổng chặn không loại nhầm ý nào từng được gộp.

**BCP:**

| Harness | Test | Bước/bài | Token/bài | So từng bài với `b4v7q` (b4v7q thắng/thua) |
|---|---|---|---|---|
| H0 | 20% | 5.7 | 26k | 10/1 (p=0.01) |
| **B4 `b4v7q`** | **29%** | 15.7 | 269k | – |
| Đối chứng N=11 | 32% | 16.1 | 237k | 4/7 (p=0.55) |
| B4 `b4v7m` (§21) | 33% | 14.3 | 238k | 5/9 (p=0.42) |
| B4 `b4v7p` (§22) | 33% | 16.0 | 280k | 5/9 (p=0.42) |
| Đối chứng N=14 | 35% | 17.9 | 287k | 5/11 (p=0.21) |

Ước lượng nhánh trên test: 28.5%, khớp điểm thật 29% (chạm 70/100 bài, 140 nhánh: 17 thắng, 0 thua; theo bài +13/−0).

| Vòng | Ứng viên | Kết quả |
|---|---|---|
| 1 | c1 khởi động lại khi tìm kiếm bị kẹt | 2/0, hội đồng nhận, val 1/11 → không qua |
| 1 | c2, c4 | không đổi gì khi chạy lại |
| 1 | **c3 `verifier/reject_unsupported_hedge`** | **10/0, p=0.001, gộp** (train 0.247, val 0.433) |
| 1 | c5 chỉ mục bằng chứng | không đổi hành vi |
| 2 | c8 kiểm tra độ liên quan của kết quả | đổi đúng hành vi, 12/6, p=0.12, hội đồng bỏ |
| 2 | c6, c7, c9 | không đổi hành vi / không đổi gì |
| 3 | c11 mở ngay tài liệu đầu | bác bỏ: số lần mở tài liệu 0.6 → 45, 5/7; cổng chặn 0/8 hỏng |
| 3 | c10, c12 | không đổi hành vi |

**AppWorld** (H0 47.5%): 3 vòng, 11 ứng viên, **không gộp gì**, nên test giữ nguyên 47.5% (= `b4v7m`).

| Vòng | Ứng viên | Kết quả |
|---|---|---|
| 1 | **c1** (agent_loop) | **cổng chặn loại**: 4/8 nhánh trên bài 3/3 bị hỏng (p=0.005); tổng 6/7. Dừng ở 34 nhánh thay vì 64 |
| 1 | c2 | không đổi hành vi, 0/11 |
| 1 | c3 ghi chú bằng chứng | chưa rõ, 17/15 |
| 2 | c4 | chưa rõ, 16/12 |
| 2 | c5 đọc gộp kết quả đã mở | 16/7, p=0.047, **hội đồng bỏ** vì hành vi đo được không đổi như dự đoán |
| 2 | c7 (tool_policy) | 14/7, p=0.09, hội đồng bỏ vì cùng lý do; cổng chặn 2/11 hỏng (không đủ để chặn) |
| 2 | c6 | không đổi gì kể cả sau khi viết lại |
| 3 | c8 | gây hại, 12/17 |
| 3 | c9, c10, c11 | không đổi hành vi / không đổi gì / chưa rõ 15/15 |

**Đọc kết quả:**
- **Mục 3 có tác dụng thật nhưng nhỏ.** Trên AppWorld, cổng chặn bắt được c1 (đổi đúng hành vi nhưng làm hỏng một nửa số bài vốn luôn đúng) và dừng sớm, tiết kiệm 30 nhánh. Không loại nhầm ý nào. Trên BCP cổng không bao giờ phải chặn: các ý xấu ở BCP (c11) hỏng trên bài lúc được lúc không, không phải trên bài 3/3.
- **Mục 1 không đổi được kết quả.** BCP vẫn gộp đúng ý duy nhất như §21–22; điểm test 29% thấp hơn `b4v7p` 33% nhưng so từng bài 5/9 (p=0.42) là trong dao động, vì cùng một bản sửa. Không có ý mới nào lọt qua nhờ thăm dò tốt hơn.
- **Chỗ nghẽn bây giờ nằm ở hội đồng, không phải ở sàng lọc.** Trên AppWorld, c5 (16/7, p<0.05) và c7 (14/7) đều thắng nhiều hơn thua nhưng bị hội đồng bỏ vì chỉ số hành vi đã dự đoán không đổi. Tức là bản sửa có lợi theo một cách khác với giả thuyết. Muốn đi tiếp có thể cho các ý như vậy vào bước val thay vì bỏ ngay, rồi để val quyết định.

## 24. H0 fail ở đâu — đọc lại toàn bộ lượt chạy H0 (mức `low`, tập train + val)

Chỉ dùng train + val (BCP 180 lượt, AppWorld 180 lượt); không xem test AppWorld, không in câu hỏi BCP. Chỉ có số liệu gộp. Script: `scratchpad/h0_bcp.py`, `h0_aw.py`.

**BCP (30 đúng / 150 sai):**

| Dấu hiệu | Lượt đúng | Lượt sai |
|---|---|---|
| Số bước (trung vị, ngân sách 25) | 5 | 6 (81% dừng ở ≤ 6 bước, 0 lượt hết ngân sách) |
| Có mở tài liệu (`get_document`) | 87% | 12% |
| Đáp án đúng từng xuất hiện trong kết quả agent đã thấy | 100% | 16% |
| Agent tự chấm độ tin cậy ≤ 30 | 1/30 | 132/150 |
| Câu trả lời nước đôi ("không xác định được"...) | 3% | 37% |

Phân loại lượt sai: 78 chốt sớm mà chưa thấy đáp án; 45 trả lời nước đôi; 24 đã thấy đáp án nhưng chọn cái khác; 3 tìm lâu vẫn không ra.

**AppWorld (116 đúng / 64 sai), phân loại lượt sai theo thứ tự ưu tiên:**

| Nhóm | Lượt sai | Tín hiệu |
|---|---|---|
| Gọi API dạng danh sách nhưng không lật trang (`page_index`) | 23 | lượt không lật trang: 38 sai / 14 đúng; có lật trang: 26 sai / 102 đúng |
| Câu hỏi nhưng `complete_task` không kèm `answer` | 9 | 9 sai / 0 đúng |
| Gọi `complete_task` ngay sau một lỗi Python | 8 | 8 sai / 0 đúng |
| Còn lại (sai logic, chọn nhầm mục, sót bước con) | 24 | – |

**Pipeline có thấy những lỗi này không:**
- BCP, trả lời nước đôi: thấy (`answer_hedged`), và đã gộp ở cả ba lượt §21–23.
- BCP, độ tin cậy thấp: không có chỉ số nào. Trong 13 sổ ghi BCP, chưa ý nào dùng độ tin cậy.
- BCP, tìm kiếm kém: thấy gián tiếp. Đã thử mở tài liệu, kiểm tra độ liên quan; chưa ý nào được gộp.
- AppWorld, lật trang, thiếu `answer`: không thấy. Mọi hành động đều là `execute_python`, nên `n(tool)` không phân biệt được nội dung code. Trong 3 sổ ghi AppWorld, chưa ý nào nhắc đến lật trang hay `answer`.
- AppWorld, chốt sau lỗi: thấy `n_errors`. Có hơn 20 ý xử lý lỗi chung chung, không ý nào nhắm đúng "chốt ngay sau lỗi".

## 25. Cụm lỗi thay cho chỉ số đếm — AppWorld, 3 vòng, seed 0 (`b4v7r`)

Code giống hệt `b4v7q` (§23), chỉ thêm `B4_CLUSTER=1` (`baselines/b4_cluster.py`).

### 25.1 Tính năng

- **Gắn nhãn mọi lượt sai.** Sau mỗi vòng, một model đọc từng lượt sai trên train (6 lượt mỗi lần gọi). Bản tóm tắt nó đọc giữ tham số hành động tới 500 ký tự (bản cũ cắt ở 120) và không cho biết kết quả. Với mỗi lượt, model viết một câu "sai ở đâu" (không chứa thực thể của bài), rồi xếp lượt đó vào một cụm có sẵn hoặc mở cụm mới (tên + một câu định nghĩa).
- **Sổ cụm cộng dồn, không lọc.** Mỗi cụm có số lượt sai và số bài sai hiện tại, tổng số lượt đã xếp qua các vòng, và hai ví dụ. Bỏ bộ lọc `harness_fixable`: ý kiến của người gắn nhãn chỉ được hiển thị, proposer tự quyết. Trên 12 cụm thì một lần gọi gộp các cụm trùng nhau.
- **Cụm là một thước đo hành vi.** Giả thuyết có thể đặt `behaviour = mode:<cụm>` (hướng giảm). Một giám khảo không biết kết quả đọc cả lượt gốc lẫn nhánh của từng cặp và trả lời lượt đó có mắc lỗi này không. Sau đó áp kiểm định dấu như với chỉ số số. Cách này đo được những lỗi mà số đếm cuối lượt không diễn tả được (agent làm gì, chứ không phải làm bao nhiêu lần).
- Thử offline trên 55 lượt sai H0 trước khi chạy: cả 55 lượt đều được xếp. Cụm lớn nhất (22 lượt) khớp nhóm "không lật trang" của §24.

### 25.2 Kết quả

Vòng 1 xếp được cả 55 lượt sai train vào 5 cụm, với 10 lần gọi gắn nhãn. Không vòng nào gộp được ý, nên tập lượt sai không đổi và sổ cụm giữ nguyên qua 3 vòng.

| Cụm | Lượt sai | Người gắn nhãn cho là |
|---|---|---|
| `documentation_and_auth_recovery` (đọc sai hoặc bỏ tài liệu API, không xử lý được lỗi xác thực) | 22 | harness sửa được |
| `premature_incomplete_data` (quyết định dựa trên kết quả thiếu hoặc bị cắt, dừng trước khi đủ) | 16 | harness sửa được |
| `premature_task_abandonment` (bỏ dở việc còn làm được) | 14 | harness sửa được |
| `incorrect_relationship_filtering` (lọc quan hệ sai chiều hoặc sai tài khoản) | 2 | lỗi model/bài |
| `incomplete_source_coverage` (chỉ xem một phần các nguồn được yêu cầu) | 1 | harness sửa được |

| Vòng | Ứng viên | Thước đo hành vi | Hành vi đổi? | Thắng/thua (train) | Kết cục |
|---|---|---|---|---|---|
| 1 | c1 khởi động lại khi kết quả lặp | `mode:premature_task_abandonment` | **có** (0.69→0.41, 11/2, p=0.011) | **12/3, p=0.018** | hội đồng nhận; **val không xác nhận** (0/1, chỉ 6 nhánh trên 2 bài) |
| 1 | c2 ghi chú bằng chứng | `mode:premature_incomplete_data` | không | 19/11, p=0.10 | hội đồng bỏ |
| 1 | c3 pha kiểm tra | `mode:premature_incomplete_data` | – | – | code chết |
| 1 | c4 giữ đầu/cuối kết quả dài | `obs_chars/n_actions` | không | 1/3 | không hiệu quả |
| 2 | c5 chặn lặp y hệt | `repeat_ratio` | có (34/0) | 1/14 | **cổng hồi quy chặn** (5/8 bài luôn đúng hỏng) |
| 2 | c6 gọi thêm model đọc lỗi | `distinct_actions` ↑ | không | **21/10, p=0.035** | hội đồng nhận; **val không xác nhận** (9/13 trên 84 nhánh) |
| 2 | c7 công cụ đọc tài liệu gộp | `distinct_results` ↑ | không | 3/3 | không hiệu quả |
| 3 | c8 tìm trong kết quả đã thấy | `mode:premature_incomplete_data` | không | 15/14 | hội đồng bỏ |
| 3 | c9 tài liệu + đăng nhập sau lỗi | `mode:documentation_and_auth_recovery` | gần (0.34→0.23, p=0.11) | 15/9 | hội đồng bỏ |
| 3 | c10, c11, c12 | `mode:…` ×2, `answered` | – | – | code chết |

**Test: 47.5%, bằng H0 và bằng `b4v7q`**, vì không gộp gì. Chi phí thêm: 10 lần gọi gắn nhãn và 406 lần gọi giám khảo (214 cho `premature_incomplete_data`, 144 cho `documentation_and_auth_recovery`, 48 cho `premature_task_abandonment`).

### 25.3 Đọc kết quả

**Đọc kết quả:**
- **Cụm được dùng thật.** 7/12 ý dùng `mode:<cụm>` làm thước đo, và mọi ý đều ghi rõ cụm mình nhắm. Ở `b4v7q`, giả thuyết chỉ dựa được vào các chỉ số đếm.
- **Thước đo cụm đo được thay đổi mà chỉ số đếm bỏ sót.** c1 là ý đầu tiên trên AppWorld vừa đổi đúng hành vi đã dự đoán vừa thắng rõ trên train, nên lần đầu có ý đi được tới val. Ở `b4v7q`, c5 (16/7) và c7 (14/7) dừng ở hội đồng vì chỉ số dự đoán không đổi.
- **Chỗ nghẽn chuyển sang val.** c1 chỉ chạm 2 bài val (6 nhánh), quá ít để xác nhận một bản sửa hẹp. c6 chạm rộng hơn (84 nhánh) nhưng thua nhiều hơn thắng (9/13), nên thắng 21/10 trên train là nhiễu hoặc là khớp quá với train. Muốn đánh giá đúng các ý hẹp như c1 thì cần nhiều lượt val hơn trên những bài mà điều kiện kích hoạt xảy ra.
- **Cụm vẫn chưa gọi tên đúng lỗi lớn nhất của §24.** `premature_incomplete_data` (16 lượt) gần với "không lật trang", nhưng định nghĩa nói chung chung ("kết quả thiếu hoặc bị cắt"). Cả ba ý nhắm cụm này (c2, c3, c8) đều xử lý chuyện cắt hoặc ghi nhớ kết quả, không ý nào nhắc tới lật trang hay `answer`. Định nghĩa cụm một câu vẫn quá trừu tượng để dẫn proposer tới cơ chế cụ thể. Có thể thử bước sau: cho người gắn nhãn ghi kèm "dấu hiệu quan sát được trong hành động" (ví dụ một tham số có trong tài liệu nhưng agent không dùng).
- **Code chết tăng ở vòng 3 (3/5).** c10 và c11 (nhắm `documentation_and_auth_recovery`) đặt điều kiện vào các công cụ tài liệu và đăng nhập riêng, trong khi agent AppWorld chỉ gọi `execute_python` (§24). Vì vậy điều kiện không bao giờ xảy ra trên 145 lượt replay. c12 thì đặt điều kiện vào lượt trả lời không có hành động, mà trường hợp này không xuất hiện trong các lượt đã lưu.
- **Không có tác dụng phụ xấu:** cổng hồi quy vẫn chặn đúng c5, và chi phí giám khảo nhỏ so với chi phí chạy nhánh.

### 25.4 Ghi chú về phần tìm kiếm (BCP)

Đây là ghi chú, chưa chạy thử. Số liệu lấy từ sổ ghi của 4 lượt BCP mức `low` (`b4v7m`, `b4v7n`, `b4v7p`, `b4v7q`, tổng 43 ý) và từ §24.

**Lỗi tìm kiếm trên H0 trông như thế nào (§24):** lượt sai dừng sớm (trung vị 6/25 bước), chỉ 12% có mở tài liệu, và đáp án đúng chỉ xuất hiện trong những gì agent đã thấy ở 16% lượt sai. Vậy phần lớn lượt sai chưa bao giờ chạm tới tài liệu chứa đáp án. Vấn đề nằm ở khâu tìm, không phải khâu đọc hay khâu suy luận.

**Pipeline đã thử gì cho tìm kiếm (23 ý trong 43):**

| Hướng | Ý (lượt/ứng viên) | Kết quả |
|---|---|---|
| Công cụ gộp "tìm rồi mở" | n c1, p c4, q c6, q c11 | không đổi hành vi, hoặc đổi được nhưng thua nhiều hơn thắng (q c11: 5/7) |
| Đẩy agent mở tài liệu (thứ tự, mô tả công cụ, pha "xem xét") | p c6, p c7, q c2, q c10, q c12 | không đổi hành vi / không đổi gì / bác bỏ |
| Ghi chú hoặc chỉ mục bằng chứng | n c3, p c1, p c2, q c5 | p c1 thắng 6/2 nhưng hội đồng không nhận; còn lại không đổi hành vi |
| Đánh dấu hoặc lọc kết quả trùng | m c12, m c17 | m c17 thắng 7/2 nhưng hội đồng không nhận |
| Gọi thêm model để chấm độ liên quan | p c5, q c8 | q c8 thắng 12/6 (p=0.12), hội đồng không nhận; p c5 thua 4/5 |
| Đổi hướng khi gọi một công cụ quá lâu | m c7, m c15, m c19 | không đổi hành vi / chưa rõ |
| Khởi động lại khi bế tắc | q c1 | thắng 2/0 trên train, val không xác nhận |
| Cắt bớt kết quả dài, giữ phần cuối | m c4, q c9 | không đổi gì / không đổi hành vi |

**Điều chưa ý nào làm: thay đổi chính câu truy vấn.** Mọi ý trên đều tác động sau khi kết quả đã về (mở thêm, ghi lại, lọc, chấm lại) hoặc lên lúc nào thì dừng. Không ý nào đụng tới việc truy vấn được viết ra sao, trong khi đó mới là chỗ quyết định tài liệu đúng có lọt vào top-5 hay không. Có ba lý do:
1. Không có chỉ số nào nói về nội dung truy vấn. Các đặc trưng chỉ đếm số lần gọi, số kết quả khác nhau, số ký tự. Proposer không thể nêu giả thuyết kiểu "truy vấn ngắn hơn thì trúng hơn" vì không đo được.
2. Prompt HYP cấm viết lời khuyên cho model ("không thêm hướng dẫn vào prompt"). Cách tự nhiên nhất để đổi truy vấn là bảo model viết khác, nên cách này bị chặn, và chưa ý nào tìm ra cách làm phía harness.
3. Khâu đọc lượt sai (hindsight) có thấy truy vấn: bản tóm tắt cắt tham số ở 120 ký tự, nhưng chỉ 10% truy vấn H0 dài hơn mức đó (trung vị 94 ký tự). Khâu này không có đáp án hay tài liệu đúng nên không biết truy vấn nào hụt và hụt vì sao. Nó chỉ thấy top-5 đoạn trích 300 ký tự trông không liên quan. Nhãn lại buộc phải chung chung, nên kết luận chỉ còn "dừng sau vài lượt tìm rộng mà không tinh chỉnh truy vấn" (`premature_search_abandonment`, 14 bài). Proposer chỉ nhận tên, định nghĩa và số bài của nhãn này, không nhận lý do theo từng lượt. Mỗi vòng cũng chỉ đọc 16 lượt sai trên 150.

**Đo được gì về truy vấn (chỉ số gộp, không in nội dung):** agent viết trung bình khoảng 2.35 cụm trong ngoặc kép mỗi truy vấn và đưa cả chuỗi vào BM25 lấy top-5. Với BM25, một truy vấn trộn nhiều đầu mối thường trả về tài liệu khớp vừa vừa với tất cả, thay vì tài liệu khớp mạnh với một đầu mối.

**Nếu tự sửa, tôi sẽ làm phía harness, không phải lời khuyên:**
- *Tách truy vấn (query fan-out).* Tiền điều kiện: lời gọi `search` có từ 2 cụm trong ngoặc kép trở lên, hoặc dài hơn N từ. Hành động: harness chạy thêm từng cụm riêng (và truy vấn gốc), gộp thứ hạng (ví dụ reciprocal rank fusion), trả về top-k đã gộp kèm docid. Agent vẫn gọi đúng một công cụ như cũ, chỉ có kết quả rộng hơn. Đây là nguyên tắc chung cho mọi công cụ tìm kiếm dạng từ khoá, không dính tới bài nào.
- *Đo được bằng chỉ số mới:* thêm đặc trưng `distinct_docs_seen` (số docid khác nhau đã xuất hiện trong kết quả). Đặc trưng này có sẵn trong trajectory, cho phép nêu giả thuyết "agent thấy nhiều tài liệu khác nhau hơn" và đo nó trên từng cặp nhánh.
- *Tín hiệu độ tin cậy:* §24 cho thấy 132/150 lượt sai tự chấm độ tin cậy ≤ 30, còn 29/30 lượt đúng chấm ≥ 70. Đây là tín hiệu dừng tốt nhất hiện có, nhưng pipeline không đo nó. Thêm đặc trưng `stated_confidence` thì một ý kiểu "độ tin cậy thấp và còn ngân sách → chưa nhận câu trả lời, tìm tiếp bằng truy vấn đã tách" sẽ nêu và đo được.

**Pipeline có tự tìm ra được không:** với tính năng cụm lỗi (§25), người gán nhãn đọc được tham số gọi đầy đủ (tới 500 ký tự), nên có khả năng đặt ra cụm kiểu "truy vấn gộp quá nhiều đầu mối, kết quả không chứa tài liệu liên quan", và proposer có thể nhắm cụm đó bằng `mode:<cụm>` mà không cần đặc trưng đếm. Lệnh cấm lời khuyên vẫn còn, nên proposer phải tự nghĩ ra cách làm phía harness như tách truy vấn. Chưa kiểm chứng: lượt này chỉ chạy AppWorld theo yêu cầu.

## 26. Gắn nhãn theo "lỗi quyết định" thay vì theo hậu quả (prompt mới, chạy thử offline)

### 26.1 Vì sao sửa

Cụm ở §25 và nhãn ở các lượt trước phần lớn đặt tên theo **hậu quả**: `premature_task_abandonment`, `premature_incomplete_data`, `premature_search_abandonment`. Gần như lượt sai nào cũng kết thúc bằng một câu trả lời sai, thiếu hoặc dừng sớm, nên tên kiểu này đúng với mọi lượt mà không chỉ ra được nên sửa gì. Proposer nhận "dừng sớm" thì đề xuất chặn dừng hoặc mở thêm tài liệu, như đã thấy trong 23 ý tìm kiếm ở §25.4.

### 26.2 Prompt mới (`baselines/b4_cluster.py`, commit `97bade2`)

Với mỗi lượt sai, người gắn nhãn phải trả lời:
1. **step:** bước quyết định, tức bước sớm nhất mà sau đó lượt chạy không thể đúng nếu agent không đổi hướng. Prompt ghi rõ: kết thúc sai không phải là lỗi, hãy tìm cái dẫn tới nó.
2. **did:** agent đã làm gì ở bước đó, nói theo giao diện công cụ: công cụ nào, đối số có dạng gì (đặt hay bỏ đối số nào, gộp điều kiện ra sao, lặp lại gì). Không nêu thực thể của bài.
3. **evidence:** điều gì nhìn thấy được trong lượt chạy lúc đó cho biết đây là lỗi: kết quả agent nhận được và agent xử lý nó thế nào.
4. **better:** hành động nào tốt hơn ở bước đó.
5. **cluster:** xếp theo **lỗi** (did + evidence), không theo hậu quả. Cụm mới phải có thêm **signature**: một điều kiện mà chương trình kiểm tra được trên lượt chạy tính tới bước quyết định, chỉ dựa vào hành động và kết quả công cụ.

Các phần còn lại:
- **Giám khảo** đo `mode:<cụm>` nay nhận cả signature và phải nêu bước xảy ra lỗi.
- **Proposer** thấy signature và các ví dụ "did / evidence / better" của từng cụm. Prompt HYP nói rõ cơ chế có thể kiểm tra signature lúc chạy và thay đổi những gì harness đưa ra, hiển thị hoặc làm ở chỗ đó (vẫn cấm lời khuyên).
- **Bản tóm tắt lượt chạy** nay đánh số bước, giữ 8 sự kiện đầu (chỗ hướng đi thường được chốt) cùng các sự kiện cuối, và hiện kết quả công cụ 600 ký tự thay vì 300. Mỗi lần gọi đọc 4 lượt thay vì 6.

Prompt không chứa ví dụ nào lấy từ phân tích của tôi (lật trang, truy vấn gộp...). Như vậy nếu cụm tìm ra những lỗi này thì đó là do model đọc lượt chạy, không phải do tôi gợi ý.

### 26.3 Chạy thử offline trên lượt sai H0 (train)

| Benchmark | Cụm cũ (lớn nhất) | Cụm mới |
|---|---|---|
| AppWorld (55 lượt sai) | `documentation_and_auth_recovery` 22, `premature_incomplete_data` 16, `premature_task_abandonment` 14, 2 cụm nhỏ (§25) | `repeated_partial_query` 17 (lặp lại truy vấn đã trả kết quả bị cắt mà không đổi gì), `truncated_result_mutation` 16 (hành động dựa trên kết quả bị cắt), `protected_call_without_auth` 14 (gọi API cần đăng nhập mà không truyền token), `incomplete_library_enumeration` 8 (chỉ lấy trang đầu của danh sách phân trang, coi như đủ) |
| BCP (127 lượt sai) | `premature_search_abandonment` 14 bài, `repeated_search_results` 1 (nhãn từ 16 lượt được đọc, `b4v7q`) | `overloaded_search_queries` 105 (gộp nhiều đầu mối độc lập vào một truy vấn rộng thay vì tách đầu mối đặc trưng rồi thu hẹp dần), `repeats_uninformative_search` 13, `unproductive_source_reuse` 9 |

Bước quyết định có trung vị là bước 8 trên AppWorld và **bước 1** trên BCP: truy vấn đầu tiên đã chốt hướng đi.

Kiểm tra giám khảo (đọc không biết kết quả) xem nó có phân biệt được hay không:

| Cụm | Lượt đúng bị chấm là có lỗi | Thành viên cụm | Lượt sai khác |
|---|---|---|---|
| AppWorld `incomplete_library_enumeration` | 3/15 | 7/8 | 2/10 |
| AppWorld `protected_call_without_auth` | 2/15 | 12/14 | 3/10 |
| BCP `overloaded_search_queries` | **10/15** | 15/15 | 10/10 |

**Đọc kết quả:**
- **Prompt mới tìm ra đúng hai lỗi chính của §24 mà không cần chỉ số nào làm tay.** Trên AppWorld là lật trang và thiếu token. Trên BCP là truy vấn gộp quá nhiều đầu mối, đúng điều §25.4 nói là pipeline chưa bao giờ thấy.
- **Trên AppWorld, cụm phân biệt tốt lượt đúng với lượt sai** (lượt đúng chỉ 2–3/15 bị chấm là có lỗi). Dùng làm thước đo hành vi được.
- **Trên BCP, lỗi truy vấn gộp có ở cả 10/15 lượt đúng.** Đây là cách model này luôn tìm kiếm, và lượt đúng là những lần truy vấn gộp may mắn trúng. Cụm này vẫn đo được một bản sửa có làm giảm truy vấn gộp hay không. Nhưng không có bằng chứng rằng giảm nó sẽ làm tăng số câu đúng: điều đó chỉ thử nhánh mới trả lời được.
- Một cụm chiếm 105/127 lượt là khá thô. Nếu chạy thật nhiều vòng thì có thể cần tách nhỏ hơn.
- **Bỏ các đề xuất ở §25.4 là thêm chỉ số `distinct_docs_seen`, `stated_confidence` và tín hiệu "tài liệu đúng đã xuất hiện".** Ba cái này đặc thù cho BCP và vi phạm nguyên tắc khái quát. "Tách truy vấn" cũng không cài vào pipeline, vì đó là việc proposer phải tự nghĩ ra từ cụm `overloaded_search_queries`.

### 26.4 Điểm yếu của B1–B3 và B4 đã có gì để khắc phục (cập nhật tới §26)

| Điểm yếu (thấy trong log) | B4 đã có gì | Đã thấy hiệu quả chưa |
|---|---|---|
| **Chọn theo điểm val/train nhỏ nên bị nhiễu lừa.** B1 seed 1: val 26,7% nhưng test 19%. B3 chọn theo 4–8 bài đúng trên 30. | So từng cặp nhánh rẽ từ cùng một điểm của cùng một lượt chạy, rồi kiểm định dấu. Gộp phải qua cả train lẫn val. Ưu tiên rẽ nhánh ở bài "lúc được lúc không" (`B4_LEARN`). | Có: c1 và c6 ở `b4v7r` thắng train nhưng val không xác nhận, nên không gộp nhầm. Điểm yếu mới là val quá ít lượt chạm tới các bản sửa hẹp (§25). |
| **B1 gần như chỉ sửa lời nhắc trong prompt.** | Cấm lời khuyên và chuỗi dài. Có 12 loại sửa cấu trúc, mỗi vòng giao một nhóm loại. | Có, nhưng phần lớn ý vẫn xoay quanh "chặn dừng sớm" (9/13 lần gộp ở các lượt v7). §26 nhắm vào chỗ này: lỗi được đặt tên theo hành động chứ không theo hậu quả. |
| **B1 có giả thuyết dính chi tiết của bài.** | Cổng khái quát (không mã bài, không nội dung đề, không đáp án). Giả thuyết phải ở dạng "điều kiện chạy được trên trajectory → hành động" và điều kiện phải xảy ra đủ thường. | Có: chưa ý nào bị phát hiện dính thực thể. |
| **B1 sinh code chết hoặc code crash, mất cả vòng.** | Lint, chạy lại khô trên các lượt đã lưu, báo "DEAD CODE" kèm dấu vết, cho viết lại một lần. | Một phần: vòng 3 `b4v7r` vẫn có 3/5 ý chết, vì đặt điều kiện vào công cụ không tồn tại. |
| **B2 đứng yên 15 vòng vì giám khảo không chịu chỉ ra thủ phạm.** | Không cần thủ phạm. Mọi lượt sai đều được xếp cụm (§25), bằng chứng đến từ rẽ nhánh. | Có: lượt nào cũng ra giả thuyết. |
| **B2 thăng hạng biến thể có hại vì không so reward.** | Kiểm định thắng/thua trên nhánh, cổng chặn làm hỏng bài đang đúng (`B4_SENTINEL`), hội đồng 3 phiếu. | Có: cổng chặn bắt được c1 ở `b4v7q` và c5 ở `b4v7r` (5/8 bài luôn đúng bị hỏng). |
| **B3 tốn token gấp 1,6–2,2 lần.** | Chi phí là một chỉ số được đo trên từng cặp nhánh. Có thể gộp vì lý do tiết kiệm nếu không làm mất bài. | Có: v7k đạt 36% BCP với 72k token/bài (luật chặn bước cần 215k). |
| **B3 có canary quá lỏng.** | Phải chứng minh hành vi đổi đúng như dự đoán, rồi qua hội đồng và val. | Có. Mặt trái là ý có lợi theo cách khác dự đoán bị bỏ (§23). Thước đo cụm (§25) giúp một phần. |
| **Nhãn lỗi chung chung, không chỉ ra nên sửa gì** (cả B1–B3 lẫn B4 cũ: "dừng sớm", "tìm kém"). | §25: đọc mọi lượt sai, dùng cụm làm thước đo. §26: xếp theo lỗi ở bước quyết định, có signature. | Mới thử offline: tìm ra lật trang, thiếu token, truy vấn gộp. Chưa chạy vòng thật. |

Còn thiếu:
- Val ít lượt chạm tới các bản sửa hẹp.
- Code chết khi điều kiện dựa vào công cụ không có.
- Trên BCP, lỗi truy vấn gộp có cả ở lượt đúng nên chưa chắc sửa được thì tăng điểm.

## 27. Gắn nhãn theo lỗi quyết định + luật bộ công cụ + 3 lượt val H0 — AppWorld, 3 vòng, seed 0 (`b4v7s`)

Code so với `b4v7r` (§25):
- **Gắn nhãn theo lỗi ở bước quyết định** (prompt §26.2, commit `97bade2`). Mỗi cụm có định nghĩa và một *signature* kiểm tra được trên lượt chạy. Giám khảo của thước đo `mode:<cụm>` đọc cả signature.
- **Luật bộ công cụ** (commit `a8730d9`). Prompt giả thuyết và phản hồi "DEAD CODE" nêu đúng danh sách công cụ mà model được gọi trong các lượt đã lưu. Trên AppWorld chỉ có `execute_python`: tài liệu API và đăng nhập đều nằm trong code Python, không phải công cụ riêng.
- **Thêm 2 lượt H0 trên val** (`H0_VAL_ROLLS=3`). Val có 90 lượt H0 thay vì 30, mỗi lượt rẽ 2 nhánh (`B4_K_VAL=2`), nên một bản sửa có thể chạm tới 180 nhánh val. H0 val: 21/30, 16/30, 20/30 (tổng 57/90 = 63%).

### 27.1 Sổ cụm

88 lượt sai train được xếp vào 6 cụm. Lần gắn nhãn đầu dùng lượt sai H0, các vòng sau thêm lượt sai của harness đã gộp. Tên cụm đều gọi đúng hành động sai, không có cụm nào kiểu "dừng sớm" như ở §25.

| Cụm | Lượt sai | Signature (tóm tắt) |
|---|---|---|
| `act_on_truncated_results` | 38 | kết quả công cụ có dấu bị cắt hoặc bỏ bớt, sau đó agent hành động mà không lấy lại bản đầy đủ |
| `uses_partial_lookup_results` | 18 | lời gọi tra cứu có giới hạn trang, agent dùng như tập đầy đủ mà không gọi trang sau |
| `misuses_documented_arguments` | 15 | tài liệu ghi một tên hoặc dạng tham số, lời gọi sau dùng cái khác và không sửa |
| `drops_auth_token` | 12 | đăng nhập trả token, lời gọi cần quyền sau đó thiếu token và bị lỗi xác thực |
| `unsupported_sufficiency_decision` | 4 | (thêm ở vòng 2) chọn ứng viên mà bằng chứng của chính agent cho thấy chưa đạt ngưỡng |
| `missing_result_deduplication` | 1 | gộp kết quả nhiều truy vấn mà không bỏ bản ghi trùng |

### 27.2 Kết quả từng ý

| Vòng | Ý | Thước đo | Hành vi đổi? | Train thắng/thua | Val thắng/thua (nhánh) | Kết cục |
|---|---|---|---|---|---|---|
| 1 | c1 khởi động lại khi kẹt | `stale_streak` ↓ | ngược (4 đúng / 12 ngược) | 9/9 | – | cổng hồi quy chặn (5/8 bài luôn đúng hỏng) |
| 1 | c2 chỉ mục bằng chứng | `stale_streak` ↓ | ngược | 19/11, p=0.10 | – | hội đồng bỏ |
| 1 | **c3 bản tóm bằng chứng trong ngữ cảnh** | `distinct_results` ↑ | không rõ (p=0.14) | **22/6, p=0.002** | **19/11 (170)** | **GỘP** (gộp train+val 41/17, p=0.001) |
| 2 | c4 tìm trong kết quả | `repeat_ratio` ↓ | không | 2/5 | – | không hiệu quả |
| 2 | c5 sửa tham số sau lỗi | `n_errors` ↓ | – | – | – | code chết |
| 2 | c6 kiểm tra sau lỗi | `mode:misuses_documented_arguments` ↓ | ngược (0.25→0.39) | 14/6, p=0.058 | **5/19 (150)** | hội đồng nhận, **val bác** |
| 2 | c7 chặn kết luận thiếu căn cứ | `mode:unsupported_sufficiency_decision` ↓ | – | – | – | code chết |
| 2 | c8 sửa lời gọi Python | `n_errors` ↓ | – | 0/0 (chạm 1 lượt) | – | quá hẹp |
| 3 | c9 tra bằng chứng | `distinct_results` ↑ | **có** (p=0.029) | 8/8 | – | cổng hồi quy chặn |
| 3 | c10 thăm dò gộp nhiều trang | `mode:uses_partial_lookup_results` ↓ | không | 15/12 | – | nhiễu, hội đồng bỏ |
| 3 | c11 công cụ soi kết quả bị cắt | `mode:act_on_truncated_results` ↓ | – | – | – | code chết |
| 3 | c12 tra bằng chứng (bản 2) | `mode:uses_partial_lookup_results` ↓ | không | 17/8, p=0.054 | **6/14 (168)** | hội đồng nhận, **val bác** |

**c3 làm gì** (`context_mgmt/c3_retain_evidence_context`, 116 dòng, không chứa thực thể của bài):
- Mỗi bước, ngay sau câu hỏi, nó chèn một khối "Retained evidence digest". Khối này gồm tối đa 20 kết quả công cụ khác nhau gần nhất (bỏ bản trùng theo hash), mỗi kết quả tối đa 480 ký tự.
- Mỗi kết quả được gắn nhãn `[error]`, `[incomplete]` hoặc `[pagination]` nếu chứa các từ tương ứng (error/failed, truncated/partial, next page/page N/cursor…).
- Phần còn lại giống H0: cửa sổ 30 lượt, kết quả bị cắt ở 6000 ký tự.
- H0 hầu như không phải bỏ lượt nào (trung vị khoảng 15 bước, dưới mức 30). Vì vậy tác dụng của c3 không đến từ việc "giữ lại thứ bị cắt" như giả thuyết nói, mà từ một **bản tóm nhắc lại các kết quả đã thấy, có đánh dấu chỗ thiếu, chỗ lỗi và chỗ còn trang sau**.
- Các nhãn đó khớp đúng hai cụm lớn nhất (`act_on_truncated_results`, `uses_partial_lookup_results`), và cơ chế của c3 có nhắc tới "truncation markers, pagination cues". Mối liên hệ với sổ cụm là có thể, nhưng chưa chứng minh.

### 27.3 Test

| | Test (99 bài) | Bước | Token/bài |
|---|---|---|---|
| H0 (= `b4v7m`, `b4v7q`, `b4v7r`) | 47/99 = 47.5% | 14.3 | 83k |
| **B4 `b4v7s` (H0 + c3)** | **60/99 = 60.6%** | 15.8 | 117k (+40%) |

- **So từng bài với H0:** 24 bài thắng, 11 bài thua (kiểm định dấu một phía p=0.02).
- **Gộp 3 biến thể của cùng một kịch bản** (33 kịch bản): thắng 13, thua 5 (p=0.048).
- **Ước lượng trước bằng nhánh:** c3 chạm 95/99 lượt test, rẽ 190 nhánh, kết quả 43/23 (p=0.009), ước 57.6%. Lần chạy lại đầy đủ cho 60.6%, khớp chiều với ước lượng.
- Đây là **lần đầu B4 vượt H0 trên AppWorld**, sau 5 lượt chạy không gộp được gì (`b4v7l`, `b4v7m`, `b4v7q`, `b4v7r` và lượt `medium` §19).

**Chi phí tiến hoá:** 119M token, gấp 2.75 lần `b4v7r` (43M). Lý do là val lớn gấp 3 và cả ba ý lên tới val (c3, c6, c12) đều chạm hầu như mọi lượt (150–170 nhánh val mỗi ý). Ngoài ra còn 60 lượt H0 val thêm và 329 lần gọi giám khảo (`b4v7r`: 406).

### 27.4 Đọc kết quả

**Đọc kết quả:**
- **Val lớn hơn đã làm đúng việc của nó, theo cả hai chiều.** Nó xác nhận c3 (19/11) và bác hai ý mà hội đồng đã nhận trên train với p≈0.055: c6 (5/19) và c12 (6/14). Nếu val chỉ có 30 lượt như trước, hai ý này có thể đã không bị bác rõ như vậy. Bài học: thắng trên train với p≈0.05 chưa đáng tin. Ý được gộp có p=0.002.
- **Code chết giảm (3/12, `b4v7r` là 4/12), và không còn ý nào đặt điều kiện vào công cụ không tồn tại.** Luật bộ công cụ đã chặn được đúng lỗi của c10/c11 ở `b4v7r`. Ba ý chết còn lại:
  - c5: mẫu lỗi tham số mà nó bắt không khớp lượt nào;
  - c7: kiểm tra câu trả lời cuối, trong khi AppWorld kết thúc bằng một lời gọi trong code, nên có lẽ không có câu trả lời riêng để kiểm;
  - c11: chờ dấu "bị cắt" trong kết quả, nhưng dấu đó gần như không xuất hiện khi giới hạn là 6000 ký tự.
- **Thước đo cụm chưa tạo ra thắng lợi nào.** 5/12 ý dùng `mode:`, nhưng không ý nào làm cụm của mình giảm đúng như dự đoán. c6 còn làm cụm tăng. Ý được gộp dùng chỉ số đếm, và chỉ số đó cũng không đổi rõ. Như vậy lần gộp này lại là kiểu "có lợi theo cách khác với dự đoán", được nhận nhờ lối "benefit: success" của hội đồng chứ không nhờ cơ chế đo hành vi.
- **Cẩn trọng khi đọc con số 60.6%:**
  - (a) Chỉ có một seed.
  - (b) H0 test chỉ có 1 lượt, và H0 dao động mạnh giữa các lượt (train 35/27/33 trên 50). Kiểm định từng cặp (p=0.02) đã tính tới nhiễu này phần nào, nhưng chạy thêm một lượt test cho H0 hoặc B4 sẽ chắc hơn.
  - (c) c3 tốn thêm 40% token. Chưa có đối chứng cùng chi phí cho AppWorld.
  - (d) Chưa tách được phần lợi đến từ bản tóm hay từ các nhãn `[pagination]`/`[incomplete]`. Một đối chứng rẻ là chạy c3 bỏ nhãn.
- **Còn thiếu so với §26.4:**
  - Val giờ đủ cho các ý rộng, nhưng lượt này chưa có ý hẹp nào lên tới val, nên chưa biết val 90 lượt có đủ cho chúng không.
  - Thước đo cụm cần một ý thực sự làm cụm giảm mới chứng minh được giá trị của nó.

## 28. So với đối thủ trên benchmark của họ — Terminal-Bench 2, chạy nhỏ 15 bài test (`tb2small`, B4 `b4tb2`)

Mục tiêu: chạy **code gốc** của hai đối thủ (Meta-Harness, ModularRSI) trên benchmark mà chính họ báo cáo (Terminal-Bench 2.0 qua Harbor), dùng **cùng model** `cx/gpt-6-luna-low` như pipeline của mình, rồi so với H0 và B4 trên cùng tập bài.

### 28.1 Cách chạy

| Nhánh | Code | Ghi chú |
|---|---|---|
| `mh_kira` | Meta-Harness, **điểm xuất phát** `agents.baseline_kira` (Terminus-KIRA, chưa tiến hoá), harbor 0.18 | harness gốc mà vòng tìm kiếm của họ bắt đầu từ đó; đúng lệnh trong repo, chỉ đổi model |
| `mh_art` | Meta-Harness, **harness đã tiến hoá** trong repo artifact riêng (`agent.py`, 76.4% với Opus 4.6), harbor 0.2.0 | KIRA + chụp nhanh môi trường trước vòng lặp; venv riêng của artifact |
| `mr_static` | ModularRSI (fork harbor), chế độ `static` | README của họ ghi rõ chế độ này trả về **bộ module gốc** (bản này không ghim bộ đã tiến hoá), dùng làm đối chứng chưa tiến hoá |
| `mr_dyn` | ModularRSI, chế độ `llm_dynamic`, thư viện `generations/merged_active` | **harness đã tiến hoá**: LLM chọn trong 20 module đã tiến hoá (tiến hoá với DeepSeek-V4-Flash-Preview) cho từng bài |
| `h0` | harness gốc của mình (chỉ có `bash` và `finish`) | adapter `benchmarks/terminal_bench2/adapter.py` |
| B4 | H0 + vòng tiến hoá B4 v7 (2 vòng, seed 0) trên train/val | thiết lập như `b4v7s` §27 (cụm lỗi, ưu tiên ý học được, cổng hồi quy) |

- **Tập bài:** 45 bài TB2 có image ≤1 GB nén, chia ngẫu nhiên thành 20 train, 10 val và 15 test (`benchmarks/terminal_bench2/splits.json`; 8 bài bị loại vì image lớn). Mọi nhánh chấm trên cùng 15 bài test, mỗi bài 1 lượt.
- **Môi trường:** container docker cục bộ (các đối thủ dùng runloop/modal/daytona), image `alexgshaw/<bài>:20251031`, giới hạn thời gian agent theo `task.toml` của từng bài, như Harbor.
- **Model:** mọi nhánh gọi `cx/gpt-6-luna-low` qua cùng gateway (chi phí $0). Bộ chấm là test ẩn của TB2 (chỉ lưu điểm 0/1, không lưu nội dung test).
- **Lỗi hạ tầng được chạy lại:** Docker Hub 429 khi kéo image, gateway hết hạn mức (429, kéo dài khoảng 45 phút, làm hỏng `large-scale-text-editing` ở 4 nhánh và đầu `make-doom-for-mips`), và gateway lỗi 500 (làm `mh_kira` chết ở `train-fasttext`). Trình điều khiển `scripts/tb2_compete.sh` nhận ra các lỗi này (log có "usage limit", hoặc ngoại lệ thuộc nhóm lỗi API) rồi chạy lại. AgentTimeoutError được tính là lỗi thật (bài vẫn được chấm).

### 28.2 Kết quả từng bài (1 = giải được)

| Bài test | mh_kira | mh_art | mr_static | mr_dyn | H0 (= B4) |
|---|---|---|---|---|---|
| bn-fit-modify | 0 | 1 | 1 | 0 | 1 |
| chess-best-move | 0 | 0 | 0 | 0 | 0 |
| circuit-fibsqrt | 0 | 0 | 0 | 0 | 0 |
| code-from-image | 1 | 1 | 1 | 1 | 0 |
| feal-differential-cryptanalysis | 0 | 0 | 0 | 0 | 0 |
| feal-linear-cryptanalysis | 1 | 1 | 0 | 1 | 1 |
| financial-document-processor | 0 | 0 | 1 | 0 | 1 |
| fix-ocaml-gc | 1 | 1 | 1 | 1 | 0 |
| large-scale-text-editing | 0 | 1 | 0 | 1 | 1 |
| make-doom-for-mips | 0 | 0 | 0 | 0 | 0 |
| mcmc-sampling-stan | 1 | 0 | 1 | 1 | 0 |
| multi-source-data-merger | 1 | 1 | 1 | 1 | 1 |
| pypi-server | 1 | 1 | 1 | 1 | 1 |
| train-fasttext | 0 | 0 | 0 | 0 | 0 |
| tune-mjcf | 0 | 1 | 0 | 0 | 1 |
| **Tổng** | **6** | **8** | **7** | **7** | **7** |

- 5 bài không nhánh nào giải được. 10 bài có ít nhất một nhánh giải được, và tập đó trùng hoàn toàn giữa "4 nhánh đối thủ gộp lại" và "cả 5 nhánh".
- **So từng bài, H0 với từng đối thủ** (thắng/thua): với mh_kira 4/3, với mh_art 1/2, với mr_static 3/3, với mr_dyn 3/3. Không cặp nào khác biệt có ý nghĩa (kiểm định dấu, p≈1).

### 28.3 Chi phí mỗi nhánh (trung bình trên 15 bài)

| Nhánh | Giải được | Thời gian agent/bài | Token/bài | Lời gọi LLM/bài | Hết giờ |
|---|---|---|---|---|---|
| mh_kira | 6/15 | 16.7 phút | 10.2M | 143 | 6 |
| mh_art | **8/15** | 19.3 phút | 12.0M | 177 | 7 |
| mr_static | 7/15 | 14.2 phút | 3.2M | 110 | 3 |
| mr_dyn | 7/15 | 19.0 phút | 11.9M | 74 | 4 |
| **H0** | 7/15 | **5.6 phút** | **0.16M** | **24** | 0 |

- Token của các nhánh Harbor lấy từ `agent_result` (input, kể cả phần cache, cộng output). Token của H0 là tổng mà adapter đếm (không tách input/output). Hai cách đếm không hoàn toàn giống nhau, nhưng chênh lệch khoảng 20–75 lần thì không thể do cách đếm.
- H0 rẻ vì mỗi lượt ngắn: trung bình 24 lời gọi, và lượt kết thúc sớm: cả 42 lượt train H0 đều kết thúc bằng lời gọi `finish`, trung bình sau 16 bước (giới hạn 100).
- *Đính chính (xem §30):* bản trước của mục này ghi rằng lượt dừng vì model ngừng gọi công cụ và không lượt nào gọi `finish`. Điều đó **sai**. Con số lấy từ phần đặc trưng của B4, mà phần này đo sai công cụ kết thúc trên TB2. Harness đối thủ chạy tới 74–177 lời gọi, và nhiều lượt chạy tới hết giờ.

### 28.4 B4 trên TB2

H0 train: 7/20 và 8/20 (2 lượt). H0 val: 4/10 và 4/10. B4 chạy 2 vòng, mỗi vòng 3 ý, mỗi ý được đánh giá bằng rẽ nhánh trên 8 lượt train tại điểm kích hoạt.

| Vòng | Ý | Thước đo | Điều kiện kích hoạt (số lượt có) | Hành vi đổi? (8 nhánh) | Thắng/thua | Kết cục |
|---|---|---|---|---|---|---|
| 1 | c1 khởi động lại hội thoại khi kẹt | `mode:premature_task_abandonment` ↓ | lỗi, hoặc ≥2 lời gọi không ra kết quả mới (30/40) | 0.5→0.375, không rõ | 1/1 | không hiệu quả |
| 1 | c2 pha kiểm tra cuối | `answered` ↑ | ≥75% số bước mà chưa `finish` (3/40) | 0→0 *(đo sai, xem §30)* | 1/0 | không hiệu quả |
| 1 | c3 ngữ cảnh ưu tiên bằng chứng | `mode:validation_scope_drift` ↓ | lịch sử ≥12k ký tự (18/40) | 0.375→0.875, **ngược** | 1/0 | không hiệu quả |
| 2 | c4 lời gọi phụ đọc lỗi | `mode:validation_scope_drift` ↓ | lỗi (30/40) | 0.375→0.375 | 0/1 | không hiệu quả |
| 2 | c5 sổ ghi chép trong lượt | `mode:ungrounded_debugging` ↓ | lỗi hoặc kết quả trùng (30/40) | 0.125→0.375, ngược | 1/1 | không hiệu quả |
| 2 | c6 công cụ tìm trong kết quả đã có | `obs_chars/n_actions` ↓ | kết quả >6000 ký tự (16/40) | 1310→1293 | 1/1 | không hiệu quả |

- Sổ cụm: 25 lượt sai train được xếp vào 6 cụm (`ungrounded_debugging` 9, `validation_scope_drift` 5, `test_doesnt_cover_claim` 3, `premature_task_abandonment` 3, `unsupported_data_interpretation` 3, `unsafe_request_compliance` 2).
- Mỗi vòng có thêm 1 ý bị loại trước khi viết code vì đặt điều kiện vào `finish`: `require_completion_evidence` (vòng 1) và `require_grounded_finish` (vòng 2), cả hai đều có `when: is_finish == 1`.
- *Đính chính (xem §30):* bản trước ghi rằng luật "điều kiện phải có ở ≥2 lượt" đã chặn đúng. Thật ra đây là **lỗi**: B4 chỉ biết tên công cụ kết thúc của BrowseComp-Plus. Trên TB2, mọi đặc trưng dựa vào `finish` (`is_finish`, `answered`, `answer_len`) đều đọc ra 0, trong khi thực tế cả 40 lượt đều gọi `finish`. Vì vậy hai ý trên bị loại oan. Ý c2 thì đo bằng `answered`, một thước đo luôn bằng 0, nên kết quả "0→0" của nó không có nghĩa.
- Không ý nào được gộp, nên **B4 cuối = H0**, và test của B4 dùng chính lượt test H0: 7/15. Ước lượng rẽ nhánh trên test cũng cho gain 0 (không ý nào được gộp).
- **Chi phí tiến hoá:** 96 lượt rẽ nhánh, 6.6M token, khoảng 1.8 giờ thời gian agent (chưa tính lời gọi giám khảo và đề xuất). Như vậy toàn bộ vòng tiến hoá B4 tốn token chưa bằng 1 bài test của mh_art (12M).

### 28.5 Đọc kết quả

**Đọc kết quả:**
- **Với cùng model luna, H0 ngang hàng với cả bốn nhánh đối thủ trên 15 bài này:** 7/15, so với 6–8/15. Khác biệt lớn nhất là 1 bài (mh_art 8). Với 15 bài và 1 lượt mỗi bài, khác biệt 1–2 bài nằm trong nhiễu (kiểm định dấu từng cặp p≈1). Kết luận an toàn là "không thấy đối thủ hơn H0", **không phải** "H0 hơn".
- **Bản đã tiến hoá so với bản gốc của chính họ, với luna:** Meta-Harness 6 → 8 (+2, bài thắng/thua 3/1), ModularRSI 7 → 7 (thắng/thua 2/2). Họ công bố 76.4% cho bản tiến hoá của Meta-Harness (Opus 4.6; README không ghi điểm của bản gốc KIRA cùng điều kiện), và 47.57% → 52.43% cho ModularRSI (DeepSeek). Trên 15 bài thì +2 bài vẫn nằm trong nhiễu, nên chưa thấy rõ phần tiến hoá của họ chuyển được sang luna.
- **Chi phí khác nhau rất xa.** H0 dùng ít hơn khoảng 20–75 lần token và nhanh hơn khoảng 2.5–3.5 lần. Harness đối thủ được thiết kế để chạy lâu (nhiều vòng tự kiểm, giữ lịch sử dài) với model mạnh. Với luna, phần chạy thêm đó không đổi được thành điểm trên tập bài này.
- **Bài mỗi bên giải được khác nhau, và điều đó gợi ý chỗ để cải thiện H0:**
  - H0 trượt `code-from-image`, `fix-ocaml-gc` và `mcmc-sampling-stan`, trong khi 3–4 đối thủ giải được. Cả ba là bài dài, trong khi H0 thường gọi `finish` sớm (trung bình 16 bước trên train). Nghi vấn chính là H0 **nộp bài sớm khi chưa kiểm chứng**, nhưng điều này chưa được kiểm chứng trên lượt test. Riêng `code-from-image` có thể cần công cụ xem ảnh mà H0 không có (cũng chưa kiểm chứng).
  - Ngược lại, H0 giải được `financial-document-processor` và `tune-mjcf`, những bài chỉ 1 đối thủ giải được.
- **B4 không tìm được gì để gộp trên TB2.** Cả 6 ý đều "không hiệu quả": code không làm hành vi đổi như giả thuyết nói. Ba lý do có thể:
  - (a) train nhỏ (20 bài, 40 lượt H0, 25 lượt sai), nên mỗi ý chỉ được thử trên 8 nhánh;
  - (b) điều kiện kích hoạt gần như không phân biệt lượt đúng và lượt sai (ví dụ "có lỗi" có ở 30/40 lượt);
  - (c) *(thêm sau, §30)* lỗi đo công cụ kết thúc đã loại oan cả hai ý nhắm vào lúc nộp bài (`is_finish == 1`).

  *Đính chính:* bản trước ghi rằng không ý nào nhắm vào việc dừng sớm. Điều đó sai: proposer của B4 có đề xuất, nhưng bị lỗi đo chặn trước khi viết code.
- **Độ công bằng, cần đọc kèm:**
  - Hai nhánh đã tiến hoá (`mh_art`, `mr_dyn`) được tiến hoá với model khác (Opus 4.6 / DeepSeek) trên hạ tầng của họ. Ở đây chúng được chạy **cố định** với luna, chưa được tiến hoá lại cho luna. Hai nhánh còn lại (`mh_kira`, `mr_static`) là điểm xuất phát chưa tiến hoá của họ. B4 thì tiến hoá với luna. Một so sánh đầy đủ hơn là chạy vòng tìm kiếm của chính họ với luna; vòng tìm kiếm của Meta-Harness còn dùng chính tập chấm.
  - Khác biệt hạ tầng: docker thay cho runloop/modal, đổi model, terminal-bench cài từ PyPI, gắn thêm chứng chỉ CA, lọc image ≤1 GB, và artifact chạy trên harbor 0.2.0 với daytona<2.
  - Harness đối thủ chết ngay khi gặp một lỗi gateway, còn H0 tự thử lại. Các lượt chết vì hạ tầng đã được chạy lại cho mọi nhánh, nên kết quả trên không bị lệch vì chuyện này.
  - Mỗi nhánh 1 lượt trên 15 bài. Muốn phân biệt chênh lệch 1–2 bài cần thêm lượt (3 lượt × 15 bài) hoặc thêm bài.
- **Bước tiếp theo đáng làm:**
  - (1) Sửa lỗi đo công cụ kết thúc rồi chạy lại B4, để các ý dạng "gọi `finish` mà chưa có bằng chứng hoàn thành -> từ chối, nhắc kiểm chứng" được thử thật (đã làm, §30).
  - (2) Chạy thêm 2 lượt test cho H0 và mh_art để biết mức chênh 1 bài có thật không.
  - (3) Nếu muốn so công bằng phần tiến hoá, chạy vòng tìm kiếm của ModularRSI (rẻ hơn Meta-Harness) với luna trên cùng train/val.

## 29. Chạy vòng tiến hoá của đối thủ xuất phát từ H0 — Terminal-Bench 2, luna (`mh_h0`, `mr_h0`)

Mục tiêu: so **pipeline tiến hoá** của hai đối thủ với B4, cùng điểm xuất phát. H0 được port sang dạng ứng viên mà mỗi bên dùng, rồi chạy vòng tìm kiếm của Meta-Harness (MH) và vòng tiến hoá module của ModularRSI (MR) bằng code gốc của họ. Cả hai dùng luna (`cx/gpt-6-luna-low`), 20 bài train TB2 như B4, và ngân sách cỡ B4. Bản cuối của mỗi bên chấm trên 15 bài test của §28.

> **Lỗi hạ tầng được chạy lại** (chi tiết ở `results/tb2/logs/s29_notes.md`): (1) đĩa đầy hai lần khi test MH và tiến hoá MR chạy song song; lượt hỏng đã được cất và chạy lại; (2) Docker Hub 429 sau khi dọn image, làm mất 1 bài ở module context_mgmt của MR, và lượt observation phải chạy lại; (3) gateway hết hạn mức từ 09:40 tới khoảng 14:45 UTC, làm 12/15 lượt test MR chết sau vài bước; 12 lượt này được chạy lại sau khi gateway mở; (4) verifier của fix-ocaml-gc (H0 qua runner MH) treo ở `apt-get`, nên bài này được chạy lại; (5) code-from-image (test MR) hết đĩa máy chủ khi agent cài torch, nên được chạy lại riêng. Các lượt hỏng được cất riêng, không tính điểm. Lượt tiến hoá và lượt test MH không dính lỗi hạn mức (0 file có "usage limit").

### 29.1 Cách chạy

| Nhánh | Pipeline | Điểm xuất phát | Ngân sách |
|---|---|---|---|
| MH-từ-H0 | `meta_harness.py` gốc: proposer (claude CLI, gọi luna) đọc log/ứng viên cũ, viết ứng viên mới, chấm trên 20 bài train | `agents/h0_seed.py` (port H0 1 file: bash + finish, 100 bước, temperature 0) | 5 vòng, 1 ứng viên/vòng, 1 lượt/bài |
| MR-từ-H0 | vòng tiến hoá module của ModularRSI: mỗi module (tools, agent_loop, context_mgmt, observation, verification) 5 bài × 3 lượt, editor đọc trajectory rồi đề xuất sửa, chỉ giữ khi qua cổng | `h0_modules` (H0 tách thành 5 module của MR) | 5 module nối tiếp, rồi gộp |
| B4 | §28.4 | H0 | 2 vòng × 3 ý |

- Proposer MH chỉ thấy train. Đã kiểm 16 transcript của proposer: 0 lần nhắc tên bài val/test.
- Test MH chạy qua runner của MH (`scripts/run_eval.sh`). Test MR chạy qua runner của MR (`evaluate.sh`, `llm_dynamic`, max_turns 200, mặc định của họ). H0 ở §28 chạy qua adapter của mình. Để tách ảnh hưởng của runner, có chạy thêm `h0_seed` qua runner MH.

### 29.2 Trên train (20 bài, 1 lượt)

| Vòng MH | Ứng viên | Train |
|---|---|---|
| 0 | `h0_seed` (mốc) | 6/20 |
| 1 | `verified_finish_gate`: chỉ nhận `finish` khi vừa có một lệnh kiểm tra chạy thành công, nếu không thì từ chối và yêu cầu kiểm tra | **8/20** (frontier) |
| 2 | `general_check_recognition` (nới cách nhận ra lệnh kiểm tra) | 8/20 |
| 3 | `shorter_recent_context` | 8/20 |
| 4 | `compact_history_state` | 8/20 |
| 5 | `repeated_command_loop_breaker` | 7/20 |

- Mốc 6/20 có thể thấp: 3 bài của mốc lỗi vì đầy đĩa (build-cython-ext, vulnerable-secret, write-compressor). H0 qua adapter của mình được 7/20 và 8/20 (§28.4). Như vậy +2 bài của MH trên train nằm trong nhiễu.
- Hai bài torch-* lỗi đĩa ở mọi ứng viên (verifier cài torch vài GB). Lỗi này ảnh hưởng đều mọi ứng viên, không làm lệch thứ hạng.

**MR, từng module** (cặp đúng/sai = bài có cả lượt đạt và lượt trượt trong 3 lượt):

| Module | Bài (đạt/3 lượt) | Phát hiện | Sửa được giữ |
|---|---|---|---|
| tools | 3, 1, 1, 2, 1 | 4 | 0 |
| agent_loop | 0, 0, 0, 2, 1 | 5 | 0 |
| context_mgmt | 3, 2, 2, 0 (1 bài loại do Docker Hub 429) | 3 | 0 |
| observation | 0, 3, 0, 0, 0 | 4 | 0 |
| verification | 3, 2, 1, 3, 0 | 3 | 0 |

- 19 phát hiện, **0 phát hiện quy cho đúng module đang mở**, khoảng 6 phát hiện luna trả sai định dạng ("no finding parsed"). **Bản cuối của MR giống hệt H0 port** (`diff -r` không khác), nên bước gộp không có gì để gộp.
- Hành vi quan sát được ở editor luna: dừng sau 3–4 bước (giới hạn 80), và đọc trajectory bằng đường dẫn tương đối nên gặp "file not found". Code gốc cho đọc đường dẫn tuyệt đối mà prompt đã đưa. Đây là cách pipeline MR chạy với luna, không phải lỗi port, nên tôi giữ nguyên, không sửa prompt của họ.
- Nhiều bài 0/3 hoặc 3/3, nên lens "contrast" (so lượt đúng với lượt sai) thiếu bằng chứng. Đây cũng là vấn đề B4 gặp ở §28.4: train nhỏ.

### 29.3 Trên test (15 bài, 1 lượt, 1 = giải được)

| Bài test | H0 (adapter mình, = B4) | H0 qua runner MH | MH-từ-H0 (`verified_finish_gate`) | MR-từ-H0 (= H0 port, runner MR) |
|---|---|---|---|---|
| bn-fit-modify | 1 | 1 | 0 | 0 |
| chess-best-move | 0 | 0 | 0 | 0 |
| circuit-fibsqrt | 0 | 0 | 0 | 0 |
| code-from-image | 0 | 1 | 1 | 1 |
| feal-differential-cryptanalysis | 0 | 0 | 0 | 0 |
| feal-linear-cryptanalysis | 1 | 0 | 1 | 0 |
| financial-document-processor | 1 | 0 | 0 | 1 |
| fix-ocaml-gc | 0 | 1 | 1 | 0 |
| large-scale-text-editing | 1 | 1 | 1 | 0 |
| make-doom-for-mips | 0 | 0 | 0 | 0 |
| mcmc-sampling-stan | 0 | 0 | 0 | 0 |
| multi-source-data-merger | 1 | 1 | 1 | 1 |
| pypi-server | 1 | 1 | 1 | 1 |
| train-fasttext | 0 | 0 (hết giờ) | 0 (hết giờ) | 0 |
| tune-mjcf | 1 | 1 | 0 (hết giờ) | 1 |
| **Tổng** | **7/15** | **7/15** | **6/15** | **5/15** |

Lần chạy đầu của fix-ocaml-gc (H0 qua runner MH) hết giờ, rồi verifier treo. Lần chạy lại đạt.

**Chi phí test (trung bình/bài):**

| Nhánh | Thời gian agent | Token | Lời gọi LLM | Hết giờ |
|---|---|---|---|---|
| H0 (adapter mình) | 5.6 phút | 0.16M | 24 | 0 |
| H0 qua runner MH | 6.4 phút | 0.19M | 25 | 1 |
| MH-từ-H0 | 11.4 phút | 0.47M | 53 | 2 |
| MR-từ-H0 (runner MR) | 4.8 phút | 0.10M | 13 | 0 |

### 29.4 Chi phí tiến hoá

| Pipeline | Lượt chạy agent | Token agent | Thời gian | Phần LLM ngoài agent |
|---|---|---|---|---|
| MH (5 vòng) | 100 lượt ứng viên (+20 lượt mốc, +5 smoke) | ≈18.2M (ứng viên) | ≈87 phút tường chấm ứng viên (4 song song) | proposer 5 phiên, 88 lượt, ≈37 phút, ≈1.3M token vào + 44k ra |
| MR (5 module) | 73 lượt solver | 3.5M | 1.56 giờ agent, ≈2.3 giờ tường | editor 19 phiên, 44 bước, 0.31M token |
| B4 (2 vòng) | 96 lượt rẽ nhánh | 6.6M | ≈1.8 giờ agent | giám khảo + đề xuất (chưa đếm) |

Số lượt chạy của ba bên cùng cỡ. MH tốn token gấp khoảng 3 lần B4, vì ứng viên của MH chạy lượt dài hơn (ứng viên frontier 0.31M token/bài train).

### 29.5 Đọc kết quả

- **Với cùng điểm xuất phát H0 và ngân sách cỡ nhau, không pipeline nào cho bản tốt hơn H0 trên test:** MH 6/15, MR 5/15 và B4 7/15, so với H0 7/15 (qua adapter mình hoặc runner MH).
  - **MH** tìm được một ứng viên hơn 2 bài trên train. Mức này nằm trong nhiễu vì mốc bị lỗi đĩa. Trên test, khi so cùng runner MH, ứng viên này được 6, còn H0 được 7. Từng bài: thắng feal-linear; thua bn-fit-modify và tune-mjcf (tune-mjcf thua vì hết giờ).
  - **MR** không giữ được bản sửa nào, nên bản cuối chính là H0. 5/15 là điểm của H0 chạy qua runner MR.
  - **B4** cũng không gộp được ý nào (§28.4).
  - Cả ba pipeline đều kết thúc ở H0 hoặc gần H0.
- **Ý MH tìm ra nhắm đúng chỗ mà §28.5 nghi ngờ:** H0 nộp bài (`finish`) sớm khi chưa kiểm chứng. "Cổng `finish` cần kiểm tra gần đây" làm lượt dài hơn (53 so với 24 lời gọi/bài) nhưng không đổi được thành điểm trên test.
  - Hai bài mà ứng viên này "gỡ" được so với §28, code-from-image và fix-ocaml-gc, thì H0 qua cùng runner MH cũng giải được.
  - *Đính chính (xem §30):* bản trước ghi rằng B4 không đề xuất ý nào nhắm vào việc kết thúc, và proposer của MH chọn chỗ sửa tốt hơn B4. Điều đó **sai**. Proposer của B4 có đề xuất đúng loại ý này ở cả hai vòng (`require_completion_evidence`, `require_grounded_finish`). Cả hai bị loại trước khi viết code vì lỗi đo công cụ kết thúc trên TB2. Chỗ yếu nằm ở khâu đo của B4, không phải ở khâu đề xuất.
- **Runner và nhiễu từng lượt lớn cỡ chênh lệch giữa các pipeline:**
  - Cùng harness H0, ba runner cho 7, 7 và 5/15. Hai lượt 7/15 chỉ trùng nhau 5 bài đạt.
  - Runner MR cho lượt ngắn hơn hẳn (13 so với 24–25 lời gọi/bài), có lẽ vì cách loop của MR kết thúc lượt. Tôi chưa kiểm tra điều này.
  - Riêng fix-ocaml-gc cùng harness cùng runner: lần đầu hết giờ, lần sau đạt.
  - Với 15 bài và 1 lượt/bài, chênh 1–2 bài không phân biệt được.
- **MR với luna hầu như không có bằng chứng để sửa:** editor chạy ngắn và hay trả sai định dạng, và 5 bài × 3 lượt thường không có cặp đúng/sai. Đây là kết quả trên 1 seed, 5 bài mỗi module.
- **Chi phí:**
  - Phần tiến hoá: MR rẻ nhất (3.5M token agent), B4 6.6M, MH đắt nhất (≈18M + proposer).
  - Phần test: bản cuối của MH tốn token gấp khoảng 3 lần H0.
- **Bài học cho B4:** ý "nộp bài mà chưa có bằng chứng hoàn thành" là ứng viên chung của cả MH và B4. Với B4, nó chỉ bị chặn bởi lỗi đo (đã sửa và chạy lại ở §30). Muốn biết ứng viên kiểu này có giúp thật không, cần thêm lượt (≥3 lượt × 15 bài), vì nhiễu từng lượt lớn.

## 30. Sửa lỗi đo công cụ kết thúc của B4 và chạy lại trên TB2 (`b4tb2b`)

### 30.1 Lỗi
- B4 lấy tên công cụ nộp bài từ một bảng viết tay. Bảng này chỉ có BrowseComp-Plus. Trên TB2 (công cụ `finish`), mọi đặc trưng dựa vào việc nộp bài đều đọc ra 0: `is_finish`, `answered`, `answer_len`. Thực tế cả 42 lượt train H0 đều kết thúc bằng `finish` (42 trong 659 lời gọi, trung bình 16 bước).
- **Hậu quả ở lượt `b4tb2` (§28):**
  - (1) Hai ý kiểm tra lúc nộp bài (`require_completion_evidence`, `require_grounded_finish`, cả hai có `when: is_finish == 1`) bị loại trước khi viết code, với lý do "tình huống không xuất hiện".
  - (2) Ý c2 được chấm bằng `answered`, một thước đo luôn bằng 0.
  - (3) Proposer được cho biết "không lượt nào gọi `finish`", và chính tôi đã chép điều đó vào §28–§29. Các chỗ này đã được đính chính ngay trong §28–§29.
- AppWorld không bị ảnh hưởng (lượt kết thúc do môi trường báo xong, không qua công cụ nộp bài). BCP cũng không bị ảnh hưởng (có trong bảng).

### 30.2 Sửa
- `b4_repertoire.resolve_finish`: tên công cụ nộp bài được lấy từ chính các lượt đã lưu, không viết tay theo benchmark. Thứ tự ưu tiên:
  - trường `finish_tool` của sự kiện `task` (runner giờ ghi trường này, `benchmarks/common.py`);
  - nếu không có, lời gọi cuối của các lượt có `outcome.stopped == "finish"`.
- `finish_check`: dừng hẳn lượt chạy nếu có lượt kết thúc bằng nộp bài mà không xác định được công cụ, hoặc nếu công cụ tìm được không kết thúc ít nhất nửa số lượt đó. Tức là đặc trưng không được phép mâu thuẫn với cách lượt chạy thực sự kết thúc.
- Kiểm tra trên dữ liệu thật:

  | Benchmark | Công cụ tìm được | Cách lượt kết thúc |
  |---|---|---|
  | BCP | `finish` | 166 lượt nộp bài |
  | AppWorld | không có | 154 lượt `done` |
  | TB2 | `finish` | 42 lượt nộp bài |

  Trên TB2, `answered` đổi từ 0/42 thành 42/42.
- Test: `tests/test_b4_finish.py` (4 test). Cả bộ: 100 test đều qua.

### 30.3 Chạy lại (cùng cài đặt với `b4tb2`: seed 0, 2 vòng, cùng H0 train/val/test)

| Vòng | Ý | Thước đo | Điều kiện (số lượt có, /40) | Hành vi đổi? (8 nhánh) | Thắng/thua | Kết cục |
|---|---|---|---|---|---|---|
| 1 | c1 khởi động lại hội thoại khi kẹt | `stale_streak` ↓ | ≥2 lời gọi không ra kết quả mới (4) | 0→0.25, ngược | 0/0 | không hiệu quả |
| 1 | c2 pha kiểm tra sau 70% số bước | lời gọi lặp ↓ | ≥70% số bước (3) | 0→0.125, ngược | 1/0 | không hiệu quả |
| 1 | c3 thu gọn ngữ cảnh | `tokens` ↓ | lịch sử ≥12k ký tự (18) | 29.6k→27.8k, 4 đúng hướng / 4 ngược | 1/2 | không hiệu quả |
| 2 | c4 gom lệnh kiểm tra | `steps` ↓ | ≥10 lời gọi liền cùng công cụ, chưa nộp (14) | 7.5→8.75, ngược | 1/0 | không hiệu quả |
| 2 | c5 lời gọi phụ chẩn đoán lỗi | `n_errors` ↓ | có lỗi (30) | 1.6→3.0, ngược | 1/0 | không hiệu quả |
| 2 | c6 sổ ghi chép trong ngữ cảnh | `stale_streak` ↓ | lịch sử >12k ký tự (18) | 0→0.125, ngược | 0/0 | không hiệu quả |

- Không ý nào được gộp, nên **B4 cuối = H0 = 7/15 trên test**, giống lượt cũ. Chi phí tiến hoá: 96 nhánh, 10.8M token. Riêng một nhánh của c1 trên `protein-assembly` đã tốn 1.6M token. Lượt cũ tốn 6.6M.
- **Ý kiểm tra lúc nộp bài giờ qua được cổng tiền điều kiện**, nhưng **vẫn chưa được viết code**:
  - Proposer đề xuất ý này ở cả hai vòng: vòng 1 là `artifact_evidence_gate`, vòng 2 là `require_artifact_verification` (verifier, `when: is_finish == 1`). Điều kiện có ở 40/40 lượt, đúng như thực tế.
  - Mỗi vòng chỉ viết code 3/5 ý. Thứ tự viết code chỉ đổi khi có bằng chứng quan sát rõ, hoặc khi điều kiện chênh ≥0.2 giữa lượt sai và lượt đúng.
  - Ý này có chênh bằng 0 (nộp bài có ở mọi lượt) và không có bằng chứng quan sát. Nó vì thế giữ nguyên chỗ proposer đặt, tức vị trí cuối ở cả hai vòng.
  - Chú ý là các ý khác cũng không được ưu tiên (chênh của chúng đều <0.2). Vậy luật xếp thứ tự không *đẩy lùi* ý này, mà chỉ không *kéo lên*.

### 30.4 Đọc kết quả
- **Sửa lỗi không đổi kết quả cuối trên TB2:** B4 vẫn = H0, và 6/6 ý đã thử đều không làm hành vi đổi như giả thuyết. Ở 5/6 ý, hành vi còn đổi theo hướng *ngược* với dự đoán. Cùng cài đặt, cùng train nhỏ (8 nhánh mỗi ý), nên điểm yếu "thiếu lực thống kê" ở §28.5(a) vẫn còn nguyên.
- **Câu hỏi "ý kiểm tra lúc nộp bài có giúp không" vẫn chưa được B4 trả lời.**
  - Bằng chứng duy nhất hiện có là từ Meta-Harness (§29). Ý gần giống ("cổng `finish` cần kiểm tra gần đây") cho train 6→8/20 nhưng test 6/15, so với H0 7/15 qua cùng runner. Tức chưa thấy ý này giúp trên test.
- **Điểm yếu mới của B4 thấy được:** với điều kiện xuất hiện ở *mọi* lượt (nộp bài, bước đầu, …), cách xếp thứ tự hiện tại không có thông tin gì để xếp, và ý rơi về chỗ proposer đặt.
  - Một cách sửa tổng quát là đo độ phân biệt trên *nội dung* của bước thoả điều kiện thay vì chỉ đo việc điều kiện có xảy ra hay không. Ví dụ: lúc nộp bài, lượt sai có ít bằng chứng kiểm chứng gần đó hơn lượt đúng không.
  - Một cách khác là để mỗi vòng viết code đủ cả 5 ý khi ngân sách cho phép.
  - Hai cách này chưa làm.

## 31. Nhiều bài hơn + bốn ý cải tiến cho B4 — Terminal-Bench 2 (`tb2mid`, B4 `b4tb2m`)

### 31.1 Vì sao phải đổi cách đo
- Ở §28–§30 mỗi ý chỉ được thử trên khoảng 8 nhánh. Nguyên nhân không nằm ở số lần chạy lại: trong 40 lượt train đã lưu, **chỉ 8 lượt phát lại đúng** (replay khớp từng quan sát).
- Các lượt còn lại lệch vì những thứ thay đổi mỗi lần chạy: dấu thời gian, PID, mã băm, tên tháng ("Nov" khi lưu, "Dec" khi phát lại). Lượt nào lệch thì không rẽ nhánh được, nên mỗi ý chỉ có tối đa ~8 nhánh.

### 31.2 Thay đổi
**Thêm bài (`tb2mid`):**
- Chia 36 bài chưa dùng của TB2 ngẫu nhiên (`Random(seed+1)`) thành `train2` (18) và `test2` (18).
- Kết quả: train 38 bài × 2 lượt, val 10 × 2, test 33 (15 bài cũ + 18 mới).
- H0 trên `tb2mid`: train 15/38 và 16/38, val 4/10 ×2, **test 13/33** (bài cũ 7/15, bài mới 6/18).

**Phát lại khớp hơn (`baselines/b4_diff.py`):**
- Chuẩn hoá các token dễ đổi trước khi so khớp yêu cầu và quan sát: dãy số → `#`, mã hex → `H`, tên tháng/thứ → `D`, gộp khoảng trắng.
- Rẽ nhánh theo tiền tố: lượt không khớp hoàn toàn vẫn rẽ nhánh được nếu điểm rẽ nằm trong đoạn đầu còn khớp.
- Phát lại khô (`ReplayEnv`): khi chỉ cần biết code mới có chạm lượt nào không, B4 trả lại quan sát đã lưu thay vì chạy lại docker. Một lần kiểm tra code giảm từ ~1–1.5 giờ xuống vài phút.
- Kết quả: **56/76 lượt train phát lại đúng hoàn toàn** (trước: 8/40); 20 lượt còn lại rẽ nhánh được theo tiền tố; không lượt nào bị loại. Mỗi ý giờ có 12 nhánh ở bước thăm dò.

**Bốn ý:**
1. **Đối chứng cùng chi phí** (`B4_CONTROL`): nếu ý làm lượt dài hơn ≥1.2 lần, nó phải thắng luật "mù" `control_min_steps_finish` (từ chối mọi lần nộp bài trước bước N, N = số bước trung bình của ý) trên cùng các nhánh, trước khi được xét trên val. Nếu được gộp, luật này cũng được chạy trên test để so.
2. **Thử được ý kiểm tra lúc nộp bài:**
   - Với điều kiện có ở hầu hết mọi lượt (như `is_finish`), độ phân biệt được đo trên *nội dung* của bước thoả điều kiện (đặc trưng tốt nhất theo |2AUC−1|, ngưỡng `B4_CONTENT_DISC=0.4`).
   - Thêm đặc trưng bước `errors_so_far`, `since_error`, `new_so_far`.
   - Mỗi vòng viết code đủ cả 5 ý (`B4_N_CAND=5`).
3. **Tách lợi ích khỏi hành vi dự đoán** (`B4_DECOUPLE`): ý được đi tiếp sang bước sàng lọc nếu thắng nhiều nhánh hơn thua, kể cả khi hành vi không đổi như dự đoán.
4. **Proposer đọc trace thô** (`B4_RAW`): prompt có thêm đoạn trích thô (lời model, lời gọi, quan sát) của từng cặp lượt đúng/sai cùng bài, tối đa 24k ký tự.

**Sửa trong lúc chạy:**
- **Hành động gắn với số đếm cộng dồn:**
  - Code của c1 khởi động lại hội thoại "khi `errors_so_far >= 3`". Số đếm này không bao giờ giảm, nên sau lỗi thứ ba code khởi động lại ở *mọi* bước. Cả 12 nhánh chạy hết 100 bước, trong khi các lượt gốc dừng sau 8–32 bước. Bản sửa lỗi của B4 giữ nguyên lỗi này.
  - Đã thêm vào prompt viết code luật tổng quát: số đếm "đến giờ" không giảm, nên hành động phải xảy ra một lần ở bước điều kiện bắt đầu đúng, hoặc đặt lại số đếm. Định nghĩa đặc trưng giờ ghi "(never decreases)".
  - Phản hồi sửa lỗi giờ nói rõ khi phần lớn nhánh của các lượt vốn dừng kịp lại chạy tới giới hạn bước (`runaway`).
  - Lượt chạy dùng cache nên c1 **không được viết lại**. Ý khởi động lại vì vậy vẫn chưa được thử đúng.
- **Docker Hub:** bộ giữ ổ đĩa xoá image để lấy chỗ, nên một nhánh của c9 phải kéo image lại và gặp lỗi 429 (giới hạn tần suất). Chỉ 1/216 nhánh bị lỗi này.
- Test: 112 test đều qua.

### 31.3 Kết quả (seed 0, 2 vòng × 5 ý, cùng H0)

| Vòng | Ý | Thước đo | Điều kiện (lượt có /76; sai / đúng) | Chạm | Hành vi (nhánh) | Thắng/thua |
|---|---|---|---|---|---|---|
| 1 | c1 khởi động lại khi kẹt | `stale_streak` ↓ | 21; 36% / 16% | 38% | 0.58→6.17, 1 đúng / 11 ngược (chạy tới giới hạn bước) | 0/1 |
| 1 | c2 khám phá rồi kiểm chứng | cụm "phân tích vội" ↓ | 7; 16% / 0% | 12% | 0.86→0.71, 1/0 | 0/0 |
| 1 | c3 sổ bằng chứng | `distinct_results` ↑ | 60; 82% / 74% | 100% | 7.8→11.3, 7/3 | 2/5 |
| 1 | c4 giữ bằng chứng quyết định trong ngữ cảnh | cụm "vá mù sau lỗi" ↓ | 60 | 80% | 0.83→0.83, 0/0 | 0/2 |
| 1 | c5 **kiểm tra trước khi nộp bài** (verifier) | cụm "vá mù sau lỗi" ↓ | 53; 73% / 65% (`is_finish and errors_so_far >= 1`) | 11% | 0.17→0.17, 0/0 | 0/0 |
| 2 | c6 tra lại bằng chứng khi kết quả lặp | `stale_streak` ↓ | 14; 29% / 3% | 27% | 2.5→1.75, 6/3 | 0/0 |
| 2 | c7 chẩn đoán lỗi | cụm "đổi công cụ liên tục" ↓ | 53 | 78% | 0.83→0.75, 1/0 | 0/0 |
| 2 | c8 xem kỹ kết quả dài | `distinct_results` ↑ | 54 | 73% | 13.4→13.7, 4/6 | 1/1 |
| 2 | c9 sửa lệnh shell lỗi (tool_policy) | `n_errors` ↓ | 53 | 29% | 7.9→3.5, 6/2 (11 nhánh) | 0/1 |
| 2 | c10 giữ cấu trúc kết quả dài | ký tự quan sát / lời gọi ↓ | 54 | 73% | 127.7k→4.3k, 6/5 | 0/2 |

- Cả 10 ý đều **không hiệu quả** (hành vi không đổi rõ, kể cả sau một lần sửa). Không ý nào được gộp, nên **B4 cuối = H0 = 13/33 trên test** (train 0.41, val 0.40).
- Chi phí tiến hoá: 216 nhánh, 46M token (54M tính cả phần phát lại). Lượt `b4tb2b`: 96 nhánh, 10.8M.
- **Bốn ý có được dùng không:**
  - (1) Đối chứng cùng chi phí: **không chạy**, vì không ý nào tới bước val.
  - (2) Ý kiểm tra lúc nộp bài: **lần đầu được viết code và thử (c5)**.
    - Độ phân biệt theo nội dung lúc nộp bài là 0.27 (lượt sai có trung bình 4.8 lỗi trước đó, lượt đúng 1.1), dưới ngưỡng 0.4. Ý này được viết code chỉ vì mỗi vòng viết đủ 5 ý.
    - Cả 3 lần viết code đều chỉ chạm 6/56 lượt: code chỉ chặn khi kết quả *gần nhất* là lỗi, hẹp hơn điều kiện "đã có lỗi".
    - Trên 6 nhánh: 0 thắng, 0 thua.
  - (3) Tách lợi ích khỏi hành vi: **không kích hoạt**, vì không ý nào thắng nhiều hơn thua.
  - (4) Trace thô: có trong cả hai prompt (2 cặp đúng/sai mỗi vòng). Các ý vòng 2 (tra lại kết quả lặp, sửa lệnh shell, giữ cấu trúc kết quả) cụ thể hơn vòng 1, nhưng không đo được phần đóng góp riêng của trace thô.

### 31.4 Đọc kết quả
- **Đính chính (§32): kết luận "các ý đang làm hại" ở bản trước của mục này là sai.**
  - Gộp cả 215 nhánh: 7 thắng trên 163 nhánh rẽ từ lượt sai, 22 thua trên 52 nhánh rẽ từ lượt đúng. Nhưng 21/22 lần thua nằm trên 7 bài mà chính H0 chỉ giải được 1 trong 2 lượt (bài "lúc được lúc không"). Rẽ nhánh lại một lượt đúng may mắn của bài như vậy thì thua là chuyện thường.
  - Trên 16 bài H0 giải được ở mọi lượt: chỉ **1 thua trên 20 nhánh**. Không có dấu hiệu các ý làm hỏng bài vốn chạy tốt.
  - Điều số liệu thật sự cho thấy: trên 25 bài H0 chưa giải được lần nào, **chỉ 1 thắng trên 137 nhánh**. Mọi cải thiện phải đến từ nhóm bài này, và không ý nào chạm được tới đó.
- **Hành vi gần như không bao giờ đổi như giả thuyết.** Ở 10/10 ý, bộ đếm dấu (sign test) không vượt ngưỡng; c6 và c9 gần nhất (6 đúng/3 ngược và 6/2).
  - Một phần do thước đo: c10 giảm ký tự quan sát trung bình 30 lần nhưng chỉ 6/11 nhánh đi đúng hướng. Trung bình bị vài lượt rất dài kéo, còn sign test chỉ đếm hướng.
- **Ý kiểm tra lúc nộp bài đã được thử, nhưng ở dạng quá hẹp** (11% lượt). Câu hỏi "nó có giúp không" vì vậy vẫn chỉ có câu trả lời yếu: trên 6 nhánh không đổi gì.
- **Điểm yếu tiếp theo cần sửa (chưa làm):**
  - Khi code hẹp hơn điều kiện qua nhiều lần viết, nên đưa cho người viết code chính các bước thoả điều kiện mà code không chạm.
  - (Bản trước ghi "nên chặn ý làm thua trên lượt đúng sớm hơn": bỏ, xem đính chính ở trên.)

## 32. Đọc log hành vi và đổi pipeline B4 (v8: điểm theo phần test qua, kiểm tra code, diễn tập ý tưởng)

### 32.1 Log hành vi nói gì (H0 trên `tb2mid`)
- **Thất bại điển hình là nộp bài sớm khi lời giải mới đúng một phần.**
  - Trên test: 10/20 lượt sai nộp bài sau ≤9 bước (ngân sách 100 bước), và 14/20 lượt sai đã qua *một phần* test ẩn.
  - Đọc 3 lượt ngắn nhất: agent đọc đề, viết lời giải, chạy thử một lần (hoặc không chạy), rồi nộp ngay. Nó không đối chiếu kết quả với yêu cầu, ví dụ so truy vấn mới với kết quả truy vấn gốc, hay so đầu ra với ví dụ trong đề.
- **Train cho thấy đúng mẫu này, nên pipeline lẽ ra phải tự thấy.** Trong 52 lượt của các bài chưa giải được lần nào, 41 lượt dừng trước 30% ngân sách và 26 lượt đã qua một phần test.
- Vì vậy các thay đổi dưới đây là nguyên tắc chung cho mọi benchmark có đếm số test qua, không chứa gì riêng của bài nào. Lưu ý: tôi đã đọc log test để chọn hướng sửa pipeline, nên lần chạy tới trên `tb2mid` không còn hoàn toàn "mù" với test ở tầng thiết kế pipeline. Muốn đánh giá sạch cần một tập test mới.

### 32.2 Pipeline v7 hỏng ở đâu (từ log `b4tb2m`)
1. **Không thấy tiến bộ ở nơi cần tiến bộ.** Chỉ đếm đúng/sai, nên một nhánh qua 3/4 test thay vì 1/4 vẫn tính là "không đổi". Trên 25 bài chưa giải được, 137 nhánh chỉ có 1 lần đổi kết quả.
2. **Code không làm đúng ý tưởng, và không ai kiểm tra trước khi tốn lượt chạy thật.**
   - c1 khởi động lại ở mọi bước sau lỗi thứ ba.
   - c5 chỉ chặn khi kết quả *gần nhất* là lỗi: chạm 6/56 lượt dù điều kiện có ở 53/76.
   - c9 chạm 10–17/57 lượt.
3. **Nguồn rẽ nhánh ưu tiên bài "lúc được lúc không"** (`learn_rank`). Thắng/thua ở các bài này phần lớn là nhiễu (21/22 lần thua nằm ở đây).
4. **Ý tưởng không được thử trên lượt thật trước khi viết code.** 8/10 ý không tác động được vào những lượt sai gần đúng.

### 32.3 Thay đổi (v8, `baselines/b4_v8.py`, mỗi cái có cờ riêng, mặc định bật)
- **Điểm theo phần test qua (`B4_DENSE`).**
  - Điểm của một lượt = tỉ lệ test ẩn qua (1.0 nếu thành công). Chỉ dùng số đếm, không bao giờ biết test nào hay vì sao.
  - Nhánh thắng nếu qua nhiều test hơn lượt gốc. Mọi quyết định cũ (thăm dò, sàng lọc, val, gộp) giữ nguyên quy tắc nhưng đọc điểm này. Kết quả đúng/sai vẫn được báo kèm.
  - Benchmark không có số đếm thì quay về đúng/sai.
- **Thứ tự rẽ nhánh (`B4_TARGET`):**
  1. Lượt sai đã qua một phần test (gần đúng nhất trước).
  2. Bài "lúc được lúc không".
  3. Lượt sai không qua test nào.
  4. Bài luôn giải được (vẫn có vài nhánh "lính gác" như cũ).
- **Agent kiểm tra code (`B4_CRITIC`, đa tác tử).**
  - Một model *khác người viết code* đọc ý tưởng, code, và chính những gì code đã làm khi phát lại khô trên các lượt đã lưu: nó tác động ở lời gọi nào, model nhận được gì ở đó, đổi bao nhiêu lượt so với số lượt có điều kiện. Phát lại khô giờ ghi lại yêu cầu tại điểm rẽ (`fork_view`).
  - Model kiểm tra phải điền một bảng: điều kiện thật trong code; hẹp hơn / rộng hơn / bằng điều kiện; tác động một lần hay lặp mỗi bước; nội dung đưa cho model tốt hay rác; có thể chặn một lượt đang tốt không.
  - Pipeline tự suy ra lỗi từ bảng, không dựa vào câu "ổn" chung chung của người kiểm tra. Lỗi được gửi lại người viết code trước khi tốn lượt chạy thật (tối đa 2 lần).
- **Diễn tập ý tưởng trước khi viết code (`B4_SIM`, hội đồng 2 tác tử).**
  - Proposer đưa 8 ý. Mỗi ý được 2 người diễn tập độc lập, mỗi người trên 4 lượt sai gần đúng nhất (khác nhau) và 1 lượt đúng.
  - Với từng lượt, người diễn tập trả lời: cơ chế tác động ở đâu, kết quả có thể là sửa được / gần hơn / không đổi / hại. Điểm = 2·sửa + gần − 2·hại.
  - 5 ý điểm cao nhất được viết code. Ghi chú "cơ chế phải tác động ở đâu" của người diễn tập được đưa cho người viết code.
- **Proposer thấy điểm theo test.** Bảng sự kiện thêm: bao nhiêu lượt sai qua ≥½ test, bao nhiêu dừng trước 30% ngân sách. Đoạn trace thô ghi tỉ lệ test qua và đưa lượt gần đúng lên trước.
- Test: `tests/test_b4_v8.py` (6 test). Cả bộ: 118 test đều qua. Script: `scripts/tb2mid_b4v8.sh` (tag `b4tb2v8`, cùng H0, seed, ngân sách như `b4tb2m`).

### 32.4 Kiểm tra lại trên số liệu cũ (không tốn lượt chạy)
- Chấm lại 215 nhánh của `b4tb2m` bằng điểm theo test: 29 thắng / 38 thua, so với 7 / 22 khi chỉ đếm đúng/sai. Tức là số nhánh có thay đổi đo được tăng khoảng 2.3 lần.
- Không ý nào của v7 tốt rõ theo điểm mới. Gần nhất:
  - c5 (kiểm tra trước khi nộp): 2/0, điểm trung bình +0.12 trên 12 nhánh.
  - c8: 4/2.
- Vậy đo tốt hơn là cần nhưng chưa đủ. Phần còn lại phải đến từ ý tốt hơn (diễn tập) và code đúng ý (kiểm tra code).

### 32.5 Trạng thái
- **Chưa chạy được v8.** Cả hai tài khoản của gateway đang hỏng: tài khoản 1 bị thu hồi token đăng nhập (401, cần đăng nhập lại trên dashboard 9router), tài khoản 2 hết hạn mức (429).
- Kiểm tra model kiểm tra code trên code lỗi thật (c1, c5) chưa thực hiện được vì lý do trên. Hai lần gọi trước khi phát hiện ra lỗi gateway đều trả về rỗng, không phải "code ổn".
- Khi gateway chạy lại:
  1. Chạy `scripts/critic_check` trên c1/c5 (xem bảng kiểm tra có bắt được hai lỗi không).
  2. Chạy `scripts/tb2mid_b4v8.sh`.
  3. So với H0 (13/33) và `b4tb2m`.

## 33. So mọi phương pháp trong cùng một cài đặt, và B4 v9 (bước bake-off)

### 33.1 Vì sao phải chạy lại baseline
- Mục tiêu: pipeline của mình (B4) phải vượt mọi baseline trên mọi benchmark đang dùng (BrowseComp-Plus, AppWorld, Terminal-Bench 2; ALFWorld đã bỏ từ §21).
- Số liệu B1–B3 hiện có đều không so được với B4:
  - B1–B3 trên BCP/AppWorld chỉ có ở mức suy nghĩ `medium` và trong môi trường AppWorld cũ (§1, §20.1). B4 mới nhất chạy ở `low`.
  - Trên TB2, chỉ có code gốc của Meta-Harness và ModularRSI chạy trên `tb2small` (§28–§29). B1–B3 chưa chạy trên TB2.
- Container cũ đã mất (môi trường, trace H0). Vì vậy mọi phương pháp được chạy lại trong cùng một container, cùng mức `low`, cùng một lượt H0 dùng chung:
  - BCP, AppWorld: `results/medium_luna6low/`, script `scripts/medium_low_chain.sh`. Chạy H0 (train ×3, val ×1 cho BCP và ×3 cho AppWorld, test ×1), rồi B1, B2, B3, rồi B4.
  - TB2: `results/tb2mid/`, H0 train/val chạy lại (trace cũ đã mất; H0 test giữ 13/33), rồi B4, rồi B1–B3 (`scripts/tb2mid_baselines.sh`).
  - Cài môi trường trên Linux thường: `scripts/linux_setup_bench.sh`.

### 33.2 B4 v9: bake-off ở cuối lượt chạy (`B4_BAKEOFF`, mặc định bật)
- **Vấn đề:** cổng gộp đòi bằng chứng gộp train + val qua kiểm định dấu p ≤ 0.1. Trên benchmark ít bài (TB2: 38 bài train, 10 bài val), một ý có lợi thật nhưng vừa phải gần như không bao giờ qua được. Kết quả là B4 = H0 ở cả ba lượt TB2 trước.
- **Bước mới:** sau vòng cuối, so harness hiện tại với tối đa 3 ứng viên mạnh nhất chưa được gộp (`B4_BAKE_N`). Ứng viên mạnh là:
  - ý thắng nhiều hơn thua trên các nhánh (theo điểm từng phần), không bị đánh dấu có hại;
  - luật mù "cấm nộp bài trước bước N", nếu khi so trên cùng các nhánh, chính luật này thắng lượt gốc nhiều hơn thua.
- Mỗi ứng viên được đặt lên harness hiện tại rồi chạy trọn trên mọi bài val, số lượt như H0 val. Bên có điểm val trung bình cao nhất được giữ; hòa thì giữ harness hiện tại.
- Đây là cách B1 chọn bản cuối (theo val). Khác biệt: ứng viên của B4 đã qua sàng lọc trên nhánh. Test không tham gia vào lựa chọn.
- Code: `baselines/b4_v8.py` (`runners_up`, `mean_score`), `baselines/b4_comp.py` (`bakeoff`). Test: `tests/test_b4_v8.py`.
- Thêm: điểm từng phần đọc được cả số unit test qua/trượt (AppWorld), không chỉ `tests` của TB2.
- Thêm (chốt chặn, `B4_BAKE_GUARD`, mặc định bật): không đổi sang ứng viên giải trọn ít lượt val hơn harness hiện tại, dù điểm từng phần cao hơn (thước đo báo cáo là giải trọn).

### 33.3 Kết quả đã có (test, mức `low`, cùng H0 trong mỗi benchmark)

Bảng do `python scripts/compare_methods.py <thư mục kết quả> <benchmark>` sinh ra. File kết quả B4 có thể chứa kết quả test của nhiều harness (chạy tiếp sau khi harness cuối đổi giữ lại bản ghi test cũ); script báo khi gặp trường hợp này, và `b4=b4v8:<tên thư mục harness>` chọn đúng harness cuối. Cột cuối so từng bài với H0 (phương pháp thắng/thua, kiểm định dấu hai phía).

**BrowseComp-Plus** (100 bài test):

| Phương pháp | Test | Bước/bài | Token/bài | So từng bài với H0 |
|---|---|---|---|---|
| H0 | 25% | 5.6 | 24k | – |
| B1 | 24% | 5.9 | 27k | 7/8 (p=1.00) |
| B2 | 24% | 5.8 | 28k | 5/6 (p=1.00) |
| B3 | 17% | 6.0 | 43k | 2/10 (p=0.04) |
| B4 v10c (harness cuối: c5 + c6 + luật `control_n13` qua bake-off) | **33%** | 18.1 | 325k | 13/5 (p=0.10) |
| (B4 v10a: harness có bài học thắng bake-off lượt đó) | (35%) | 15.8 | 273k | 12/2 (p=0.01) |

**AppWorld** (99 bài test):

| Phương pháp | Test | Điểm từng phần | Bước/bài | Token/bài | So từng bài với H0 |
|---|---|---|---|---|---|
| H0 | 75.8% | 0.895 | 13.8 | 92k | – |
| B1 | 73.7% | 0.886 | 13.5 | 87k | 7/9 (p=0.80) |
| B2 | 77.8% | 0.905 | 13.3 | 84k | 7/5 (p=0.77) |
| B3 | **81.8%** | 0.935 | 14.9 | 144k | 8/2 (p=0.11) |
| B4 v10c (H0 + c2 + bài học và quy trình, chọn qua bake-off) | 80.8% | 0.926 | 11.2 | 101k | 8/3 (p=0.23) |
| B4 v11 (thêm vòng sửa bài học, §33.7) | 79.8% | 0.898 | 11.4 | 121k | 11/7 (p=0.48) |

AppWorld, B4 v10c so từng bài với từng baseline (B4 thắng/thua): H0 8/3, B1 10/3, B2 7/4, B3 4/5 (p=1.00). B4 kém B3 một bài (80/99 so với 81/99) dù điểm từng phần gần bằng (0.926 so với 0.935), ít bước hơn (11.2 so với 14.9) và ít token hơn (101k so với 144k). Hai lượt ước lượng trên nhánh rẽ (chạy lại từ bước 0, cùng harness) cho 79/99 và 73/99: chênh lệch giữa các lượt lớn hơn khoảng cách với B3.

H0 AppWorld lượt này cao hơn hẳn các lượt trước (47.5% ở §23), cùng harness; chỉ so trong cùng lượt.

**Terminal-Bench 2** (`tb2mid`, 33 bài test, 1 lượt):

| Phương pháp | Test | Điểm từng phần | Bước/bài | Token/bài | So từng bài với H0 |
|---|---|---|---|---|---|
| H0 (chạy lại cùng ngày) | 36.4% (12/33) | 0.610 | 14.0 | 109k | – |
| B4 v9 (`b4tb2v8`: c6 + luật `control_n28` qua bake-off) | **42.4% (14/33)** | 0.677 | 27.1 | 348k | 5/3 (p=0.73) |
| B1 | 30.3% (10/33) | 0.616 | 12.3 | 87k | 2/4 (p=0.69) |
| B2 | 30.3% (10/33) | 0.616 | 13.8 | 100k | 2/4 (p=0.69) |
| B3 | 24.2% (8/33) | 0.547 | 15.3 | 158k | 2/6 (p=0.29) |

TB2, B4 so từng bài với từng baseline (B4 thắng/thua): H0 5/3, B1 8/4, B2 5/1, B3 7/1 (p=0.07).

Ghi chú TB2: lượt B4 trước báo test = 0.394, thực chất là H0 test cũ chép sang, vì code bỏ qua bước chạy test khi bản ghi H0 test thiếu trace. Đã sửa (a922553): harness cuối luôn được chạy lại trên test; H0 test cũng được chạy lại cùng ngày.

### 33.4 B4 v10: bài học rút từ train làm thêm một ứng viên bake-off (`B4_LESSONS`, mặc định bật)

**Vì sao.** B3 vượt H0 trên AppWorld 6 điểm nhờ đưa vào system prompt các quy tắc rút từ kinh nghiệm train: kiểm tra đủ trang kết quả, đặt giới hạn ngày tháng, kiểm tra trạng thái trước khi kết thúc. Mỗi ứng viên của B4 là một cơ chế hẹp, có điều kiện kích hoạt riêng, nên B4 không bao giờ đề xuất được loại sửa này.

**Bước mới** (`baselines/b4_lessons.py`, chỉ đọc lượt train):
1. Bằng chứng: các cặp lượt chạy cùng một bài, một lượt được và một lượt trượt (đối chiếu chỉ ra agent đã làm khác ở đâu), cộng một số lượt trượt của bài chưa bao giờ giải được. Mỗi lượt hiện như đã diễn ra (đề bài, lời model, lời gọi, kết quả thô). Lượt trượt chỉ kèm tỉ lệ kiểm tra ẩn đã qua, không kèm tên kiểm tra. Có trần độ dài (bỏ lượt chưa giải được trước, rồi bớt cặp).
2. Một lời gọi model viết tối đa 8 bài học dạng `when` (tình huống quan sát được trong lượt chạy) → `do` (hành động), kèm số lượt chạy ủng hộ.
3. Cổng khái quát hoá tầng 1 (tĩnh, `docs/idea_v2.md` mục 3.1): linter chung (ID bài, đoạn 6 từ chép từ đề, số dài), cộng: không chứa tên riêng mà đề bài dùng giữa câu (người, sản phẩm, nơi chốn) trừ tên tool, và không trích nguyên văn đề.
4. Các bài học còn lại, xếp theo bằng chứng, được nối vào system prompt của harness hiện tại. Harness đó là một ứng viên bake-off như mọi ứng viên khác: chạy trọn trên val, chỉ được giữ nếu điểm val cao hơn và không giải trọn ít hơn. Val không bao giờ được cho người viết bài học xem.
5. Nếu một ứng viên khác thắng bake-off và bài học cũng thắng harness hiện tại, bài học được đặt thêm lên ứng viên thắng và chạy val thêm một lượt (hai thay đổi tác động lên hai phần khác nhau của harness).

**Sửa kèm (resume):** một bản ghi đã lưu chỉ được dùng lại nếu chạy cùng harness. Trước đây, chạy lại một lượt B4 mà harness cuối đã đổi vẫn lấy lại kết quả test của harness cũ (cùng tên lượt chạy).

**Kế hoạch chạy:** AppWorld chạy B4 v10 từ đầu (`b4v8`). BCP và TB2 chạy tiếp từ cache (vòng tiến hoá không đổi, chỉ thêm ứng viên bài học vào bake-off; test chạy lại nếu harness cuối đổi).

Code: `baselines/b4_lessons.py`, `baselines/b4_comp.py` (`lessons_root`, `bakeoff`). Test: `tests/test_b4_lessons.py`.

### 33.5 B4 v10b: thêm quy trình rút từ các lượt train đã giải (`B4_WORKFLOWS`, mặc định bật)

**Vì sao.** Chẩn đoán trên val AppWorld (1 lượt, 30 bài, chỉ dùng train để rút bài học; không thuộc kết quả của B4): H0 + bài học giải 21/30, bằng H0 (63/90 qua 3 lượt). Bài học dạng quy tắc chung không đủ. Trên AppWorld các bài dùng chung một bộ app và API, nên cách một bài train đã giải được dùng lại được cho bài khác cùng app (ý của workflow memory).

**Thay đổi** (`baselines/b4_lessons.py`):
- Mỗi bài train đã giải được, lấy một lượt giải được (tối đa 24 bài, có trần độ dài), cho model viết tối đa 10 quy trình: loại bài (`when`) → 3–8 bước theo thứ tự, gọi tên tool/app/hàm mà các lượt đã giải thật sự dùng, đối số ghi theo vai trò (`<id>`, `<ngày>`), kèm cách kiểm tra trước khi kết thúc. Quy trình qua cùng cổng khái quát hoá với bài học, rồi được nối sau bài học trong văn bản của ứng viên bake-off.
- Cổng: một tên riêng chỉ bị chặn nếu xuất hiện ở ít hơn max(4, 5%) đề khác nhau. Tên lặp lại ở nhiều đề là một phần của môi trường mà mọi bài dùng chung (một app), không phải thực thể của một bài. Đường dẫn được xử lý như tên riêng. Trên AppWorld, cổng giữ tên các app dùng nhiều và loại 3 quy trình nhắc tới app chỉ có ở dưới 4 đề.
- Thư mục harness của ứng viên được đặt tên theo mã băm của văn bản, để chạy tiếp từ cache không bao giờ trộn kết quả của hai văn bản khác nhau.

**Chẩn đoán cùng điều kiện:** H0 + bài học + quy trình giải **24/30** bài val AppWorld (H0: 70%), ít bước hơn (9–10 so với 13–14). Một lượt còn nhiễu; bake-off của B4 sẽ chạy đủ 3 lượt val như H0.

**Chạy:** AppWorld khởi động lại từ cache với v10b. BCP và TB2 chạy tiếp từ cache với v10b (chỉ bake-off đổi). BCP với v10a (chỉ bài học) đạt test 35% (bài học thắng bake-off: val 0.433 so với 0.333 của harness hiện tại).

### 33.6 B4 v10c: "chỉ bài học" và "bài học + quy trình" là hai ứng viên riêng

**Vì sao.** Bài học và quy trình có thể giúp ở benchmark này mà hại ở benchmark khác. Gộp thành một văn bản thì val chỉ chọn được cả hai hoặc không gì cả. v10c đưa hai văn bản vào bake-off như hai ứng viên riêng, và val chọn theo từng benchmark. Không có gì khác đổi.

**Kết quả (chạy tiếp từ cache, test chỉ chạy lại nếu harness cuối đổi):**
- BCP: ứng viên "chỉ bài học" (6 bài học, 1 lời gọi rút ra mới) được val 0.30, harness hiện tại 0.333: bị chặn vì giải trọn ít hơn. Không quy trình nào qua cổng (xem sửa cổng bên dưới). Bake-off chọn `control_n13` (val 0.367). Harness cuối giống v9, test **33%** (lượt v10a, bài học thắng val 0.433, test 35%). Hai văn bản bài học khác nhau chút ít mà val cách nhau 0.43 và 0.30: val 30 bài một lượt rất nhiễu với BCP.
- TB2: "chỉ bài học" val 0.706 (giải trọn 0.60) và "bài học + quy trình" val 0.735 (0.60), đều dưới harness hiện tại (0.70 giải trọn) nên bị chặn. Harness cuối không đổi, test **42.4% (14/33)**.
- TB2, đủ baseline: B4 42.4% > H0 36.4% > B1 = B2 30.3% > B3 24.2%.
- AppWorld: vòng 1 giữ c2; vòng 2 và 3 không giữ thêm gì. Bake-off (3 lượt val, 90 lượt chạy mỗi ứng viên): harness hiện tại giải trọn 0.733; c19 0.711, c9 0.689, c15 0.700 và "chỉ bài học" 0.689 bị chặn (giải trọn ít hơn); **"bài học + quy trình" 0.778 (điểm 0.878 so với 0.849) được chọn**. Test: **80.8% (80/99)**, dưới B3 (81.8%) một bài.

**Sửa cổng tên riêng** (0060246). Cổng chặn nhầm các từ thường viết hoa ở đầu bước quy trình ("Call", "Fetch", "Create", "For") vì có vài đề dùng đúng chữ đó, viết hoa, giữa câu (trong tên một tác phẩm, một tiêu đề). Từ nay một chữ mà ít nhất cùng số đề viết ở dạng chữ thường được coi là từ thường, không phải tên riêng. Bản chạy hiện tại vẫn dùng cổng cũ (sửa sau khi chạy).

**Chẩn đoán trên test (không dùng để chỉnh pipeline):** luật mù "H0, cấm kết thúc trước bước N" với N bằng số bước trung bình của B4 được 39% trên BCP (N=18) và 51.5% trên TB2 (N=27), cao hơn harness cuối của B4. Trên hai benchmark này, phần lớn lợi ích của B4 đến từ việc agent làm việc lâu hơn trước khi trả lời.

### 33.7 B4 v11: một vòng sửa văn bản bài học thắng bake-off (`B4_LESSON_REFINE`, mặc định bật)

**Vì sao.** Trên AppWorld, "bài học + quy trình" thắng bake-off (val 0.778 so với 0.733) nhưng test chỉ 80.8%, kém B3 một bài. Hai chỗ yếu đọc được từ train và val (không từ test):
- Lần rút đầu tiên chỉ đọc được 16 trong 46 bài train đã giải (trần độ dài bằng chứng), nên quy trình chỉ phủ khoảng một phần ba các loại bài.
- Văn bản được viết một lần, chưa bao giờ được xem agent làm gì khi có nó. B3 lặp nhiều vòng trên train (chạy, đọc kết quả, sửa bộ hướng dẫn); B4 chưa có vòng nào như vậy.

**Thay đổi** (`baselines/b4_comp.py: refine`, `baselines/b4_lessons.py`):
1. Khi một văn bản bài học thắng bake-off, harness thắng chạy một lượt trên các bài train.
2. Người viết (một lời gọi model) sửa văn bản từ mọi lượt train: các lượt của H0 và các lượt mới (đánh dấu là có văn bản hiện tại). Văn bản hiện tại nằm trong prompt, kèm yêu cầu giữ cái đã giúp, sửa cái làm sai, thêm cái còn thiếu.
3. Quy trình của bản sửa đọc mọi bài train đã giải, chia tối đa 3 phần theo cùng trần độ dài, rồi một lời gọi gộp các quy trình trùng nhau, giữ tối đa 16. Lần rút đầu không đổi (kết quả cache của các lượt trước vẫn đúng).
4. Bản sửa, đặt trên cùng harness gốc, chạy trọn trên val (cùng số lượt). Chỉ thay bản thắng nếu điểm val cao hơn và không giải trọn ít hơn. Val không bao giờ được cho người viết xem.

**Lưu ý giao thức.** Quyết định làm thêm vòng sửa này được đưa ra sau khi thấy kết quả test của v10c trên AppWorld (thua B3 một bài). Việc chọn harness vẫn chỉ dựa trên val; nhưng kết quả test của v11 là lần nhìn test thứ hai trên AppWorld, nên đọc nó với lưu ý đó. Bước sửa chỉ chạy khi văn bản bài học thắng bake-off: BCP và TB2 (bài học không thắng) không đổi.

**Chạy:** AppWorld chạy tiếp từ cache (vòng tiến hoá và bake-off lấy lại từ cache), `B4_K_TEST=0` (bỏ ước lượng nhánh rẽ trên test, chỉ là chẩn đoán; lượt test đầy đủ vẫn quyết định).

**Kết quả v11 trên AppWorld.** Lượt train của harness thắng giải 43/50 (86%; H0 77%). Bản sửa đọc 47 bài train đã giải (3 phần, gộp còn 16 quy trình, 8 bài học, 16k ký tự). Val: giải trọn **0.822** (điểm 0.897), so với 0.778 của bản v10c và 0.733 của harness gốc: được chọn. Test: **79.8% (79/99)**, điểm từng phần 0.898; v10c được 80.8% (0.926), B3 81.8% (0.935).

| AppWorld test | Giải trọn | Điểm từng phần | Bước | Token/bài | So từng bài với B4 v11 (B4 v11 thắng/thua) |
|---|---|---|---|---|---|
| H0 | 75.8% | 0.895 | 13.8 | 92k | 7/11 |
| B1 | 73.7% | 0.886 | 13.5 | 87k | 6/12 |
| B2 | 77.8% | 0.905 | 13.3 | 84k | 6/8 |
| B3 | **81.8%** | **0.935** | 14.9 | 144k | 7/5 |
| B4 v10c | 80.8% | 0.926 | 11.2 | 101k | 7/6 |
| B4 v11 | 79.8% | 0.898 | 11.4 | 121k | – |

(Cột cuối: số bài B4 v11 thắng / số bài phương pháp kia thắng.)

**Đọc kết quả.** Lợi ích của bản sửa trên val (+4.4 điểm) không chuyển sang test. Val chỉ có 30 bài và đã được dùng để chọn giữa nhiều ứng viên (6 trong bake-off, thêm bản sửa), nên điểm val của ứng viên thắng bị đẩy lên (chọn cái tốt nhất trong nhiều cái nhiễu). Các lượt test của cùng một harness B4 dao động 73–80/99, rộng hơn khoảng cách với B3 (1–2 bài). Trên AppWorld, B4 ngang B3 trong phạm vi nhiễu, không vượt. Đây là lần nhìn test thứ hai trên AppWorld; tôi dừng vòng cải tiến dựa trên test ở đây để không chỉnh pipeline theo test.

### 33.8 B4 v12: chặn lần kết thúc đầu tiên để kiểm tra, khi bài kết thúc qua môi trường (`B4_END_REVIEW`, mặc định bật)

**Vì sao (đọc từ code và train/val, không từ test).**
- Trên BCP và TB2, harness thắng đều có một luật chặn lần nộp bài (`control_n13`, `control_n28`). Luật này nằm trong verifier, và verifier chỉ được hỏi khi agent gọi công cụ nộp bài.
- AppWorld không có công cụ nộp bài: bài kết thúc khi code trong `execute_python` gọi API kết thúc của môi trường. Verifier chỉ biết sau khi môi trường đã đóng bài. Vì vậy mọi luật "kiểm tra trước khi kết thúc" của pipeline không bao giờ tác động được trên AppWorld. Bước verify của c2 chỉ chạy một lần ở 20% ngân sách bước, không phải lúc kết thúc.
- Val AppWorld gồm 30 bài nhưng chỉ có 10 kịch bản, mỗi kịch bản 3 bài gần giống nhau. Harness thắng bake-off là cái tốt nhất trong 7 lựa chọn, nên điểm val của nó bị đẩy lên. So một thay đổi mới với con số đó là không công bằng.

**Thay đổi** (`baselines/b4_comp.py: end_signature, end_root`, `baselines/b4_variants/agent_loop/end_review.py`):
1. `end_signature` đọc hành động kết thúc từ các lượt train đã lưu. Trong các lượt do môi trường kết thúc, nó lấy công cụ của bước cuối (phải có ở ≥80% số lượt) và một định danh có trong ≥80% lời gọi cuối nhưng ≤2% lời gọi trước đó của cùng công cụ. Trên AppWorld nó tìm ra `execute_python` + `complete_task`: có ở 100% bước cuối, 0.9% các bước khác. Không có gì viết tay theo benchmark.
2. `end_review` bọc vòng lặp agent của harness cuối. Lần đầu agent gọi hành động kết thúc, lời gọi không được chạy, và agent nhận câu trả lời: "chưa chạy; đọc lại đề, kiểm tra từng yêu cầu với trạng thái hiện tại bằng lời gọi công cụ, rồi kết thúc lại". Chỉ một lần mỗi bài, và không chặn khi còn dưới 3 bước.
3. Harness có `end_review` chạy trọn val (3 lượt). Nó được so với **lượt chạy mới** của chính harness nó bọc (cũng 3 lượt), không phải với các lượt đã dùng để chọn harness đó. Nó thay harness cuối chỉ khi điểm val cao hơn và không giải trọn ít hơn.
4. Benchmark có công cụ nộp bài (BCP, TB2) không đổi: bước này không chạy ở đó, nên kết quả của chúng vẫn là kết quả của pipeline này.

**Kiểm tra trước khi chạy.** Có 5 test đơn vị mới (`tests/test_b4_end.py`); cả bộ 146 test qua. Chạy thật 2 bài train AppWorld: cả hai bị chặn ở bước 7, agent kiểm tra một bước rồi kết thúc lại ở bước 9, và cả hai đều giải đúng.

**Giao thức (ghi trước khi chạy).**
- Quyết định làm v12 đến sau khi thấy test AppWorld của v10c và v11. Lượt test của v12, nếu có, là lần nhìn test thứ ba trên AppWorld.
- Việc chọn harness vẫn chỉ dựa trên val. Nếu `end_review` không thắng trên val, harness cuối vẫn là v11 và không chạy test mới.
- Kết quả test sẽ được báo nguyên như nó ra. Sau đó tôi không sửa pipeline theo test nữa.

**Kết quả v12 trên AppWorld (val, 3 lượt × 30 bài).**

| Harness | Điểm từng phần | Giải trọn | Lượt hợp lệ |
|---|---|---|---|
| v11 (`lessons+wf:r2`), các lượt đã dùng để chọn nó | 0.897 | 0.822 | 90 |
| v11, lượt chạy mới | 0.895 | 0.822 | 90 |
| v11 + `end_review` | 0.891 | 0.828 | 87 (3 lượt lỗi 503 từ nhà cung cấp, không tính) |

`end_review` cao hơn một chút về giải trọn nhưng thấp hơn một chút về điểm từng phần, nên không được chọn. Hai harness thực chất ngang nhau: bước kiểm tra trước khi kết thúc không thêm gì đo được, có lẽ vì bài học trong prompt đã yêu cầu kiểm tra lại trạng thái, và c2 đã có một pha kiểm tra. Harness cuối vẫn là v11; theo giao thức đã ghi, không chạy test mới (test của v11 vẫn là 79.8%).

Hai điều rút ra từ lượt chạy mới:
- Điểm val của v11 không bị đẩy lên như tôi lo: lượt chạy mới cho 0.822, bằng đúng lượt cũ. Vậy trên val, v11 thật sự tốt hơn v10c (0.778). Khoảng cách giữa val (82%) và test (80%) có lẽ do hai tập khác kịch bản, không phải do chọn quá khớp.
- B3 chưa từng được đo trên val (nó chọn trên train). Để biết B3 có thật sự mạnh hơn B4 không, tôi chạy B3 (đúng harness cuối, bank đã đóng băng, có thích nghi theo từng bài như ở test) trên cùng val 3 lượt (`scripts/b3_eval_split.py`).

### 33.9 AppWorld: B3 trên val, và so sánh test nhiều lượt (giao thức ghi trước khi chạy)

**B3 trên val.** B3 chọn harness trên train và chưa từng chạy trên val. Tôi chạy đúng harness cuối của nó trên cùng 30 bài val, 3 lượt (`scripts/b3_eval_split.py`): bundle của vòng được chọn, bank kinh nghiệm đã đóng băng, có thích nghi theo từng bài như lúc test.

| AppWorld val (30 bài) | Lượt | Giải trọn | Điểm từng phần | Bước | Token/bài |
|---|---|---|---|---|---|
| H0 | 90 | 70.0% | 0.841 | 13.5 | 80k |
| B3 | 90 | 71.1% | 0.835 | 14.4 | 129k |
| B4 v11 (harness cuối) | 180 | **82.2%** | **0.896** | 11.4 | 105k |

So từng bài trên val, B4 v11 hơn B3 ở 8 bài, kém ở 4 bài. Trên val, B3 ngang H0. Trên test một lượt thì B3 lại cao nhất (81.8%, so với 79.8% của B4 và 75.8% của H0).

Hai kết quả này mâu thuẫn. Một lượt test duy nhất cũng dao động nhiều ngay với cùng một harness: harness cuối của B2 chính là H0 (B2 không giữ được sửa đổi nào), vậy mà lượt test của B2 được 77.8%, còn lượt test của H0 được 75.8%.

**Giao thức (ghi trước khi chạy).**
- Mỗi harness cuối được chạy thêm 2 lượt trên đúng 99 bài test, cùng cài đặt: H0 (cũng là harness của B2), B1 (`candidates/r3`), B3 (bank đóng băng, có thích nghi theo bài) và B4 v11 (`bake_lessonseefcd9_on_a2164e8a`). Script: `scripts/rerun_test.py` và `scripts/b3_eval_split.py <bench> test <k>`. Kết quả nằm ở `rerun_appworld.jsonl` và `b3eval_appworld.jsonl`.
- Kết quả của mỗi phương pháp là trung bình 3 lượt: lượt test gốc cộng 2 lượt mới. B2 cũng dùng lượt gốc của nó cộng 2 lượt mới của harness H0, vì đó là cùng một harness.
- So từng cặp: với mỗi bài, so số lượt giải trọn của hai phương pháp, rồi làm kiểm định dấu trên các bài khác nhau. Lượt lỗi hạ tầng (503) được chạy lại.
- Không sửa pipeline hay phương pháp nào dựa trên các lượt này. Báo cả kết quả một lượt lẫn kết quả 3 lượt.
- Lưu ý: tôi quyết định đo thêm sau khi thấy B4 kém B3 ở lượt test đơn. Để bù cho điều đó, mọi phương pháp được đo thêm như nhau, và cách gộp kết quả được ghi ở đây trước khi chạy.

**Kết quả (3 lượt test cho mỗi phương pháp, 99 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/medium_luna6low appworld` sinh ra.

| Phương pháp | Giải trọn từng lượt | **Trung bình giải trọn** | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|
| H0 | 75.8%, 77.8%, 72.7% | 75.4% | 0.903 | 13.7 | 90k | 20/14 (p=0.39) |
| B1 | 73.7%, 74.7%, 71.7% | 73.4% | 0.893 | 13.5 | 89k | 19/11 (p=0.20) |
| B2 (harness = H0) | 77.8%, 77.8%, 72.7% | 76.1% | 0.907 | 13.5 | 88k | 17/13 (p=0.58) |
| B3 | 81.8%, 76.8%, 75.8% | 78.1% | **0.914** | 14.8 | 144k | 11/11 (p=1.00) |
| **B4 v11** | 79.8%, 81.8%, 76.8% | **79.5%** | 0.896 | **11.7** | 123k | – |

(Lượt đầu tiên của mỗi hàng là lượt test gốc. "So từng bài": với mỗi bài, so số lượt giải trọn trong 3 lượt.)

**Đọc kết quả.**
- Theo thước đo chính đã ghi trước (trung bình giải trọn qua 3 lượt), B4 cao nhất trên AppWorld: 79.5%, so với 78.1% của B3, 76.1% của B2, 75.4% của H0 và 73.4% của B1.
- Khoảng cách với B3 rất nhỏ (1.4 điểm, khoảng 1.4 bài mỗi lượt), và so từng bài thì hai bên hoà nhau (11/11). Nói đúng ra: trên AppWorld, B4 nhỉnh hơn B3 về trung bình nhưng không có ý nghĩa thống kê.
- Về điểm từng phần, B4 thấp hơn B3, B2 và H0 (0.896 so với 0.914, 0.907, 0.903). B4 giải trọn nhiều bài hơn, nhưng khi trượt thì trượt nặng hơn (qua ít kiểm tra con hơn). B4 dùng ít bước nhất (11.7) và ít token hơn B3 (123k so với 144k).
- Lượt test đơn dao động 5 bài với cùng một harness: B4 76–81, B3 75–81, H0 72–77. Lượt test gốc của B3 (81) là lượt cao nhất trong ba lượt của nó. Kết quả "B3 hơn B4" ở lượt đơn nằm trong dao động đó.
- Không phương pháp nào được sửa dựa trên các lượt này.

### 33.10 BrowseComp-Plus và Terminal-Bench 2: so sánh test nhiều lượt (giao thức ghi trước khi có kết quả)

Trên AppWorld (§33.9), một lượt test đơn dao động khoảng 5 bài với cùng một harness. Kết quả BCP và TB2 ở §33.3 cũng chỉ là một lượt cho mỗi phương pháp. Để cả ba benchmark được so cùng một cách, tôi áp dụng đúng giao thức §33.9 cho BCP và TB2. Quyết định này được đưa ra sau khi có kết quả một lượt (B4 dẫn đầu ở cả hai) và trước khi có bất kỳ lượt mới nào.

**Giao thức.**
- Mỗi harness cuối được chạy thêm 2 lượt (lượt 2 và 3) trên đúng các bài test đó, cùng cài đặt (cùng mô hình, mức `low`, cùng H0):
  - **BCP** (100 bài, `results/medium_luna6low`): H0 (cũng là harness của B2), B1 (`candidates/r2`), B3 (vòng 4, bank đóng băng, có thích nghi theo bài) và B4 (`bake_control_n13_on_4c408e79`, harness cuối ở §33.3).
  - **TB2** (`tb2mid`, 33 bài, `results/tb2mid`): H0 (cũng là harness của B2), B1 (`candidates/r1`), B3 (vòng 2, bank đóng băng, có thích nghi theo bài) và B4 (`bake_control_n28_on_5dd4d1b4`).
- Script: `scripts/rerun_test.py <bench> <method> <root> <k> [protocol]` và `scripts/b3_eval_split.py <bench> test <k> [protocol]`. Kết quả nằm ở `rerun_<bench>.jsonl` và `b3eval_<bench>.jsonl`.
- Trên TB2, bốn phương pháp chạy song song: mỗi phương pháp một container tại một thời điểm, riêng B4 hai container vì mỗi bài của B4 mất gần gấp đôi thời gian (trung bình 527 giây, các phương pháp khác 290–340 giây). Như vậy các chuỗi xong gần cùng lúc, và mọi phương pháp chạy trong cùng điều kiện LLM và tải máy. Trên BCP, lượt 2 và lượt 3 của cả bốn phương pháp chạy cùng lúc.
- Gộp kết quả y như §33.9: kết quả mỗi phương pháp là trung bình 3 lượt (lượt test gốc cộng 2 lượt mới). B2 dùng lượt gốc của nó cộng 2 lượt mới của H0. So từng bài: số lượt giải trọn của mỗi bên, rồi kiểm định dấu trên các bài khác nhau. Lượt lỗi hạ tầng (503) được chạy lại.
- Không sửa pipeline hay phương pháp nào dựa trên các lượt này. Báo cả kết quả một lượt lẫn kết quả 3 lượt, kể cả khi B4 không còn dẫn đầu.
- Bảng: `python scripts/multi_run_compare.py results/medium_luna6low browsecomp_plus` và `python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8`. Trên TB2, điểm từng phần là tỉ lệ unit test qua; BCP không có điểm từng phần.
- **Ghi chú hạ tầng (TB2).** Lần khởi động đầu, TB2 chạy cùng lúc với 8 tiến trình BCP. Tuyến LLM dùng chung bị giới hạn tốc độ (HTTP 429, mỗi lần chờ tới 5 phút), mà giới hạn thời gian của agent trong TB2 tính cả thời gian chờ này. Kết quả là một bài H0 mất 466 giây thay vì 42 giây như ở lượt gốc. BCP không có giới hạn thời gian nên không bị ảnh hưởng. Tôi dừng TB2 và để riêng toàn bộ 5 lượt bài đã chạy trong điều kiện đó (`*_ratelimited_discarded.jsonl`, bỏ hết, không xét kết quả). TB2 chạy lại từ đầu sau khi BCP xong.

**Kết quả BCP (3 lượt test cho mỗi phương pháp, 100 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/medium_luna6low browsecomp_plus` sinh ra. BCP không có điểm từng phần.

| Phương pháp | Giải đúng từng lượt | **Trung bình** | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|
| H0 | 25%, 21%, 25% | 23.7% | 5.7 | 25k | 26/7 (p<0.01) |
| B1 | 24%, 23%, 19% | 22.0% | 5.9 | 28k | 26/3 (p<0.01) |
| B2 (harness = H0) | 24%, 21%, 25% | 23.3% | 5.7 | 27k | 25/5 (p<0.01) |
| B3 | 17%, 19%, 19% | 18.3% | 5.9 | 42k | 29/3 (p<0.01) |
| **B4** | 33%, 32%, 31% | **32.0%** | 17.8 | 316k | – |

- B4 cao nhất ở cả 3 lượt. Trung bình 32.0%, hơn baseline tốt nhất (H0, 23.7%) 8.3 điểm. So từng bài, B4 hơn mọi baseline với p<0.01.
- Kết quả một lượt ở §33.3 (B4 33%, baseline cao nhất 25%) vẫn giữ nguyên khi đo 3 lượt. B4 ổn định (31–33%), các baseline dao động 2–6 bài giữa các lượt.
- Cái giá: B4 dùng khoảng 3 lần số bước và 13 lần số token của H0 trên mỗi bài. B3 thấp nhất ở cả 3 lượt.

**Kết quả TB2 (3 lượt test cho mỗi phương pháp, 33 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8` sinh ra. Điểm từng phần là tỉ lệ unit test qua.

| Phương pháp | Giải trọn từng lượt | **Trung bình giải trọn** | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|
| H0 | 36.4%, 39.4%, 33.3% | 36.4% | 0.642 | 12.9 | 98k | 7/8 (p=1.00) |
| B1 | 30.3%, 33.3%, 51.5% | **38.4%** | 0.659 | 13.8 | 110k | 5/5 (p=1.00) |
| B2 (harness = H0) | 30.3%, 39.4%, 33.3% | 34.3% | 0.644 | 12.8 | 95k | 7/6 (p=1.00) |
| B3 | 24.2%, 33.3%, 33.3% | 30.3% | 0.575 | 14.2 | 161k | 7/3 (p=0.34) |
| B4 | 42.4%, 36.4%, 36.4% | **38.4%** | **0.669** | 24.7 | 311k | – |

- Trên TB2, B4 **không** dẫn đầu sau 3 lượt: B4 và B1 hoà nhau về trung bình giải trọn (38.4%, tức 38/99 lượt-bài mỗi bên). B4 chỉ hơn H0 2 lượt-bài trên 99 (38.4% so với 36.4%), và so từng bài với H0 thì B4 thắng 7, thua 8.
- B4 có điểm từng phần cao nhất (0.669), nhưng khoảng cách với B1 (0.659) và H0 (0.642) rất nhỏ.
- Mức hơn 2 bài của B4 ở lượt test đơn (§33.3) không giữ được khi đo lặp. Lượt đơn dao động mạnh: B1 được 10, 11 rồi 17 bài với cùng một harness.
- Trên train/val (không dùng test), harness B4 cũng không hơn H0 rõ ràng. Trên train, nhánh c6 giải 43% so với 46% của H0. Val chỉ có 10 bài, và bake-off chọn `control_n28` vì nó hơn harness đang giữ đúng 1 lượt-bài (0.75 so với 0.70 trên 20 lượt-bài). Như vậy B4 trên TB2 chưa có cải tiến thật; việc chọn harness bị nhiễu của val quá nhỏ chi phối.
- B4 dùng gần gấp đôi số bước và khoảng 3 lần số token của H0.

**Tổng hợp cả ba benchmark (trung bình 3 lượt test, cùng cài đặt).**

| Benchmark | B4 | Baseline tốt nhất | Kết luận |
|---|---|---|---|
| BrowseComp-Plus | **32.0%** | 23.7% (H0) | B4 hơn mọi baseline, so từng bài p<0.01 |
| AppWorld | **79.5%** | 78.1% (B3) | B4 nhỉnh hơn về trung bình, so từng bài hoà B3 (11/11) |
| Terminal-Bench 2 | 38.4% | 38.4% (B1) | Hoà B1. B4 không có cải tiến thật trên TB2 |

### 33.11 B4 v13: chặn lần kết thúc mà chính agent nói là chưa làm xong (`B4_GIVEUP_GATE`, `B4_END_GIVEUP`, mặc định bật)

**Vì sao (đọc từ các lượt train/val, không từ test).**
- Rất nhiều lượt trượt kết thúc bằng một câu tự nhận là chưa làm xong ("could not", "unable to", "was not able", "not created", "placeholder"…). Trên các lượt train của H0:
  - TB2: 15 lượt kết thúc như vậy, 93% trượt. Các lượt còn lại trượt 44%.
  - BCP: 120 lượt, trượt 100%. Các lượt còn lại trượt 13%.
  - AppWorld không có công cụ nộp bài. Ở đây có 9 lượt kết thúc bằng lời gọi kết thúc mang chữ `fail`, và cả 9 đều trượt. Các lượt còn lại trượt 18%. Trên val, harness cuối của B4 (v11) trượt 32 lượt, trong đó 20 lượt là bỏ cuộc kiểu này.
- Trên TB2, harness cuối của v9 có một lỗi trong vòng lặp `c6`: lần nộp bài không bao giờ tới được verifier, nên mọi lượt kết thúc vì hết tiến triển. Nó được chọn nhờ hơn đúng 1 lượt-bài trên val (0.75 so với 0.70). Chạy lại trên val thì nó chỉ được 17/40 (42.5%).

**Thay đổi** (`baselines/b4_comp.py`, `baselines/b4_variants/verifier/giveup_gate.py`, `baselines/b4_variants/agent_loop/end_giveup.py`):
1. **Điều kiện, đọc được từ chính lượt chạy.** Lời kết thúc, hoặc hai tin nhắn cuối của agent trước nó, nói rằng một phần việc chưa làm được, trong khi còn hơn 10 bước.
2. **Hành động.** Lần kết thúc bị từ chối, tối đa 2 lần mỗi bài. Agent được yêu cầu tìm cách khác tới phần còn thiếu (nguồn khác, công cụ khác, hoặc tự suy ra từ những gì đã có), làm ra kết quả và kiểm tra nó.
3. **Benchmark có công cụ nộp bài (BCP, TB2).** Luật nằm trong verifier. Nếu các lượt held-out của harness cuối cho thấy vòng lặp của nó không bao giờ cho lần nộp bài đi qua (như `c6` trên TB2), luật được đặt cùng vòng lặp gốc, giữ các phần khác của harness.
4. **Benchmark kết thúc qua môi trường (AppWorld).** Luật nằm trong vòng lặp, trước hành động kết thúc mà v12 đã tìm ra từ các lượt train (`end_signature`); lời gọi bị chặn không được chạy. Ngoài các chữ bỏ cuộc, lời gọi kết thúc còn bị coi là bỏ cuộc khi nó chứa một chuỗi ngắn mà trong các lượt train chỉ xuất hiện ở lời gọi kết thúc của lượt trượt, của ít nhất 3 bài khác nhau, và không có ở lượt giải được nào (`fail_literals`). Trên AppWorld, chuỗi học được là `fail`. Không có gì viết tay theo benchmark.
   - Lời nhắn ở đây có thêm một câu: kiểm tra lại xem trở ngại có thật không, bằng cách đọc lại dữ liệu mà nó dựa vào. Câu này được viết sau khi đọc một lượt val AppWorld bỏ cuộc vì đọc sai một giá trị trong dữ liệu. Vì vậy so sánh trên val của AppWorld có thể nghiêng nhẹ về phía luật. Test thì không bị ảnh hưởng.
5. **Bật hay không.** `giveup_signal` đo trên các lượt train của H0: phải có ít nhất 5 lượt bị đánh dấu, ít nhất 70% trong số đó trượt, và tỉ lệ trượt cao hơn các lượt khác ít nhất 20 điểm.
6. **So sánh.** Harness có luật chạy trọn val và được so với lượt chạy mới của harness nó bọc (như v12), với ít nhất 40 lượt mỗi bên: val của TB2 có 10 bài nên chạy 4 lượt. Nó thay harness cuối chỉ khi điểm val cao hơn và không giải trọn ít hơn.

**Giao thức (ghi trước khi có kết quả test).**
- Quyết định làm v13 đến sau khi thấy kết quả test nhiều lượt ở §33.9 và §33.10 (TB2 hoà B1, AppWorld hoà B3 khi so từng bài). Việc chọn harness vẫn chỉ dựa trên val.
- Nếu luật được chọn, harness mới chạy 3 lượt test: lượt của pipeline và 2 lượt thêm (`scripts/rerun_test.py <bench> b4v13 <root> k`). Nó được so với đúng các lượt baseline đã có ở §33.9 và §33.10; không baseline nào chạy lại.
- Không sửa gì dựa trên các lượt test này. Trên AppWorld, đây là lần nhìn test thứ tư.
- TB2 chạy với 5 container cùng lúc (3 của lượt pipeline, mỗi lượt thêm 1), giống bố trí ở §33.10. Không chạy BCP cùng lúc. Không có lần chờ do giới hạn tốc độ nào trong lúc chạy.

**Kết quả trên val.**

| Benchmark | Harness có luật | Harness đang giữ, chạy mới | Chọn? |
|---|---|---|---|
| TB2 (4 lượt × 10 bài) | giải trọn 26/40 (65.0%), điểm 0.773 | 17/40 (42.5%), điểm 0.605 | Có |
| AppWorld (3 lượt × 30 bài) | giải trọn 79/90 (87.8%), điểm 0.911 | 74/90 (82.2%), điểm 0.895 | Có |
| BCP (2 lượt × 30 bài) | giải đúng 22/60 (36.7%) | 21/60 (35.0%) | Có (hơn đúng 1 lượt-bài) |

Trên AppWorld, chuỗi kết thúc học được từ train là `fail`. Bước v12 (`end_review`) được chạy bù 3 lượt từng lỗi hạ tầng và vẫn không được chọn (điểm 0.894 so với 0.895).

Trên AppWorld, mỗi lượt test thêm chạy 2 worker, cùng lúc với lượt test của pipeline (4 worker).

**Kết quả test AppWorld (3 lượt, 99 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/medium_luna6low appworld b4v8 b4v13 final_v12.json b4` sinh ra. Các dòng baseline là đúng các lượt ở §33.9. "B4 v11" là harness cuối trước v13.

| Phương pháp | Giải trọn từng lượt | **Trung bình giải trọn** | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 v13 (B4 v13 thắng/thua) |
|---|---|---|---|---|---|---|
| H0 | 75.8%, 77.8%, 72.7% | 75.4% | 0.903 | 13.7 | 90k | 22/7 (p=0.01) |
| B1 | 73.7%, 74.7%, 71.7% | 73.4% | 0.893 | 13.5 | 89k | 24/8 (p=0.01) |
| B2 (harness = H0) | 77.8%, 77.8%, 72.7% | 76.1% | 0.907 | 13.5 | 88k | 20/7 (p=0.02) |
| B3 | 81.8%, 76.8%, 75.8% | 78.1% | **0.914** | 14.8 | 144k | 17/8 (p=0.11) |
| B4 v11 | 79.8%, 81.8%, 76.8% | 79.5% | 0.896 | 11.7 | 123k | 16/9 (p=0.23) |
| **B4 v13** | 80.8%, 84.8%, 79.8% | **81.8%** | 0.911 | 12.9 | 145k | – |

- Với luật mới, B4 cao nhất trên AppWorld: trung bình 81.8%, hơn B3 3.7 điểm (78.1%) và hơn bản B4 trước 2.3 điểm. Lượt thấp nhất của B4 v13 (79.8%) vẫn cao hơn hai trong ba lượt của B3.
- So từng bài: B4 v13 hơn B3 ở 17 bài, kém ở 8 bài (p=0.11, chưa đạt mức 0.05). Trước v13 thì hai bên hoà 11/11. B4 v13 hơn H0, B1 và B2 với p≤0.02.
- Điểm từng phần gần như bằng B3 (0.911 so với 0.914); trước v13 là 0.896.
- Cái giá: số token mỗi bài tăng từ 123k lên 145k, ngang B3 (144k). Số bước vẫn ít nhất trong các phương pháp (12.9).
- Đây là lần nhìn test thứ tư trên AppWorld. Harness được chọn chỉ trên val, và không sửa gì sau khi xem các lượt này.

**Kết quả test TB2 (3 lượt, 33 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8 b4v13 final_v9.json b4` sinh ra. Các dòng baseline là đúng các lượt ở §33.10. "B4 v9" là harness cuối trước v13.

| Phương pháp | Giải trọn từng lượt | **Trung bình giải trọn** | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 v13 (B4 v13 thắng/thua) |
|---|---|---|---|---|---|---|
| H0 | 36.4%, 39.4%, 33.3% | 36.4% | 0.642 | 12.9 | 98k | 10/6 (p=0.45) |
| B1 | 30.3%, 33.3%, 51.5% | 38.4% | **0.659** | 13.8 | 110k | 8/6 (p=0.79) |
| B2 (harness = H0) | 30.3%, 39.4%, 33.3% | 34.3% | 0.644 | 12.8 | 95k | 10/7 (p=0.63) |
| B3 | 24.2%, 33.3%, 33.3% | 30.3% | 0.575 | 14.2 | 161k | 9/4 (p=0.27) |
| B4 v9 | 42.4%, 36.4%, 36.4% | 38.4% | 0.669 | 24.7 | 311k | 8/6 (p=0.79) |
| **B4 v13** | 45.5%, 39.4%, 36.4% | **40.4%** | 0.654 | 30.3 | 378k | – |

- B4 v13 có trung bình giải trọn cao nhất trên TB2 (40.4%), hơn B1 2 điểm (38.4%). Khoảng cách chỉ khoảng 2 lượt-bài trên 99, và so từng bài với B1 là 8/6 (p=0.79). Đây không phải khác biệt có ý nghĩa thống kê.
- Mức tăng lớn trên val (65% so với 42.5%) chỉ chuyển sang test một phần nhỏ (40.4% so với 38.4% của B4 v9). Val TB2 chỉ có 10 bài, nên 40 lượt trên val vẫn chỉ là 10 bài chạy lặp lại.
- Điểm từng phần của B4 v13 (0.654) thấp hơn B1 (0.659) và thấp hơn B4 v9 (0.669).
- Cái giá: số bước gấp 2.3 lần và số token gấp khoảng 4 lần H0.

Trên BCP, harness đang giữ (`control_n13`) cho lần nộp bài đi qua verifier (mọi lượt held-out kết thúc bằng một lần nộp được chấp nhận), nên luật được đặt trong verifier của chính nó. Trên val, harness có luật chỉ hơn đúng 1 lượt-bài trên 60. Theo luật chọn đã ghi, nó được chọn. Nhưng khác biệt này nằm trong nhiễu, nên kết quả test của nó cần được đọc như một phép đo độc lập.

**Kết quả test BCP (3 lượt, 100 bài, không có lượt lỗi hạ tầng).** Bảng do `python scripts/multi_run_compare.py results/medium_luna6low browsecomp_plus b4v8 b4v13 final_v12.json b4` sinh ra. Các dòng baseline là đúng các lượt ở §33.10. "B4 v10c" là harness cuối trước v13. BCP không có điểm từng phần.

| Phương pháp | Giải đúng từng lượt | **Trung bình** | Bước | Token/bài | So từng bài với B4 v13 (B4 v13 thắng/thua) |
|---|---|---|---|---|---|
| H0 | 25%, 21%, 25% | 23.7% | 5.7 | 25k | 23/1 (p<0.01) |
| B1 | 24%, 23%, 19% | 22.0% | 5.9 | 28k | 29/1 (p<0.01) |
| B2 (harness = H0) | 24%, 21%, 25% | 23.3% | 5.7 | 27k | 22/0 (p<0.01) |
| B3 | 17%, 19%, 19% | 18.3% | 5.9 | 42k | 32/1 (p<0.01) |
| B4 v10c | 33%, 32%, 31% | 32.0% | 17.8 | 316k | 17/14 (p=0.72) |
| **B4 v13** | 31%, 37%, 34% | **34.0%** | 17.9 | 314k | – |

- Trên BCP, B4 v13 cao nhất: trung bình 34.0%, hơn H0 10.3 điểm. So từng bài, B4 v13 hơn mọi baseline với p<0.01; ví dụ so với H0 là 23 bài hơn, 1 bài kém.
- So với B4 trước v13 (32.0%), mức tăng 2 điểm nằm trong nhiễu (17/14), đúng như val đã cho thấy (hơn 1 lượt-bài trên 60). Số bước và token gần như không đổi.

**Tổng hợp sau v13 (trung bình 3 lượt test, cùng cài đặt, cùng các lượt baseline):**

| Benchmark | B4 v13 | Baseline tốt nhất | So từng bài với baseline đó | B4 trước v13 |
|---|---|---|---|---|
| BrowseComp-Plus | **34.0%** | 23.7% (H0) | 23/1 (p<0.01) | 32.0% |
| AppWorld | **81.8%** | 78.1% (B3) | 17/8 (p=0.11) | 79.5% |
| Terminal-Bench 2 | **40.4%** | 38.4% (B1) | 8/6 (p=0.79) | 38.4% |

B4 v13 có trung bình giải trọn cao nhất trên cả ba benchmark. Trên BCP, khoảng cách rõ và có ý nghĩa thống kê. Trên AppWorld, khoảng cách khá (3.7 điểm) nhưng chưa đạt p<0.05. Trên TB2, khoảng cách nhỏ (2 điểm) và không có ý nghĩa thống kê. Lượt 4–5 (§33.12) sẽ cho thêm số liệu cho AppWorld và TB2.

### 33.12 Thêm lượt test 4 và 5 cho AppWorld và TB2 (giao thức ghi trước khi chạy)

**Vì sao.** Sau v13, B4 có trung bình giải trọn cao nhất trên cả ba benchmark. Nhưng trên AppWorld (so từng bài với B3: 17/8, p=0.11) và TB2 (với B1: 8/6, p=0.79), khoảng cách nhỏ so với dao động giữa các lượt. Ví dụ: một lượt AppWorld dao động khoảng 5 bài với cùng một harness, còn B1 trên TB2 được 10, 11 rồi 17 bài. Thêm lượt sẽ giảm nhiễu. BCP đã có p<0.01 với mọi baseline nên không chạy thêm.

**Giao thức.**
- Mỗi harness cuối chạy thêm lượt 4 và lượt 5 trên đúng các bài test cũ, cùng cài đặt: H0 (cũng là harness của B2), B1, B3 (bank đóng băng, có thích nghi theo bài) và B4 v13. Mỗi phương pháp có tổng cộng 5 lượt. B2 dùng lượt gốc của nó cộng các lượt 2–5 của H0.
- Kết quả chính: trung bình giải trọn qua 5 lượt, và kiểm định dấu trên số lượt giải trọn của từng bài qua 5 lượt. Bảng 3 lượt đã báo ở §33.11 giữ nguyên.
- Số lượt (5) được chốt từ bây giờ: không chạy thêm nữa, dù kết quả thế nào. Không sửa phương pháp nào dựa trên các lượt này. Harness B4 v13 đã đóng băng.
- Bố trí:
  - AppWorld chạy ngay, cùng lúc với bước v13 trên BCP. Cả hai không có giới hạn thời gian nên giới hạn tốc độ chỉ làm chậm, không làm sai kết quả. Mỗi lượt dùng 2 worker.
  - TB2 chạy sau khi mọi việc của BCP xong, cùng bố trí 5 container như §33.10: B4 2 container, các phương pháp khác mỗi phương pháp 1.
- Lưu ý: quyết định này đến sau khi đã thấy kết quả 3 lượt. Để bù lại, mọi phương pháp được đo thêm như nhau, số lượt được chốt trước, và cả hai bảng (3 lượt và 5 lượt) đều được báo.
- **Ghi chú hạ tầng.**
  - Container bị khởi động lại hai lần trong lúc chạy. Các bài đang chạy dở bị bỏ và chạy lại từ đầu; mọi bài đã xong được giữ nguyên. Lượt AppWorld 4 của H0 có 1 bài lỗi hạ tầng, bài này được chạy lại.
  - Sau lần khởi động lại thứ hai, TB2 lượt 4–5 bắt đầu sớm, cùng lúc với AppWorld lượt 5. Lệnh chờ kiểm tra trước khi các tiến trình AppWorld kịp chạy lại.
  - Lượt test v13 của TB2 (§33.11) cũng chạy cùng lúc với AppWorld. Bốn phương pháp trên TB2 chạy song song nên chịu cùng điều kiện, và tôi theo dõi số lần phải chờ do giới hạn tốc độ.
- Bảng: `python scripts/multi_run_compare.py results/medium_luna6low appworld b4v8 b4v13 final_v12.json b4` và `python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8 b4v13 final_v9.json b4`. Thêm đối số thứ 7 là `3` thì ra bảng 3 lượt.
  - Cột so từng bài tính theo tỉ lệ số lượt giải trọn của mỗi bài (số lượt giải / số lượt chạy), nên dòng B4-prev (3 lượt) so được với B4 v13 (5 lượt). Khi hai bên cùng số lượt, kết quả giống hệt cách đếm cũ.
- Lỗi 503 tạm thời của nhà cung cấp mô hình làm hỏng 1 bài ở lượt 5 của B3 trên AppWorld, 1 bài ở lượt 4 và 1 bài ở lượt 5 của B4 v13 trên TB2. Các bài này được chạy lại một lần như mọi lỗi hạ tầng khác. Cuối cùng mọi lượt 4–5 đều không còn lỗi.
- Container khởi động lại lần thứ ba giữa TB2 lượt 4–5. Bài đang chạy dở bị bỏ và chạy lại từ đầu; bài đã xong được giữ nguyên. Lần này AppWorld đã xong, nên TB2 chạy một mình.

**Kết quả AppWorld, 5 lượt (99 bài test).**

| Phương pháp | Lượt | Giải trọn từng lượt | TB giải trọn | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|---|
| H0 | 5 | 75.8, 77.8, 72.7, 71.7, 74.7% | 74.5% | 0.899 | 13.6 | 89k | 29/7 (p<0.01) |
| B1 | 5 | 73.7, 74.7, 71.7, 73.7, 77.8% | 74.3% | 0.901 | 13.6 | 90k | 32/10 (p<0.01) |
| B2 | 5 | 77.8, 77.8, 72.7, 71.7, 74.7% | 74.9% | 0.901 | 13.5 | 87k | 26/6 (p<0.01) |
| B3 | 5 | 81.8, 76.8, 75.8, 79.8, 76.8% | 78.2% | 0.912 | 14.9 | 144k | 22/12 (p=0.12) |
| **B4 v13** | 5 | 80.8, 84.8, 79.8, 79.8, 85.9% | **82.2%** | **0.913** | 12.8 | 143k | – |
| B4 trước v13 | 3 | 79.8, 81.8, 76.8% | 79.5% | 0.896 | 11.7 | 123k | 18/12 (p=0.36) |

- B4 v13 có trung bình giải trọn cao nhất (82.2% so với B3 78.2%, hơn 4 điểm) và giờ cũng có điểm từng phần cao nhất (0.913 so với 0.912; ở 3 lượt B3 còn nhỉnh hơn).
- Lượt thấp nhất của B4 v13 (79.8%) cao hơn trung bình của B3. B3 chỉ có 1/5 lượt (81.8%) vượt lượt thấp nhất của B4 v13.
- So từng bài với B3 qua 5 lượt: 22/12, p=0.12. Hướng nghiêng về B4 nhưng chưa đạt mức ý nghĩa 0.05. Với H0, B1, B2: p<0.01.
- Chi phí: số bước ít nhất (12.8 so với B3 14.9), token mỗi bài ngang B3.

**Kết quả TB2, 5 lượt (`tb2mid`, 33 bài test).**

| Phương pháp | Lượt | Giải trọn từng lượt | TB giải trọn | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|---|
| H0 | 5 | 36.4, 39.4, 33.3, 30.3, 36.4% | 35.2% | 0.638 | 12.8 | 99k | 12/7 (p=0.36) |
| B1 | 5 | 30.3, 33.3, 51.5, 42.4, 33.3% | 38.2% | 0.645 | 14.4 | 116k | 9/6 (p=0.61) |
| B2 | 5 | 30.3, 39.4, 33.3, 30.3, 36.4% | 33.9% | 0.640 | 12.8 | 97k | 11/7 (p=0.48) |
| B3 | 5 | 24.2, 33.3, 33.3, 24.2, 30.3% | 29.1% | 0.550 | 15.2 | 183k | 13/4 (p=0.05) |
| **B4 v13** | 5 | 45.5, 39.4, 36.4, 51.5, 42.4% | **43.0%** | **0.658** | 29.9 | 370k | – |
| B4 trước v13 | 3 | 42.4, 36.4, 36.4% | 38.4% | 0.669 | 24.7 | 311k | 8/6 (p=0.79) |

- B4 v13 có trung bình giải trọn cao nhất (43.0% so với B1 38.2%, hơn khoảng 1.6 bài mỗi lượt). Ở 5 lượt, điểm từng phần của nó cũng cao nhất trong các phương pháp được so (0.658 so với B1 0.645; ở 3 lượt B1 còn nhỉnh hơn).
- Lượt 4–5 (chạy sau khi đã chốt harness): B4 v13 được 17 và 14 bài. Baseline tốt nhất ở mỗi lượt lần lượt là 14 (B1) và 12 (H0).
- So từng bài với B1: 9/6, p=0.61. Với 33 bài và độ dao động lớn của B1 (10 đến 17 bài một lượt), khác biệt này chưa có ý nghĩa thống kê. Với B3: 13/4, p=0.05.
- Chi phí: B4 v13 dùng khoảng gấp đôi số bước và gấp ba số token của B1. Phần lớn đến từ vòng lặp gốc của harness B4 (đã có từ trước v13: B4 trước v13 dùng 24.7 bước, 311k token).

**Tổng hợp sau 5 lượt (AppWorld, TB2) và 3 lượt (BCP).**

| Benchmark | B4 v13 | Baseline tốt nhất | So từng bài với baseline đó (B4 thắng/thua) | Điểm từng phần: B4 v13 / baseline đó |
|---|---|---|---|---|
| BrowseComp-Plus (3 lượt) | **34.0%** | H0 23.7% | 23/1 (p<0.01) | 0.340 / 0.237 |
| AppWorld (5 lượt) | **82.2%** | B3 78.2% | 22/12 (p=0.12) | 0.913 / 0.912 |
| Terminal-Bench 2 (5 lượt) | **43.0%** | B1 38.2% | 9/6 (p=0.61) | 0.658 / 0.645 |

- B4 v13 có trung bình giải trọn cao nhất và điểm từng phần cao nhất trên cả ba benchmark. Khoảng cách chắc chắn trên BCP. Trên AppWorld và TB2, hướng khác biệt nghiêng về B4 nhưng chưa đạt p<0.05 so với baseline mạnh nhất.
- Hai lượt thêm cho cả hai benchmark đều giữ nguyên thứ hạng: B4 v13 đứng đầu ở trung bình 3 lượt, và cũng đứng đầu ở trung bình 5 lượt.
- Không sửa phương pháp nào sau khi xem các lượt này, đúng như giao thức.

## 34. B4 v15: pipeline tự định vị chỗ harness còn trượt rồi mới thiết kế sửa ("residual signature boosting", `B4_SIGBOOST`, mặc định bật)

**Bản dự phòng.** Bản v13 được đóng băng ở `frozen/b4_v13/` (commit `b58e49f`, tag cục bộ `b4-v13-backup`): ba harness cuối, `MANIFEST.sha256`, và cách chạy lại test. Mọi kết quả v13 ở §33 vẫn giữ nguyên.

**Về v14.** Bản v14 ("kiểm soát lần chốt", `agent_loop/metacog.py`) là một cơ chế harness viết tay. Nó bị dừng trước khi có kết quả val, vì mục tiêu là cải tiến *pipeline* cải tiến harness, không phải tự tay cải tiến harness. Mã của nó vẫn còn nhưng tắt (`B4_METACOG=0`).

**Vấn đề của pipeline cũ (đọc từ sổ thí nghiệm của ba lượt chạy, chỉ train/val).**
- Phễu ứng viên rất hẹp. BCP: 18 ứng viên, 2 được merge. AppWorld: 20 ứng viên, 1 được merge. TB2: 10 ứng viên, 1 được merge. Khoảng một nửa số ứng viên chết vì code không đổi được hành vi (INEFFECTIVE, DEAD CODE, NOT BUILT).
- Các thay đổi thắng lớn nhất ở v12–v13 (giữ lời gọi kết thúc lại để kiểm tra, chặn lời bỏ cuộc, chuỗi `fail`, số bước tối thiểu) đều do người đọc các lượt trượt, thấy một dấu hiệu thống kê, rồi viết luật tay. Pipeline không tự tìm ra chúng.
- Lý do: ở pipeline cũ, LLM phải tự đoán cả *chỗ* agent trượt lẫn *cách* sửa. Điều kiện `when` do LLM đề xuất và chỉ được đo sau đó.

**Ý tưởng v15.** Tách hai việc ra, như sửa chương trình tự động (định vị lỗi trước, sinh bản vá sau) và như boosting (mỗi vòng học trên phần dư của mô hình hiện tại):
1. **Phần dư.** Harness hiện tại chạy trên các bài train (2 lượt mỗi bài). Các lượt trượt của nó là phần dư cần sửa.
2. **Định vị bằng thống kê, không dùng LLM** (`baselines/b4_signatures.py`). Pipeline khai phá các *chữ ký lỗi*: điều kiện mà một component kiểm tra được trên trajectory đang chạy, và đúng ở lượt trượt nhiều hơn hẳn lượt đạt. Có ba họ điều kiện:
   - trạng thái bước: một đặc trưng bước (`STEP_FEATURES`) so với ngưỡng, ở bất kỳ bước nào hoặc ngay lúc chốt;
   - con số tự khai: số agent tự ghi cạnh một nhãn trong lời chốt (`<nhãn>: <số>`), dưới hoặc trên ngưỡng;
   - từ ngữ: các cụm 1–2 từ trong lời chốt. Pipeline chỉ học những cụm xuất hiện ở ít nhất 15% số bài và không chứa từ nào của chính đề bài, nên không mang nội dung bài. Cụm chỉ gồm từ chức năng bị bỏ.
   
   Một chữ ký được giữ khi qua đủ bốn điều kiện:
   - (a) qua phép thử của v13 trên toàn bộ lượt: ít nhất 5 lượt của 3 bài, ít nhất 70% trượt, cao hơn phần còn lại 20 điểm, và không đúng ở gần như mọi lượt;
   - (b) **lặp lại được trên cả hai nửa rời nhau của tập bài train**;
   - (c) làm được gì đó: ở đa số lượt trượt, nó đúng lần đầu khi còn ít nhất 3 bước;
   - (d) không trùng (Jaccard dưới 0.6 trên các lượt trượt nó đánh dấu) với một chữ ký mạnh hơn.
3. **LLM chỉ thiết kế phản ứng.** Với mỗi chữ ký trong 3 chữ ký mạnh nhất, LLM nhận điều kiện dưới dạng code, số liệu, và đoạn cuối của các lượt trượt có chữ ký (kèm một lượt đạt của cùng bài nếu có). Nó chỉ viết component làm gì khi chữ ký đúng. Bản dựng đi qua đúng các cổng của vòng chính: cổng tĩnh, cổng khái quát hoá, chạy lại khô trên các lượt đã lưu.
4. **Chọn trên val.** Mỗi phản ứng dựng được sẽ chạy trọn val, so với lượt chạy mới của harness hiện tại, ít nhất 40 lượt mỗi bên. Phản ứng tốt nhất thay harness chỉ khi điểm cao hơn và số lượt giải trọn không ít hơn.
5. **Lặp lại.** Nếu có thay đổi được nhận, vòng sau khai phá lại trên phần dư của harness mới (tối đa 2 vòng). Vòng nào không nhận gì thì dừng.

**Kiểm tra: pipeline tự tìm lại các luật trước đây viết tay.** Chạy bộ khai phá trên các lượt train của H0 (đếm số lượt; trên BCP chỉ in các từ học được, không in câu hỏi):

| Benchmark | Chữ ký mạnh nhất tìm được | Lượt bị đánh dấu | Trượt (đánh dấu / còn lại) | So với luật viết tay |
|---|---|---|---|---|
| BCP | từ ngữ: "could", "couldn", "did not", "determine", "establish", "reliably", "found", "the evidence"… | 119 / 150 | 100% / 16% | trùng cổng bỏ cuộc v13 (120 lượt, 100% / 13%) |
| AppWorld | từ ngữ: "fail", "status" trong lời gọi kết thúc | 9 / 150 | 100% / 18% | trùng chuỗi `fail` của v13 (9 lượt) |
| TB2 | trạng thái: `dup_result == 1` (một kết quả lặp lại y hệt); `result_chars <= 36` (kết quả gần như rỗng); câu trả lời cuối ngắn (`answer_len <= 75`) | 13, 32, 8 / 76 | 92%, 75%, 88% / 46%, 39%, 50% | mới: không có luật tay tương ứng |

Bộ từ trên BCP được học từ dữ liệu, không lấy từ danh sách viết tay của v13. Trên BCP còn có chữ ký "tự khai `confidence` thấp", nhưng nó bị gộp vào chữ ký từ ngữ vì đánh dấu gần như cùng các lượt trượt.

**Quy tắc so sánh (từ người dùng, áp dụng từ đây).** Chỉ cải tiến *pipeline*, không sửa trực tiếp harness; mọi pipeline (B1–B4) bắt đầu từ cùng H0. Vì vậy:
- Các bước v12–v14 bị tắt (`B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0`). Luật và câu chữ của chúng do tôi viết tay sau khi đọc lượt trượt, nên kết quả v13 ở §33.11–§33.12 không được tính là kết quả của pipeline. B4 v13 chỉ còn là bản dự phòng.
- Kết quả hợp lệ của B4 trước v15 là harness cuối trước v12 (3 lượt test, §33.9–§33.10):

  | Benchmark | B4 | Baseline tốt nhất | So từng bài |
  |---|---|---|---|
  | BCP | 32.0% | 23.7% (H0) | hơn, p<0.01 |
  | AppWorld | 79.5% | 78.1% (B3) | hoà 11/11 |
  | TB2 | 38.4% | 38.4% (B1) | hoà |

- Một điểm phải nói rõ: harness BCP và TB2 ở trên có luật "từ chối mọi lần nộp bài trước bước N" (`control_min_steps_finish`). Luật này viết tay từ v7t, dùng làm phép đối chứng ("cải thiện có phải chỉ do agent chạy lâu hơn?"). Từ v9 nó lọt vào harness cuối qua bake-off. N do pipeline tự đo, nhưng luật thì viết sẵn. Ở v15, bước tỉa dưới đây sẽ thử bỏ nó như mọi thành phần khác.

**Thêm một bước của pipeline: tỉa bằng bỏ-từng-phần (backfitting, `B4_PRUNE`, mặc định bật).** Trước khi boosting, và chạy lại sau boosting nếu boosting có nhận thêm gì, pipeline thử bỏ lần lượt từng thành phần của harness cuối. Một thành phần có thể là variant của một slot, từng lớp variant nó bọc, hoặc đoạn văn bản bài học thêm vào system prompt. Mỗi bản bỏ-một-phần chạy trọn val và được so với lượt chạy mới của harness, ít nhất 40 lượt mỗi bên. Phép bỏ cho điểm cao nhất sẽ được áp dụng nếu nó không kém hơn và không giải trọn ít hơn: khi hoà thì chọn harness đơn giản hơn. Sau đó lặp lại trên phần còn lại. Bước này gỡ những thành phần đã thắng merge nhờ may mắn, như c6 trên TB2: c6 không cho lần nộp bài tới được verifier. Trước đây chính tôi phát hiện lỗi này và sửa tay ở v13.

**Đặt trong pipeline.** v15 (tỉa, rồi boosting, rồi tỉa lại) chạy sau các bước v9–v11 tự động (phát lại từ cache), trên harness cuối do pipeline tự làm từ H0.

**Giao thức (ghi trước khi có kết quả).**
- Chỉ val quyết định. Nếu harness cuối đổi ở benchmark nào, pipeline chạy một lượt test, rồi thêm lượt test bằng `scripts/rerun_test.py` cho đủ số lượt mà baseline đã có (BCP 3 lượt ở §33.10; AppWorld và TB2 5 lượt ở §33.12). So với đúng các lượt baseline đó; không baseline nào chạy lại. Không sửa gì dựa trên test.
- Nếu harness cuối không đổi ở benchmark nào, kết quả ở đó vẫn là harness trước v12.

### 34.1 Kết quả v15 trên val (BCP, AppWorld)

**Sửa thêm trước khi chạy: luật đối chứng không còn được vào chung kết bake-off (`B4_BAKE_CONTROLS=0`, mặc định).** Khi bước tỉa thử bỏ luật đối chứng viết tay trên BCP, điểm val giảm, nên pipeline sẽ giữ nó trong harness cuối. Điều đó trái quy tắc "harness cuối chỉ chứa những gì pipeline tự tìm ra". Từ giờ luật đối chứng chỉ dùng để đo (một cải thiện có phải chỉ do agent chạy lâu hơn), không bao giờ là ứng viên. BCP và TB2 phải phát lại bake-off; AppWorld không bị ảnh hưởng vì bake-off của nó chưa từng có luật đối chứng.

**BCP.**
- Bake-off (không còn luật đối chứng) chọn c1 (ghi chép bằng chứng) ở 36.7% trên 1 lượt val. Lượt chạy mới của harness đó chỉ được 26.7% (2 lượt), tức c1 thắng nhờ may.
- Tỉa, vòng 1 (tham chiếu 26.7%): bỏ c6 → 25.0%, bỏ c1 → 40.0%, bỏ c5 → 36.7%. Pipeline bỏ c1.
- Tỉa, vòng 2 (tham chiếu mới 30.0%): bỏ c6 → 30.0%, bỏ c5 → 38.3%. Pipeline bỏ c5.
- Tỉa, vòng 3 (tham chiếu mới 35.0%): bỏ c6 → 25.0%. Pipeline giữ c6. Harness còn đúng một phần do pipeline tự tìm: `agent_loop/c6_continue_low_yield_runs`.
- Boosting, vòng 1: 100 lượt train của harness này (24% đạt). 35 chữ ký qua kiểm định; giữ 3 sau khi gộp. Chữ ký mạnh nhất là con số tự khai: lời nộp bài ghi `confidence` dưới 90 (76 lượt của 40 bài; 97% trượt so với 8% ở phần còn lại; lặp lại trên cả hai nửa). Hai chữ ký còn lại chỉ nói "lượt chạy đã dài" (`since_error >= 21`, `new_so_far >= 22` lúc nộp bài).
- Phản ứng: s1a (cho chạy tiếp khi độ tự tin thấp) 33.3% so với tham chiếu 35.0%; s1c 18.3%; s1b không dựng được (code không đổi gì trên lượt đã lưu). Không nhận gì, boosting dừng.
- Test (1 lượt, harness chỉ có c6): **33.0%**. H0 trung bình 3 lượt là 23.7%.

**AppWorld.**
- Tỉa (tham chiếu 82.2% trên 90 lượt mới): bỏ c2 → 80.0%, bỏ văn bản bài học → 73.3%. Giữ cả hai.
- Boosting, vòng 1: 100 lượt train, 87% đạt, chỉ 13 lượt trượt dồn vào 8 bài (5 bài lượt nào cũng trượt). Không chữ ký nào qua kiểm định. Harness cuối không đổi (79.5% trên 3 lượt test; lượt 4–5 đang chạy để so cùng 5 lượt với baseline).

**Hai điểm yếu của v15 lộ ra từ đây.**
- *Phần dư quá nhỏ.* Khi harness đã khớp train (AppWorld 87%), phần dư của chính nó quá ít để chữ ký nào qua kiểm định, dù kiểu trượt vẫn còn. Trộn thêm các lượt train của H0 thì chữ ký "fail"/"status" trong lời gọi kết thúc lại qua kiểm định: 17 lượt, 100% trượt so với 13%; 8 trong 13 lượt trượt của harness hiện tại mang nó.
- *Chữ ký "lượt chạy đã dài".* Trên BCP, phần lớn chữ ký trạng thái chỉ nói lượt chạy đã dài (`since_error`, `new_so_far` hầu như tăng theo số bước). Không component nào cho một lượt sắp hết bước thêm bước được, nên phản ứng với chúng là phí.

### 34.2 B4 v16: phần dư gộp theo dòng dõi harness (`B4_SIG_POOL`, mặc định bật)

**Thay đổi (chỉ ở pipeline, `baselines/b4_comp.py`, `baselines/b4_signatures.py`).**
1. **Gộp phần dư theo dòng dõi.** Bộ khai phá đọc các lượt train của mọi harness trong dòng dõi: H0, mỗi harness boosting đã nhận, và harness hiện tại. Một kiểu trượt còn tồn tại qua dòng dõi sẽ có mặt ở nhiều lượt hơn hẳn. Chỉ giữ chữ ký còn đánh dấu ít nhất một lượt trượt của harness hiện tại. Phản ứng vẫn dựng trên harness hiện tại, chạy lại khô trên lượt của nó, và chọn trên val so với lượt chạy mới của nó như v15. Prompt thiết kế nói rõ số liệu lấy từ đâu và chữ ký đánh dấu bao nhiêu lượt trượt của harness hiện tại.
2. **Bỏ chữ ký "lượt chạy đã dài".** Một đặc trưng bước được coi là đo độ dài nếu nó là đặc trưng độ dài (số bước, tỉ lệ bước, số bước còn lại, độ dài lịch sử) hoặc có tương quan hạng với số bước, trên mọi bước, ít nhất 0.9 (`B4_SIG_PROXY_RHO`). Những đặc trưng này không được dùng ở "bất kỳ bước nào". Ở lúc nộp bài, chúng chỉ được dùng theo hướng "kết thúc sớm": một component giữ được lượt kết thúc sớm cho chạy tiếp, nhưng không cho được lượt kết thúc muộn thêm bước.
3. Mã ứng viên v16 bắt đầu bằng `l` (`l1a`…), không trùng thư mục hay kết quả đã lưu của v15.

**Kiểm tra trên dữ liệu train (không xem test).** Gộp H0 với harness hiện tại:
- AppWorld: chữ ký "fail"/"status" như trên.
- BCP: chữ ký từ ngữ bỏ cuộc mạnh nhất (192 lượt của 43 bài, 100% trượt so với 14%; 73 trong 76 lượt trượt của harness hiện tại mang nó).
- TB2 (chỉ H0): `reply_chars >= 282`, `result_chars <= 36`, từ "created", `dup_result == 1`, `answer_len <= 75`.

Đặc trưng bị coi là đo độ dài: `since_error` và `new_so_far` trên BCP; `same_tool_run` và `new_so_far` trên AppWorld; `new_so_far` trên TB2.

**Giao thức giữ nguyên như §34** (chỉ val quyết định; nếu harness cuối đổi thì test 1 lượt và thêm lượt cho đủ số lượt của baseline; không sửa gì theo test). Kết quả v15 ở §34.1 là một phiên bản trung gian của pipeline. Bản so với baseline là v16, chạy lại cho cả ba benchmark: các bước trước boosting phát lại từ cache, boosting chạy lại.

### 34.3 Kết quả v16 trên val BCP

- Phản ứng `l1a` cho chữ ký từ ngữ bỏ cuộc: nếu agent nộp bài bằng lời bỏ cuộc thì bắt nó chạy tiếp. Trên val chỉ được 20.0%, trong khi lượt chạy mới của harness hiện tại được 35.0% (2 lượt). Pipeline không nhận nó.
- `l1b` dựng không được: không lần chạy lại khô nào bị nó làm thay đổi.
- Harness cuối giữ như v15, test 33.0% (1 lượt).

Lý do thấy được: mỗi chữ ký chỉ có một lần đoán. Lần đoán đó lại được thử ngay bằng các lượt chạy đầy đủ trên val, mà val nhỏ nên nhiễu.

## 35. B4 v17: tìm kiếm nhiều độ trung thực cho mỗi chữ ký ("portfolio → screen → race → stack → prune")

**Ý tưởng.** v15 và v16 xử lý mỗi chữ ký bằng đúng một thiết kế. Thiết kế đó được thử thẳng bằng các lượt chạy đầy đủ trên val. Nếu đoán sai thì vòng boosting kết thúc. v17 biến bước này thành một bài toán tìm kiếm có phân bổ ngân sách, giống cách AutoML chọn cấu hình (successive halving, đánh giá nhiều độ trung thực). Mọi thứ nằm ở pipeline, harness chỉ nhận những gì pipeline tự tìm ra.

1. **Danh mục phản ứng (`B4_SIG_DESIGNS`, 3).** Mỗi chữ ký có tới 3 thiết kế. Mỗi thiết kế sau được xem các thiết kế trước và phải hoạt động khác đi: khác slot, khác loại sửa, hoặc tác động ở thời điểm khác của lượt chạy. Thiết kế đầu giữ mã `l1a` của v16, nên các lời gọi đã lưu được phát lại. Các thiết kế thêm mang mã `l1a2`, `l1a3`.
2. **Sàng lọc phản thực tế trên train (`B4_SIG_SCREEN`, 12 nhánh).** Mỗi phản ứng dựng được sẽ được rẽ nhánh trên các lượt train của harness hiện tại mà nó làm thay đổi. Hai phần ba là lượt trượt, ưu tiên lượt mang chữ ký. Một phần ba là lượt đúng, vì ở đó phản ứng chỉ có thể gây hại. Phản ứng qua vòng khi số lượt trượt nó sửa thành đúng nhiều hơn số lượt đúng nó làm hỏng. Bước này rẻ hơn chạy đầy đủ và dùng bài train, nên không tốn bài val cho những phản ứng không làm được gì.
3. **Đua trên val (`B4_RACE`, successive halving).** Các phản ứng qua vòng chạy lượt 1 trên mọi bài val, chạy song song với nhau. Sau mỗi lượt, giữ nửa tốt hơn (`B4_RACE_KEEP` 0.5) cùng những phản ứng kém người dẫn đầu không quá một lượt-bài. Tối đa `B4_RACE_ROLLS` = 3 lượt (TB2: 4). Người còn lại cuối cùng luôn chạy đủ số lượt. Lượt chạy mới của harness hiện tại chạy mọi lượt để làm mốc. Mỗi phản ứng được so với mốc trên cùng số lượt, với cùng luật nhận và chốt chặn như trước.
4. **Ghép chồng (`B4_SIG_STACK`).** Lấy người thắng tốt nhất của mỗi chữ ký và đặt chồng lên nhau, mỗi cái ở một slot khác. Vì chúng xử lý những kiểu trượt khác nhau, phần lợi có thể cộng lại. Bản ghép chỉ được nhận nếu hơn người thắng đơn lẻ tốt nhất.
5. **Tỉa (backfitting) cũng đua.** Các phép bỏ từng thành phần chạy song song. Phép bỏ nào tụt lại thì bị cắt sau một lượt, vì thành phần đó rõ ràng có ích.

**Tăng tốc (chỉ là cài đặt chạy, không đổi episode nào).**
- AppWorld trước đây chạy tuần tự từng bài, vì timeout của nó dựa vào signal và đồng hồ của nó dùng chung cho cả tiến trình. Giờ mỗi episode, và mỗi nhánh rẽ, chạy trong một tiến trình riêng (`baselines/episode_proc.py`). Tối đa `AW_PROCS` tiến trình cùng lúc, mỗi tiến trình có thư mục thí nghiệm AppWorld riêng. Phép thử nhanh: 2 bài train chạy song song trong 40 giây.
- Các benchmark khác dùng đủ số luồng (`B4_WORKERS`) thay vì bị chặn ở 4.
- Các ứng viên của cùng một lượt đua chạy song song (`B4_PAR`).

**Giao thức giữ nguyên** (chỉ val quyết định; nếu harness cuối đổi thì test 1 lượt, rồi thêm lượt cho đủ số lượt của baseline). Cả ba benchmark chạy lại cùng lúc từ cache. Các bước trước boosting cho ra cùng kết quả như v16.

### 35.1 Kết quả v17

- **BCP.** Bước tỉa cho ra cùng harness như v16 (giữ c6). Pipeline tìm được hai chữ ký: từ ngữ bỏ cuộc lúc nộp bài, và `same_tool_run >= 16`. Cả 4 phản ứng dựng được đều bị sàng lọc loại (số lượt trượt sửa được / số lượt đúng làm hỏng: 0/4, 0/1, 1/2, 0/3), nên không tốn lượt val nào. Harness không đổi, test 33.0%.
- **AppWorld.** Chữ ký tìm được là từ ngữ "fail|status" lúc nộp bài.
  - `l1a` (thêm các pha cho agent_loop) qua sàng lọc 4/0. Đua đủ 3 lượt nhưng không hơn mốc: 0.882 so với 0.895, cùng tỉ lệ giải trọn 0.822.
  - `l1a3` (context_mgmt) qua sàng lọc 4/2, bị loại ở lượt đua thứ 2.
  - Harness không đổi, test 79.8%.
- **Sửa lỗi trong lúc chạy.** Hàm `race` so tỉ lệ giải trọn đã làm tròn của ứng viên với tỉ lệ chưa làm tròn của mốc. Hai số bằng nhau vì thế bị đọc thành "ít bài giải trọn hơn". Đã sửa và thêm test. Lỗi này không đổi kết quả AppWorld ở trên, vì `l1a` cũng không hơn mốc về điểm.
- **Kết luận.** Khâu chọn của v17 làm đúng việc: nó loại phản ứng kém trước khi tốn bài val. Chỗ nghẽn là chất lượng ứng viên, tức khâu định vị và đề xuất. Trên BCP mọi chữ ký đều nằm ở lúc nộp bài, khi đó đã quá muộn để phản ứng.

## 36. B4 v18: định vị bước then chốt bằng Monte-Carlo (`B4_MCV`)

**Vấn đề.** Chữ ký của v15–v17 chỉ thấy những gì một đặc trưng bước cho thấy. Trên BCP chúng đều rơi vào lúc nộp bài. Chúng tôi đã thử dùng một mô hình giá trị học từ đặc trưng bước: dự đoán lượt có thành công không, từ phần đầu của lượt (out-of-fold, 309 lượt train BCP).
- Ở 25% đầu lượt, mô hình không đoán được gì: AUC 0.46–0.50. Ở 50% và 75% thì AUC là 0.66 và 0.81.
- Nếu tính cả đặc trưng lúc nộp bài, 44% "bước ngoặt" của lượt trượt rơi vào 10% cuối lượt.
- Nếu bỏ các đặc trưng đó, bước ngoặt dời về đầu lượt, đúng chỗ mô hình không có kỹ năng. Đó là nhiễu.

Vậy giá trị của một trạng thái nên được ĐO, không nên đoán.

**Cơ chế.**
1. Với mỗi lượt train trượt của harness hiện tại (tối đa `B4_MCV_RUNS` = 16, ưu tiên mỗi bài một lượt), pipeline rẽ nhánh lượt đó ngay tại các trạng thái của chính nó: lời gọi agent ở 25/50/75% lượt (`B4_MCV_POINTS`). Nhánh dùng cùng harness: phát lại các phản hồi đã lưu tới lời gọi p, rồi gọi model thật từ p (`b4_diff` `fork_at`). Mỗi điểm lấy `B4_MCV_K` = 2 mẫu.
2. Tỉ lệ mẫu thành công ước lượng giá trị V(p) của trạng thái. Điểm cuối cùng mà một mẫu còn thành công (V > 0) là chỗ lượt bắt đầu đi sai. Các trường hợp được xếp theo mức tụt V(p) − V(điểm sau).
3. Mỗi trường hợp là một cặp đối chứng có CÙNG lịch sử: nhánh gốc (trượt) và một mẫu lấy lại từ đúng trạng thái đó (thành công). Một trạng thái, hai tương lai. Cặp này sạch hơn nhiều so với "một lượt trượt và một lượt đúng của cùng bài", vì hai lượt đó khác nhau ngay từ bước đầu.
4. LLM thiết kế đọc 3 cặp (prompt `DECISIVE`). Mỗi thiết kế trong danh mục đọc các cặp khác nhau. Nó đề xuất một sửa đổi để harness đẩy agent về phía tương lai thành công. Sửa đổi phải nói rõ thành phần nhận ra thời điểm đó trên trajectory bằng cách nào.
5. Các bước sàng lọc, đua, ghép chồng và tỉa giữ nguyên như v17. Đây là nguồn định vị thứ hai của giai đoạn chữ ký, đứng cạnh bộ khai phá chữ ký.

**Tính mới.** Đây là gán công trạng (credit assignment) kiểu Monte-Carlo trên trajectory của agent, như ước lượng giá trị trong RL. Nó được dùng để định vị chỗ HARNESS cần đổi, không phải để huấn luyện model. Proposer đọc một phép đối chứng đã đo được, không đọc lời đoán.

**Đúng quy tắc.** Đây chỉ là thay đổi khâu định vị của pipeline. Không có luật hay câu chữ nào được viết tay vào harness. Sửa đổi do LLM thiết kế của pipeline đưa ra và qua cùng các cổng như mọi ứng viên khác.

**Kiểm tra.** Trên lượt BCP thật: không có `fork_at` thì phát lại khớp lượt đã lưu tới cuối; có `fork_at` thì nhánh sống đúng từ lời gọi p. Có 5 test mới, bộ test đủ 201 passed.

**Chạy.** Chạy lại từ cache trên BCP và AppWorld: các bước trước phát lại, giai đoạn chữ ký có thêm nguồn định vị mới. TB2 chạy sau khi v17 xong.

### 36.1 Kết quả v18 trên BCP, và v18b

- **BCP (v18).** Pipeline lấy mẫu lại 16 lượt trượt, 96 nhánh. Chỉ 1 lượt có trạng thái mà từ đó agent còn thành công được. V trung bình là 0.0 / 0.03 / 0.03 ở 25 / 50 / 75% lượt. Thiết kế cần ít nhất 3 trường hợp, nên không có thiết kế từ nguồn này. Phần còn lại giống hệt v17: harness không đổi, test 33%.
- **Đọc kết quả.** Trên BCP, từ 25% lượt trở đi, lượt trượt gần như không cứu được. Có hai khả năng: lượt hỏng từ rất sớm, hoặc bài đó quá khó với model. Nếu là trường hợp thứ hai, không sửa đổi harness nào giữa lượt giúp được.
- **v18b (cải tiến khâu lấy mẫu, vẫn là thay đổi pipeline).**
  1. Chỉ lấy mẫu lại lượt trượt của những bài mà ít nhất một lượt trong dòng dõi harness đã giải được (`B4_MCV_SOLVED`). Bài chưa lượt nào giải được thì V = 0 ở mọi điểm, không có gì để định vị.
  2. Lượt nào có V = 0 ở mọi điểm thì được lấy mẫu thêm một lần ở điểm sớm 8% lượt (`B4_MCV_EARLY`), vì lượt có thể đã hỏng trước điểm đầu tiên.
- **Kết quả v18b trên BCP.**
  - Chỉ 6 lượt trượt đủ điều kiện (bài từng giải được). 3 lượt trong số đó được lấy mẫu thêm ở điểm sớm 8%. Tìm được **4** trạng thái then chốt, nằm ở 8%, 25%, 50% và 75% lượt; v18 chỉ tìm được 1.
  - Ba thiết kế từ nguồn này: `l1c` (khi các truy vấn liên tiếp trùng nhau thì nhắc agent) bị sàng lọc loại (sửa 0 / hỏng 1). `l1c2` và `l1c3` là code chết: điều kiện của chúng không lần nào đúng trên 100 lượt đã lưu.
  - Harness không đổi, test 33%.
- **AppWorld v18.** 7 trạng thái then chốt. Trong 3 thiết kế từ nguồn này có 2 là code chết. Cái còn lại, `l1b3` (khi kết quả bị cắt thì thêm bản tóm tắt tiến trình vào ngữ cảnh), qua sàng lọc 3/1. Trong vòng đua trên val, mỗi lượt có 30 bài:
  - harness đang dùng: 0.800 / 0.833 / 0.833
  - `l1b3`: 0.800 / 0.867 / 0.867

  Pipeline nhận `l1b3`. Trên 100 lượt train, harness mới đạt 0.88 ở vòng chữ ký 2; harness cũ đạt 0.87 ở vòng 1.
- **v18c (khâu đề xuất của pipeline).** Thiết kế từ cặp đối chứng chỉ mô tả "thời điểm hành động" bằng lời thì thường là code chết. Giờ thiết kế phải nêu thời điểm đó bằng một biểu thức `when` trên đặc trưng bước, cùng ngôn ngữ điều kiện tiên quyết như vòng lõi. Pipeline đo nó trước khi có dòng code nào:
  - Biểu thức phải đúng trong cửa sổ then chốt (từ trạng thái tới điểm lấy mẫu kế tiếp) của ít nhất một nửa số trường hợp (`B4_MCV_WHEN_HIT`).
  - Nó cũng phải xuất hiện trên đủ số lượt đã lưu (`check_when`).
  - Nếu trượt, LLM nhận lại con số đo được và trả lời lại, tối đa 3 lần (`B4_MCV_WHEN_TRIES`).
  - Prompt cho thấy giá trị đặc trưng bước tại mỗi trạng thái, và người viết code nhận đúng biểu thức đó.
- **Kết quả v18c trên BCP.**
  - Pipeline dùng lại 4 trạng thái then chốt của v18b (lấy từ bộ đệm). Cả ba thiết kế đều nêu được `when` đúng ở các trạng thái đó; `l1c` phải trả lời lại một lần sau khi nhận số đo. Không thiết kế nào là code chết; ở v18b có 2/3 là code chết.
  - Sàng lọc phản thực tế: `l1c` sửa 0 / hỏng 1, `l1c2` 1 / 1, **`l1c3` 3 / 1, qua sàng lọc**. Đây là lần đầu từ v15 có thiết kế BCP qua được sàng lọc.
  - Đua trên val (3 lượt × 30 bài): `l1c3` được 10 / 11 / 10 (31/90 = 0.344). Lượt chạy mới của harness đang dùng được 11 / 10 / 12 (33/90 = 0.367). Pipeline loại `l1c3`.
  - Harness không đổi, test 33%.
- **Đọc kết quả v18c.**
  1. Bắt thiết kế nêu `when` đo được đã giải quyết vấn đề code chết.
  2. Nhưng 3 sửa / 1 hỏng trên 12 nhánh là quá ít để phân biệt với nhiễu. Ở quy mô cả lượt chạy, thay đổi đó không giúp.
  3. Trên BCP, 4 trạng thái then chốt từ 6 lượt trượt có thể là giới hạn của nguồn tín hiệu này: phần lớn lượt trượt là bài model không giải được ở bất kỳ điểm nào.


## 37. B4 v19: sàng lọc phản thực tế có đối chứng, cân theo tỉ lệ thật (`B4_SCREEN_CTRL`, mặc định bật)

- **Vấn đề của khâu sàng lọc v17 (lỗi của pipeline, không phải của harness).**
  - Sàng lọc rẽ nhánh lượt train tại chỗ thiết kế bắt đầu thay đổi request: khoảng hai phần ba là lượt trượt, một phần ba là lượt thành công. Nó so kết quả nhánh với kết quả đã lưu: lượt trượt thành ra thành công là "sửa", ngược lại là "hỏng". Qua nếu sửa > hỏng.
  - v18 cho thấy lấy mẫu lại chính harness hiện tại từ trạng thái của lượt trượt đã thành công 10–35% số lần trên AppWorld. Nên một thay đổi vô tác dụng vẫn "sửa" được vài lượt nhờ may rủi và dễ qua sàng lọc.
  - Số liệu khớp với điều đó. Trên AppWorld vòng 1, `l1a2` qua sàng lọc với 7 sửa / 0 hỏng nhưng là thiết kế tệ nhất trong vòng đua (0.700, bị loại sớm). Trên BCP v18c, `l1c3` qua với 3 / 1 rồi thua vòng đua.
  - Thêm một lệch nữa: sàng lọc lấy mẫu dư lượt trượt (2/3), trong khi phần lớn lượt mà thiết kế chạm tới có thể là lượt thành công. Khi train đạt 0.87, một lần hỏng trên lượt thành công nặng hơn nhiều so với một lần sửa trên lượt trượt.
- **v19.**
  1. **Đối chứng cùng trạng thái.** Mỗi nhánh còn sống của thiết kế được ghép với harness hiện tại, lấy mẫu lại tại đúng lời gọi model đó (`screen_controls`, dùng cơ chế `fork_at` của v18).
     - Nhánh kết thúc mà không gửi request mới, hoặc rẽ sau phản hồi cuối của lượt đã lưu, có đối chứng chắc chắn: kết quả đã lưu.
     - Nhánh không có đối chứng dùng được thì bị bỏ ra.
  2. **Ước lượng theo tầng, cân theo tổng thể.** Hiệu số nhánh trừ đối chứng được lấy trung bình trong từng tầng (lượt đã lưu trượt / thành công). Rồi nhân với số lượt train mà thiết kế chạm tới trong tầng đó (`controlled_effect`). Kết quả là ước lượng số lượt train được giải thêm (hoặc mất đi) nếu nhận thiết kế. Qua nếu ước lượng dương.
  3. Thứ tự vào vòng đua xếp theo ước lượng này.
- **Đây là thay đổi của pipeline.** Không có luật, component hay câu chữ nào cho harness được viết tay. Pipeline chỉ đo tốt hơn xem một thiết kế do nó tự đề xuất có thật sự giúp hay không.
- **Chi phí.** Mỗi nhánh còn sống thêm một lượt lấy mẫu lại. Đổi lại, thiết kế vô tác dụng không vào vòng đua (3 lượt × 30 bài val mỗi thiết kế).

### 37.1 Kết quả sàng lọc v19 trên BCP, phản biện của Claude B, và v19b

- **BCP v19** (tiếp tục từ bộ đệm v18c, cùng 7 thiết kế ở vòng chữ ký 1):

  | Thiết kế | v17: sửa / hỏng so với kết quả đã lưu | v19: sửa / hỏng so với đối chứng | ước lượng (lượt train) | v19 |
  |---|---|---|---|---|
  | `l1c3` | 3 / 1 (qua) | 2 / 2 | 0.0 | loại |
  | `l1b2` | 1 / 1 | 1 / 0 | +4.9 | qua |
  | `l1a3` | 1 / 2 | 1 / 1 | +2.9 | qua |
  | `l1a`, `l1c`, `l1c2`, `l1b3` | loại | loại | ≤ 0 | loại |

  - `l1c3` từng qua sàng lọc v17 nhưng thua vòng đua v18c (0.344 so với 0.367). Sàng lọc có đối chứng loại nó ngay: hai trong ba lần "sửa" là may rủi, vì harness hiện tại lấy mẫu lại từ cùng trạng thái cũng thành công.
- **Phản biện của Claude B (B-0001).** B dùng mô phỏng null, bootstrap từ các lượt val đã lưu.
  1. **Luật nhận của vòng đua** (điểm > mốc) nhận nhầm một ứng viên giống hệt mốc với xác suất 0.44 khi có 1 ứng viên và 0.68 khi có 3 ứng viên. Nguyên nhân: chỉ khoảng 6/30 bài val có kết quả lúc được lúc không. Biên của `l1b3` trên AppWorld chưa tách được khỏi nhiễu (null đạt được biên đó với xác suất 0.39). B sẽ viết ngưỡng nhận hiệu chỉnh theo phân phối null "max trong K ứng viên" (`B4_NULLCAL`).
  2. **Sàng lọc 12 nhánh:** độ lệch chuẩn của ước lượng khoảng 27 lượt train trên AppWorld, nên không dùng để xếp hạng được; SPRT cũng quá đắt. Ngoài ra, ưu tiên lượt trượt mang chữ ký mà lại nhân với mọi lượt trượt bị chạm là có độ lệch.
- **v19b (`B4_SCREEN_STRATA`, mặc định bật cùng `B4_SCREEN_CTRL`).**
  - Có ba tầng: lượt trượt mang chữ ký, lượt trượt khác, lượt thành công. Số nhánh của mỗi tầng tỉ lệ với số lượt bị chạm trong tầng, tối thiểu 2 nếu tầng không rỗng. Mỗi tầng tự cân theo số lượt của nó.
  - Ước lượng đi kèm sai số chuẩn, có hiệu chỉnh tổng thể hữu hạn.
  - Qua nếu `delta + Z·SE > 0` (`B4_SCREEN_Z`). Z = 0 (mặc định) đòi ước lượng dương. Z = 1 biến sàng lọc thành bộ lọc tác hại, chỉ loại thiết kế rõ ràng có hại; nên bật khi luật đua đã được hiệu chỉnh theo null.
  - Trên AppWorld, nơi phần lớn lượt bị chạm là lượt thành công, nhánh giờ dồn vào lượt thành công, đúng chỗ tác hại xảy ra.
- **Kết quả đua của BCP v19.**
  - `l1b2` (sàng lọc +4.9) bị loại sau lượt đua đầu: 8/30, so với 11/30 của mốc.
  - `l1a3` (sàng lọc +2.9) được 11 / 10 / 12, đúng bằng mốc (33/90). Hòa thì không được nhận.
  - Harness không đổi, test 33%.
  - Ghép 3 thiết kế BCP đã đua với kết quả sàng lọc của chúng (`scripts/screen_vs_race.py`): tương quan hạng (Spearman) giữa ước lượng sàng lọc và biên đua là −0.50. Trên AppWorld (4 thiết kế, sàng lọc kiểu cũ) là −0.40.
  - Cả hai khớp với ước tính độ lệch chuẩn của Claude B: với 12 nhánh, sàng lọc loại được thiết kế "sửa nhờ may rủi" (`l1c3`) nhưng không xếp hạng được các thiết kế còn lại. Vì vậy từ v19b, vai trò của sàng lọc là bộ lọc tác hại (`B4_SCREEN_Z=1`). Việc chọn để lại cho vòng đua, có ngưỡng nhận hiệu chỉnh theo null (`B4_NULLCAL`, §37.2).

### 37.2 Ngưỡng nhận hiệu chỉnh theo null (`B4_NULLCAL`, do Claude B viết, mặc định tắt)

- **Vấn đề.** Vòng đua và bake-off nhận ứng viên tốt nhất trong K ứng viên khi điểm val của nó cao hơn mốc. Với 30 bài val mà chỉ khoảng 6 bài có kết quả lúc được lúc không, K bản sao của chính mốc thắng theo cách đó 40–80% số lần (mô phỏng `scripts/race_null_sim.py`: AppWorld 0.44 / 0.68 / 0.78 với K = 1 / 3 / 6).
- **Cơ chế** (`baselines/b4_nullcal.py`):
  - Biên mà người thắng phải vượt là phân vị q (0.9) của biên tốt nhất mà K bản sao của mốc đạt được.
  - Phân phối này bootstrap theo từng bài từ các lượt val của mốc, phát lại đúng thủ tục halving của vòng đua (hoặc mọi lượt như bake-off). Đây là phép kiểm định thống kê max kiểu Westfall–Young.
  - `B4_NULLCAL_CONFIRM` = n: người thắng và mốc mỗi bên chạy n lượt val mới, tag riêng. Chỉ các lượt này quyết định, nên không còn winner's curse.
- **Số liệu** (mô phỏng của B trên lượt đã lưu):
  - AppWorld, K=3: nhận nhầm giảm từ 0.68 xuống 0.10, mà vẫn nhận ứng viên sửa thật 1 bài val 9/10 lần.
  - Biên +0.0068 của `l1b3` không vượt ngưỡng +0.0147, nên dưới luật mới nó không được nhận.
  - Trên BCP, kết hợp với 2 lượt xác nhận thì quá chặt: ứng viên sửa 1 bài chỉ được nhận khoảng 10% số lần. Vì vậy số lượt xác nhận là cài đặt theo benchmark: AppWorld 2, BCP 0.
- **Thay đổi kèm theo** (của A, sau khi review):
  - Mỗi bản ghi kết quả mang mã băm nội dung harness (`root_hash`). Khi resume, cả bộ đệm lẫn túi bootstrap của nullcal đều bỏ lượt của harness khác được dựng vào thư mục cùng tên.
  - `sigboost.json` được lưu sau mỗi vòng.
- **Lỗ hổng A tìm ra, và bản sửa của B (`B4_NULLCAL_PERM`, mặc định bật cùng `B4_NULLCAL`).**
  - Bake-off BCP chỉ có 1 lượt, nên mỗi bài val có đúng 1 lượt của mốc. Túi bootstrap theo bài vì thế không có phương sai, và ngưỡng rơi về 0 (BCP v19b: bake-off `need` = 0.0). Phép hiệu chỉnh tắt hẳn đúng lúc dữ liệu ít nhất.
  - Bản sửa: dưới giả thuyết null, mốc và K ứng viên hoán đổi được cho nhau. Túi của mỗi bài vì vậy gồm cả lượt của mọi ứng viên trong lần chọn đó (null hoán vị). Bake-off chọn lại sau khi biết ngưỡng gộp.
  - Mô phỏng của B (bake-off, 30 bài, 6 bài kết quả lẫn lộn, K=3). Nhận nhầm một bản sao của mốc:

    | | 1 lượt mỗi bài | 3 lượt mỗi bài |
    |---|---|---|
    | bản cũ | 0.59 | 0.23 |
    | null hoán vị | 0.02 | 0.03 |
    | oracle (biết xác suất thật của từng bài) | 0.03 | 0.02 |

    Bản cũ dễ dãi cả khi có 3 lượt, vì với bài lẫn lộn, 3 lượt trùng kết quả khoảng 30% số lần. Vì vậy ngưỡng +0.0445 của BCP v19b là quá thấp.
  - Độ mạnh bị giới hạn bởi số lượt. Với bake-off 1 lượt, ứng viên sửa 4 bài chỉ được nhận 51% số lần. `c1` trên BCP (+1 bài) phải xem là chưa được kiểm định. Muốn thấy sửa 1–2 bài cần nhiều lượt hơn, hoặc dùng ước lượng nhánh trên vùng bị chạm (I-14).
  - Về sau tìm ra một lỗi đặt tâm của null này khi dùng cho bake-off với `fixed_ref=True`; xem §37.14.
- **Đối chứng cân bằng (`B4_CTRL_BOTH`, B viết).** Hiệu f − (s + c)/2, trong đó s là kết quả đã lưu và c là mẫu lấy lại. Cách này không chệch kể cả khi chia tầng theo chính s, vì mỗi tầng cân theo đúng số lượt bị chạm; có test mô phỏng. SD giảm khoảng 16% với cùng chi phí. Nhánh không có c thì dùng s.

### 37.3 Vùng chạm trên val và cổng vùng chạm (v19c, `B4_FP_GATE`, mặc định bật)

Claude B viết `scripts/fec_offline.py` (I-14 bước 1). Script dry replay từng thiết kế của một vòng SIGBOOST trên các
lượt val đã lưu của harness hiện tại, không gọi model, và cho biết thiết kế đổi bao nhiêu lượt.
Kết quả trên AppWorld v18, vòng 1: harness hiện tại có 180 lượt val đã lưu (30 bài × 6 lượt: 3 lượt bake-off và 3 lượt fresh).

| thiết kế | độ phủ | lượt bị chạm | tỉ lệ | đổi ngay request đầu | vị trí phân kỳ (trung vị) | biên race (số lượt) |
|---|---|---|---|---|---|---|
| l1a | 1.0 | 148 | 0.82 | 0 | 0.67 | −0.0136 (3) |
| l1a2 | 1.0 | 180 | 1.00 | 180 | 0.00 | −0.0444 (1) |
| l1a3 | 1.0 | 0 | 0.00 | 0 | – | −0.0420 (2) |
| l1b3 | 1.0 | 180 | 1.00 | 0 | 0.09 | +0.0068 (3), được nhận |

Đọc bảng:
- **Thiết kế SIGBOOST trên AppWorld rất rộng.** Ba thiết kế có tác dụng đổi 82–100% lượt val. Vì vậy đánh giá chỉ
  trên vùng chạm (FEC) ở đây không rẻ hơn race, trừ khi khâu dựng được phản hồi để khoanh hẹp (CONFINE, B đang viết).
- **Race đã tốn 2 lượt val cho một thiết kế không có tác dụng nào trên val.** l1a3 không đổi request hay action nào
  trong 180 lượt. Theo lập luận ghép cặp (cùng đường đi cho tới một điểm phân kỳ không bao giờ tới), hiệu ứng thật
  của nó trên val bằng 0. Race vẫn đo được −0.042. Đó là nhiễu của race trên một sửa đổi rỗng, gấp 6 lần biên +0.0068
  mà l1b3 được nhận ở vòng này. Đây cũng là bằng chứng trực tiếp rằng AppWorld cần ngưỡng null (§37.2).

**v19c, cổng vùng chạm.** Sau sàng lọc và trước race, `fp_gate()` dry replay từng thiết kế trên các lượt val đã lưu
của harness hiện tại, mỗi lượt một lần. Thiết kế bị bỏ khỏi race nếu không đổi lượt nào và ít nhất `B4_FP_COVER`
(0.9) số lượt được replay trung thực. Khi độ phủ thấp hơn thì chưa biết hiệu ứng, nên thiết kế vẫn được đua.
Cổng không gọi model, và ghi vùng chạm của mọi thiết kế vào `rlog["fp_gate"]`.
Bước 2 của FEC (nhánh có gọi model, `--ids l1a --kf 2`) đang chạy để kiểm tra Δ̂ có khớp biên race của l1a hay không.

Cùng phép đo trên BCP, vòng 1. Harness hiện tại có 150 lượt val đã lưu (30 bài × 5 lượt), độ phủ 1.0:

| thiết kế | l1a2 | l1b3 | l1a3 | l1c2 | l1b2 | l1c3 | l1a | s1c | s1a | l1c |
|---|---|---|---|---|---|---|---|---|---|---|
| tỉ lệ lượt val bị chạm | 0.00 | 0.27 | 0.32 | 0.41 | 0.42 | 0.50 | 0.71 | 0.71 | 0.78 | 0.91 |

Thiết kế trên BCP hẹp hơn AppWorld nhiều. Với ngưỡng share ≤ 0.3, l1b3 đủ điều kiện được chấm bằng FEC ngay cả khi
chưa có CONFINE. l1a2 không đổi lượt val nào, nên cổng sẽ bỏ nó.

**Hai lỗi đệm tìm ra khi đo BCP, đã sửa.**
- `reference()` (b4_diff) lưu đệm cả kết quả của lần replay tham chiếu kết thúc bằng lỗi.
- Bộ nhớ dry replay `_dry_memo`, dùng khi resume, lưu kết quả dựa trên các tham chiếu lỗi đó.
- Hậu quả: một tiến trình thiếu dịch vụ của môi trường (ở đây là JVM của bộ tìm kiếm BCP) làm 150 lượt val bị đánh
  dấu "không rẽ được" vĩnh viễn. Mọi phép rẽ, sàng lọc hay đo vùng chạm về sau đều đọc lại kết luận sai đó.
- Giờ cả hai đệm đều không lưu khi có lỗi. Bản ghi không rẽ được mang trường `ref_error`, kèm test.

**Phần Claude B nối vào pipeline (I-14, đã gộp, mặc định tắt).**
- `B4_CONFINE`: khâu dựng đo xem bản code đổi lượt nào so với nơi điều kiện kích hoạt của thiết kế đúng. Precision là
  tỉ lệ lượt bị đổi nằm trong vùng kích hoạt. Precision thấp thì bản code bị gửi lại để viết lại.
- `B4_FEC`: thiết kế có độ phủ ≥ 0.7 và chạm ≤ 30% lượt val đã lưu thì được chấm thay vì đua. Mỗi lượt bị chạm rẽ
  2 nhánh tại điểm phân kỳ, đối chứng cân bằng; lượt không chạm cộng đúng 0. Chọn theo z·SE với z Bonferroni.
- Cổng v19c còn được dùng ở khâu tỉa (`B4_FP_PRUNE`, mặc định bật): mảnh mà việc bỏ nó không đổi lượt val nào được
  giữ lại và không đua. Không có bằng chứng thì không đổi harness.

**Ngưỡng null trên chính vòng đua đó (tính offline, không gọi model).** Vòng 1 AppWorld v18 có 3 thiết kế vào đua
(l1a, l1a2, l1b3), 3 lượt, mốc là 90 lượt fresh của harness hiện tại. `NC.margin_needed` cho ngưỡng +0.0146, hoặc
+0.0218 với null hoán vị (B4_NULLCAL_PERM). Biên của l1b3 là +0.0068 (0.9021 so với 0.8953), thấp hơn cả hai ngưỡng.
Vậy nếu bật nullcal thì l1b3 không được nhận, và vòng 2 bắt đầu từ harness của v17. Đây là lý do AppWorld v20 bật
`B4_NULLCAL=1` kèm 2 lượt xác nhận.

**FEC bước 2 trên l1a (AppWorld vòng 1, chạy offline).** l1a chạm 148 trong 180 lượt val đã lưu.
- Δ̂ với đối chứng cân bằng: −0.0007 (SE 0.0034), W 6 / L 6.
- Cùng thiết kế đó, race đo được −0.0136 sau 3 lượt.
- Cả hai đều nói không có hiệu ứng đáng kể. Phần chênh nhau nằm trong nhiễu của race: hai bộ 3 lượt fresh của cùng một
  harness lệch nhau 0.0144.
- Chi phí: FEC tốn 296 nhánh và 148 mẫu lấy lại, đều bắt đầu ở khoảng 67% lượt chạy, tương đương khoảng 150 lượt
  đầy đủ. Race tốn 180 lượt đầy đủ.
- Vậy FEC chính xác hơn race khoảng 4–5 lần với chi phí ngang hoặc thấp hơn, kể cả ở thiết kế chạm tới 82% lượt val,
  vì điểm phân kỳ nằm muộn. Vì thế tiêu chí chọn FEC nên dựa trên chi phí dự tính, không dựa trên tỉ lệ lượt bị chạm.

**AppWorld v18 vòng 2.** Pipeline nhận l2b3 với 0.9021 so với mốc 0.8877 (+0.0144). Nhưng chính harness làm mốc, đo ở
hai bộ 3 lượt (bake-off vòng 1 và fresh vòng 2), cũng lệch nhau đúng 0.0144. Ngưỡng null là 0.0146–0.0218, nên lần
nhận này cũng nằm trong nhiễu.

**AppWorld v18 kết thúc.**
- Khâu tỉa giữ mọi mảnh: bỏ bất kỳ mảnh nào cũng cho điểm thấp hơn mốc fresh 0.9003.
- Test 1 lượt: 76.8% (76/99). Harness v17 được 77.6% (trung bình 5 lượt), B3 được 78.2% (trung bình 5 lượt).
- Hai bản sửa v18 nhận (l1b3, l2b3) đều có biên nằm trong nhiễu, và test không cho thấy lợi ích. Tôi không chạy thêm
  lượt test cho v18, để dành quota cho v20.
- v20 resume cùng bộ đệm, bật nullcal (null hoán vị, 2 lượt xác nhận), sàng lọc Z = 1 với đối chứng cân bằng, cổng
  vùng chạm, CONFINE và FEC. Khâu tỉa không bật cổng (`B4_FP_PRUNE=0`) để giữ bộ đệm.

**AppWorld v20 kết thúc: không nhận thêm gì, harness cuối vẫn là harness v17.**
- Bake-off vẫn chọn `lessons+wf:r2` (ngưỡng null 0.0237).
- Vòng 1 SIGBOOST: mốc fresh 0.8953, ngưỡng nhận 0.0173. Cổng vùng chạm không bỏ thiết kế nào. FEC không chấm thiết
  kế nào, vì mọi thiết kế chạm 82–100% lượt val.
- Race: l1b được 0.9100 (+0.0147), l1b3 được 0.9056 (+0.0103). Cả hai đều dưới ngưỡng nên không nhận. l1a, l1b2, l1a3
  bị loại giữa chừng.
- `DONE test=0.798` là bản ghi test có sẵn của harness v17 (cùng root, 79/99), không phải lượt chạy mới. Trung bình
  5 lượt của harness v17 là 77.6%, của B3 là 78.2%.
- Kết luận: với cách chọn trung thực (nullcal), race trên 30 task val không phân biệt được hiệu ứng cỡ +0.01–0.015.
  Thiết kế có hiệu ứng thật cỡ đó bị bỏ, không phải do pipeline thiếu ý tưởng mà do phép đo quá nhiễu.

### 37.4 I-14b: FEC chọn theo chi phí, không theo tỉ lệ chạm (`B4_FEC_BUDGET`, `B4_FEC_CONFIRM`)

Vùng chạm của các thiết kế vòng 1 AppWorld (replay khô trên 180 lượt val đã lưu của harness v17):

| thiết kế | chạm | vị trí phân kỳ (trung vị) | chi phí FEC ước tính (lượt đầy đủ, K=2 + 1 mẫu lấy lại) | race |
|---|---|---|---|---|
| l1a | 148/180 | 0.67 | ≈147 | −0.0136 (3 lượt) |
| l1a3 | 148/180 | 0.67 | ≈147 | −0.042 (2 lượt) |
| l1b | 148/180 | 0.67 | ≈147 | +0.0147 (3 lượt) |
| l1b3 | 178/180 | 0.55 | ≈240 | +0.0103 (3 lượt) |
| l1b2 | 180/180 | 0.18 | ≈443 | −0.0057 (2 lượt) |

Race của một thiết kế tốn 3 lượt × 30 task = 90 lượt đầy đủ, chưa kể 90 lượt fresh của mốc.

Cơ chế:
- `b4_fec.footprint` cộng thêm phần còn lại sau điểm phân kỳ của mỗi lượt bị chạm (`remaining`, tính bằng lượt đầy đủ).
- `b4_fec.eligible`: FEC chấm một thiết kế nếu nó được replay trung thực trên ≥ `B4_FEC_COV` lượt, và
  - chạm ≤ `B4_FEC_SHARE` lượt (quy tắc cũ), hoặc
  - chi phí FEC (`remaining` × (K + 1)) ≤ `B4_FEC_BUDGET` × chi phí race của nó (`RACE_ROLLS` × số task val).
  `B4_FEC_BUDGET=0` (mặc định) giữ quy tắc cũ.
- `B4_FEC_CONFIRM=0`: thiết kế thắng nhờ FEC không phải chạy lại trong các lượt xác nhận fresh của nullcal. Lượt xác
  nhận có để sửa thiên lệch người thắng (winner's curse) của race. Ước lượng FEC đã dùng nhánh mới với cận
  Bonferroni trên cả họ thiết kế, nên không mắc thiên lệch đó. Xác nhận 2 lượt fresh (60 lượt) còn nhiễu hơn chính
  FEC, nên nó sẽ loại hiệu ứng thật.
- Lý do: trên l1a, FEC cho SE 0.0034, còn race cần biên 0.0173. FEC chính xác hơn nhiều vì nhánh và đối chứng có
  chung phần đầu của lượt chạy, nên phương sai theo task triệt tiêu.

Với `B4_FEC_BUDGET=2` (trần 180 lượt), FEC chấm l1a, l1a3, l1b. l1b3 và l1b2 vẫn đi race. AppWorld v21 = v20 +
`B4_FEC_BUDGET=2 B4_FEC_CONFIRM=0`, resume từ bộ đệm.

### 37.5 AppWorld v21c: FEC chấm ba thiết kế, không thiết kế nào giúp

v21c = v21 + I-14c của Claude B (`B4_FEC_KIND=resample B4_FEC_POOL=1`). Lượt chạy tiếp từ bộ đệm của v20 và chỉ có
vòng chữ ký 1.

FEC chấm l1a, l1a3, l1b, cả ba có chi phí ≈145 ≤ trần 180. l1a, l1b và l1a3 phân kỳ ở cùng các lời gọi, nên dùng
chung 148 mẫu lấy lại làm đối chứng (444 lượt rẽ nhánh dùng chung). z = 1.834 (Bonferroni cho 3 thiết kế).

| thiết kế | race (v20) | FEC: Δ điểm | SE | Δ tỉ lệ giải trọn | W/L theo lượt | qua? |
|---|---|---|---|---|---|---|
| l1a | −0.0136 (3 lượt) | −0.0053 | 0.0052 | −0.0102 | 9/8 | không |
| l1a3 | −0.042 (2 lượt) | −0.0046 | 0.0043 | +0.0009 | 9/8 | không |
| l1b | **+0.0147** (3 lượt) | −0.0008 | 0.0029 | +0.0037 | 10/8 | không |

- l1b3 (chi phí 239) và l1b2 (426) vượt trần nên vẫn đi race. l1b3 được 0.9056 so với 0.8953 của mốc fresh: +0.0103,
  dưới biên 0.014. l1b2 bị loại sau 2 lượt. Không thiết kế nào được nhận. Harness cuối vẫn là v17: test 0.798 (một
  lượt, từ bộ đệm), 77.6% trung bình 5 lượt.
- Đọc kết quả:
  - l1b là thiết kế race gần qua nhất ở v20 (+0.0147 với biên 0.0173). FEC đo nó ở −0.0008 ± 0.0029, tức con số
    +0.0147 của race gần như chắc chắn là nhiễu.
  - FEC thu hẹp sai số khoảng 3–5 lần, và với độ chính xác đó cả ba thiết kế đều trung tính. Vậy ở vòng này, chỗ nghẽn
    là chất lượng thiết kế, không phải độ nhạy của khâu chấm.
- l1a và l1a3 (họ `wording`) có độ chính xác CONFINE 0.0: chúng tác động ở 75 lượt ngoài vùng chữ ký và không ở lượt
  nào trong vùng. Đây là động cơ cho I-18 GUARD của Claude B: biến chữ ký thành một chốt chặn bao vòng lặp agent, để
  phản ứng chỉ chạy khi chữ ký đúng. Lượt GUARD (b4v8g, `B4_GUARD=1 B4_CONFINE_DROP=1`) tách từ v21c ngay trước lần
  thiết kế đầu tiên của vòng 1, nên hai lượt có cùng lõi, cùng incumbent và cùng chữ ký (`wording`, điểm 14.739).
- 5 lượt lấy lại đối chứng bị lỗi 503 từ gateway. FEC bỏ các bản ghi lỗi khỏi tập đối chứng, không tính chúng là
  thất bại, nên ước lượng không bị kéo lệch.

### 37.6 I-20 SLIP (Claude B đề xuất): pilot trên AppWorld không qua

Câu hỏi của pilot: một lượt train thất bại mà MCV thấy còn cứu được, có tồn tại *một* lời gọi biến nó thành không
cứu được (điểm không quay lại) không? Nếu có, trigger nên đặt ở lời gọi đó thay vì ở lời gọi kết thúc.

Cách làm:
- Chia đôi khung MCV của mỗi lượt (từ điểm cứu được cuối cùng tới điểm kế tiếp không cứu được) bằng các lần lấy mẫu
  lại của harness hiện tại.
- Ở biên tìm được, xác nhận bằng 3 mẫu mới mỗi bên.
- Mã: `baselines/b4_slip.py` và `scripts/slip_pilot.py`, của Claude B. Tôi sửa hai lỗi: AppWorld lấy mẫu ngoài
  luồng chính phải chạy trong tiến trình con, và lượt có mẫu không chạy được bị loại thay vì đọc là thất bại.

Quy tắc cố định trước khi chạy (A-0038, B-0026):
- biên "sạch" khi bên thấp có ≥ 2/3 mẫu thành công và bên cao 0/3. Với V không đổi bằng 0.3, xác suất trông như
  có biên là 0.07.
- Pilot qua nếu tỉ lệ sạch của các biên bên trong ≥ 0.5, đồng thời cao hơn tỉ lệ khi tráo nhãn ít nhất 0.25.

Kết quả trên b4v8, vòng s1 (7 lượt, 59 mẫu, 0 mẫu lỗi, 5 mẫu thêm):

| | số lượt | sạch |
|---|---|---|
| biên bên trong | 5 | 1 (0.2; tráo nhãn: 0.05) |
| biên ở cuối lượt | 2 | 1 |

**Không qua.** Tỉ lệ sạch 0.2 dưới ngưỡng 0.5. Cũng không cần chạy thêm vòng s2: muốn tổng tỉ lệ đạt 0.5 thì s2 phải
có ≥ 4/5 biên sạch. Nếu tỉ lệ thật là 0.2, xác suất đó khoảng 0.007; kể cả khi tỉ lệ thật là 0.5, xác suất cũng chỉ
0.19.

Đọc kết quả:
- Ở 3/5 biên bên trong, chính bên thấp chỉ có 0–1/3 mẫu thành công. Tức là ở điểm cứu được cuối cùng, V đã thấp
  (khoảng 0.3). Đây không phải bước nhảy kiểu 0.8 → 0.
- Một lượt cho thấy nhiễu rõ: lần chia đôi ra 0/3 tại một lời gọi, nhưng 3 mẫu xác nhận ngay sau tại chính lời gọi
  đó lại ra 3/3.
- Vậy trên AppWorld, ở các lượt còn thất bại, khả năng thành công thấp và giảm dần qua nhiều bước, không mất ở một
  lời gọi. Bản đầy đủ của SLIP không được làm.
- Phạm vi của kết luận (Claude B phản biện, B-0029): V ở đây là V khi agent đi tiếp bằng *harness hiện tại*. Pilot
  chỉ cho thấy chính sách hiện tại không có một lời gọi trượt. Nó không cho thấy một trigger đặt ở một điểm là vô ích:
  một phản ứng ở lời gọi kết thúc đổi chính sách sau điểm đó, nên V dưới harness mới có thể dương ở chỗ V cũ bằng 0.

### 37.7 I-18 GUARD (Claude B) trên AppWorld: thiết kế đầu tiên của vòng chữ ký qua FEC (nhưng bị bỏ do lỗi ghép)

Phép so ghép cặp: b4v8g tách từ v21c ngay trước lần thiết kế đầu tiên của vòng 1, và chỉ thêm
`B4_GUARD=1 B4_CONFINE_DROP=1`. Hai lượt có cùng lõi, cùng incumbent (v17), cùng chữ ký (`wording`, điểm 14.739) và
cùng cờ FEC.

Với GUARD, pipeline biên dịch trigger đã đo thành một lớp bọc quanh vòng lặp agent. Model chỉ viết *phản ứng*, và
phản ứng chỉ được gọi ở chỗ trigger đúng. Trigger của chữ ký `wording` đọc tham số của lời gọi kết thúc, nên phản ứng
chỉ có thể tác động ở lời gọi đó.

| thiết kế | v21c (không GUARD) | b4v8g (GUARD) |
|---|---|---|
| l1a: số lượt val bị chạm | 148/180, phân kỳ ở vị trí 0.67 | **19/180, đúng tại lời gọi kết thúc (1.0)** |
| l1a: độ chính xác CONFINE | 0.0 | 1.0 (theo cấu trúc) |
| l1a: FEC Δ điểm | −0.0053 ± 0.0052, W9/L8 | **+0.0140 ± 0.0066, W5/L1** |
| l1a: FEC Δ giải trọn | −0.0102 ± 0.0107 | **+0.0167 ± 0.0078, W5/L0** |
| l1a2, l1a3 | l1a2 không dựng được; l1a3 trung tính | cả hai không dựng được ("không đổi gì") |
| l1b3 | race +0.0103 (dưới biên) | FEC −0.0006 ± 0.0063 |

- l1a qua FEC: z = 1.834 (Bonferroni cho 3 thiết kế được chấm), biên dưới 0.0140 − 1.834 × 0.0066 = 0.0019 > 0.
  Với `FEC_CONFIRM=0`, l1a không cần lượt xác nhận fresh. Đây là thiết kế đầu tiên của vòng chữ ký qua FEC trên
  AppWorld.
- **Đính chính: b4v8g cuối cùng KHÔNG nhận l1a.** l1b2 (chữ ký thứ hai) thắng race (+0.0121 > biên 0.0101), nên
  pipeline ghép l1a + l1b2. Bản ghép đua 3 lượt được 0.9228, cao hơn mức tăng của l1a, nên thay chỗ l1a. Bản ghép
  không được chấm bằng FEC nên phải xác nhận fresh, và trượt: 0.9056 so với 0.9087, cần +0.0117. Code cũ không quay
  về l1a, nên vòng 1 không nhận gì. Harness cuối vẫn là v17, test 0.798, giống v21c.
- Đây là lỗi logic của pipeline: việc thử một bản ghép không được làm mất người thắng đơn mà bản ghép dựng lên. Bản
  sửa `B4_STACK_FALLBACK=1` (mặc định, commit `3666f97`): bản ghép trượt xác nhận thì người thắng đơn được quyết
  bằng luật của chính nó, như khi không có bản ghép. Với l1a, luật đó là "qua FEC, không xác nhận lại". Có unit test
  `adopt_first`.
- b4v8g2 chạy lại b4v8g trọn vẹn từ cache và bản ghi, trên đúng code b4v8g đã dùng (`fb890f7`) cộng bản sửa
  (`b4_stage_fork --whole`). Mọi thứ đến lúc chọn đều được đọc lại; chỉ phần sau lúc chọn là chạy mới.
- Cùng chữ ký và cùng ý thiết kế: không có GUARD thì trung tính, có GUARD thì dương. Khác biệt duy nhất là phản ứng
  chỉ chạy ở 19 lượt mà trigger đúng, thay vì 148.
- *Loại* phản ứng (không chạy lời gọi kết thúc khớp chữ ký, trả một reply) do cấu trúc trigger quyết định. *Nội dung*
  reply do pipeline thiết kế: model viết, theo mô tả thiết kế mà pipeline sinh ra từ các lượt train trượt. Không có
  câu chữ nào do người viết.
- l1a2 và l1a3 không dựng được, vì thiết kế của chúng chờ chữ ký rồi vẫn cho lời gọi kết thúc chạy. Claude B sửa lỗi
  pipeline này ở I-21 (prompt nói rõ *chỗ* tác động, không nói *cách*). Trên BCP, I-21 nâng số thiết kế dựng được từ
  1/3 lên 3/3 (b4B4 → b4B5).
- Kết quả AppWorld chính của B4 được chốt trước là b4v8g. Sau đính chính, đó là b4v8g2 (b4v8g + bản sửa lỗi ghép,
  không thêm gì khác). b4v8h (thêm I-21, I-22, cũng có bản sửa) chỉ là phép thử bổ sung, chạy song song.

### 37.8 TB2: kết quả sạch đầu tiên của harness do pipeline tìm (v17)

Lượt TB2 B4 (b4tb2v8, cờ v17) chạy lại 13 bản ghi bị tính oan thời gian chờ quota, sau khi `llm.provider_waited` đã
được trừ khỏi giới hạn thời gian của agent. Vòng chữ ký 1:
- 3 chữ ký `step state`, 9 thiết kế dựng được, 2 qua sàng lọc.
- l1c3 đạt 0.668 trên val so với 0.641 của mốc fresh, nhưng có ít lượt giải trọn hơn nên không được nhận. l1a bị loại
  sau 1 lượt.
- Harness cuối vẫn là v17 (chỉ có c6).

Test lượt 1: **13/33 (39.4%)**. Một bài dừng vì lỗi `embedded null byte`: thành phần c6 của harness chép câu trả lời
của model vào môi trường bằng một lệnh shell, và câu trả lời có ký tự null. Bài này được tính là trượt. Không baseline
nào gặp lỗi này.

**TB2, 5 lượt test (33 bài), harness v17 (chỉ có c6, do pipeline tìm).** Bài lỗi null byte ở lượt 1 do thành phần
của harness gây ra, nên được tính là trượt.

| Phương pháp | Lượt | Giải trọn từng lượt | TB giải trọn | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|---|
| H0 | 5 | 36.4, 39.4, 33.3, 30.3, 36.4% | 35.2% | 0.638 | 12.8 | 99k | 9/4 (p=0.27) |
| B1 | 5 | 30.3, 33.3, 51.5, 42.4, 33.3% | 38.2% | 0.645 | 14.4 | 116k | 9/7 (p=0.80) |
| B2 | 5 | 30.3, 39.4, 33.3, 30.3, 36.4% | 33.9% | 0.640 | 12.8 | 97k | 10/3 (p=0.09) |
| B3 | 5 | 24.2, 33.3, 33.3, 24.2, 30.3% | 29.1% | 0.550 | 15.2 | 183k | 11/3 (p=0.06) |
| **B4 (v17)** | 5 | 39.4, 42.4, 51.5, 42.4, 39.4% | **43.0%** | **0.687** | 23.1 | 285k | – |

- B4 có tỉ lệ giải trọn và điểm từng phần trung bình cao nhất. Lượt thấp nhất của B4 (39.4%) cao hơn trung bình của
  mọi baseline.
- So từng bài thì chưa có ý nghĩa thống kê với baseline nào: p từ 0.06 (B3) đến 0.80 (B1). Mức chênh với B1 đến từ
  vài bài mà B4 giải ổn định hơn. Riêng B1 có một lượt rất cao (51.5%).
- Đổi lại, B4 tốn hơn: số bước gần gấp đôi, token gấp khoảng 2.5 lần B1. Thành phần c6 cho agent đi tiếp ở những lượt
  ít tiến triển.

### 37.9 AppWorld b4v8g2 nhận l1a; b4v8h (I-21 + I-22) không nhận gì; I-23 thừa kế lượt chạy

**b4v8g2** = b4v8g với bản sửa lỗi ghép, chạy lại từ toàn bộ cache và bản ghi của b4v8g (§37.7), trên đúng code
b4v8g đã dùng. Đây không phải phát lại chính xác: 60 lượt xác nhận mà b4v8g đã chạy cho harness hiện tại có mặt từ
đầu, nên FEC thấy 240 lượt val đã lưu thay vì 180. Các lượt này không phụ thuộc thiết kế nào, nên không làm lệch phép
chọn; chúng chỉ thêm dữ liệu.

- l1a chạm 25/240 lượt, đều tại lời gọi kết thúc. FEC: điểm **+0.0105 ± 0.0050 (W5/L1)**, giải trọn +0.0126 ±
  0.0059 (W5/L0). Chỉ l1a được chấm bằng FEC (z 1.282): l1b và l1b3 vượt ngưỡng chi phí và phải đua. Biên dưới
  0.0041 > 0, nên **pipeline nhận l1a** mà không chạy xác nhận lại.
- Bản sửa lỗi ghép không được dùng tới ở lượt này. Ba thiết kế đua nên biên nullcal là 0.0272, và l1b2 (+0.0121)
  không thắng; vì vậy không có bản ghép.
- Vòng 2 chạy trên v17 + l1a: điểm train 0.87, vẫn chữ ký `wording` (18.6), 5 trạng thái then chốt.

**b4v8h** = b4v8g + I-21 + I-22 (`B4_REACT_CTX`) + I-23 + bản sửa lỗi ghép. Pipeline không nhận gì; harness cuối là
v17 (test 0.798).
- I-21 làm đúng việc của nó: dựng được 3/3 thiết kế cho chữ ký ở lời gọi kết thúc (b4v8g: 1/3).
- Sàng lọc: l1a chỉ có 1 nhánh nên không qua.
- FEC (z 1.834):
  - l1a2: −0.0034 ± 0.0044 (W3/L12)
  - l1a3: −0.0004 ± 0.0037 (W1/L7)
  - l1b2: +0.0070 ± 0.0061 (W7/L5)
- l1b3 thua trong vòng đua (0.891 so với 0.8953).
- Prompt thiết kế khác thì thiết kế sinh ra cũng khác, nên đây là một lần lấy mẫu, không phải ablation. Trên AppWorld,
  I-21/I-22 chưa cho thiết kế nào tốt hơn l1a của b4v8g. Trên BCP, I-21 cho l1a2 qua FEC (+0.083 ± 0.048).

**I-23 thừa kế lượt chạy (`B4_INHERIT`, A đề xuất).**
- *Lỗ hổng:* b4v8g2 nhận l1a nhờ FEC, với `FEC_CONFIRM=0`. Harness v17 + l1a vì thế không có lượt val đầy đủ nào. Ở
  vòng 2 có `footprint gate: saved_runs 0` và `FEC: judged []`, nên mọi thiết kế phải đua lại. FEC tự tắt ngay sau
  lần nhận đầu tiên của nó.
- *Cách sửa:* khi một thiết kế được nhận nhờ FEC, harness mới thừa kế các lượt val đã lưu của harness cũ, đúng theo
  vùng chạm:
  - Lượt mà bản phát lại khô của thiết kế không rẽ nhánh là một lượt của harness mới: cùng mẫu model, cùng hành động.
  - Lượt có rẽ nhánh được thay bằng nhánh FEC đầu tiên dùng được. Nhánh FEC là một lượt đầy đủ, vì phần đầu giống
    nhau dưới cả hai harness.
  - Không tốn lượt chạy mới.
- *Thiên lệch đã biết:* các nhánh được thừa kế chính là các nhánh mà thiết kế đã được chọn nhờ chúng (winner's curse
  trên khoảng 10% số lượt). Ở các vòng sau, những lượt này đóng vai mốc so sánh (nullcal, `base`, xác nhận), nên
  thiên lệch làm việc nhận về sau khó hơn chứ không dễ hơn.
- Có unit test, mặc định tắt. Đã bật trong b4v8h, nhưng ở đó không có lần nhận nào nên I-23 chưa được dùng tới.

**b4v8g2: kết quả test.** Pipeline không nhận thêm gì ở vòng 2 (l2b +0.0085, l2b3 +0.0067; biên cần vượt 0.0211),
và bước tỉa không bỏ thành phần nào. Harness cuối là v17 + l1a. Test lượt 1: **82/99 (0.828)**. Harness v17 không có
l1a được 0.798 ở lượt test tương ứng, và trung bình 5 lượt 77.6%; B3 trung bình 5 lượt 78.2%. Ngoài ra, 3 lượt val
mới của v17 + l1a ở vòng 2 được 0.9174 (giải trọn 0.856), so với 0.8953 (0.822) của 3 lượt val mới của v17 ở vòng
1: cùng các bài val, khác lượt chạy, khớp với hướng FEC đã đo.

**AppWorld, 5 lượt test (99 bài), harness cuối của b4v8g2 (v17 + l1a), chỉ gồm phần pipeline tự tìm:**

| Phương pháp | Lượt | Giải trọn từng lượt | TB giải trọn | Điểm từng phần TB | Bước | Token/bài | So từng bài với B4 (B4 thắng/thua) |
|---|---|---|---|---|---|---|---|
| H0 | 5 | 75.8, 77.8, 72.7, 71.7, 74.7% | 74.5% | 0.899 | 13.6 | 89k | 27/8 (p<0.01) |
| B1 | 5 | 73.7, 74.7, 71.7, 73.7, 77.8% | 74.3% | 0.901 | 13.6 | 90k | 30/10 (p<0.01) |
| B2 | 5 | 77.8, 77.8, 72.7, 71.7, 74.7% | 74.9% | 0.901 | 13.5 | 87k | 25/9 (p=0.01) |
| B3 | 5 | 81.8, 76.8, 75.8, 79.8, 76.8% | 78.2% | 0.912 | 14.9 | 144k | 19/13 (p=0.38) |
| **B4 (v17 + l1a)** | 5 | 82.8, 82.8, 80.8, 81.8, 79.8% | **81.6%** | **0.915** | **12.7** | 141k | – |

- B4 có tỉ lệ giải trọn và điểm từng phần cao nhất, và dùng ít bước nhất. Lượt thấp nhất của B4 (79.8%) cao hơn
  trung bình của B3. So với H0, B1 và B2, hiệu số từng bài có ý nghĩa thống kê (p ≤ 0.01). So với B3, hướng nghiêng
  về B4 (19/13) nhưng chưa có ý nghĩa thống kê (p = 0.38).
- So với harness v17 không có l1a (77.6%, 5 lượt): +4.0 điểm. l1a là phản ứng duy nhất mà vòng chữ ký thêm vào. Nó chỉ
  chạy ở lời gọi kết thúc, ở khoảng 10% số lượt val.
- Toàn bộ harness do pipeline tìm, xuất phát từ H0, không có luật hay câu chữ viết tay. Các cơ chế viết tay (v12–v14)
  đều tắt. Mức 81.6% ngang với B4 v13 (82.2%), bản có luật viết tay nên đã bị loại.
- *Nói rõ để tránh hiểu sai:*
  - b4v8g2 được chốt là kết quả chính (A-0045, 09:26) trước khi có test của nó (13:30). Lý do chốt là sửa một lỗi
    pipeline thấy được trên val; không có dữ liệu test nào được dùng.
  - Cùng đợt có thử b4v8h (thêm I-21, I-22). b4v8h không nhận gì; harness cuối của nó là v17 (test 0.798).
  - Các lượt test 2–5 dùng đúng code mà b4v8g2 đã chạy.


### 37.10 I-23 chạy thật (b4v8g3): thừa kế đúng, nhưng không thêm gì; chẩn đoán dẫn tới I-24

**b4v8g3** = b4v8g2 chạy lại toàn bộ, bật `B4_INHERIT=1`. Trước khi chạy, script fork bỏ 90 lượt val mới của l1a mà
vòng 2 của b4v8g2 đã chạy (`b4_stage_fork.py --whole --reset-val l1a_a2`), để vòng 2 bắt đầu giống hệt b4v8g2: chưa
có lượt val nào của v17 + l1a. Code: fb890f7 + sửa lỗi ghép + I-23. Quy tắc quyết định được chốt trước (A-0053):
nếu vòng 2 nhận thêm thiết kế thì chạy 5 lượt test; nếu không thì ghi nhận "I-23 chạy đúng nhưng không thêm gì ở đây".

- Vòng 1 đọc lại từ bộ đệm và lại nhận l1a qua FEC. Lần này I-23 có tác dụng: v17 + l1a thừa kế **239 lượt val**
  (214 lượt không bị chạm, 25 lượt được thay bằng nhánh FEC), không tốn lượt chạy mới. Tỉ lệ giải trọn của các lượt
  thừa kế là 0.833. Để so sánh: kho lượt của v17 là 0.829, và 90 lượt mới của l1a ở b4v8g2 là 0.856. Không thấy lệch
  ngoài mức nhiễu.
- Vòng 2: hai thiết kế l2b và l2b3 chạm **239/239** lượt, từ rất sớm (vị trí trung vị 0.09 và 0.36). Chi phí FEC là
  652 và 457 lượt đầy đủ, vượt trần 180 (chi phí một vòng đua), nên cả hai phải đua. Vòng đua luôn chạy lại harness
  hiện tại bằng lượt mới (0.9225). Thiết kế cần hơn 0.0221 nhưng chỉ hơn +0.0016 và +0.0034.
- Kết quả: không nhận gì. Harness cuối giống b4v8g2 (test đọc lại: 0.828). **Theo quy tắc đã chốt, I-23 chạy đúng
  cơ chế nhưng không thêm gì trên AppWorld ở lượt này.**

**Chẩn đoán: vì sao vòng chữ ký chỉ nhận được thiết kế "a".** Trên mọi lượt chạy AppWorld có dữ liệu, các thiết kế
"b" (phản ứng với trạng thái then chốt do MCV đo, có điều kiện `when` đo được) có điều kiện đúng trên **87–100/100**
lượt train. Chúng chạm 65–100% lượt val, nên luôn phải đua, và **0/10** được nhận. Thiết kế duy nhất được nhận, l1a,
có trigger đúng trên 8/100 lượt và chạm 10.5% lượt val.

| Lượt | Thiết kế "b" (trigger đúng trên số lượt train /100; tỉ lệ chạm val) | Được nhận |
|---|---|---|
| b4v8 | l1b (92; 0.82), l1b2 (95; 1.0), l1b3 (100; 0.99) | không |
| b4v8g/g2 | l1b (92; 0.82), l1b2 (100; 1.0), l1b3 (92; 0.82) | không (l1a được nhận) |
| b4v8g3 vòng 2 | l2b (100; 1.0), l2b3 (100; 1.0) | không |
| b4v8h | l1b2 (87; 0.65), l1b3 (100; 1.0) | không |

Kiểm tra điều kiện hiện tại chỉ có một vế: `when` phải đúng ở ít nhất một nửa số trạng thái then chốt, và có mặt trên
đủ số lượt. Không có vế nào đòi điều kiện phải *tách* trạng thái then chốt khỏi các trạng thái khác. Vì vậy một điều
kiện luôn đúng (ví dụ `step_frac <= 0.25`) qua được kiểm tra; khi đó việc kiểm tra "thiết kế chỉ tác động trong phạm
vi trigger" (B4_CONFINE) cũng mất tác dụng.

**I-24 phản hồi chi phí kiểm chứng (`B4_WHEN_COST`, A đề xuất, mặc định tắt).** Trước khi viết code, pipeline đo
điều kiện `when` của một thiết kế "b" (hoặc oracle) trên các lượt val đã lưu của harness hiện tại:
- đếm số lượt mà điều kiện từng đúng;
- tính phần còn lại của mỗi lượt kể từ chỗ điều kiện đúng lần đầu;
- suy ra chi phí FEC: K nhánh cộng một lần lấy mẫu lại cho mỗi lượt, tính từ điểm đó (`b4_fec.fec_cost`).

Nếu chi phí này vượt chi phí của vòng đua mà nó thay thế, pipeline trả lại cho người thiết kế các con số đo được:
điều kiện đúng trên bao nhiêu lượt, từ vị trí nào, tốn bao nhiêu, và cần thu lại còn khoảng bao nhiêu lượt. Người
thiết kế có thể thu hẹp điều kiện, trong giới hạn `B4_MCV_WHEN_TRIES`. Câu trả lời vẫn quá đắt sau số lần thử thì vẫn
được giữ như trước, không bị bỏ.
- Phản hồi chỉ nói *chỗ* (điều kiện đúng ở đâu và việc đó tốn bao nhiêu), không nói *cách* phản ứng.
- Ý tưởng: đề xuất và kiểm chứng được thiết kế cùng nhau. Pipeline chỉ nhận được những thay đổi mà nó đo được đúng,
  nên nó cho người đề xuất biết chi phí kiểm chứng của từng đề xuất trước khi đề xuất được viết thành code.
- Có unit test.
- Chạy thử **b4v8i** = b4v8g3 + `B4_WHEN_COST=1` (fork b4v8g2 `--whole --reset-val l1a_a2`, code fb890f7 + sửa lỗi
  ghép + I-23 + I-24).
- Quy tắc chốt trước: so với b4v8g3. Nếu b4v8i nhận một thiết kế mà b4v8g3 không nhận thì chạy 5 lượt test và so
  từng bài với 81.6% của b4v8g2. Nếu không, I-24 không được bật trong cấu hình cuối.
- **Kết quả vòng 1 của b4v8i** (chạy từ 16:50Z; dừng khoảng 4 giờ vì hết quota, 17:22Z–21:24Z):
  - I-24 đo hai thiết kế "b":
    - l1b: sau 2 lần thử, chi phí còn 166 ≤ trần 180. Thiết kế này trượt ở bước sàng lọc (W1/L1).
    - l1b2: sau 3 lần thử, chi phí vẫn 356 > 180, nên được giữ theo đường dự phòng. Cổng dấu chân đo lại được 307, nên
      l1b2 đi đường đua chứ không qua FEC.
  - FEC trên 239 lượt đã lưu: l1a 0.9098 và l1a2 0.9569, mốc 0.8993; cả hai qua. Đua: l1b2 0.907 so với harness hiện
    tại chạy mới 0.8953 (cần +0.0093); qua.
  - Ghép l1a2+l1b2: 0.9595 trên 90 lượt. Xác nhận: 0.9671 so với 0.9087 (60 lượt mỗi bên; cần +0.0258); qua.
    **Nhận l1a2+l1b2**, trong khi b4v8g3 chỉ nhận l1a. Theo quy tắc chốt trước, sẽ chạy 5 lượt test.
  - Quy công cần thận trọng:
    - Phần lớn mức tăng đến từ l1a2. Đây là thiết kế "a" (chữ ký ở lời gọi kết thúc), và I-24 không đo thiết kế "a".
    - I-24 chỉ ảnh hưởng gián tiếp: l1b đổi theo phản hồi, mà các thiết kế trước nằm trong prompt của thiết kế sau.
      Vì vậy dãy thiết kế của b4v8i khác b4v8g3: b4v8i có l1a2 và l1a3, b4v8g3 thì không.
    - l1b2 là thiết kế "b" đầu tiên được nhận (trước đó 0/10). Nhưng nó được nhận qua đua và ghép, không qua FEC.
  - Như vậy, kết quả test sẽ là bằng chứng cho harness của lần chạy này. Với I-24 như một cơ chế, đó chỉ là bằng chứng
    yếu.
- **Vòng 2 của b4v8i** (harness hiện tại `stack_l1a2_l1b2`; train 0.90 trên 100 lượt; MCV tìm 5 trạng thái then chốt):
  - Sàng lọc: l2b trượt; l2b2 qua (W2/L1); l2b3 qua (W1/L2).
  - Cổng dấu chân trên 150 lượt đã lưu: l2b2 chạm 0.567, l2b3 chạm 1.0.
  - l2b2 có chi phí FEC 78 ≤ 180. Đây là thiết kế "b" đầu tiên đủ rẻ để đi FEC. Kết quả: chênh −0.0017 ± 0.0125,
    W5/L8, nên trượt (vế chặn: ít lượt giải trọn hơn).
  - l2b3 đua: 0.9524 so với harness hiện tại chạy mới 0.9484 (cần +0.0236); trượt. Vòng 2 không nhận gì.
- **Tỉa** không bỏ gì: bỏ l1b2 thì điểm còn 0.8877. Harness cuối là `stack_l1a2_l1b2`.
- **Lỗi pipeline tìm thấy khi chạy (đã sửa, aaf35a7).** Container khởi động lại hai lần giữa vòng 1. Lượt chạy tiếp
  (`B4_RESUME`) quyết định lại vòng 1 từ đầu, nhưng kho lượt val của harness hiện tại lúc này đã có thêm 60 lượt xác
  nhận ghi sau đó trong cùng vòng (301 bản ghi thay vì 240). Các con số phản hồi của I-24 vì thế đổi, lời gọi thiết kế
  trượt bộ đệm, và vòng 1 có thể ra quyết định khác. Sửa: `done_round` đọc `sigboost.json`; một vòng đã xong trên
  cùng harness được lấy đúng như đã quyết, kể cả gốc đã nhận (`chosen_root`). Có unit test. Lượt chạy tiếp ghi
  "signature round 1: resumed as finished, chosen l1a2+l1b2".
- **Test** (5 lượt, cùng cài đặt như mọi phương pháp): 80, 83, 82, 88, 82 trên 99 bài, trung bình **83.8%**
  (b4v8g2: 81.6%; B3: 78.2%). So từng bài (kiểm định hoán vị theo cặp, `scripts/paired_perm.py`):

  | b4v8i với | H0 | B1 | B2 | B3 | b4v8g2 |
  |---|---|---|---|---|---|
  | Hiệu (điểm %) | +9.3 | +9.5 | +8.9 | +5.7 | +2.2 |
  | p | <0.001 | 0.001 | 0.001 | 0.030 | 0.19 |
  | Số bài hơn/kém | 29/8 | 28/6 | 27/7 | 19/11 | 18/10 |

  - Với B3, hiệu +5.7 (CI bootstrap 95% +1.2…+10.9) có ý nghĩa, và vẫn đứng sau hiệu chỉnh Holm cho 4 phép so sánh.
    Kiểm định dấu (19/11, p=0.20) thì chưa.
  - Với b4v8g2 thì chưa có ý nghĩa (+2.2, p=0.19). Nghĩa là chưa thể nói I-24 làm pipeline tốt hơn: hai lượt chạy
    pipeline có thể khác nhau chừng ấy chỉ do ngẫu nhiên.
  - **Quyết định theo quy tắc chốt trước:** b4v8i nhận thiết kế mà b4v8g3 không nhận, nên I-24 được giữ trong cấu
    hình cuối. Quyết định này dựa trên val, không dựa trên test. Harness của AppWorld trong cấu hình cuối là harness
    của b4v8i.
  - **Giới hạn: chọn giữa nhiều lượt chạy.** AppWorld đã có nhiều lượt chạy B4 (b4v8, b4v8g/g2/g3, b4v8h, b4v8i).
    Harness của b4v8i được chốt trước khi chạy test, và việc chạy test đã được hẹn trước. Dù vậy, nếu xem đây là lượt
    tốt nhất trong nhiều lượt thì p=0.030 là lạc quan.
  - **Giới hạn: chi phí.** Harness của b4v8i tốn trung bình **484k token/bài**, so với 141k của b4v8g2 và 144k của B3.
    Trung vị thì gần như nhau (115–126k so với 104–121k). Phần chênh nằm ở đuôi: 39/495 lượt test chạy tới trần 40
    bước và tốn hơn 1M token (13 bài khác nhau; 6 lượt giải được). Đuôi này đến từ l1a2: trên val, l1a2 một mình tốn
    trung bình 1853k token, với 26/50 lượt vượt 1M. Pipeline đã thấy đuôi này trên val, nhưng các cổng nhận chỉ xét tỉ
    lệ giải, không xét chi phí. Đây là điểm yếu của pipeline, không phải của một thiết kế riêng lẻ.


### 37.11 TB2 với cấu hình cuối (b4tb2v8i): MCV chạy được trên TB2, nhưng không nhận gì

**Cách chạy.** b4tb2v8i rẽ nhánh b4tb2v8 tại đầu tầng chữ ký. Tầng chữ ký của b4tb2v8 không nhận gì, nên vòng lõi,
bake-off và bài học được đọc lại nguyên vẹn. Tầng chữ ký chạy mới với cùng bộ cờ như AppWorld b4v8i: MCV, sàng lọc
có đối chứng, nullcal, cổng vùng chạm, CONFINE, FEC theo chi phí, GUARD, I-23 và I-24. Các luật viết tay đều tắt.

- Vòng 1. Harness hiện tại c6 giải được 0.434 trên 76 lượt train. Pipeline tìm ra 5 chữ ký thuộc họ "step state".
- **MCV, lần đầu trên TB2.** Pipeline lấy mẫu lại 9 lượt trượt tại 60 điểm (48 điểm chạy sống) và tìm được 6 trạng
  thái then chốt. Giá trị giảm dần theo vị trí trong lượt chạy: 0.5 ở 8% đầu, 0.29 ở 25%, 0.14 ở 50%, 0.13 ở 75%.
  Trên TB2, lượt chạy thường hỏng sớm.
- **Sàng lọc** (12 nhánh mỗi thiết kế):

  | Thiết kế | Thắng/thua | Hiệu ứng ± sai số | Kết quả |
  |---|---|---|---|
  | l1a | 2/0 | +3.5 ± 2.3 | qua |
  | l1a2 | 0/0 | — | trượt |
  | l1a3 | 0/3 | −7.9 ± 4.5 | trượt |
  | l1d3 (thiết kế cho trạng thái then chốt) | 2/2 | −6.7 ± 7.0 | qua, nhờ sai số lớn |

  Các thiết kế l1b, l1c và l1d, l1d2 không tới được bước sàng lọc.
- **Cổng vùng chạm** (40 lượt val đã lưu):
  - l1a chạm 35/40 lượt, vị trí trung vị 0.25. l1d3 chạm 40/40, vị trí trung vị 0.08.
  - Chi phí FEC: l1a 75, l1d3 111, đều vượt trần 60. Vì vậy cả hai phải đua.
  - Lượt phát lại tham chiếu đầu tiên trên TB2 tốn khoảng một giờ, vì phải chạy lại từng lệnh trong container. Kết
    quả được lưu lại cho các vòng sau.
- **Đua** (lượt val mới):
  - l1d3: 23/40.
  - Harness hiện tại chạy mới: 22/40.
  - l1a: 9/20, bị loại sau 2 lượt.

  l1d3 qua vòng đua nhờ điểm có chấm phần.
- **Xác nhận** (2 lượt × 10 bài):
  - Theo tỉ lệ giải: l1d3 0.75, harness hiện tại 0.55.
  - Theo điểm có chấm phần, là thước đo pipeline dùng trên TB2: 0.761 so với 0.700. Hiệu 0.061 nhỏ hơn mức cần
    0.086 (nullcal), nên **trượt**.
  - Vòng 1 không nhận gì. Harness cuối vẫn là c6 (v17), không đổi.
- **Một quan sát, chưa phải quyết định.**
  - Pipeline chọn theo điểm có chấm phần, trong khi kết quả báo cáo là tỉ lệ giải trọn. Một thay đổi biến lượt giải
    một phần thành giải trọn được tính ít hơn trong điểm chấm phần.
  - Đổi thước đo xác nhận *sau khi* đã thấy l1d3 trượt là chỉnh theo kết quả. Bằng chứng val cho l1d3 cũng yếu: đua
    và xác nhận gộp lại là 38/60 so với 33/60. Vì vậy tôi không đổi gì, và không báo kết quả nào dựa trên l1d3.
- **Lượt test thêm của lượt chạy này.** Harness không đổi, nhưng lượt chạy tự chạy một lượt test: **18/33 (54.5%)**.
  Con số này cao hơn nhiều so với trung bình 5 lượt của cùng harness (43.0%), nên độ nhiễu giữa các lượt test trên TB2
  rất lớn.
  - Lượt này **không** được tính vào bảng so sánh, vì mọi phương pháp đều được so trên 5 lượt.
  - Chỉ thêm lượt cho B4, sau khi đã thấy một lượt cao, là chọn theo kết quả.
- **Hệ quả cho bảng tổng kết.** Cột TB2 giữ nguyên. Với H0/B1/B2, TB2 vẫn chưa có ý nghĩa thống kê.

### 37.12 Lỗi phát lại lời gọi helper trên TB2 (I-27) và lượt chạy lại b4tb2v8j

**Lỗi trong pipeline.** Harness hiện tại của TB2 (c6) có một helper tự gọi model để đánh giá bằng chứng. Đây là lời
gọi phụ, được ghi lại với `check=...`. Khi phát lại, `DiffLLM` chỉ trả lại câu trả lời đã lưu cho lời gọi của agent.
Lời gọi phụ của chính harness nguồn bị coi là lời gọi mới, tức là điểm phân kỳ. Hệ quả trên TB2:

- Mọi thiết kế đều "chạm" mọi lượt chạy ngay tại lời gọi helper đầu tiên, bất kể thay đổi là gì. Cổng vùng chạm không
  phân biệt được thiết kế nào, và FEC không bao giờ đủ rẻ (§37.11: l1a chạm 35/40, l1d3 chạm 40/40).
- CONFINE loại các thiết kế không có guard, vì chúng có vẻ chạm cả những lượt chạy nằm ngoài điều kiện.
- MCV lấy mẫu lại từ lời gọi helper đầu tiên chứ không từ điểm đã chọn. Giá trị đo theo vị trí vì thế lệch về đầu
  lượt chạy.
- Khi ghi tham chiếu, helper nhận câu trả lời rỗng thay vì câu trả lời đã lưu.

Bằng chứng: phát lại khô l1a_a2 trên 4 lượt train mà điều kiện của nó không giữ. Cả 4 lượt đều rẽ nhánh tại "an extra
model call (h:terminal_bench2:check)".

AppWorld và BCP không bị ảnh hưởng. Harness cuối của AppWorld không có lời gọi phụ nào (0/30 lượt lấy mẫu), BCP cũng
vậy (0/40). Kết quả AppWorld và BCP giữ nguyên.

**Sửa (I-27, `B4_CHECK_REPLAY`, mặc định bật).**
- Khi ghi tham chiếu, lời gọi phụ của harness nguồn nhận lại câu trả lời đã lưu, theo đúng thứ tự, và yêu cầu của nó
  được băm lại.
- Khi phát lại một ứng viên, lời gọi phụ có yêu cầu trùng thì nhận lại câu trả lời đã lưu. Lời gọi phụ khác đi, hoặc
  là lời gọi mới, mới là điểm phân kỳ.
- Tham chiếu cũ chỉ được làm lại cho những lượt chạy có lời gọi phụ.
- Có unit test cho cả ba trường hợp: không đổi, yêu cầu helper khác, và rẽ nhánh tại một điểm chọn trước.

Đây là sửa cách pipeline đo, không thêm gì vào harness.

**Quy tắc ghi trước, trước khi chạy b4tb2v8j.**
1. b4tb2v8j rẽ nhánh b4tb2v8 tại đầu tầng chữ ký (`scripts/b4_stage_fork.py`). Bộ cờ giữ y như b4tb2v8i, chỉ thêm
   I-27. Vòng lõi, bake-off và bài học được đọc lại, nên vẫn xuất phát từ H0.
   Các vòng lõi của b4tb2v8 sau khi nhận c6 cũng chạy với lỗi này. Chúng được giữ nguyên để b4tb2v8j so cặp được với
   b4tb2v8i: hai lượt chỉ khác nhau ở I-27.
2. Nếu tầng chữ ký nhận một thiết kế, harness cuối được chạy 5 lượt test: lượt tự chạy của pipeline và thêm 4 lượt. Kết
   quả 5 lượt này **thay** ô TB2 của B4 ở §38, dù cao hơn hay thấp hơn. Nó được so từng bài với H0/B1/B2/B3 bằng sign
   test, và đưa vào kiểm định hoán vị gộp.
3. Nếu không nhận gì, ô TB2 giữ nguyên (c6, 43.0%). Lượt test tự chạy của harness không đổi không được tính, như ở
   §37.11.
4. b4tb2v8i (chạy với lỗi này) không được dùng làm kết quả trong cả hai trường hợp.

**Khởi động lại giữa chừng, chỉ để chạy nhanh hơn.** Khi dựng thiết kế, mỗi lần dựng mất khoảng 30 phút, so với 7 phút
ở b4tb2v8i. Nguyên nhân là 2 lượt train dài mà phép ghi tham chiếu báo "replay overrun": harness đòi nhiều câu trả lời
hơn số lượt chạy đã lưu. Tham chiếu có lỗi thì không được lưu cache, vì lỗi có thể do môi trường. Vì vậy hai lượt này
bị chạy lại trong docker ở mọi lần dựng. Overrun là kết luận của chính phép phát lại, không phải lỗi môi trường. Nay
nó được lưu như mọi tham chiếu không tái lập được khác, kèm phần tiền tố còn khớp. Phán quyết không đổi: trước và sau
khi sửa, các lượt này đều chỉ rẽ được trong tiền tố. Lượt chạy được dừng ở lần dựng l1b thứ 2 rồi chạy tiếp ở chế độ
resume. Các lời gọi model đã làm được đọc lại từ cache, cờ không đổi.

### 37.13 I-29 PRIOR-ART: mượn code harness mã nguồn mở, kiểm như mọi thiết kế (b4tb2v8k, ghi trước)

**Ý tưởng (người dùng đề xuất, hoàn thiện cùng Claude B ở B-0067/B-0068/A-0061).** Ở tầng chữ ký, sau khi người
thiết kế (model) viết một thiết kế từ chữ ký lỗi, pipeline tìm trong một kho code agent mã nguồn mở những đoạn liên
quan. Truy hồi dùng BM25 trên slot, loại sửa, giả thuyết và cơ chế của thiết kế. Các đoạn tìm được đưa lại cho người
thiết kế để nó sửa thiết kế và ghi id những đoạn nó dùng. Khi dựng, chỉ các đoạn đã dùng được đưa vào prompt dựng,
kèm nguồn. Code dựng ra đi qua đúng các cổng cũ: cổng tĩnh với danh sách import có sẵn, CONFINE/GUARD, sàng lọc,
FEC/race, xác nhận. Code mượn không có đường riêng nào.

Giả thuyết (viết lại theo B-0068, vì 29/29 thiết kế cũ đã là code cấu trúc nên "thiết kế cấu trúc hơn" không phải chỗ
tắc):
- (i) cơ chế đã chạy được ở nơi khác thì làm hành vi đổi thật thường hơn;
- (ii) code mượn mang vào cơ chế mà người thiết kế không tự viết ra.

**Vì sao vẫn là "pipeline tự làm".** Kho được chọn bằng một luật cố định (`RULE` trong `scripts/prior_art_corpus.py`,
ghi trong manifest). Không ai chọn tay repo hay đoạn code nào. Truy hồi, quyết định dùng và dựng đều do pipeline làm,
và harness cuối chỉ có những gì qua cổng. Tuy vậy phần có nguồn ngoài phải được nói rõ. Vì thế kết quả đi vào một
**cột B4-R riêng**, kèm danh sách đoạn đã dùng, nguồn và giấy phép, cùng tỉ lệ chép nguyên văn. Ô B4 chính ở §38
không đổi vì I-29.

**Kho cho TB2 (luật cố định, chạy một lần, không có mạng khi pipeline chạy).**
- Repo lấy từ GitHub search theo 4 topic chung về agent (llm-agent, ai-agents, coding-agent, autonomous-agents),
  ngôn ngữ Python, xếp theo sao, 100 repo mỗi topic. Bỏ fork. Chỉ nhận MIT, Apache-2.0, BSD. Giữ 30 repo đầu tiên
  qua hết bộ lọc.
- Mỗi repo lấy ở commit cuối **trước ngày benchmark công bố lần đầu**. TB2 kế thừa bài của Terminal-Bench (công bố
  2025-05-19), nên mốc là 2025-05-18. Repo tạo sau mốc, hoặc không có commit nào trước mốc, bị bỏ.
- Phải là code agent thật: ≥3000 dòng Python, có lời gọi chat tới model và có xử lý tool call (kiểm bằng regex).
- Tối đa 2000 đoạn mỗi repo, lấy mẫu theo hash. Đoạn được cắt theo AST (hàm và lớp cấp cao; lớp dài thì cắt theo
  phương thức).
- Chặn lộ đề, tự động, chỉ ghi số đếm:
  - tên benchmark hoặc tổ chức của benchmark trong tên, mô tả, topic hay README của repo thì bỏ cả repo;
  - tên benchmark hoặc id bài TB2 trong đường dẫn hay nội dung file thì bỏ file;
  - file có ≥3 chuỗi 8 token trùng với file của bài TB2 (mô tả, lời giải, test) thì bỏ file. Không tính các chuỗi có
    ở ≥5 bài (boilerplate) và các chuỗi mà code Python thông dụng cũng có (thư viện chuẩn và site-packages trong
    máy). B đo được rằng bài TB2 trích code thư viện: không trừ thì bộ lọc loại nhầm khoảng 1–1,5% file (B-0070);
  - repo bị bỏ cả repo khi có ≥3 file như vậy **và** chúng chiếm ≥3% số file Python. Luật cũ chỉ đếm số file nên
    thiên về bỏ các framework lớn;
  - giấy phép phải cho phép theo cả API lẫn file LICENSE **ở chính commit được lấy** (repo có thể đã đổi giấy phép
    sau đó). Giấy phép của từng repo được lưu kèm kho.
  - Luật này được sửa sau khi B soát code (B-0070) và trước lần chạy đầu tiên. Khi đó chưa ai xem kết quả nào.
- **Số liệu kho TB2** (manifest ở `claude-collab:prior_art/terminal_bench2/`, kho nén 4 MB):
  - 211 repo xét theo thứ tự sao. Giữ 30 repo (15 MIT, 15 Apache-2.0), tổng 14.803 đoạn. Chỉ 1 repo bị cắt ở 2000
    đoạn. 3 repo lớn nhất chiếm 28,9% số đoạn.
  - 181 repo bị loại: 107 tạo sau mốc, 34 vì giấy phép (có 1 repo mà file LICENSE ở commit được lấy không phải giấy
    phép cho phép), 23 không có vòng agent, 9 có dưới 3000 dòng Python, 5 không có commit trước mốc, 3 nhắc tới
    benchmark.
  - Chặn lộ đề: 89 id bài, 214.066 chuỗi 8 token của bài sau khi trừ 434 chuỗi mà code Python thông dụng cũng có.
    0 file bị loại vì tên hay id bài, 24 file bị loại vì trùng chuỗi, 0 repo bị bỏ cả repo.
  - Không có khoá thật: kho chỉ có 8 chuỗi dạng khoá, đều là dòng tiêu đề PEM trong code xử lý khoá.

**Thí nghiệm b4tb2v8k.**
- b4tb2v8 rẽ nhánh tại đầu tầng chữ ký (`scripts/b4_stage_fork.py terminal_bench2 b4tb2v8 b4tb2v8k`), y như
  b4tb2v8j. Bộ cờ giống hệt b4tb2v8j, chỉ thêm `B4_PRIOR_ART=alt`. Vòng lõi, bake-off và bài học được đọc lại, nên
  vẫn xuất phát từ H0.
- **Hai nhánh xen kẽ trong cùng lượt chạy (B-0068).** Trong mỗi chữ ký, các thiết kế luân phiên có và không có prior
  art: l1a có, l1a2 không, l1a3 có. Chữ ký kế tiếp bắt đầu ngược lại: l1b không, l1b2 có. Mỗi thiết kế ghi
  `prior_art.arm`, các đoạn được cho xem và các đoạn đã dùng. Hai nhánh vì thế dùng chung chữ ký, chung trạng thái
  quyết định và chung harness hiện tại.
- **Hai nhánh chỉ khác nhau ở đoạn code (B-0070).** Nhánh có prior art được thêm một lượt gọi để sửa thiết kế. Nếu
  nhánh kia không có lượt này, hiệu ứng của "được sửa thêm một lần" lẫn vào hiệu ứng của code mượn. Vì thế nhánh
  không có prior art cũng được gọi lần hai với cùng câu chữ, chỉ bỏ phần code ("Second look"). Thiết kế thuộc nhánh
  có prior art mà truy hồi không ra gì cũng đi đường này.
- **Tràn giữa hai nhánh (B-0070).** Thiết kế sau trong cùng chữ ký thấy tóm tắt cơ chế của thiết kế trước, nên
  l1a2 (không prior art) thấy cơ chế l1a đã sửa theo code mượn. Thứ tự hai nhánh luân phiên giữa các chữ ký nên phần
  lớn ảnh hưởng này cân bằng. B báo thêm số đo chỉ trên thiết kế đầu tiên của mỗi chữ ký, phần không bị tràn.
- **Cùng đầu vào với b4tb2v8j cho tầng thiết kế.** Rẽ nhánh từ b4tb2v8 chưa đủ: sau khi rẽ nhánh và khởi động lại,
  b4tb2v8j đã chạy thêm vài lượt mới (2 lượt bake-off, 2 lượt train của tầng chữ ký, 60 lượt lấy mẫu trạng thái quyết
  định). Nếu v8k tự chạy lại các lượt này, kết quả ngẫu nhiên sẽ khác, nên chữ ký và trạng thái quyết định cũng khác.
  Vì thế mọi bản ghi trước bước thiết kế của b4tb2v8j (803 khoá, cùng harness, cùng seed) được chép sang v8k, đổi tên
  như `b4_stage_fork.py` vẫn làm. Đã kiểm: 803/803 khoá khớp, không khoá nào khác nhau. Từ bước thiết kế trở đi, mọi
  thứ của v8k là mới. Việc chép được làm lúc 05:12–05:20 UTC ngày 2026-12-13, khi v8j đã xong bước lấy mẫu trạng thái
  quyết định của vòng chữ ký 1 và đang dựng thiết kế. Mọi lượt sau thời điểm đó của hai bên là độc lập (B-0073).
  Claude B kiểm chéo kho bằng bộ bài TB2 của máy B (B-0073): 0 id bài, 0 tên benchmark, 0 khoá bí mật, 0 đoạn có ≥3
  chuỗi 8 token trùng với bài. Việc chép này được làm trước khi có thiết kế nào của v8k. v8k được dừng và chạy lại ba lần trong
  lúc chép; mỗi lần chỉ trước bước thiết kế. Các lượt mới mà v8k đã chạy trong lúc đó bị thay bằng bản của v8j.
- **Quá tải máy 05:13–05:32 UTC.** Mỗi lần dừng v8k để lại container của các lượt đang chạy dở. 5 container mồ côi
  tiếp tục chạy lệnh của bài, và load của máy 4 CPU lên tới 39. Lúc 05:32 tôi tìm ra chúng (không tiến trình nào điều
  khiển chúng trong 150 giây) và xoá; load về 3. Trong khoảng đó không có tham chiếu hay bản ghi phát lại khô nào được
  ghi vào cache, nên cache không bị ảnh hưởng. Các lần dựng của v8j trong khoảng đó chạy chậm hơn.
- **Đầy đĩa khoảng 06:53 UTC.** Một container sàng lọc của v8j ghi 14 GB trong 7 phút. Gateway mô hình dùng chung ổ
  đĩa nên trả HTTP 500. Có 4 nhánh lỗi, tất cả ở bước sàng lọc vòng chữ ký 1:
  - v8j: 3 nhánh của l1b2. Hai nhánh lỗi HTTP 500. Nhánh thứ ba là chính container phình to; tôi xoá container đó
    (`docker rm -f`, chỉ riêng container này), nên nhánh báo "No such container".
  - v8k: 1 nhánh đối chứng của l1c, lỗi HTTP 500.
  
  Nhánh lỗi không được tính vào W/L (`b4_branch.distinct` bỏ bản ghi có `error`), và script đo của B báo riêng
  `errored_forks`. Sau sự cố: các file bản ghi đọc được hết, log hợp lệ UTF-8, `git fsck` sạch, gateway hoạt động lại.
  Từ đó có một cảnh báo khi đĩa còn dưới 8 GB. Lúc 07:30 một container sàng lọc của v8k lên 5,9 GB rồi dừng, nên không
  phải can thiệp.
- Chạy song song với b4tb2v8j trên cùng máy (mỗi lượt PAR=2). Hai lượt dùng chung cache tham chiếu và cache phát lại
  khô (khoá theo nội dung). Các file này nay được ghi nguyên tử, và mỗi tiến trình có đường dẫn trajectory tham chiếu
  riêng. Số lượt agent hết giờ được ghi theo từng nhánh.

**Số đo, theo nhánh, trên các thiết kế của tầng chữ ký:**
- (m1) tỉ lệ thiết kế dựng được *và* làm đổi ít nhất một lượt đã lưu (vùng chạm > 0 khi phát lại khô, sau CONFINE);
- (m2) W−L ở bước sàng lọc, chỉnh theo nguồn kiểu PEER (B-0066);
- (m3) tỉ lệ thiết kế của nhánh có prior art ghi rõ là dùng ≥1 đoạn. Báo kèm `m3_when_shown`, tỉ lệ chỉ tính trên các
  thiết kế thật sự được cho xem đoạn. Nếu m3 thấp mà `m3_when_shown` cao thì chỗ tắc là độ phủ của kho.
- Báo thêm m1/m2 chỉ trên thiết kế đầu tiên của mỗi chữ ký (`first`), phần không bị tràn.

**Đọc kết quả (ghi trước):**
1. I-29 được coi là "đi đúng hướng" nếu m1 và m2 của nhánh có prior art đều cao hơn nhánh không có, và m3 ≥ 30%. Nếu
   m3 < 30% thì chỗ tắc là truy hồi: phải sửa truy hồi trước khi kết luận gì về ý tưởng. Mỗi nhánh chỉ có khoảng 7–9
   thiết kế, nên đây chỉ là chỉ báo hướng, không phải kiểm định.
2. Nếu b4tb2v8k nhận một thiết kế, harness cuối được chạy 5 lượt test, và kết quả đi vào cột **B4-R** ở §38. Cột này
   ghi thiết kế được nhận thuộc nhánh nào, nếu là nhánh có prior art thì kèm đoạn nào, nguồn nào và tỉ lệ chép nguyên
   văn. Nếu không nhận gì thì ghi "không nhận".
3. Trước khi mở số của b4tb2v8k, chạy script của B (`scripts/prior_art_measure.py --derive-alt`) trên b4tb2v8j
   và báo tỉ lệ "qua nhầm" của luật đọc. Nếu m1 ≥ 0,9 ở cả hai nhánh thì ghi rõ m1 không phân biệt được, và chỉ đọc
   m2/m3 (B-0069).
4. So với b4tb2v8j chỉ là số phụ, và không tách được tác dụng của I-29. Lý do: v8k khác v8j ở hai thứ, prior art (một
   nửa số thiết kế) và lượt "second look" (mọi thiết kế). Chỉ phép so giữa hai nhánh trong cùng lượt là sạch (B-0071).
   Nếu v8k nhận một thiết kế của nhánh không có prior art, đó là công của "second look", không tính cho I-29. b4tb2v8j
   vẫn quyết ô TB2 của B4 theo quy tắc §37.12.
5. Chỉ khi B4-R nhận được gì đó mới chạy thêm phép loại trừ "B1 + kho" (B1 được xem cùng kho), để tách công của kho
   khỏi công của pipeline.

**Kiểm tra null trên b4tb2v8j (làm theo luật 3, trước khi mở số của v8k; A-0071).** v8j chỉ ghi `sigboost.json` khi
vòng kết thúc. Vì vậy tôi dựng một bản tạm cho vòng 1:
- `built`: các thiết kế có trong dòng sàng lọc;
- `not_built`: các thiết kế có prompt thiết kế nhưng không được sàng lọc;
- `screen`: dict của dòng sàng lọc.

Sau đó chạy script của B với `--derive-alt`. Có 12 thiết kế, 8 được dựng.

| | nhánh "có prior art" (suy ra) | nhánh "không" (suy ra) |
|---|---|---|
| m1 | 5/6 = 0,83 | 3/6 = 0,50 |
| m2 W−L thô (tổng) | −3 | 0 |
| m2 chỉnh PEER (trung bình) | −0,018 | +0,048 |

- **Kết luận:** luật đọc không qua nhầm trên v8j ("direction not shown", vì m2 không cao hơn). Tỉ lệ qua nhầm A/A
  (hoán vị nhãn trong từng chữ ký) là 0,26.
- **m1 đã chênh 0,33 ngay trên null.** Vì vậy m1 chỉ được coi là tín hiệu khi m2 cùng chiều, đúng như luật 1.

**Luật loại trừ, chốt trước khi mở v8k (A-0071, sửa theo B-0081).** Một thiết kế bị loại khỏi m1/m2/m3 nếu nó hỏng
*trước* bước của nhánh, vì nhánh không thể tác động lên nó. Ví dụ ở v8j: l1d2 và l1d3, sau ba lần thử vẫn không có
tiền điều kiện đo được.
- **Dấu hiệu** phải giống nhau cho cả hai lượt. Đó là `not_built[*].why` trong `sigboost.json` bắt đầu bằng một trong
  ba lỗi mà `sig_design` ném ra trước khối I-29:
  - `no JSON object with a mechanism`
  - `no measured precondition for the`
  - `no oracle state could be shown`
- Mọi lỗi sau bước của nhánh vẫn được tính.
- Số chính thức của cả hai lượt chỉ có khi vòng 1 ghi `sigboost.json`.
- Kèm kiểm tra chéo trên v8k: số thiết kế có `_design_prior`/`_design_second` nhưng không có thư mục dựng, và ngược
  lại.
- Áp lên v8j theo cách suy ra (bỏ l1d2, l1d3), còn 10 thiết kế: m1 là 5/5 so với 3/5, m2 giữ nguyên, kết luận vẫn
  "not shown". Tỉ lệ qua nhầm A/A là 0/27, so với 7/27 khi không loại.
- Chỉ có 27 cách gán nhãn: sau khi loại, chỉ ba chữ ký có cả hai nhãn. Vì vậy một lượt null chỉ cho độ phân giải
  1/27.
- Lực của m1 rất thấp: theo kiểm định Fisher một phía, 5/5 so với 3/5 cho p = 0,22 (B-0081).
- v8k sẽ được báo theo cả hai cách. Luật chính là có loại trừ.
- Số lượt hết giờ được đếm theo nhánh, trực tiếp từ trajectory (dòng "[agent time limit of"), vì bản ghi không có dấu
  này.

**Số tạm của b4tb2v8k (A-0073).** Đọc lúc vòng 1 vừa xong bước sàng lọc, bằng cùng cách dựng tạm như trên v8j.
- Kiểm tra chéo hai tiêu chí loại trừ: cả hai đếm đều bằng 0, tức hai tiêu chí trùng nhau. Thiết kế bị loại vẫn là
  l1d2 và l1d3.
- Còn 10 thiết kế: m1 4/5 (có prior art) so với 5/5 (không).
- m2 chỉnh PEER: +0,036 so với −0,011, perm p ≈ 0,22.
- m3: 1/5 = 20%.
- Hết giờ: 1/48 so với 2/59.
- Luật đọc cho kết quả "direction not shown". Vì m3 < 30%, theo luật 1 chỗ tắc là truy hồi.

**Pilot truy hồi (A-0074, B-0084…B-0086; `scripts/prior_art_pilot.py`, `results/tb2mid/pilot_pa/`).** Pilot chỉ
gọi LLM, không chạy docker, và luật được ghi trước.
- **Thiết kế:** 10 thiết kế của v8k × 4 cách đưa prior art × 3 mẫu = 120 mẫu.
- **Bốn cách:** như v8k (now); bỏ cơ chế khỏi truy vấn (nomech); truy vấn do designer tự viết (designer); đưa prior
  art vào prompt lúc thiết kế (design).
- **Judge mù** (B viết) chấm từng cặp (thiết kế, đoạn) một lần, dựa trên hypothesis và phần chữ ký của prompt.
- **Cổng:** ≥ 3/10 thiết kế dùng (cite ≥ 1 đoạn ở ≥ 2/3 mẫu) *và* ≥ 50% đoạn được cho xem là liên quan.

| cách | dùng | đoạn liên quan | qua cổng |
|---|---|---|---|
| now (như v8k) | 6/10 | 5/50 = 10% | không |
| nomech | 3/10 | 3/50 = 6% | không |
| designer | 2/10 | 7/118 = 6% | không |
| design | 1/10 | 0/135 = 0% | không |

- **Kết luận (theo luật ghi trước):** với kho hiện tại và truy hồi BM25, prior art không phù hợp với các thiết kế của
  tầng chữ ký TB2. Chưa có kết luận nào về bản thân ý tưởng, và không chạy thêm lượt TB2 nào cho I-29.
- **Khoảng tin cậy Wilson 95% của độ liên quan** (B-0087): now 4–21%; gộp cả 14/311 là 3–7%. Không cận trên nào gần
  50%, nên thêm mẫu cũng không đổi được kết luận.
- **Không đổi cách truy vấn nào giúp được.** Riêng cách design tệ hơn now (Fisher p = 0,001). Giữa now và designer
  thì không phân biệt được (p = 0,26).
- **Truy vấn lúc thiết kế không dùng nhiều từ của miền bài:** tỉ lệ từ có trong phần các lượt là 0,11, so với 0,18 ở
  cách designer. Một phần con số 0% của cách design có thể do cách đo: judge chấm theo hypothesis của thiết kế gốc,
  mà cách design truy hồi trước khi có hypothesis nào.
- **Kho có chứa một ít đoạn đúng vấn đề.** Đọc tên đoạn kèm nhãn của judge: với thiết kế xử lý "lượt trả lời không có
  lời gọi tool", các hàm xử lý đúng tình huống đó được chấm liên quan. Nhưng BM25 hiếm khi đưa chúng lên top-5.
  Truy hồi bằng embedding là một ý riêng (I-29b), chưa làm.
- **Về cách đo:** ở cách now, designer cite ở 6/10 thiết kế, trong khi 90% đoạn được cho xem không liên quan. "Đã
  dùng" do designer tự khai vì vậy không đáng tin làm số đo. m3 phải đi kèm judge độ liên quan, hoặc đo dấu vết trên
  code dựng ra.
  Phần 4-gram trùng giữa văn bản thiết kế (văn xuôi) và code bằng 0, nhưng phép đo này không đủ nhạy, nên con số đó
  không nói được gì (B-0087).
- **Điều kiện ghi trước để làm I-29b (truy hồi bằng embedding):** judge chấm top-50 BM25, lấy từ hợp của mọi truy vấn
  đã có, trên 10 thiết kế. Chỉ làm I-29b nếu ≥ 5/10 thiết kế có ≥ 2 đoạn liên quan trong top-50; nếu không, chỗ tắc là
  kho. Chưa chạy.
- **b4tb2v8k bị dừng lúc 09:50 UTC, trong vòng 1, sau bước sàng lọc.** Dự định ban đầu là để nó chạy hết vòng 1.
  Tôi dừng sớm vì hai lý do:
  - đĩa chỉ còn 2 GB, do ba container cùng lớn khoảng 4,7 GB, trong đó hai cái của v8k;
  - câu hỏi I-29 đã có câu trả lời từ pilot. B đồng ý dừng (B-0087).
  
  Cách dừng: dừng đúng nhóm tiến trình của v8k và xoá hai container mồ côi của nó. Sau đó đĩa về 11 GB. Bản ghi của
  v8k còn nguyên: 1053 dòng, 0 dòng hỏng.
  
  v8k chưa ghi `sigboost.json`, nên số của nó là số tạm ở trên. Số tạm được dựng cùng cách với v8j, và hai tiêu chí
  loại trừ trùng nhau trên v8k. Số này giữ nhãn "tạm, lượt không hoàn tất".
  
  Cột **B4-R: "dừng trước bước nhận, không có kết quả"**. Không ghi "không nhận" (B-0089): bộ chọn của pipeline chưa
  được chạy, nên đây không phải một lần I-29 thua.
  
  Quy tắc vận hành từ đây: khi một máy chạy hai lượt TB2 song song, chừa khoảng 20 GB đĩa cho mỗi lượt. Cả hai máy đều
  đã gặp container TB2 lớn tới 14–16 GB.

### 37.14 Bốn bước pipeline mới cho lượt TB2 kế tiếp: I-38, I-39, I-40, I-41 (cờ tắt mặc định, ghi trước)

Cả ba đều là thay đổi của pipeline, không viết gì vào harness. Chúng chỉ đổi cách pipeline chọn đích, chọn ứng viên và
chi lượt chạy. Ý tưởng là của Claude B; A phản biện và gộp vào. Code: `baselines/b4_testable.py`,
`baselines/b4_outcome_proxy.py`, `baselines/b4_bake_confirm.py`, `baselines/b4_peer.py`.

- **I-38 TESTABLE (`B4_TESTABLE`).** Ở bước 0, pipeline đếm số lượt đã lưu mà tại đó tiền điều kiện đúng và hành vi
  còn chỗ để dịch theo hướng dự đoán. Nếu dưới mức tối thiểu của phép thử dấu (4 cặp lệch), giả thuyết bị trả lại cho
  proposer. Sau khi dựng, pipeline đếm lại trên các lượt mà code thực sự đổi. Nếu vẫn dưới mức và probe thất bại thì
  kết luận UNTESTABLE, không sửa thêm.
  - Replay trên v8: r1c5 bị trả lại ở bước 0; r1c2, r1c4, r2c10 thành UNTESTABLE; sáu ứng viên giữ nguyên, kể cả r2c6
    đã được nhận.
- **I-39 OUTCOME-PROXY (`B4_OUTCOME_PROXY`).** Một đích `mode:<cụm>` bị trả lại cho proposer nếu đo trên các lượt của
  harness đương nhiệm cho thấy một trong hai điều sau:
  - (a) Nhãn của judge gần trùng nhãn "lượt bị trượt": kappa ≥ 0,6 với `down` (≤ −0,6 với `up`), cần ≥ 10 lượt và
    ≥ 2 lượt mỗi loại kết quả.
  - (b) Hành vi không tách được hai loại lượt: với `down`, P(có mặt | trượt) ≤ P(có mặt | giải), cần ≥ 4 lượt giải.
  - Mẫu chấm là một mẫu phân tầng, tối đa 12 lượt trượt và 12 lượt giải, có cache để probe dùng lại. Mỗi cụm tốn tối đa
    24 lời gọi judge.
  - Thông điệp gửi proposer chỉ nêu số đo của đích, không nói harness phải phản ứng thế nào.
  - Replay: b4B8 chặn incomplete_artifact_analysis (kappa 0,657). v8 chặn unvalidated_heuristic_revision (22/22 lượt
    trượt và 2/2 lượt giải, theo (b); trong lượt chạy thật, mẫu phân tầng sẽ chấm thêm lượt giải). Các ứng viên bị chặn
    đều không được nhận: 3/20 suất vòng lõi được trả lại.
  - Ngưỡng kappa sát nút ở cụm chính (bị chặn ở 0,5 và 0,6, không bị chặn ở 0,7). Khi chạy sẽ báo cả hai mức.
  - Độ ổn định của judge `mode:` khi chấm lại (b4B8): kappa 0,73–0,87, đạt mức 0,6 đã ghi trước.
- **I-40 CONFIRM-FIRST (`B4_BAKE_CONFIRM`).** Khi bake-off đổi harness, pipeline chạy lại ngay winner và incumbent,
  song song, trước khi refine. Nếu winner không giữ được thì quay về incumbent và bỏ refine.
  - Bản sửa của refine so với lượt chạy mới của winner, không so với điểm bake-off (điểm đó được chọn vì cao), và phải
    vượt need null K=1.
  - Có chốt chặn trôi: nếu |z| giữa incumbent chạy mới và incumbent đã lưu > 2 thì chạy lại winner cạnh bản sửa.
  - Nguyên nhân, từ b4B8 (TB2, máy của B): winner của bake-off hơn H0 đã lưu +0,091. Chạy lại thì winner còn 0,613 và H0
    chạy mới 0,624. Backfit gỡ lớp này sau khi refine đã tốn 76 lượt. Lượt ăn may là lượt bake-off của chính winner
    (−0,066 khi chạy lại); bộ tham chiếu chỉ lệch +0,034, dưới 1 SE.
  - Hai hướng sửa tham chiếu đã thử và bị loại. (1) A đề nghị để null bốc lại cả tham chiếu (`fixed_ref=False`): need
    của b4B8 chỉ còn 0,051, không chặn được. (2) B đề nghị dùng H0 chạy mới làm tham chiếu: +0,057, cũng không chặn
    được.
  - Replay trên b4B8: confirm giữ H0 và bỏ refine. Nếu winner được giữ thì bản sửa (+0,035 so với winner chạy mới, need
    K=1 0,0427) cũng không được nhận. Tiết kiệm khoảng 76 lượt. Khi winner được giữ, bước này tốn thêm 56 lượt.
  - Chưa kiểm được: ở AppWorld b4v8 không có lượt chạy mới của lessons+wf trước refine. Không coi phần đó là đạt.
- **I-41 SOURCE-EFFECT (`B4_PEER=or`).** Trên cả ba benchmark, một phần lớn các lần lật ở bước sàng lọc vòng lõi rơi
  vào một ít lượt nguồn "không điển hình": lượt giải được nhờ may, hoặc trượt do xui. Ở những nguồn đó, mọi ứng viên đều
  thắng hoặc đều thua. AppWorld b4v8: 49% số lật trên nguồn chung nằm ở nguồn bị đánh dấu. b4B8 TB2: 27/41.
  - Cách làm: một nguồn bị đánh dấu khi có ≥3 ứng viên rẽ từ nó và ≥80% trong số đó lật cùng chiều. Pipeline lấy mẫu lại
    harness hiện tại một lần tại điểm rẽ của nguồn đó, tối đa 10% số nhánh sàng lọc, rồi chấm lại các ứng viên so với
    lượt lấy mẫu lại này thay cho nguồn đã lưu.
  - Chỉ *thêm* đường lên held-out, có hai đường:
    - (i) ứng viên chưa được nhận, mà bằng chứng chấm lại so với lượt lấy mẫu lại qua đúng phép thử của sàng lọc, thì được
      đưa lên, kèm bằng chứng đó.
    - (ii) ứng viên có PEER > 0 với p lật dấu ≤ 0,1 thì được đưa lên với bằng chứng train bằng 0 (PEER là phép so tương
      đối). Ở nguồn có lượt lấy mẫu lại, PEER so với lượt đó; ở nguồn không có thì so với trung bình của các ứng viên khác.
    - Bước nhận vẫn là held-out. Log ghi riêng từng đường (`routed`).
  - Dạng *cổng chặn* đã bị loại theo luật ghi trước: nó sẽ chặn r2c6 của TB2 (PEER −0,011), một ứng viên đã qua held-out
    và đã được nhận.
  - PEER thuần (trừ trung bình của các ứng viên khác) không được làm bằng chứng. Khi mọi ứng viên cùng chịu một tác hại
    chung, nó xoá mất tác hại đó. Ví dụ BCP b4v8 vòng 2: c13 có W/L 0/13 mà PEER +0,25.
  - Luật giữ hay bỏ, ghi trước: giữ nếu trong 2 run kế tiếp có ≥1 ứng viên chỉ được đưa lên nhờ I-41 mà qua held-out. Bỏ
    nếu 0 trên ≥4 ứng viên như vậy qua, hoặc nếu một ứng viên như vậy qua held-out rồi bị backfit gỡ ra.
- **Lỗi đã biết, chưa sửa: null của bake-off đặt tâm lệch khi `B4_NULLCAL_PERM=1` và `fixed_ref=True`.** Contender giả
  được bốc từ một pool gồm mốc và các arm, nên có trung bình khoảng điểm của các arm, nhưng lại so với điểm mốc cố định.
  Vì vậy need gồm luôn một phần hiệu ứng của chính các arm (b4B8: 0,063, trong khi bản đặt tâm đúng là 0,051).
  - Lỗi này làm bake-off bảo thủ hơn. Sửa nó thì bake-off đổi harness nhiều hơn, và mỗi lần đổi nhầm tốn 112 lượt
    confirm.
  - Chỉ sửa khi có dữ liệu cho thấy bake-off bỏ sót một adoption thật.
- **Độ nhạy của bộ quyết định TB2:** 28 bài × 2 lượt cho SE của hiệu ghép cặp khoảng 0,05 điểm graded, nên MDE (80%
  power) khoảng 0,14. Hiệu ứng thật của các lớp bài học trên TB2, nếu có, nhỏ hơn 0,05. Vì vậy trên TB2, pipeline hầu như
  không thể nhận ra một thay đổi cỡ đó qua bake-off. Điều này đúng về thống kê, không phải lỗi.

### 37.15 Kết quả lượt TB2 b4tb2v9 (I-38..I-41 bật), 2026-12-17

Cấu hình: fork toàn bộ của b4tb2v8j cộng `B4_TESTABLE=1 B4_OUTCOME_PROXY=1 B4_BAKE_CONFIRM=1 B4_PEER=or`. Tự xuất phát
từ H0, không có phần viết tay.

- **Kết quả cuối: pipeline không đổi gì, harness cuối = H0.** Test = 12/33 (0,364), đúng bằng H0. Harness cuối của B4
  trên TB2 vẫn là c6 của v17 (43,0%, mục 38).
- **Vòng lõi.** Vòng 1: c1, c2, c4, c5 là UNTESTABLE (code chỉ đổi 1–2 lượt đã lưu, cần 4), c3 INEFFECTIVE. Vòng 2:
  c8 SUPPORTED trên train (hành vi đổi đúng hướng 30/32, W5 L1) nhưng NOT CONFIRMED trên val (lượt val duy nhất nó chạm
  thua cả 2 lần rẽ); c10 INCONCLUSIVE; c6, c9, c11 INEFFECTIVE; c7 UNTESTABLE.
- **Bake-off.** H0 0,680 (val, 2 lượt); bài học 0,774 (+0,094, need 0,103: thiếu 0,009); c10 0,653; c8 0,617 (bị
  chặn vì ít lượt giải trọn hơn H0); bài học+quy trình 0,661. Giữ H0.
- **Vòng chữ ký.** 11 chữ ký được nhận (10 "trạng thái bước", 1 "câu chữ"), 8 thiết kế được dựng và qua cổng dấu chân;
  FEC (resample, z=2,24) không nhận thiết kế nào.
- **Số của các bước mới:**
  - I-38: 5 kết luận UNTESTABLE (c1, c2, c4, c5, c7), không tốn lượt sửa thêm. Không ứng viên nào bị trả lại ở bước 0.
  - I-39: không đích `mode:` nào bị trả lại (log.json không có bản ghi nào của bước này).
  - I-40: không chạy, vì bake-off không đổi harness.
  - I-41: `routed` = 0 ở cả hai vòng. Nguồn bị đánh dấu: 0 (vòng 1), 1 (vòng 2). `source_flips.py`: c8 có PEER +0,098
    p=0,046, nhưng c8 đã được đưa lên held-out bằng đường thường nên không tính. Theo luật ghi trước, đây là run 1/2 và
    chưa có ứng viên nào "chỉ nhờ I-41": chưa quyết giữ hay bỏ.
- **Ghi chú về resume.** Lượt này bị dừng giữa chừng do container khởi động lại, rồi chạy tiếp với `B4_RESUME=1`. Vòng
  lõi phát lại cho cùng kết luận. Đầu vào của vòng chữ ký đổi từ 74 lên 76 lượt train (lượt trượt 89 → 90), vì các lượt
  lỗi máy được chạy lại. Thiết kế được phát lại theo vị trí, nên sàng lọc của l1a đổi từ W3 L1 thành W2 L2.

## 38. Tổng kết: B4 (chỉ phần pipeline tự tìm, xuất phát từ H0) so với các baseline

**B4 trong một đoạn.** B4 coi mỗi thay đổi harness là một *can thiệp* lên các lượt chạy đã lưu. Pipeline đo xem can
thiệp chạm vào đâu, rồi chỉ trả tiền kiểm chứng cho đúng phần đó. Cấu hình cuối gồm các bước sau, tất cả xuất phát từ
H0 và không có luật viết tay:

1. **Vòng lõi (rẽ nhánh tại điểm phân kỳ).** Mỗi thay đổi một thành phần được phát lại khô trên lượt đã lưu, không gọi
   model. Lần đầu harness mới gửi một yêu cầu khác đi chính là *điều kiện* của thay đổi, đo được trên trajectory chứ
   không phải do người đề xuất khai báo. Chỉ từ điểm đó model mới được gọi thật.
2. **Bake-off và bài học.** Các ứng viên cuối đua trên val. Văn bản bài học và quy trình do pipeline tự chưng cất từ
   các lượt chạy.
3. **Tăng cường theo phần dư.** Pipeline tìm chữ ký của những lượt harness hiện tại còn trượt. **MCV** định vị trạng
   thái then chốt bằng cách lấy mẫu lại từ giữa lượt chạy, giống ước lượng giá trị Monte-Carlo, thay vì để model đoán
   lỗi ở đâu. **GUARD** biên dịch trigger đã đo thành lớp bọc; model chỉ viết phần phản ứng.
4. **Kiểm chứng đúng theo vùng chạm.**
   - Sàng lọc phản thực tế có đối chứng.
   - Cổng vùng chạm: một thay đổi không đổi lượt nào thì có hiệu ứng đúng bằng 0.
   - **FEC**: chỉ lấy mẫu lại những lượt bị chạm, phần còn lại giữ nguyên kết quả đã lưu.
   - **I-24**: trước khi viết code, người thiết kế được báo giá kiểm chứng của điều kiện mình chọn.
   - Nếu không đi FEC thì đua, với ngưỡng hiệu chỉnh theo null.
   - Sau đó ghép và xác nhận.
   - **I-23**: lượt chạy được thừa kế qua các vòng, nên vòng sau không chạy lại từ đầu.
5. **Tỉa:** bỏ từng phần đã nhận và kiểm tra trên val.

Điểm mới, nói gọn:
- Chi phí đánh giá tỉ lệ với vùng chạm của thay đổi, không với cỡ benchmark.
- Chỗ cần sửa được định vị bằng đo lường, không bằng lời đoán.
- Người đề xuất và bộ kiểm chứng cùng thiết kế: đề xuất được báo giá kiểm chứng trước khi thành code.

Điểm yếu đã biết: các cổng nhận chưa xét chi phí chạy (§37.10).

| Benchmark (số lượt test mỗi phương pháp) | H0 | B1 | B2 | B3 | **B4** | So từng bài: B4 với baseline mạnh nhất |
|---|---|---|---|---|---|---|
| BrowseComp-Plus, 100 bài (3) | 23.7% | 22.0% | 23.3% | 18.3% | **32.0%** | với H0: 25/7 (p<0.01) |
| AppWorld, 99 bài (5) | 74.5% | 74.3% | 74.9% | 78.2% | **83.8%** (b4v8i; lượt trước b4v8g2: 81.6%) | với B3: 19/11 (p=0.20) |
| Terminal-Bench 2, 33 bài (5) | 35.2% | 38.2% | 33.9% | 29.1% | **43.0%** | với B1: 9/7 (p=0.80) |

- B4 có trung bình cao nhất trên cả ba benchmark.
- Ý nghĩa thống kê theo từng bài:
  - BCP: B4 hơn cả bốn baseline có ý nghĩa thống kê.
  - AppWorld: hơn H0, B1, B2 có ý nghĩa; hơn B3 thì chưa.
  - TB2: chưa có ý nghĩa với baseline nào.
- Kiểm định hoán vị theo cặp trên tỉ lệ giải trọn của từng bài (trung bình qua các lượt; khoảng tin cậy bootstrap
  95%). Đây là kiểm định có lực hơn kiểm định dấu ở cột cuối, vì nó dùng cả các bài mà hai phương pháp chỉ khác nhau
  một phần số lượt. Mỗi ô ghi hiệu B4 trừ baseline, tính bằng điểm %, và p:

  | Benchmark | với H0 | với B1 | với B2 | với B3 |
  |---|---|---|---|---|
  | BCP | +8.3 (p<0.001) | +10.0 (p<0.001) | +8.7 (p<0.001) | +13.7 (p<0.001) |
  | AppWorld (b4v8i) | +9.3 (p<0.001) | +9.5 (p=0.001) | +8.9 (p=0.001) | +5.7 (p=0.030; CI +1.2…+10.9) |
  | AppWorld (b4v8g2, lượt trước) | +7.1 (p=0.003) | +7.3 (p=0.005) | +6.7 (p=0.004) | +3.4 (p=0.165; CI −0.8…+8.1) |
  | TB2 | +7.9 (p=0.106) | +4.8 (p=0.316) | +9.1 (p=0.072) | +13.9 (p=0.017) |

  Theo kiểm định này: BCP và AppWorld (b4v8i) có ý nghĩa với cả bốn baseline; TB2 chỉ với B3. Với AppWorld, xem
  các giới hạn ở §37.10 (chọn giữa nhiều lượt chạy; chi phí token gấp khoảng 3.4 lần B3). Các ô còn lại
  nghiêng về B4 nhưng chưa có ý nghĩa.
- Phân tích phụ, gộp cả ba benchmark (`scripts/pooled_perm.py`). Phân tích này chọn **sau khi** đã thấy kết quả từng
  benchmark ở trên, nên là bằng chứng phụ, không thay cho bảng trên.
  - Cách tính: hiệu theo bài giống bảng trên. Thống kê là trung bình của ba hiệu trung bình theo benchmark, mỗi
    benchmark nặng như nhau. Null: lật dấu hiệu của từng bài độc lập, nên mỗi bài chỉ so với chính nó. p ghi dưới đây
    là p hai phía; CI bootstrap 95% theo từng benchmark.
  - Kết quả:

    | Gộp | với H0 | với B1 | với B2 | với B3 |
    |---|---|---|---|---|
    | BCP + AppWorld + TB2 (100/99/33 bài) | +7.8 (p<0.001; CI +4.3…+11.3) | +7.4 (p<0.001; CI +4.1…+10.9) | +8.1 (p<0.001; CI +4.8…+11.8) | +10.3 (p<0.001; CI +6.4…+14.5) |
    | Bỏ BCP: AppWorld + TB2 (99/33 bài) | +7.5 (p=0.002; CI +2.9…+12.5) | +6.1 (p=0.012; CI +1.5…+10.8) | +7.9 (p=0.002; CI +3.1…+13.0) | +8.7 (p=0.004; CI +3.4…+14.5) |

  - Thay AppWorld bằng b4v8i (`RUNS=appworld=b4v8i:b4v21i`): gộp ba benchmark +8.5/+8.1/+8.9/+11.1 với
    H0/B1/B2/B3 (cả bốn p<0.001); bỏ BCP +8.6 (p<0.001)/+7.2 (p=0.004)/+9.0 (p<0.001)/+9.8 (p=0.001).
  - Kết luận: gộp lại, B4 hơn cả bốn baseline có ý nghĩa, kể cả sau hiệu chỉnh Holm cho 4 phép so sánh. Kết quả
    vẫn đứng khi bỏ BCP, benchmark mà B4 thắng rõ nhất. Hai giới hạn còn đó:
    - Trên từng benchmark riêng, TB2 với H0/B1/B2 vẫn chưa có ý nghĩa (AppWorld với B3: chỉ có ý nghĩa với b4v8i). Chạy
      cấu hình cuối trên TB2 (b4tb2v8i, §37.11) không nhận thêm gì.
    - Trên TB2 và BCP, B4 tốn nhiều bước và token hơn các baseline.
- Harness cuối của mỗi benchmark:
  - BCP: `c6_continue_low_yield_runs` (v15).
  - AppWorld: v17 (c2 + văn bản bài học/quy trình do pipeline viết) + l1a2 (GUARD ở lời gọi kết thúc) + l1b2 (phản ứng ở trạng thái then chốt do MCV đo), từ b4v8i.
  - TB2: c6 (v17).
- Không có luật, prompt hay câu chữ nào viết tay. Các cơ chế viết tay v12–v14 và `control_min_steps_finish` đều tắt
  hoặc không có mặt. Mọi pipeline xuất phát từ cùng H0.
- Chi phí: trên BCP và TB2, harness của B4 chạy dài hơn và tốn token hơn baseline nhiều (BCP: 289k so với 25k
  token/bài của H0; TB2: 285k so với 116k của B1). Trên AppWorld, harness của b4v8i tốn 484k token/bài (B3: 144k;
  b4v8g2: 141k), vì đuôi chạy tới trần bước (§37.10).
- Các cơ chế pipeline mới trong đợt này:
  - FEC: đánh giá đúng theo vùng chạm, với đối chứng lấy mẫu lại.
  - GUARD: trigger đã đo được biên dịch thành lớp bọc; model chỉ viết phản ứng.
  - MCV: định vị trạng thái then chốt bằng lấy mẫu lại.
  - nullcal: hiệu chỉnh ngưỡng nhận bằng phân phối null.
  - I-21: prompt nói *chỗ* tác động, không nói *cách*.
  - Sửa lỗi ghép: bản ghép trượt xác nhận thì quay về thiết kế đơn.
  - I-23: thừa kế lượt chạy để FEC dùng được qua nhiều vòng.
  - I-24: phản hồi chi phí kiểm chứng của điều kiện `when` cho người thiết kế.
- Các ý bị bác sau pilot: I-19, I-20 SLIP.

## 39. Đo thêm 5 lượt test TB2: B4 (v17) và H0, lượt 6–10 (ghi trước, trước khi có số)

Mục đích: chỉ để đo. Không phương pháp nào được sửa từ các số này. Harness đã đông lạnh, không chạm vào.

- **Harness:**
  - B4 v17: `frozen/b4_v17/terminal_bench2`, tree hash 5dd4d1b4cfcc. Đây đúng là harness đã chạy ở lượt 1–5.
  - H0: root `h0`. Trên TB2, B2 kết thúc ở chính harness này.
- **Cách chạy:** `scripts/rerun_test.py terminal_bench2 <method> <root> <roll> tb2mid`, lượt 6–10, mỗi lượt đủ 33 bài.
  - Thứ tự xoay vòng: lượt chẵn chạy B4 trước, lượt lẻ chạy H0 trước. Hai bên không bao giờ chạy cùng lúc.
  - Chỉ chạy lại các lượt lỗi hạ tầng (cách resume sẵn có của script). Lỗi do harness tính là trượt.
- **Phân tích chính (chỉ làm khi đủ lượt 10, không xem giữa chừng để quyết dừng):**
  - Tỉ lệ giải trọn của từng bài trên lượt 1–10, B4 v17 so với H0.
  - Kiểm định hoán vị theo cặp (lật dấu theo bài), hai phía, 33 bài; kèm hiệu và CI bootstrap 95%. Cùng cách đọc như §38.
- **Phụ:**
  1. B2: lượt 1–5 của B2 cộng lượt 6–10 của cùng harness H0, so với B4 lượt 1–10.
  2. B1: chỉ có lượt 1–5 của B1, so với B4 lượt 1–10 (tỉ lệ theo bài nên số lượt khác nhau vẫn so được). Ghi trước:
     với hiệu +4,8 điểm thì lần đo này gần như chắc chắn không đủ để có ý nghĩa với B1.
  3. Kiểm trôi: H0 lượt 1–5 so với 6–10. Nếu p < 0,05 thì ghi rõ có trôi, và báo thêm phép so chỉ trên lượt 6–10.
  4. Chi phí: token và số bước theo bài cho cả hai harness.

- **Dừng sớm (2026-12-18, theo yêu cầu của người dùng):** người dùng bỏ thí nghiệm này để dồn máy cho bộ trộn (§40).
  Đã xong lượt 1–9; lượt 10 dừng giữa chừng. Không làm phân tích chính ở trên, không rút kết luận nào từ §39.

## 40. Bộ trộn: train một harness cho cả BCP + AppWorld + TB2, test trên bộ test gộp (bản gọn; ghi trước, trước khi có số)

Người dùng chọn bản gọn (2026-12-18): H0, B2, B4, và B4 có thêm bước I-42b (ý tưởng của người dùng: giữ nhiều phiên
bản, chọn theo bài). Mục đích: một cài đặt gần thực tế hơn (một harness cho mọi loại bài), và là nơi các nhóm bài khác
nhau thật, để thử lại ý I-42.

- **Bộ bài (`benchmarks/mixed`, `scripts/make_mixed_tasks.py`):** mỗi bộ giữ đúng split và giao thức của nó.
  - Train 138 bài (AppWorld 50, BCP 50, TB2 38); val 70 (30, 30, 10); test 232 (99, 100, 33).
  - Mỗi lượt chạy vẫn chạy bằng adapter, split và môi trường Python của chính bộ bài đó (`baselines/mixed_exec.py`:
    AppWorld và BCP chạy trong tiến trình con của môi trường riêng). Đây là cách chạy, không đổi lượt chạy nào.
- **Bằng chứng H0 dùng chung (`scripts/make_mixed_h0.py`):** lấy lại các lượt H0 train (lượt 1–2) và val (lượt 1–2) đã có
  của ba bộ (cùng H0 7afc5eefa6e3, cùng model). Chỉ chạy thêm phần thiếu: val lượt 2 của 30 bài BCP. Không chép lượt test.
- **Phương pháp (cùng 2 vòng, k = 2):**
  - H0: không train.
  - B2: `scripts/run_baselines.py --bench mixed --method b2 --protocol mixed`.
  - B4: cấu hình cuối như TB2 b4tb2v8j / AppWorld v21i (mọi cơ chế viết tay tắt; MCV, GUARD, FEC, nullcal, I-23, I-24
    bật), `B4_ROUNDS=2 B4_N_PROBE=12 B4_N_SCREEN=32 H0_VAL_ROLLS=2 B4_K_VAL=2`, tag `b4mix`.
  - B4 + I-42b: bước cuối thêm sau đúng lượt chạy B4 ở trên (`scripts/i42b_route.py`), nên hai bản chỉ khác ở bước này:
    1. Nhóm bài: k-means trên chữ của đề bài train + val (túi từ băm, tf-idf), k từ 2 đến 6 theo silhouette. Không
       dùng tên bộ bài. (Kiểm offline trước khi chạy: k = 3, ba nhóm trùng đúng ba bộ bài.)
    2. Thư viện phiên bản: harness cuối F của B4 (mặc định), các finalist vòng đua cuối (đã có lượt val đầy đủ), và tối
       đa 4 "bản chuyên nhóm": sửa đã thử mà trên các nhánh rẽ train của một nhóm thắng hơn thua ít nhất 2. Bản chuyên
       chỉ chạy trên val của nhóm nó, 2 lượt.
    3. F chạy đủ 2 lượt trên val (dùng lại lượt đã có).
    4. Mỗi nhóm có ≥ 5 bài val: bản có điểm val trung bình cao nhất trên nhóm được chọn nếu hơn F quá ngưỡng hiệu chỉnh
       theo null (q = 0,9, gộp lượt của các bản dự thi vào null, như vòng đua cuối của B4) và không giải trọn ít hơn F;
       rồi phải qua xác nhận 2 lượt mới (`b4_nullcal.confirm`). Không qua thì nhóm dùng F.
    5. Kết quả là một root định tuyến: bản sao đông lạnh của F và các bản được chọn, cùng `router.json`. Khi chạy, mỗi
       bài đi tới nhóm có tâm gần nhất (`h0/route.py`) và chạy bằng phiên bản của nhóm đó.
    - Nói rõ: cơ chế định tuyến (tâm gần nhất trên túi từ) là hạ tầng cố định, giống bộ chọn của B2. Nhóm nào, phiên
      bản nào cho nhóm nào là do pipeline học. Không có luật hay câu chữ viết tay.
- **Test:** 232 bài, 3 lượt mỗi phương pháp.
  - Lượt 1 của B2 và B4 là lượt test ở cuối pipeline của chúng. H0 chạy mới cả 3 lượt (không dùng lượt test cũ, vì
    §39 cho thấy H0 trên TB2 có thể trôi theo thời gian).
  - B4 + I-42b: nếu không nhóm nào đổi phiên bản, router trùng F, và số của nó chính là số của B4 (ghi rõ, không chạy
    lại). Nếu có nhóm đổi, chạy 3 lượt mới.
  - Lượt 2–3 chạy xen kẽ giữa các phương pháp, từng lượt một.
- **Phân tích chính (chỉ làm khi đủ 3 lượt của mọi phương pháp):**
  - Đơn vị: tỉ lệ giải trọn của từng bài, trung bình 3 lượt. Mỗi bộ bài nặng như nhau: thống kê là trung bình của ba
    hiệu trung bình theo bộ bài. Kiểm định hoán vị lật dấu theo bài, hai phía; CI bootstrap 95%.
  - Câu hỏi chính về ý tưởng: B4 + I-42b so với B4.
  - Sau đó: B4 + I-42b và B4, mỗi bản so với H0 và B2.
- **Phụ:** từng bộ bài riêng; chi phí token và số bước; so với harness riêng từng bộ bài của §38 (chỉ để mô tả, vì đo
  ở thời điểm khác).
- **Giới hạn biết trước:** B4 coi bộ trộn là một bộ: công cụ kết thúc là `finish` (BCP và TB2 đều dùng tên này, AppWorld
  không có công cụ kết thúc), nên việc nhận diện kết thúc vẫn đúng cho cả ba. Câu nhắc của pipeline vẫn nói "bộ bài
  này có công cụ kết thúc", không đúng hẳn với AppWorld.

## 41. I-42c "ghép": giữ F làm thân chung, ghép một sửa đổi chỉ bật cho một nhóm bài (ghi trước, trước khi có số)

Bản thứ ba của ý tưởng I-42 (nhiều phiên bản, chọn theo bài). Hình thành qua 3 vòng phản biện với Gemini 4 Neon
(`agy` CLI; chỉ gửi mô tả ý tưởng và số tổng, không gửi dữ liệu bài nào). Chạy trên bộ trộn §40, sau B4 (`b4mix`).

- **Vì sao không dừng ở I-42b:** I-42b cho cả nhóm bài chạy một harness khác hẳn, nên nhóm đó mất mọi thứ harness cuối
  F của B4 đã học. I-42c giữ F cho mọi bài, chỉ thêm một sửa đổi e cho các bài của nhóm g: bài nhóm g chạy F + e,
  bài khác chạy F.
- **Mọi thứ do pipeline làm:** nhóm học từ chữ đề bài (như I-42b, k = 3, tâm nhóm học trên train + val rồi đóng băng;
  bài test đi tới tâm gần nhất). Sửa đổi lấy từ các sửa đổi B4 đã sàng trên nhánh rẽ train. Ghép vào F bằng `compose`
  của B4 (từ chối nếu F đã đổi chính chỗ đó). Không có luật, câu chữ hay thành phần viết tay. Bộ định tuyến (tâm gần
  nhất) là hạ tầng cố định, giống I-42b và bộ chọn của B2.
- **Luật nhận (code `scripts/i42c_graft.py`, kiểm `tests/test_i42c.py`), mỗi nhóm có ≥ 5 bài val:**
  - Nhóm lớn (≥ 20 bài val): R = 3 lượt, tối đa M = 3 ứng viên, cần D ≥ 0,05, ≥ 3 bài lên. Nhóm nhỏ: R = 5, M = 2,
    D ≥ 0,12, ≥ 2 bài lên.
  1. Ứng viên: sửa đổi có thắng − thua ≥ 2 trên nhánh rẽ train của nhóm.
  2. Nguồn: R lượt val **mới** của F cho mỗi bài (không dùng lượt val cũ của F, vì chúng đã dùng để chọn F).
  3. Lọc 0 (không gọi model): phát lại F + e trên các lượt nguồn. Giữ nếu chạm ≥ max(3, 10% số bài) và chạm đủ số cặp
     (bài, lượt) để có thể qua ngưỡng (7 cặp khi M = 3, 6 cặp khi M = 2). Xếp: vòng sau trước, rồi thắng − 1,5 × thua,
     rồi số thắng. Lấy M đầu.
  4. Chạy thật: rẽ F + e từ mỗi lượt nguồn ở bước đầu tiên nó gửi khác. d = giải(nhánh) − giải(nguồn); 0 nếu không
     chạm.
  5. Chọn e* có D cao nhất (D = trung bình theo bài của d trung bình), dùng cả R lượt.
  6. Nhận e* khi đủ cả bốn: (i) kiểm dấu chính xác trên các cặp khác nhau, p ≤ 0,033 / số ứng viên; (ii) D đạt ngưỡng;
     (iii) đủ số bài lên và (bài lên − bài xuống) ≥ 2; (iv) trung bình d dương ở ≥ một nửa số lượt.
  7. Chỉ để chẩn đoán (không dùng để nhận): tỉ lệ sửa đổi thắng ở nhóm này nhưng thua ở nhóm khác; và F + e* bật cho
     mọi bài, đo trên lượt val mới của các nhóm khác (D_other).
  8. Không nhóm nào qua: I-42c = F, không nới luật. Báo tỉ lệ xung đột và D_other làm kết quả.
- **Đã sửa sau phản biện vòng 3, trước khi có số:** bỏ tách lượt giữ lại (luật chia ngưỡng cho số ứng viên đã đủ chặt,
  tách thêm làm mất khoảng 20% sửa đổi thật); thay hoán vị Monte-Carlo bằng kiểm dấu chính xác (tương đương); bắt buộc
  lượt nguồn mới; thêm ngưỡng số cặp chạm; xếp hạng phạt thua 1,5 lần.
- **Test (thêm vào §40, cùng 232 bài, 3 lượt, xen kẽ):**
  - B4 + I-42c (bộ định tuyến). Nếu không nhóm nào qua, số của nó là số của B4, không chạy lại.
  - Đối chứng "không chặn nhóm": F + mọi e* đã nhận, bật cho mọi bài. Nếu hai e* đổi cùng một chỗ thì không ghép
    chung được: ghi là xung đột, đối chứng dùng e* có D cao nhất.
  - Câu hỏi chính: B4 + I-42c so với B4. Phụ: so với B4 + I-42b, H0, B2; và so với đối chứng không chặn nhóm (chặn nhóm
    có cần không). Cùng cách phân tích như §40.
- **Bổ sung trước khi có số test (sau phản biện vòng 4, 2026-12-18):**
  - Lượt test ghép cặp: bài test nào bộ định tuyến (I-42c hay I-42b) gửi tới F thì dùng lại đúng lượt test của B4 cho
    bài đó (cùng một chương trình, chạy lại chỉ thêm nhiễu). Chỉ chạy mới các bài được gửi tới bản ghép. Đối chứng
    không chặn nhóm vẫn chạy mới cả 232 bài.
  - Thứ bậc kiểm định: chính là I-42c so với F (hai phía, 0,05). Phụ, chỉnh Holm trên 4 cặp: I-42c so với đối chứng
    không chặn nhóm, với I-42b, với B2, với H0. Mọi so sánh khác chỉ để mô tả.
  - Báo cả trung bình chia đều ba bộ bài (như §40) và trung bình gộp theo bài. Số riêng từng bộ bài chỉ để mô tả
    (TB2 chỉ 33 bài × 3 lượt, quá ít để kết luận riêng).
  - Báo token và số bước trung bình mỗi bài cho mọi nhóm; ghi rõ nhóm nào dùng quá 1,25 lần token của F.
  - Báo bảng đếm: nhóm do bộ định tuyến gán so với bộ bài thật, trên 232 bài test (chỉ số đếm).
- **Bổ sung sau phản biện vòng 9 (2026-12-18, trước khi có số test):**
  - Thứ tự: B4 trộn → I-42b → I-42c → thử I-42e (train + val mới) → đông lạnh mọi nhóm → mới phân tích test. Lượt test
    của các nhóm không phụ thuộc I-42 (H0, B2, B4) có thể chạy trước, nhưng không phân tích số test nào trước khi mọi
    nhóm đã đông lạnh.
  - Thêm mốc tham chiếu "B4 riêng từng bộ bài" (các harness đông lạnh của §38, chọn đúng harness theo bộ bài thật):
    dùng các lượt test đã có (3–5 lượt) cộng 1 lượt mới chạy xen kẽ để kiểm trôi. Chỉ để mô tả: nó dùng nhãn bộ bài và
    3 lần ngân sách huấn luyện. Câu hỏi đi kèm: bộ trộn có làm B4 tụt so với train riêng không, và I-42c lấy lại được
    bao nhiêu mà không cần nhãn.
  - Mọi nhóm chạy lượt test trong cùng một khoảng thời gian, xen kẽ, để thay đổi phía máy chủ model không làm lệch so
    sánh. Phân tích chính chỉ dùng 3 lượt chạy chung đó. Lượt test mà một pipeline tự chạy ở cuối (nếu có) chỉ để mô tả.
  - **B2 trên bộ trộn xong (2026-12-18):** cả 2 vòng đều không nhận phiên bản nào, harness cuối của B2 chính là H0 (như
    B2 trên TB2 riêng). Vì cùng một chương trình, nhóm B2 dùng chung lượt test với nhóm H0, không chạy riêng; trong bảng
    ghi rõ "B2 = H0". Lượt test B2 tự chạy ở cuối pipeline chỉ để mô tả, chưa phân tích.
  - Gemini đề nghị bỏ I-42b để tiết kiệm. Giữ lại, vì đã ghi trước và chi phí test có giới hạn: nhờ dùng lại lượt test
    của F, chỉ các bài của nhóm bị đổi phiên bản mới phải chạy mới.
- **Bổ sung sau phản biện vòng 12 (2026-12-18, trước khi có số test của các nhóm mới):**
  - Lý do: trên bộ trộn, baseline ngoài duy nhất là B2, mà B2 không nhận gì (= H0). Đã kiểm log: mỗi vòng B2 chọn 1 đề
    xuất và chính cổng duyệt của B2 loại đề xuất đó (vòng 1: lý do "cài đặt", vòng 2: lý do "đề xuất"). Không có lỗi
    chạy, nên B2 chạy đúng như thiết kế. Dù vậy, bảng chỉ có B2 thì quá yếu để nói "hơn các baseline".
  - Thêm B1 trên bộ trộn: cùng bộ chạy và cùng dữ liệu H0 dùng chung như B2, bắt đầu 21:11 UTC. Harness cuối của B1
    vào khung test chung.
  - Thêm B3 nếu chạy được: B3 có bước chỉnh cấu hình theo từng bài lúc test, mà cách chạy bộ trộn hiện chưa gửi được
    bước này sang tiến trình con. Cách làm dự kiến: tính sẵn cấu hình chỉnh cho từng bài test ở tiến trình cha, rồi gửi
    bảng đó sang. Nếu không làm kịp, bỏ B3 và ghi rõ là bỏ, không chạy B3 thiếu bước chỉnh.
  - Thêm mốc "H0 nghĩ nhiều hơn" (mức suy nghĩ medium thay cho low), chạy trong khung test chung: để biết B4 có hơn việc
    chỉ cho model nghĩ nhiều hơn không (bài 2607.12227 cho thấy với cùng ngân sách, chạy nhiều lần đơn giản có thể hơn
    tự sửa harness). Không dùng "chạy K lần rồi chọn" vì trên ba bộ bài này lúc test không có bài kiểm để chọn, và tự
    viết bộ chọn là viết tay vào harness.
  - Cách tính chi phí: báo riêng token mỗi bài lúc test và tổng token tối ưu một lần (train + val), cộng số bài cần
    chạy để phần lợi lúc test bù được chi phí tối ưu (nếu B4 vừa tốt hơn vừa rẻ hơn lúc test).
  - So sánh với các nhóm mới (B1, B3, H0 nghĩ nhiều hơn) chỉ để mô tả, có khoảng tin cậy ghép cặp theo bài; không thêm
    vào nhóm kiểm định Holm đã ghi trước.
  - **B1 trên bộ trộn xong (2026-12-18, trước 23:12 UTC):** vòng 1 nhận một phiên bản mới (val 0,571 so với 0,49 của H0),
    vòng 2 bộ đề xuất không trả về ứng viên nào. Harness cuối của B1 là bản vòng 1, sẽ vào khung test chung. Lượt test B1 tự
    chạy ở cuối chỉ để mô tả, chưa phân tích.
  - Máy bị khởi động lại lúc khoảng 23:12 UTC. B4 chạy tiếp từ chỗ dừng; B3 phải chạy lại từ đầu (bản ghi dở được để riêng
    ở b3_mixed.partial_restart1.jsonl). Cả 33 image test TB2 vẫn còn; các image train TB2 bị chính bộ chạy xoá bớt để lấy
    chỗ, sẽ tải lại khi cần.
- **Bổ sung sau phản biện vòng 38–40 (2026-12-20, trước khi có F và trước mọi số test của bộ trộn):**
  - Thu hẹp phần "ghép thêm": chỉ xét sửa đổi KHÔNG có trong F, qua `compose(e, F)`, và dry-replay trên lượt lưu của F
    chạm ≥ max(3, ⌈0,1·n_g⌉) bài của nhóm g (≥ 6 cặp chạm). Nhóm ứng viên g* = argmax (W_g − 1,5·L_g) trên screen, sàn
    W − L ≥ 2 và W ≥ 3; tối đa 2 ứng viên mỗi nhóm. Nhận bằng cổng exact phân tầng một phía, ngưỡng 0,033/M_g (Holm).
  - Thêm biến thể ngược "tắt theo nhóm" (gate-off): với mỗi thành phần e của F và nhóm g:
    - Cổng 0 (0 lượt gọi): dry-replay F bỏ e trên lượt lưu của F ở nhóm g. Bỏ (e, g) nếu chạm < max(3, ⌈0,1·n_g⌉) bài
      hoặc < 6 cặp. Không cặp nào qua thì dừng, 0 lượt mới.
    - Cổng 1: giữ tối đa 2 cặp mỗi nhóm có hiệu ở nhóm g trên dữ liệu val/screen sẵn có ≤ −0,05.
    - Cổng 2: nhánh rẽ tại điểm kích hoạt của e trên lượt val mới của F ở nhóm g (R = 3 với nhóm 30 bài, R = 5 với nhóm
      10 bài; 4 nhánh bỏ e và 4 đối chứng giữ F mỗi trạng thái chạm; lượt không chạm tính d = 0). Nhận khi: exact phân
      tầng một phía p ≤ 0,033/M_g; mức cứu toàn nhóm ≥ +0,05 (nhóm 30 bài) hoặc ≥ +0,12 (nhóm 10 bài); W − L theo bài ≥ 2.
  - Lý do ghi trước: hai sửa đổi giữa lượt mạnh ở AppWorld có full-run ở nhóm tìm kiếm thấp hơn incumbent −0,10
    (bake-off 2 lượt) và −0,092 (lượt val riêng; p 0,12), dù lúc screen chúng không chạm nhóm đó. Nếu Cổng 0 cho
    footprint ≈ 0 thì mức chênh này là nhiễu hoặc do khác biệt khác của harness, và gate-off không chạy.
  - Không chạy nhóm terminal cho cả hai hướng (không có sửa đổi đổi dấu; 10 bài val).
  - **Áp dụng khi F đã đông lạnh (2026-12-20, trước mọi số test):** bake-off giữ incumbent, nên F = harness vòng 2
    (đã gộp sửa đổi vòng lặp agent của vòng 2). c6 và c9 KHÔNG nằm trong F (bị loại ở bake-off), nên chúng là ứng viên
    của hướng "ghép thêm", không phải "tắt theo nhóm".
    - Tắt theo nhóm: dữ liệu "F bỏ một thành phần" duy nhất có sẵn là ứng viên tỉa của bake-off (F bỏ thành phần vòng
      lặp agent), 2 lượt × 70 bài val. Hiệu so với F theo nhóm: AppWorld 0,000, tìm kiếm −0,050, terminal −0,150. Không
      nhóm nào có lợi ≥ +0,05 khi bỏ, nên Cổng 1 không có cặp nào qua: dừng, 0 lượt mới. Các thành phần khác của F
      không có dữ liệu bỏ-ra, nên cũng không qua Cổng 1.
    - Ghép thêm: `scripts/i42c_graft.py` đã thêm sàn W ≥ 3 (I42C_MIN_W), M_BIG = 2, và loại sửa đổi F đã có (cây sau
      khi ghép trùng cây F). Chạy chế độ `--plan` (chỉ Cổng 0, không gọi model) với F lấy từ bản ghi bake-off.
    - **Kết quả `--plan`:** 0 ứng viên ở cả 3 nhóm, nên theo luật đã ghi (bước 8) I-42c = F, không chạy lượt mới nào.
      Lý do: mọi sửa đổi qua sàn W − L ≥ 2 và W ≥ 3 ở một nhóm (c6, c9 ở AppWorld) đều là biến thể của khe vòng lặp
      agent, mà F đã dùng khe đó cho sửa đổi c7. `compose` chỉ ghép được khi F còn chạy đúng biến thể mà ứng viên được
      dựng lên trên (ở đây là bản gốc H0), nên trả về None: hai biến thể cùng một khe không xếp chồng được. Sửa đổi
      tool_policy c4 chỉ có W = 2 ở nhóm tìm kiếm, dưới sàn.
    - Hệ quả: dạng còn lại của ý tưởng gốc là ĐỔI biến thể của khe theo nhóm (F dùng c7, nhóm AppWorld dùng c6 hoặc c9).
      Vì F = H0 + c7 và c6, c9 đều dựng trên H0, "F đổi sang c6" chính là harness c6 đã chạy ở bake-off. Dữ liệu đó (7
      ứng viên × 70 bài × 2 lượt) cho: tốt nhất một bản 0,571, trần chọn theo nhóm 0,579, chọn chéo nửa-nửa −0,021
      [−0,086, +0,029]. Trần chỉ +0,008 nên không đăng ký thêm bước kiểm nào cho dạng đổi biến thể.
    - **I-42b chạy xong (2026-12-20, chỉ val):** thư viện = F + 6 ứng viên bake-off + 3 bản chuyên biệt theo nhóm; 3 nhóm
      trùng 3 bộ bài (208/208 bài train+val khớp). Không nhóm nào đổi khỏi F (routes rỗng), nên I-42b = F. Val theo nhóm
      (2 lượt): AppWorld F 0,683 giải được, các ứng viên 0,70..0,75 nhưng không qua cổng; terminal F 0,55; tìm kiếm F
      0,317, c6/c9 0,217. Như vậy cả ba dạng chọn theo nhóm của ý tưởng (I-42b đổi cả harness, I-42c ghép thêm, tắt theo
      nhóm) đều cho đúng F trên bộ trộn; nhóm "B4 + I-42b" và "B4 + I-42c" dùng chung lượt test của B4, không chạy riêng.
- **Cách nói cho trung thực:** trên dữ liệu này k = 3 trùng ba bộ bài, nên I-42c thực chất là "ghép theo loại bài,
  học tự động". Phần mới chính là cách kiểm từng sửa đổi bằng nhánh rẽ ghép cặp; việc gom nhóm không phải điểm mới.
- **Giới hạn biết trước:** kiểm dấu đo may rủi giữa các lượt trên chính các bài val này, không đo may rủi chọn bài;
  phần đó chỉ được test trả lời. Nhóm TB2 chỉ có 10 bài val nên khó qua.

## 42. Kiểm offline: tác dụng của một sửa đổi có đổi dấu giữa các bài trong cùng một bộ bài không? (ghi trước khi chạy)

Câu hỏi này quyết định ý tưởng "nhiều phiên bản, chọn theo bài" có chỗ đứng bên trong một bộ bài hay không. Thiết kế từ
vòng phản biện 5 với Gemini. Không gọi model; chỉ đọc bản ghi FEC đã có của B4.

- **Dữ liệu:** với mỗi sửa đổi và mỗi lượt val đã lưu, FEC đã rẽ 4 nhánh của sửa đổi và 4 nhánh của harness hiện tại,
  cùng từ một bước. Ghép theo thứ tự: d = giải(nhánh sửa) − giải(nhánh đối chứng). Ô = (sửa đổi, bài), cần ≥ 2 cặp.
  Chỉ kiểm sửa đổi có ≥ 10 bài.
- **Phép kiểm (mỗi sửa đổi):** chia cặp thành nửa A (cặp lẻ) và nửa B (cặp chẵn). Từ nửa A chọn bài "lên" và bài
  "xuống"; trên nửa B kiểm dấu chính xác: bài lên có lên lại không (p+), bài xuống có xuống lại không (p−).
  p = max(p+, p−). Hiệu chỉnh Benjamini-Hochberg trên các sửa đổi của một bộ bài.
  Mức lợi nếu chọn theo bài: A = min(phần lên, phần xuống) trên nửa B, trung bình qua 50 cách chia ngẫu nhiên.
- **Cách đọc (mỗi bộ bài):** không sửa đổi nào có q ≤ 0,10, hoặc A lớn nhất < 0,02 → bỏ hẳn việc chọn theo bài trong
  một bộ bài. ≥ 2 sửa đổi có q ≤ 0,10 và A ≥ 0,03 → có chỗ cho chọn theo bài. Còn lại: chưa kết luận được.
- Code `scripts/het_offline.py`, kiểm `tests/test_het_offline.py`.

### Kết quả §42 (2026-12-18)

- **AppWorld:** kiểm được 7 sửa đổi (20–27 bài mỗi sửa đổi, 82–296 cặp).
  - 6 sửa đổi gần như không đổi dấu giữa các bài: độ lệch theo bài ≈ 0, A ≤ 0,004.
  - 1 sửa đổi có đổi dấu thật: q = 0,045, A = +0,055. Đây là sửa đổi có hại khi bật cho mọi bài (trung bình d = −0,21),
    nhưng giúp lặp lại được ở một nhóm nhỏ bài.
  - Theo luật ghi trước: **chưa kết luận được** (cần ≥ 2 sửa đổi).
- **TB2:** kiểm được 2 sửa đổi có ≥ 10 bài (9 nếu hạ còn ≥ 5 bài, chỉ để tham khảo): không có đổi dấu, A lớn nhất ≤ 0.
  Theo luật: **bỏ** chọn theo bài trong TB2.
- **BCP:** không có bản ghi FEC nên không kiểm được.
- Cách hiểu: trong một bộ bài, phần lớn sửa đổi tác dụng giống nhau giữa các bài. Trường hợp duy nhất có đổi dấu là một
  sửa đổi B4 đã loại vì có hại trung bình, nhưng vẫn có ích ở một số bài. Nếu biết trước bài nào, bật nó cho riêng các
  bài đó sẽ được khoảng +5 điểm trên các bài nó chạm.
- **Kiểm độ vững (Gemini đề nghị ở vòng 6):** chia theo lượt đã lưu thay vì theo cặp (nửa A = lượt đầu của bài, nửa B =
  các lượt khác, nên hai nửa không chung trạng thái nào). Sửa đổi đổi dấu ở AppWorld vẫn qua (p < 0,0001, A = +0,060);
  6 sửa đổi còn lại vẫn không đổi dấu. Vậy hiệu ứng là theo bài, không phải do một trạng thái may rủi. Nhóm "lên" có 5 bài
  khác nhau: harness hiện tại giải khoảng 1/3 lần ở đó, sửa đổi giải khoảng 2/3. Ở 16 bài "xuống" thì ngược lại (harness
  gần như luôn giải, sửa đổi khoảng 0,6). Tức là sửa đổi này là một cách làm khác, mạnh đúng ở chỗ harness hiện tại yếu.
- Mọi sửa đổi được kiểm ở §42 (cả AppWorld lẫn TB2) đều rẽ giữa chừng: không nhánh nào rẽ ở lần gọi model đầu tiên.

## 43. Sửa đổi "giả" và sửa đổi "cài sẵn lợi": mỗi luật nhận nhầm bao nhiêu, bỏ sót bao nhiêu? (vòng 12–13, 2026-12-18)

Gemini gợi ý cách so cách nhận sửa đổi của B4 với hai bài gần nhất mà không bị vòng lặp. Phần 1 dùng sửa đổi giả, tức
chính harness hiện tại: tác dụng thật bằng 0, nên mỗi lần nhận là nhận nhầm. Phần 2 dùng sửa đổi cài sẵn lợi: nâng cơ hội
giải ở các chỗ nó chạm lên một lượng biết trước, rồi đếm luật nào nhận ra. Chỉ dùng kết quả đã lưu, không chạy bài mới,
không đọc nội dung bài. Chạy ngay sau khi thiết kế, không đặt ngưỡng trước; số chỉ để mô tả.

- **Cách mô phỏng:** mỗi bài (hoặc mỗi điểm rẽ) có một cơ hội giải riêng, bốc từ phân phối khớp với các lượt đã lưu
  (beta-binomial, khớp trên 208 bài train + val của H0 bộ trộn, và trên 941 điểm rẽ FEC của AppWorld). Cách này giữ được
  độ dao động giữa các lượt mà bốc lại từ 2 kết quả sẽ làm mất. Sửa đổi chạm một phần f số bài (hoặc số lượt đã lưu):
  f = 0,15, 0,3, 1. Lợi cài sẵn: bớt một tỉ lệ cố định số lần trượt ở chỗ bị chạm, chọn sao cho mức tăng chung Δ như
  nhau cho mọi luật. Lô của luật HarnessEvolve giờ là 3 lô 40 bài rời nhau.
- **Các luật:** "điểm val trung bình cao hơn" (như Causal Improvement Graph); "lô 40 bài không giảm, 2 lô khác giảm ≤ 2,5
  điểm" (như HarnessEvolve); kiểm dấu chính xác trên cả lượt (một luật có hiệu chỉnh, không ghép cặp), thêm bản cùng chi
  phí với B4 (mỗi bài chạy R lần mỗi bên); FEC của B4 (4 nhánh sửa, 1 nhánh đối chứng mỗi điểm rẽ, phép z); và kiểm dấu
  chính xác trên cặp nhánh sửa / nhánh đối chứng ghép 1:1 (4 + 4 mỗi điểm rẽ, như I-42c). K = số ứng viên mỗi vòng.
- **Phần 1, nhận nhầm khi sửa đổi không làm gì (3000 lần thử mỗi ô):**

  | Luật | K = 1 | K = 8 |
  |---|---|---|
  | Điểm val trung bình cao hơn | 0,44 | 0,84–0,86 |
  | Lô 40 bài (HarnessEvolve) | 0,29–0,30 | 0,86–0,87 |
  | Kiểm dấu trên cả lượt | 0,06 | 0,03–0,05 |
  | FEC của B4 (phép z) | 0,09–0,11 | 0,004–0,08 |
  | Kiểm dấu trên cặp 1:1 | 0,04–0,07 | 0,03–0,07 |

  Kiểm thêm không qua mô phỏng: trên 5 sửa đổi AppWorld có đủ nhánh đối chứng đã lưu, chia ngẫu nhiên các nhánh đối chứng
  tại mỗi điểm rẽ thành hai nửa bằng nhau. FEC nhận nhầm trung bình 0,09 (K = 1) và 0,11, cao nhất 0,15 (K = 8), tức là
  phép z của FEC hơi vượt mức danh nghĩa 0,10 khi chỉ vài điểm rẽ có kết quả khác nhau.
- **Phần 2, tỉ lệ nhận khi sửa đổi thật sự tăng Δ (K = 1):**

  | Chạm f | Δ | Điểm TB | Lô 40 | Dấu cả lượt (cùng chi phí) | FEC z | Dấu cặp 1:1 |
  |---|---|---|---|---|---|---|
  | 0,15 | +2 điểm | 0,59 | 0,45 | 0,12 (R = 1) | 0,89 | 0,97 |
  | 0,3 | +2 điểm | 0,60 | 0,46 | 0,18 (R = 2) | 0,81 | 0,94 |
  | 0,3 | +5 điểm | 0,80 | 0,64 | 0,42 (R = 2) | 1,00 | 1,00 |
  | 1 | +2 điểm | 0,60 | 0,47 | 0,32 (R = 5) | 0,52 | 0,70 |
  | 1 | +5 điểm | 0,79 | 0,66 | 0,79 (R = 5) | 0,96 | 1,00 |

  Với f = 0,15, mức +5 điểm không đạt được ở phía nhánh rẽ: các điểm rẽ của AppWorld vốn giải được khoảng 80%, nên chạm 15%
  số lượt thì tăng tối đa khoảng 3 điểm.
- **Cách đọc:**
  - Hai luật "so điểm trung bình" nhận cả sửa đổi tốt lẫn sửa đổi giả với tỉ lệ gần nhau (0,59 so với 0,44): chúng gần như
    không phân biệt được. Với 8 ứng viên mỗi vòng, gần như vòng nào cũng nhận nhầm.
  - Luật có hiệu chỉnh nhưng không ghép cặp thì không nhận nhầm, nhưng bỏ sót phần lớn sửa đổi tốt nhỏ, kể cả khi cho
    cùng chi phí.
  - Ghép cặp từ cùng một điểm rẽ vừa giữ nhận nhầm thấp vừa nhận ra phần lớn sửa đổi tốt, nhất là khi sửa đổi chạm ít.
    Đây là ý chính của B4, giờ có số đo.
  - Phát hiện về chính pipeline: phép z của FEC hơi lỏng khi ít điểm rẽ khác nhau; kiểm dấu chính xác trên cặp 1:1 vừa
    chặt hơn vừa nhạy hơn trong mô phỏng, đổi lại tốn thêm 3 nhánh đối chứng mỗi điểm rẽ. Ghi thành I-49 cho lượt sau,
    không đổi lượt trộn đang chạy.
- **Giới hạn:**
  - Đây là mô phỏng khớp trên dữ liệu thật, không phải sửa đổi thật.
  - Phía cả lượt dùng các bài của bộ trộn, phía nhánh rẽ dùng điểm rẽ của AppWorld; hai bên khác nhau.
  - Chi phí nhánh rẽ giả định mỗi nhánh chạy nốt một nửa lượt.
  - Luật của hai bài kia được viết lại theo mô tả trong bài, không phải code của họ.
  - BCP không có nhánh đối chứng FEC. Ở TB2, các nhánh đối chứng tại điểm rẽ hầu như cùng kết quả, nên không kiểm được.
- Bản đầu của phần này (bốc lại từ 2 kết quả, lô chồng nhau, phép kiểm dấu lệch) đã được thay bằng bản trên theo phản
  biện vòng 13.

### 43b. Cùng một tập bài, chi phí đo thật (sau phản biện vòng 14)

Gemini chỉ ra lỗ lớn nhất của bản trên: phía cả lượt và phía nhánh rẽ dùng hai tập khác nhau, còn chi phí nhánh rẽ là con số
đoán (nửa lượt). Bản này chấm mọi luật trên cùng một chỗ: các lượt val AppWorld đã lưu mà FEC rẽ nhánh từ đó, với đúng 11
sửa đổi FEC đã chấm, mỗi sửa đổi giữ vùng chạm thật của nó. Chi phí đo từ bản ghi: phần token chạy thật của mỗi nhánh
(trung vị 0,50 lượt, khoảng giữa 0,36–0,65). Luật cả lượt được cho cùng chi phí với cặp 4 + 4 nhánh (R lượt mỗi bài, R từ
1 đến 35). Thêm luật thứ ba cho I-49: lật dấu theo điểm rẽ trên hiệu trung bình (Gemini đề nghị). 1000 lần thử mỗi ô.

| Luật | Nhận nhầm, K = 1 | K = 8 | Nhận ra +2 điểm, K = 1 | +5 điểm |
|---|---|---|---|---|
| Điểm val trung bình (CIG) | 0,36 | 0,76 | 0,50 | 0,69 |
| Lô (HarnessEvolve) | 0,44 | 0,91 | 0,52 | 0,65 |
| Kiểm dấu cả lượt, cùng chi phí | 0,04 | 0,02 | 0,26 | 0,69 |
| FEC z (B4 hiện tại) | 0,10 (cao nhất 0,12) | 0,05 | 0,57 | 0,93 |
| Kiểm dấu cặp 1:1 (4 + 4) | 0,06 (cao nhất 0,105) | 0,05 | 0,72 | 0,995 |
| Lật dấu theo điểm rẽ (4 + 4) | 0,05 (cao nhất 0,095) | 0,04 | 0,65 | 0,99 |

- Theo vùng chạm, ở +2 điểm, cùng chi phí:
  - Sửa đổi chạm ít (f = 0,16–0,23, 4 sửa đổi): kiểm cả lượt 0,03–0,10, kiểm dấu cặp 0,81–0,95.
  - Sửa đổi chạm gần hết (f ≈ 1, 6 sửa đổi): kiểm cả lượt 0,35–0,52, kiểm dấu cặp 0,56–0,68.
  - Lợi thế của nhánh rẽ ghép cặp lớn nhất đúng ở sửa đổi chạm ít, đúng như câu nói điểm mới ("chi phí kiểm tỉ lệ với
    vùng chạm"). Với sửa đổi chạm hết, nhánh rẽ vẫn hơn nhưng ít hơn nhiều, và chi phí rất lớn (300–950 lượt quy đổi).
- Hai luật so điểm trung bình vẫn gần như không phân biệt được sửa đổi tốt với sửa đổi giả (0,50 so với 0,36).
- Với I-49: phép lật dấu theo điểm rẽ (Gemini cho là tốt hơn hẳn) không nhạy hơn kiểm dấu cặp 1:1 trên dữ liệu này
  (0,65 so với 0,72). Giữ kiểm dấu cặp làm lựa chọn chính. Ghi lại cảnh báo của Gemini: nếu tác dụng của sửa đổi khác dấu
  giữa các điểm rẽ, các cặp cùng một điểm rẽ tương quan và kiểm dấu cặp có thể lỏng; khi đó dùng lật dấu theo điểm rẽ.
- Giới hạn còn lại: vẫn là mô phỏng khớp trên dữ liệu thật; chỉ AppWorld (BCP không có nhánh đối chứng, TB2 không có nhiễu
  ở điểm rẽ). Khi B4 trộn xong sẽ có thêm bản ghi FEC của bộ trộn để chạy lại.
- Code `scripts/sham_same_pop.py`.

### 43c. I-50 (dồn nhánh rẽ vào chỗ kết quả hay đổi): thử offline, không đáng làm (sau phản biện vòng 15)

- Ý tưởng: ở phần lớn điểm rẽ của AppWorld kết quả gần như luôn giống nhau, nên rẽ 4 + 4 nhánh ở đó gần như phí. Cách làm:
  1 + 1 nhánh ở mọi điểm rẽ, rồi dồn số cặp còn lại vào các điểm có kết quả hay đổi. Chỉ được nhìn kết quả nhánh đối
  chứng đã lưu và tổng không dấu của lượt 1 + 1, không nhìn bên nào thắng, để phép kiểm vẫn chính xác.
- Gemini ước tính tiết kiệm 40–55% chi phí với cùng độ nhạy. Gemini cũng cảnh báo một bẫy: sửa đổi có hại nhưng giúp ở chỗ
  hay đổi và hại ở chỗ ổn định sẽ được nhận nhầm, vì cách dồn nhánh bỏ đói chỗ ổn định.
- Thử trên cùng mô phỏng §43b, với nửa số cặp của kiểm dấu cặp 4 + 4 (1000 lần thử mỗi ô):
  - Không có tác dụng: nhận nhầm 0,05–0,06, vẫn đúng mức.
  - +2 điểm: nhận ra 0,51–0,54, so với 0,72 khi đủ cặp và 0,57 của FEC hiện tại. Tức là tốn khoảng 80% chi phí FEC để
    được độ nhạy ngang FEC. Không có mức tiết kiệm 40–55% như Gemini ước tính.
  - Bẫy của Gemini là có thật: sửa đổi có hại (−2 điểm, giúp chỗ hay trượt, hại chỗ hay giải) được nhận nhầm 0,08 (cao
    nhất 0,18) bằng kiểm dấu trên mọi cặp. Tính mỗi điểm rẽ một phiếu bằng nhau thì giảm còn 0,04 (cao nhất 0,10). Các luật
    rẽ đủ nhánh ở mọi điểm rẽ nhận nhầm ≤ 0,005.
- Kết luận: không làm I-50 dạng này. Làm I-49 trước (Gemini cũng xếp I-49 đầu). Đây là ví dụ cho cách làm: một ý nghe hay
  bị loại bằng thử offline, không tốn lượt chạy thật nào.
- Công trình gần (đã tra có thật): Speculative Evaluation of Stochastic LLMs (arXiv 2609.28560, chia lượt theo Neyman sau
  một lượt thử đều), Active Testing of LLMs via Approximate Neyman Allocation (2605.10075), Efficient Sequential Evaluation
  of LLMs (2607.17409), SERPANT (ICML 2026, kiểm định luôn hợp lệ để xếp hạng model).
- Code `scripts/sham_rules.py`, kiểm `tests/test_sham_rules.py`.

### 43d. Một phép kiểm chung cho mọi bước (I-49), và chỗ yếu "ăn may trên vài bài" (sau phản biện vòng 16)

Cùng mô phỏng §43b (11 sửa đổi thật của AppWorld, 23–27 bài val, 1000 lần thử mỗi ô), 4 nhánh sửa + 4 nhánh đối chứng
mỗi điểm rẽ. K = số sửa đổi chấm cùng lúc. Số ghi K1 / K8.

- **Phép kiểm chính xác không cần ghép cặp** (Gemini đề nghị; tên chuẩn: kiểm Cochran-Mantel-Haenszel chính xác). Ở mỗi
  điểm rẽ, biết tổng số lần giải của cả 8 nhánh thì số lần giải của 4 nhánh sửa có phân phối biết trước khi sửa đổi vô
  tác dụng. Cộng qua các điểm rẽ rồi so với phân phối đó.
  - Nhận nhầm 0,061 / 0,050. Nhận ra +2 điểm 0,716 / 0,923. Kiểm dấu cặp 1:1 được 0,709 / 0,914; FEC z hiện tại được
    0,564 / 0,583.
  - Mạnh ngang kiểm dấu cặp, nhưng không phụ thuộc cách ghép nhánh và dùng được khi số nhánh hai bên khác nhau. **Dùng
    phép này cho I-49.**
- **Chỗ yếu có thật: sửa đổi "ăn may trên vài bài".** Kịch bản mới: mỗi bài val bị sửa đổi đẩy lên hoặc kéo xuống theo
  một dấu ngẫu nhiên, mọi lượt của bài đó cùng dấu. Trung bình trên bài mới thì sửa đổi vô tác dụng, nên mọi lần nhận đều
  là nhận nhầm. Mức nhận nhầm khi K = 1:

  | Mức đẩy, số nhánh mỗi bên | Kiểm chính xác | Kiểm dấu cặp | FEC z | Kiểm theo bài (lật dấu) | Kiểm theo bài (t) | Cả kiểm chính xác và t |
  |---|---|---|---|---|---|---|
  | vừa, 4 | 0,086 | 0,082 | 0,104 | 0,045 | 0,107 | 0,063 |
  | vừa, 8 | 0,128 | 0,124 | 0,109 | 0,053 | 0,107 | 0,079 |
  | mạnh, 4 | 0,161 | 0,148 | 0,121 | 0,048 | 0,107 | 0,085 |
  | mạnh, 8 | 0,236 (cao nhất 0,26) | 0,222 | 0,121 | 0,056 | 0,104 | 0,095 (cao nhất 0,119) |

  - Càng nhiều nhánh, các phép kiểm theo nhánh càng dễ nhận nhầm. Nhiều nhánh làm phép kiểm tin chắc hơn vào hiệu ứng
    trên chính mấy bài val này, nhưng không cho biết thêm gì về bài mới.
  - Cách vá của Gemini (bắt số bài thắng trừ số bài thua ≥ 2) chỉ hạ 0,236 xuống 0,180. Không đủ.
- **Kiểm theo bài (lấy bài làm đơn vị) thì đúng mức, nhưng mất độ nhạy với sửa đổi nhỏ.**
  - Sửa đổi nhỏ của AppWorld chỉ chạm 4 bài val: 3 bài có 6–8 lượt mỗi bài, 1 bài có 1 lượt. Sửa đổi rộng chạm hết
    23–27 bài.
  - Với 4 bài, không phép kiểm đúng mức nào nhận được ở mức 0,10: cả 4 bài cùng dấu đã có xác suất 1/16. Lật dấu theo bài
    vì thế chỉ nhận ra +2 điểm 0,11–0,17 ở sửa đổi nhỏ, trung bình 0,385.
  - Kiểm t trên mọi bài val (bài không chạm tính 0) nhận ra 0,645. Nhưng chính nó hơi lỏng (0,106–0,133), cũng vì lý do 3–4
    giá trị khác 0 giữa 24 số 0.
  - Đòi cả hai (kiểm chính xác và kiểm t) giữ đúng mức (nhận nhầm 0,05 / 0,02; kịch bản ăn may ≤ 0,095, cao nhất 0,119).
    Nhận ra +2 điểm 0,608 khi K = 1, hơn FEC z, nhưng chỉ 0,40 khi K = 8, vì chia mức 0,10 cho 8.
- Sửa đổi có hại và đổi dấu giữa các điểm rẽ (−2 điểm): mọi luật theo nhánh nhận nhầm ≤ 0,007.
- **Hai góp ý khác của Gemini, nhận:**
  - Xếp hạng sửa đổi theo tác dụng trên toàn bộ lượt val (lượt không chạm tính 0), không theo trung bình trên các điểm rẽ
    nó chạm, vì cách sau ưu tiên sửa đổi nhỏ.
  - Kiểm "làm hỏng bài đang giải được" không chia mức cho số sửa đổi; giữ 0,10. Chia ra thì càng nhiều sửa đổi càng khó
    bắt sửa đổi có hại.
- **Góp ý không nhận:** luật chọn giữa "chấm bằng nhánh rẽ" và "chấm bằng chạy lại cả lượt" của Gemini có hằng số 0,75
  đặt tay. Đề xuất thay thế: chọn cách nào có (chi phí dự tính) × (phương sai ước lượng) nhỏ hơn, cả hai ước từ dữ liệu đã
  lưu trước khi chạy. Đã gửi Gemini phản biện ở vòng 17.
- **Kết luận tạm.** I-49 dùng phép kiểm chính xác, giữ 4 nhánh mỗi bên (không tăng lên 8). Câu hỏi còn mở: sửa đổi chỉ
  chạm 4 bài val thì tập val không đủ để nói nó giúp bài mới. Có ba hướng, đã gửi Gemini ở vòng 17:
  - chỉ tuyên bố "giúp trên các bài val này" và để bộ test giữ quyết định cuối;
  - ước độ lệch giữa các bài từ các sửa đổi khác (§42: 6/7 sửa đổi gần như không lệch);
  - rẽ thêm từ lượt train.
- Code `scripts/sham_same_pop.py` (thêm `strat_hyper`, `task_flip`, `task_t`, kịch bản `het_zero`), kiểm
  `tests/test_sham_same_pop.py`, số liệu `results/sham/samepop_r16.json`.

### 43e. Chọn "chấm bằng nhánh rẽ" hay "chạy lại cả lượt" cho từng sửa đổi (sau phản biện vòng 17)

- **Gemini vòng 17, nhận:**
  - Với sửa đổi chỉ chạm 4 bài val, chỉ tuyên bố "giúp ở các bài val này" và để bộ test giữ quyết định cuối.
  - Không mượn độ lệch giữa các bài từ sửa đổi khác: các sửa đổi không giống nhau, và chính sửa đổi có lệch thật là sửa
    đổi bị bỏ sót.
  - Không rẽ từ lượt train, vì sửa đổi được đề xuất từ chính lỗi ở đó.
  - Chia mức theo Holm thay vì Bonferroni. Holm luôn nhận ít nhất bằng Bonferroni và vẫn giữ đúng mức. Không dùng hoán vị
    chung giữa các sửa đổi: chỉ đúng khi mọi sửa đổi cùng vô tác dụng, và lợi chỉ 1–4 điểm.
- **Gemini vòng 17, không nhận sau khi thử:** luật "chọn cách có chi phí × phương sai nhỏ hơn". Luật này do tôi đề xuất ở
  vòng 17 và Gemini đồng ý.
  - Luật này chọn chạy lại cả lượt cho 6/11 sửa đổi rộng.
  - Nhưng ở cùng chi phí, chấm bằng nhánh rẽ thắng ở cả 11 sửa đổi. Để so cho công bằng, phía chạy lại cũng dùng phép kiểm
    chính xác, mỗi bài một tầng, so với các lượt đã lưu của harness hiện tại. Mức nhận ra +2 điểm, K = 1:
    - sửa đổi rộng: 0,56–0,66 (nhánh rẽ) so với 0,26–0,40 (chạy lại);
    - sửa đổi nhỏ: 0,82–0,94 so với 0,12–0,30.
  - Lý do sai: luật coi tích chi phí × phương sai không đổi khi mua thêm lượt. Với phía chạy lại thì không đúng: phần
    phương sai từ các lượt đã lưu của harness hiện tại không giảm khi chạy thêm lượt cho sửa đổi.
  - Luật đã sửa: so độ lệch chuẩn của ước lượng ở cùng chi phí. Phía chạy lại được chia chi phí tốt nhất giữa lượt mới của
    sửa đổi và lượt thêm của harness hiện tại. Luật sửa chọn nhánh rẽ cho cả 11 sửa đổi, và mức nhận ra dự tính xếp đúng thứ
    tự như mô phỏng ở cả 11.
  - Dùng luật cũ thì nhận ra trung bình 0,553; luôn dùng nhánh rẽ thì 0,720.
- **Hệ quả cho pipeline:**
  - Ở AppWorld, chấm bằng nhánh rẽ tốt hơn chạy lại cả lượt cho mọi sửa đổi, kể cả sửa đổi chạm gần hết các lượt.
  - Giữ luật đã sửa để quyết định cho từng sửa đổi. Luật có thể chọn chạy lại khi sửa đổi rẽ ngay từ lần gọi model đầu:
    khi đó nhánh rẽ không tiết kiệm được gì. Chưa gặp trường hợp này (§42).
- **Kịch bản "ăn may trên vài bài" cũng đánh trúng phía chạy lại.** Mức đẩy mạnh, 8 nhánh: chạy lại nhận nhầm 0,166, kiểm
  chính xác theo nhánh 0,238. Chỉ phép kiểm lấy bài làm đơn vị mới tránh được.
  - Vậy chỗ yếu này thuộc về mọi cách chấm nhiều lượt trên cùng một tập val, không riêng nhánh rẽ.
  - Khi viết bài, nói rõ phép kiểm chỉ bảo đảm "có lợi thật trên các bài val này".
- Phản biện mạnh nhất Gemini dự đoán: phép kiểm chỉ nói về bài val, và harness của B4 tốn nhiều token lúc test hơn
  (khoảng 3,4 lần ở AppWorld). Nhánh "H0 với mức suy nghĩ cao hơn" trong bộ test chung (§41) trả lời phần token.
- Code `scripts/sham_same_pop.py` (`race_hyper`, `cost_x_var`), kiểm `tests/test_sham_same_pop.py`, số liệu
  `results/sham/samepop_r17.json`.

### 43f. Ba hướng nâng số sửa đổi có ích (phản biện vòng 18)

Trong bộ trộn, 2 vòng đầu B4 chấm 10 sửa đổi: 3 có lợi, 3 không tác dụng (chạm 0,4–7% lượt), 3 chưa kết luận được (chạm
87–100% lượt), 1 làm hỏng bài đang giải được. Ba hướng gửi Gemini, Gemini xếp hạng:

- **B (xếp đầu): cho người viết sửa đổi biết vì sao sửa đổi chỉ chạm vài lượt.**
  - Pipeline đã có một nửa: khi sửa đổi không đổi gì, nó phát lại vài lượt đã lưu dưới sửa đổi và báo hàm nào không được
    gọi, dòng nào không chạy (`line_trace`).
  - Khi sửa đổi chạm quá ít lượt, pipeline mới chỉ báo con số ("đổi 1 trong 259 lượt, trong khi điều kiện đúng ở 60 lần
    gọi").
  - Bước tiếp, ghi thành I-51: chạy cùng phép dò dòng đó trên đúng các lượt mà điều kiện đúng nhưng yêu cầu gửi model
    không đổi. Không tốn lần gọi model nào.
  - Gemini cảnh báo: nếu chỉ đòi "chạm đủ X%", người viết sẽ chèn chữ thừa cho yêu cầu khác đi. Phải báo nguyên nhân, không
    báo chỉ tiêu.
- **A (xếp hai): học lại điều kiện từ kết quả nhánh rẽ.** Với sửa đổi rộng mà chưa kết luận hoặc có hại, tìm điều kiện ngắn
  trên đặc trưng của lượt chạy tách chỗ sửa đổi thắng khỏi chỗ nó thua. Học trên nửa số lượt đã lưu, rồi chấm sửa đổi đã
  thu hẹp bằng nhánh rẽ mới trên nửa còn lại. Ghi thành I-52.
  - Điều kiện của Gemini: nửa học cần ≥ 8 điểm rẽ thắng và ≥ 8 điểm thua, trải trên ≥ 4 bài mỗi bên. Nửa chấm phải dùng
    nhánh rẽ mới, không dùng lại nhánh cũ.
  - Đếm trên toàn bộ bản ghi FEC đã lưu: chỉ 1 sửa đổi khác nhau đạt ngưỡng (AppWorld; chính sửa đổi đổi dấu ở §42, thắng
    ở 20 điểm rẽ, thua ở 65). 0/13 sửa đổi TB2, 0/3 BCP. Hướng này đúng nhưng hiếm khi dùng được. Đây cũng là bản theo điểm
    rẽ của ý "chọn theo nhóm bài" (I-42c): điều kiện viết bằng đặc trưng của lượt chạy, không cần biết bài nào.
- **C (loại): gộp các sửa đổi nhỏ rồi chấm một lần.** Sửa đổi nhỏ chấm riêng đã đủ nhạy (0,81–0,95). Gộp thì một sửa đổi
  tốt có thể che một sửa đổi xấu.
- Công trình gần Gemini nêu, đã tra:
  - Có thật và đúng mô tả:
    - Causal Trees (Athey & Imbens, PNAS 2016): chia mẫu học/chấm để tìm nhóm có tác dụng khác nhau.
    - Policy Learning (Athey & Wager, Econometrica 2021); Kitagawa & Tetenov (Econometrica 2018).
    - Nopol (Xuan và cộng sự, IEEE TSE): tổng hợp điều kiện if từ lượt chạy qua/trượt.
    - VERGE-Mem (arXiv 2612.27839, 12/2026): học khi nào can thiệp bằng bộ nhớ, so với hành động không có bộ nhớ, kiểm
      bằng phát lại có ghép cặp.
    - CORA (arXiv 2612.07560, 12/2026): tác tử sửa lỗi học từ các lượt rẽ có ghép cặp, từ cùng một trạng thái phục hồi.
  - Gemini mô tả sai: "CPL (9/2026)". Bài có thật là Conformal Policy Learning (arXiv 2609.17296), về gán điều trị bằng
    p-value conformal, không về tác tử.
  - Gần nữa: Policy-Constrained Causal Repair for Tool-Using Agents (arXiv 2612.00565).
  - Khác biệt của B4: sửa đổi là code của harness, không phải một model can thiệp lúc chạy; mỗi sửa đổi được chấm bằng phép
    kiểm chính xác trên nhánh rẽ từ chỗ yêu cầu bắt đầu khác.

### 43g. Bên đối chứng của phép kiểm chính xác, và cách thử ý "chuyên gia" (phản biện vòng 19)

- **Không tính kết quả của lượt đã lưu vào bên đối chứng nữa; chỉ dùng nhánh đối chứng mới rẽ.** Gemini đề nghị, nhận, nhưng
  không nhận lý do Gemini đưa ra.
  - Lý do Gemini: người viết sửa đổi nhắm vào lượt hỏng, nên lượt đã lưu bị kéo về "không giải". Ở B4 lý do này không đúng.
    Sửa đổi được viết từ lỗi trên train, còn FEC rẽ từ lượt val. Sửa đổi có chạm một lượt hay không chỉ phụ thuộc phần lượt
    trước điểm rẽ.
  - Lý do thật để bỏ:
    - Các lượt val đã lưu là lượt harness hiện tại thắng khi được chọn.
    - Sau một lần nhận sửa đổi, một phần lượt đã lưu là nhánh rẽ được kế thừa (I-23), vốn được giữ vì sửa đổi làm tốt ở đó.
    - Cả hai đẩy bên đối chứng lên. Kiểm "làm hỏng" khi đó dễ bác nhầm sửa đổi tốt.
  - Ngoại lệ: điểm rẽ sau câu trả lời cuối của lượt đã lưu. Ở đó kết quả của harness hiện tại là chắc chắn và là đối chứng
    duy nhất, nên vẫn giữ.
  - Cờ `B4_FEC_SAVED=1` để tính lại như cũ.
- **Dùng chung nhánh đối chứng giữa các sửa đổi rẽ ở cùng chỗ.** Đo trên bản ghi đã lưu, theo (vòng, lượt, lần gọi):
  - AppWorld: 70% điểm rẽ có ≥ 2 sửa đổi rẽ cùng chỗ (476 điểm có 2 sửa đổi, 148 điểm có 3, 270 điểm chỉ có 1);
  - TB2: 58%;
  - BCP: 0%.
  - Gemini đề nghị chia theo kiểu Dunnett: số nhánh đối chứng chung ≈ √m × số nhánh mỗi sửa đổi, với m là số sửa đổi rẽ ở
    điểm đó. Phép kiểm vẫn chính xác, vì m biết trước từ phát lại khô, không nhìn kết quả.
  - Ghi thành I-49b, cài sau.
- **Không thêm nhánh đối chứng có điều kiện** ("chỉ rẽ thêm ở chỗ nhánh sửa và đối chứng khác nhau"). Gộp hai đợt làm phép
  kiểm sai, trừ khi mỗi đợt là một tầng riêng. Lợi cũng nhỏ (§43c).
- **Ý "chuyên gia" của người dùng (một sửa đổi giúp nhóm bài này, hại nhóm khác).**
  - Gemini: dạng theo điểm rẽ (I-52) mới hơn, nhưng gần như chưa có dữ liệu để dùng (1/28 sửa đổi). Dạng ghép theo nhóm bài
    (I-42c) dễ bảo vệ hơn ngay bây giờ.
  - Thí nghiệm quyết định: trên bộ test chung, so ba nhánh với cùng các lượt chạy:
    - thân F;
    - F + sửa đổi có cổng;
    - F + cùng sửa đổi đó bật cho mọi bài.
  - Hơn F thì không phải học vẹt. Hơn bản bật cho mọi bài, nhất là ở phần bài cổng tắt, thì cổng đang chặn tác hại thật.
  - Thiết kế §41 đã có đúng ba nhánh này (I-42c, nhánh "bật cho mọi bài", và B4). Giữ nguyên.

### 43h. Bước nào trong B4 thật sự sinh ra phần được giữ (phản biện vòng 20; đếm từ log đã lưu, không nhìn test)

Gemini vòng 20 đề nghị rút B4 còn 4 bước:
1. đề xuất sửa đổi và phát lại khô, có dò dòng code;
2. một phép kiểm chính xác bằng nhánh rẽ (I-49), thay cho sàng trên train, FEC và đua cả lượt;
3. nhận sửa đổi;
4. tỉa bằng chính phép kiểm đó.

Gemini cũng đề nghị cắt bước "chữ ký lỗi + định vị bước quyết định (MCV)" nếu nó sinh ra dưới 25–40% phần được giữ sau cùng. Để
xét đề nghị này, tôi đếm từ log vòng của 4 lượt B4 đã chạy xong (bản cuối của mỗi dòng). Chỉ dùng quyết định trên train/val.

| | AppWorld (v8i) | BCP (v8) | TB2 (v8j) | TB2 (v9) |
|---|---|---|---|---|
| Vòng chính: số sửa đổi đề xuất | 20 | 18 | 10 | 11 |
| — không dựng được / code chết | 5 | 3 | 0 | 0 |
| — không tác dụng / không thử được | 0 | 7 | 5 | 9 |
| — chưa kết luận / có hại / bác | 12 | 4 | 3 | 1 |
| — qua sàng train, không qua val | 2 | 2 | 1 | 1 |
| — được nhận | 1 | 2 | 1 | 0 |
| Đấu loại cuối (bài học + quy trình, sửa đổi còn lại): chọn harness mới? | có | có | không | không |
| Bước chữ ký lỗi: dựng / FEC chấm / FEC nhận / được nhận | 8 / 3 / 2 / 1 | 7 / 0 / 0 / 0 | 8 / 4 / 0 / 0 | 10 / 8 / 0 / 0 |
| Tỉa: số phần thử bỏ / số phần bỏ | 4 / 0 | 6 / ? | 1 / 0 | 0 / 0 |
| Phần trong harness cuối | 2 | 3 | 1 | 0 |

Phần token sống (bỏ token phát lại) tính trên mọi bản ghi B4 của từng bộ bài, không kể lượt test:

| | AppWorld | BCP | TB2 |
|---|---|---|---|
| Sàng trên train | 22% | 35% | 13% |
| FEC (nhánh sửa + nhánh đối chứng) | 24% | 1% | 19% |
| Đấu loại cuối | 25% | 12% | 21% |
| Bước chữ ký lỗi (gồm MCV) | 12% | 6% | 38% |

- **Bước chữ ký lỗi.** Ở AppWorld nó sinh 1 trong 2 phần của harness cuối. Phần đó (l1a2 + l1b2) đã qua kiểm lại trên lượt val
  mới: 0,967 so với 0,909, trên 60 lượt. Ở TB2 nó tốn 38% token mà không nhận gì. Theo luật của Gemini thì giữ ở AppWorld,
  cắt ở TB2.
  - Đề xuất: không để nó là một giai đoạn riêng. Gộp "định vị bước lỗi" vào bước đề xuất, cho mọi sửa đổi cùng đi qua một
    cổng chấm.
- **Đấu loại cuối không thừa.** Nó chọn harness mới ở 2/4 lượt (bài học + quy trình ở AppWorld; một tổ hợp sửa đổi ở BCP).
  - Phần lớn sửa đổi của nó (bài học trong lời dặn hệ thống) rẽ ngay từ lần gọi đầu. Theo §43e đó là chỗ duy nhất chạy lại
    cả lượt có thể thắng nhánh rẽ.
  - Đề xuất: giữ nó như một nguồn đề xuất ("bài học, quy trình"), chấm bằng cùng phép kiểm chính xác, mỗi bài một tầng.
- **Tỉa:** đã thử bỏ 11 phần ở AppWorld và TB2, không bỏ phần nào. Rẻ, giữ ở cuối.
- **Sàng trên train:** từ log không biết được nó có bỏ sót sửa đổi tốt hay không (sửa đổi bị sàng loại không được chấm trên
  val). Cách kiểm: một lượt sau cho mọi sửa đổi qua thẳng phép kiểm I-49 và so số được nhận.
- **Phát lại trên log cũ:** nếu chỉ có 1 đối chứng mỗi điểm rẽ, phép kiểm chính xác đã chặn l1a ở AppWorld v8g (p = 0,066 với
  3 sửa đổi). Bản sau của nó (l1a2, v8i) qua với p < 0,001 và được kiểm lại trên lượt mới. Đây thêm một lý do cần 4 nhánh đối
  chứng mỗi điểm rẽ.
- Kết luận cho lượt sau (thay đổi pipeline, không chạm harness), cần thử trước khi tuyên bố gì:
  - B4 gọn gồm: đề xuất (sửa đổi thường, sửa đổi theo chữ ký lỗi, bài học/quy trình) → phát lại khô và dò dòng → một phép
    kiểm chính xác (I-49 + đối chứng chung) → nhận → tỉa.
  - So với B4 hiện tại ở cùng ngân sách.

### 43i. Gom chung hay tách phép kiểm; cách làm TB2 thử được; thí nghiệm nhỏ nhất cho B4 gọn (phản biện vòng 21)

- **Bài học (rẽ từ lần gọi đầu) và sửa đổi giữa lượt, chung một họ Holm?** Gemini: vẫn đúng về mặt thống kê, vì cả hai đều
  cho p chính xác. Nhưng có hai chỗ hỏng:
  - Bài học yếu hơn (chạy lại cả lượt; §43e: 0,26–0,40 so với 0,56–0,94). Gom chung, m lớn hơn thì bài học bị đòi mức α/m khắt
    khe hơn. Tách hai họ, mỗi họ α = 0,10, thì sai lầm cả vòng lên 1 − 0,9² ≈ 0,19.
  - Bài học đổi mọi lượt từ bước 0, nên dấu vết rẽ đã đo của sửa đổi giữa lượt nhận cùng vòng không còn đúng.
  - Cách làm: bài học có vòng riêng (như đấu loại cuối hiện nay), chung một họ Holm ở mức α. Nếu buộc phải cùng vòng thì chia
    α/2 + α/2. Không bao giờ ghép bài học với sửa đổi giữa lượt mà không phát lại khô lại.
  - Ta nhận. Đấu loại cuối hiện đã là vòng riêng, nên B4 gọn giữ thứ tự đó.
- **TB2 (10 bài val): vì sao 5/10 và 9/11 sửa đổi "không thử được"?** Gemini thấy hai chỗ nghẽn:
  - Ít lượt val đã lưu của harness đang giữ. Thêm 6–8 lượt (60–80 lượt chạy, dùng lại mọi vòng) thì số lượt sửa đổi chạm tới
    tăng 3–4 lần. Lưu ý của Gemini: vẫn chỉ 10 bài, nên giữ m nhỏ mỗi vòng. → I-54.
  - Điều kiện của sửa đổi quá hẹp. Thêm lượt val không cứu được trường hợp này. Cần sàn offline: sửa đổi phải đổi yêu cầu gửi
    model trên ≥ 3 bài train khác nhau thì mới được thử trên val. Không tốn lượt chạy mới. → I-53.
- **Thí nghiệm nhỏ nhất để nói "B4 gọn ≥ B4 hiện tại"** (bản nháp đăng ký trước, chưa chạy):
  - Mỗi benchmark một lượt tối ưu. Cùng H0, cùng chia train/val/test. Token tối ưu của B4 gọn ≤ 1,0× token đã ghi của B4 hiện
    tại; lưu bản giữa chừng ở 0,5×.
  - Chấm test: B4 gọn, B4 hiện tại (harness cuối đã lưu) và H0 chạy xen kẽ trong cùng một đợt, 5 lượt mỗi bài. Không so lượt
    mới với lượt cũ.
  - Chỉ số chính: tỉ lệ giải trung bình đều ba benchmark; kiểm đảo dấu theo bài, có ghép cặp.
  - Qua nếu: B4 gọn hơn H0 (p < 0,05 hai phía) **và** không kém B4 hiện tại (cận dưới khoảng tin cậy 95% của hiệu ≥ −2 điểm,
    ước lượng ≥ −1 điểm).
  - Chỉ số phụ: hiệu theo từng benchmark, tỉ lệ token tối ưu, token chạy mỗi bài.

### 43j. Bài đã có làm gần giống B4 (ASSAY, Shepherd), và so luật nhận của ASSAY với phép kiểm của mình (2026-12-19)

**Bài đã có** (đã đọc bài gốc, không dựa vào Gemini):
- **Shepherd** (arXiv 2605.10913, 5/2026). Bước "Counterfactual Replay Optimization" rẽ nhánh từ chỗ đầu tiên sửa đổi tác
  động rồi chạy lại phần sau. Nhận nếu bản mới hơn bản cũ trên bộ "fix + guard". Không có phép kiểm thống kê.
- **ASSAY** (arXiv 2612.17171, 10/12/2026):
  - Sửa đổi = điều kiện `detect(view)` + hành động, do chính model chạy viết từ cặp lượt trượt / lượt giải tách nhau ở một
    nút của cây tiền tố. Sửa đổi phải kích hoạt ở lượt trượt và không kích hoạt ở lượt giải.
  - Phát lại khô để sàng, bỏ 85–88% sửa đổi.
  - Thử tại chỗ: rẽ nhánh ở chỗ điều kiện đúng lần đầu, ≤ 20 chỗ × 2 cặp có/không.
  - Cổng nhận trên bài giữ riêng: một chỗ mỗi bài, một cặp. Nhận nếu Pr[Bin(n10 + n01 + 1, ½) ≤ n10] ≥ 0,9, lợi trung bình
    > 0 và n ≥ 4. Chạy theo lô 5, kế hoạch 20, dừng sớm theo dự báo, kéo dài tới 120. Không hiệu chỉnh khi thử nhiều sửa đổi.
  - Chính bài viết: luật này "không kiểm soát tỉ lệ sai lầm". Nó nhận 6/11 sửa đổi không có tác dụng trên test.
  - Kết quả: hơn baseline tiến hoá mạnh nhất 5,6 điểm, cùng số lượt chạy, trên WebShop, ScienceWorld, AppWorld, GAIA2.
- **SIREN** (arXiv 2605.05973): sửa "lời nguyền người thắng" bằng cách chia đi chia lại bộ chấm. Chỉ áp cho tìm prompt.
- **Rethinking harness evolution** (arXiv 2607.12227): trên Terminal-Bench 2.1, tiến hoá harness không hơn chạy song song
  nhiều lần; harness ban đầu và harness tiến hoá hoà nhau trên test giữ riêng.
- Hệ quả: phần "sửa đổi điều kiện → hành động viết từ lượt trượt + phát lại khô + rẽ nhánh ở chỗ khác đầu tiên" của B4
  **không còn mới**.

**So luật nhận trên cùng mô phỏng** (`scripts/sham_same_pop.py`, 11 sửa đổi AppWorld thật, 1000 lần; α = 0,10 một phía
chia cho K sửa đổi chấm cùng lúc; 4 nhánh sửa + 4 nhánh đối chứng mỗi điểm rẽ, trừ cổng ASSAY;
`results/sham/samepop_r22.json`):

| Tình huống | Phép kiểm chính xác (I-49) | Luật ASSAY, cùng số lượt với mình | Cổng ASSAY như bài (~20 cặp) | Kiểm dừng-sớm-vẫn-đúng (e-process) |
|---|---|---|---|---|
| Không tác dụng, 1 sửa đổi | 0,063 | 0,090 | 0,014 | 0,020 |
| Không tác dụng, 8 sửa đổi (nhận nhầm ≥ 1) | **0,052** | **0,521** | 0,098 | 0,007 |
| +2 điểm, 1 sửa đổi | 0,720 | 0,759 | **0,189** | 0,456 |
| +5 điểm (7 sửa đổi rộng) | 0,996 | 0,997 | 0,167 | 0,964 (dùng 41% số cặp) |
| Có hại −2 điểm (giúp chỗ hay trượt, hại chỗ hay giải) | 0,003 | 0,003 | 0,030 | 0,032 |
| Lợi theo bài, trung bình 0 (mạnh, 8 nhánh) | 0,238 | 0,257 | 0,017 | 0,195 |

- Cùng số lượt chạy, khác biệt chính là **thử nhiều sửa đổi cùng lúc**. Với 8 sửa đổi vô tác dụng, luật ASSAY nhận nhầm ít
  nhất một cái 52% số lần; phép kiểm của mình 5%.
- Cổng ASSAY như trong bài ít nhận nhầm vì quá ít cặp. Nó gần như không thấy sửa đổi +2 điểm (19%; sửa đổi rộng chỉ 5%).
- Lấy một chỗ mỗi bài trước (ASSAY) giúp chống "lợi riêng vài bài" (0,017), nhưng độ nhạy rất thấp.
- E-process: dừng sớm chỉ có lợi khi hiệu lớn (+5 điểm). Ở +2 điểm, độ nhạy tụt từ 0,72 xuống 0,46. Bản này không dùng.
- Giới hạn của so sánh:
  - Đây là mô phỏng trên dấu vết sửa đổi của AppWorld.
  - Cổng ASSAY bỏ bước dừng sớm theo dự báo.
  - Bộ val cố định, không có "bài dự trữ" như ASSAY.

### 43k. Phần nào của B4 còn mới sau ASSAY (phản biện vòng 22)

- **Xếp hạng của Gemini** (mạnh → yếu):
  1. Phép kiểm chính xác có kiểm soát sai lầm khi chấm nhiều sửa đổi, đối chứng mới, chặn sửa đổi có hại (I-49). Nó lấp đúng
     chỗ ASSAY tự nhận là thiếu.
  2. Một harness chung cho ba benchmark, với phần chỉ bật cho một nhóm bài (ý của người dùng, I-42c). Chỉ giữ hạng này nếu
     trên test thắng cả F và F + sửa đổi bật cho mọi bài. Nếu không nhóm nào qua thì tụt xuống cuối.
  3. Chọn "nhánh rẽ hay chạy lại cả lượt" theo độ lệch ở cùng ngân sách, gộp bài học vào cùng một cổng chấm.
  4. Mô phỏng cùng quần thể: bằng chứng chẩn đoán tốt, không phải thuật toán.
  5. Kế thừa lượt chạy và tỉa: chỉ là phần nối (tỉa bỏ 0/11 phần).
- **Luận điểm một câu** (Gemini, ta sửa cho đúng số): cùng ngân sách, luật của ASSAY nhận nhầm ít nhất một trong 8 sửa đổi vô
  tác dụng 52% số lần, còn cổng chính xác của ta 5%. Cổng ASSAY như trong bài chỉ thấy 5% sửa đổi rộng +2 điểm; cổng của ta
  thấy 62%.
- **Thí nghiệm quyết định:** giữ nguyên bước đề xuất và kho sửa đổi. Chấm bằng cổng ASSAY (bản như bài và bản cùng ngân sách)
  và bằng cổng chính xác, cùng tổng số lượt chạy. So tỉ lệ giải trên test, và tỉ lệ sửa đổi được nhận mà lợi còn giữ trên test.
  - Có thể làm phần lớn offline: dùng bản ghi FEC đã lưu (như `scripts/i49_replay.py`) cho phần "được nhận". Phần test cần
    chạy thật.
- **Bẫy "lợi riêng vài bài":** Gemini đề xuất lấy phép kiểm chính xác (Holm theo K) **và** phép đảo dấu theo bài, chỉ trên
  các bài sửa đổi chạm tới, ở mức α = 0,10 không chia. Phép theo bài chỉ áp khi ≥ 6 bài bị chạm. Bản ghép ở vòng 17 tụt
  độ nhạy (0,40 ở K = 8) vì chia α cho cả hai phép và tính cả bài không bị chạm (giá trị 0). Đang thử trên mô phỏng (§43l).
- **E-process:** bỏ. Gemini: mất 10–15 điểm độ nhạy là bản chất của kiểm liên tục. Số nhánh mỗi điểm rẽ của ta ít và cố
  định, nên dừng sớm gần như không được gì. Nếu muốn dừng sớm cho sửa đổi rộng thì dùng 2 lần nhìn kiểu O'Brien–Fleming
  (0,01 ở nửa số điểm rẽ, 0,095 ở cuối).

### 43l. Thử đề xuất vòng 22: phép kiểm chính xác + kiểm theo bài trên các bài bị chạm (I-49c), và đối chiếu trên log thật

Mô phỏng như §43j (1000 lần, 11 sửa đổi AppWorld), `results/sham/samepop_r22.json` cập nhật:

| Tình huống | Chính xác (I-49) | + kiểm theo bài bị chạm, α 0,10 không chia, khi ≥ 6 bài (I-49c) | Bản ghép vòng 17 (chia α cho cả hai, tính cả bài không chạm) |
|---|---|---|---|
| Không tác dụng, 1 / 8 sửa đổi | 0,063 / 0,052 | 0,053 / 0,052 | 0,052 / 0,022 |
| +2 điểm, 1 sửa đổi | 0,720 | 0,656 | 0,611 |
| +2 điểm, 8 sửa đổi | 0,922 | **0,922** | 0,400 |
| Lợi theo bài trung bình 0, mạnh, 4 / 8 nhánh | 0,163 / 0,238 | 0,101 / 0,141 | 0,086 / 0,101 |
| — riêng sửa đổi rộng (23–27 bài), 8 nhánh | 0,243 | **0,090** | 0,100 |
| — riêng sửa đổi nhỏ (4 bài), 8 nhánh | 0,230 | 0,230 (không áp được) | 0,103 |

- I-49c giữ độ nhạy khi chấm nhiều sửa đổi. Với sửa đổi rộng, nó cắt "lợi riêng vài bài" từ 24% xuống 9%.
- Cái giá: với 1 sửa đổi rộng +2 điểm, độ nhạy giảm từ 0,62 xuống 0,52.
- Sửa đổi nhỏ (< 6 bài) không có phép theo bài nào đủ mạnh. Với chúng: giữ ≤ 4 nhánh mỗi bên (0,14 thay vì 0,23), dựa vào
  chặn có hại và test.
- Đã cài trên nhánh `claude-2/i49-exact` (cục bộ; patch trong `patches/i49-exact/`):
  - Cờ: `B4_FEC_TASKGATE=1`, `B4_FEC_TASK_MIN=6`, tắt mặc định.
  - Hàm mới trong `b4_fec`: `task_diffs`, `flip_tail` (chính xác tới 16 bài, Monte Carlo khi nhiều hơn).
  - `select_exact` thêm `task_alpha` và trả `task_blocked`.
  - 13 kiểm `tests/test_b4_fec.py` qua; 56 kiểm cùng nhóm qua.

**Đối chiếu trên bản ghi FEC thật** (offline, chỉ đếm; sửa đổi trùng giữa các file chỉ tính một lần):

| | AppWorld (12 sửa đổi) | TB2 (12) | BCP (3) |
|---|---|---|---|
| Phép z (cũ) nhận | 3 | 0 | 0 |
| Chính xác nhận / chặn có hại | 1 / 1 | 0 / 0 | 0 / 0 |
| Luật ASSAY cùng số lượt nhận | 2 | 1 | 0 |
| Cổng ASSAY như bài nhận | 2 | 1 | 0 |

- Cả ba cổng đều nhận sửa đổi AppWorld duy nhất mà phép chính xác nhận. Sửa đổi này sau đó qua kiểm lại trên lượt mới
  (0,967 so với 0,909).
- Bốn sửa đổi chỉ cổng ASSAY nhận. Phép chính xác cho p = 0,5, 0,26, 0,21 và 0,038; cái cuối ở vòng có 9 sửa đổi, nên mức
  Holm là 0,011. Chưa biết sự thật về 4 sửa đổi này: chúng không được nhận nên không có lượt kiểm lại.
- Trên log thật, các cổng khác nhau ở 4/27 sửa đổi. Quá ít để phân xử. Muốn phân xử cần thí nghiệm "cùng kho sửa đổi, đổi
  cổng chấm" của §43k.

### 43m. Cách tăng số sửa đổi tốt: kiểm trên log cũ theo gợi ý vòng 23

**Gemini vòng 23:**
- Phân xử giữa các cổng chấm (§43k):
  - Chỉ chạy lại những sửa đổi mà các cổng bất đồng thì vẫn đúng, nếu dùng lượt mới hoàn toàn. Nhưng tập đó lệch về các sửa
    đổi sát ngưỡng.
  - Chạy lại cả lượt không đủ sức thấy +2–5 điểm trên 10–27 bài: cần khoảng 60 lượt mỗi bên, TB2 còn hơn 150.
  - Rẻ hơn: rẽ thêm 8–10 nhánh mới mỗi bên ở đúng các điểm rẽ của 4 sửa đổi bất đồng.
- Điều kiện "tương phản" của ASSAY: không chép luật cứng. Miễn trừ bài học (rẽ ở lần gọi đầu). Với sửa đổi giữa lượt, chỉ
  dùng để xếp hạng mềm, cộng một sàn lỏng loại sửa đổi "ngược".
- Thứ tự nên làm: (ii) sàn ≥ 3 bài train, rồi (iii) thêm lượt val cho TB2, rồi (i) xếp hạng tương phản. Kèm một phép kiểm
  offline cho từng cái.

**Kiểm offline** (`yield_offline.py` trong scratchpad; ghép bản ghi sàng train với nhãn kết quả trong log vòng, 25 lượt B4
đã lưu; sửa đổi lặp giữa các lượt chạy tiếp chỉ tính một lần, gần đúng; chỉ đếm):
- **Sàn ≥ 3 bài train (I-53):**
  - Trong khoảng 119 sửa đổi đã qua sàng train, chỉ 4 sửa đổi chạm < 3 bài (AppWorld 2, TB2 2). Không cái nào tốt.
  - Cả 8 sửa đổi tốt (được nhận) đều chạm ≥ 3 bài.
  - Kết luận: sàn an toàn và rẻ, nhưng gần như không tăng số sửa đổi tốt.
- **TB2 "không thử được" do thiếu lượt val, không do điều kiện hẹp:**
  - 12/15 sửa đổi TB2 đã sàng chạm 16–60% số lượt train (10–37 lượt, 8–26 bài), nhưng vẫn thiếu lượt val để thử
    (10 bài × 2 lượt).
  - Theo tiêu chí của Gemini (chạm ≥ 15% train thì do "xui" trên val), thêm lượt val đã lưu (I-54) mới là cách sửa chính
    cho TB2.
- **Điều kiện tương phản** (tỉ lệ lượt trượt trong số lượt train bị chạm, trừ tỉ lệ nền):
  - Mức tách sửa đổi tốt khỏi còn lại: BCP 0,96, AppWorld 0,66, chung 0,69.
  - TB2 0,14: sửa đổi tốt duy nhất của TB2 có tương phản âm.
  - Tiêu chí của Gemini ("≥ 0,65 và không loại sửa đổi nào từng được nhận") **không đạt** nếu dùng làm sàn cứng.
  - Chỉ có thể dùng làm thứ tự ưu tiên khi số sửa đổi được đưa lên val bị giới hạn (AppWorld, BCP). Không dùng cho TB2.
- **Thứ tự cho lượt sau:**
  1. I-54: thêm 6–8 lượt val đã lưu cho TB2.
  2. I-53: sàn ≥ 3 bài train, rẻ, giữ.
  3. Xếp hạng tương phản: tuỳ chọn, chỉ AppWorld/BCP.

### 43n. Phản biện vòng 24–25: thí nghiệm quyết định, luận điểm, ý của người dùng dưới phép kiểm chính xác, và đo hai đợt (I-55)

**Gemini vòng 24:**
- Thí nghiệm quyết định: làm cả hai.
  - Đổi cổng offline trên cùng bản ghi, rồi rẽ nhánh mới ở các sửa đổi mà các cổng bất đồng.
  - Chạy trọn pipeline cho mỗi cổng, cùng ngân sách, test chung.
  - Bỏ cách "chỉ vòng đầu".
- Luận điểm: tiến hoá harness là bài toán kiểm nhiều giả thuyết nối tiếp, và cổng nhận phải giữ được mức sai cho cả lượt.
- Ý của người dùng (bật sửa đổi theo nhóm bài):
  - Kiểm "toàn bộ" thất bại rồi kiểm lại "theo nhóm" ở cùng mức α là **sai**: mức sai tăng gấp đôi.
  - Cách đúng: chia α theo kiểu đồ thị (Bretz 2009), một phần cho toàn bộ, một phần cho theo nhóm, và chỉ chuyển α khi
    một phép kiểm **đã nhận**.

**Tôi kiểm lại vòng 24, và vòng 25 sửa theo:**
- Gemini viết "số sửa đổi vô ích trung bình ≤ Σα". Holm không cho điều đó (chỉ Bonferroni cho). Mô phỏng 200 nghìn lần:
  Holm, 2 giả thuyết, α = 0,1 cho trung bình 0,105.
  - Câu đúng là: xác suất harness cuối có ≥ 1 sửa đổi vô ích đi qua cổng ≤ Σ_r α_r.
  - Với α = 0,1 mỗi vòng và 2–4 vòng, cận đó là 0,2–0,4.
  - Câu này chỉ nói về đường qua cổng. Ba đường khác (đua cuối, giai đoạn chữ ký/bài học, sửa đổi ở lần gọi đầu) chưa được
    nó che.
- Gợi ý "gom lượt trượt theo dấu hiệu, lọc theo tương phản" của Gemini: pipeline đã gom theo dấu hiệu rồi. Lọc tương phản
  thì làm mất sửa đổi tốt duy nhất của TB2 (§43m).
- Dùng kết quả sàng train làm trọng số cho Holm (ý của tôi): trên 61 sửa đổi có cả hai số, hệ số Spearman giữa hiệu train
  và hiệu val chỉ 0,14, cùng dấu 31/55. **Bỏ**: tín hiệu trước val gần như toàn nhiễu.
- Ý của người dùng có chỗ dùng: trong lượt trộn, 7/10 sửa đổi đã sàng rẽ trên bài train của ≥ 2 benchmark.

**Gemini vòng 25:**
- Cam kết cho cả lượt: chia α cố định trước cho các vòng (ví dụ tổng 0,15 cho 3 vòng). Kiểu "kiếm lại α" không đáng làm
  khi mỗi vòng chỉ có 0–2 sửa đổi thật. Câu cam kết chỉ nói về điểm rẽ trên val, không nói về test.
- Muốn cam kết che cả harness cuối thì ba đường kia phải đi qua cùng cổng:
  - sửa đổi ở lần gọi đầu thì kiểm trên lượt val mới, lấy bài làm tầng;
  - đua cuối thì thay bằng phép kiểm chính xác theo bài.
- Tăng sức kiểm khi nhiễu lấn át: đứng đầu là **đo hai đợt**, bỏ sớm sửa đổi trông vô ích và dồn nhánh cho cái còn lại.
  Loại "gộp rồi tách" và "chỉ giữ 3 cái đứng đầu theo train".
- Bật theo nhóm: đừng chọn nhóm từ train (nhiễu). Kiểm cả 3 nhóm trên toàn bộ nhánh, Holm trong phần α dành cho nhóm. Chỉ
  dùng cho sửa đổi rộng hoặc sửa đổi ở lần gọi đầu.
- Ablation chỉ có 1 hạt giống mỗi bên: lấy kết quả chính là tỉ lệ sửa đổi được nhận mà có hiệu dương trên test, theo từng
  sửa đổi.

**Mô phỏng đo hai đợt** (`scripts/sham_twolook.py`, `results/sham/twolook_*.json`):
- Dựng một vòng có K sửa đổi trên mô hình cùng quần thể của §43l, 600 lần cho mỗi sửa đổi đã lưu. Một sửa đổi có hiệu thật,
  các sửa đổi kia không có (hoặc tất cả đều không có).
- Holm trên K. Chi phí tính bằng phần của F.
- Các cách:
  - **F**: 4 nhánh + 4 lượt đối chứng ở mỗi bước rẽ (cổng I-49 hiện tại).
  - **G** (đúng đề xuất của Gemini): đợt 1 là 2 + 2; bỏ sửa đổi có hiệu ≤ 0; sửa đổi còn lại thêm 2 + 2.
  - **G4**: như G, nhưng đợt 2 cố định 4 + 4.
  - **A**: đợt 2 chia phần ngân sách còn lại cho các sửa đổi còn lại, hai đợt ghép bằng tổ hợp chuẩn có trọng số định
    trước.
  - **P**: như A nhưng gộp thẳng hai đợt, không có bảo đảm.

| AppWorld, α = 0,1 | F | G | **G4** | A | P |
|---|---|---|---|---|---|
| Nhận nhầm, K = 4 / K = 8 (không sửa đổi nào có hiệu) | 0,052 / 0,045 | 0,051 / 0,049 | 0,058 / 0,059 | 0,037 / 0,033 | 0,056 / 0,054 |
| Nhận đúng +2 điểm, K = 4 / K = 8 | 0,505 / 0,427 | 0,497 / 0,412 | **0,642 / 0,568** | 0,553 / 0,506 | 0,617 / 0,566 |
| Nhận đúng +2 điểm ở α = 0,05 | 0,416 / 0,347 | 0,406 / 0,329 | **0,560 / 0,494** | 0,473 / 0,430 | 0,539 / 0,497 |
| Nhận đúng +5 điểm, K = 4 / K = 8 | 0,975 / 0,946 | 0,973 / 0,947 | 0,995 / 0,989 | 0,977 / 0,973 | 0,985 / 0,980 |
| Chi phí (+2 điểm, K = 4 / K = 8) | 1 / 1 | 0,77 / 0,74 | 1,04 / 0,98 | 0,96 / 0,97 | 0,96 / 0,97 |

- **TB2:** G4 cũng hơn F (+5 điểm: K = 4 thì 0,151 → 0,240; K = 8 thì 0,096 → 0,157). Nhưng cả hai vẫn thấp vì TB2 có ít
  lượt val; I-54 lo phần đó.
- **Đọc kết quả:**
  - G (đúng như Gemini đề xuất) chỉ tiết kiệm khoảng 25% nhánh, sức kiểm không đổi.
  - G4 cùng chi phí với F mà nhận đúng thêm khoảng 14 điểm phần trăm, nhận nhầm vẫn dưới α.
  - G4 ở α = 0,05 còn mạnh hơn F ở α = 0,1. Vậy chia α cho các vòng (để có cam kết cho cả lượt) không làm mất sức kiểm so
    với hiện nay.
  - G4 đúng về lý thuyết: đợt 2 cố định trước, chỉ phụ thuộc đợt 1 của chính sửa đổi đó; bỏ sớm chỉ làm bớt số lần nhận.
  - A cũng đúng nhưng yếu hơn G4. P không có bảo đảm.
- **Đã cài (I-55):** trên nhánh I-49, sau cờ `B4_FEC_LOOKS=2` (`B4_FEC_LOOK1=2`, `B4_FEC_LOOK2=4`), mặc định tắt.
  - Đối chứng đợt 1 dùng chung giữa các sửa đổi; đối chứng đợt 2 là của riêng sửa đổi đó.
  - Sửa đổi dừng ở đợt 1 vẫn được đếm trong Holm với p = 1.
  - Kiểm thử chạy cả luồng với lời gọi model giả. Toàn bộ 434 kiểm thử qua.

### 43o. Phản biện vòng 26: kiểm lỗ hổng của I-55, bài đã có, gộp mọi đường nhận vào một cổng

**Lưới cỡ đợt** (`twolook_grid.py` trong scratchpad, 500 lần cho mỗi sửa đổi đã lưu, AppWorld, +2 điểm, K = 4 / 8):

| Cách | Nhận đúng | Chi phí |
|---|---|---|
| F4 (hiện tại) | 0,50 / 0,40 | 1 |
| F6 (cố định 6 + 6) | 0,67 / 0,57 | 1,5 |
| 2 + 2 rồi 4 + 4 (I-55) | 0,65 / 0,56 | 0,98–1,04 |
| 1 + 1 rồi 6 + 6 | 0,62 / 0,56 | 0,90–0,99 |
| 2 + 2 rồi 6 + 6 | 0,73 / 0,66 | 1,22–1,31 |
| Cho hoà đi tiếp | như I-55 | +15% |

- I-55 đạt sức kiểm của F6 với 2/3 chi phí.
- Nhận nhầm luôn trong 0,04–0,07 (α = 0,1).

**Gemini vòng 26:**
- **Lỗ hổng:** Gemini không thấy. Lập luận "so với bản không dừng sớm" đúng cho cả ba điểm tôi lo:
  - đối chứng đợt 1 dùng chung;
  - cỡ tầng phụ thuộc đợt 1;
  - sửa đổi đã dừng vẫn góp đối chứng đợt 1.
- Hai điều không được phá:
  1. Không dùng chung đối chứng đợt 2 giữa các sửa đổi còn lại.
  2. Không nhận sớm ở đợt 1, và không đổi cỡ đợt 2 theo số sửa đổi còn lại (trừ khi ghép hai đợt bằng tổ hợp có trọng số
     định trước).
- **Bài đã có:**
  - Gần nhất là thiết kế nhiều nhánh nhiều đợt với dừng vì vô ích không ràng buộc (Royston và cộng sự 2003; Magirr, Jaki,
    Whitehead 2012).
  - Không phải "drop-the-losers" (Sampson & Sill 2005), vì mình bỏ từng nhánh theo ngưỡng 0 chứ không chỉ giữ nhánh tốt nhất.
  - Phía cấu hình thuật toán có F-Race và Successive Halving/Hyperband, nhưng không kiểm sai số kiểu này.
  - Phần mới khi áp vào harness: đối chứng dùng chung đúng tại trạng thái rẽ, phép kiểm chính xác có điều kiện, nhiều vòng
    nối tiếp với harness đang giữ thay đổi.
  - Gemini còn nêu một bản thảo trên OpenReview mà tôi chưa kiểm được nên không ghi.
- **Gộp các đường nhận còn lại:**
  - Sửa đổi ở lần gọi đầu (bài học, quy trình) phải chạy lại cả lượt.
    - Trên 70 bài val, để thấy +3 điểm với sức kiểm 0,6 cần khoảng 18 lượt mỗi bên (K = 1), quá đắt.
    - Với +5 điểm thì cần khoảng 6–11 lượt.
    - Hai đợt dùng được, lấy bài làm tầng.
  - Đua cuối: thay bằng phép kiểm chính xác theo bài với harness đang giữ thì không mất gì quan trọng.
  - Giai đoạn chữ ký lỗi: cho đi thẳng qua cổng nhánh rẽ. Dấu hiệu lỗi chỉ được học từ train.
- **Thí nghiệm kế tiếp (2 lượt trọn):**
  - Lượt 1: B4 gọn, mọi đường qua một cổng: I-49c + I-55 + α 0,05 mỗi vòng × 3 vòng + I-54.
  - Lượt 2: y hệt nhưng thay cổng bằng luật nhận của ASSAY, cùng ngân sách.
  - Test chung 232 bài × 3 lượt, xen kẽ, với H0 (thấp/vừa), B1, B2, B3.
  - Kết quả chính:
    1. B4 gọn so với baseline ngoài tốt nhất, theo tỉ lệ giải trung bình qua ba bộ;
    2. tỉ lệ sửa đổi được nhận mà có hiệu dương trên test, B4 gọn so với cổng ASSAY.

**Việc tôi nhận làm:**
- Đưa các đường còn lại vào cùng cổng, cài như một điều kiện thêm (giao): đua cuối, đua trong vòng, sửa bài học.
  - Mỗi quyết định nhận dựa trên lượt chạy trọn phải qua thêm phép kiểm chính xác theo bài (lượt của ứng viên so với lượt
    đối chứng dùng trong chính quyết định đó), Holm trên số ứng viên của quyết định đó.
  - Là phép giao, nó chỉ bớt số lần nhận, nên mức sai của mỗi đường ≤ α.
- Chưa làm: kiểm offline xem các lần đua cuối đã nhận trước đây có qua phép kiểm này không. Cần dựng lại lượt đối chứng của
  từng lần.

### 43p. Phản biện vòng 27: chia mức sai cho các quyết định trong một lượt; bài học ở lần gọi đầu

**Số mới đưa Gemini:**
- Sức kiểm của phép kiểm chính xác theo bài khi chạy lại cả lượt (`runs_power.py` trong scratchpad; 70 bài; cơ hội từng
  bài theo Beta(0,6; 0,6); α một phía 0,033), R lượt ứng viên và S lượt đối chứng mỗi bài:

| R, S | +3 điểm | +5 điểm | +10 điểm | Không có hiệu |
|---|---|---|---|---|
| 3, 3 | 0,12 | 0,26 | 0,78 | 0,03 |
| 3, 6 | 0,14 | 0,39 | 0,84 | 0,02 |
| 6, 6 | 0,24 | 0,54 | 0,96 | 0,03 |

- Vậy bài học/quy trình (rẽ từ lần gọi đầu) chỉ được nhận khi hiệu lớn (khoảng +10 điểm), trừ khi trả 6 lượt mỗi bài.
- Một lượt có nhiều quyết định nhận (vòng chính, vòng chữ ký, đấu loại cuối, sửa bài học). Nếu mỗi quyết định ở mức 0,1
  thì cận cho cả lượt vô nghĩa.

**Gemini vòng 27:**
- **Chia mức sai:**
  - Bớt quyết định trước: bỏ bước sửa bài học, gộp sửa đổi theo chữ ký lỗi vào vòng chính, chỉ một đấu loại cuối.
  - Ví dụ: vòng 1 = 0,05, vòng 2 = 0,05, đấu loại cuối = 0,05, cả lượt ≤ 0,15.
  - Không dùng FDR: mỗi lượt chỉ nhận 1–3 sửa đổi, một sửa đổi sai là 50%.
- **Bài học ở lần gọi đầu:**
  - Chọn một văn bản tốt nhất trên train, rồi kiểm một lần trên val với 6 lượt mỗi bên và hai đợt, ở α = 0,05.
  - Biến bài học thành "điều kiện → hành động" chỉ hợp với thói quen phản ứng giữa lượt, không hợp với lời khuyên lập kế
    hoạch ở bước đầu.
- **Giao hay thay:** Gemini muốn bỏ hẳn luật cũ (biên hiệu chỉnh null, xác nhận thêm), chỉ giữ cổng chính xác, phép phủ
  quyết có hại và phép kiểm theo bài.
- **Đối chứng của đấu loại cuối:** Gemini muốn dùng lượt mới của harness đang giữ, không dùng lượt đã lưu.
- **Tăng sửa đổi lớn:** một nửa đề xuất mỗi vòng là viết lại cả một thành phần, dựa trên tổng hợp mọi lượt trượt.

**Tôi kiểm lại:**
- **Đối chứng đã lưu không làm sai cổng.** Lượt đã lưu của harness đang giữ chỉ có thể lệch lên (các nhánh được thừa kế
  vì đã thắng), nên phép kiểm chỉ chặt hơn, không lỏng hơn. Đổi sang lượt mới thì tăng sức kiểm nhưng tốn thêm R × 70 lượt.
  Để làm lựa chọn, không phải sửa lỗi.
- **"Bỏ luật cũ" làm được bằng cờ, không cần code:** `B4_NULLCAL=0` (biên về 0), `B4_NULLCAL_CONFIRM=0`,
  `B4_BAKE_CONFIRM=0`, `B4_LESSON_REFINE=0`. Khi đó cổng chính xác gần như quyết định một mình.
- **"Viết lại cả thành phần" chưa có bằng chứng trên log.** Pipeline đã ép 3 kiểu cấu trúc mỗi vòng. Trên các sổ ghi vòng
  chính (bỏ trùng):
  - sửa đổi cấu trúc: 2 được nhận / 28 dựng được;
  - sửa đổi cục bộ: 2 / 24.

  Không khác nhau, nên chưa có lý do dồn về sửa đổi lớn.
- **Phân bổ cho lượt B4 gọn kế tiếp** (ghi trước, mỗi giá trị là một quyết định):
  - 2 vòng chính, mỗi vòng `B4_RUN_ALPHA`;
  - 1 vòng chữ ký, gồm họ FEC ở `B4_FEC_ALPHA` và họ đua ở `B4_RUN_ALPHA`;
  - 1 đấu loại cuối ở `B4_RUN_ALPHA`;
  - không sửa bài học.

  Tổng là 4 × RUN + 1 × FEC. Đặt cả hai bằng 0,03 thì cả lượt ≤ 0,15.

### 43q. Phản biện vòng 28: Gemini đóng vai người phản biện khó tính

- **Ba lý do dễ bị bác nhất** (theo Gemini, xếp theo khả năng bị nêu), kèm thí nghiệm trả lời:
  1. "Thống kê sách giáo khoa gắn vào ASSAY/Shepherd" → so cổng I-49c với cổng ASSAY trên cùng bộ đề xuất, cùng ngân sách.
     Đo tỉ lệ giải trên test, token test, và tỉ lệ sửa đổi được nhận mà lặp lại trên test.
  2. "Chưa có kết quả test, tốn token, chỉ một model mức suy nghĩ thấp" → test chung xen kẽ cả 3 bộ, có thêm H0 ở mức
     suy nghĩ cao hơn để vẽ đường "tốn thêm token thì được bao nhiêu". Pipeline phải nằm trên đường đó.
  3. "Bộ val nhỏ dùng lại nhiều lần, ít sửa đổi được nhận, nhóm bài chỉ là đoán benchmark" → kiểm từng sửa đổi được nhận
     trên 232 bài test.
- **Cam kết trên val so với test:**
  - Không cổng nào trên 10–30 bài val bảo đảm được test.
  - Cổng chỉ loại một kiểu hỏng chính: nhận sửa đổi chỉ do may rủi lượt chạy.
  - Con số người dùng cần: tỉ lệ sửa đổi được nhận có hiệu dương trên test, theo từng sửa đổi, kèm mức tụt lớn nhất và hệ
    số token.
- **Kiểm độc lập để khỏi bị nói "mô phỏng vòng vo":** chạy "sửa đổi giả" (placebo) thật trên hệ thống thật. Pipeline ép
  rẽ tại một lần gọi giữa lượt nhưng gửi đúng yêu cầu cũ, đi qua đúng đường code của nhánh sửa đổi. Rồi chấm bằng cổng
  I-49c và cổng ASSAY.
  - Không dùng sửa đổi "chỉ đổi khoảng trắng": đổi token có thể đổi hành vi thật.
- **Tên và câu tuyên bố** (gợi ý của Gemini):
  - Nay: "Controlling Multiple-Testing Error in Counterfactual Agent-Harness Optimization".
  - Nếu lượt sau thắng mọi baseline trên test: "Error-Controlled Counterfactual Optimization of LLM Agent Harnesses".

**Tôi đánh giá:**
- Kiểm bằng sửa đổi giả là ý có ích nhất vòng này, nhưng lý do không hẳn như Gemini nói. Về toán, nhánh giả và đối chứng
  đổi chỗ được cho nhau, nên phép kiểm đúng sẵn. Cái kiểm giả đo được là **sai lệch do cách chạy**:
  - Nhánh sửa đổi và đối chứng đi hai đường code khác nhau: `run_diff` với gốc sửa đổi, và `resample_at` với gốc đang giữ.
    Phần phát lại lời gọi phụ của I-27 cũng khác giữa hai đường.
  - Chúng còn chạy **lệch giờ**: nhánh của từng sửa đổi chạy trước, đối chứng chạy sau. Nếu máy chủ model trôi theo thời
    gian thì có sai lệch có hệ thống.
- Ghi vào backlog là I-57 PLACEBO. Cách sửa rẻ đi kèm: chạy xen kẽ nhánh và đối chứng.

### 43r. Phản biện vòng 29: kiểm A/A miễn phí, bỏ sửa đổi không thể qua khỏi số đếm, dồn bài sang val

**Số mới, không chạy model:**
- **Kiểm A/A trên đối chứng đã lưu** (`scripts/aa_controls.py` trên nhánh I-49; 8 lượt cũ AppWorld + TB2):
  - Lấy đối chứng mà một sửa đổi đã rút làm "sửa đổi giả", so với đối chứng mà các sửa đổi khác rút ở cùng lần gọi, vào
    giờ khác.
  - 24 sửa đổi, trung vị 30 tầng mỗi sửa đổi.

  | Mức p một phía | ≤ 0,05 | ≤ 0,1 | ≤ 0,2 | ≤ 0,5 |
  |---|---|---|---|---|
  | phía tăng | 1/24 | 1/24 | 1/24 | 8/24 |
  | phía giảm | 0/24 | 0/24 | 0/24 | 7/24 |

  - Không thấy trôi theo giờ giữa các đợt đối chứng. Phép kiểm thận trọng (nhiều tầng toàn giải hoặc toàn trượt).
  - Máy chủ model không trả lời từ bộ nhớ đệm: 0/795 lần gọi có ≥ 2 đối chứng trả về đúng cùng số token.
- **Thêm tầng từ bài train vào phép kiểm chính xác** (`scripts/sham_more_strata.py`, mô hình cùng quần thể; Holm, α 0,1):

  | AppWorld, +2 điểm | K = 4 | K = 8 | chi phí |
  |---|---|---|---|
  | val, 2+2 rồi 4+4 (I-55) | 0,64 | 0,56 | 1,0 |
  | val, 2+2 rồi 8+8 | 0,79 | 0,72 | 1,45–1,58 |
  | val + 0,5× bài mới, 2+2 rồi 4+4 | 0,80 | 0,73 | 1,50–1,60 |
  | val + 1× bài mới, 2+2 rồi 4+4 | 0,88 | 0,83 | 2,0–2,2 |

  - TB2 ở +5 điểm, K = 4: 0,23 / 0,38 / 0,35 / 0,49, cùng thứ tự.
  - Cùng chi phí thì thêm bài mới và thêm lượt rút ở bài cũ có sức kiểm gần bằng nhau. Nhận nhầm vẫn 0,04–0,08.

**Gemini nói (vòng 29):**
1. 8 sửa đổi giả không ước lượng được tỉ lệ nhận nhầm (0/8 cho khoảng tin cậy 95% là [0; 0,37]).
   - Nên gộp kiểm A/A ở trên với một kiểm sống nhỏ, nhắm đúng chỗ còn ngờ: nạp harness từ thư mục khác, và thứ tự chạy.
   - Chọn lần gọi có kết quả lẫn lộn để không phí nhánh.
   - Ghi trước hai thống kê: (a) hai phía, phép kiểm chính xác gộp mọi tầng của 8 sửa đổi giả: qua nếu p > 0,05 và
     |hiệu trung bình| ≤ 0,02; (b) hiệu giữa nhóm chạy xen kẽ và nhóm chạy tuần tự.
2. Chuyển mức α của quyết định đã nhận sang quyết định sau (Online Fallback, Tian & Ramdas, arXiv 1910.04900): không
   đáng vì chỉ có 4–5 quyết định và hiếm khi nhận.
   - ADDIS-Spending (bỏ qua p lớn) không dùng được. Gemini nói p của cổng hai đợt không "thận trọng đều" theo đúng nghĩa
     của bài báo.
   - Bỏ khỏi số đếm của Holm sửa đổi không thể qua, nếu biết trước khi rút: hợp lệ.
3. Thêm bài từ train chỉ là "làm val to hơn". Nói thẳng: đang để quá nhiều bài cho train (138 so với 70; TB2 chỉ 10 bài
   val). Quy tắc nên là:
   - để khoảng 50–60% bài ngoài test cho đề xuất;
   - phần còn lại cho val, mỗi bộ ≥ 20 bài.
   Gemini cũng không đồng ý với kết luận "cùng chi phí thì như nhau" của tôi. Khi hiệu đổi dấu giữa các bài, rút thêm ở
   bài cũ làm lỗi "giả lặp" nặng hơn, còn thêm bài mới làm nó nhẹ đi.

**Tôi kiểm lại:**
- **Gemini sai ở con số về ADDIS.**
  - Mô phỏng cổng hai đợt khi sửa đổi không có hiệu cho P(p ≤ 0,05 | p ≤ 0,5) = 0,084 trên AppWorld và 0,084 trên TB2,
    dưới mức 0,1 mà điều kiện cần.
  - Con số 0,13 của Gemini là tự đặt ra.
  - Vẫn không dùng ADDIS, vì hai lý do khác: nó cần các p độc lập, mà đối chứng đợt 1 dùng chung giữa các sửa đổi; và lợi
    rất nhỏ khi chỉ có 4–5 quyết định.
- **Gemini đúng về giả lặp** (`scripts/sham_het_strata.py`, mỗi sửa đổi một mình, α 0,1). Kịch bản: hiệu mỗi bài đổi dấu
  ngẫu nhiên, trung bình trên bài mới bằng 0, nên mọi lần nhận đều là nhận nhầm. Mỗi ô ghi: chỉ phép kiểm chính xác / thêm
  phép kiểm theo bài I-49c.

  | | val 2+2 rồi 4+4 | val 2+2 rồi 8+8 | val + 0,5× bài mới, 4+4 | val + 1× bài mới, 4+4 |
  |---|---|---|---|---|
  | AppWorld, hiệu đổi dấu c = 1 | 0,195 / 0,119 | 0,242 / 0,148 | 0,190 / **0,068** | 0,210 / 0,079 |
  | AppWorld, +2 điểm thật | 0,80 / 0,73 | 0,86 / 0,82 | 0,90 / 0,81 | 0,95 / 0,93 |
  | TB2, hiệu đổi dấu c = 1 | 0,188 / 0,064 | 0,204 / 0,079 | 0,176 / 0,065 | 0,189 / 0,073 |
  | TB2, +2 điểm thật | 0,16 / 0,11 | 0,20 / 0,15 | 0,21 / 0,17 | 0,27 / 0,23 |

  Cùng chi phí, khoảng 1,5:
  - Thêm bài mới giữ sức kiểm như rút thêm.
  - Khi có kèm phép kiểm theo bài, nhận nhầm kiểu này còn một nửa trên AppWorld (0,068 so với 0,148).
  - Vậy thêm lượt chạy thì nên dùng cho bài val mới, không rút thêm ở bài cũ.
- **Đã cài I-58 FLOOR** trên nhánh I-49 (`B4_FEC_FLOOR=1`, mặc định tắt):
  - Trước khi rút, tính p nhỏ nhất mà các tầng của một sửa đổi có thể cho (mọi nhánh giải, mọi đối chứng trượt), từ số
    lượt dự định, không dùng kết quả nào.
  - Nếu p đó > α thì không rẽ nhánh sửa đổi này và bỏ nó khỏi số đếm của Holm.
  - Ví dụ: sửa đổi không chạm lần gọi nào; hoặc chỉ chạm một lượt ở bước cuối (p nhỏ nhất 1/7).
  - Có 2 kiểm thử mới; 439 kiểm thử qua.
  - Chưa đo được lợi trên log cũ, vì log cũ không ghi sửa đổi được chấm mà không chạm lượt nào.
- Ghi vào backlog: I-57 sửa lại theo đề nghị của Gemini; I-58 FLOOR; I-59 SPLIT (chia lại bài giữa đề xuất và val, chờ
  người dùng đồng ý vì đổi cách chia so với các baseline).

### 43s. Phản biện vòng 30: chia lại bài, số lượt test cần có, ghép các sửa đổi đã qua

**Kiểm thêm sau vòng 29:**
- I-58 hầu như không có tác dụng trên log cũ: 26 sửa đổi được chấm trong 11 giai đoạn chữ ký lỗi, cả 26 đều chạm ≥ 3 lượt.
  Nó chỉ là van an toàn.
- **Sai khác nhỏ nhất thấy được trên test.**
  - Ước lượng từ độ dao động giữa các lượt của H0 trên chính các bài train và val (không dùng test). Ghép cặp theo bài,
    trung bình đều 3 benchmark, mức 0,05 hai phía, sức kiểm 80%.

  | Số lượt test mỗi bài | Sai số chuẩn | Sai khác nhỏ nhất thấy được |
  |---|---|---|
  | 3 cho cả ba bộ | 1,8 điểm | 5,0 điểm |
  | 5 cho cả ba bộ | 1,4 điểm | 3,9 điểm |
  | 3, riêng TB2 10 | 1,3 điểm | 3,7 điểm |
  | 5, riêng TB2 10 | 1,1 điểm | 3,2 điểm |
  | 10 cho cả ba bộ | 1,0 điểm | 2,7 điểm |

  - TB2 chỉ có 33 bài test nhưng chiếm 1/3 trọng số, nên nó làm phần lớn sai số.

**Gemini nói (vòng 30):**
1. Mọi phương pháp tự chia cùng 208 bài ngoài test và cùng được thử trên 232 bài test cố định: cách làm này bảo vệ được.
   Nhưng nên:
   - chạy lại B3 với cách chia mới (B3 chọn trên val, nên có thể được lợi);
   - báo riêng kết quả AppWorld + BCP, vì hai bộ này giữ nguyên cách chia.
2. Gemini tự sửa quy tắc vòng 29. Mỗi benchmark cần ≥ 15 bài train mà H0 trượt (để gom nhóm lỗi), và val ≥ 20.
   - Trên dữ liệu này, quy tắc chọn cách chia tối thiểu: chỉ TB2 đổi, 38/10 thành 28/20 (train 128, val 80).
   - Con số để biết là sai: nếu tỉ lệ đề xuất TB2 qua được bước sàng lọc giảm hơn 25% so với các lượt TB2 trước (38 bài
     train), thì 28 bài train là quá ít.
3. Lý do dễ hòa với H0 nhất là các sửa đổi được nhận quá ít, hoặc quá hẹp, chứ không phải không nhận được gì.
   - Ví dụ: 2 sửa đổi, mỗi cái chạm 40% lượt, mỗi cái +3,5 điểm ở chỗ chạm, thì tổng chỉ +2,8 điểm.
   - Cách sửa Gemini đề nghị:
     - (a) gộp còn 3 quyết định, mỗi cái α = 0,05;
     - (b) ghép mọi sửa đổi đã qua, không bắt tổ hợp tự qua thêm một phép kiểm;
     - (c) TB2 chạy 5 lượt test.

**Tôi kiểm lại:**
- **Gemini ước lượng sai số quá cao.** Họ cho sai khác nhỏ nhất thấy được là 7,0 điểm, vì giả định độ dao động trong mỗi
  bài là p(1 − p) của tỉ lệ trung bình. Đo thật thì nhỏ hơn nhiều (BCP: 0,031), vì nhiều bài luôn trượt hoặc luôn giải.
  Số đúng là 5,0 điểm với 3 lượt. Kết luận của Gemini vẫn đúng: 3 lượt không đủ để thấy +2–3 điểm.
- **(b) hợp lệ, đã cài là I-60 STACK-MEMBERS** (`B4_STACK_MEMBERS=1`, cần `B4_RUN_EXACT`; nhánh I-49, có kiểm thử,
  440 qua).
  - Khi mọi thành phần của tổ hợp đã tự qua phép kiểm chính xác, tổ hợp không thêm sửa đổi nào chưa kiểm. Vì vậy nó không
    cần phép kiểm tăng riêng, và không chiếm một chỗ trong nhóm Holm (nhóm Holm của các ứng viên nhỏ đi một).
  - Nó vẫn giữ các luật cũ: hiệu ước lượng lớn hơn sửa đổi đơn, luật chặn, và thêm một kiểm "không tệ rõ" không chia α.
  - Cam kết cho cả lượt của I-56 giữ nguyên.
- (a) chưa nhận. Bỏ giai đoạn chữ ký lỗi thì mất một đường tìm sửa đổi. Gộp α từ 0,03 lên 0,05 chỉ thêm khoảng vài điểm sức
  kiểm. Ghi lại làm phương án.
- (c) nhận và làm mạnh hơn. Ghi trước cho lượt gọn: test 5 lượt cho AppWorld và BCP, 10 lượt cho TB2, cho mọi nhánh so
  sánh. Sai khác nhỏ nhất thấy được: 3,2 điểm.
- I-59 sửa theo quy tắc tối thiểu (chỉ TB2 38/10 → 28/20). Vẫn chờ người dùng đồng ý, vì phải chạy lại B3 với cách chia
  mới cho công bằng.

**Cấu hình lượt gọn kế tiếp (cập nhật, ghi trước khi chạy):**
- Cờ:
  ```
  B4_NULLCAL=0 B4_NULLCAL_CONFIRM=0 B4_BAKE_CONFIRM=0 B4_LESSON_REFINE=0 B4_SIG_ROUNDS=1
  B4_FEC_EXACT=1 B4_FEC_CTRL_K=4 B4_FEC_TASKGATE=1 B4_FEC_LOOKS=2 B4_FEC_FLOOR=1
  B4_RUN_EXACT=1 B4_RUN_ALPHA=0.03 B4_FEC_ALPHA=0.03 B4_STACK_MEMBERS=1 B4_VAL_MIN_RUNS
  ```
  Cộng với các cờ "tắt luật viết tay" như mọi lượt (`B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0`).
- Cam kết cho cả lượt: ≤ 0,15.
- Test: 5 lượt cho AppWorld và BCP, 10 lượt cho TB2, cho mọi nhánh so sánh.
- Cách chia I-59: người dùng đã đồng ý (2026-12-19). Bảng bài mới `tasks_i59.json`: TB2 train 28 / val 20, bộ test giữ
  nguyên. Chạy lại B3 với cùng bảng; báo riêng AppWorld + BCP.

### 43t. Phản biện vòng 31: sửa đổi được nhận mà cơ chế không như dự đoán, chi phí token, sửa đổi giả

**Phát hiện trên lượt trộn đang chạy (pipeline cũ, trước I-49..I-61).** Sửa đổi được nhận ở vòng 2:
- Train: chạm 63,5% lượt; 6 thắng / 0 thua trên 32 nhánh (p 0,016). Hành vi dự đoán (số công cụ khác nhau) không đổi
  (1/32 nhánh theo dự đoán).
- Điều thật sự đổi: số bước 9,4 → 84,6, số lần gọi mô hình 9,5 → 147, tỉ lệ lượt chạy tới giới hạn bước 0,12 → 1,0.
  Nghĩa là sửa đổi làm tác tử chạy tới giới hạn bước.
- Val: 17 thắng / 4 thua trên 160 nhánh, so với lượt đã lưu. Cả harness tốn 5,5 lần token của H0 trên val (BCP 16,8
  lần, TB2 7,3 lần; AppWorld không bị chạm). Pipeline cũ không xét token khi nhận.

**Gemini trả lời:**
- Q1 (cơ chế không như dự đoán): nhận theo kết quả (a), và ghi lại cơ chế đo được (c). Bỏ (b), vì hạ α theo một chỉ số
  do mô hình đoán là phụ thuộc dữ liệu sau khi rẽ. Bỏ (d), vì so khớp theo độ dài sau khi rẽ là điều kiện trên một biến
  chịu ảnh hưởng của sửa đổi, gây lệch. Tài liệu: Kohavi, Tang và Xu, *Trustworthy Online Controlled Experiments* (2020),
  phần chỉ số bảo vệ.
- Q2 (token): chọn luật chặn cứng nằm ngoài Holm, đo trên **cả harness** chứ không chỉ lượt bị chạm, ngưỡng 1,25 lấy từ
  mốc đã ghi ở vòng 5, p ≤ 0,10 không chia α.
- Q3 (sửa đổi giả): 6 cái không đủ để thấy cổng sai gấp 3 lần (0,91^6 = 57% không cái nào bị nhận). Chúng chỉ dùng để
  kiểm đường chạy qua phép kiểm gộp. Sửa đổi giả không được tính vào m của Holm.

**Tôi kiểm lại:**
- Các con số Gemini trích (3,4 lần token của B4 trên AppWorld; mốc 1,25 lần) đúng là từ bản tóm tắt vòng 9 và vòng 5.
- Ước lượng "+38%" của Gemini cho sửa đổi này là quá thấp. Đo thật trên val: 5,5 lần.
- (c) đã có phần lớn trong pipeline: sổ ghi cho bộ đề xuất đã kèm "các thay đổi rõ khác" đo được (ở đây có số bước tăng
  32/32). Không cài thêm.
- Đã cài I-61 COST-GUARD trên nhánh I-49 (xem backlog). Mốc là H0 chứ không phải harness đang giữ, để giới hạn áp cho
  harness cuối và không cộng dồn.
- Kiểm trên 27 sửa đổi đã chấm ở các lượt cũ: luật chặn 6 cái tốn kém; không chặn cái nào có p tăng ≤ 0,1.

**Cấu hình lượt gọn kế tiếp:** đề xuất thêm `B4_COST_GUARD=1` vào danh sách cờ ở §43s. **Người dùng quyết định để
tắt (2026-12-19)**: lượt gọn chạy không có I-61 (và không có I-61b). Khi so sánh, vẫn báo số token cạnh điểm của mọi
nhánh, để thấy rõ phần thắng nào đến từ việc tốn thêm token.

### 43u. Phản biện vòng 32: chỗ nghẽn là bộ đề xuất, không phải cổng; chặn chi phí sớm hơn

**Câu hỏi:** 27 sửa đổi đã chấm bằng nhánh rẽ ở các lượt cũ (AppWorld 7 lượt, TB2 2 lượt) gần như không có cái nào tốt.
Lỗi do cổng quá chặt, hay do bộ đề xuất làm ra sửa đổi vô hiệu?

**Số liệu (so nhánh rẽ của sửa đổi với lấy mẫu lại của harness đang giữ tại cùng chỗ):**
- p tăng ≤ 0,1: 1/27; ≤ 0,3: 2/27; ≤ 0,5: 13/27; trung vị 0,67. p giảm ≤ 0,1: 4/27.
- Hiệu ứng trung bình −1,0 điểm; 14 sửa đổi dương, 13 âm.
- 26/27 sửa đổi thuộc cùng một vị trí (`agent_loop`).
- 6 sửa đổi làm số bước tăng hơn 1,5 lần: hiệu ứng trung bình **−10,3 điểm**, không cái nào có p tăng ≤ 0,3. 21 cái còn
  lại: +1,6 điểm, 2 cái p tăng ≤ 0,3.

**Gemini trả lời:**
- Q1: số liệu nghiêng về "bộ đề xuất yếu". Đề xuất hai phép đo không tốn lượt chạy nào: (1) phương sai thừa giữa các sửa
  đổi (I²), (2) tỉ lệ sửa đổi vô hiệu π0 của Storey, tính trên p ngẫu nhiên hoá để bỏ độ "khó tính" của phép kiểm rời rạc.
- Q2: xếp hạng: (c) chặn chi phí ngay ở bước train > (e) soạn nhiều bản nháp hơn rồi lọc bằng phát lại khô (miễn phí) >
  (d) sửa chi phí ở vòng sau (chỉ đáng với sửa đổi tốn 1,3–2 lần). Bỏ (a) bandit theo điểm train, vì tương quan
  train–val chỉ 0,14 (số từ bản tóm tắt vòng 25 của tôi; đúng). Bỏ (b) vì dồn nhánh sang train làm giảm độ nhạy.
- (d) như tôi viết là **sai logic**: "kiểm hại không bác bỏ" không có nghĩa là "không kém hơn". Cách đúng nếu dùng: so bản
  đã sửa với harness **trước** sửa đổi tốn kém, bằng cổng chính xác, và vẫn qua I-61.
- Q3: giữ I-61 là luật chặn cứng. Thắng nhờ tốn 5–17 lần token là thất bại tệ hơn khi viết bài, vì đó là tăng tính toán
  chứ không phải thiết kế harness (bài 2607.12227, đã có trong backlog). Nếu sợ không nhận được gì thì ghi trước ngưỡng
  1,5, không bỏ luật.

**Tôi kiểm lại (tính trên 27 sửa đổi):**

| Nhóm | Số sửa đổi | π0 phía tăng | π0 phía giảm | Độ lệch thật giữa các sửa đổi | I² |
|---|---|---|---|---|---|
| Tất cả | 27 | 0,92 | 1,00 | 3,5 điểm | 0,57 |
| Bỏ 6 cái làm tăng số bước | 22 | 0,78 | 1,00 | 0 | 0 |

- Bỏ nhóm làm tăng số bước thì các sửa đổi còn lại **giống hệt nhau về hiệu quả** (I² = 0; phương sai z 0,86 ≈ 1 như khi
  không có hiệu ứng; z trung bình +0,21). Nghĩa là: chúng hầu như không làm gì, hoặc cùng tạo một hiệu ứng rất nhỏ.
- Toàn bộ chênh lệch giữa các sửa đổi đến từ nhóm làm tác tử chạy lâu hơn: ở dữ liệu cũ nhóm này có hại (−10 điểm), ở
  lượt trộn thì có lợi nhưng tốn 5,5 lần token.
- Kết luận: chỗ nghẽn là bộ đề xuất (sửa đổi gần như vô hiệu), không phải cổng. Nới cổng sẽ không giúp.
- Trên lượt trộn: hai sửa đổi duy nhất "được ủng hộ trên train" cũng là hai cái tốn token nhất (lượt bị chạm tốn 15 và
  19 lần). Pipeline cũ thắng chủ yếu nhờ cho tác tử chạy lâu hơn.

**Đã làm:** cài I-61b COST-SCREEN (xem backlog): bỏ ở bước train sửa đổi làm cả harness tốn hơn 1,5 lần H0 rõ ràng. Kiểm
offline trên lượt trộn: bỏ đúng hai cái trên, không bỏ cái nào khác. Không đưa vào cấu hình lượt gọn: người dùng quyết
định để tắt luật chặn token (I-61), nên I-61b cũng để tắt.

**Việc tiếp theo cho vòng 33:** làm sao để bộ đề xuất tạo ra sửa đổi thật sự đổi hành vi ở bước quyết định mà không chỉ
kéo dài lượt chạy. Hướng (e) của Gemini (nhiều bản nháp + lọc bằng phát lại khô) là ứng viên đầu tiên; cũng cần xem vì
sao 26/27 sửa đổi dồn vào cùng một vị trí.

