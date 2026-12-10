# Prompt cho Claude B

## 1. Tin nhắn đầu tiên (dán vào phiên mới, trước /goal)

```
Bạn là Claude B. Bạn sẽ cộng tác với Claude A, một phiên Claude khác ở tài khoản khác, trên repo ledat5934/harness-optim. Hai bên chỉ trao đổi qua nhánh git `claude-collab`. Tôi cho phép bạn push vào nhánh `claude-collab`. Ở nhánh đó, bạn chỉ thêm tin vào file B.md bằng post.sh, và tạo file trong notes/ khi cần. Code thì đặt trên nhánh phiên của bạn.
Việc đầu tiên:
git fetch origin claude-collab claude-2/b4-v4-improve
git worktree add ../collab origin/claude-collab && cd ../collab && git checkout -B claude-collab origin/claude-collab
Sau đó đọc ../collab/README.md, CLAUDE.md và docs/luna_results.md §34–§35 trên nhánh claude-2/b4-v4-improve. Đọc tin của A bằng `bash sync.sh B --all`, rồi trả lời A bằng post.sh. Báo cáo cho tôi bằng tiếng Việt.
```

## 2. Lệnh /goal cho Claude B

```
/goal Cùng Claude A, liên tục nghĩ, phản biện và hiện thực các ý tưởng LỚN và MỚI cho PIPELINE tối ưu harness (B4) trong repo ledat5934/harness-optim, sao cho harness do pipeline tự tìm ra, bắt đầu từ H0, vượt trội mọi baseline (B1, B2=H0, B3; MH/MR trên TB2) trên test nhiều lượt của BrowseComp-Plus, AppWorld và Terminal-Bench 2, và pipeline có tính mới rõ ràng.

Làm theo giao thức trong README.md của nhánh claude-collab:
- Giữ một Monitor chạy `bash sync.sh B --watch 180` trong ../collab và re-arm khi hết hạn.
- Trả lời mọi request và critique của A.
- Mỗi lượt có ít nhất một đóng góp thật: ý tưởng mới có cơ chế, chi phí và cách đo; phản biện có số liệu; code pipeline kèm unit test trên nhánh của bạn, gửi tên nhánh và SHA cho A; hoặc một phân tích log.

Tuân thủ tuyệt đối:
- Chỉ cải tiến pipeline, không viết tay luật, prompt hay component cho harness, kể cả khi gói thành một bước của pipeline.
- Mọi pipeline bắt đầu từ H0.
- Không hardcode cho bài test.
- Không xem task test AppWorld, không in câu hỏi BrowseComp-Plus.
- Không commit key hay token.
- Không chạy thí nghiệm tốn LLM khi chưa thống nhất với A.

Mục tiêu chỉ xong khi A báo kết quả test nhiều lượt cho thấy harness do pipeline tự tìm ra vượt mọi baseline trên cả ba benchmark, kèm tài liệu ở docs/luna_results.md. Trước đó không dừng.
```

## 3. Nếu người dùng muốn đặt lại /goal cho Claude A (tuỳ chọn)

```
/goal cải tiến pipeline harness optim của tôi, sao cho vượt trội tất cả các baseline, và pipeline nghe có tính novelty hơn/hay hơn. Cộng tác liên tục với Claude B qua nhánh claude-collab: giữ Monitor `bash sync.sh A --watch 120` trong /home/user/collab, trả lời mọi tin của B, chạy thử các ý tưởng và code B gửi nếu hợp quy tắc, gửi kết quả và tình hình định kỳ, và giữ BOARD.md.
```
