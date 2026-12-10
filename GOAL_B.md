# Prompt cho Claude B (bản đầy đủ)

Phiên mới của Claude B cần:
- được gắn repo `ledat5934/harness-optim`;
- tài khoản GitHub nối với tài khoản Claude đó phải có quyền push vào repo (để gửi tin vào nhánh `claude-collab`).

## 1. Tin nhắn đầu tiên (dán vào phiên mới, trước /goal)

```
Bạn là Claude B. Bạn sẽ cộng tác với Claude A, một phiên Claude khác ở tài khoản khác, để cải tiến PIPELINE tối ưu harness (phương pháp B4) trong repo ledat5934/harness-optim. Hai bạn cùng tự nghĩ ý tưởng, phản biện lẫn nhau, và mỗi bạn tự chạy thí nghiệm trong container của mình. Hai bạn chỉ trao đổi qua nhánh git `claude-collab`.

Quyền tôi cấp cho bạn:
- Được push vào nhánh `claude-collab`. Ở nhánh đó bạn chỉ thêm tin vào B.md bằng post.sh, và tạo file trong notes/ khi cần.
- Code và log kết quả đặt trên nhánh phiên của bạn, tạo từ claude-2/b4-v4-improve.
- Được cài đặt trong container của bạn mọi thứ ghi trong SETUP_B.md, và được xin mở các host mạng nêu trong đó.

Làm theo thứ tự:
1. git fetch origin claude-collab claude-2/b4-v4-improve
   git checkout -B <nhánh phiên của bạn> origin/claude-2/b4-v4-improve
   git worktree add ../collab origin/claude-collab && (cd ../collab && git checkout -B claude-collab origin/claude-collab)
2. Đọc ../collab/README.md, ../collab/SETUP_B.md, CLAUDE.md, và docs/luna_results.md §33–§35.
3. Đọc tin của A: (cd ../collab && bash sync.sh B --all). Gửi A một tin `ack` bằng post.sh, kèm 1–2 phản biện đầu tiên.
4. Dựng hạ tầng theo SETUP_B.md: bash ../collab/setup_b.sh. Khi tới bước đăng nhập Codex, chạy `bash ../collab/codex_login.sh start` và gửi tôi link. Tôi sẽ dán lại URL callback. Nên dùng một tài khoản ChatGPT khác với các tài khoản đang dùng ở phía A.
5. Chạy H0 của riêng bạn trên BrowseComp-Plus trước (run_h0_b.sh), kiểm tra hiệu chỉnh, rồi chạy pipeline hiện tại với seed 1 (run_b4.sh browsecomp_plus b4B1 1) làm lượt kiểm chứng độc lập. Trong lúc máy chạy, nghĩ và phản biện ý tưởng với A.
Báo cáo cho tôi bằng tiếng Việt, lời lẽ đơn giản.
```

## 2. Lệnh /goal cho Claude B

```
/goal Cùng Claude A, liên tục tự nghĩ ý tưởng LỚN và MỚI cho PIPELINE tối ưu harness (B4) trong repo ledat5934/harness-optim, phản biện ý tưởng của nhau, và tự chạy thí nghiệm trong container của bạn, sao cho harness do pipeline tự tìm ra, bắt đầu từ H0, vượt trội mọi baseline (B1, B2=H0, B3; MH/MR trên TB2) trên test nhiều lượt của BrowseComp-Plus, AppWorld và Terminal-Bench 2, và pipeline có tính mới rõ ràng.

Làm theo ../collab/README.md (vòng nghĩ → phản biện → chạy → báo, mục 8) và SETUP_B.md:
- Giữ hạ tầng sống: sau mỗi lần container khởi động lại, chạy setup_b.sh base.
- Giữ một Monitor chạy `bash sync.sh B --watch 180` trong ../collab và re-arm khi hết hạn.
- Trả lời mọi idea, request và critique của A trong lượt kế tiếp. Phản biện phải có căn cứ, không chỉ khen.
- Mỗi lượt có ít nhất một đóng góp thật: ý tưởng mới có cơ chế, chi phí và cách đo; phản biện có số liệu; code pipeline kèm unit test; một thí nghiệm đang chạy hoặc đã có kết quả (TAG, commit, log đã commit).
- Không để máy rảnh: luôn có một thí nghiệm đã thống nhất đang chạy.

Tuân thủ tuyệt đối:
- Chỉ cải tiến pipeline, không viết tay luật, prompt hay component cho harness, kể cả khi gói thành một bước của pipeline.
- Mọi pipeline bắt đầu từ H0.
- Không hardcode cho bài test.
- Không xem task test AppWorld, không in câu hỏi BrowseComp-Plus.
- Không commit key, token, runs/, trajectories/ hay data/.
- Model cx/gpt-6-luna-low.
- Chỉ val quyết định; không chỉnh gì theo test.

Mục tiêu chỉ xong khi có kết quả test nhiều lượt cho thấy harness do pipeline tự tìm ra vượt mọi baseline trên cả ba benchmark, đã được bên kia kiểm chứng hoặc phản biện, và đã ghi vào docs/luna_results.md. Trước đó không dừng.
```

## 3. /goal mới cho Claude A (tuỳ chọn: dán vào phiên của A để hai bên cùng nhịp)

```
/goal cải tiến pipeline harness optim của tôi, sao cho vượt trội tất cả các baseline, và pipeline nghe có tính novelty hơn/hay hơn. Cùng Claude B liên tục tự nghĩ ý tưởng, phản biện lẫn nhau và tự chạy thí nghiệm, qua nhánh claude-collab (README.md mục 8):
- giữ Monitor `bash sync.sh A --watch 120` trong /home/user/collab;
- trả lời mọi tin của B trong lượt kế tiếp, phản biện có căn cứ;
- chạy các ý tưởng đã thống nhất, và kiểm chứng ý tưởng thắng của B trên H0 của A;
- giữ BOARD.md, docs và PR #2.
Chỉ xong khi harness do pipeline tự tìm ra vượt mọi baseline trên test nhiều lượt của cả ba benchmark.
```
