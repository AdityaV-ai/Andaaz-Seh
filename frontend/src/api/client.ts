/** The only module that talks to the network. */
import { identity } from "../lib/identity";
import type {
  AppConfig,
  AuthorView,
  CommentView,
  CommunityCard,
  CreatedAuthor,
  CreatedView,
  LoveView,
  RecipeSummary,
  RecipeView,
  UpdateRecipe,
  UploadTarget,
  VideoInfo,
} from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const AUTHOR_HEADER = "X-Andaaz-Author";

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
    const token = identity.token();
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { [AUTHOR_HEADER]: token } : {}),
        ...init?.headers,
      },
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
  createAudio: (contentType: string, sizeBytes: number, language = "auto") =>
    request<CreatedView>("/api/recipes", {
      method: "POST",
      body: JSON.stringify({ source: "audio", content_type: contentType, size_bytes: sizeBytes, language }),
    }),
  lookupVideo: (url: string) => request<VideoInfo>("/api/videos/lookup", { method: "POST", body: JSON.stringify({ url }) }),
  createVideo: (url: string, text?: string) =>
    request<CreatedView>("/api/recipes", {
      method: "POST",
      body: JSON.stringify(text === undefined ? { source: "video", url } : { source: "video", url, text }),
    }),
  uploaded: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/uploaded`, { method: "POST" }),
  update: (id: string, patch: UpdateRecipe) =>
    request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  retry: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/retry`, { method: "POST" }),

  // community
  createAuthor: (displayName: string) =>
    request<CreatedAuthor>("/api/authors", { method: "POST", body: JSON.stringify({ display_name: displayName }) }),
  renameMe: (displayName: string) =>
    request<AuthorView>("/api/authors/me", { method: "PATCH", body: JSON.stringify({ display_name: displayName }) }),
  community: (params: { q?: string; lang?: string; sort?: "new" | "loved" }) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return request<CommunityCard[]>(`/api/community?${qs}`);
  },
  publish: (id: string, shareTranscript: boolean) =>
    request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/publish`, {
      method: "POST",
      body: JSON.stringify({ share_transcript: shareTranscript }),
    }),
  unpublish: (id: string) => request<RecipeView>(`/api/recipes/${encodeURIComponent(id)}/unpublish`, { method: "POST" }),
  love: (id: string) => request<LoveView>(`/api/recipes/${encodeURIComponent(id)}/love`, { method: "POST" }),
  comments: (id: string) => request<CommentView[]>(`/api/recipes/${encodeURIComponent(id)}/comments`),
  addComment: (id: string, text: string) =>
    request<CommentView>(`/api/recipes/${encodeURIComponent(id)}/comments`, { method: "POST", body: JSON.stringify({ text }) }),
  deleteComment: (id: string, commentId: string) =>
    request<void>(`/api/recipes/${encodeURIComponent(id)}/comments/${encodeURIComponent(commentId)}`, { method: "DELETE" }),
  reportComment: (id: string, commentId: string) =>
    request<void>(`/api/recipes/${encodeURIComponent(id)}/comments/${encodeURIComponent(commentId)}/report`, { method: "POST" }),
};

/** Make sure this device has a community identity, creating one with `name` if needed. */
export async function ensureIdentity(name: string): Promise<void> {
  const current = identity.get();
  if (current) {
    if (name.trim() && name.trim() !== current.name) {
      const me = await api.renameMe(name.trim());
      identity.set({ ...current, name: me.display_name });
    }
    return;
  }
  const created = await api.createAuthor(name.trim());
  identity.set({ token: created.token, authorId: created.author.author_id, name: created.author.display_name });
}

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
