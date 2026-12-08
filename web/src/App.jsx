import { useEffect, useMemo, useRef, useState } from "react";
import "./App.css";

const PIPELINE_STEPS = [
  { id: "context", label: "1. Input & Context", stages: ["prompt", "resource"] },
  { id: "thinking", label: "2. Robot Thinking", stages: ["llm_thinking"] },
  { id: "tool", label: "3. MCP Tool", stages: ["tool_call", "tool_result"] },
  { id: "done", label: "4. Response", stages: ["done", "final"] },
];

const PRIMITIVE_EXAMPLES = [
  {
    key: "resource",
    title: "Resources",
    decorator: "@mcp.resource",
    owner: "App-controlled (@)",
    ownerClass: "owner-app",
    description:
      "Read-only data fetched directly by the client app and injected into the prompt before calling the LLM.",
    sample: "¿Qué fases tiene @plan.md ?",
    cta: "Try Resource (@plan.md)",
  },
  {
    key: "prompt",
    title: "Prompts",
    decorator: "@mcp.prompt",
    owner: "User-controlled (/)",
    ownerClass: "owner-user",
    description:
      "Reusable, parameterized instruction templates exposed by the MCP server as slash commands.",
    sample: "/summarize notes.txt",
    cta: "Try Prompt (/summarize)",
  },
  {
    key: "tool",
    title: "Tools",
    decorator: "@mcp.tool",
    owner: "LLM-controlled (Auto)",
    ownerClass: "owner-llm",
    description:
      "Executable functions discovered by the LLM, which autonomously decides when and with what arguments to call them.",
    sample: "Lee architecture.md con tu herramienta y resumime sus 3 capas.",
    cta: "Try Tool (Auto call)",
  },
];

function StepIcon({ id }) {
  if (id === "context") {
    return (
      <svg viewBox="0 0 24 24" className="step-svg" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <path d="M14 2v6h6M8 13h8M8 17h5" />
      </svg>
    );
  }
  if (id === "thinking") {
    return (
      <svg viewBox="0 0 24 24" className="step-svg" fill="none" stroke="currentColor" strokeWidth="1.8">
        <rect x="4" y="7" width="16" height="12" rx="3" />
        <path d="M12 7V4M9 12h.01M15 12h.01M9 16h6" />
        <circle cx="12" cy="3" r="1" fill="currentColor" />
      </svg>
    );
  }
  if (id === "tool") {
    return (
      <svg viewBox="0 0 24 24" className="step-svg" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" className="step-svg" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="12" cy="12" r="9" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  );
}

function PipelineBar({ activeStage, statusText, traceEvents, isRunning }) {
  const activeIndex = PIPELINE_STEPS.findIndex((s) =>
    s.stages.includes(activeStage)
  );

  return (
    <section className="pipeline-bar" aria-label="MCP Robot Pipeline">
      <div className="pipeline-steps">
        {PIPELINE_STEPS.map((step, idx) => {
          let stateClass = "idle";
          if (activeStage === "error") {
            stateClass = idx === 0 ? "done" : "idle";
          } else if (activeIndex !== -1) {
            if (idx < activeIndex || activeStage === "final" || activeStage === "done") {
              stateClass = idx <= activeIndex ? "done" : "idle";
            }
            if (idx === activeIndex && isRunning && activeStage !== "done" && activeStage !== "final") {
              stateClass = "active";
            }
          }

          return (
            <div key={step.id} className="pipeline-node-wrap">
              <div className={`pipeline-node ${stateClass}`}>
                <StepIcon id={step.id} />
                <span>{step.label}</span>
              </div>
              {idx < PIPELINE_STEPS.length - 1 && (
                <div className={`pipeline-arrow ${idx < activeIndex ? "lit" : ""}`}>
                  →
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div className="pipeline-status">
        <span className={`status-pill ${isRunning ? "running" : ""}`}>
          {isRunning ? "PROCESSING" : activeStage === "error" ? "ERROR" : "READY"}
        </span>
        <span className="status-detail">{statusText}</span>
        {traceEvents.length > 0 && (
          <span className="trace-count">{traceEvents.length} events</span>
        )}
      </div>
    </section>
  );
}

export default function App() {
  const [health, setHealth] = useState({
    provider: "...",
    model: "...",
    llm_status: { code: 200, ok: true, message: "Ready" },
  });
  const [pinging, setPinging] = useState(false);
  const [resources, setResources] = useState([]);
  const [prompts, setPrompts] = useState([]);
  const [tools, setTools] = useState([]);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [docContent, setDocContent] = useState("");
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeSuggestion, setActiveSuggestion] = useState(0);

  const [activeStage, setActiveStage] = useState("idle");
  const [activeToolName, setActiveToolName] = useState(null);
  const [usedTools, setUsedTools] = useState([]);
  const [statusText, setStatusText] = useState(
    "Send a message, @resource, or /prompt to watch the MCP pipeline in action."
  );
  const [traceEvents, setTraceEvents] = useState([]);

  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    async function loadInitial() {
      try {
        const [hRes, rRes, pRes, tRes] = await Promise.all([
          fetch("/api/health"),
          fetch("/api/resources"),
          fetch("/api/prompts"),
          fetch("/api/tools"),
        ]);
        if (hRes.ok) setHealth(await hRes.json());
        if (rRes.ok) {
          const data = await rRes.json();
          setResources(data.resources || []);
        }
        if (pRes.ok) {
          const data = await pRes.json();
          setPrompts(data.prompts || []);
        }
        if (tRes.ok) {
          const data = await tRes.json();
          setTools(data.tools || []);
        }
      } catch {
        setError("Could not connect to FastAPI backend on port 8000.");
      }
    }
    loadInitial();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function loadDocPreview(docId) {
    setSelectedDoc(docId);
    try {
      const res = await fetch(`/api/resources/${encodeURIComponent(docId)}`);
      if (!res.ok) throw new Error("Failed to read document");
      const data = await res.json();
      setDocContent(data.content);
    } catch (err) {
      setDocContent(`Error loading ${docId}: ${err.message}`);
    }
  }

  const suggestions = useMemo(() => {
    const trimmedStart = input.trimStart();

    const lastAt = input.lastIndexOf("@");
    if (lastAt !== -1) {
      const afterAt = input.slice(lastAt + 1);
      if (!afterAt.includes(" ")) {
        return resources
          .filter((r) => r.toLowerCase().startsWith(afterAt.toLowerCase()))
          .map((r) => ({
            type: "resource",
            label: `@${r}`,
            meta: "Resource",
            value: `${input.slice(0, lastAt)}@${r} `,
          }));
      }
    }

    if (trimmedStart.startsWith("/")) {
      const withoutSlash = trimmedStart.slice(1);
      const hasSpace = withoutSlash.includes(" ");
      const parts = withoutSlash.split(/\s+/);

      if (!hasSpace) {
        const prefix = parts[0] || "";
        return prompts
          .filter((p) => p.name.toLowerCase().startsWith(prefix.toLowerCase()))
          .map((p) => ({
            type: "prompt",
            label: `/${p.name}`,
            meta: p.description,
            value: `/${p.name} `,
          }));
      }

      if (parts.length >= 1) {
        const cmd = parts[0];
        const validPrompt = prompts.some((p) => p.name === cmd);
        // Only suggest document argument while typing the first argument (no trailing space after 2nd part)
        if (validPrompt) {
          if (parts.length === 1 && withoutSlash.endsWith(" ")) {
            return resources.map((r) => ({
              type: "resource",
              label: r,
              meta: `Arg for /${cmd}`,
              value: `/${cmd} ${r} `,
            }));
          }
          if (parts.length === 2 && !withoutSlash.endsWith(" ")) {
            const argPrefix = parts[1];
            return resources
              .filter((r) => r.toLowerCase().startsWith(argPrefix.toLowerCase()))
              .map((r) => ({
                type: "resource",
                label: r,
                meta: `Arg for /${cmd}`,
                value: `/${cmd} ${r} `,
              }));
          }
        }
      }
    }

    return [];
  }, [input, resources, prompts]);

  useEffect(() => {
    setActiveSuggestion(0);
  }, [suggestions.length]);

  function applySuggestion(suggestion) {
    setInput(suggestion.value);
    inputRef.current?.focus();
  }

  async function handleSend(e, overrideText) {
    e?.preventDefault();
    const text = (overrideText ?? input).trim();
    if (!text || loading) return;

    setError("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    if (overrideText === undefined) setInput("");
    setLoading(true);
    setActiveStage("resource");
    setActiveToolName(null);
    setUsedTools([]);
    setStatusText("Preparing request...");
    const currentTrace = [];
    const currentPrimitives = new Set();
    setTraceEvents([]);

    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      if (!res.ok || !res.body) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Request failed");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";

        for (const chunk of chunks) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const event = JSON.parse(line.slice(5).trim());

          if (event.stage === "error") {
            setHealth((prev) => ({
              ...prev,
              llm_status: {
                code: event.status_code || 500,
                ok: false,
                message: event.detail || "Streaming error",
              },
            }));
            throw new Error(event.detail || "Streaming error");
          }

          setActiveStage(event.stage);
          if (event.stage === "resource") currentPrimitives.add("Resource");
          if (event.stage === "prompt") currentPrimitives.add("Prompt");
          if (event.stage === "tool_call") {
            currentPrimitives.add("Tool");
            setActiveToolName(event.tool);
            setUsedTools((prev) =>
              prev.includes(event.tool) ? prev : [...prev, event.tool]
            );
          }
          if (event.stage === "tool_result" || event.stage === "done") {
            setActiveToolName(null);
          }

          if (event.stage === "final") {
            setActiveToolName(null);
            setStatusText("Completed.");
            setHealth((prev) => ({
              ...prev,
              llm_status: { code: event.status_code || 200, ok: true, message: "OK" },
            }));
            setMessages((prev) => [
              ...prev,
              {
                role: "assistant",
                content: event.response,
                trace: currentTrace,
                primitives: Array.from(currentPrimitives),
              },
            ]);
            if (Array.isArray(event.resources)) {
              setResources(event.resources);
            }
            if (selectedDoc) {
              loadDocPreview(selectedDoc);
            }
          } else {
            const detail = event.arguments
              ? `${event.detail} (${JSON.stringify(event.arguments)})`
              : event.detail;
            setStatusText(detail || event.stage);
            currentTrace.push({ stage: event.stage, detail });
            setTraceEvents([...currentTrace]);
          }
        }
      }
    } catch (err) {
      setActiveStage("error");
      setActiveToolName(null);
      setStatusText(err.message);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handlePing() {
    if (pinging) return;
    setPinging(true);
    try {
      const res = await fetch("/api/health/ping", { method: "POST" });
      if (res.ok) {
        const status = await res.json();
        setHealth((prev) => ({ ...prev, llm_status: status }));
      }
    } catch {
      setHealth((prev) => ({
        ...prev,
        llm_status: { code: 503, ok: false, message: "Backend unreachable" },
      }));
    } finally {
      setPinging(false);
    }
  }

  async function handleReset() {
    try {
      await fetch("/api/reset", { method: "POST" });
      setMessages([]);
      setError("");
      setActiveStage("idle");
      setActiveToolName(null);
      setUsedTools([]);
      setTraceEvents([]);
      setStatusText(
        "Send a message, @resource, or /prompt to watch the MCP pipeline in action."
      );
    } catch {
      setError("Failed to reset conversation.");
    }
  }

  function handleKeyDown(e) {
    if (suggestions.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveSuggestion((i) => (i + 1) % suggestions.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveSuggestion((i) => (i - 1 + suggestions.length) % suggestions.length);
        return;
      }
      if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
        e.preventDefault();
        applySuggestion(suggestions[activeSuggestion]);
        return;
      }
    }

    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="dot" />
          <h1>MCP Multi-LLM Chat</h1>
        </div>
        <div className="topbar-actions">
          <span
            className={`http-pill ${health.llm_status?.ok ? "ok" : "err"}`}
            title={health.llm_status?.message || ""}
          >
            HTTP {health.llm_status?.code ?? 200}
            {health.llm_status?.ok ? " OK" : " ERR"}
          </span>
          <button
            className="btn-secondary btn-compact"
            onClick={handlePing}
            disabled={pinging}
            type="button"
            title="Test live LLM API connectivity"
          >
            {pinging ? "Pinging..." : "Ping"}
          </button>
          <span className="badge">
            {health.provider} · {health.model}
          </span>
          <button className="btn-secondary" onClick={handleReset} type="button">
            New Chat
          </button>
        </div>
      </header>

      <div className="workspace">
        <aside className="sidebar">
          <div className="sidebar-title">MCP Primitives Explorer</div>

          {/* 1. RESOURCES */}
          <div className={`primitive-block ${activeStage === "resource" ? "glow-app" : ""}`}>
            <div className="primitive-header">
              <h2>1. Resources</h2>
              <span className="owner-badge owner-app" title="Fetched directly by the client app">
                App (@)
              </span>
            </div>
            <ul className="doc-list">
              {resources.map((docId) => (
                <li
                  key={docId}
                  className={selectedDoc === docId ? "doc-item active" : "doc-item"}
                >
                  <button
                    className="doc-name"
                    onClick={() => loadDocPreview(docId)}
                    type="button"
                    title="Preview file content"
                  >
                    {docId}
                  </button>
                  <button
                    className="doc-attach"
                    title={`Insert @${docId}`}
                    onClick={() => {
                      setInput(
                        (prev) =>
                          `${prev}${prev && !prev.endsWith(" ") ? " " : ""}@${docId} `
                      );
                      inputRef.current?.focus();
                    }}
                    type="button"
                  >
                    @
                  </button>
                </li>
              ))}
            </ul>
          </div>

          {/* 2. PROMPTS */}
          <div className={`primitive-block ${activeStage === "prompt" ? "glow-user" : ""}`}>
            <div className="primitive-header">
              <h2>2. Prompts</h2>
              <span className="owner-badge owner-user" title="Triggered explicitly by the user">
                User (/)
              </span>
            </div>
            <ul className="primitive-list">
              {prompts.map((p) => (
                <li key={p.name} className="primitive-item">
                  <button
                    type="button"
                    className="primitive-btn"
                    title={p.description}
                    onClick={() => {
                      setInput(`/${p.name} `);
                      inputRef.current?.focus();
                    }}
                  >
                    <span className="prim-name">/{p.name}</span>
                    <span className="prim-sub">
                      {p.arguments?.length ? `<${p.arguments.join(", ")}>` : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          {/* 3. TOOLS */}
          <div className={`primitive-block ${activeToolName ? "glow-llm" : ""}`}>
            <div className="primitive-header">
              <h2>3. Tools</h2>
              <span className="owner-badge owner-llm" title="Invoked autonomously by the LLM">
                LLM (Auto)
              </span>
            </div>
            <ul className="primitive-list">
              {tools.map((t) => {
                const isRunningNow = activeToolName === t.name;
                const wasUsed = usedTools.includes(t.name);
                return (
                  <li
                    key={t.name}
                    className={`tool-card ${isRunningNow ? "running" : wasUsed ? "used" : ""}`}
                    title={t.description}
                  >
                    <div className="tool-row">
                      <span className="tool-name">{t.name}</span>
                      {isRunningNow && <span className="tool-live">RUNNING</span>}
                      {!isRunningNow && wasUsed && <span className="tool-used">CALLED</span>}
                    </div>
                    <div className="tool-params">
                      ({t.parameters.join(", ")})
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* DOCUMENT PREVIEW */}
          <div className="sidebar-preview">
            <h3>{selectedDoc ? `Preview: ${selectedDoc}` : "Document Preview"}</h3>
            <pre className="preview-box">
              {selectedDoc
                ? docContent
                : "Click a Resource above to inspect its live contents on disk."}
            </pre>
          </div>
        </aside>

        <main className="chat-panel">
          <PipelineBar
            activeStage={activeStage}
            statusText={statusText}
            traceEvents={traceEvents}
            isRunning={loading}
          />

          <div className="messages">
            {messages.length === 0 && (
              <div className="welcome-wrap">
                <div className="welcome-header">
                  <h2>The 3 MCP Primitives in Action</h2>
                  <p>
                    Each primitive in <code>mcp_server.py</code> is distinguished by{" "}
                    <strong>who decides to activate it</strong>. Try one below:
                  </p>
                </div>
                <div className="primitives-grid">
                  {PRIMITIVE_EXAMPLES.map((item) => (
                    <div key={item.key} className="prim-card">
                      <div className="prim-card-top">
                        <span className="prim-card-title">{item.title}</span>
                        <span className={`owner-badge ${item.ownerClass}`}>
                          {item.owner}
                        </span>
                      </div>
                      <code className="prim-decorator">{item.decorator}</code>
                      <p className="prim-desc">{item.description}</p>
                      <button
                        type="button"
                        className="prim-try-btn"
                        onClick={() => handleSend(null, item.sample)}
                      >
                        {item.cta}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, idx) => (
              <div key={idx} className={`bubble ${msg.role}`}>
                <div className="bubble-top">
                  <span className="bubble-role">
                    {msg.role === "user" ? "You" : "Assistant"}
                  </span>
                  {msg.primitives && msg.primitives.length > 0 && (
                    <div className="prim-pills">
                      {msg.primitives.map((p) => (
                        <span
                          key={p}
                          className={`prim-pill prim-${p.toLowerCase()}`}
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="bubble-content">{msg.content}</div>
                {msg.trace && msg.trace.length > 0 && (
                  <details className="trace-details">
                    <summary>MCP Trace ({msg.trace.length} steps)</summary>
                    <ul>
                      {msg.trace.map((t, i) => (
                        <li key={i}>
                          <code>{t.stage}</code> — {t.detail}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            ))}

            {loading && (
              <div className="bubble assistant">
                <div className="bubble-role">Assistant</div>
                <div className="bubble-content muted">{statusText}</div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {error && <div className="error-banner">{error}</div>}

          <div className="composer-wrap">
            <div className="quick-prompts">
              {prompts.map((p) => (
                <button
                  key={p.name}
                  className="prompt-chip"
                  type="button"
                  onClick={() => {
                    setInput(`/${p.name} `);
                    inputRef.current?.focus();
                  }}
                >
                  /{p.name}
                </button>
              ))}
            </div>

            {suggestions.length > 0 && (
              <ul className="autocomplete-menu">
                {suggestions.map((s, idx) => (
                  <li
                    key={`${s.label}-${idx}`}
                    className={idx === activeSuggestion ? "ac-item active" : "ac-item"}
                    onMouseDown={(e) => {
                      e.preventDefault();
                      applySuggestion(s);
                    }}
                  >
                    <span className="ac-label">{s.label}</span>
                    <span className="ac-meta">{s.meta}</span>
                  </li>
                ))}
              </ul>
            )}

            <form className="composer" onSubmit={(e) => handleSend(e)}>
              <input
                ref={inputRef}
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Type a message, @document (Resource), or /prompt (Prompt)..."
                disabled={loading}
              />
              <button className="btn-primary" type="submit" disabled={loading || !input.trim()}>
                Send
              </button>
            </form>
          </div>
        </main>
      </div>
    </div>
  );
}
