"use client";

import {
  ArrowDownToLine, ArrowRight, ArrowUp, ArrowUpRight, BookOpen, Check, ChevronDown, CircleHelp, Clipboard,
  FileText, FlaskConical, FolderOpen, GitCompare, Library, MessageSquare, Moon, PanelLeft,
  Plus, Quote, RotateCcw, Settings, Sparkles, Square, Sun, Trash2, Upload, X,
} from "lucide-react";
import { FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Account, Citation, Doc, Evaluation, Message, Preview, Space,
  authorize, download, get, logout, mutate, refresh, request, streamAnswer,
} from "./api-client";

type Mode = "auto" | "summary" | "compare" | "report" | "extract" | "quiz" | "questions" | "timeline" | "table";
type Dialog = { kind: "account" | "evaluation" } | {
  kind: "title"; heading: string; initial: string; save: (title: string) => Promise<void>;
} | { kind: "confirm"; heading: string; detail: string; save: () => Promise<void> };

const MODES: { value: Mode; label: string; prompt: string }[] = [
  { value: "auto", label: "Ask anything", prompt: "" },
  { value: "summary", label: "Summarize", prompt: "Summarize the main findings and key details." },
  { value: "compare", label: "Compare documents", prompt: "Compare the key findings across the selected sources." },
  { value: "report", label: "Research report", prompt: "Write a research report on the key findings, supporting evidence, and limitations." },
  { value: "extract", label: "Extract JSON", prompt: "Extract the key information into structured JSON." },
  { value: "questions", label: "Study questions", prompt: "Generate study questions from the selected documents." },
  { value: "quiz", label: "Make a quiz", prompt: "Create a short quiz with source-backed answers." },
  { value: "timeline", label: "Extract timeline", prompt: "Create a chronological timeline of documented events." },
  { value: "table", label: "Analyze a table", prompt: "Analyze the tables and explain the key values and units." },
];

function Brand() {
  return <div className="brand"><span className="brand-mark"><Library size={20} /></span><span>DocuMind <small>AI</small></span></div>;
}

function Modal({ label, busy, dismiss, children }: {
  label: string; busy: boolean; dismiss: () => void; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement;
    dialog?.showModal();
    dialog?.querySelector("input")?.focus();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return <dialog ref={ref} className="modal-surface" aria-labelledby={label}
    onCancel={event => { event.preventDefault(); if (!busy) dismiss(); }}
    onKeyDown={event => {
      if (event.key !== "Tab") return;
      const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href]',
      ));
      const first = controls[0];
      const last = controls.at(-1);
      if (!first || !last) return;
      const boundary = event.shiftKey ? first : last;
      if (document.activeElement === boundary) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    }}
    onClick={event => { if (event.target === event.currentTarget && !busy) dismiss(); }}>
    {children}
  </dialog>;
}

function WorkspaceSample() {
  return <figure className="hero-art" aria-label="Example of a question, an answer, and its citation">
    <div className="sample-window">
      <header className="sample-top">
        <span className="sample-glyph"><Library size={17} aria-hidden="true" /></span>
        <strong>Water Research Demo</strong>
        <span className="sample-window-controls" aria-hidden="true"><i /><i /><i /></span>
      </header>
      <div className="sample-layout">
        <div className="sample-chat">
          <p className="sample-question">What was the Alpine Field Lab budget?</p>
          <div className="sample-answer">
            <span><Sparkles size={15} aria-hidden="true" /> DocuMind</span>
            <p>The Alpine Field Lab launched with a budget of <strong>$48,000</strong>. <sup>1</sup></p>
          </div>
        </div>
        <div className="sample-evidence">
          <span className="sample-evidence-label"><Quote size={14} aria-hidden="true" /> Evidence</span>
          <div className="sample-excerpt">
            <strong><FileText size={13} aria-hidden="true" /> Field Research.md</strong>
            <p>The Alpine Field Lab launched on 2023-06-12 with a budget of <mark>$48,000</mark>.</p>
          </div>
        </div>
      </div>
    </div>
    <figcaption><span className="sample-glyph"><Check size={16} aria-hidden="true" /></span> Every cited passage is one click away.</figcaption>
  </figure>;
}

function Landing({ enter, dark, toggleTheme }: {
  enter: (account: Account) => void; dark: boolean; toggleTheme: () => void;
}) {
  const [mode, setMode] = useState<"login" | "register" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function handle(action: string, event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const data = event ? new FormData(event.currentTarget) : null;
    setBusy(true);
    setError("");
    try {
      const session = await authorize(action, data ? {
        email: String(data.get("email")), password: String(data.get("password")),
      } : undefined);
      enter(session.user);
    } catch (problem) { setError((problem as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="landing">
    <header className="landing-nav"><Brand /><nav>
      <button className="icon-button" aria-label={dark ? "Use light mode" : "Use dark mode"} onClick={toggleTheme}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
      <button className="quiet-button" onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
      <button className="primary" onClick={() => { setMode("register"); setError(""); }}>Create account <ArrowRight size={16} /></button>
    </nav></header>
    <main className="landing-body">
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow"><BookOpen size={15} aria-hidden="true" /> Document research workspace</span>
          <h1>Find answers<br />in your <em>documents.</em></h1>
          <p>Ask questions across your PDFs, notes, and spreadsheets. Compare sources and trace each finding back to the original passage.</p>
          <div className="hero-actions">
            <button className="primary" disabled={busy} onClick={() => handle("demo")}>{busy && !mode ? "Opening demo…" : "Open demo workspace"} <ArrowRight size={18} /></button>
            <button className="quiet-button" onClick={() => { setMode("register"); setError(""); }}>Create your workspace</button>
          </div>
          {!mode && error && <p role="alert" className="error">{error}</p>}
        </div>
        <WorkspaceSample />
      </section>
      <div className="landing-features">
        <div><FolderOpen size={21} /><span><strong>Collect your sources</strong><small>PDF, Word, spreadsheets, Markdown, and text</small></span></div>
        <div><GitCompare size={21} /><span><strong>Compare and synthesize</strong><small>Explore findings across multiple documents</small></span></div>
        <div><Quote size={21} /><span><strong>Verify the evidence</strong><small>Jump to the passage behind a citation</small></span></div>
      </div>
    </main>
    {mode && <Modal label="auth-title" busy={busy} dismiss={() => setMode(null)}>
      <form className="modal" onSubmit={event => handle(mode, event)}>
        <button type="button" className="icon-button modal-close" aria-label="Close" onClick={() => setMode(null)}><X size={18} /></button>
        <h2 id="auth-title">{mode === "login" ? "Sign in" : "Create a private workspace"}</h2>
        <label>Email<input type="email" name="email" autoComplete="email" required /></label>
        <label>Password<input type="password" name="password" minLength={10} autoComplete={mode === "login" ? "current-password" : "new-password"} required /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
      </form>
    </Modal>}
  </div>;
}

function Workspace({ account, exit, dark, toggleTheme }: {
  account: Account; exit: () => void; dark: boolean; toggleTheme: () => void;
}) {
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [workspace, setWorkspace] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [conversations, setConversations] = useState<Space[]>([]);
  const [conversation, setConversation] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<Mode>("auto");
  const [stream, setStream] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [drag, setDrag] = useState(false);
  const [sources, setSources] = useState<Citation[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [highlight, setHighlight] = useState("");
  const [panel, setPanel] = useState<"documents" | "evidence" | null>(null);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [dialogValue, setDialogValue] = useState("");
  const [dialogBusy, setDialogBusy] = useState(false);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [generation, setGeneration] = useState("");
  const abort = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const lastPayload = useRef<{ question: string; mode: Mode; document_ids: string[] } | null>(null);
  const errorMessage = (problem: unknown) => setError((problem as Error).message);
  const root = `/workspaces/${workspace}`;
  const activeSpace = spaces.find(item => item.id === workspace);
  const completed = docs.filter(doc => doc.status === "completed").length;
  const needsPolling = docs.some(doc => doc.status === "queued" || doc.status === "running");
  const activeConversation = conversations.find(item => item.id === conversation);

  useEffect(() => {
    let active = true;
    get<Space[]>("/workspaces").then(items => {
      if (!active) return;
      setSpaces(items);
      const preferred = localStorage.getItem(`documind-workspace-${account.id}`);
      setWorkspace(items.find(space => space.id === preferred)?.id ?? items[0]?.id ?? "");
    }).catch(problem => { if (active) errorMessage(problem); });
    get<{ generation: string }>("/settings").then(config => { if (active) setGeneration(config.generation); }).catch(() => undefined);
    return () => { active = false; abort.current?.abort(); };
  }, [account.id]);

  useEffect(() => {
    if (!workspace) return;
    let active = true;
    localStorage.setItem(`documind-workspace-${account.id}`, workspace);
    Promise.all([get<Doc[]>(`${root}/documents`), get<Space[]>(`${root}/conversations`)]).then(([documents, chats]) => {
      if (!active) return;
      setDocs(documents);
      setConversations(chats);
      const preferred = localStorage.getItem(`documind-chat-${workspace}`);
      setConversation(chats.find(chat => chat.id === preferred)?.id ?? "");
    }).catch(problem => { if (active) errorMessage(problem); });
    return () => { active = false; };
  }, [account.id, root, workspace]);

  useEffect(() => {
    if (!workspace || !needsPolling) return;
    let active = true;
    let inFlight = false;
    const timer = setInterval(async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const items = await get<Doc[]>(`${root}/documents`);
        if (active) setDocs(items);
      } catch (problem) { if (active) errorMessage(problem); }
      finally { inFlight = false; }
    }, 1700);
    return () => { active = false; clearInterval(timer); };
  }, [needsPolling, root, workspace]);

  useEffect(() => {
    if (!conversation) return;
    let active = true;
    localStorage.setItem(`documind-chat-${workspace}`, conversation);
    get<Message[]>(`/conversations/${conversation}/messages`).then(items => {
      if (!active) return;
      setMessages(current => current.some(item => item.id.startsWith("local-")) ? current : items);
      const evidence = [...items].reverse().find(item => item.role === "assistant");
      if (evidence) setSources(evidence.citations);
    }).catch(problem => { if (active) errorMessage(problem); });
    return () => { active = false; };
  }, [conversation, workspace]);

  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [messages, stream, status]);
  useEffect(() => {
    if (highlight) document.getElementById(`passage-${highlight}`)?.scrollIntoView({ block: "center" });
  }, [highlight, preview, panel]);

  function switchChat(id: string) {
    if (id && id === conversation) { setPanel(null); return; }
    setConversation(id);
    setMessages([]);
    setSources([]);
    setPreview(null);
    lastPayload.current = null;
    if (!id) localStorage.removeItem(`documind-chat-${workspace}`);
    setPanel(null);
  }

  function switchWorkspace(id: string) {
    if (id === workspace) return;
    switchChat("");
    setWorkspace(id);
    setDocs([]);
    setSelected([]);
    setConversations([]);
    setError("");
    setNotice("");
  }

  function nameDialog(heading: string, initial: string, save: (title: string) => Promise<void>) {
    setDialogValue(initial);
    setDialog({ kind: "title", heading, initial, save });
  }

  async function submitDialog(event: FormEvent) {
    event.preventDefault();
    if (!dialog || !("save" in dialog)) return;
    setDialogBusy(true);
    try {
      if (dialog.kind === "title") await dialog.save(dialogValue.trim());
      else await dialog.save();
      setDialog(null);
    } catch (problem) { errorMessage(problem); }
    finally { setDialogBusy(false); }
  }

  function addSpace() {
    nameDialog("Create a workspace", "", async title => {
      const item = await mutate<Space>("/workspaces", "POST", { title });
      setSpaces(old => [...old, item]);
      switchWorkspace(item.id);
    });
  }

  async function pushFiles(files: File[]) {
    if (!workspace || uploading || !files.length) return;
    setUploading(true);
    setError("");
    setNotice("");
    let accepted = 0;
    const failures: string[] = [];
    for (const file of files.slice(0, 20)) {
      const body = new FormData();
      body.set("file", file);
      try {
        const doc: Doc = await (await request(`${root}/documents`, { method: "POST", body })).json();
        setDocs(old => [...old.filter(item => item.id !== doc.id), doc]);
        accepted++;
      } catch (problem) { failures.push(`${file.name}: ${(problem as Error).message}`); }
    }
    if (accepted) setNotice(`${accepted} ${accepted === 1 ? "file" : "files"} queued for indexing.`);
    if (failures.length) setError(failures.join(" "));
    setUploading(false);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function viewDocument(id: string, passage = "") {
    setPanel("evidence");
    try {
      setPreview(await get<Preview>(`/documents/${id}/preview`));
      setHighlight(passage);
    } catch (problem) { errorMessage(problem); }
  }

  async function ask(regenerate = false) {
    const recent = [...messages].reverse().find(item => item.role === "user");
    const payload = regenerate
      ? lastPayload.current ?? { question: recent?.content ?? "", mode: "auto", document_ids: selected }
      : { question: question.trim(), mode, document_ids: selected };
    if (!payload.question || busy || !workspace || !completed) return;
    setBusy(true);
    setError("");
    setNotice("");
    setStream("");
    setStatus("Preparing evidence");
    setPreview(null);
    const controller = new AbortController();
    abort.current = controller;
    let chatId = conversation;
    try {
      if (!chatId) {
        const chat = await mutate<Space>(`${root}/conversations`, "POST", { title: payload.question.slice(0, 64) });
        chatId = chat.id;
        setConversations(old => [chat, ...old]);
        setConversation(chat.id);
      }
      if (!regenerate) {
        setQuestion("");
        setMessages(old => [...old, { id: `local-${Date.now()}`, role: "user", content: payload.question, trace: [], citations: [] }]);
      }
      lastPayload.current = payload;
      await streamAnswer(`/conversations/${chatId}/ask`, { ...payload, regenerate }, controller.signal, (event, value) => {
        if (event === "status") setStatus(String(value));
        if (event === "delta") setStream(old => old + String(value));
        if (event === "done") {
          const message = value as Message;
          setMessages(old => {
            const items = regenerate && old.at(-1)?.role === "assistant" ? old.slice(0, -1) : old;
            return [...items.filter(item => item.id !== message.id), message];
          });
          setSources(message.citations);
          setStream("");
        }
      });
    } catch (problem) {
      if (!controller.signal.aborted) errorMessage(problem);
      else setNotice("Response stream stopped.");
    } finally {
      abort.current = null;
      setBusy(false);
      setStream("");
      setStatus("");
      if (chatId) get<Message[]>(`/conversations/${chatId}/messages`).then(items => {
        if (!abort.current && localStorage.getItem(`documind-chat-${workspace}`) === chatId) setMessages(items);
      }).catch(() => undefined);
    }
  }

  function chooseMode(command: Mode) {
    setMode(command);
    if (!question.trim()) setQuestion(MODES.find(item => item.value === command)?.prompt ?? "");
    input.current?.focus();
  }

  async function showEvaluation() {
    setDialog({ kind: "evaluation" });
    try { setEvaluation(await get<Evaluation>("/evaluation")); } catch (problem) { errorMessage(problem); }
  }

  function renderMessage(message: Message, last: boolean) {
    if (message.role === "user") return <article className="message user-message" key={message.id}><p>{message.content}</p></article>;
    const activate = (citation: Citation) => { setSources(message.citations); void viewDocument(citation.document_id, citation.chunk_id); };
    function cited(children: React.ReactNode): React.ReactNode {
      if (typeof children !== "string") return children;
      return children.split(/(\[\d+\])/g).map((part, index) => {
        const item = message.citations.find(citation => part === `[${citation.id}]`);
        return item ? <button className="citation-inline" key={index} onClick={() => activate(item)} aria-label={`Source ${item.id}: ${item.name}`}>{item.id}</button> : part;
      });
    }
    return <article className="message assistant-message" key={message.id}>
      <div className="assistant-heading"><Sparkles size={16} /><strong>DocuMind</strong></div>
      <div className="markdown"><Markdown remarkPlugins={[remarkGfm]} allowedElements={[
        "p", "h1", "h2", "h3", "h4", "strong", "em", "del", "code", "pre", "blockquote", "ul", "ol", "li",
        "table", "thead", "tbody", "tr", "th", "td", "hr", "br",
      ]} unwrapDisallowed components={{
        p: ({ children }) => <p>{Array.isArray(children) ? children.map(cited) : cited(children)}</p>,
        li: ({ children }) => <li>{Array.isArray(children) ? children.map(cited) : cited(children)}</li>,
      }}>{message.content}</Markdown></div>
      <div className="message-actions">
        <button className="quiet-button" onClick={() => navigator.clipboard.writeText(message.content).then(() => setNotice("Response copied.")).catch(errorMessage)}><Clipboard size={15} /> Copy</button>
        <button className="quiet-button" onClick={() => download(`/messages/${message.id}/export/md`, "documind-report.md").catch(errorMessage)}><ArrowDownToLine size={15} /> Markdown</button>
        <button className="quiet-button" onClick={() => download(`/messages/${message.id}/export/pdf`, "documind-report.pdf").catch(errorMessage)}><ArrowDownToLine size={15} /> PDF</button>
        {last && <button disabled={busy} className="quiet-button" onClick={() => ask(true)}><RotateCcw size={15} /> Regenerate</button>}
      </div>
      {message.trace.length > 0 && <details className="trace"><summary>Execution trace</summary><ol>{message.trace.map((step, index) => <li key={index}>{step}</li>)}</ol></details>}
    </article>;
  }

  return <div className="app-shell">
    <header className="app-bar">
      <div className="app-identity"><button className="icon-button mobile-control" aria-label="Open documents" aria-expanded={panel === "documents"} aria-controls="documents-panel" onClick={() => setPanel(panel === "documents" ? null : "documents")}><PanelLeft size={19} /></button><Brand /></div>
      <div className="app-actions">
        <button className="quiet-button eval-button" onClick={showEvaluation} aria-label="Evaluation"><FlaskConical size={17} /><span>Evaluation</span></button>
        <button className="icon-button" aria-label={dark ? "Use light mode" : "Use dark mode"} onClick={toggleTheme}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
        <button className="avatar" aria-label="Account settings" onClick={() => setDialog({ kind: "account" })}>{account.demo ? "D" : account.email?.charAt(0).toUpperCase() || "A"}</button>
        <button className="icon-button mobile-control" aria-label="Open evidence" aria-expanded={panel === "evidence"} aria-controls="evidence-panel" onClick={() => setPanel(panel === "evidence" ? null : "evidence")}><Quote size={18} /></button>
      </div>
    </header>
    <div className="app-grid">
      {panel && <button className="panel-overlay" aria-label="Close side panel" onClick={() => setPanel(null)} />}
      <aside id="documents-panel" className={`left-panel ${panel === "documents" ? "panel-open" : ""}`} aria-label="Documents and chats">
        <div className="section-caption">Workspace</div>
        <div className="workspace-picker">
          <FolderOpen size={17} /><select aria-label="Workspace" value={workspace} disabled={busy || uploading} onChange={event => switchWorkspace(event.target.value)}>
            {!spaces.length && <option value="">Loading…</option>}
            {spaces.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select><ChevronDown size={15} />
          <button className="icon-button" aria-label="Create workspace" disabled={busy || uploading} onClick={addSpace}><Plus size={17} /></button>
        </div>
        <div className="sidebar-heading"><h2>Sources <small>{docs.length}</small></h2>
          {activeSpace && <button className="quiet-button micro" onClick={() => nameDialog("Rename workspace", activeSpace.title, async title => {
            const item = await mutate<Space>(root, "PATCH", { title });
            setSpaces(old => old.map(space => space.id === item.id ? item : space));
          })}>Rename</button>}
        </div>
        <button className={`upload-zone ${drag ? "drag-over" : ""}`} type="button" disabled={!workspace || uploading}
          onClick={() => fileInput.current?.click()} onDragOver={event => { event.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)} onDrop={event => { event.preventDefault(); setDrag(false); void pushFiles(Array.from(event.dataTransfer.files)); }}>
          <span className="upload-icon"><Upload size={17} aria-hidden="true" /></span><span className="upload-copy">{uploading ? "Uploading files…" : "Add documents"}<small>Drop files here · Up to 8 MB each</small></span>
        </button>
        <input ref={fileInput} type="file" aria-label="Upload documents" accept=".pdf,.docx,.txt,.md,.csv,.xlsx" hidden multiple onChange={event => pushFiles(Array.from(event.target.files ?? []))} />
        <div className="file-list">
          {docs.map(doc => <div className="file-row" data-selected={selected.includes(doc.id)} key={doc.id}>
            <input type="checkbox" aria-label={`Select ${doc.name}`} checked={selected.includes(doc.id)} disabled={doc.status !== "completed" || busy}
              onChange={event => setSelected(old => event.target.checked ? [...old, doc.id] : old.filter(id => id !== doc.id))} />
            <button className="file-main" onClick={() => viewDocument(doc.id)} title={doc.name}><span className="file-icon"><FileText size={16} aria-hidden="true" /></span><span className="file-label">{doc.name}<small>{doc.status === "completed" ? `${Math.max(1, Math.round(doc.size / 1024))} KB · Ready` : doc.status === "failed" ? doc.error ?? "Indexing failed" : `${doc.status === "queued" ? "Queued" : "Indexing"} · ${doc.progress}%`}</small></span></button>
            {doc.status === "failed" && <button className="icon-button tiny" aria-label={`Retry ${doc.name}`} onClick={() => mutate<Doc>(`/documents/${doc.id}/retry`, "POST").then(item => setDocs(old => old.map(file => file.id === item.id ? item : file))).catch(errorMessage)}><RotateCcw size={14} /></button>}
            <button className="icon-button tiny" disabled={busy} aria-label={`Delete ${doc.name}`} onClick={() => setDialog({
              kind: "confirm", heading: "Delete document?", detail: doc.name, save: async () => {
                await mutate(`/documents/${doc.id}`, "DELETE");
                setDocs(old => old.filter(item => item.id !== doc.id));
                setSelected(old => old.filter(id => id !== doc.id));
                setSources(old => old.filter(item => item.document_id !== doc.id));
                setPreview(null);
                if (conversation) setMessages(await get<Message[]>(`/conversations/${conversation}/messages`));
              },
            })}><Trash2 size={14} /></button>
          </div>)}
        </div>
        <div className="sidebar-heading history-heading"><h2>Conversations</h2><button className="icon-button tiny" aria-label="New conversation" disabled={busy} onClick={() => switchChat("")}><Plus size={17} /></button></div>
        <div className="chat-list">
          {!conversations.length && <small className="muted">Your chats will appear here.</small>}
          {conversations.map(chat => <button className={`chat-row ${conversation === chat.id ? "active" : ""}`} key={chat.id} aria-current={conversation === chat.id ? "true" : undefined} disabled={busy} onClick={() => switchChat(chat.id)}><MessageSquare size={15} /><span>{chat.title}</span></button>)}
        </div>
        <button className="sidebar-account quiet-button" onClick={() => setDialog({ kind: "account" })}><Settings size={16} /> Settings</button>
      </aside>
      <main className="chat-panel">
        <div className="chat-header">
          <div><span className="section-caption">Research workspace</span><h2>{activeConversation?.title ?? activeSpace?.title ?? "Workspace"}</h2></div>
          {activeConversation && <div className="chat-settings">
            <button className="quiet-button micro" disabled={busy} onClick={() => nameDialog("Rename conversation", activeConversation.title, async title => {
              const item = await mutate<Space>(`/conversations/${conversation}`, "PATCH", { title });
              setConversations(old => old.map(chat => chat.id === item.id ? item : chat));
            })}>Rename</button>
            <button className="icon-button tiny" aria-label="Delete conversation" disabled={busy} onClick={() => setDialog({
              kind: "confirm", heading: "Delete conversation?", detail: activeConversation.title, save: async () => {
                await mutate(`/conversations/${conversation}`, "DELETE");
                setConversations(old => old.filter(chat => chat.id !== conversation));
                switchChat("");
              },
            })}><Trash2 size={16} /></button>
          </div>}
        </div>
        <div className="chat-scroll">
          {!messages.length && !busy ? <div className="chat-empty">
            <div className="welcome-icon"><Sparkles size={27} aria-hidden="true" /></div>
            <h1>{completed ? "What would you like to know?" : "Start with a source"}</h1>
            <p>{completed ? "Ask a question, compare sources, or create a research brief from your documents." : "Add documents to this workspace. Once they’re ready, you can ask questions and check the supporting passages."}</p>
            {completed ? <div className="suggestions">
              <button onClick={() => chooseMode("summary")}><BookOpen size={18} /><span>Summarize sources</span><ArrowRight size={15} /></button>
              <button onClick={() => chooseMode("compare")}><GitCompare size={18} /><span>Compare documents</span><ArrowRight size={15} /></button>
              <button onClick={() => chooseMode("report")}><FileText size={18} /><span>Write a research brief</span><ArrowRight size={15} /></button>
              {account.demo && <button onClick={() => { setMode("auto"); setQuestion("What was the Alpine Field Lab budget?"); input.current?.focus(); }}><CircleHelp size={18} /><span>Ask about the field lab</span><ArrowRight size={15} /></button>}
            </div> : <button className="quiet-button outlined" disabled={uploading || !workspace} onClick={() => fileInput.current?.click()}><Plus size={17} /> Add documents</button>}
          </div> : <div className="thread">
            {messages.map((message, index) => renderMessage(message, index === messages.length - 1))}
            {busy && <article className="message assistant-message" aria-live="polite"><div className="assistant-heading"><Sparkles size={16} /><strong>DocuMind</strong></div>
              <p className={stream ? "stream-copy" : "muted"}>{stream || status || "Preparing evidence"}</p></article>}
            <div ref={bottom} />
          </div>}
        </div>
        <div className="composer-region">
          {error && <div className="feedback error" role="alert">{error}<button className="icon-button tiny" aria-label="Dismiss error" onClick={() => setError("")}><X size={15} /></button></div>}
          {notice && <div className="feedback" role="status">{notice}<button className="icon-button tiny" aria-label="Dismiss notification" onClick={() => setNotice("")}><X size={15} /></button></div>}
          <form className="composer" onSubmit={event => { event.preventDefault(); void ask(); }}>
            <textarea ref={input} aria-label="Ask a question" placeholder="Ask a question about your documents…" rows={2} maxLength={2000} value={question}
              onChange={event => setQuestion(event.target.value)} onKeyDown={event => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void ask(); }
              }} />
            <div className="composer-controls">
              <label className="mode-picker"><Sparkles size={15} /><select aria-label="Analysis mode" value={mode} onChange={event => setMode(event.target.value as Mode)}>{MODES.map(item => <option value={item.value} key={item.value}>{item.label}</option>)}</select><ChevronDown size={13} /></label>
              <span className="scope">{selected.length ? `${selected.length} selected` : "All sources"}</span>
              {busy ? <button type="button" className="send-button" aria-label="Stop response" onClick={() => abort.current?.abort()}><Square size={15} /></button>
                : <button className="send-button" aria-label="Send question" disabled={!question.trim() || !completed}><ArrowUp size={19} /></button>}
            </div>
          </form>
          {generation === "extractive" && <p className="generation-note">Extractive mode · Answers quote indexed passages.</p>}
        </div>
      </main>
      <aside id="evidence-panel" className={`right-panel ${panel === "evidence" ? "panel-open" : ""}`} aria-label="Evidence and document preview">
        <header className="evidence-heading"><Quote size={18} /><h2>{preview ? "Document preview" : "Evidence"}</h2>{preview && <button className="icon-button tiny" aria-label="Back to citations" onClick={() => { setPreview(null); setHighlight(""); }}><X size={17} /></button>}</header>
        {preview ? <div className="preview">
          <h3>{preview.name}</h3>
          {docs.some(doc => doc.id === preview.document_id) && <button className="quiet-button outlined" onClick={() => download(`/documents/${preview.document_id}/download`, preview.name).catch(errorMessage)}><ArrowDownToLine size={15} /> Download original</button>}
          {!preview.passages.length && <p className="muted">Searchable passages appear after indexing.</p>}
          {preview.passages.map(passage => <div id={`passage-${passage.id}`} className={`preview-passage ${highlight === passage.id ? "highlight" : ""}`} key={passage.id}>
            {(passage.page || passage.section) && <small>{passage.page ? `Page ${passage.page} ` : ""}{passage.section}</small>}
            <p>{passage.text}</p></div>)}
        </div> : sources.length ? <div className="evidence-list">{sources.map(item => <button key={item.chunk_id} className="source-card" onClick={() => viewDocument(item.document_id, item.chunk_id)}>
          <span className="source-card-name"><b>{item.id}</b><strong>{item.name}</strong><ArrowUpRight size={15} aria-hidden="true" /></span>
          <span className="source-meta">{item.page ? `Page ${item.page}` : item.section ?? "Document excerpt"}</span>
          <span className="source-excerpt">{item.excerpt}</span>
        </button>)}</div> : <div className="evidence-empty"><span><Quote size={23} /></span><h3>No citations yet</h3><p>Ask a question to see the source passages alongside your answer.</p></div>}
      </aside>
    </div>
    {dialog && <Modal label="workspace-modal" busy={dialogBusy} dismiss={() => setDialog(null)}>
      <form className="modal" onSubmit={submitDialog}>
        <button type="button" className="icon-button modal-close" aria-label="Close" onClick={() => setDialog(null)}><X size={18} /></button>
        <h2 id="workspace-modal">{dialog.kind === "account" ? "Account settings" : dialog.kind === "evaluation" ? "Retrieval evaluation" : "heading" in dialog ? dialog.heading : ""}</h2>
        {dialog.kind === "account" && <><p>{account.email ?? "Demo account · Expires after 24 hours"}</p>
          <p className="muted">Generation mode: {generation || "Loading configuration"}</p>
          <button type="button" className="quiet-button outlined" onClick={() => logout().then(exit).catch(errorMessage)}>Sign out</button></>}
        {dialog.kind === "evaluation" && <div className="evaluation">
          {evaluation?.runs.length ? <><p className="muted">{evaluation.cases} labeled questions · {evaluation.embedding} · {evaluation.reranker}</p>
            <table><thead><tr><th>Pipeline</th><th>P@3</th><th>R@3</th><th>MRR</th><th>ms</th></tr></thead><tbody>
              {evaluation.runs.map(run => <tr key={run.name}><th>{run.name}</th><td>{run.precision_at_3.toFixed(2)}</td><td>{run.recall_at_3.toFixed(2)}</td><td>{run.mrr.toFixed(2)}</td><td>{run.latency_ms.toFixed(2)}</td></tr>)}
            </tbody></table></> : <p className="muted">{evaluation ? "No evaluation results are available." : "Loading evaluation results…"}</p>}
        </div>}
        {dialog.kind === "title" && <><label>Title<input value={dialogValue} onChange={event => setDialogValue(event.target.value)} maxLength={100} required /></label><button className="primary" disabled={dialogBusy || !dialogValue.trim()}>Save</button></>}
        {dialog.kind === "confirm" && <><p>{dialog.detail}</p><button className="primary danger" disabled={dialogBusy}>Delete</button></>}
      </form>
    </Modal>}
  </div>;
}

export default function Home() {
  const [account, setAccount] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);
  const [dark, setDark] = useState(() => typeof window !== "undefined" && localStorage.getItem("documind-theme") === "dark");
  useEffect(() => {
    let active = true;
    const expire = () => setAccount(null);
    window.addEventListener("documind-session-expired", expire);
    refresh().then(session => { if (active) setAccount(session.user); }).catch(() => undefined).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; window.removeEventListener("documind-session-expired", expire); };
  }, []);
  const toggleTheme = useCallback(() => {
    setDark(current => {
      localStorage.setItem("documind-theme", current ? "light" : "dark");
      return !current;
    });
  }, []);
  return <div className={`theme ${dark ? "dark" : ""}`}>
    {loading ? <div className="boot"><Brand /><p role="status">Opening DocuMind…</p></div> : account
      ? <Workspace key={account.id} account={account} exit={() => setAccount(null)} dark={dark} toggleTheme={toggleTheme} />
      : <Landing enter={setAccount} dark={dark} toggleTheme={toggleTheme} />}
  </div>;
}
