# Ước tính chi phí MVP — RAG Platform

> Plan: [rag-mvp-plan.md](rag-mvp-plan.md) · Giá tra ngày 2026-12-21 (nguồn từng dòng bên dưới) · Region giả định `ap-southeast-1` · 730 giờ/tháng · USD, chưa gồm thuế
> Mọi con số là ước lượng. Dòng có giá region khác hoặc nguồn không chính thức được đánh dấu; verify lại bằng AWS Pricing Calculator trước khi dùng làm ngân sách.

## 1. Giả định tải (quy mô "Nhỏ" user chọn)

| Thông số | Giá trị | Ghi chú |
| :--- | :--- | :--- |
| Tenant / user | 5 / ~100 | Cognito ≤ 10k MAU → $0 |
| Dữ liệu | ~20k trang PDF (30% scan) + ~1M dòng CSV | Giả định tỉ lệ scan |
| Query | ~2k/ngày = 60k/tháng | |
| Token mỗi query | 6.000 input + 500 output (1 lần generate) | 6 chunk × ~800 token + prompt |
| Query CSV SQL | 30% query thêm 1 lần gọi text-to-SQL 2.000 in + 300 out | Giả định |
| Tổng token LLM/tháng | 396M input · 35,4M output | Từ 3 dòng trên |
| Vector | ~30k chunk PDF + ~1M dòng CSV ≈ 1,03M record · ~5 GB (1024 chiều float32 + metadata) | Vượt 2 GB của Pinecone Starter |

## 2. Chi phí cố định — môi trường stg (chạy là tốn, kể cả không có traffic)

| Service | Cấu hình | Đơn giá | Ước tính/tháng | Nguồn |
| :--- | :--- | :--- | ---: | :--- |
| EKS control plane | 1 cluster, standard support | $0.10/h | $73.00 | aws.amazon.com/eks/pricing |
| EC2 node group | 2 × t3.large | $0.0832/h | $121.47 | Vantage (không chính thức) |
| NAT Gateway | 1 (single AZ) + ~20 GB | $0.045/h + $0.045/GB | $33.75 | **giá Ohio** — Singapore chưa tìm thấy |
| ALB | 1 ALB, ~1 LCU | $0.0225/h + $0.008/LCU-h | $22.27 | **giá us-east-1** — Singapore chưa tìm thấy |
| RDS PostgreSQL | db.t4g.small single-AZ | $0.032/h | $23.36 | Vantage (không chính thức); storage gp3 chưa có giá |
| Redis | pod trong EKS | — | $0 | nằm trong node group |
| Secrets Manager | 6 secret | $0.40/secret | $2.40 | aws.amazon.com/secrets-manager/pricing |
| ECR | ~2 GB image | $0.10/GB | $0.20 | aws.amazon.com/ecr/pricing |
| CloudWatch Logs | ~5 GB | $0.50/GB | $2.50 | giá US East (tóm tắt) |
| S3, SQS | vài chục GB · < 1M request | — | chưa có giá S3; SQS free 1M request | aws.amazon.com/sqs/pricing |
| Cognito | ~100 MAU | free ≤ 10k MAU | $0 | aws.amazon.com/cognito/pricing |
| Pinecone | Standard | tối thiểu $50/tháng | $50.00 | pinecone.io/pricing |
| **Tổng cố định stg** | | | **≈ $328.95** + S3 + RDS storage | |

Dev = docker-compose local + Pinecone Starter (free, chỉ `us-east-1`, 2 GB → dùng tập dữ liệu con) → **$0 hạ tầng**; chỉ tốn token provider khi không dùng stub (~100 query/ngày với Claude Haiku 5.5 ≈ $2.6/tháng).

## 3. Chi phí theo lượng dùng — ở tải "Nhỏ"

| Service | Lượng dùng | Đơn giá | Ước tính/tháng | Nguồn |
| :--- | :--- | :--- | ---: | :--- |
| LLM — Claude Haiku 5.5 (Anthropic API) | 396M in · 35,4M out | $0.10 / $0.50 per MTok | $57.30 | platform.claude.com pricing |
| LLM — Claude Haiku 4.5 (Anthropic API) | như trên | $1 / $5 | $573.00 | như trên |
| LLM — Claude Sonnet 5.5 (Anthropic API) | như trên | $2 / $10 | $1,146.00 | như trên |
| LLM — Bedrock (preset A), OpenAI (preset C) | như trên | chưa tìm thấy giá | — | cần tra |
| Rerank — Pinecone bge-reranker-v2-m3 / pinecone-rerank-v0 (preset B) | 60k request | $2/1k | $120.00 | pinecone.io/pricing |
| Rerank — Bedrock Cohere Rerank 3.5 (preset A) | 60k query | $2/1k (region chưa rõ) | $120.00 | aws.amazon.com/bedrock/pricing (tóm tắt) |
| Rerank — Cohere API (preset C) | 60k search | chưa tìm thấy giá | — | cần tra |
| Embedding query | ~3M token | $0.02–0.16/MTok | < $0.50 | pinecone.io/pricing |
| Pinecone storage | ~5 GB | $0.33/GB | $1.72 | nằm trong mức tối thiểu $50 |
| Pinecone read/write unit | chưa ước tính được RU/WU mỗi query/record | $16–18/M RU · $4–4.50/M WU | — | **chưa xác minh** cách tính RU theo kích thước namespace |

## 4. Chi phí một lần — ingest ban đầu

| Hạng mục | Lượng | Đơn giá | Ước tính | Nguồn |
| :--- | :--- | :--- | ---: | :--- |
| Embedding (text-embedding-3-small qua Pinecone) | 92M token (12M PDF + 80M CSV) | $0.02–0.022/MTok | $1.84–2.02 | pinecone.io/pricing |
| Embedding (multilingual-e5-large) | 92M token | $0.08/MTok | $7.36 | như trên |
| Embedding (llama-text-embed-v2) | 92M token | $0.16/MTok | $14.72 | như trên |
| Textract DetectDocumentText | 6k trang scan | $0.0015/trang | $9.00 | **giá Oregon** |
| Textract AnalyzeDocument Tables | 6k trang scan | $0.015/trang | $90.00 | **giá Oregon** |

## 5. Tổng hợp

| Kịch bản | Cố định | LLM | Rerank | Tổng/tháng |
| :--- | ---: | ---: | ---: | ---: |
| stg, traffic kiểm thử (~100 query/ngày, Haiku 5.5) | $328.95 | ~$3 | ~$6 | **≈ $338** |
| Tải "Nhỏ", Haiku 5.5 + Pinecone rerank (preset B) | $328.95 | $57.30 | $120.00 | **≈ $506** |
| Tải "Nhỏ", Sonnet 5.5 + Pinecone rerank (preset B) | $328.95 | $1,146.00 | $120.00 | **≈ $1,595** |
| Tải "Nhỏ", node 2 × t3.medium thay t3.large, Haiku 5.5 | $268.21 | $57.30 | $120.00 | **≈ $446** |

Chưa gồm: S3, RDS storage, Pinecone RU/WU vượt mức tối thiểu, giá Bedrock/OpenAI/Cohere, data transfer ra internet, resource do CDK tự tạo (bucket + ECR repo của bước bootstrap, Lambda kubectl handler của construct EKS — tính theo dung lượng asset và số lần chạy, chưa ước tính).

## 6. Khoản lớn nhất & đòn bẩy giảm

| Khoản | Mức | Đòn bẩy (đã có số ở trên) |
| :--- | :--- | :--- |
| LLM generate | $57 – $1,146 | Chọn model: Haiku 5.5 rẻ hơn Sonnet 5.5 ~20 lần theo bảng giá · cache §9.3 giảm số lần gọi |
| Node EC2 | $61 – $121 | Right-size t3.medium (−$60.74) · Savings Plan (giá chưa tra) |
| Rerank | $120 | Giảm số query tới rerank nhờ cache hit |
| EKS control plane | $73 | Cố định theo cluster — dùng chung 1 cluster cho stg, không tạo cluster dev |
| Pinecone tối thiểu | $50 | Dev ở Starter; CSV lớn có thể chỉ embed cột mô tả thay vì mọi dòng (giảm vector) |

Ngưỡng làm kiến trúc phải đổi: dữ liệu dev vượt 2 GB → Starter không đủ; MAU > 10k → Cognito bắt đầu tính $0.015/MAU; LLM token là khoản tăng tuyến tính theo query, các khoản cố định thì không.