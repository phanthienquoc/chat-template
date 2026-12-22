/**
 * Mirrors the request fields currently documented by packages/rag-contracts/openapi/query-api.yaml.
 * Keep this DTO aligned with OpenAPI; tenant identity is deliberately absent.
 */
export interface QueryRequest {
  query: string;
  top_k?: number;
  filters?: Record<string, unknown>;
}

/**
 * The OpenAPI currently names SSE event types but does not define their JSON payloads.
 * Preserve raw data until the backend publishes a versioned event schema.
 */
export type QueryEventName = "status" | "citations" | "delta" | "done";

export interface QueryStreamEvent {
  event: QueryEventName;
  data: unknown;
}
