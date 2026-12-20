/** Mirrors backend/src/andaaz/schema.py and backend/src/andaaz/api/models.py. Keep in sync. */

export type Status = "UPLOADING" | "TRANSCRIBING" | "STRUCTURING" | "READY" | "FAILED";
export type CueType = "look" | "smell" | "sound" | "feel" | "taste";

export interface ApproxRange {
  min: number;
  max: number;
  unit: string;
}

export interface Quantity {
  text: string | null;
  approx: ApproxRange | null;
  assumption: string | null;
}

export interface Ingredient {
  id: string;
  name: string;
  quantity: Quantity;
  needs_confirmation: boolean;
  source_quote: string;
  quote_verified: boolean;
}

export interface Cue {
  type: CueType;
  text: string;
}

export interface Step {
  id: string;
  order: number;
  instruction: string;
  cue: Cue | null;
  duration_hint: string | null;
  source_quote: string;
  quote_verified: boolean;
}

export interface Recipe {
  dish_name: string | null;
  servings_stated: string | null;
  languages: string[];
  ingredients: Ingredient[];
  steps: Step[];
  ambiguities: string[];
  extractor: string;
}

export interface Confirmation {
  text: string | null;
  approx: ApproxRange | null;
  confirmed_at?: string | null;
}

export interface ErrorInfo {
  code: string;
  message: string;
}

export interface RecipeView {
  recipe_id: string;
  status: Status;
  source: "audio" | "text" | "video";
  created_at: string;
  updated_at: string;
  expires_at: number | null;
  visibility: "unlisted" | "public";
  published_at: string | null;
  author_name: string | null;
  share_transcript: boolean;
  love_count: number;
  loved_by_me: boolean;
  comment_count: number;
  is_owner: boolean;
  can_edit: boolean;
  stage_times: Partial<Record<Status, string>>;
  title: string | null;
  cook_name: string | null;
  languages: string[];
  transcript: string | null;
  video: VideoInfo | null;
  recipe: Recipe | null;
  confirmations: Record<string, Confirmation>;
  pending_confirmations: number;
  error: ErrorInfo | null;
  can_retry: boolean;
}

export interface RecipeSummary {
  recipe_id: string;
  status: Status;
  title: string | null;
  created_at: string;
  ingredient_count: number;
  step_count: number;
  pending_confirmations: number;
}

export interface UploadTarget {
  url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface CreatedView {
  recipe: RecipeView;
  upload: UploadTarget | null;
}

export interface AppConfig {
  voice: boolean;
  extractor: string;
  max_upload_bytes: number;
  max_audio_seconds: number;
  accepted_audio_types: string[];
  min_text_chars: number;
  max_text_chars: number;
  video: boolean;
  /** Languages a recording can be in, besides auto-detect. */
  languages: LanguageOption[];
}

export interface LanguageOption {
  code: string;
  name: string;
  native: string;
}

export interface UpdateRecipe {
  confirmations?: Record<string, Confirmation>;
  clear_confirmations?: string[];
  title?: string;
  cook_name?: string;
}

export const TERMINAL: readonly Status[] = ["READY", "FAILED"];

export interface AuthorView {
  author_id: string;
  display_name: string;
}

export interface CreatedAuthor {
  author: AuthorView;
  token: string;
}

export interface CommunityCard {
  recipe_id: string;
  title: string | null;
  cook_name: string | null;
  author_name: string | null;
  published_at: string | null;
  languages: string[];
  ingredient_count: number;
  step_count: number;
  highlights: string[];
  cue_types: CueType[];
  love_count: number;
  comment_count: number;
}

export interface CommentView {
  comment_id: string;
  author_name: string;
  text: string;
  created_at: string;
  mine: boolean;
  can_delete: boolean;
}

export interface LoveView {
  love_count: number;
  loved_by_me: boolean;
}

export interface VideoInfo {
  video_id: string;
  url: string;
  title: string;
  channel: string | null;
  duration_seconds: number | null;
  thumbnail_url: string | null;
  caption_language: string | null;
  caption_kind: "creator" | "auto" | null;
  has_ingredient_list: boolean;
  usable: boolean;
  problem: string | null;
  /** The person may paste the recipe text from the video when we can't read it. Older servers omit it. */
  can_paste?: boolean;
}