# QA-0010 — Expo mobile application boundary and foundation
# QA-0010 — Ranh giới ứng dụng mobile Expo và nền tảng khởi tạo

- **Status / Trạng thái:** DECISION RECORDED — foundation implementation approved; backend integration remains contract-gated.
- **Date / Ngày:** 2026-12-22
- **Scope / Phạm vi:** Separate Expo client under `apps/mobile`; no backend service redesign.
- **Related:** ADR-0001, QA-0008, QA-0009, `packages/rag-contracts/openapi/doc-service.yaml`, `packages/rag-contracts/openapi/query-api.yaml`.

## 1. Decision / Quyết định

Create a standalone Expo React Native application in `apps/mobile`. It is a client of the existing RAG APIs and must not duplicate Python domain logic, persistence, tenant authorization, ACL decisions, indexing or provider orchestration.

Tạo ứng dụng Expo React Native riêng tại `apps/mobile`. Đây là client của RAG API hiện có; không sao chép domain logic Python, persistence, tenant authorization, ACL, indexing hoặc provider orchestration.

Use the stable Expo SDK 58 line for the initial foundation. SDK 59 is beta as of this decision date and is not selected for the first scaffold. Use Expo Router for file-based navigation and TypeScript. Keep the root Python `uv` workspace unchanged; add an npm workspace limited to `apps/*` only. Do not include Python `packages/*` in npm workspaces.

Dùng nhánh Expo SDK 58 stable cho nền tảng ban đầu. SDK 59 vẫn beta tại ngày quyết định nên không chọn cho scaffold đầu tiên. Dùng Expo Router và TypeScript. Giữ nguyên Python `uv`; chỉ thêm npm workspace giới hạn `apps/*`, không đưa Python `packages/*` vào npm workspace.

## 2. Client architecture / Kiến trúc client

- `src/app`: routes and layouts only.
- `src/components`: reusable presentation components.
- `src/features`: feature-owned UI and application logic.
- `src/lib/api`: typed Fetch client and API error normalization.
- `src/lib/config`: validated public runtime configuration.
- TanStack Query is the remote-server-state layer; Zustand is only for local ephemeral UI state.
- Secrets, access tokens and refresh tokens must never be stored in AsyncStorage or `EXPO_PUBLIC_*`. Add SecureStore only when the approved native OAuth/token contract is ready.
- Never accept tenant ID from a mobile request parameter. The backend derives tenant context from verified identity.
- Keep API response DTOs aligned with OpenAPI. Do not invent endpoints for OAuth, upload completion, document listing/deletion or conversation history.

## 3. Existing API integration limits / Giới hạn tích hợp API hiện có

The currently documented API supports:
1. `POST /v1/documents/uploads` — create a presigned upload URL.
2. `GET /v1/documents/{document_id}/status` — read ingestion status.
3. `POST /v1/query` — SSE response with the event names `status`, `citations`, `delta`, `done`.

The OpenAPI does not yet fully define native OAuth Authorization Code + PKCE, refresh/logout, upload completion, document listing/deletion, conversation history, or the payload schema for each SSE event. The mobile foundation may define internal ports and mock fixtures, but must keep live integrations disabled until those contracts are accepted. Native streaming transport compatibility must be verified on an actual supported runtime before selecting an implementation; do not assume browser EventSource behavior on React Native.

## 4. Workspace and scripts / Workspace và scripts

The root npm workspace includes only `apps/*`; the existing root scripts and Python `uv` commands remain unchanged. Mobile commands are namespaced (for example `mobile:start`) and execute from the mobile workspace.

## 5. Validation / Kiểm chứng

No builds, tests, lint, type checks, dependency installation, native generation, CI, EAS, cloud operations or deployments are authorized in the current no-runtime phase. Author source only and mark all validation **NOT RUN / DEFERRED**.

Không chạy build, test, lint, type-check, cài dependency, native generation, CI, EAS, cloud operation hoặc deployment trong giai đoạn chưa có runtime. Chỉ viết source và ghi mọi validation là **NOT RUN / DEFERRED**.
