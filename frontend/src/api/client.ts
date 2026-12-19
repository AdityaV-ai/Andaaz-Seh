/** The only module that talks to the network. */
import type { AppConfig, CreatedView, RecipeSummary, RecipeView, UpdateRecipe, UploadTarget } from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const OFFLINE_MESSAGE = "We can't reach the Andaaz Se server. Check your connection and try again.";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "NETWORK", OFFLINE_MESSAGE);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const hasMessage = typeof body?.message === "string";
    const code = typeof body?.code === "string" ? body.code : "HTTP_" + response.status;
    // A gateway/proxy error with no body means the API itself is down or unreachable.
    const fallback = response.status >= 500 ? OFFLINE_MESSAGE : "Something went wrong. Please try again.";
    const message = hasMessage ? body.message : fallback;
    throw new ApiError(response.status, code, message);
  }
  return body as T;
}

export const api = {
  config: () => request<AppConfig>("/api/config"),
  get: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}`),
  book: (ids: string[]) =>
    ids.length ? request<RecipeSummary[]>(`/api/recipes?ids=${ids.map(encodeURIComponent).join(",")}`) : Promise.resolve([]),
  createText: (text: string, cookName?: string) =>
    request<CreatedView>("/api/recipes", {
      method: "POST",
      body: JSON.stringify({ source: "text", text, cook_name: cookName || null }),
    }),
  createAudio: (contentType: string, sizeBytes: number) =>
    request<CreatedView>("/api/recipes", {
      method: "POST",
      body: JSON.stringify({ source: "audio", content_type: contentType, size_bytes: sizeBytes }),
    }),
  uploaded: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/uploaded`, { method: "POST" }),
  update: (id: string, patch: UpdateRecipe) =>
    request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  retry: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/retry`, { method: "POST" }),
};

/** PUT the audio straight to storage (S3 or the local server), reporting progress 0..1. */
export function uploadBlob(target: UploadTarget, blob: Blob, onProgress: (fraction: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(target.method, target.url);
    for (const [k, v] of Object.entries(target.headers)) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress(1);
        resolve();
      } else {
        reject(new ApiError(xhr.status, "UPLOAD_FAILED", "The recording didn't upload. Please try again."));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "NETWORK", OFFLINE_MESSAGE));
    xhr.send(blob);
  });
}
