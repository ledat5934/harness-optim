# Bản dự phòng: B4 v13 (đã chốt)

Đây là bản B4 được chốt làm dự phòng trước khi làm v14. Không sửa gì trong thư mục này. Mọi cải tiến sau đó nằm ở nơi khác và được so với bản này.

- **Mã nguồn pipeline:** commit `b58e49f` trên nhánh `claude-2/b4-v4-improve` (kết quả 5 lượt test, §33.12 của `docs/luna_results.md`).
- **Harness cuối của từng benchmark:** chép nguyên từ thư mục `roots/` của lần chạy B4 (vốn không được git theo dõi), bỏ `__pycache__`. `MANIFEST.sha256` giữ mã băm của từng file.

| Thư mục | Benchmark | Gốc trong `results/` | Thành phần |
|---|---|---|---|
| `terminal_bench2/` | Terminal-Bench 2 (`tb2mid`) | `tb2mid/runs/b4tb2v8/terminal_bench2/roots/giveup_on_fff7af19_rootloop` | vòng lặp của H0; verifier: cổng bỏ cuộc (v13) bọc luật "không nhận kết thúc trước bước 28" |
| `appworld/` | AppWorld | `medium_luna6low/runs/b4v8/appworld/roots/end_giveup_on_dea2da7e` | vòng lặp `c2_verify_phase_tools` bọc bởi cổng bỏ cuộc trước lời gọi kết thúc (v13); 8 bài học và 16 quy trình rút từ train trong system prompt |
| `browsecomp_plus/` | BrowseComp-Plus | `medium_luna6low/runs/b4v8/browsecomp_plus/roots/giveup_on_96835544` | vòng lặp `c6_continue_low_yield_runs`; verifier: cổng bỏ cuộc bọc luật "không nhận trước bước 13" bọc `c5_reject_unsupported_hedge` |

Thư mục `browsecomp_plus/` chỉ chứa code sinh ra, không chứa câu hỏi (đã qua `leakcheck`).

## Kết quả test của bản này

| Benchmark | Số lượt | Giải trọn TB | Baseline mạnh nhất |
|---|---|---|---|
| BrowseComp-Plus | 3 | 34.0% | H0 23.7% |
| AppWorld | 5 | 82.2% | B3 78.2% |
| Terminal-Bench 2 | 5 | 43.0% | B1 38.2% |

## Chạy lại

Mỗi lệnh chạy thêm một lượt test (`<k>`) với đúng cài đặt cũ, ghi vào `rerun_<benchmark>.jsonl`:

```bash
RESULTS_SUFFIX=luna6low APPWORLD_ROOT=/root/appworld_root python scripts/rerun_test.py appworld b4v13 frozen/b4_v13/appworld <k>
```

```bash
RESULTS_SUFFIX=luna6low python scripts/rerun_test.py browsecomp_plus b4v13 frozen/b4_v13/browsecomp_plus <k>
```

```bash
python scripts/rerun_test.py terminal_bench2 b4v13 frozen/b4_v13/terminal_bench2 <k> tb2mid
```

Kiểm tra file không bị đổi:

```bash
cd frozen/b4_v13 && sha256sum -c MANIFEST.sha256
```
