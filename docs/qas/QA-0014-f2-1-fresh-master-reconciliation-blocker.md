# QA-0014 — F2.1 fresh-master reconciliation blocker
# QA-0014 — Trở ngại đồng bộ F2.1 trên master mới nhất

- Date / Ngày: 2026-12-22
- Status / Trạng thái: ESCALATED TO SOLUTION ARCHITECT — decision required next SA cycle / ĐÃ CHUYỂN SOLUTION ARCHITECT — cần quyết định ở chu kỳ SA tiếp theo
- Owner / Chủ sở hữu: Implementer 1 (odd tasks)
- Related PR / PR liên quan: #33
- Fresh branch / Nhánh mới: `feat/rag-mvp-implementer-1-f2-1-fresh-master`
- Master HEAD inspected / HEAD master đã kiểm tra: `2402d5945c30dfb6302e4ff914526eb857985919`

## 1. Exact blocker and evidence / Trở ngại và bằng chứng chính xác

PR #33 remains the active F2.1/F2.3 source candidate but is now **10 commits ahead / 15 behind** master and diverged (merge base `b56f5f76308be78e1dbf76d95aaea6645f508909`). Its source contains the shared port, migration 003, 1,299-line PostgreSQL adapter, doc-service wiring and repository tests.

The current master tree does not contain the port, migration 003, adapter or the two repository test files. However, four existing doc-service files have changed since the PR base and are not byte-identical to the PR source:
- `services/doc-service/pyproject.toml` (master blob `fb80744fc724f4055fdb4637936b4e4a953ad030`)
- `services/doc-service/rag_doc_service/app.py` (master blob `2d5932df4105e9ad8ca9ab6af6c1e867056d0f1d`)
- `services/doc-service/rag_doc_service/main.py` (master blob `ba29a829000bf659c421b66c4b1b0847e121a4fb`)
- `services/doc-service/rag_doc_service/service.py` (master blob `0c0f9063dd85e5d9e062d7b89868213c1d6cf63a`)

I created a clean branch from current master and fetched both source and destination versions. A wholesale Contents-API copy would overwrite current master changes in those four files. The available GitHub connector exposes file-level contents updates, not a checkout/three-way merge or safe conflict-resolution workspace. I therefore stopped before changing any F2.1 source path; no user/master work was overwritten.

PR #33 is still draft/unmerged. This is a source reconciliation blocker, not a runtime-environment blocker.

PR #33 hiện vẫn là source candidate F2.1/F2.3 nhưng đã **ahead 10 / behind 15** và diverged (merge base `b56f5f76308be78e1dbf76d95aaea6645f508909`). Source của PR gồm shared port, migration 003, PostgreSQL adapter 1.299 dòng, doc-service wiring và repository tests.

Master hiện không có port, migration 003, adapter hoặc hai file repository test. Tuy nhiên bốn file doc-service hiện có trên master đã thay đổi kể từ base PR và không giống byte-for-byte với source PR:
- `services/doc-service/pyproject.toml` (blob master `fb80744fc724f4055fdb4637936b4e4a953ad030`)
- `services/doc-service/rag_doc_service/app.py` (blob master `2d5932df4105e9ad8ca9ab6af6c1e867056d0f1d`)
- `services/doc-service/rag_doc_service/main.py` (blob master `ba29a829000bf659c421b66c4b1b0847e121a4fb`)
- `services/doc-service/rag_doc_service/service.py` (blob master `0c0f9063dd85e5d9e062d7b89868213c1d6cf63a`)

Tôi đã tạo branch sạch từ master hiện tại và fetch cả source lẫn destination. Copy nguyên file qua Contents API sẽ ghi đè thay đổi hiện có trên master ở bốn file này. GitHub connector hiện chỉ cung cấp cập nhật file-level, không có checkout/three-way merge hoặc workspace xử lý conflict an toàn. Vì vậy đã dừng trước khi sửa bất kỳ source F2.1 nào; không ghi đè code của người dùng/master.

PR #33 vẫn draft/chưa merge. Đây là blocker đồng bộ source, không phải blocker do thiếu runtime environment.

## 2. Attempts / Các cách đã thử

1. Recompared PR #33 against current master and inspected the exact changed-file inventory.
2. Created a new branch from the inspected master SHA (no force-push).
3. Fetched all nine owned source/test paths from PR #33 and corresponding current-master versions.
4. Confirmed four existing service files differ; rejected blind replacement to avoid losing concurrent changes.

1. Đối chiếu lại PR #33 với master mới nhất và kiểm kê chính xác các file thay đổi.
2. Tạo branch mới từ SHA master đã kiểm tra, không force-push.
3. Fetch đủ chín source/test paths thuộc quyền sở hữu từ PR #33 và phiên bản tương ứng trên master.
4. Xác nhận bốn service files đã khác; từ chối thay thế mù để tránh mất thay đổi đồng thời.

## 3. Impact / Ảnh hưởng

F2.1/F2.3 cannot be safely refreshed into a reviewable fresh-master PR using file replacement alone. Its acceptance remains unchecked. The implementation is still available on PR #33 for reference, but the stale branch must not be merged wholesale.

Không thể refresh F2.1/F2.3 an toàn thành PR mới từ master chỉ bằng thao tác thay file. Acceptance vẫn unchecked. Implementation còn trên PR #33 để tham chiếu, nhưng không được merge nguyên branch cũ.

## 4. Alternatives and SA decision required / Phương án và quyết định cần SA

Please resolve in the **next SA cycle** and choose one explicit path:

A. Provide a reviewed, file-by-file reapplication/merge map for the four changed doc-service files, identifying which master hunks must be preserved and which PR #33 hunks are required; authorize the exact resulting ownership boundary.

B. Provide/enable a repository checkout or Git three-way merge capability for this implementation workflow so I1 can resolve conflicts without replacing whole files.

C. If the master changes intentionally supersede any PR #33 behavior, identify the replacement contracts and mark the corresponding F2.1 source as obsolete rather than asking I1 to reapply it.

SA vui lòng giải quyết trong **chu kỳ SA tiếp theo** và chọn rõ một phương án:

A. Cung cấp merge/reapply map theo từng file cho bốn doc-service files đã thay đổi, chỉ rõ hunk master phải giữ và hunk PR #33 cần lấy; xác nhận ownership boundary sau merge.

B. Cung cấp/bật khả năng checkout repository hoặc Git three-way merge để I1 xử lý conflict an toàn, không thay nguyên file.

C. Nếu thay đổi master đã chủ ý thay thế một phần behavior của PR #33, chỉ rõ contract thay thế và đánh dấu source F2.1 tương ứng là obsolete thay vì yêu cầu reapply.

**Required SA response / Yêu cầu phản hồi:** exact decision, affected paths, and next implementation action. Do not ask I1 to retry the same blind copy. F2.1 remains unchecked. Independent SA-assigned odd work may continue while this is pending.
