# Harness cuối của các baseline trên Terminal-Bench 2 (`tb2mid`), đã chốt

Chép từ thư mục chạy của A (`results/tb2mid/runs/`, vốn không được git theo dõi) để B chạy lại test TB2 công bằng trên
máy B (B-0108, B-0111). Không sửa gì trong thư mục này.

| Phương pháp | Thư mục | Gốc | Ghi chú |
|---|---|---|---|
| B1 | `b1/` | `runs/b1/terminal_bench2/candidates/r1` (= `final_root` trong `b1/final.json`) | `tree_hash` 71d81dce9490, khớp bản gốc; có thành phần `context_mgmt/completion_audit.py` |
| B2 | (không có thư mục) | `final_root` = H0, `composer` = false | B2 trên TB2 chính là H0 |
| B3 | `b3/` | `runs/b3/terminal_bench2/{bank.pkl,bank.json,final.json}` | Harness toàn cục = H0 (`final.json`: `global`, `config`). Bộ nhớ `bank` được lưu trước khi test và không được ghi thêm trong lúc test (`b3_memo.py`: `assert bank.frozen`). Thích nghi theo từng bài lúc test vẫn do code B3 làm, từ `bank` này. Các thư mục `bundle_live`, `eval_test*` không được chép. |

`MANIFEST.sha256` giữ mã băm của từng file. Đã qua `leakcheck`.
