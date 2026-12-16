const API_BASE = import.meta.env.VITE_API_URL ?? "/api";

let token: string | null = localStorage.getItem("bim_token");

export function setToken(next: string | null) {
  token = next;
  if (next) {
    localStorage.setItem("bim_token", next);
  } else {
    localStorage.removeItem("bim_token");
  }
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    setToken(null);
    throw new ApiError(401, "Phiên đăng nhập đã hết hạn");
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      detail = data.detail ?? detail;
    } catch {
      // Keep the fallback message.
    }
    throw new ApiError(response.status, String(detail));
  }

  return (await response.json()) as T;
}

export interface User {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  model_count: number;
}

export interface Document {
  id: string;
  project_id: string;
  parent_id: string | null;
  name: string;
  path: string;
  type: string;
  mime_type: string | null;
  size: number;
  sha256: string | null;
  created_at: string;
}

export interface Model {
  id: string;
  project_id: string;
  original_filename: string;
  sha256: string;
  status: string;
  error: string | null;
  schema: string | null;
  element_count: number;
  geometry_count: number;
  mapping_complete: boolean;
  family_id: string | null;
  is_current: boolean;
  reused: boolean;
  created_at: string;
}

export interface Element {
  global_id: string;
  type: string;
  name: string | null;
  tag: string | null;
  psets: Record<string, unknown>;
  quantities: Record<string, unknown>;
}

export interface MappingElement {
  node: string | null;
  global_id: string;
  type: string;
  name: string | null;
  tag: string | null;
  psets: Record<string, unknown>;
  quantities: Record<string, unknown>;
}

export interface Mapping {
  schema: string;
  model_id: string | null;
  complete: boolean;
  elements: MappingElement[];
}

export async function login(email: string, password: string): Promise<void> {
  const response = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    let detail = "Đăng nhập thất bại";
    try {
      const data = await response.json();
      detail = data.detail ?? detail;
    } catch {
      // Keep fallback.
    }
    throw new ApiError(response.status, String(detail));
  }
  const data = (await response.json()) as { access_token: string };
  setToken(data.access_token);
}

export interface ProjectListResponse {
  items: Project[];
}

export async function fetchMe(): Promise<User> {
  return request<User>("/auth/me");
}

export async function fetchUsers(): Promise<User[]> {
  return request<User[]>("/admin/users");
}

export async function createUser(
  email: string,
  password: string,
  role: "admin" | "user" = "user",
): Promise<User> {
  return request<User>("/admin/users", {
    method: "POST",
    body: JSON.stringify({ email, password, role }),
  });
}

export async function updateUser(
  userId: string,
  payload: { password?: string; role?: "admin" | "user"; is_active?: boolean },
): Promise<User> {
  return request<User>(`/admin/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchDocuments(
  projectId: string,
  parentId: string | null = null,
  search = "",
): Promise<Document[]> {
  const params = new URLSearchParams();
  if (parentId) params.set("parent_id", parentId);
  if (search) params.set("search", search);
  const query = params.toString();
  return request<Document[]>(`/projects/${projectId}/documents${query ? `?${query}` : ""}`);
}

export async function createFolder(
  projectId: string,
  name: string,
  parentId: string | null = null,
): Promise<Document> {
  return request<Document>(`/projects/${projectId}/documents/folders`, {
    method: "POST",
    body: JSON.stringify({ name, parent_id: parentId }),
  });
}

export async function uploadDocument(
  projectId: string,
  file: File,
  parentId: string | null = null,
): Promise<Document> {
  const form = new FormData();
  form.append("file", file);
  if (parentId) form.append("parent_id", parentId);
  return request<Document>(`/projects/${projectId}/documents`, {
    method: "POST",
    body: form,
  });
}

export async function downloadDocument(documentId: string, filename: string): Promise<void> {
  const response = await fetch(`${API_BASE}/documents/${documentId}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) {
    throw new ApiError(response.status, "Không tải được tài liệu");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function fetchProjects(): Promise<Project[]> {
  const data = await request<Project[] | { items: Project[] }>("/projects");
  return Array.isArray(data) ? data : data.items;
}

export async function createProject(name: string, description: string): Promise<Project> {
  return request<Project>("/projects", {
    method: "POST",
    body: JSON.stringify({ name, description: description || null }),
  });
}

export async function fetchModels(projectId: string): Promise<Model[]> {
  return request<Model[]>(`/projects/${projectId}/models`);
}

export async function uploadModel(projectId: string, file: File): Promise<Model> {
  const form = new FormData();
  form.append("file", file);
  return request<Model>(`/projects/${projectId}/models`, {
    method: "POST",
    body: form,
  });
}

export async function fetchModel(modelId: string): Promise<Model> {
  return request<Model>(`/models/${modelId}`);
}

export async function fetchElements(
  modelId: string,
  options: { search?: string; type?: string; limit?: number } = {},
): Promise<{ items: Element[]; total: number }> {
  const params = new URLSearchParams();
  if (options.search) params.set("search", options.search);
  if (options.type) params.set("type", options.type);
  params.set("limit", String(options.limit ?? 500));
  const data = await request<{ items: Element[]; total: number }>(
    `/models/${modelId}/elements?${params.toString()}`,
  );
  return data;
}

export async function fetchMapping(modelId: string): Promise<Mapping> {
  const response = await fetch(`${API_BASE}/models/${modelId}/mapping`, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) {
    throw new ApiError(response.status, "Không tải được mapping");
  }
  return (await response.json()) as Mapping;
}

export async function fetchGlbBlob(modelId: string): Promise<Blob> {
  const response = await fetch(`${API_BASE}/models/${modelId}/glb`, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) {
    throw new ApiError(response.status, "Không tải được file GLB");
  }
  return response.blob();
}

export function glbUrl(modelId: string): string {
  return `${API_BASE}/models/${modelId}/glb`;
}