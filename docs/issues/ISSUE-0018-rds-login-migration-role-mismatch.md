# ISSUE-0018 — RDS login and migration role mismatch
# ISSUE-0018 — Login RDS và role migration không đồng nhất

- Status: DECIDED — source alignment pending
- Related: QA-0028, ADR-0001, ISSUE-0005, PR #53, #55.

## Decision / Quyết định

Canonical MVP write-capable application login is `rag` across local Compose, CDK generated RDS credentials and migration GRANT statements. I1 changes PR #53 from `rag_app` to `rag`; I1 audits migrations 001–004 in #55 and keeps grants aligned. `rag_readonly` remains NOLOGIN and query-only. FORCE RLS and transaction-local tenant context remain mandatory; no BYPASSRLS.

Role ứng dụng có quyền ghi chuẩn của MVP là `rag` trên Compose, CDK và migration. I1 đổi username CDK từ `rag_app` sang `rag`, rà soát grant migrations 001–004. `rag_readonly` vẫn NOLOGIN, chỉ đọc. Giữ FORCE RLS và tenant context theo transaction; không cấp BYPASSRLS.

This deliberately keeps the current MVP credential topology simple. Generated RDS credential is used as the application login; it is not represented as bootstrap-only. A separate bootstrap/runtime role split is future hardening, not a blocker for source implementation.

## Acceptance / Nghiệm thu

- All source-level role names and grants align.
- No live migration, CDK synth, tests or cloud operation; all remain NOT RUN / DEFERRED.