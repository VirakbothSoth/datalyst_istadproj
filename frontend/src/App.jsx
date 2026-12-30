import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { ArrowUp, Database, FileText, Plus, Settings, X } from "lucide-react";
import remarkGfm from "remark-gfm";
import { Button } from "./components/ui";
import bgImage from "../bg.jpg";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const API = `${API_BASE}/api`;

function resolveChartUrl(chartUrl, token) {
  const path = chartUrl.startsWith("/api/")
    ? `${API_BASE}${chartUrl}`
    : `${API}${chartUrl.startsWith("/") ? chartUrl : `/${chartUrl}`}`;
  return `${path}?access_token=${encodeURIComponent(token)}`;
}
const suggestions = [
  { label: "Summarize this dataset", prompt: "Give me a quick summary of this dataset." },
  { label: "Find a trend", prompt: "What trends stand out in this dataset?" },
  { label: "Compare categories", prompt: "What is the average price for each category?" },
];
const passwordPlaceholders = [
  "Only knea pukae can enter",
  "no, this password isnt '88889999', this is not a wifi pass",
  "bong sl oun",
  "guess the password (joking)",
];

async function api(path, token, options = {}) {
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const payload = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (!response.ok) throw new Error(payload?.detail || "Something went wrong. Please try again.");
  return payload;
}

export default function App() {
  const [passwordPlaceholder] = useState(() => passwordPlaceholders[Math.floor(Math.random() * passwordPlaceholders.length)]);
  const [token, setToken] = useState(() => sessionStorage.getItem("datalyst-token"));
  const [passwordRequired, setPasswordRequired] = useState(true);
  const [password, setPassword] = useState("");
  const [passwordMask, setPasswordMask] = useState([]);
  const lastAutoAttempt = useRef("");
  const [dataset, setDataset] = useState(null);
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("auto");
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [error, setError] = useState("");
  const [documentDiagnostic, setDocumentDiagnostic] = useState(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [activeConversation, setActiveConversation] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [theme, setTheme] = useState(() => localStorage.getItem("datalyst-theme") || "system");
  const [viewMode, setViewMode] = useState("chat");
  const [documents, setDocuments] = useState([]);
  const [documentsLoading, setDocumentsLoading] = useState(false);
  const [openedCsv, setOpenedCsv] = useState(null);
  const [openedCsvLoading, setOpenedCsvLoading] = useState(false);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState([]);
  const [attachmentOpen, setAttachmentOpen] = useState(false);
  const [documentBusy, setDocumentBusy] = useState(false);
  const [contextPreview, setContextPreview] = useState(null);
  const [contextPreviewLoading, setContextPreviewLoading] = useState(false);
  const documentInput = useRef(null);
  const bottomRef = useRef(null);

  useEffect(() => {
    localStorage.setItem("datalyst-theme", theme);
    const media = window.matchMedia("(prefers-color-scheme: light)");
    const applyTheme = () => {
      document.documentElement.dataset.theme = theme === "system" ? (media.matches ? "light" : "dark") : theme;
    };
    applyTheme();
    media.addEventListener("change", applyTheme);
    return () => media.removeEventListener("change", applyTheme);
  }, [theme]);

  const loadSample = useCallback(async (activeToken) => {
    setError("");
    try {
      const result = await api("/datasets/sample", activeToken, { method: "POST", body: JSON.stringify({}) });
      setDataset(result);
      setMessages([]);
      setActiveConversationId(null);
      setActiveConversation(null);
    } catch (err) { setError(err.message); }
  }, []);

  async function refreshConversations(activeToken = token) {
    const result = await api("/conversations", activeToken);
    setConversations(result.conversations);
    return result.conversations;
  }

  async function refreshDocuments(activeToken = token) {
    setDocumentsLoading(true);
    try {
      const result = await api("/documents", activeToken);
      setDocuments(result.documents);
      return result.documents;
    } finally { setDocumentsLoading(false); }
  }

  async function selectConversation(conversationId, activeToken = token) {
    setChatLoading(true);
    setError("");
    try {
      const result = await api(`/conversations/${conversationId}`, activeToken);
      setActiveConversationId(result.id);
      setActiveConversation(result);
      setMessages(result.messages.map((message) => ({
        ...message,
        dataset_name: message.dataset_name || result.dataset_name,
      })));
      const lastUserMessage = [...result.messages].reverse().find((message) => message.role === "user");
      setSelectedDocumentIds(lastUserMessage?.document_ids || []);
    } catch (err) { setError(err.message); }
    finally { setChatLoading(false); }
  }

  function startNewChat() {
    setActiveConversationId(null);
    setActiveConversation(null);
    setMessages([]);
    setSelectedDocumentIds([]);
    setAttachmentOpen(false);
    setChatLoading(false);
    setError("");
  }

  useEffect(() => {
    fetch(`${API}/config`)
      .then((r) => r.json())
      .then((v) => setPasswordRequired(v.password_required))
      .catch(() => setError("Could not reach the API. Start the backend, then refresh this page."));
  }, []);

  useEffect(() => {
    if (!token) return;
    sessionStorage.setItem("datalyst-token", token);
    api("/providers", token)
      .then((data) => setProviders(data.providers))
      .catch((err) => {
        sessionStorage.removeItem("datalyst-token");
        setToken(null);
        setError(err.message);
      });
    setChatLoading(true);
    loadSample(token).then(async () => {
      try {
        const [history] = await Promise.all([
          refreshConversations(token),
          refreshDocuments(token),
        ]);
        if (history.length > 0) await selectConversation(history[0].id, token);
      } catch (err) { setError(err.message); }
      finally { setChatLoading(false); }
    });
  }, [token, loadSample]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function attemptSignIn(automatic = false) {
    if (!password || authBusy) return;
    setAuthBusy(true);
    if (!automatic) setError("");
    try {
      const result = await api("/login", null, { method: "POST", body: JSON.stringify({ password }) });
      setToken(result.token);
      setPassword("");
      setPasswordMask([]);
    } catch (err) {
      if (!automatic || !err.message.toLowerCase().includes("password did not match")) setError(err.message);
    }
    finally { setAuthBusy(false); }
  }

  function signIn(event) {
    event.preventDefault();
    void attemptSignIn(false);
  }

  useEffect(() => {
    if (!password || password === lastAutoAttempt.current || token) return undefined;
    const candidate = password;
    const timer = window.setTimeout(() => {
      lastAutoAttempt.current = candidate;
      void attemptSignIn(true);
    }, 900);
    return () => window.clearTimeout(timer);
  }, [password, token]);

  async function uploadDocument(file) {
    if (!file || !token) return;
    setDocumentBusy(true);
    setError("");
    setDocumentDiagnostic(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const result = await api("/documents", token, { method: "POST", body: form });
      const document = result.document;
      setDocumentDiagnostic({ name: document.name, ...result.diagnostic });
      setDocuments((current) => [document, ...current.filter((item) => item.id !== document.id)]);
      if (result.dataset) {
        setDataset(result.dataset);
        setMessages([]);
        setActiveConversationId(null);
        setActiveConversation(null);
        setSelectedDocumentIds([]);
      } else {
        setSelectedDocumentIds((current) => current.includes(document.id) ? current : [...current, document.id]);
      }
      setViewMode("chat");
      setAttachmentOpen(false);
    } catch (err) { setError(err.message); }
    finally {
      setDocumentBusy(false);
      if (documentInput.current) documentInput.current.value = "";
    }
  }

  async function reprocessDocument(documentId) {
    setDocumentBusy(true);
    setDocumentDiagnostic(null);
    try {
      const result = await api(`/documents/${documentId}/reprocess`, token, { method: "POST" });
      setDocumentDiagnostic({ name: result.document.name, ...result.diagnostic });
    } catch (err) { setError(err.message); }
    finally { setDocumentBusy(false); }
  }

  useEffect(() => {
    if (!question.trim() || selectedDocumentIds.length === 0 || !token) {
      setContextPreview(null);
      return undefined;
    }
    let active = true;
    const timer = window.setTimeout(() => {
      setContextPreviewLoading(true);
      api("/documents/context-preview", token, {
        method: "POST",
        body: JSON.stringify({ document_ids: selectedDocumentIds, question }),
      }).then((result) => { if (active) setContextPreview(result); })
        .catch(() => { if (active) setContextPreview(null); })
        .finally(() => { if (active) setContextPreviewLoading(false); });
    }, 350);
    return () => { active = false; window.clearTimeout(timer); };
  }, [question, selectedDocumentIds, token]);

  function toggleDocumentReference(documentId) {
    setSelectedDocumentIds((current) => current.includes(documentId)
      ? current.filter((id) => id !== documentId)
      : [...current, documentId]);
  }

  async function openCsvDocument(document) {
    setOpenedCsvLoading(true);
    setError("");
    try {
      const result = await api(`/documents/${document.id}/open`, token, { method: "POST" });
      setOpenedCsv(result);
      setViewMode("documents");
      setAttachmentOpen(false);
    } catch (err) { setError(err.message); }
    finally { setOpenedCsvLoading(false); }
  }

  function useOpenedCsvInChat() {
    if (!openedCsv?.dataset) return;
    setDataset(openedCsv.dataset);
    setViewMode("chat");
    startNewChat();
  }

  async function submitQuestion(value = question) {
    const prompt = value.trim();
    if (!prompt || !dataset || busy) return;
    const next = [...messages, {
      role: "user",
      content: prompt,
      document_ids: [...selectedDocumentIds],
      dataset_name: dataset.name,
    }];
    setMessages(next);
    setQuestion("");
    setBusy(true);
    setError("");
    try {
      const result = await api("/chat", token, {
        method: "POST",
        body: JSON.stringify({
          dataset_id: dataset.id,
          conversation_id: activeConversationId,
          document_ids: selectedDocumentIds,
          question: prompt,
          provider,
        }),
      });
      setActiveConversationId(result.conversation_id);
      setActiveConversation((current) => current || {
        id: result.conversation_id,
        title: prompt.trim().slice(0, 100),
        dataset_name: result.dataset_name,
        dataset_fingerprint: result.dataset_fingerprint,
      });
      setMessages([...next, { role: "assistant", content: result.answer, ...result, animate: true }]);
      try { await refreshConversations(token); } catch (err) { setError(err.message); }
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  async function signOut() {
    try { await api("/logout", token, { method: "POST" }); } catch { /* Local session is still cleared. */ }
    sessionStorage.removeItem("datalyst-token");
    setToken(null);
    setDataset(null);
    setMessages([]);
    setConversations([]);
    setDocuments([]);
    setOpenedCsv(null);
    setSelectedDocumentIds([]);
    setViewMode("chat");
    setActiveConversationId(null);
    setActiveConversation(null);
    setSettingsOpen(false);
    setAttachmentOpen(false);
  }

  const background = { backgroundImage: `url(${bgImage})` };
  const orderedDocuments = [...documents].sort((a, b) => Number(Boolean(b.is_default)) - Number(Boolean(a.is_default)));
  const datasetMatchesConversation =
    selectedDocumentIds.length > 0 ||
    !activeConversation ||
    activeConversation.dataset_fingerprint === dataset?.fingerprint ||
    (activeConversation.dataset_name === "Sample sales data" && dataset?.name === "Sample sales data");

  if (passwordRequired && !token) {
    return (
      <main className="auth-screen">
        <div className="scene-bg" style={background} aria-hidden="true" />
        <div className="auth-shade" aria-hidden="true" />
        <div className="auth-content auth-content-centered">
          <div className="auth-brand">
            <span className="brand-word">Datalyst</span>
          </div>
          <section className="auth-panel">
            <h1>Ask better questions about your data.</h1>
            <p className="auth-sub">
              Upload documents and talk to an AI that can understand them.
            </p>
            <form className="login-form" onSubmit={signIn}>
              <div className="password-geometry-wrap">
                <input
                  id="password"
                  type="password"
                  className="password-geometry-input"
                  autoComplete="current-password"
                  placeholder={passwordPlaceholder}
                  value={password}
                  onChange={(e) => {
                    const nextPassword = e.target.value;
                    setPassword(nextPassword);
                    setPasswordMask((current) => {
                      const shapes = ["●", "▲", "■"];
                      return Array.from(nextPassword, (_character, index) => current[index] || shapes[Math.floor(Math.random() * shapes.length)]);
                    });
                  }}
                  required
                />
                {password && <span className="password-geometry-overlay" aria-hidden="true">{passwordMask.slice(0, password.length).map((shape, index) => <span key={index}>{shape}</span>)}</span>}
              </div>
              {error && <p className="form-error" role="alert">{error}</p>}
              <Button className="primary-button login-continue-button" style={{ "--continue-background-image": `url(${bgImage})` }} type="submit" disabled={authBusy}>
                <span>{authBusy ? "Checking..." : "Continue"}</span>
              </Button>
            </form>
          </section>
        </div>
      </main>
    );
  }

  if (!token) {
    return (
      <main className="auth-screen">
        <div className="scene-bg" style={background} aria-hidden="true" />
        <div className="auth-shade" aria-hidden="true" />
        <div className="auth-content">
          <div className="auth-brand">
            <span className="brand-word">Datalyst</span>
          </div>
          <section className="auth-panel">
            <p className="section-label">Configuration needed</p>
            <h1>Workspace password required</h1>
            <p className="auth-sub">
              Set a non-empty <code>APP_PASSWORD</code> in the backend environment variables, then restart the API server.
            </p>
            {error && <p className="form-error" role="alert">{error}</p>}
          </section>
          <p className="auth-foot">Datalyst · Data analysis workspace</p>
        </div>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="workspace" aria-label="Chat history and settings">
        <div className="workspace-top">
          <span className="brand-word">Datalyst</span>
          <div className="workspace-view-switch" role="tablist" aria-label="Workspace view">
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "chat"}
              className={viewMode === "chat" ? "is-active" : ""}
              onClick={() => { setViewMode("chat"); setAttachmentOpen(false); }}
            >
              Chat
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "documents"}
              className={viewMode === "documents" ? "is-active" : ""}
              onClick={() => { setViewMode("documents"); setAttachmentOpen(false); }}
            >
              Documents
            </button>
          </div>
        </div>
        <div className="workspace-body">
          <section className="chat-history">
            <div className="section-row">
              <span className="section-label">History</span>
              <button
                className="new-chat-button"
                type="button"
                onClick={startNewChat}
                aria-label="New chat"
                title="New chat"
              >
                <Plus size={18} strokeWidth={1.85} aria-hidden="true" />
              </button>
            </div>
            <div className="conversation-list">
              {conversations.length === 0 ? (
                <p className="empty-history">Saved chats will appear here.</p>
              ) : conversations.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`conversation-item ${item.id === activeConversationId ? "is-active" : ""}`}
                  onClick={() => selectConversation(item.id)}
                  title={item.title}
                >
                  <span>{item.title}</span>
                  <small>{item.dataset_name}</small>
                </button>
              ))}
            </div>
          </section>

          <section className="settings-section">
            <button
              className="settings-toggle"
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Open settings"
              title="Settings"
            >
              <Settings size={19} strokeWidth={1.8} aria-hidden="true" />
            </button>
          </section>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="topbar-title">
            <span className="topbar-kicker">{viewMode === "documents" ? "Library" : activeConversation ? "Chat" : "Dataset"}</span>
            <span className="topbar-name">
              {viewMode === "documents" ? "Documents" : activeConversation?.title || dataset?.name || "Loading sample..."}
            </span>
          </div>
          {viewMode === "documents" && (
            <div className="topbar-stats">{documents.length} {documents.length === 1 ? "document" : "documents"}</div>
          )}
        </header>

        <input
          ref={documentInput}
          hidden
          type="file"
          accept=".pdf,.docx,.txt,.md,application/pdf,text/plain,text/markdown"
          onChange={(e) => uploadDocument(e.target.files?.[0])}
        />
        {viewMode === "documents" ? (
          <DocumentsLibrary
            key={openedCsv?.document.id || "documents-list"}
            documents={orderedDocuments}
            loading={documentsLoading}
            busy={documentBusy}
            token={token}
            selectedIds={selectedDocumentIds}
            openedCsv={openedCsv}
            openedCsvLoading={openedCsvLoading}
            onUpload={() => documentInput.current?.click()}
            onOpen={openCsvDocument}
            onClose={() => setOpenedCsv(null)}
            onUseCsv={useOpenedCsvInChat}
            onReprocess={reprocessDocument}
            onUse={(documentId) => {
              setSelectedDocumentIds((current) => current.includes(documentId) || current.length >= 8 ? current : [...current, documentId]);
              setAttachmentOpen(false);
              setViewMode("chat");
            }}
          />
        ) : (
          <>
        <div
          className={`chat-area ${messages.length > 0 || busy || chatLoading ? "has-messages" : ""}`}
        >
          {chatLoading ? (
            <ChatSkeleton />
          ) : messages.length === 0 ? (
            <section className="intro-card">
              <div className="intro-content">
                <h1>What would you like to know about your data?</h1>
                <p>
                  Ask for summaries, trends, specific rows, charts, or a quick prediction model. Answers are computed with fixed analysis tools.
                </p>
                <div className="suggestions">
                  {suggestions.map(({ label, prompt }) => (
                    <button key={label} className="suggestion" type="button" onClick={() => submitQuestion(prompt)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </section>
          ) : (
            <div className="message-list">
              {messages.map((message, index) => (
                <Message
                  key={`${index}-${message.role}`}
                  message={message}
                  token={token}
                  documents={documents}
                  datasetName={activeConversation?.dataset_name || dataset?.name}
                  animate={message.animate}
                />
              ))}
              {busy && (
                <div className="typing-row" role="status" aria-label="Generating response">
                  <span className="loading-spinner" aria-hidden="true" />
                  <span>Analyzing data…</span>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <div className="composer-wrap">
          {activeConversation && dataset && !datasetMatchesConversation && (
            <p className="dataset-required">Upload {activeConversation.dataset_name} to continue this chat.</p>
          )}
          <div className={`composer ${busy ? "is-busy" : ""}`}>
            <div className="attachment-control">
              <button
                className={`attach-button ${selectedDocumentIds.length ? "has-selection" : ""}`}
                type="button"
                aria-label="Upload or reference documents"
                title="Upload or reference documents"
                aria-expanded={attachmentOpen}
                onClick={() => setAttachmentOpen((open) => !open)}
              >
                <Plus size={19} strokeWidth={1.9} aria-hidden="true" />
                {selectedDocumentIds.length > 0 && (
                  <span className="attachment-count">{selectedDocumentIds.length}</span>
                )}
              </button>
              {attachmentOpen && (
                <div className="attachment-menu">
                  <div className="attachment-menu-heading">
                    <strong>Reference documents</strong>
                    <span>Select files to include as context for your question.</span>
                  </div>
                  <button
                    className="attachment-upload"
                    type="button"
                    onClick={() => documentInput.current?.click()}
                    disabled={documentBusy}
                  >
                    {documentBusy ? "Saving document..." : "Upload document"}
                  </button>
                  {documentsLoading ? (
                    <p className="attachment-empty">Loading saved documents...</p>
                  ) : documents.length === 0 ? (
                    <p className="attachment-empty">No saved documents yet.</p>
                  ) : (
                    <div className="attachment-list">
                      {orderedDocuments.map((document) => (
                        <label className="attachment-option" key={document.id}>
                          <input
                            type="checkbox"
                            checked={selectedDocumentIds.includes(document.id)}
                            disabled={!selectedDocumentIds.includes(document.id) && selectedDocumentIds.length >= 8}
                            onChange={() => toggleDocumentReference(document.id)}
                          />
                          <span>
                            <strong>{document.name}</strong>
                            <small>{formatFileSize(document.size_bytes)}</small>
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            <textarea
              rows="1"
              aria-label={selectedDocumentIds.length ? "Ask a question about selected documents" : "Ask a question about your data"}
              placeholder={selectedDocumentIds.length ? "Ask a question about the selected documents..." : datasetMatchesConversation ? "Ask a question about your data..." : "Upload the original dataset to continue this chat."}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submitQuestion();
                }
              }}
              disabled={!dataset || busy || !datasetMatchesConversation}
            />
            <button
              className="primary-button send-button"
              type="button"
              onClick={() => submitQuestion()}
              aria-label="Send"
              title="Send"
              disabled={!question.trim() || busy || !dataset || !datasetMatchesConversation}
            >
              <ArrowUp size={19} strokeWidth={2} aria-hidden="true" />
            </button>
          </div>
          {selectedDocumentIds.length > 0 && (
            <div className="selected-document-chips" aria-label="Selected documents">
              {selectedDocumentIds.map((documentId) => {
                const document = documents.find((item) => item.id === documentId);
                return (
                  <span className="selected-document-chip" key={documentId} title={document?.name || "Saved document"}>
                    <FileText size={13} aria-hidden="true" />
                    <span>{document?.name || "Saved document"}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${document?.name || "document"}`}
                      title="Remove document"
                      onClick={() => toggleDocumentReference(documentId)}
                    >
                      <X size={13} aria-hidden="true" />
                    </button>
                  </span>
                );
              })}
            </div>
          )}
          {selectedDocumentIds.length > 0 && question.trim() && (
            <details className="context-preview">
              <summary>{contextPreviewLoading ? "Preparing document preview..." : "Preview text sent to AI"}</summary>
              {contextPreview?.sources?.length > 0 && (
                <ul className="context-preview-sources" aria-label="Files included in preview">
                  {contextPreview.sources.map((source) => (
                    <li key={source.name}>
                      <FileText size={13} aria-hidden="true" />
                      <span>{source.name}</span>
                      <small>{source.matched ? `${source.excerpt_count} excerpt${source.excerpt_count === 1 ? "" : "s"} matched` : "No matching excerpt"}</small>
                    </li>
                  ))}
                </ul>
              )}
              <pre>{contextPreview?.context || "No matching text available yet."}</pre>
            </details>
          )}
          <p className="composer-note">AI can make mistakes.</p>
        </div>
          </>
        )}

        {error && (
          <div className="toast-error" role="alert">
            <span>{error}</span>
            <button type="button" onClick={() => setError("")} aria-label="Dismiss Error">×</button>
          </div>
        )}
        {documentDiagnostic && !error && (
          <div className="toast-diagnostic" role="status">
            <div>
              <strong>{documentDiagnostic.name} · {documentDiagnostic.confidence === "high" ? "Text extraction looks good" : "Check this extraction"}</strong>
              <span>
                {documentDiagnostic.detected_type?.toUpperCase()} · {documentDiagnostic.page_count == null ? "Page count unavailable" : `${documentDiagnostic.page_count} pages`} · {documentDiagnostic.character_count?.toLocaleString()} characters
              </span>
              <span>Extraction method: {documentDiagnostic.extraction_method}</span>
              {documentDiagnostic.warnings?.map((warning) => <span key={warning}>{warning}</span>)}
            </div>
            <button type="button" onClick={() => setDocumentDiagnostic(null)} aria-label="Dismiss extraction details">×</button>
          </div>
        )}
      </main>
      {settingsOpen && (
        <div className="settings-overlay" onClick={() => setSettingsOpen(false)}>
          <section className="settings-dialog" role="dialog" aria-modal="true" aria-labelledby="settings-title" onClick={(event) => event.stopPropagation()}>
            <header className="settings-dialog-header">
              <h2 id="settings-title">Settings</h2>
              <button className="settings-close" type="button" onClick={() => setSettingsOpen(false)} aria-label="Close settings">
                <X size={18} aria-hidden="true" />
              </button>
            </header>
            <div className="settings-content">
              <section className="workspace-section">
                <label className="section-label" htmlFor="theme-select">Appearance</label>
                <select id="theme-select" className="select-input" value={theme} onChange={(e) => setTheme(e.target.value)}>
                  <option value="system">Match system</option>
                  <option value="light">Light</option>
                  <option value="dark">Dark</option>
                </select>
              </section>
              <section className="workspace-section">
                <label className="section-label" htmlFor="provider-select">Preferred model</label>
                <select id="provider-select" className="select-input" value={provider} onChange={(e) => setProvider(e.target.value)}>
                  <option value="auto">Auto (configured order)</option>
                  {providers.map((item) => (
                    <option key={item.id} value={item.id}>{item.name}{item.model ? ` · ${item.model}` : ""}</option>
                  ))}
                </select>
                <p className="muted-note">Falls back in the configured provider order.</p>
              </section>
              <section className="workspace-section privacy-card">
                <span className="section-label">Privacy</span>
                <p>Free-tier Gemini content may be used to improve Google products and may be reviewed by humans. Upload only public or sample files.</p>
              </section>
              <button className="secondary-button" type="button" onClick={signOut}>Sign out</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "File";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatTableCell(value) {
  if (value === null || value === undefined) return "-";
  return String(value);
}

function DocumentsLibrary({
  documents,
  loading,
  busy,
  token,
  selectedIds,
  openedCsv,
  openedCsvLoading,
  onUpload,
  onOpen,
  onClose,
  onUseCsv,
  onUse,
  onReprocess,
}) {
  const [searchText, setSearchText] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [tableResult, setTableResult] = useState(null);
  const [tableLoading, setTableLoading] = useState(false);
  const [tableError, setTableError] = useState("");

  useEffect(() => {
    if (!openedCsv?.dataset?.id) return undefined;
    let currentRequest = true;
    setTableLoading(true);
    setTableError("");
    const query = new URLSearchParams({ search, offset: String(offset), limit: "100" });
    api(`/datasets/${openedCsv.dataset.id}/table?${query}`, token)
      .then((result) => { if (currentRequest) setTableResult(result); })
      .catch((error) => { if (currentRequest) setTableError(error.message); })
      .finally(() => { if (currentRequest) setTableLoading(false); });
    return () => { currentRequest = false; };
  }, [openedCsv?.dataset?.id, search, offset, token]);

  const total = tableResult?.total || 0;
  const pageSize = tableResult?.limit || 100;
  const hasPreviousPage = offset > 0;
  const hasNextPage = offset + pageSize < total;

  return (
    <section className="documents-library">
      <header className="documents-library-header">
        <div>
          <h1>Document library</h1>
          <p>Files saved in your workspace and ready to reference in chat.</p>
        </div>
        <Button className="primary-button library-upload-button" type="button" onClick={onUpload} disabled={busy}>
          {busy ? "Saving document..." : "Upload document"}
        </Button>
      </header>

      <div className="document-tabs" role="tablist" aria-label="Document tabs">
        <button
          className={`document-tab ${openedCsv ? "" : "is-active"}`}
          type="button"
          role="tab"
          aria-selected={!openedCsv}
          onClick={onClose}
        >
          All documents
        </button>
        {openedCsv && (
          <button className="document-tab is-active" type="button" role="tab" aria-selected="true">
            {openedCsv.document.name}
          </button>
        )}
      </div>

      {openedCsv ? (
        <div className="csv-view">
          <div className="csv-view-heading">
            <div>
              <h2>{openedCsv.document.name}</h2>
              <p>{tableResult?.total ?? openedCsv.dataset.rows} rows · {openedCsv.dataset.columns.length} columns</p>
            </div>
            <button className="document-reference-button" type="button" onClick={onUseCsv}>
              Use in chat
            </button>
          </div>
          <form
            className="csv-search"
            onSubmit={(event) => {
              event.preventDefault();
              setOffset(0);
              setSearch(searchText.trim());
            }}
          >
            <input
              type="search"
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder="Search rows and values..."
              aria-label="Search CSV rows"
            />
            <button className="secondary-button" type="submit">Search</button>
          </form>
          {tableError && <p className="table-error" role="alert">{tableError}</p>}
          <div className={`csv-table-wrap ${tableLoading ? "is-loading" : ""}`}>
            {tableLoading ? (
              <div className="csv-table-loading" role="status">Loading rows…</div>
            ) : tableResult?.rows.length ? (
              <table className="csv-table">
                <thead>
                  <tr>{tableResult.columns.map((column) => <th scope="col" key={column}>{column}</th>)}</tr>
                </thead>
                <tbody>
                  {tableResult.rows.map((row, index) => (
                    <tr key={index}>
                      {tableResult.columns.map((column) => <td key={column}>{formatTableCell(row[column])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="csv-empty">No matching rows.</p>
            )}
          </div>
          <footer className="csv-pagination">
            <span>{total ? `Rows ${offset + 1}–${Math.min(offset + pageSize, total)} of ${total}` : "No rows"}</span>
            <div>
              <button className="secondary-button" type="button" onClick={() => setOffset((value) => Math.max(0, value - pageSize))} disabled={!hasPreviousPage || tableLoading}>Previous</button>
              <button className="secondary-button" type="button" onClick={() => setOffset((value) => value + pageSize)} disabled={!hasNextPage || tableLoading}>Next</button>
            </div>
          </footer>
        </div>
      ) : loading ? (
        <div className="document-list-skeleton" aria-label="Loading documents">
          {[0, 1, 2].map((item) => <div className="document-skeleton-row skeleton-block" key={item} />)}
        </div>
      ) : documents.length === 0 ? (
        <div className="documents-empty">
          <h2>No documents yet</h2>
          <p>Upload a CSV, PDF, DOCX, TXT, or Markdown file to ask questions about its contents.</p>
          <button className="secondary-button" type="button" onClick={onUpload} disabled={busy}>Upload a document</button>
        </div>
      ) : (
        <div className="document-list">
          {documents.map((document) => {
            const isCsv = document.name.toLowerCase().endsWith(".csv");
            return (
              <article className="document-card" key={document.id}>
                <div className="document-card-copy">
                  <div className="document-title-line">
                    <h2>
                      {isCsv ? (
                        <button className="document-title-button" type="button" onClick={() => onOpen(document)}>
                          {document.name}
                        </button>
                      ) : document.name}
                    </h2>
                    {document.is_default && <span className="default-document-badge">Default</span>}
                  </div>
                  <p>
                    {formatFileSize(document.size_bytes)}
                    {document.created_at ? ` · Added ${new Date(document.created_at).toLocaleDateString()}` : ""}
                  </p>
                  {document.diagnostic?.detected_type && (
                    <details className="saved-document-diagnostic">
                      <summary>
                        {document.diagnostic.confidence === "high" ? "Extraction looks good" : "Check extraction"}
                        {document.diagnostic.page_count == null ? "" : ` · ${document.diagnostic.page_count} pages`}
                      </summary>
                      <span>Type: {document.diagnostic.detected_type.toUpperCase()} · Method: {document.diagnostic.extraction_method}</span>
                      {document.diagnostic.warnings?.map((warning) => <span key={warning}>{warning}</span>)}
                    </details>
                  )}
                </div>
                {isCsv ? (
                  <button className="document-reference-button" type="button" onClick={() => onOpen(document)} disabled={openedCsvLoading}>
                    {openedCsvLoading ? "Opening..." : "View table"}
                  </button>
                ) : (
                  <div className="document-card-actions">
                    <button
                      className="document-reference-button"
                      type="button"
                      onClick={() => onUse(document.id)}
                      disabled={selectedIds.includes(document.id) || selectedIds.length >= 8}
                    >
                      {selectedIds.includes(document.id) ? "Selected" : "Use in chat"}
                    </button>
                    {document.name.toLowerCase().endsWith(".pdf") && (
                      <button className="document-reference-button" type="button" onClick={() => onReprocess(document.id)} disabled={busy}>
                        Refresh PDF text
                      </button>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

function ChatSkeleton() {
  return (
    <div className="chat-skeleton" role="status" aria-label="Loading chat">
      <div className="skeleton-user skeleton-block" aria-hidden="true" />
      <div className="skeleton-response" aria-hidden="true">
        <div className="skeleton-meta">
          <span className="skeleton-meta-name skeleton-block" />
          <span className="skeleton-meta-model skeleton-block" />
        </div>
        <span className="skeleton-line skeleton-line-wide skeleton-block" />
        <span className="skeleton-line skeleton-line-medium skeleton-block" />
        <span className="skeleton-subheading skeleton-block" />
        <span className="skeleton-line skeleton-line-wide skeleton-block" />
        <span className="skeleton-line skeleton-line-medium skeleton-block" />
        <span className="skeleton-line skeleton-line-short skeleton-block" />
      </div>
    </div>
  );
}

function formatCell(value) {
  if (value === null || value === undefined) return "-";
  if (typeof value === "object") return String(value);
  return String(value).length > 18 ? `${String(value).slice(0, 17)}…` : String(value);
}

function Message({ message, token, documents = [], datasetName }) {
  const sourceDocuments = (message.document_ids || []).map((id) => ({
    id,
    name: documents.find((document) => document.id === id)?.name || "Saved document",
  }));
  const sourceDataset = sourceDocuments.length ? "" : message.dataset_name || datasetName;

  if (message.role === "user") {
    return (
      <div className="user-row">
        <div className="user-bubble-wrap">
          <div className="user-bubble">{message.content}</div>
          <MessageSources documents={sourceDocuments} datasetName={sourceDataset} label="Applied" />
        </div>
      </div>
    );
  }

  return (
    <article className="assistant-message">
      <div className="assistant-head">
        <div>
          <strong>Datalyst</strong>
          <span>
            {message.provider || "Assistant"}
            {message.model ? ` · ${message.model}` : ""}
          </span>
        </div>
      </div>
      <div className="assistant-answer">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || ""}</ReactMarkdown>
      </div>
      <MessageSources documents={sourceDocuments} datasetName={sourceDataset} label="Sources" />
      {message.tool_calls?.length > 0 && (
        <details className="tool-details">
          <summary>
            Analysis details
            <span>{message.tool_calls.length} {message.tool_calls.length === 1 ? "step" : "steps"}</span>
          </summary>
          <div className="tool-list">
            {message.tool_calls.map((call, index) => (
              <div className="tool-item" key={`${call.name}-${index}`}>
                <div className="tool-name">{call.name.replaceAll("_", " ")}</div>
                <pre>{JSON.stringify({ arguments: call.arguments, result: call.result }, null, 2)}</pre>
                {call.result?.chart_url && (
                  <img
                    className="chart-image"
                    src={resolveChartUrl(call.result.chart_url, token)}
                    alt="Chart created from your dataset"
                  />
                )}
              </div>
            ))}
          </div>
        </details>
      )}
    </article>
  );
}

function MessageSources({ documents, datasetName, label }) {
  if (!documents.length && !datasetName) return null;

  return (
    <div className="message-sources" aria-label={`${label} for this message`}>
      <span className="message-sources-label">{label}</span>
      {documents.map((document) => (
        <span className="message-source-chip" key={document.id} title={document.name}>
          <FileText size={13} aria-hidden="true" />
          {document.name}
        </span>
      ))}
      {datasetName && (
        <span className="message-source-chip" title={datasetName}>
          <Database size={13} aria-hidden="true" />
          {datasetName}
        </span>
      )}
    </div>
  );
}
