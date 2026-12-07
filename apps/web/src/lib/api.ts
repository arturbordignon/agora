import { ApiError, createClient, type Schemas } from "@agora/api-client";

export const api = createClient();
export { ApiError };
export type { Schemas };

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong. Try again.";
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
