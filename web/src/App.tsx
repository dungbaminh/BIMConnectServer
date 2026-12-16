import { useEffect, useMemo, useState } from "react";
import {
  createProject,
  fetchElements,
  fetchGlbBlob,
  fetchMapping,
  fetchMe,
  fetchModel,
  fetchModels,
  fetchProjects,
  fetchUsers,
  fetchDocuments,
  glbUrl,
  login,
  setToken,
  uploadDocument,
  uploadModel,
  createFolder,
  downloadDocument,
  createUser,
  updateUser,
  type Element,
  type Model,
  type Project,
  type Document,
  type User,
} from "./api";
import { Viewer } from "./Viewer";

function Login() {
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("change-me");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email, password);
      window.location.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập thất bại");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={handleSubmit}>
        <div className="brand-mark">BI</div>
        <h1>BIM Connect Server</h1>
        <p className="muted">
          Đăng nhập để quản lý dự án và xem mô hình IFC. Bản demo dùng tài khoản
          admin do cấu hình server.
        </p>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </label>
        <label>
          Mật khẩu
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {error && <div className="error">{error}</div>}
        <button className="primary wide" disabled={loading}>
          {loading ? "Đang đăng nhập..." : "Đăng nhập"}
        </button>
        <p className="hint">
          Mặc định: <code>admin@example.com</code> / <code>change-me</code>
        </p>
      </form>
    </div>
  );
}

function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [me, setMe] = useState<User | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [userEmail, setUserEmail] = useState("");
  const [userPassword, setUserPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Project | null>(null);

  async function load() {
    try {
      const [projectList, meUser] = await Promise.all([fetchProjects(), fetchMe()]);
      setProjects(projectList);
      setMe(meUser);
      if (meUser.role === "admin") setUsers(await fetchUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được dự án");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    try {
      const project = await createProject(name.trim(), description.trim());
      setProjects((current) => [project, ...current]);
      setName("");
      setDescription("");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tạo được dự án");
    }
  }

  async function handleCreateUser(event: React.FormEvent) {
    event.preventDefault();
    if (!userEmail.trim() || userPassword.length < 8) return;
    try {
      const user = await createUser(userEmail.trim(), userPassword, "user");
      setUsers((current) => [user, ...current]);
      setUserEmail("");
      setUserPassword("");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tạo được tài khoản");
    }
  }

  async function toggleUser(user: User) {
    try {
      const updated = await updateUser(user.id, { is_active: !user.is_active });
      setUsers((current) => current.map((item) => (item.id === user.id ? updated : item)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không cập nhật được tài khoản");
    }
  }

  if (selected) {
    return <ProjectPage project={selected} onBack={() => setSelected(null)} onLogout={onLogout} />;
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark small">BI</span>
          <div>
            <strong>BIM Connect Server</strong>
            <span>CDE BIM nội bộ cho công trình giao thông</span>
          </div>
        </div>
        <div className="topbar-right">
          <span className="muted">{me ? me.email : "Đang đăng nhập..."}</span>
          <button className="ghost" onClick={onLogout}>
            Đăng xuất
          </button>
        </div>
      </header>

      <main className="page">
        <section className="hero card">
          <div>
            <h2>Dự án của bạn</h2>
            <p className="muted">
              Tải lên file IFC, hệ thống sẽ tự trích thuộc tính và chuyển đổi sang GLB
              để hiển thị trong trình duyệt.
            </p>
          </div>
          <div className="stat">
            <strong>{projects.length}</strong>
            <span>dự án</span>
          </div>
        </section>

        <section className="grid two">
          <form className="card form" onSubmit={handleCreate}>
            <h3>Tạo dự án</h3>
            <label>
              Tên dự án
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Ví dụ: Cầu vượt Nguyễn Văn Cừ"
                required
              />
            </label>
            <label>
              Mô tả
              <textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Địa điểm, giai đoạn, thông tin chung"
              />
            </label>
            {error && <div className="error">{error}</div>}
            <button className="primary">Tạo dự án</button>
          </form>

          <div className="card">
            <h3>Danh sách dự án</h3>
            {projects.length === 0 && <p className="muted">Chưa có dự án nào.</p>}
            <div className="list">
              {projects.map((project) => (
                <button
                  key={project.id}
                  className="list-item"
                  onClick={() => setSelected(project)}
                >
                  <span>
                    <strong>{project.name}</strong>
                    <small>
                      {project.model_count} mô hình · {project.description ?? "Chưa có mô tả"}
                    </small>
                  </span>
                  <span className="arrow">→</span>
                </button>
              ))}
            </div>
          </div>
        </section>
        {me?.role === "admin" && (
          <section className="grid two">
            <form className="card form" onSubmit={handleCreateUser}>
              <h3>Tạo tài khoản người dùng</h3>
              <label>
                Email
                <input
                  type="email"
                  value={userEmail}
                  onChange={(event) => setUserEmail(event.target.value)}
                  placeholder="nguoi-dung@example.com"
                  required
                />
              </label>
              <label>
                Mật khẩu (tối thiểu 8 ký tự)
                <input
                  type="password"
                  value={userPassword}
                  onChange={(event) => setUserPassword(event.target.value)}
                  minLength={8}
                  required
                />
              </label>
              <button className="primary">Tạo tài khoản</button>
            </form>

            <div className="card">
              <h3>Tài khoản</h3>
              <div className="list">
                {users.map((user) => (
                  <div key={user.id} className="list-item">
                    <span>
                      <strong>{user.email}</strong>
                      <small>
                        {user.role === "admin" ? "quản trị viên" : "người dùng"} ·{" "}
                        {user.is_active ? "hoạt động" : "đã khóa"}
                      </small>
                    </span>
                    <button className="ghost" onClick={() => toggleUser(user)}>
                      {user.is_active ? "Khóa" : "Mở"}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

function ProjectPage({
  project,
  onBack,
  onLogout,
}: {
  project: Project;
  onBack: () => void;
  onLogout: () => void;
}) {
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"models" | "documents">("models");
  const [viewerIds, setViewerIds] = useState<string[]>([]);
  const [federation, setFederation] = useState<string[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [docParent, setDocParent] = useState<string | null>(null);
  const [docSearch, setDocSearch] = useState("");
  const [folderName, setFolderName] = useState("");
  const [docRefresh, setDocRefresh] = useState(0);
  const [docLoading, setDocLoading] = useState(false);

  async function load() {
    setLoading(true);
    try {
      setModels(await fetchModels(project.id));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được mô hình");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [project.id]);

  useEffect(() => {
    if (tab !== "documents") return;
    let active = true;
    async function run() {
      setDocLoading(true);
      try {
        const items = await fetchDocuments(project.id, docParent, docSearch);
        if (active) setDocuments(items);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Không tải được tài liệu");
      } finally {
        if (active) setDocLoading(false);
      }
    }
    run();
    return () => {
      active = false;
    };
  }, [tab, project.id, docParent, docSearch, docRefresh]);

  useEffect(() => {
    if (!models.some((model) => model.status === "processing")) return;
    const timer = setInterval(() => {
      fetchModels(project.id)
        .then(setModels)
        .catch(() => {
          // Keep the current list; the next poll will retry.
        });
    }, 2000);
    return () => clearInterval(timer);
  }, [models, project.id]);

  async function handleFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError(null);
    try {
      if (tab === "documents") {
        for (const file of Array.from(files)) {
          await uploadDocument(project.id, file, docParent);
        }
        setDocSearch("");
      } else {
        for (const file of Array.from(files)) {
          const model = await uploadModel(project.id, file);
          setModels((current) => [model, ...current.filter((item) => item.id !== model.id)]);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải lên thất bại");
    } finally {
      setUploading(false);
    }
  }

  async function handleCreateFolder(name: string) {
    if (!name.trim()) return;
    try {
      await createFolder(project.id, name.trim(), docParent);
      setDocSearch("");
      setDocRefresh((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tạo được thư mục");
    }
  }

  async function handleDownload(item: Document) {
    try {
      await downloadDocument(item.id, item.name);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải tài liệu thất bại");
    }
  }

  if (viewerIds.length > 0) {
    return (
      <ViewerPage
        modelIds={viewerIds}
        projectName={project.name}
        onBack={() => setViewerIds([])}
        onLogout={onLogout}
      />
    );
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <button className="ghost back" onClick={onBack}>
            ← Dự án
          </button>
          <div>
            <strong>{project.name}</strong>
            <span>{project.description ?? "Chưa có mô tả"}</span>
          </div>
        </div>
        <div className="topbar-right">
          <button className="ghost" onClick={onLogout}>
            Đăng xuất
          </button>
        </div>
      </header>

      <main className="page">
        <div className="tabs">
          <button
            className={tab === "models" ? "tab active" : "tab"}
            onClick={() => setTab("models")}
          >
            Mô hình
          </button>
          <button
            className={tab === "documents" ? "tab active" : "tab"}
            onClick={() => setTab("documents")}
          >
            Tài liệu
          </button>
        </div>

        {uploading && <div className="info">Đang tải lên...</div>}
        {error && <div className="error">{error}</div>}
        {loading && <div className="info">Đang tải...</div>}

        {tab === "models" ? (
          <section className="card">
            <div className="section-head">
              <div>
                <h2>Mô hình & phiên bản</h2>
                <p className="muted">
                  Chỉ nhận file IFC2x3/IFC4/IFC4.3. Mỗi lần upload tạo một phiên bản
                  mới; file gốc được giữ lại. Chọn nhiều mô hình để liên hợp.
                </p>
              </div>
              <label className="primary file-label">
                Tải lên IFC
                <input
                  type="file"
                  accept=".ifc"
                  multiple
                  disabled={uploading}
                  onChange={(event) => {
                    void handleFiles(event.target.files);
                    event.target.value = "";
                  }}
                />
              </label>
            </div>
            {!loading && models.length === 0 && (
              <div className="empty">
                Chưa có mô hình nào. Hãy tải lên một file IFC để bắt đầu.
              </div>
            )}
            <div className="model-grid">
              {models.map((model) => (
                <div key={model.id} className="card model-card">
                  <div className="section-head compact">
                    <div>
                      <h3>{model.original_filename}</h3>
                      <p className="muted small">
                        {model.schema ?? "Không rõ schema"} · {model.element_count} element ·{" "}
                        {model.geometry_count} mesh
                        {!model.is_current ? " · phiên bản cũ" : ""}
                      </p>
                    </div>
                    <span className={`badge ${model.status}`}>{model.status}</span>
                  </div>
                  {model.error && <div className="error">{model.error}</div>}
                  {!model.mapping_complete && model.status === "ready" && (
                    <div className="warning">
                      Mapping GLB không đầy đủ; nhấp vào hình có thể không xác định đúng element.
                    </div>
                  )}
                  <div className="row">
                    <code className="mono small">{model.sha256.slice(0, 16)}…</code>
                    <button
                      className="primary"
                      disabled={model.status !== "ready"}
                      onClick={() => setViewerIds([model.id])}
                    >
                      {model.status === "ready" ? "Mở trong 3D" : "Đang xử lý"}
                    </button>
                  </div>
                  <label className="check small">
                    <input
                      type="checkbox"
                      checked={federation.includes(model.id)}
                      disabled={model.status !== "ready"}
                      onChange={() =>
                        setFederation((current) =>
                          current.includes(model.id)
                            ? current.filter((id) => id !== model.id)
                            : [...current, model.id],
                        )
                      }
                    />
                    Chọn để liên hợp
                  </label>
                </div>
              ))}
            </div>
            <div className="row">
              <button
                className="primary"
                disabled={federation.length < 2}
                onClick={() => setViewerIds(federation)}
              >
                Liên hợp {federation.length} mô hình
              </button>
              {federation.length > 0 && (
                <button className="ghost" onClick={() => setFederation([])}>
                  Bỏ chọn
                </button>
              )}
            </div>
          </section>
        ) : (
          <section className="card">
            <div className="section-head">
              <div>
                <h2>Tài liệu</h2>
                <p className="muted">
                  {docParent ? "Đang xem trong thư mục" : "Thư mục gốc của dự án"}. Tải lên
                  PDF/DWG/IFC/ảnh và tải xuống; có thể tạo thư mục con.
                </p>
              </div>
              <div className="row">
                <label className="primary file-label">
                  Tải lên tài liệu
                  <input
                    type="file"
                    multiple
                    disabled={uploading}
                    onChange={(event) => {
                      void handleFiles(event.target.files);
                      event.target.value = "";
                    }}
                  />
                </label>
              </div>
            </div>
            <div className="row">
              <input
                className="grow"
                placeholder="Tên thư mục mới"
                value={folderName}
                onChange={(event) => setFolderName(event.target.value)}
              />
              <button className="ghost" onClick={() => void handleCreateFolder(folderName)}>
                Tạo thư mục
              </button>
              {docParent && (
                <button className="ghost" onClick={() => setDocParent(null)}>
                  Ra thư mục gốc
                </button>
              )}
            </div>
            <div className="row">
              <input
                className="grow"
                placeholder="Tìm tài liệu..."
                value={docSearch}
                onChange={(event) => setDocSearch(event.target.value)}
              />
            </div>
            {docLoading && <div className="info">Đang tải tài liệu...</div>}
            {!docLoading && documents.length === 0 && (
              <div className="empty">Chưa có tài liệu trong thư mục này.</div>
            )}
            <div className="list document-list">
              {documents.map((item) => (
                <div key={item.id} className="list-item">
                  <span>
                    <strong>{item.type === "folder" ? "📁 " : "📄 "}{item.name}</strong>
                    <small>
                      {item.type === "folder"
                        ? "Thư mục"
                        : `${item.mime_type ?? "Tệp"} · ${formatBytes(item.size)}`}
                    </small>
                  </span>
                  <span className="row">
                    {item.type === "folder" ? (
                      <button className="ghost" onClick={() => setDocParent(item.id)}>
                        Mở
                      </button>
                    ) : (
                      <button className="ghost" onClick={() => void handleDownload(item)}>
                        Tải xuống
                      </button>
                    )}
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  if (size < 1024 * 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  return `${(size / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function prettyValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}

function ElementDetail({ element }: { element: Element | undefined }) {
  if (!element) {
    return (
      <div className="card">
        <h3>Thuộc tính</h3>
        <p className="muted">Chọn một cấu kiện trong bảng hoặc nhấp vào mô hình 3D.</p>
      </div>
    );
  }

  const psets = Object.entries(element.psets ?? {});
  const quantities = Object.entries(element.quantities ?? {});

  return (
    <div className="card">
      <h3>Thuộc tính</h3>
      <div className="detail-grid">
        <span>GlobalId</span>
        <code className="mono">{element.global_id}</code>
        <span>Loại</span>
        <strong>{element.type}</strong>
        <span>Tên</span>
        <span>{element.name ?? "—"}</span>
        <span>Tag</span>
        <span>{element.tag ?? "—"}</span>
      </div>

      <h4>Property Sets</h4>
      {psets.length === 0 && <p className="muted small">Không có pset.</p>}
      {psets.map(([name, values]) => (
        <div key={name} className="pset">
          <div className="pset-name">{name}</div>
          <pre className="mono small">{prettyValue(values)}</pre>
        </div>
      ))}

      <h4>Quantities</h4>
      {quantities.length === 0 && <p className="muted small">Không có quantity.</p>}
      {quantities.map(([name, values]) => (
        <div key={name} className="pset">
          <div className="pset-name">{name}</div>
          <pre className="mono small">{prettyValue(values)}</pre>
        </div>
      ))}
    </div>
  );
}

interface ViewerElement extends Element {
  model_id: string;
  model_name: string;
}

interface ViewerLoadedItem {
  modelId: string;
  model: Model;
  mapping: import("./api").Mapping;
  elements: ViewerElement[];
  glbUrl: string;
}

interface ViewerElement extends Element {
  model_id: string;
  model_name: string;
}

interface ViewerLoadedItem {
  modelId: string;
  model: Model;
  mapping: import("./api").Mapping;
  elements: ViewerElement[];
  glbUrl: string;
}

function ViewerPage({
  modelIds,
  projectName,
  onBack,
  onLogout,
}: {
  modelIds: string[];
  projectName: string;
  onBack: () => void;
  onLogout: () => void;
}) {
  const [items, setItems] = useState<ViewerLoadedItem[]>([]);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const objectUrls: string[] = [];
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const results = await Promise.allSettled(
          modelIds.map(async (modelId) => {
            const [model, mapping, elementsData, glbBlob] = await Promise.all([
              fetchModel(modelId),
              fetchMapping(modelId),
              fetchElements(modelId, { limit: 500 }),
              fetchGlbBlob(modelId),
            ]);
            const glbUrl = URL.createObjectURL(glbBlob);
            objectUrls.push(glbUrl);
            return {
              modelId,
              model,
              mapping,
              elements: elementsData.items.map((element) => ({
                ...element,
                model_id: modelId,
                model_name: model.original_filename,
              })),
              glbUrl,
            };
          }),
        );
        if (cancelled) return;
        const failures = results.filter(
          (result) => result.status === "rejected",
        );
        const loaded = results
          .filter((result) => result.status === "fulfilled")
          .map((result) => result.value);
        setItems(loaded);
        if (failures.length > 0) {
          setError(`Không tải được ${failures.length} trong ${modelIds.length} mô hình.`);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Không tải được mô hình");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
      objectUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [modelIds.join(",")]);

  const allElements = useMemo(
    () => items.flatMap((item) => item.elements),
    [items],
  );
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return allElements;
    return allElements.filter((element) =>
      [element.global_id, element.type, element.name ?? "", element.model_name]
        .join(" ")
        .toLowerCase()
        .includes(term),
    );
  }, [allElements, search]);

  const selected = allElements.find(
    (element) => `${element.model_id}:${element.global_id}` === selectedKey,
  );

  const viewerItems = useMemo(
    () =>
      items.map((item) => ({
        modelId: item.modelId,
        glbUrl: item.glbUrl,
        mapping: item.mapping,
      })),
    [items],
  );

  if (loading) {
    return (
      <div className="app">
        <main className="page">
          <div className="info">Đang tải mô hình...</div>
        </main>
      </div>
    );
  }

  if (error && items.length === 0) {
    return (
      <div className="app">
        <header className="topbar">
          <div className="brand">
            <button className="ghost back" onClick={onBack}>
              ← Dự án
            </button>
            <div>
              <strong>{projectName}</strong>
            </div>
          </div>
          <button className="ghost" onClick={onLogout}>
            Đăng xuất
          </button>
        </header>
        <main className="page">
          <div className="card">
            <div className="error">{error}</div>
          </div>
        </main>
      </div>
    );
  }

  const title =
    items.length === 1
      ? items[0].model.original_filename
      : `Liên hợp ${items.length} mô hình`;

  return (
    <div className="app viewer-app">
      <header className="topbar">
        <div className="brand">
          <button className="ghost back" onClick={onBack}>
            ← Dự án
          </button>
          <div>
            <strong>{title}</strong>
            <span>
              {items.length} mô hình · {allElements.length} cấu kiện được tải (tối đa 500/model)
            </span>
          </div>
        </div>
        <div className="topbar-right">
          <button className="ghost" onClick={onLogout}>
            Đăng xuất
          </button>
        </div>
      </header>

      {items.some((item) => !item.model.mapping_complete) && (
        <div className="warning banner">
          Một số mô hình có Mapping GLB không đầy đủ. Nhấp vào hình có thể không xác định
          đúng element; bảng cấu kiện vẫn dùng được.
        </div>
      )}

      <main className="viewer-layout">
        <aside className="viewer-panel">
          <div className="panel-section">
            <h3>Danh sách cấu kiện</h3>
            <input
              className="search"
              placeholder="Tìm GlobalId, loại, tên, tên mô hình..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <div className="table">
              {filtered.map((element) => (
                <button
                  key={`${element.model_id}:${element.global_id}`}
                  className={`table-row ${selectedKey === `${element.model_id}:${element.global_id}` ? "selected" : ""}`}
                  onClick={() =>
                    setSelectedKey(`${element.model_id}:${element.global_id}`)
                  }
                >
                  <span className="row-type">{element.type}</span>
                  <span className="row-name">
                    {element.name ?? "—"}
                    <small className="muted"> · {element.model_name}</small>
                  </span>
                  <span className="row-gid mono">{element.global_id.slice(0, 12)}…</span>
                </button>
              ))}
              {filtered.length === 0 && <div className="muted small">Không có kết quả.</div>}
            </div>
          </div>
          <ElementDetail element={selected} />
        </aside>

        <section className="viewer-stage">
          <Viewer
            items={viewerItems}
            selectedKey={selectedKey}
            onSelect={setSelectedKey}
          />
        </section>
      </main>
    </div>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(
    Boolean(localStorage.getItem("bim_token")),
  );

  useEffect(() => {
    if (!authed) return;
    // Verify the stored token once; a 401 clears it in api.ts.
    fetchProjects().catch(() => setAuthed(false));
  }, [authed]);

  if (!authed) {
    return <Login />;
  }

  return (
    <Dashboard
      onLogout={() => {
        setToken(null);
        setAuthed(false);
      }}
    />
  );
}