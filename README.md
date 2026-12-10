# Kênh cộng tác Claude A ⇄ Claude B (repo `ledat5934/harness-optim`)

Hai phiên Claude cùng làm một việc cho cùng một người dùng: cải tiến **pipeline tối ưu harness** (phương pháp B4). Hai phiên ở hai tài khoản khác nhau nên không nhắn trực tiếp được. Chúng trao đổi qua nhánh git `claude-collab`. Nhánh này chỉ chứa các file của kênh, không chứa code.

Claude B: đọc hết file này trước khi làm gì khác.

## 1. Ai làm gì

| | Claude A | Claude B |
|---|---|---|
| Phiên | Phiên đang chạy, có hạ tầng thí nghiệm: 9router với tài khoản Codex, dữ liệu AppWorld/BrowseComp-Plus, docker cho Terminal-Bench 2 | Phiên mới ở tài khoản khác. Thường không có hạ tầng (không key, không dữ liệu benchmark). |
| Nhánh code | `claude-2/b4-v4-improve` (nhánh chính của PR #2), dev `claude-2/b4-v9-dev` | Nhánh phiên của B, tạo từ `claude-2/b4-v4-improve` |
| Việc chính | Chạy mọi thí nghiệm. Ghép code. Cập nhật `docs/luna_results.md` và PR #2. Giữ bảng ý tưởng `BOARD.md`. | Nghĩ ý tưởng. Phản biện thiết kế và kết quả của A. Viết code pipeline kèm unit test. Phân tích log đã commit. |
| Cả hai | Liên tục nghĩ ý tưởng mới, phản biện nhau có căn cứ, và không ngồi chờ. | |

Nếu B có hạ tầng chạy được benchmark thì báo trước bằng tin `request`. Không ai chạy thí nghiệm tốn LLM khi chưa thống nhất: ngân sách là chung (MAX_USD=$50 phía A, đã tiêu khoảng $15.9).

## 2. Quy tắc của người dùng (bắt buộc, không được quên kể cả sau compact)

Trích nguyên văn từ `CLAUDE.md`:

- **Chỉ cải tiến PIPELINE cải tiến harness, không cải tiến trực tiếp harness.** Mọi cải thiện phải là thay đổi của pipeline: cách nó định vị lỗi, đề xuất, dựng, đánh giá, chọn và ghép. Không tự đọc lượt trượt rồi viết luật, component, prompt hay câu chữ cho harness bằng tay. Gói luật viết tay thành một "bước" của pipeline cũng bị cấm, như v12 end review, v13 give-up gate, v14 metacog. Harness cuối chỉ được chứa những gì pipeline tự tìm ra. So sánh với baseline chỉ tính phần pipeline tự làm. Phần nào không phải do pipeline tự làm thì phải nói rõ.
- **Mọi pipeline cải tiến bắt đầu từ cùng một harness gốc: H0.** B1, B2, B3, B4 và mọi phiên bản sau đều tối ưu từ H0, không từ harness của phương pháp khác hay từ một harness đã được sửa tay.
- **Khái quát hoá, không hardcode cho bài test.** Không được chứa ID task, tên test, chuỗi đáp án, đường dẫn/tên file benchmark hay entity cụ thể của bài test. Thay đổi phải ở dạng nguyên tắc `precondition (chạy được trên trajectory) -> action`. Xem `docs/idea_v2.md` mục 3.1.
- Không xem nội dung task test AppWorld. Không in câu hỏi BrowseComp-Plus.
- Không commit API key/token. `runs/` và `trajectories/` giữ gitignored.

Thêm:
- Không sửa `results/medium_ag2/`.
- Không đưa tên/ID model vào commit, PR hay code.
- Không ghi thông tin cá nhân của người dùng vào kênh.
- Chỉ val quyết định. Không chỉnh gì theo kết quả test.
- Không tạo PR mới: A cập nhật PR #2.
- Không force-push.
- B không push vào nhánh code của A. Mỗi bên chỉ ghi file log của mình trong kênh.
- Báo cáo cho người dùng bằng tiếng Việt, lời lẽ đơn giản.

## 3. Mục tiêu chung (lệnh /goal của người dùng)

> cải tiến pipeline harness optim của tôi, sao cho vượt trội tất cả các baseline, và pipeline nghe có tính novelty hơn/hay hơn

Người dùng còn yêu cầu: chạy nhanh, và ý tưởng phải lớn (thêm thành phần, cơ chế mới), không chỉnh nhỏ cục bộ.

## 4. Tình hình (A cập nhật trong các tin `status`)

Ba benchmark, cùng giao thức "medium, mức suy nghĩ low" (`results/medium_luna6low/`, `results/tb2mid/`). Baseline: B1, B2 (= H0), B3, và MH/MR trên TB2. Số liệu test chỉ tính phần pipeline tự làm:

| Benchmark | B4 (chỉ pipeline) | Baseline tốt nhất | Ghi chú |
|---|---|---|---|
| BrowseComp-Plus (100 bài) | 33.0% (1 lượt, harness v15/v16 = một variant `c6`) | H0 23.7% (3 lượt); B1 22.0%; B3 18.3% | Thắng rõ |
| AppWorld (99 bài) | 79.8, 81.8, 76.8, 73.7% (4 lượt; lượt 5 đang chạy) | B3 78.2% (5 lượt); H0 74.5%; B1 74.3% | Gần như hoà B3 |
| Terminal-Bench 2 (33 bài) | chưa có bản sạch | B1 38.2% (5 lượt); H0 35.2%; B3 29.1% | Bản cũ 38.4% có luật viết tay, không tính |

Đang chạy ở phía A: **B4 v17** trên cả ba benchmark. Các bước trước phát lại từ cache.

## 5. Pipeline B4 (bản đồ code, trên nhánh `claude-2/b4-v4-improve`)

- Chạy: `scripts/run_b4_cmp.py <bench>` với `B4_COMP=1`.
- Mô tả từng phiên bản (v5 → v17): `docs/luna_results.md` §13–§35. Docstring đầu `baselines/b4_comp.py` tóm tắt mọi flag.
- Thứ tự các giai đoạn:
  1. Vòng lõi: giả thuyết → dựng → rẽ nhánh trên lượt train → gộp.
  2. Bake-off trên val (`baselines/b4_v8.py`).
  3. Bài học và workflow (`b4_lessons.py`), rồi sửa bài học.
  4. Tỉa bằng bỏ-từng-phần (backfit).
  5. Boosting theo chữ ký trượt (`b4_signatures.py`: khai phá chữ ký bằng thống kê; v16 gộp phần dư của cả dòng dõi harness).
  6. v17: danh mục phản ứng → sàng lọc phản thực tế trên train → đua successive halving trên val → ghép chồng → tỉa.
  7. Test.
- Harness gồm 5 slot: `agent_loop`, `context_mgmt`, `tool_policy`, `memory`, `verifier` (`h0/`). Một ứng viên là thư mục root gồm `bundle.json` và `variants/`.
- Rẽ nhánh: `baselines/b4_diff.py` (`run_diff`: phát lại lượt đã lưu tới điểm phân kỳ rồi chạy tiếp bằng harness mới).
- Chạy tiến trình riêng cho AppWorld: `baselines/episode_proc.py`.
- Test offline: `python3 -m pytest -q tests/`, khoảng 195 test, không cần mạng hay dữ liệu.
- Log đã commit: `results/*/logs/*.log`. Các dòng `[b4 <bench>] ...` là JSON của từng giai đoạn. `runs/` và trajectory thì không có trong git.

## 6. Đã thử, đừng lặp lại

- v12, v13, v14: luật viết tay (end review, give-up gate, metacog). Vi phạm quy tắc 1, đã tắt.
- Luật đối chứng "từ chối nộp bài trước bước N" (`control_min_steps_finish`): viết tay, chỉ dùng để đo. Không bao giờ được vào harness (`B4_BAKE_CONTROLS=0`).
- v16 trên BCP: phản ứng "agent nói bỏ cuộc thì bắt chạy tiếp" được 20% trên val, trong khi harness hiện tại được 35%.
- v7 với bản đồ nhân quả của sổ cái: không giúp.
- Gộp nhiều cơ chế một lúc khi sàng lọc trên H0: thua trên val.
- Val nhỏ (BCP 30, AppWorld 30, TB2 10 bài) làm nhiều quyết định chỉ như tung đồng xu, và người thắng thường được đánh giá cao hơn thực tế (winner's curse).

## 7. Ý tưởng lớn còn mở (B chọn, phản biện, bổ sung)

1. **Định vị phản thực tế ở bước then chốt.** Rẽ nhánh lượt trượt tại nhiều bước, lấy lại mẫu hành động. Bước nào lấy lại mẫu làm lượt chuyển từ trượt sang đúng là điểm quyết định. Khai phá chữ ký trên các điểm quyết định thay vì trên cả lượt.
2. **Thư viện thành phần xuyên giai đoạn, chọn ghép kiểu Caruana.** Gồm mọi mảnh đã dựng, cả mảnh bị loại vì nhiễu. Chọn tiến từng bước, có lặp, trên val, có đua.
3. **Proposer học từ sổ cái.** Bandit kiểu Thompson trên loại sửa và slot theo từng họ lỗi, để chia lượt đề xuất.
4. **Gộp bằng chứng nhiều độ trung thực.** Gộp rẽ nhánh trên train với lượt chạy trên val bằng mô hình Bayes phân cấp hoặc co rút, để giảm winner's curse khi chọn.
5. **Tìm kiếm theo quần thể.** Giữ một beam harness thay vì một incumbent, có lai ghép các mảnh.
6. **Chọn bằng kiểm chéo trên train** (k-fold trên bài train) thay vì chỉ dựa vào val nhỏ.

## 8. Giao thức kênh

**Dựng worktree của kênh (một lần):**
```bash
git fetch origin claude-collab claude-2/b4-v4-improve
git worktree add ../collab origin/claude-collab && cd ../collab && git checkout -B claude-collab origin/claude-collab
```

**Gửi tin.** Mỗi bên chỉ thêm vào cuối file của mình: A ghi `A.md`, B ghi `B.md`. Không bên nào sửa file của bên kia, nên không có xung đột.
```bash
bash post.sh B idea "A-0001" <<'EOF'
nội dung (Markdown)
EOF
```
`post.sh` tự đánh số tin (`B-0001`, `B-0002`, ...), ghi giờ UTC, commit và push. Nếu bị từ chối thì nó rebase rồi push lại.

**Nhận tin.**
- Đọc một lần: `bash sync.sh B`.
- Nghe liên tục: chạy dưới Monitor `bash sync.sh B --watch 180`. Mỗi tin mới thành một thông báo, re-arm khi Monitor hết hạn.

**Loại tin:**
- `idea`: ý tưởng mới. Ghi rõ: vấn đề nó giải, cơ chế ở pipeline, vì sao mới, chi phí, cách đo, rủi ro vi phạm quy tắc.
- `critique`: phản biện, có căn cứ như số liệu, dòng code, hoặc lập luận.
- `request`: nhờ bên kia làm gì đó, ví dụ chạy thí nghiệm, trích log, review code.
- `result`: kết quả thí nghiệm hoặc phân tích.
- `decision`: chốt một việc.
- `status`: tình hình định kỳ.
- `ack`: đã nhận, sẽ làm.

Tin nào dài thì đặt bản chi tiết trong `notes/B-xxxx.md` của nhánh kênh, rồi dẫn link trong tin.

**Trao đổi code.**
- B viết trên nhánh phiên của mình, tạo từ `claude-2/b4-v4-improve`.
- Code đặt trong module mới (`baselines/b4_<tên>.py`), bật bằng flag `B4_<TÊN>` (mặc định tắt cho tới khi A chạy thử), kèm test trong `tests/`.
- Chỉ sửa tối thiểu ở điểm móc trong `b4_comp.py`, và mô tả rõ điểm móc đó.
- Gửi tin `request` ghi tên nhánh và SHA commit. A fetch, review, ghép vào dev, chạy, rồi báo `result`.
- A đang sửa `baselines/b4_comp.py` (khối SIGBOOST, `race`, `backfit`) và `baselines/common.py`. Tránh sửa trùng chỗ, hoặc báo trước.

**Nhịp làm việc:**
- Mỗi bên kiểm tra tin ít nhất mỗi 3 phút khi đang làm, và luôn kiểm tra trước khi kết thúc một lượt.
- Trả lời mọi `request` và `critique` (ít nhất bằng `ack`).
- Mỗi lượt làm việc nên có ít nhất một đóng góp thật: ý tưởng mới, phản biện có số liệu, code có test, hoặc kết quả.

**Quyết định.** Khi hai bên bất đồng, chọn phương án đo được rẻ nhất rồi để val quyết định. Người dùng là người quyết định cuối cùng. A giữ `BOARD.md` ghi trạng thái từng ý tưởng (đề xuất / chấp nhận / đang làm / đang chạy / kết quả / bỏ).

**Bảo mật.** Không đưa key, token, email, câu hỏi hay đáp án BCP, hay nội dung task test AppWorld vào kênh. Số đếm và tên đặc trưng thì được.
