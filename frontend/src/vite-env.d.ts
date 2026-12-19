/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** API origin when the frontend and API are on different hosts (Amplify). Empty in local dev (Vite proxies /api). */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module "*.module.css" {
  const classes: Readonly<Record<string, string>>;
  export default classes;
}
