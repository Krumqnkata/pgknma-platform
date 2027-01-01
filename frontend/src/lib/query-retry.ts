import { ApiResponseError } from "@/lib/api";

/**
 * Whether a query is asked again after it failed. „There is no such thing“ (404) or „no rights“ (403) will be the
 * answer the second time too, so the page says it at once; a fault of the site or the connection may pass.
 */
export const shouldRetry = (count: number, error: unknown) =>
  count < 2 && !(error instanceof ApiResponseError && error.status < 500 && error.status !== 429);
