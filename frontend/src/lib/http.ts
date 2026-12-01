
export class ApiError extends Error {
  constructor(message: string, public status: number, public data: unknown) {
    super(message);
    this.name = "ApiError";
  }
}
const API_URL = process.env.NEXT_PUBLIC_API_URL;

export const SERVER_UNREACHABLE =
  "Could not reach the Trialshopy server. Check your connection and try again; if it keeps happening, the server may be down or misconfigured.";

export async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  if (!API_URL) {
    throw new Error("API URL is not configured");
  }

  const headers = new Headers(options.headers);

  // Set JSON content type unless sending FormData
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL.replace(/\/$/, "")}${endpoint}`, { ...options, headers });
  } catch (error) {
    // Aborts are intentional; every other fetch rejection is a network/CORS failure ("Failed to fetch").
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(SERVER_UNREACHABLE, 0, null);
  }

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = data?.detail;

    const errorMessage =
      typeof detail === "string"
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `API Error: ${response.status}`;

    throw new ApiError(errorMessage, response.status, data);
  }

  return data as T;
}
