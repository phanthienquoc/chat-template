# Solution Architecture Q&A / Hỏi đáp Kiến trúc Giải pháp

This directory is the decision and clarification queue for the Solution Architect (SA). Whenever implementation, architecture, security, infrastructure, API contracts, data lifecycle, or acceptance criteria require a user decision, create a focused Q&A document here instead of leaving the question only in chat.

Thư mục này là nơi tập trung các câu hỏi cần người dùng quyết định hoặc làm rõ cho Solution Architect (SA). Khi implementation, kiến trúc, bảo mật, hạ tầng, API contract, vòng đời dữ liệu hoặc tiêu chí nghiệm thu cần quyết định, hãy tạo tài liệu Q&A riêng tại đây thay vì chỉ hỏi trong chat.

## File naming / Quy tắc đặt tên

- Use `QA-NNNN-short-topic.md`, with a monotonically increasing number (e.g. `QA-0001-document-retention.md`).
- One focused decision or tightly related set of questions per file.
- Keep every file bilingual: Vietnamese first, then English (or paired sections for each question).
- Link the Q&A from the relevant architecture document, issue, and task-ledger entry.

- Đặt tên theo mẫu `QA-NNNN-chu-de-ngan.md`, số thứ tự tăng dần (ví dụ `QA-0001-document-retention.md`).
- Mỗi file tập trung vào một quyết định hoặc nhóm câu hỏi liên quan chặt chẽ.
- Mọi file phải song ngữ: tiếng Việt trước, sau đó tiếng Anh (hoặc trình bày hai phần tương ứng cho từng câu hỏi).
- Liên kết Q&A từ tài liệu kiến trúc, issue và task ledger có liên quan.

## Required template / Mẫu bắt buộc

```markdown
# QA-NNNN — <Decision title / Tiêu đề quyết định>

- Status / Trạng thái: OPEN | ANSWERED | SUPERSEDED
- Owner / Phụ trách: Solution Architect
- Related tasks / Task liên quan: ...
- Related docs/issues / Tài liệu-issue liên quan: ...

## Context / Bối cảnh
...

## Questions / Câu hỏi
1. **VN:** ...
   **EN:** ...

## Options and impact / Phương án và tác động
- Option A / Phương án A: ...
- Option B / Phương án B: ...

## SA recommendation / Khuyến nghị của SA
...

## User decision / Quyết định của người dùng
- Decision / Quyết định: PENDING
- Rationale / Lý do: ...

## Consequences and follow-up / Hệ quả và việc tiếp theo
...
```

## Workflow / Quy trình

1. SA inspects the repository and existing decisions before asking; do not ask questions already answered in docs, issues, code, or prior Q&A files.
2. Create the Q&A file with context, a precise decision question, viable options, trade-offs, and an SA recommendation.
3. Mark unresolved items `OPEN` and list them in the SA status report with links. Do not block unrelated implementation.
4. After the user answers, update the same file to `ANSWERED`, record the exact decision and rationale, then update affected architecture/contracts/issues/task ledger.
5. If a decision changes, mark the old Q&A `SUPERSEDED` and link the replacement; never silently rewrite decision history.
6. Do not invent user approval. Until explicitly answered, treat the recommendation as provisional.

1. SA phải kiểm tra repository và các quyết định đã có trước khi hỏi; không hỏi lại nội dung đã được trả lời trong docs, issues, code hoặc Q&A cũ.
2. Tạo file Q&A với bối cảnh, câu hỏi quyết định rõ ràng, các phương án khả thi, đánh đổi và khuyến nghị của SA.
3. Nội dung chưa được trả lời để trạng thái `OPEN` và liệt kê trong báo cáo trạng thái SA kèm link. Không chặn các task độc lập.
4. Sau khi người dùng trả lời, cập nhật chính file đó sang `ANSWERED`, ghi chính xác quyết định và lý do, sau đó cập nhật architecture/contracts/issues/task ledger bị ảnh hưởng.
5. Nếu quyết định thay đổi, đánh dấu Q&A cũ là `SUPERSEDED` và liên kết tới file thay thế; không âm thầm viết lại lịch sử quyết định.
6. Không tự suy diễn rằng người dùng đã phê duyệt. Khi chưa có câu trả lời rõ ràng, khuyến nghị chỉ mang tính tạm thời.

## Quality bar / Tiêu chí chất lượng

Questions must be actionable and answerable. Prefer one decision per question; define technical terms; identify the default recommendation; explain what implementation is blocked and what can continue. Never include secrets, credentials, personal data, or production identifiers.

Câu hỏi phải cụ thể, có thể hành động và có thể trả lời. Ưu tiên mỗi câu hỏi một quyết định; giải thích thuật ngữ kỹ thuật; nêu phương án mặc định được đề xuất; chỉ rõ phần implementation nào đang bị chặn và phần nào vẫn tiếp tục được. Không đưa secrets, credentials, dữ liệu cá nhân hoặc định danh production vào Q&A.
