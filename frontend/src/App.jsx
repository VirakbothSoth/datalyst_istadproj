import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { ArrowUp, Database, FileSpreadsheet, FileText, Menu, Plus, Settings, Upload, X } from "lucide-react";
import remarkGfm from "remark-gfm";
import { cn } from "./lib/utils";
import bgImage from "../bg.jpg";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const API = `${API_BASE}/api`;

function resolveChartUrl(chartUrl) {
  const path = chartUrl.startsWith("/api/")
    ? `${API_BASE}${chartUrl}`
    : `${API}${chartUrl.startsWith("/") ? chartUrl : `/${chartUrl}`}`;
  return path;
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

const primaryButton = "inline-flex items-center justify-center min-h-[2.75rem] px-4 py-2.5 border border-transparent rounded-[10px] bg-brand-deep text-white text-[0.9375rem] font-medium transition-colors duration-150 enabled:hover:bg-[#1d4ed8] disabled:cursor-not-allowed disabled:opacity-[0.55] forced-colors:border-[ButtonText]";
const secondaryButton = "w-full min-h-[2.375rem] px-3.5 py-2 border border-hairline-strong rounded-[9px] bg-panel2 text-ink-secondary text-sm font-medium transition-[border-color,background-color,color] duration-150 enabled:hover:border-[rgba(148,163,184,0.45)] enabled:hover:bg-panel3 enabled:hover:text-ink disabled:cursor-not-allowed disabled:opacity-50 forced-colors:border-[ButtonText]";
const referenceButton = "flex-none max-[760px]:w-full min-h-9 px-3.5 py-[0.4375rem] border border-hairline-strong rounded-lg bg-panel2 text-ink-secondary text-[0.8125rem] font-medium whitespace-nowrap transition-[border-color,background-color,color] duration-150 enabled:hover:border-[rgba(148,163,184,0.48)] enabled:hover:bg-panel3 enabled:hover:text-ink disabled:text-ink-muted disabled:cursor-default disabled:opacity-70";
const dangerButton = cn(referenceButton, "enabled:hover:border-[rgba(248,113,113,0.45)] enabled:hover:bg-[#3a161a] enabled:hover:text-[#fecaca]");
const skeletonBlock = "block rounded-md bg-panel2 animate-skeleton-pulse [will-change:opacity]";
const thinkingEmoticons = [
  { face: "(o_o)", text: "Datalyst is thinking" },
  { face: "(?_?)", text: "Datalyst is looking into it" },
  { face: "(>_<)", text: "Datalyst is crunching numbers" },
  { face: "(^o^)", text: "Datalyst is almost there" },
];

const markdownComponents = {
  h1: ({ node, ...props }) => <h1 className="mt-5 mb-2 text-ink font-sans text-[1.375rem] font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  h2: ({ node, ...props }) => <h2 className="mt-5 mb-2 text-ink font-sans text-[1.2rem] font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  h3: ({ node, ...props }) => <h3 className="mt-5 mb-2 text-ink font-sans text-[1.075rem] font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  h4: ({ node, ...props }) => <h4 className="mt-5 mb-2 text-ink font-sans text-base font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  h5: ({ node, ...props }) => <h5 className="mt-5 mb-2 text-ink font-sans text-base font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  h6: ({ node, ...props }) => <h6 className="mt-5 mb-2 text-ink font-sans text-base font-semibold leading-[1.3] tracking-[-0.01em] first:mt-0" {...props} />,
  p: ({ node, ...props }) => <p className="mt-0 mb-3 text-pretty last:mb-0" {...props} />,
  ul: ({ node, ...props }) => <ul className="mt-2 mb-3.5 pl-[1.375rem]" {...props} />,
  ol: ({ node, ...props }) => <ol className="mt-2 mb-3.5 pl-[1.375rem]" {...props} />,
  li: ({ node, ...props }) => <li className="my-1.5" {...props} />,
  a: ({ node, ...props }) => <a className="text-brand-bright underline underline-offset-2" {...props} />,
  blockquote: ({ node, ...props }) => <blockquote className="my-3.5 py-1 pl-3.5 border-l-[3px] border-brand text-ink-secondary text-pretty" {...props} />,
  code: ({ node, ...props }) => <code className="px-1.5 py-0.5 border border-hairline rounded-[5px] bg-panel text-[#d6e4ff] font-mono text-[0.875em] [[data-theme=light]_&]:text-[#23314a]" {...props} />,
  pre: ({ node, ...props }) => <pre className="overflow-auto my-3.5 px-4 py-3.5 border border-hairline rounded-[10px] bg-panel text-sm leading-[1.5] [[data-theme=light]_&]:text-[#23314a]" {...props} />,
  table: ({ node, ...props }) => <table className="w-full my-4 border-collapse text-[0.9375rem]" {...props} />,
  th: ({ node, ...props }) => <th className="px-3 py-[0.5625rem] border border-hairline text-left bg-panel2 text-ink font-semibold text-balance" {...props} />,
  td: ({ node, ...props }) => <td className="px-3 py-[0.5625rem] border border-hairline text-left text-ink-secondary" {...props} />,
  hr: ({ node, ...props }) => <hr className="my-5 border-0 border-t border-hairline" {...props} />,
};

async function api(path, token, options = {}) {
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const payload = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (response.status === 401 && token) {
    sessionStorage.removeItem("datalyst-token");
    window.dispatchEvent(new Event("datalyst-session-expired"));
  }
  if (!response.ok) throw new Error(payload?.detail || "Something went wrong. Please try again.");
  return payload;
}

export default function App() {
  const [passwordPlaceholder] = useState(() => passwordPlaceholders[Math.floor(Math.random() * passwordPlaceholders.length)]);
  const [token, setToken] = useState(() => sessionStorage.getItem("datalyst-token"));
  const [passwordRequired, setPasswordRequired] = useState(true);
  const [password, setPassword] = useState("");
  const [passwordMask, setPasswordMask] = useState([]);
  const [passwordCaret, setPasswordCaret] = useState(0);
  const [dataset, setDataset] = useState(null);
  const [datasetDocumentId, setDatasetDocumentId] = useState(null);
  const [providers, setProviders] = useState([]);
  const [provider, setProvider] = useState("auto");
  const [userApiKey, setUserApiKey] = useState("");
  const [userApiKeyProvider, setUserApiKeyProvider] = useState("gemini");
  const [apiKeyDraft, setApiKeyDraft] = useState("");
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [error, setError] = useState("");
  const [documentDiagnostic, setDocumentDiagnostic] = useState(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [editingConversationId, setEditingConversationId] = useState(null);
  const [conversationTitleDraft, setConversationTitleDraft] = useState("");
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [activeConversation, setActiveConversation] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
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
  const questionInput = useRef(null);
  const conversationRequest = useRef(0);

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
      setDatasetDocumentId(null);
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

  async function saveConversationTitle(conversationId) {
    const title = conversationTitleDraft.trim();
    if (!title) {
      setEditingConversationId(null);
      return;
    }
    setEditingConversationId(null);
    setConversations((current) => current.map((item) => item.id === conversationId ? { ...item, title } : item));
    setActiveConversation((current) => current?.id === conversationId ? { ...current, title } : current);
    try {
      await api(`/conversations/${conversationId}`, token, {
        method: "PATCH",
        body: JSON.stringify({ title }),
      });
    } catch (err) {
      setError(err.message);
    }
  }

  async function selectConversation(conversationId, activeToken = token) {
    const requestId = ++conversationRequest.current;
    setChatLoading(true);
    setBusy(false);
    setError("");
    try {
      const result = await api(`/conversations/${conversationId}`, activeToken);
      if (requestId !== conversationRequest.current) return;
      setActiveConversationId(result.id);
      setActiveConversation(result);
      if (result.dataset_document_id) {
        const opened = await api(`/documents/${result.dataset_document_id}/open`, activeToken, { method: "POST" });
        if (requestId !== conversationRequest.current) return;
        setDataset(opened.dataset);
        setDatasetDocumentId(result.dataset_document_id);
      } else {
        const sample = await api("/datasets/sample", activeToken, { method: "POST", body: JSON.stringify({}) });
        if (requestId !== conversationRequest.current) return;
        setDataset(sample);
        setDatasetDocumentId(null);
      }
      setMessages(result.messages.map((message) => ({
        ...message,
        dataset_name: message.dataset_name || result.dataset_name,
      })));
      const lastUserMessage = [...result.messages].reverse().find((message) => message.role === "user");
      setSelectedDocumentIds(lastUserMessage?.document_ids || []);
      setSidebarOpen(false);
    } catch (err) {
      if (requestId === conversationRequest.current) setError(err.message);
    } finally {
      if (requestId === conversationRequest.current) setChatLoading(false);
    }
  }

  function startNewChat() {
    conversationRequest.current += 1;
    setActiveConversationId(null);
    setActiveConversation(null);
    setBusy(false);
    setSidebarOpen(false);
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
    function handleSessionExpired() {
      setToken(null);
      setDataset(null);
      setDatasetDocumentId(null);
      setMessages([]);
      setConversations([]);
      setDocuments([]);
      setOpenedCsv(null);
      setSelectedDocumentIds([]);
      setActiveConversationId(null);
      setActiveConversation(null);
      setError("Your session expired. Sign in again.");
    }
    window.addEventListener("datalyst-session-expired", handleSessionExpired);
    return () => window.removeEventListener("datalyst-session-expired", handleSessionExpired);
  }, []);

  useEffect(() => {
    if (!token) return;
    sessionStorage.setItem("datalyst-token", token);
    setChatLoading(true);
    Promise.all([
      refreshConversations(token),
      refreshDocuments(token),
      api("/providers", token).then((data) => setProviders(data.providers)),
    ]).then(async ([history]) => {
      try {
        if (history.length > 0) {
          await selectConversation(history[0].id, token);
        } else {
          await loadSample(token);
        }
      } catch (err) { setError(err.message); }
      finally { setChatLoading(false); }
    }).catch((err) => {
      setError(err.message);
      setChatLoading(false);
    });
  }, [token, loadSample]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  useEffect(() => {
    const input = questionInput.current;
    if (!input) return;
    input.style.height = "auto";
    const nextHeight = Math.min(input.scrollHeight, 140);
    input.style.height = `${nextHeight}px`;
    input.style.overflowY = input.scrollHeight > 140 ? "auto" : "hidden";
  }, [question]);

  async function attemptSignIn() {
    if (!password || authBusy) return;
    setAuthBusy(true);
    setError("");
    try {
      const result = await api("/login", null, { method: "POST", body: JSON.stringify({ password }) });
      setToken(result.token);
      setPassword("");
      setPasswordMask([]);
      setPasswordCaret(0);
    } catch (err) {
      setError(err.message);
    }
    finally { setAuthBusy(false); }
  }

  function signIn(event) {
    event.preventDefault();
    void attemptSignIn();
  }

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
        setDatasetDocumentId(document.id);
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

  async function deleteConversation(conversationId) {
    try {
      await api(`/conversations/${conversationId}`, token, { method: "DELETE" });
      setConversations((current) => current.filter((item) => item.id !== conversationId));
      if (activeConversationId === conversationId) startNewChat();
    } catch (err) { setError(err.message); }
  }

  async function deleteDocument(documentId) {
    try {
      await api(`/documents/${documentId}`, token, { method: "DELETE" });
      setDocuments((current) => current.filter((item) => item.id !== documentId));
      setSelectedDocumentIds((current) => current.filter((id) => id !== documentId));
      if (openedCsv?.document.id === documentId) setOpenedCsv(null);
      if (datasetDocumentId === documentId) {
        setDataset(null);
        setDatasetDocumentId(null);
        startNewChat();
      }
    } catch (err) { setError(err.message); }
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
    setDatasetDocumentId(openedCsv.document.id);
    setViewMode("chat");
    const existing = conversations.find((item) => item.dataset_document_id === openedCsv.document.id);
    if (existing) void selectConversation(existing.id);
    else startNewChat();
  }

  async function submitQuestion(value = question) {
    const prompt = value.trim();
    if (!prompt || !dataset || busy) return;
    const responseRequestId = conversationRequest.current;
    const responseConversationId = activeConversationId;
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
          dataset_document_id: datasetDocumentId,
          conversation_id: activeConversationId,
          document_ids: selectedDocumentIds,
          question: prompt,
          provider,
          user_api_key: userApiKey || null,
          user_api_key_provider: userApiKey ? userApiKeyProvider : null,
        }),
      });
      if (
        responseRequestId !== conversationRequest.current ||
        responseConversationId !== activeConversationId
      ) return;
      setActiveConversationId(result.conversation_id);
      setActiveConversation((current) => current || {
        id: result.conversation_id,
        title: prompt.trim().slice(0, 100),
        dataset_name: result.dataset_name,
        dataset_fingerprint: result.dataset_fingerprint,
      });
      setMessages([...next, { role: "assistant", content: result.answer, ...result, animate: true }]);
      try {
        await refreshConversations(token);
      } catch (err) {
        if (responseRequestId === conversationRequest.current) setError(err.message);
      }
      return result.answer;
    } catch (err) {
      if (responseRequestId === conversationRequest.current) setError(err.message);
    }
    finally {
      if (responseRequestId === conversationRequest.current) setBusy(false);
    }
  }

  async function signOut() {
    try { await api("/logout", token, { method: "POST" }); } catch { /* Local session is still cleared. */ }
    sessionStorage.removeItem("datalyst-token");
    setUserApiKey("");
    setApiKeyDraft("");
    setToken(null);
    setDataset(null);
    setDatasetDocumentId(null);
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
  const orderedDocuments = useMemo(
    () => [...documents].sort((a, b) => Number(Boolean(b.is_default)) - Number(Boolean(a.is_default))),
    [documents],
  );
  const datasetMatchesConversation =
    selectedDocumentIds.length > 0 ||
    !activeConversation ||
    activeConversation.dataset_fingerprint === dataset?.fingerprint ||
    (activeConversation.dataset_name === "Sample sales data" && dataset?.name === "Sample sales data");

  if (passwordRequired && !token) {
    return (
      <main className="relative min-h-screen overflow-x-hidden bg-canvas isolate">
        <div className="absolute inset-0 -z-[2] bg-cover bg-center opacity-100 [[data-theme=light]_&]:saturate-[1.2] [[data-theme=light]_&]:contrast-[1.08]" style={background} aria-hidden="true" />
        <div className="absolute inset-0 -z-[1] bg-[rgba(9,9,11,0.5)] [[data-theme=light]_&]:bg-[rgba(250,250,250,0.5)]" aria-hidden="true" />
        <div className="relative z-[1] min-h-screen w-[min(1080px,100%)] mx-auto pt-8 px-6 pb-6 flex flex-col gap-8 justify-center items-center">
          <div className="flex items-center gap-2.5">
            <img className="block h-8 w-auto max-w-full object-contain object-left" src="/datalyst_logo_white.svg" alt="Datalyst" />
          </div>
          <section className="w-[min(100%,460px)] my-auto mx-0 p-8 border border-hairline rounded-2xl bg-panel shadow-[0_20px_50px_rgba(0,0,0,0.45)] max-[760px]:p-6 forced-colors:border-[CanvasText]">
            <h1 className="mt-2.5 mb-3 text-ink font-serif text-[clamp(1.75rem,1.35rem_+_1.5vw,2.35rem)] font-medium leading-[1.18] tracking-[-0.015em]">Ask better questions about your data.</h1>
            <p className="mb-6 mt-0 text-ink-secondary text-[0.9375rem] leading-[1.55] text-pretty">
              Upload documents and talk to an AI that can understand them. Everyone with the shared workspace password can see and delete all chats and files.
            </p>
            <form className="flex flex-col gap-2.5" onSubmit={signIn}>
              <div className="relative">
                <input
                  id="password"
                  type="password"
                  className="relative z-[1] w-full min-h-[2.875rem] px-3.5 py-2.5 border border-hairline-strong rounded-[10px] bg-canvas text-ink font-mono text-[1.0625rem] tracking-[0.2em] transition-[border-color,background-color] duration-150 focus:border-brand focus:bg-[#0d121a] [[data-theme=light]_&]:focus:bg-white placeholder:text-ink-muted placeholder:font-sans placeholder:tracking-normal [&:not(:placeholder-shown)]:text-transparent [&:not(:placeholder-shown)]:bg-transparent [&:not(:placeholder-shown)]:caret-transparent"
                  autoComplete="current-password"
                  placeholder={passwordPlaceholder}
                  value={password}
                  onChange={(e) => {
                    const nextPassword = e.target.value;
                    setPassword(nextPassword);
                    setPasswordCaret(e.target.selectionStart ?? nextPassword.length);
                    setPasswordMask((current) => {
                      const shapes = ["●", "▲", "■"];
                      return Array.from(nextPassword, (_character, index) => current[index] || shapes[Math.floor(Math.random() * shapes.length)]);
                    });
                  }}
                  onClick={(e) => setPasswordCaret(e.currentTarget.selectionStart ?? 0)}
                  onKeyUp={(e) => setPasswordCaret(e.currentTarget.selectionStart ?? 0)}
                  onSelect={(e) => setPasswordCaret(e.currentTarget.selectionStart ?? 0)}
                  required
                />
                {password && (
                  <span
                    className="pointer-events-none absolute z-[2] top-0 bottom-0 left-[calc(0.875rem+1px)] right-auto flex items-center gap-[0.2em] overflow-hidden text-ink font-mono text-[1.0625rem] tracking-normal leading-none whitespace-nowrap"
                    aria-hidden="true"
                  >
                    {passwordCaret === 0 && <i className="absolute top-1/2 left-0 w-0.5 h-[1.15em] rounded-[1px] bg-ink -translate-y-1/2 animate-caret-blink" />}
                    {passwordMask.slice(0, password.length).map((shape, index) => (
                      <span className="relative w-[1ch] flex-none text-center" key={index}>
                        {shape}
                        {passwordCaret === index + 1 && <i className="absolute top-1/2 left-[calc(100%+0.2em)] w-0.5 h-[1.15em] rounded-[1px] bg-ink -translate-y-1/2 animate-caret-blink" />}
                      </span>
                    ))}
                  </span>
                )}
              </div>
              {error && <p className="mt-1 mb-0 text-[#fca5a5] text-sm leading-[1.45]" role="alert">{error}</p>}
              <button className={cn(primaryButton, "group relative overflow-hidden isolate w-full mt-1 transition-[background-color,font-size] duration-[350ms] enabled:hover:text-[1rem] before:absolute before:inset-0 before:-z-10 before:rounded-[inherit] before:bg-[image:var(--continue-background-image)] before:bg-cover before:bg-center before:bg-no-repeat before:opacity-0 before:transition-opacity before:duration-[350ms] before:content-[''] enabled:hover:before:opacity-100")} style={{ "--continue-background-image": `url(${bgImage})` }} type="submit" disabled={authBusy}>
                <span className="transition-transform duration-[350ms] group-hover:scale-[1.06]">{authBusy ? "Checking..." : "Continue"}</span>
              </button>
            </form>
          </section>
        </div>
      </main>
    );
  }

  if (!token) {
    return (
      <main className="relative min-h-screen overflow-x-hidden bg-canvas isolate">
        <div className="absolute inset-0 -z-[2] bg-cover bg-center opacity-100 [[data-theme=light]_&]:saturate-[1.2] [[data-theme=light]_&]:contrast-[1.08]" style={background} aria-hidden="true" />
        <div className="absolute inset-0 -z-[1] bg-[rgba(9,9,11,0.5)] [[data-theme=light]_&]:bg-[rgba(250,250,250,0.5)]" aria-hidden="true" />
        <div className="relative z-[1] min-h-screen w-[min(1080px,100%)] mx-auto pt-8 px-6 pb-6 flex flex-col justify-between gap-8">
          <div className="flex items-center gap-2.5">
            <img className="block h-8 w-auto max-w-full object-contain object-left" src="/datalyst_logo_white.svg" alt="Datalyst" />
          </div>
          <section className="w-[min(100%,460px)] my-auto mx-0 p-8 border border-hairline rounded-2xl bg-panel shadow-[0_20px_50px_rgba(0,0,0,0.45)] max-[760px]:p-6 forced-colors:border-[CanvasText]">
            <p className="block m-0 text-brand-bright font-sans text-xs font-semibold tracking-[0.02em]">Configuration needed</p>
            <h1 className="mt-2.5 mb-3 text-ink font-serif text-[clamp(1.75rem,1.35rem_+_1.5vw,2.35rem)] font-medium leading-[1.18] tracking-[-0.015em]">Workspace password required</h1>
            <p className="mb-6 mt-0 text-ink-secondary text-[0.9375rem] leading-[1.55] text-pretty">
              Set a non-empty <code className="px-1.5 py-0.5 border border-hairline rounded-[5px] bg-panel2 text-brand-bright font-mono text-[0.875em]">APP_PASSWORD</code> in the backend environment variables, then restart the API server.
            </p>
            {error && <p className="mt-1 mb-0 text-[#fca5a5] text-sm leading-[1.45]" role="alert">{error}</p>}
          </section>
          <p className="m-0 text-ink-muted text-[0.8125rem]">Datalyst · Data analysis workspace</p>
        </div>
      </main>
    );
  }

  return (
    <div className="flex h-screen min-h-0 overflow-hidden bg-canvas">
      {sidebarOpen && <button className="hidden max-[760px]:block fixed inset-0 z-[49] border-0 bg-[rgba(0,0,0,0.55)]" type="button" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
      <aside
        className={cn(
          "sticky top-0 z-20 h-screen flex flex-col overflow-hidden bg-panel border-r forced-colors:border-[CanvasText]",
          sidebarOpen
            ? "w-[276px] flex-[0_0_276px] border-hairline translate-x-0 visible [transition:width_0.22s_ease,flex-basis_0.22s_ease,transform_0.22s_ease,visibility_0s_linear_0s] max-[760px]:fixed max-[760px]:inset-y-0 max-[760px]:left-0 max-[760px]:z-50 max-[760px]:w-[min(84vw,290px)] max-[760px]:h-dvh max-[760px]:flex-none max-[760px]:border-r max-[760px]:border-hairline max-[760px]:translate-x-0 max-[760px]:visible max-[760px]:rounded-r-2xl max-[760px]:overflow-hidden max-[760px]:shadow-[1rem_0_2.5rem_rgba(0,0,0,0.2)] max-[760px]:[transition:transform_0.2s_ease,visibility_0s_linear_0s]"
            : "w-0 flex-[0_0_0] border-r-0 -translate-x-[276px] invisible [transition:width_0.22s_ease,flex-basis_0.22s_ease,transform_0.22s_ease,visibility_0s_linear_0.22s] max-[760px]:fixed max-[760px]:inset-y-0 max-[760px]:left-0 max-[760px]:z-50 max-[760px]:w-[min(84vw,290px)] max-[760px]:h-dvh max-[760px]:flex-none max-[760px]:border-r max-[760px]:border-hairline max-[760px]:-translate-x-[102%] max-[760px]:invisible max-[760px]:[transition:transform_0.2s_ease,visibility_0s_linear_0.2s]",
        )}
        aria-label="Chat history and settings"
        aria-hidden={!sidebarOpen}
      >
        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-3.5 pt-4 pb-3.5 border-b border-hairline">
          <img className="block h-auto max-h-[1.35rem] w-28 min-w-0 object-contain object-left px-1" src="/datalyst_logo_white.svg" alt="Datalyst" />
          <button
            className="inline-grid h-9 w-9 flex-none place-items-center rounded-lg border-0 bg-transparent p-0 text-ink hover:bg-panel2"
            type="button"
            aria-label="Close navigation"
            onClick={() => setSidebarOpen(false)}
          >
            <X size={22} aria-hidden="true" />
          </button>
          <div className="w-full col-span-full grid grid-cols-2 gap-1 p-[3px] border border-hairline rounded-[10px] bg-canvas" role="tablist" aria-label="Workspace view">
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "chat"}
              className={cn("min-w-0 min-h-[2.125rem] px-2 py-1.5 border-0 rounded-[7px] text-[0.8125rem] font-medium transition-[background-color,color] duration-150", viewMode === "chat" ? "bg-panel3 text-ink" : "bg-transparent text-ink-muted hover:text-ink-secondary")}
              onClick={() => { setViewMode("chat"); setAttachmentOpen(false); }}
            >
              Chat
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "documents"}
              className={cn("min-w-0 min-h-[2.125rem] px-2 py-1.5 border-0 rounded-[7px] text-[0.8125rem] font-medium transition-[background-color,color] duration-150", viewMode === "documents" ? "bg-panel3 text-ink" : "bg-transparent text-ink-muted hover:text-ink-secondary")}
              onClick={() => { setViewMode("documents"); setAttachmentOpen(false); }}
            >
              Documents
            </button>
          </div>
        </div>
        <div className="flex flex-1 min-h-0 flex-col gap-4 px-3.5 py-4 overflow-y-auto">
          <section className="flex flex-1 min-h-[150px] flex-col">
            <div className="flex items-center justify-between gap-2.5 mb-2 px-1">
              <span className="block m-0 font-sans text-xs font-semibold tracking-[0.02em] text-ink-muted">History</span>
              <button
                className="min-w-8 min-h-8 grid place-items-center p-1 border border-transparent rounded-lg bg-transparent text-ink-muted transition-[background-color,border-color,color] duration-150 hover:border-hairline hover:bg-panel2 hover:text-ink"
                type="button"
                onClick={startNewChat}
                aria-label="New chat"
                title="New chat"
              >
                <Plus size={18} strokeWidth={1.85} aria-hidden="true" />
              </button>
            </div>
            <div className="flex min-h-0 flex-col gap-0.5 overflow-y-auto">
              {conversations.length === 0 ? (
                <p className="px-1 py-2.5 text-ink-muted text-sm leading-[1.45]">Saved chats will appear here.</p>
              ) : conversations.map((item) => (
                <div className="relative flex items-center gap-0.5" key={item.id}>
                  <button
                    type="button"
                    className={cn("flex flex-1 w-full min-w-0 min-h-8 items-center pl-2 py-1.5 border rounded-[7px] text-left transition-[background-color,border-color,color] duration-150", item.id === activeConversationId ? "pr-10 border-hairline bg-panel2 text-ink" : "pr-2 border-transparent bg-transparent text-ink-secondary hover:border-hairline hover:bg-panel2 hover:text-ink")}
                    onClick={() => selectConversation(item.id)}
                    title={item.title}
                    onDoubleClick={() => {
                      setEditingConversationId(item.id);
                      setConversationTitleDraft(item.title);
                    }}
                  >
                    {editingConversationId === item.id ? (
                      <input
                        className="w-full min-w-0 p-0 border-0 outline-none bg-transparent text-inherit [font-family:inherit] text-[0.8125rem] font-medium leading-[1.25]"
                        aria-label="Rename chat"
                        value={conversationTitleDraft}
                        autoFocus
                        onClick={(event) => event.stopPropagation()}
                        onChange={(event) => setConversationTitleDraft(event.target.value)}
                        onKeyDown={(event) => {
                          event.stopPropagation();
                          if (event.key === "Enter") {
                            event.preventDefault();
                            void saveConversationTitle(item.id);
                          } else if (event.key === "Escape") {
                            setEditingConversationId(null);
                          }
                        }}
                        onBlur={() => void saveConversationTitle(item.id)}
                      />
                    ) : <span className="overflow-hidden text-[0.8125rem] font-medium leading-[1.25] text-ellipsis whitespace-nowrap">{item.title}</span>}
                    <small className="hidden">{item.dataset_name}</small>
                  </button>
                  {item.id === activeConversationId && (
                    <button className="inline-grid absolute right-1 w-7 h-7 place-items-center border border-transparent rounded-[7px] bg-transparent text-ink-muted cursor-pointer hover:border-hairline hover:bg-panel2 hover:text-ink" type="button" onClick={() => deleteConversation(item.id)} aria-label={`Delete chat ${item.title}`} title="Delete chat">
                      <X size={15} aria-hidden="true" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </section>

          <section className="flex-none border-t border-hairline pt-3">
            <button
              className="flex w-10 h-10 items-center justify-center p-0 border border-transparent rounded-[9px] bg-transparent text-ink-muted transition-[border-color,background-color,color] duration-150 hover:border-hairline-strong hover:bg-panel2 hover:text-ink"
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

      <main className="relative flex-1 min-w-0 h-full min-h-0 flex flex-col overflow-hidden">
        {viewMode !== "documents" && (
          <header className="min-h-[3.875rem] flex-none flex items-center justify-between gap-4 px-[clamp(1.25rem,3.5vw,2.5rem)] py-2.5 border-b border-hairline bg-canvas max-[760px]:justify-start max-[760px]:gap-2.5">
            {!sidebarOpen && (
              <button className="inline-grid w-12 h-12 flex-none place-items-center p-0 border-0 rounded-lg bg-transparent text-ink cursor-pointer hover:bg-panel2 [&_svg]:w-6 [&_svg]:h-6" type="button" aria-label="Open navigation" aria-expanded="false" onClick={() => setSidebarOpen(true)}>
                <Menu size={19} aria-hidden="true" />
              </button>
            )}
            <div className="flex min-w-0 flex-col items-start mr-auto gap-0.5 text-left">
              <span className="overflow-hidden text-ink text-[0.9375rem] font-semibold text-ellipsis whitespace-nowrap">
                {activeConversation?.title || dataset?.name || "Loading sample..."}
              </span>
            </div>
          </header>
        )}

        <input
          ref={documentInput}
          hidden
          type="file"
          accept=".csv,.pdf,.docx,.txt,.md,text/csv,application/pdf,text/plain,text/markdown"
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
            onDropFile={uploadDocument}
            onOpenSidebar={!sidebarOpen ? () => setSidebarOpen(true) : undefined}
            onOpen={openCsvDocument}
            onClose={() => setOpenedCsv(null)}
            onUseCsv={useOpenedCsvInChat}
            onReprocess={reprocessDocument}
            onDelete={deleteDocument}
            onUse={(documentId) => {
              setSelectedDocumentIds((current) => current.includes(documentId) || current.length >= 8 ? current : [...current, documentId]);
              setAttachmentOpen(false);
              setViewMode("chat");
            }}
          />
        ) : (
          <>
        <div
          className="relative flex-1 min-h-0 overscroll-contain flex flex-col overflow-auto px-[clamp(1.25rem,3.5vw,2.5rem)] pt-[clamp(1.25rem,3vw,2.25rem)] pb-5 bg-canvas"
          aria-busy={chatLoading}
        >
          {chatLoading ? (
            <ChatSkeleton />
          ) : messages.length === 0 ? (
            <section className="flex-1 w-full max-w-[760px] mx-auto flex items-center justify-center">
              <div className="w-full py-[clamp(1.5rem,3.5vw,2.5rem)] text-center">
                <div className="inline-flex items-center gap-2 mb-5 px-3 py-1.5 border border-hairline rounded-full bg-panel text-ink-secondary text-[0.8125rem]">
                  <span className="font-mono text-brand-bright leading-none" aria-hidden="true">(^o^)</span>
                  <span>Datalyst is ready to chat</span>
                </div>
                <h1 className="mt-0 mb-3.5 text-ink font-heading text-[clamp(1.85rem,1.35rem_+_2vw,2.75rem)] font-semibold leading-[1.15] tracking-[-0.015em]">What would you like to know about your data?</h1>
                <p className="max-w-[56ch] mx-auto text-ink-secondary text-base leading-[1.6] text-pretty">
                  Ask for summaries, trends, specific rows, charts, or a quick prediction model. Answers are computed with fixed analysis tools.
                </p>
                {!userApiKey && (
                  <div className="w-fit max-w-full flex flex-wrap items-center justify-center gap-x-2 gap-y-1 mx-auto mt-4 px-3 py-2 border border-hairline rounded-[9px] bg-panel text-ink-muted text-[0.8125rem]">
                    <span>We recommend using your own Gemini or Groq API key.</span>
                    <button className="p-0 border-0 bg-transparent text-brand-bright [font:inherit] cursor-pointer" type="button" onClick={() => setSettingsOpen(true)}>Add a key in Settings</button>
                  </div>
                )}
                <div className="flex flex-wrap justify-center gap-2.5 mt-7 max-[760px]:flex-col max-[760px]:items-stretch">
                  {suggestions.map(({ label, prompt }) => (
                    <button key={label} className="min-h-10 px-4 py-[0.5625rem] text-center border border-hairline-strong rounded-[10px] bg-panel text-ink-secondary text-sm font-medium transition-[border-color,background-color,color] duration-150 hover:border-brand-bright hover:bg-panel2 hover:text-ink forced-colors:border-[ButtonText]" type="button" onClick={() => submitQuestion(prompt)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </section>
          ) : (
            <div className="w-full max-w-[780px] mx-auto pt-2 pb-6">
              {messages.map((message, index) => (
                <Message
                  key={`${activeConversationId || "new"}-${index}-${message.role}`}
                  message={message}
                  token={token}
                  documents={documents}
                  datasetName={activeConversation?.dataset_name || dataset?.name}
                  animate={message.animate}
                />
              ))}
              {busy && <ThinkingIndicator />}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <div className="flex-none px-[clamp(1.25rem,3.5vw,2.5rem)] pt-2.5 pb-[1.125rem] bg-canvas">
          {activeConversation && dataset && !datasetMatchesConversation && (
            <p className="max-w-[780px] mx-auto mb-2 text-[#f3c677] text-[0.8125rem]">Upload {activeConversation.dataset_name} to continue this chat.</p>
          )}
          <div className={`max-w-[780px] min-h-[3.625rem] mx-auto py-2 pr-2.5 pl-3 flex items-center gap-2.5 border border-hairline-strong rounded-[14px] bg-panel transition-colors duration-150 focus-within:border-brand forced-colors:border-[CanvasText] ${busy ? "opacity-[0.85]" : ""}`}>
            <div className="relative flex-none">
              <button
                className={cn("relative w-[2.375rem] h-[2.375rem] grid place-items-center p-0 border-0 rounded-[9px] bg-transparent text-ink-muted transition-[background-color,color] duration-150 hover:bg-panel2 hover:text-ink", selectedDocumentIds.length > 0 && "bg-panel2 text-ink")}
                type="button"
                aria-label="Upload or reference documents"
                title="Upload or reference documents"
                aria-expanded={attachmentOpen}
                onClick={() => setAttachmentOpen((open) => !open)}
              >
                <Plus size={19} strokeWidth={1.9} aria-hidden="true" />
                {selectedDocumentIds.length > 0 && (
                  <span className="absolute -top-[3px] -right-[3px] min-w-[1.125rem] h-[1.125rem] grid place-items-center px-1 rounded-full bg-brand-deep text-white text-[0.6875rem] font-semibold">{selectedDocumentIds.length}</span>
                )}
              </button>
              {attachmentOpen && (
                <div className="absolute -left-[6px] bottom-[calc(100%+10px)] z-40 w-[min(340px,calc(100vw-32px))] max-h-[360px] flex flex-col p-3.5 border border-hairline-strong rounded-[12px] bg-[hsl(var(--shadcn-menu))] shadow-[0_16px_40px_rgba(0,0,0,0.5)] forced-colors:border-[CanvasText]">
                  <div className="flex flex-col gap-1 mb-2.5">
                    <strong className="text-ink text-sm">Reference documents</strong>
                    <span className="text-ink-muted text-xs leading-[1.4]">Select files to include as context for your question.</span>
                  </div>
                  <button
                    className="w-full min-h-9 px-3 py-2 border border-hairline-strong rounded-lg bg-panel2 text-ink text-[0.8125rem] font-medium text-left enabled:hover:bg-panel3 disabled:opacity-60"
                    type="button"
                    onClick={() => documentInput.current?.click()}
                    disabled={documentBusy}
                  >
                    {documentBusy ? "Saving document..." : "Upload document"}
                  </button>
                  {documentsLoading ? (
                    <p className="px-0.5 pt-3 pb-0.5 text-ink-muted text-[0.8125rem]">Loading saved documents...</p>
                  ) : documents.length === 0 ? (
                    <p className="px-0.5 pt-3 pb-0.5 text-ink-muted text-[0.8125rem]">No saved documents yet.</p>
                  ) : (
                    <div className="max-h-[220px] mt-2 overflow-y-auto">
                      {orderedDocuments.map((document) => (
                        <label className="flex items-start gap-2.5 px-1 py-2 border-b border-hairline cursor-pointer transition-colors duration-150 hover:bg-[hsl(var(--shadcn-menu-accent))] last:border-b-0" key={document.id}>
                          <input
                            className="flex-none mt-1 mx-0 mb-0 accent-[var(--accent)]"
                            type="checkbox"
                            checked={selectedDocumentIds.includes(document.id)}
                            disabled={!selectedDocumentIds.includes(document.id) && selectedDocumentIds.length >= 8}
                            onChange={() => toggleDocumentReference(document.id)}
                          />
                          <span className="min-w-0 flex flex-col gap-0.5">
                            <strong className="overflow-hidden text-ink text-[0.8125rem] font-medium text-ellipsis whitespace-nowrap">{document.name}</strong>
                            <small className="text-ink-muted text-xs">{formatFileSize(document.size_bytes)}</small>
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            <textarea
              className="block flex-1 min-w-0 w-full h-auto min-h-10 max-h-[140px] overflow-y-hidden [overflow-wrap:anywhere] px-1 py-2 resize-none border-0 outline-none bg-transparent text-ink text-[0.9375rem] leading-[1.5] placeholder:text-ink-muted"
              ref={questionInput}
              rows="1"
              aria-label={selectedDocumentIds.length ? "Ask a question about selected documents" : "Ask a question about your data"}
              placeholder={selectedDocumentIds.length ? "Ask about selected files..." : datasetMatchesConversation ? "Ask a question about your data..." : "Upload the original dataset to continue this chat."}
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
              className={cn(primaryButton, "w-[2.375rem] min-w-[2.375rem] min-h-[2.375rem] p-0 rounded-[10px]")}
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
            <div className="max-w-[780px] flex flex-wrap gap-1.5 mx-auto mt-2" aria-label="Selected documents">
              {selectedDocumentIds.map((documentId) => {
                const document = documents.find((item) => item.id === documentId);
                return (
                  <span className="min-w-0 max-w-[min(100%,22rem)] inline-flex items-center gap-[0.35rem] py-[0.2rem] pl-2 pr-[0.3rem] border border-hairline rounded-full bg-panel2 text-ink-secondary text-xs" key={documentId} title={document?.name || "Saved document"}>
                    <FileText size={13} aria-hidden="true" />
                    <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">{document?.name || "Saved document"}</span>
                    <button
                      className="w-5 h-5 flex-none grid place-items-center p-0 border-0 rounded-full bg-transparent text-ink-muted hover:bg-panel3 hover:text-ink"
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
            <details className="mt-2 mx-3 border border-hairline rounded-[10px] text-ink-muted text-[0.8rem]">
              <summary className="px-3 py-2 cursor-pointer">{contextPreviewLoading ? "Preparing document preview..." : "Preview text sent to AI"}</summary>
              {contextPreview?.sources?.length > 0 && (
                <ul className="grid gap-[0.35rem] m-0 px-3 py-[0.65rem] border-t border-hairline list-none" aria-label="Files included in preview">
                  {contextPreview.sources.map((source) => (
                    <li className="min-w-0 flex items-center gap-[0.4rem] text-ink-secondary" key={source.name}>
                      <FileText size={13} aria-hidden="true" />
                      <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">{source.name}</span>
                      <small className="flex-none ml-auto text-ink-muted">{source.matched ? `${source.excerpt_count} excerpt${source.excerpt_count === 1 ? "" : "s"} matched` : "No matching excerpt"}</small>
                    </li>
                  ))}
                </ul>
              )}
              <pre className="max-h-56 overflow-auto m-0 p-3 border-t border-hairline text-ink-secondary whitespace-pre-wrap [overflow-wrap:anywhere]">{contextPreview?.context || "No matching text available yet."}</pre>
            </details>
          )}
          <p className="max-w-[780px] mx-auto mt-2 text-ink-muted text-xs text-center"><span className="mr-1.5 font-mono" aria-hidden="true">(o_o)</span>AI can make mistakes.</p>
        </div>
          </>
        )}

        {error && (
          <div className="fixed right-6 bottom-6 z-[60] max-w-[min(440px,calc(100vw-32px))] flex items-start gap-3.5 px-3.5 py-3 border border-[rgba(248,113,113,0.45)] rounded-[12px] bg-[#231114] text-[#fecaca] text-sm leading-[1.45] forced-colors:border-[CanvasText]" role="alert">
            <span>{error}</span>
            <button className="border-0 bg-transparent text-[#fca5a5] text-[1.125rem] leading-none cursor-pointer" type="button" onClick={() => setError("")} aria-label="Dismiss Error">×</button>
          </div>
        )}
        {documentDiagnostic && !error && (
          <div className="fixed right-6 bottom-6 z-[60] max-w-[min(480px,calc(100vw-32px))] flex items-start gap-3.5 px-4 py-3.5 border border-hairline rounded-[12px] bg-panel text-ink shadow-[0_12px_36px_rgba(0,0,0,0.24)] text-[0.8125rem] leading-[1.45] [&_span]:text-ink-muted" role="status">
            <div className="grid gap-1">
              <strong>{documentDiagnostic.name} · {documentDiagnostic.confidence === "high" ? "Text extraction looks good" : "Check this extraction"}</strong>
              <span>
                {documentDiagnostic.detected_type?.toUpperCase()} · {documentDiagnostic.page_count == null ? "Page count unavailable" : `${documentDiagnostic.page_count} pages`} · {documentDiagnostic.character_count?.toLocaleString()} characters
              </span>
              <span>Extraction method: {documentDiagnostic.extraction_method}</span>
              {documentDiagnostic.warnings?.map((warning) => <span key={warning}>{warning}</span>)}
            </div>
            <button className="border-0 bg-transparent text-ink-muted text-[1.125rem] leading-none cursor-pointer" type="button" onClick={() => setDocumentDiagnostic(null)} aria-label="Dismiss extraction details">×</button>
          </div>
        )}
      </main>
      {settingsOpen && (
        <div className="fixed inset-0 z-[100] grid place-items-center p-4 bg-[rgba(9,9,11,0.76)] backdrop-blur-[3px] [[data-theme=light]_&]:bg-[rgba(24,24,27,0.52)]" onClick={() => setSettingsOpen(false)}>
          <section className="w-[min(100%,440px)] max-h-[min(80vh,620px)] overflow-y-auto p-5 border border-hairline-strong rounded-[14px] bg-panel shadow-[0_24px_70px_rgba(0,0,0,0.55)]" role="dialog" aria-modal="true" aria-labelledby="settings-title" onClick={(event) => event.stopPropagation()}>
            <header className="flex items-center justify-between gap-4 pb-3.5 border-b border-hairline">
              <h2 className="text-[1.125rem] font-semibold" id="settings-title">Settings</h2>
              <button className="w-8 h-8 grid place-items-center p-0 border-0 rounded-[7px] bg-transparent text-ink-muted hover:bg-panel3 hover:text-ink" type="button" onClick={() => setSettingsOpen(false)} aria-label="Close settings">
                <X size={18} aria-hidden="true" />
              </button>
            </header>
            <div className="pt-2 pb-1">
              <section className="py-3 first:pt-2">
                <label className="block m-0 font-sans text-xs font-semibold tracking-[0.02em] text-ink-secondary" htmlFor="theme-select">Appearance</label>
                <select id="theme-select" className="w-full min-h-10 mt-2 px-3 py-2 border border-hairline-strong rounded-[9px] bg-canvas text-ink text-sm transition-colors duration-150 focus:border-brand" value={theme} onChange={(e) => setTheme(e.target.value)}>
                  <option value="system">Match system</option>
                  <option value="light">Light</option>
                  <option value="dark">Dark</option>
                </select>
              </section>
              <section className="py-3 first:pt-2">
                <label className="block m-0 font-sans text-xs font-semibold tracking-[0.02em] text-ink-secondary" htmlFor="provider-select">Preferred model</label>
                <select id="provider-select" className="w-full min-h-10 mt-2 px-3 py-2 border border-hairline-strong rounded-[9px] bg-canvas text-ink text-sm transition-colors duration-150 focus:border-brand" value={provider} onChange={(e) => setProvider(e.target.value)}>
                  <option value="auto">Auto (configured order)</option>
                  {providers.map((item) => (
                    <option key={item.id} value={item.id}>{item.name}{item.model ? ` · ${item.model}` : ""}</option>
                  ))}
                </select>
                <p className="mt-2 mb-0 text-ink-muted text-xs leading-[1.45]">Gemini is the primary model. Groq is available when configured.</p>
              </section>
              <section className="py-3 first:pt-2">
                <label className="block m-0 font-sans text-xs font-semibold tracking-[0.02em] text-ink-secondary" htmlFor="personal-key-provider">Use your own API key</label>
                <select id="personal-key-provider" className="w-full min-h-10 mt-2 px-3 py-2 border border-hairline-strong rounded-[9px] bg-canvas text-ink text-sm transition-colors duration-150 focus:border-brand" value={userApiKeyProvider} onChange={(event) => {
                  setUserApiKeyProvider(event.target.value);
                  setUserApiKey("");
                }}>
                  <option value="gemini">Gemini</option>
                  <option value="groq">Groq</option>
                </select>
                <input
                  className="w-full min-h-10 mt-2 px-3 py-2 border border-hairline-strong rounded-[9px] bg-canvas text-ink text-sm transition-colors duration-150 focus:border-brand"
                  type="password"
                  autoComplete="off"
                  aria-label={`${userApiKeyProvider === "gemini" ? "Gemini" : "Groq"} API key`}
                  placeholder={userApiKey ? "A personal key is active for this session" : "Paste your API key"}
                  value={apiKeyDraft}
                  onChange={(event) => setApiKeyDraft(event.target.value)}
                />
                <div className="flex gap-2 mt-2">
                  <button className={cn(secondaryButton, "min-h-9 px-[0.7rem] py-[0.4rem] text-[0.8125rem]")} type="button" disabled={!apiKeyDraft.trim()} onClick={() => {
                    setUserApiKey(apiKeyDraft.trim());
                    setProvider(userApiKeyProvider);
                    setApiKeyDraft("");
                  }}>Use key</button>
                  {userApiKey && <button className={cn(secondaryButton, "min-h-9 px-[0.7rem] py-[0.4rem] text-[0.8125rem]")} type="button" onClick={() => setUserApiKey("")}>Remove key</button>}
                </div>
                <p className="mt-2 mb-0 text-ink-muted text-xs leading-[1.45]">Key stays in memory for this session and is sent only with chat requests. It is not saved to chat history. The model name still comes from app configuration.</p>
              </section>
              <section className="mx-0 mt-1 mb-3.5 p-3 border border-hairline rounded-[10px] bg-canvas">
                <span className="block m-0 font-sans text-xs font-semibold tracking-[0.02em] text-ink-secondary">Privacy</span>
                <p className="mt-1.5 mb-0 text-ink-muted text-xs leading-[1.5]">Everyone who has the shared workspace password can see and delete every chat and uploaded document. This app does not have separate user accounts.</p>
                <p className="mt-1.5 mb-0 text-ink-muted text-xs leading-[1.5]">Free-tier Gemini content may be used to improve Google products and may be reviewed by humans. Upload only public or sample files.</p>
              </section>
              <button className={secondaryButton} type="button" onClick={signOut}>Sign out</button>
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
  onDropFile,
  onOpenSidebar,
  onOpen,
  onClose,
  onUseCsv,
  onUse,
  onReprocess,
  onDelete,
}) {
  const [searchText, setSearchText] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [tableResult, setTableResult] = useState(null);
  const [tableLoading, setTableLoading] = useState(false);
  const [tableError, setTableError] = useState("");
  const [dragActive, setDragActive] = useState(false);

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
    <section className="w-full flex-1 min-h-0 overflow-y-auto p-[clamp(1.5rem,3.5vw,2.5rem)]">
      <header className="max-w-[960px] mx-auto pb-5 border-b border-hairline">
        <div className="flex flex-wrap items-center gap-3">
          {onOpenSidebar && (
            <button className="inline-grid h-9 w-9 flex-none place-items-center rounded-lg border-0 bg-transparent p-0 text-ink hover:bg-panel2" type="button" aria-label="Open navigation" onClick={onOpenSidebar}>
              <Menu size={20} aria-hidden="true" />
            </button>
          )}
          <h1 className="m-0 text-ink font-heading text-[clamp(1.625rem,1.25rem_+_1.5vw,2.25rem)] font-semibold leading-[1.18]">Document library</h1>
          <span className="inline-flex items-center rounded-full border border-hairline bg-panel px-2.5 py-1 font-mono text-xs text-ink-muted whitespace-nowrap">
            {documents.length} {documents.length === 1 ? "document" : "documents"}
          </span>
        </div>
        <p className="mt-2 mb-0 max-w-[65ch] text-ink-muted text-[0.9375rem] leading-[1.5] text-pretty">Files saved in your workspace and ready to reference in chat.</p>
      </header>

      {!openedCsv && (
        <div className="max-w-[960px] mx-auto mt-4">
          <button
            type="button"
            className={cn(
              "group flex w-full items-center justify-center gap-3.5 rounded-[12px] border border-dashed px-5 py-5 text-left transition-[border-color,background-color] duration-150 forced-colors:border-[CanvasText] disabled:cursor-not-allowed disabled:opacity-60",
              dragActive
                ? "border-brand-bright bg-panel2"
                : "border-hairline-strong bg-panel hover:border-brand-bright hover:bg-panel2",
            )}
            disabled={busy}
            onClick={onUpload}
            onDragEnter={(event) => {
              event.preventDefault();
              if (!busy) setDragActive(true);
            }}
            onDragOver={(event) => {
              event.preventDefault();
              event.dataTransfer.dropEffect = "copy";
              if (!busy) setDragActive(true);
            }}
            onDragLeave={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget)) setDragActive(false);
            }}
            onDragEnd={() => setDragActive(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragActive(false);
              const file = event.dataTransfer.files?.[0];
              if (file && !busy) onDropFile(file);
            }}
            aria-label="Drag and drop a document to upload, or click to browse"
          >
            <span className={cn(
              "grid h-10 w-10 flex-none place-items-center rounded-[10px] border border-hairline bg-panel2 text-ink-muted transition-colors duration-150",
              dragActive ? "text-brand-bright" : "group-hover:text-brand-bright",
            )} aria-hidden="true">
              <Upload size={18} strokeWidth={1.9} />
            </span>
            <span className="flex min-w-0 flex-col gap-0.5">
              <strong className="text-ink text-sm font-semibold">
                {dragActive ? "Drop the file to upload" : "Drag and drop a file to upload"}
              </strong>
              <span className="text-ink-muted text-xs">
                or click to browse · CSV, PDF, DOCX, TXT, or Markdown
              </span>
            </span>
          </button>
        </div>
      )}

      {openedCsv && (
        <div className="max-w-[960px] mx-auto mt-4 flex items-end gap-1 border-b border-hairline" role="tablist" aria-label="Document tabs">
          <button
            className="max-w-[320px] min-h-[2.375rem] overflow-hidden px-3.5 py-2 border-0 border-b-2 border-b-transparent bg-transparent text-sm font-medium text-ink-muted text-ellipsis whitespace-nowrap"
            type="button"
            role="tab"
            aria-selected="false"
            onClick={onClose}
          >
            All documents
          </button>
          <button className="max-w-[320px] min-h-[2.375rem] overflow-hidden px-3.5 py-2 border-0 border-b-2 border-b-brand-bright bg-transparent text-ink text-sm font-medium text-ellipsis whitespace-nowrap" type="button" role="tab" aria-selected="true" title={openedCsv.document.name}>
            {openedCsv.document.name}
          </button>
        </div>
      )}

      {openedCsv ? (
        <div className="max-w-[960px] mx-auto pt-5">
          <div className="flex items-center justify-between gap-4 mb-4">
            <div>
              <h2 className="overflow-hidden text-ink text-[1.0625rem] font-semibold text-ellipsis whitespace-nowrap">{openedCsv.document.name}</h2>
              <p className="mt-1 text-ink-muted text-[0.8125rem]">{tableResult?.total ?? openedCsv.dataset.rows} rows · {openedCsv.dataset.columns.length} columns</p>
            </div>
            <button className={referenceButton} type="button" onClick={onUseCsv}>
              Use in chat
            </button>
          </div>
          <form
            className="flex gap-2 mb-3"
            onSubmit={(event) => {
              event.preventDefault();
              setOffset(0);
              setSearch(searchText.trim());
            }}
          >
            <input
              className="min-w-0 flex-1 min-h-[2.375rem] px-3 py-2 border border-hairline-strong rounded-[9px] bg-panel text-ink text-sm"
              type="search"
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder="Search rows and values..."
              aria-label="Search CSV rows"
            />
            <button className={cn(secondaryButton, "w-auto px-4")} type="submit">Search</button>
          </form>
          {tableError && <p className="p-5 text-ink-muted text-sm" role="alert">{tableError}</p>}
          <div className={cn("min-h-[160px] max-h-[calc(100vh-360px)] overflow-auto border border-hairline rounded-[10px] bg-panel", tableLoading && "grid place-items-center")}>
            {tableLoading ? (
              <div className="p-5 text-ink-muted text-sm" role="status">Loading rows…</div>
            ) : tableResult?.rows.length ? (
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr>{tableResult.columns.map((column) => <th className="sticky top-0 z-[1] px-3.5 py-2.5 border-b border-hairline-strong bg-panel2 text-ink text-[0.8125rem] font-semibold text-balance whitespace-nowrap" scope="col" key={column}>{column}</th>)}</tr>
                </thead>
                <tbody>
                  {tableResult.rows.map((row, index) => (
                    <tr className="hover:bg-panel2" key={index}>
                      {tableResult.columns.map((column) => <td className="max-w-[320px] px-3.5 py-2.5 border-b border-hairline text-ink-secondary text-sm leading-[1.45] [overflow-wrap:anywhere]" key={column}>{formatTableCell(row[column])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="p-5 text-ink-muted text-sm">No matching rows.</p>
            )}
          </div>
          <footer className="mt-3 flex items-center justify-between gap-3 text-ink-muted text-[0.8125rem]">
            <span>{total ? `Rows ${offset + 1}–${Math.min(offset + pageSize, total)} of ${total}` : "No rows"}</span>
            <div className="flex gap-2">
              <button className={cn(secondaryButton, "w-auto min-h-[2.125rem] px-3 py-1.5 text-[0.8125rem]")} type="button" onClick={() => setOffset((value) => Math.max(0, value - pageSize))} disabled={!hasPreviousPage || tableLoading}>Previous</button>
              <button className={cn(secondaryButton, "w-auto min-h-[2.125rem] px-3 py-1.5 text-[0.8125rem]")} type="button" onClick={() => setOffset((value) => value + pageSize)} disabled={!hasNextPage || tableLoading}>Next</button>
            </div>
          </footer>
        </div>
      ) : loading ? (
        <div className="max-w-[960px] mx-auto mt-4 flex flex-col gap-2.5" aria-label="Loading documents">
          {[0, 1, 2].map((item) => <div className={cn(skeletonBlock, "h-[4.25rem]")} key={item} />)}
        </div>
      ) : documents.length === 0 ? (
        <div className="max-w-[460px] mt-[7vh] mx-auto text-center">
          <h2 className="text-ink font-heading text-[1.375rem] font-semibold">No documents yet</h2>
          <p className="mt-2.5 mb-0 text-ink-secondary text-[0.9375rem] leading-[1.55] text-pretty">Upload a CSV, PDF, DOCX, TXT, or Markdown file to ask questions about its contents.</p>
        </div>
      ) : (
        <div className="max-w-[960px] mx-auto mt-4 flex flex-col gap-2.5">
          {documents.map((document) => {
            const isCsv = document.name.toLowerCase().endsWith(".csv");
            return (
              <article className="min-w-0 px-4 py-3.5 flex items-center justify-between gap-4 border border-hairline rounded-lg bg-panel transition-[border-color] duration-150 hover:border-hairline-strong max-[760px]:items-stretch max-[760px]:flex-col forced-colors:border-[CanvasText]" key={document.id}>
                <div className="min-w-0 flex flex-1 items-start gap-3 max-[760px]:w-full">
                  <span className="flex-none grid place-items-center w-9 h-9 border border-hairline rounded-lg bg-panel2 text-ink-muted" aria-hidden="true">
                    {isCsv ? <FileSpreadsheet size={17} strokeWidth={1.8} /> : <FileText size={17} strokeWidth={1.8} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 max-[760px]:items-start max-[760px]:flex-wrap">
                      <h2 className="overflow-hidden text-ink text-[0.9375rem] font-semibold text-ellipsis whitespace-nowrap max-[760px]:[overflow-wrap:anywhere] max-[760px]:whitespace-normal" title={document.name}>
                        {isCsv ? (
                          <button className="max-w-full overflow-hidden p-0 border-0 bg-transparent text-inherit [font:inherit] text-left text-ellipsis whitespace-nowrap hover:text-brand-bright hover:underline" type="button" onClick={() => onOpen(document)}>
                            {document.name}
                          </button>
                        ) : document.name}
                      </h2>
                      {document.is_default && <span className="flex-none px-2 py-0.5 border border-[rgba(122,179,255,0.25)] rounded-md bg-[var(--accent-soft,transparent)] text-brand-bright text-xs font-medium">Default</span>}
                    </div>
                    <p className="mt-1 text-ink-muted text-[0.8125rem]">
                      {formatFileSize(document.size_bytes)}
                      {document.created_at ? ` · Added ${new Date(document.created_at).toLocaleDateString()}` : ""}
                    </p>
                    {document.diagnostic?.detected_type && (
                      <details className="mt-2 text-ink-muted text-xs leading-[1.4]">
                        <summary className="text-ink-secondary cursor-pointer">
                          {document.diagnostic.confidence === "high" ? "Extraction looks good" : "Check extraction"}
                          {document.diagnostic.page_count == null ? "" : ` · ${document.diagnostic.page_count} pages`}
                        </summary>
                        <span className="block mt-1">Type: {document.diagnostic.detected_type.toUpperCase()} · Method: {document.diagnostic.extraction_method}</span>
                        {document.diagnostic.warnings?.map((warning) => <span className="block mt-1" key={warning}>{warning}</span>)}
                      </details>
                    )}
                  </div>
                </div>
                {isCsv ? (
                  <div className="flex flex-none items-center gap-2 max-[760px]:grid max-[760px]:w-full max-[760px]:grid-cols-[minmax(0,1fr)]">
                    <button className={referenceButton} type="button" onClick={() => onOpen(document)} disabled={openedCsvLoading}>
                      {openedCsvLoading ? "Opening..." : "View table"}
                    </button>
                    <button className={dangerButton} type="button" onClick={() => onDelete(document.id)}>Delete</button>
                  </div>
                ) : (
                  <div className="flex flex-none items-center gap-2 max-[760px]:grid max-[760px]:w-full max-[760px]:grid-cols-[minmax(0,1fr)]">
                    <button
                      className={referenceButton}
                      type="button"
                      onClick={() => onUse(document.id)}
                      disabled={selectedIds.includes(document.id) || selectedIds.length >= 8}
                    >
                      {selectedIds.includes(document.id) ? "Selected" : "Use in chat"}
                    </button>
                    {document.name.toLowerCase().endsWith(".pdf") && (
                      <button className={referenceButton} type="button" onClick={() => onReprocess(document.id)} disabled={busy}>
                        Refresh PDF text
                      </button>
                    )}
                    <button className={dangerButton} type="button" onClick={() => onDelete(document.id)}>Delete</button>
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
    <div className="w-full max-w-[780px] min-h-full mx-auto pt-2 pb-6 flex flex-col gap-1" role="status" aria-label="Loading chat">
      <div className={cn(skeletonBlock, "w-[min(46%,400px)] h-11 mt-3.5 mr-0 mb-8 ml-auto rounded-[14px]")} aria-hidden="true" />
      <div className="flex flex-col gap-[0.6875rem]" aria-hidden="true">
        <div className="flex items-center gap-2.5 mb-1.5">
          <span className={cn(skeletonBlock, "w-[72px] h-3")} />
          <span className={cn(skeletonBlock, "w-[138px] h-2.5")} />
        </div>
        <span className={cn(skeletonBlock, "w-full h-3.5")} />
        <span className={cn(skeletonBlock, "w-[78%] h-3.5")} />
        <span className={cn(skeletonBlock, "w-[190px] h-[1.125rem] mt-2.5")} />
        <span className={cn(skeletonBlock, "w-full h-3.5")} />
        <span className={cn(skeletonBlock, "w-[78%] h-3.5")} />
        <span className={cn(skeletonBlock, "w-[54%] h-3.5")} />
      </div>
    </div>
  );
}

function formatCell(value) {
  if (value === null || value === undefined) return "-";
  if (typeof value === "object") return String(value);
  return String(value).length > 18 ? `${String(value).slice(0, 17)}…` : String(value);
}

function ThinkingIndicator() {
  const [frame, setFrame] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setFrame((current) => (current + 1) % thinkingEmoticons.length);
    }, 800);
    return () => window.clearInterval(timer);
  }, []);

  const current = thinkingEmoticons[frame];

  return (
    <div className="flex items-center gap-2.5 text-ink-muted text-sm" role="status" aria-label="Generating response">
      <span className="inline-block w-14 text-center font-mono text-brand-bright text-base leading-none" aria-hidden="true">{current.face}</span>
      <span>{current.text}…</span>
    </div>
  );
}

const Message = memo(function Message({ message, token, documents = [], datasetName }) {
  const sourceDocuments = (message.document_ids || []).map((id) => ({
    id,
    name: documents.find((document) => document.id === id)?.name || "Saved document",
  }));
  const sourceDataset = sourceDocuments.length ? "" : message.dataset_name || datasetName;
  const hasChart = message.tool_calls?.some((call) => call.result?.chart_url);

  if (message.role === "user") {
    return (
      <div className="flex justify-end mb-6">
        <div className="w-fit max-w-[min(80%,58ch)] flex flex-col items-end gap-1.5">
          <div className="max-w-full px-4 py-3 border border-[rgba(96,165,250,0.28)] rounded-[14px_14px_4px_14px] bg-[#1a2942] text-ink text-[0.9375rem] leading-[1.55] [overflow-wrap:break-word] whitespace-pre-wrap [[data-theme=light]_&]:border-[rgba(37,99,235,0.2)] [[data-theme=light]_&]:bg-[#e8f0ff]">{message.content}</div>
          <MessageSources documents={sourceDocuments} datasetName={sourceDataset} label="Applied" className="max-w-full justify-end mt-0" />
        </div>
      </div>
    );
  }

  return (
    <article className="mb-8">
      <div className="flex items-center gap-2.5 mb-2">
        <div className="flex items-baseline flex-wrap gap-2">
          <span className="inline-flex items-baseline gap-1.5">
            <span className="font-mono text-brand-bright text-[0.8125rem] leading-none" aria-hidden="true">{hasChart ? "\\(^o^)/" : "(^o^)"}</span>
            <strong className="text-ink font-sans text-sm font-semibold">Datalyst</strong>
          </span>
          <span className="text-ink-muted font-mono text-xs">
            {message.provider || "Assistant"}
            {message.model ? ` · ${message.model}` : ""}
          </span>
        </div>
      </div>
      <div className="max-w-[68ch] text-ink text-base leading-[1.65] [overflow-wrap:break-word] [&_li>p]:m-0 [&_pre_code]:p-0 [&_pre_code]:border-0 [&_pre_code]:bg-transparent">
        <ReactMarkdown components={markdownComponents} remarkPlugins={[remarkGfm]}>{message.content || ""}</ReactMarkdown>
      </div>
      {hasChart && (
        <div className="flex max-w-[min(100%,68rem)] flex-col gap-3.5 mt-4 mb-3" aria-label="Charts created from this answer">
          {message.tool_calls.filter((call) => call.result?.chart_url).map((call, index) => (
            <ChartImage key={`${call.name}-${index}`} chartUrl={call.result.chart_url} token={token} />
          ))}
        </div>
      )}
      <MessageSources documents={sourceDocuments} datasetName={sourceDataset} label="Sources" />
      {message.tool_calls?.length > 0 && (
        <details className="max-w-[68ch] mt-3.5 mb-0 overflow-hidden border border-hairline rounded-[10px] bg-panel forced-colors:border-[CanvasText]">
          <summary className="flex items-center justify-between gap-2.5 px-3.5 py-2.5 list-none text-ink-secondary cursor-pointer text-[0.8125rem] font-medium [&::-webkit-details-marker]:hidden [details[open]_&]:border-b [details[open]_&]:border-hairline">
            Analysis details
            <span className="text-ink-muted text-xs">{message.tool_calls.length} {message.tool_calls.length === 1 ? "step" : "steps"}</span>
          </summary>
          <div className="px-3.5 py-3">
            {message.tool_calls.map((call, index) => (
              <div className="[&:not(:first-child)]:mt-3 [&:not(:first-child)]:pt-3 [&:not(:first-child)]:border-t [&:not(:first-child)]:border-hairline" key={`${call.name}-${index}`}>
                <div className="mb-1.5 text-brand-bright text-[0.8125rem] font-semibold capitalize">{call.name.replaceAll("_", " ")}</div>
                <pre className="m-0 overflow-auto max-h-[240px] p-3 border border-hairline rounded-lg bg-canvas text-ink-secondary font-mono text-xs leading-[1.5] whitespace-pre-wrap [word-break:break-word]">{JSON.stringify({ arguments: call.arguments, result: call.result }, null, 2)}</pre>
              </div>
            ))}
          </div>
        </details>
      )}
    </article>
  );
});

function ChartImage({ chartUrl, token }) {
  const [imageUrl, setImageUrl] = useState("");
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl = "";
    setImageUrl("");
    setUnavailable(false);
    fetch(resolveChartUrl(chartUrl), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }).then((response) => {
      if (response.status === 401) {
        sessionStorage.removeItem("datalyst-token");
        window.dispatchEvent(new Event("datalyst-session-expired"));
      }
      if (!response.ok) throw new Error("Chart unavailable");
      return response.blob();
    }).then((blob) => {
      if (!active) return;
      objectUrl = URL.createObjectURL(blob);
      setImageUrl(objectUrl);
    }).catch(() => {
      if (active) {
        setImageUrl("");
        setUnavailable(true);
      }
    });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [chartUrl, token]);

  if (imageUrl) return <img className="block w-[min(100%,56rem)] max-w-full h-auto mt-3 border border-hairline rounded-[10px] bg-white" src={imageUrl} alt="Chart created from your dataset" />;
  return unavailable ? <p className="w-[min(100%,56rem)] m-0 px-4 py-3.5 border border-hairline rounded-[10px] text-ink-muted text-sm">This chart is no longer available. Run the analysis again to recreate it.</p> : null;
}

function MessageSources({ documents, datasetName, label, className }) {
  if (!documents.length && !datasetName) return null;

  return (
    <div className={cn("max-w-[68ch] flex flex-wrap items-center gap-1.5 mt-2.5", className)} aria-label={`${label} for this message`}>
      <span className="mr-0.5 text-ink-muted text-[0.6875rem] font-semibold tracking-[0.04em] uppercase">{label}</span>
      {documents.map((document) => (
        <span className="min-w-0 max-w-full inline-flex items-center gap-[0.3rem] px-[0.45rem] py-[0.2rem] overflow-hidden border border-hairline rounded-full bg-panel2 text-ink-secondary text-[0.6875rem] leading-[1.35] text-ellipsis whitespace-nowrap [&_svg]:flex-none [&_svg]:text-brand-bright" key={document.id} title={document.name}>
          <FileText size={13} aria-hidden="true" />
          {document.name}
        </span>
      ))}
      {datasetName && (
        <span className="min-w-0 max-w-full inline-flex items-center gap-[0.3rem] px-[0.45rem] py-[0.2rem] overflow-hidden border border-hairline rounded-full bg-panel2 text-ink-secondary text-[0.6875rem] leading-[1.35] text-ellipsis whitespace-nowrap [&_svg]:flex-none [&_svg]:text-brand-bright" title={datasetName}>
          <Database size={13} aria-hidden="true" />
          {datasetName}
        </span>
      )}
    </div>
  );
}
