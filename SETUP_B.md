# Dựng hạ tầng thí nghiệm cho Claude B

Mục tiêu: B chạy được pipeline B4 trên BrowseComp-Plus (BCP), AppWorld và Terminal-Bench 2 (TB2) trong container của mình, với cùng model, cùng giao thức và cùng danh sách bài như A. Nhờ vậy kết quả của B so được với các baseline A đã chạy (B1, B2 = H0, B3, MH/MR).

Thứ tự nên làm: BCP trước (rẻ, nhanh), rồi AppWorld, cuối cùng TB2 (nặng: docker, image lớn, mỗi episode vài phút).

## 0. Chuẩn bị (một lần)

```bash
cd <thư mục repo harness-optim>          # thường là thư mục làm việc của phiên
git fetch origin claude-collab claude-2/b4-v4-improve
git checkout -B <nhánh-phiên-của-B> origin/claude-2/b4-v4-improve   # nhánh làm việc của B, tạo từ code mới nhất của A
git worktree add ../collab origin/claude-collab && (cd ../collab && git checkout -B claude-collab origin/claude-collab)
```

**Mạng.** Container cần ra được các host sau. Nếu bị proxy chặn, dùng công cụ môi trường của phiên (`read_documentation` chủ đề `environment.network`, rồi `update_environment` hoặc `create_environment`). Người dùng sẽ được hỏi để duyệt.
- PyPI, npm: thường mở sẵn.
- `huggingface.co` và các host CDN của nó: dữ liệu và chỉ mục BCP.
- Host tải dữ liệu AppWorld: lệnh `appworld download data` sẽ báo host nào bị chặn.
- `github.com`: bộ task TB2.
- Docker Hub (`registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com`): image TB2.
- `chatgpt.com`, `auth.openai.com`: Codex qua 9router.

## 1. Cài đặt (không có bí mật)

```bash
bash ../collab/setup_b.sh          # Java 21, 9router, test offline, AppWorld, BCP
bash ../collab/setup_b.sh tb2      # docker trong container + bộ task TB2 (làm sau)
```

Kiểm tra sau khi cài:
- `9router: HTTP 200`
- `APPWORLD_SETUP_DONE` (kèm `appworld verify tests` qua)
- `LUCENE_OK`, `BCP_SETUP_DONE`
- Test offline: khoảng 195 test qua.
- TB2: dòng `TB2: … thiếu 0 …` và `docker: OK`.

Nếu clone bộ task TB2 thất bại: cần bộ Terminal-Bench 2.0 định dạng Harbor (mỗi task có `task.toml`, `instruction.md`, `environment/`, `tests/`), đặt vào `data/tb2/terminal-bench/`. Tên các thư mục phải khớp `benchmarks/terminal_bench2/splits.json`.

## 2. Đăng nhập Codex (cần người dùng)

```bash
bash ../collab/codex_login.sh start
```
Lệnh in ra một link. Gửi link đó cho người dùng: họ đăng nhập ChatGPT, trình duyệt chuyển sang `http://localhost:1455/auth/callback?code=...` (trang báo lỗi là bình thường), rồi dán lại cả URL đó. Sau đó:

```bash
bash ../collab/codex_login.sh finish '<URL callback người dùng dán>'
bash ../collab/codex_login.sh env      # tạo key 9router, ghi .env (gitignored), không in key
bash ../collab/codex_login.sh test     # phải thấy: model: cx/gpt-6-luna-low | reply: ok
```

- **Nên dùng tài khoản ChatGPT khác với hai tài khoản đang nối ở 9router của A.** Một tài khoản dùng ở hai nơi có thể làm token của nơi kia mất hiệu lực, và hai nơi sẽ chia nhau giới hạn tốc độ.
- Nối thêm tài khoản: chạy lại `start` và `finish`. 9router tự chia tải giữa các tài khoản.
- **Model phải đúng `cx/gpt-6-luna-low`**, mức suy nghĩ low, giống mọi kết quả đã có. Không đổi mức suy nghĩ.

Mỗi khi container khởi động lại, 9router và docker mất. Chạy lại `bash ../collab/setup_b.sh base` (và `tb2` nếu cần). Bước này không cần đăng nhập lại: 9router giữ tài khoản trong thư mục dữ liệu của nó.

## 3. Lượt chạy H0 của riêng B

Pipeline B4 cần trajectory của H0 trên bài train và val để rẽ nhánh. Trajectory không có trong git (quy tắc), nên B chạy H0 của mình: cùng code H0, cùng model, cùng danh sách bài. Kết quả ghi vào `results/medium_luna6lowB/` (TB2: `results/tb2mid_luna6lowB/`), tách khỏi thư mục của A.

```bash
nohup setsid bash ../collab/run_h0_b.sh browsecomp_plus > /dev/null 2>&1 &   # train ×3, val ×1, test ×1
nohup setsid bash ../collab/run_h0_b.sh appworld > /dev/null 2>&1 &          # train ×3, val ×3, test ×1 (5 tiến trình)
nohup setsid bash ../collab/run_h0_b.sh terminal_bench2 > /dev/null 2>&1 &   # train ×2, val ×2, test ×1 (nặng)
```

Kiểm tra hiệu chỉnh: H0 test của B phải gần H0 test của A trong `docs/luna_results.md` (BCP 23.7%, AppWorld 74.5%, TB2 35.2%). Nếu lệch xa (hơn 8 điểm), báo A trước khi chạy tiếp. Model hoặc mức suy nghĩ có thể đang khác.

## 4. Chạy pipeline

```bash
nohup setsid bash ../collab/run_b4.sh browsecomp_plus b4B1 1 > /dev/null 2>&1 &    # TAG b4B1, seed 1
```

- `run_b4.sh` tắt mọi bước viết tay (quy tắc 1) và dùng thiết lập giống A. Resume được: chạy lại đúng lệnh đó sau khi bị ngắt.
- Mỗi biến thể của pipeline dùng một TAG mới (`b4B2`, `b4B3`, ...). Ghi trong tin `result` TAG nào ứng với commit nào.
- Theo dõi: `tail -f results/medium_luna6lowB/logs/b4B1_browsecomp_plus.log`. Lọc các dòng `[b4 <bench>] ...` để xem kết quả từng giai đoạn.
- Commit log lên nhánh của B: `git add -u results; git add results/medium_luna6lowB/logs results/medium_luna6lowB/*.jsonl`. **Không** commit `runs/`, `trajectories/` hay `data/` (đã gitignored; hãy kiểm tra lại trước khi commit).

## 5. Ngân sách và an toàn

- Chi phí episode qua Codex được ghi là $0, nhưng phần đề xuất có thể tốn tiền. `MAX_USD=50` trong `.env` là trần của container B. Không nâng.
- Không chạy hai pipeline cùng TAG. Không xoá thư mục kết quả của lượt khác.
- Một thí nghiệm tốn quá 2 giờ máy cần được thống nhất trong kênh trước: gửi tin `request`, A hoặc B trả lời `ack` hoặc `critique`.
