# harness-optim: quy tắc làm việc

- **Chỉ cải tiến PIPELINE cải tiến harness, không cải tiến trực tiếp harness.** (Quy tắc của người dùng, áp dụng
  vĩnh viễn, kể cả sau mọi lượt compact.) Mọi cải thiện phải là thay đổi của pipeline: cách nó định vị lỗi, đề xuất,
  dựng, đánh giá, chọn và ghép. Không tự đọc lượt trượt rồi viết luật, component, prompt hay câu chữ cho harness bằng
  tay, kể cả khi gói nó thành một "bước" của pipeline (như v12 end review, v13 give-up gate, v14 metacog). Harness cuối
  chỉ được chứa những gì pipeline tự tìm ra. So sánh với baseline chỉ tính phần pipeline tự làm, và phải nói rõ phần
  nào (nếu có) không phải do pipeline tự làm.
- **Mọi pipeline cải tiến bắt đầu từ cùng một harness gốc: H0.** (Quy tắc của người dùng, áp dụng vĩnh viễn, kể cả
  sau mọi lượt compact.) B1, B2, B3, B4 và mọi phiên bản sau đều tối ưu từ H0, không từ harness của phương pháp khác
  hay từ một harness đã được sửa tay.
- **Pipeline của chúng ta được sửa mọi thứ của harness, kể cả thêm tool, thêm skill.** (Quyết định của người dùng,
  28/12/2026.) Harness gồm sáu thành phần: trí nhớ, ngữ cảnh, vòng lặp, chính sách công cụ, công cụ, kiểm tra và chốt đáp
  án. Công cụ tìm kiếm mới trên BrowseComp-Plus được coi là tool do harness viết thêm; kho tài liệu và cách chấm của
  benchmark giữ nguyên. Khi báo cáo phải nói rõ baseline chưa được sửa công cụ này.
- **Khái quát hoá, không hardcode cho bài test.** Mọi cải tiến ý tưởng hay implement (harness, candidate, proposer,
  router, baseline) không được chứa ID task, tên test, chuỗi đáp án, đường dẫn/tên file benchmark hay entity cụ thể
  của bài test. Thay đổi phải ở dạng nguyên tắc `precondition (chạy được trên trajectory) -> action`. Xem `docs/idea_v2.md` mục 3.1.
- Không xem nội dung task test AppWorld; không in câu hỏi BrowseComp-Plus.
- Không commit API key/token; `runs/` và `trajectories/` giữ gitignored.
