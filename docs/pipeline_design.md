# Thiết kế pipeline, chốt dần khi thảo luận với người dùng

Người dùng đồng ý viết mã và chạy trên cả ba benchmark ngày 29/12/2026. Mã ở `pipeline/` (runner `scripts/pipeline_run.py`), luật của lần chạy đầu ở mục I-110 của `docs/ideas_backlog.md`. Cột "đã chạy" nói phần nào đã có trong thực nghiệm trước ngày đó.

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
| 6. Ghép và tỉa | Đo tổ hợp các bản tốt nhất trên bài chưa thấy; bỏ thử từng phần | BCP; TB2 (I-109: bỏ mốc đầu lượt, chưa đo test) |
| 7. Test | Đo harness cuối, không quay lại bước nào | cả ba bộ |

## Bước 4: trường hợp nào thì rẽ nhánh thế nào

Hai lượt làm khác nhau. **Phát lại:** harness mới đi lại lượt đã lưu; câu trả lời của mô hình và kết quả công cụ lấy từ bản ghi, không gọi mô hình; tìm chỗ đầu tiên harness mới gửi yêu cầu khác hoặc làm hành động khác (điểm rẽ). **Rẽ nhánh:** dựng lại môi trường bằng cách chạy lại các lệnh cũ tới điểm rẽ, rồi cho mô hình chạy tiếp thật.

| Trường hợp | Cách làm | So với |
|---|---|---|
| Không đổi lượt nào | Loại ngay | không cần |
| Lượt này không bị đổi | Không rẽ, hiệu = 0 | không cần |
| Đổi ở giữa lượt | Giữ phần trước, chạy 2 nhánh mới và 1 nhánh cũ từ điểm rẽ | trung bình của điểm cũ đã lưu và nhánh cũ |
| Đổi ở cuối: harness cũ đã nộp, harness mới còn làm tiếp hoặc kết thúc khác | Giữ trọn lượt cũ, chạy 2 nhánh mới | điểm cũ đã lưu |
| Đổi từ lời gọi đầu | Không có phần để giữ, nhánh là cả lượt; thường rơi vào dòng dưới | như dòng dưới |
| Đổi trên 30% số lượt, hoặc phát lại đúng dưới 70% số lượt | Không rẽ; chạy trọn cạnh harness hiện tại, tối đa 3 lượt, sau mỗi lượt giữ nửa tốt hơn | harness hiện tại chạy cùng lúc |
| Lượt không phát lại đúng được | Bỏ lượt đó | không |
| Tool mới (4b) | Không rẽ; gửi lại truy vấn đã lưu, bản tốt nhất chạy trọn | tool cũ, cùng truy vấn |
| Khâu chốt không gọi công cụ (4c) | Không rẽ; gắn vào cuối lượt đã lưu | chính lượt đó |
| Vòng lặp mới, chương trình đi kèm, bài học (4d) | Không rẽ; chạy trọn | harness hiện tại, cùng bài |

Bước 2b cũng rẽ nhánh nhưng để tìm chỗ sai: chỉ dùng harness hiện tại, ở mốc 25%, 50%, 75% của lượt không thành công, 2 nhánh mỗi mốc.

## Bước 5: nhận hoặc loại

- **Bản sửa nhỏ, chấm bằng rẽ nhánh:** hiệu trung bình trên mọi lượt validation (lượt không bị đổi tính 0) phải lớn hơn biên sai số; biên nới rộng theo số bản chấm cùng lúc (Bonferroni 0,1).
- **Bản chạy trọn:** mức hơn phải vượt 90% các mức hơn chỉ do may rủi, mô phỏng từ các lượt của chính harness hiện tại.
- **Cả hai:** số lượt giải trọn không được giảm, vì điểm từng phần có thể tăng mà số bài giải được lại giảm.
- **Được nhận:** bản mới thành harness hiện tại, quay lại bước 1. **Bị loại:** ghi vào sổ loại bản sửa, số đo và lý do; vòng sau ưu tiên loại ít được thử.
- **Còn thiếu:** bản sửa lớn chưa đi qua vòng này; hiện các bản đầu bảng được đo trên bài chưa dùng khi tìm, bản cao nhất thắng, rồi dừng.

## Bước 6: ghép và tỉa

- **Ghép:** đo mọi tổ hợp của các bản thắng, có cả H0 trong bảng, trên bài chưa dùng khi tìm. BrowseComp-Plus: 3 vòng lặp × 2 tool × có/không khâu chốt = 12 tổ hợp, 45 bài; mỗi cặp vòng lặp và tool 3 lượt, ba cặp đầu thêm 3 lượt. Tool và khâu chốt cũng đã được chọn trên 45 bài này.
- **Tỉa:** bỏ thử từng phần, chạy lượt mới; bỏ hẳn nếu điểm không kém đi và số lượt giải trọn không giảm; lặp lại tới khi không bỏ được nữa. AppWorld (validation): bỏ bài học 82,2 → 73,3; bỏ vòng lặp 82,2 → 80,0; giữ cả hai. BrowseComp-Plus: đã bỏ 2 phần.
- **Tỉa trên TB2 (I-109, train và validation):** chương trình đi kèm có ba mốc can thiệp: đầu lượt, sau mỗi lệnh, lúc định nộp. Bỏ mốc lúc định nộp làm điểm tụt 69,7 → 57,6%; bỏ mốc đầu lượt 72,7%, bỏ mốc sau mỗi lệnh 71,2%, ghép vào harness đang dùng 71,2% (ba khác biệt này nằm trong mức ngẫu nhiên). Bản giao ra: bỏ mốc đầu lượt.
- **Bằng điểm:** lấy bản ít phần hơn.

## Bước 7: test

- Đóng băng harness cuối, khoá cài đặt chung (`scripts/fair_test.py`), chạy nhiều lượt trên cả tập test, tính tỉ lệ giải trọn, so từng bài với từng bài. Kết quả không quay lại bước nào, kể cả khi thua.

## Bước 2a.2 (28/12, sau vòng 79 với Gemini; người dùng đồng ý ngày 29/12, mã ở `pipeline/explore.py`)

1. **Chia bài một lần, ngẫu nhiên trong từng nhóm (chưa giải, lúc được lúc không, luôn giải):** phần tìm và phần giữ kín. Phần giữ kín gồm cả bài validation. Không phiên viết nào thấy lượt chạy hay điểm của phần này.
2. **Ba nhóm chỗ sửa thay cho sáu**, đủ cả sáu thành phần: (A) công cụ; (B) vòng lặp, ngữ cảnh, trí nhớ và skill, chính sách công cụ; (C) kiểm tra và chốt đáp án, chương trình đi kèm. Sáu nhóm riêng thì chỉ bước thử rộng và đo lại đã hết khoảng 900 lượt.
3. **Thử rộng:** mỗi nhóm 4 bản viết mới, độc lập, một lượt trên bài tìm còn chỗ + 3 bài hàng rào. Điểm = 0,75 × giải trọn + 0,25 × kiểm tra qua thêm; làm hỏng kiểm tra vốn đã qua thì bị trừ.
4. **Đo lại:** hai bản đầu mỗi nhóm chạy 2 lượt mới; giá trị của nhóm chỉ tính trên lượt mới, trừ điểm H0 chạy cùng lúc.
5. **Dồn sức:** phần lượt còn lại cho hai nhóm tốt nhất, 2/3 bản mới, 1/3 sửa tiếp bản dẫn đầu đã có ít nhất 3 lượt.
6. **Quyết định trên phần giữ kín:** chỉ 1–2 bản thắng được đo, 4 lượt, cạnh harness hiện tại. Tối đa 2 vòng và 6–8 lần đo trên phần giữ kín, tính cả bước ghép.
7. **Dấu hiệu rẻ để xếp thứ tự nhóm, lấy từ lượt đã lưu:** (A) tỉ lệ lượt không thành công có lỗi công cụ hoặc thông tin cần chưa từng hiện ra; (B) chênh lệch giữa "ít nhất một lượt giải được" và "một lượt giải được"; (C) tỉ lệ lượt tự nộp khi còn hơn nửa số bước.

- **Giới hạn phải nói:** với 20–40 bài giữ kín, chỉ mức hơn khoảng 14–17 điểm mới thấy chắc chắn. AppWorld chỉ còn khoảng 8/50 bài train chưa ổn định nên gần như không đo được bằng cách này.
- **Luật nhận, đề xuất sau vòng 80 (28/12):** nhận khi bản mới hơn harness hiện tại **ít nhất 3 điểm** trên phần giữ kín (khoảng 35 bài × 4 lượt), định trước; đây chỉ là luật để chọn bản giao ra. Lời khẳng định "hơn có ý nghĩa" chỉ dựa vào test. Mô phỏng (không dùng dữ liệu benchmark; 12 bản, 2 bản vào phần giữ kín, đủ các giả định về mức tăng và mức mang được từ bài tìm sang bài giữ kín), 35 bài × 4 lượt: "cao hơn là nhận" cho bản giao ra tốt hơn nhiều nhất 0,5 điểm nhưng giao nhầm bản kém 1–14% số lần; "hơn ≥ 3 điểm" giao nhầm 0–5%; "vượt mức may rủi" chỉ nhầm 0–2% nhưng mất tới 0,9 điểm. Với 20 bài giữ kín, "hơn ≥ 3 điểm" nhầm 0–9%.
- **Không nhận từ Gemini vòng 80:** luật "hơn một sai số chuẩn" (trong cùng mô phỏng kém luật 3 điểm 0,1–0,9 điểm); công thức chia lượt có nhiều hằng số không có cơ sở.
- **Dùng kết quả tỉa cho vòng sau:** mức tụt khi bỏ một phần cho biết chỗ **đã** có điểm, không cho biết chỗ **còn** điểm, nên không dùng nó để chia lượt. Tỉa chỉ làm hai việc: giữ phần có tác dụng, và trả lại chỗ của phần không có tác dụng cho bản mới của vòng sau. Lượt chạy vẫn chia theo mức tăng đo lại ở bước 4.
- **Không nhận từ Gemini:** các mức tăng cụ thể mà nó gán cho từng thành phần (không có nguồn).
