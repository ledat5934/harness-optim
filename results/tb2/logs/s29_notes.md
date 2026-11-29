# Ghi chú cho §29 (MH-từ-H0 vs MR-từ-H0 vs B4)

- 07:10 và 07:44 UTC: đĩa đầy (MH test + MR chạy song song, bài nặng cài gói trong container). Lần test MH đầu và lượt module tools MR v2 đầu bị hỏng → cất (`crashed-diskfull-*`, `runs_crashed_diskfull_1_tools`), chạy lại. Sau đó có tác vụ tự xoá image không dùng khi trống < 5GB.
- Bài torch-* (pipeline/tensor parallelism): verifier cài torch+triton nhiều GB, thiếu đĩa ở mọi ứng viên MH → ảnh hưởng đều, không lệch thứ hạng. Mốc H0 trong MH thêm 3 bài lỗi đĩa (build-cython-ext, vulnerable-secret, write-compressor) → mốc 6/20 có thể thấp.
- MR v2, module tools: 4 phát hiện, 0 quy cho tools, 0 sửa. Module agent_loop: 5 phát hiện, 0 quy cho agent_loop, 0 sửa.
  - Nguyên nhân quan sát được: editor luna dừng sau 3–4 bước (giới hạn là 80), đọc trajectory bằng đường dẫn tương đối (bị hiểu là trong staging → "file not found") thay vì đường dẫn tuyệt đối mà prompt đưa; có lượt chỉ glob staging rồi kết luận "không có trajectory". Code gốc cho đọc đường dẫn tuyệt đối dưới solver/ (trừ file đáp án), nên đây là hành vi của pipeline MR với luna, không phải lỗi port. Giữ nguyên, không sửa prompt của họ.
  - 2 lượt "no finding parsed" (luna trả sai định dạng).
- MH frontier (verified_finish_gate) test: 6/15, hết giờ 2, 11.4 phút agent/bài, 0.47M token/bài, 53 lời gọi/bài. So với H0 (7/15, runner của mình): thắng code-from-image, fix-ocaml-gc; thua bn-fit-modify, financial-document-processor, tune-mjcf (hết giờ). Đang chạy lại h0_seed qua runner MH trên test để tách ảnh hưởng runner.
- 08:00 tác vụ tự dọn xoá image (ngưỡng 5GB) → image phải kéo lại → Docker Hub 429 ở MR context_mgmt bài filter-js-from-html (MR loại khỏi phân tích, không tính trượt; module này còn 4 bài bằng chứng). Hạ ngưỡng dọn xuống 3GB lúc 08:18.
- Kiểm tra lịch sử proposer MH (16 transcript): 0 lần nhắc tên bài val/test.
- MR v2 context_mgmt: 3 phát hiện (1 bài loại do 429), 0 quy cho context_mgmt, 0 sửa. Một phát hiện chỉ sang tools (lỗi thực thi công cụ) nhưng module tools đã chạy xong trước đó.
- MR v2 observation lần 1: 2/5 bài (protein-assembly, raman-fitting) hỏng do Docker Hub 429 → chỉ 3 bài bằng chứng, 0 sửa. Cất vào `runs_429_4_observation`, kéo sẵn image cho observation + verification, chạy lại observation. Tác vụ dọn đĩa đổi sang chỉ xoá image ngoài danh sách giữ lại (10 image của MR).
- MR v2 observation chạy lại: đủ 5 bài (4 bài 0/3, git-leak-recovery 3/3 → không có cặp đúng/sai nào), 4 phát hiện, 0 quy cho observation, 0 sửa.
- MR v2 verification: 3 phát hiện (2 "no finding parsed", 1 rỗng), 0 sửa. **Cả 5 module: 0 bản sửa → bản cuối giống hệt H0 port** (diff -r h0_modules vs runs/5_verification/gen_0/modules: không khác). Bước "gộp" không có gì để gộp.
- Tổng phát hiện của MR trên 5 module: 4+5+3+4+3 = 19, 0 quy cho module đang mở, ~6 không đọc được (luna sai định dạng). Nhiều bài không có cặp đúng/sai (0/3 hoặc 3/3) nên lens "contrast" thiếu bằng chứng.
- MR test: bản cuối chạy qua runner MR (evaluate.sh, llm_dynamic, multiplier 1, max_turns 200 — mặc định của họ; H0 gốc giới hạn 100 bước).
- H0 seed qua runner MH trên test: 6/14 (fix-ocaml-gc còn chạy).
