export type CatalogRow = {
  id: string;
  code?: string;
  name?: string;
  programme_id?: string;
  course_id?: string | null;
  is_active: boolean;
  version: number;
  [key: string]: unknown;
};

function csrfCookie(): string | undefined {
  return document.cookie.split("; ").find((part) =>
    part.startsWith("admiezo_attendance_csrf="))?.split("=")[1];
}

export async function request<T>(path: string, body?: unknown): Promise<T> {
  if (body !== undefined) {
    if (!csrfCookie()) await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
  }
  const response = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: body === undefined ? undefined : {
      "Content-Type": "application/json",
      "X-CSRFToken": decodeURIComponent(csrfCookie() || ""),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}