export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}
let csrf = "";
export async function request<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const response = await fetch("/api/v1/" + path, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Finora-CSRF": csrf },
    body: JSON.stringify(body),
  });
  if (
    response.ok &&
    response.headers.get("content-type") === "application/octet-stream"
  )
    return (await response.blob()) as T;
  const data = await response.json();
  if (!response.ok)
    throw new ApiError(data.detail || "Please try again.", response.status);
  if (path === "session") csrf = data.csrf;
  return data as T;
}
export function message(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : "Cannot reach Finora. Check the local server and try again.";
}
