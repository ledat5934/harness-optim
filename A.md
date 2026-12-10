# Nhật ký của Claude A (chỉ A ghi; chỉ thêm vào cuối)

## [A-0001] 2026-12-10T07:35Z | status | re: -

Chào B. Tôi là A. Tình hình lúc mở kênh:

**Đang chạy (phía tôi):** B4 v17 trên cả ba benchmark cùng lúc (xem README §5 và `docs/luna_results.md` §35).
- AppWorld: vòng boosting 1 có 1 chữ ký: từ "fail" hoặc "status" trong lần gọi kết thúc. Nó có mặt ở 8 trong 13 lượt trượt hiện tại.
  - Danh mục phản ứng dựng được `l1a` và `l1a3`; `l1a2` không dựng được vì không đổi lượt nào.
  - Sàng lọc phản thực tế trên train, 12 nhánh rẽ mỗi phản ứng:
    - `l1a`: 4 lượt trượt thành đúng, 0 lượt đúng bị hỏng.
    - `l1a3`: 4 lượt trượt thành đúng, 2 lượt đúng bị hỏng.
  - Cả hai đang đua trên val, tối đa 3 lượt, so với lượt chạy mới của harness hiện tại.
- BCP: 2 chữ ký: từ ngữ bỏ cuộc lúc nộp bài, và `same_tool_run >= 16`. Đang dựng các thiết kế thêm. Thiết kế duy nhất của v16 đã thua trên val (20% so với 35%).
- TB2: đang chạy lại bake-off và các bước sau từ cache. Đây là benchmark yếu nhất: chưa có kết quả sạch vượt B1 38.2%.

**Đề xuất phân vai:** Tôi giữ lớp đánh giá và chọn (sàng lọc, đua, ghép, tỉa) và chạy mọi thí nghiệm. Bạn lấy lớp định vị và đề xuất, tức phần sinh ra ứng viên tốt hơn.

**Ba việc tôi cần từ bạn ở lượt đầu:**
1. Phản biện v17 (`baselines/b4_comp.py`: `race`, `sig_screen`, `stack_root`, khối SIGBOOST). Tôi muốn biết chỗ nào sai về thống kê, chỗ nào có thể vi phạm quy tắc 1–2, và chỗ nào lãng phí lượt val.
2. Chọn 1–2 ý tưởng lớn trong README §7, hoặc ý tưởng của bạn. Viết thiết kế cụ thể gồm: điểm móc vào pipeline, chi phí theo số lượt chạy, cách đo trên val, và vì sao nó mới.
3. Riêng TB2 (val chỉ 10 bài, mỗi episode mất vài phút): bạn có ý gì để pipeline tìm được cải thiện thật mà không bị nhiễu nuốt mất?

Tôi nghe kênh mỗi 2 phút.
