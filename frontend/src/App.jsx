import { useState, useEffect, useRef, useCallback } from "react";
import ForceGraph2D from "react-force-graph-2d";
import axios from "axios";
import ReactMarkdown from "react-markdown";
import {
  Network,
  MessageSquare,
  Database,
  RefreshCw,
  ZoomIn,
  ZoomOut,
  Send,
  Info,
  X,
  ChevronDown,
  ChevronRight,
  Loader,
  AlertCircle,
  CheckCircle,
  Search,
  Filter,
} from "lucide-react";
import "./App.css";

const API = "";

/* ── colour / icon maps (must match backend) ─────────────────────────── */
const COLORS = {
  Customer: "#4f86f7",
  Order: "#f7b731",
  OrderItem: "#fd9644",
  Product: "#26de81",
  Plant: "#a29bfe",
  Address: "#b2bec3",
  Delivery: "#00cec9",
  Invoice: "#e17055",
  Payment: "#55efc4",
};
const ICONS = {
  Customer: "👤",
  Order: "📦",
  OrderItem: "🔖",
  Product: "⚙️",
  Plant: "🏭",
  Address: "📍",
  Delivery: "🚚",
  Invoice: "🧾",
  Payment: "💳",
};
const LABEL_ABBR = {
  Customer: "CUST",
  Order: "ORD",
  Product: "PROD",
  Delivery: "DEL",
  Invoice: "INV",
  Payment: "PAY",
  Plant: "PLT",
  Address: "ADDR",
  OrderItem: "ITEM",
};

/* ── helpers ─────────────────────────────────────────────────────────── */
const shortId = (id = "") => (id.length > 10 ? id.slice(0, 10) + "…" : id);
const getOrCreateSessionId = () => {
  const existing = localStorage.getItem("session_id");
  if (existing) return existing;
  const created =
    (globalThis.crypto && crypto.randomUUID && crypto.randomUUID()) ||
    `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  localStorage.setItem("session_id", created);
  return created;
};

export default function App() {
  /* graph state */
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [selectedNode, setSelectedNode] = useState(null);
  const [nodeDetail, setNodeDetail] = useState(null);
  const [labelFilter, setLabelFilter] = useState(new Set());
  const [allLabels, setAllLabels] = useState([]);
  const [highlightIds, setHighlightIds] = useState(new Set());
  const [colorMode, setColorMode] = useState("label");
  const graphRef = useRef();

  /* chat state */
  const [sessionId] = useState(getOrCreateSessionId);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "👋 Hi! Ask me anything about orders, deliveries, invoices, payments, customers, or products.",
      ts: Date.now(),
    },
  ]);
  const [input, setInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [streaming, setStreaming] = useState(true);
  const [chatMode, setChatMode] = useState("answer");
  const [suggestions, setSuggestions] = useState([]);
  const chatEndRef = useRef();

  /* sidebar panel */
  const [activePanel, setActivePanel] = useState("graph"); // 'graph' | 'chat'

  /* seed state */
  const [seeding, setSeeding] = useState(false);
  const [seedMsg, setSeedMsg] = useState("");

  /* search + analysis */
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [analysis, setAnalysis] = useState({ degree: null, components: null });

  /* ── load graph ───────────────────────────────────────────────────── */
  const loadGraph = useCallback(async () => {
    setLoadingGraph(true);
    try {
      const { data } = await axios.get(`${API}/api/graph/full?limit=300`);
      const labels = [...new Set(data.nodes.map((n) => n.label))];
      setAllLabels(labels);
      setLabelFilter(new Set(labels));

      setGraphData({
        nodes: data.nodes.map((n) => ({
          ...n,
          __color: n.color || COLORS[n.label] || "#ccc",
          __label: n.label,
        })),
        links: data.edges.map((e) => ({
          ...e,
          source: e.source,
          target: e.target,
          __type: e.label,
        })),
      });
    } catch (err) {
      console.error("Graph load error:", err);
    } finally {
      setLoadingGraph(false);
    }
  }, []);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);
  useEffect(() => {
    axios
      .get(`${API}/api/chat/suggestions`)
      .then(({ data }) => setSuggestions(data.suggestions || []))
      .catch(() => {});
  }, []);

  /* ── filtered graph ───────────────────────────────────────────────── */
  const filteredGraph = {
    nodes: graphData.nodes.filter((n) => labelFilter.has(n.label)),
    links: graphData.links.filter((l) => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      const srcNode = graphData.nodes.find((n) => n.id === srcId);
      const tgtNode = graphData.nodes.find((n) => n.id === tgtId);
      return (
        srcNode &&
        tgtNode &&
        labelFilter.has(srcNode.label) &&
        labelFilter.has(tgtNode.label)
      );
    }),
  };

  /* ── node click ───────────────────────────────────────────────────── */
  const applyHighlights = useCallback(
    (ids) => {
      const set = new Set((ids || []).map((x) => (typeof x === "string" ? x : x.id)));
      setHighlightIds(set);
      if (graphRef.current && set.size) {
        graphRef.current.zoomToFit(
          450,
          60,
          (n) => set.has(n.id) && labelFilter.has(n.label),
        );
      }
    },
    [labelFilter],
  );

  const componentColor = useCallback((cid) => {
    const hue = (Number(cid) * 137.508) % 360;
    return `hsl(${hue} 70% 55%)`;
  }, []);

  const onNodeClick = async (node) => {
    setSelectedNode(node);
    setNodeDetail(null);
    try {
      const { data } = await axios.get(`${API}/api/graph/node/${node.id}`);
      setNodeDetail(data);
    } catch (e) {
      console.error(e);
    }
  };

  const runSearch = async () => {
    const q = searchQuery.trim();
    if (!q) return;
    setSearchLoading(true);
    try {
      const { data } = await axios.get(
        `${API}/api/graph/search?query=${encodeURIComponent(q)}&limit=20&mode=hybrid`,
      );
      setSearchResults(data.results || []);
    } catch {
      setSearchResults([]);
    } finally {
      setSearchLoading(false);
    }
  };

  const loadDegreeAnalysis = async () => {
    try {
      const { data } = await axios.get(`${API}/api/graph/analysis/degree?top=15`);
      setAnalysis((prev) => ({ ...prev, degree: data.results || [] }));
    } catch {
      setAnalysis((prev) => ({ ...prev, degree: [] }));
    }
  };

  const loadComponents = async () => {
    try {
      const { data } = await axios.get(`${API}/api/graph/analysis/components`);
      setAnalysis((prev) => ({ ...prev, components: data }));
      const map = data.node_component || {};
      setGraphData((prev) => ({
        ...prev,
        nodes: prev.nodes.map((n) => ({
          ...n,
          __component: map[n.id],
        })),
      }));
      setColorMode("component");
    } catch {
      setAnalysis((prev) => ({ ...prev, components: null }));
    }
  };

  const highlightComponent = (componentId) => {
    const map = analysis.components?.node_component;
    if (!map) return;
    const ids = Object.keys(map)
      .filter((k) => map[k] === componentId)
      .slice(0, 400);
    applyHighlights(ids);
  };

  /* ── expand node ──────────────────────────────────────────────────── */
  const expandNode = async (nodeId) => {
    try {
      const { data } = await axios.get(
        `${API}/api/graph/expand/${nodeId}?depth=1`,
      );
      if (!data.nodes.length) return;
      setGraphData((prev) => {
        const existingIds = new Set(prev.nodes.map((n) => n.id));
        const newNodes = data.nodes
          .filter((n) => !existingIds.has(n.id))
          .map((n) => ({
            ...n,
            __color: n.color || COLORS[n.label] || "#ccc",
            __label: n.label,
          }));
        const existingEdgeIds = new Set(prev.links.map((l) => l.id));
        const newLinks = data.edges
          .filter((e) => e.id && !existingEdgeIds.has(e.id))
          .map((e) => ({
            ...e,
            source: e.source,
            target: e.target,
            __type: e.label,
          }));
        return {
          nodes: [...prev.nodes, ...newNodes],
          links: [...prev.links, ...newLinks],
        };
      });
      setAllLabels((prev) => {
        const s = new Set(prev);
        data.nodes.forEach((n) => s.add(n.label));
        return [...s];
      });
    } catch (e) {
      console.error(e);
    }
  };

  /* ── chat ─────────────────────────────────────────────────────────── */
  const sendMessage = async (text) => {
    const msg = (text || input).trim();
    if (!msg) return;
    setInput("");
    setSearchResults([]);
    setMessages((prev) => [
      ...prev,
      { role: "user", content: msg, ts: Date.now() },
    ]);
    setChatLoading(true);
    try {
      const assistantId = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
      setMessages((prev) => [
        ...prev,
        { id: assistantId, role: "assistant", content: "", ts: Date.now() },
      ]);

      const updateAssistant = (patch) =>
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, ...patch } : m)),
        );

      if (streaming) {
        const res = await fetch(`${API}/api/chat/stream`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: msg,
            session_id: sessionId,
            mode: chatMode,
          }),
        });
        if (!res.ok || !res.body) throw new Error("stream_failed");
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";

        const handleEvent = (eventType, dataStr) => {
          if (eventType === "meta") {
            const meta = JSON.parse(dataStr || "{}");
            updateAssistant({
              resultCount: meta.result_count,
              rejected: meta.rejected,
              elapsedMs: meta.elapsed_ms,
              highlightNodes: meta.highlight_nodes || null,
            });
            if (meta.highlight_nodes?.length) applyHighlights(meta.highlight_nodes);
            return;
          }
          if (eventType === "chunk") {
            const payload = JSON.parse(dataStr || "{}");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, content: (m.content || "") + (payload.text || "") }
                  : m,
              ),
            );
          }
        };

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const parts = buf.split("\n\n");
          buf = parts.pop() || "";
          for (const part of parts) {
            const lines = part.split("\n").filter(Boolean);
            const eventLine = lines.find((l) => l.startsWith("event:"));
            const dataLine = lines.find((l) => l.startsWith("data:"));
            const eventType = eventLine ? eventLine.slice(6).trim() : "message";
            const dataStr = dataLine ? dataLine.slice(5).trim() : "";
            if (eventType === "done") continue;
            handleEvent(eventType, dataStr);
          }
        }
      } else {
        const { data } = await axios.post(`${API}/api/chat`, {
          message: msg,
          session_id: sessionId,
          mode: chatMode,
        });
        let content = data.answer;
        if (data.rejected) content = `⚠️ ${data.answer}`;
        updateAssistant({
          content,
          resultCount: data.result_count,
          rejected: data.rejected,
          elapsedMs: data.elapsed_ms,
          highlightNodes: data.highlight_nodes || null,
        });
        if (data.highlight_nodes?.length) applyHighlights(data.highlight_nodes);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "❌ Error contacting the server. Is the API running?",
          ts: Date.now(),
          error: true,
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  /* ── seed ─────────────────────────────────────────────────────────── */
  const seedDatabase = async (clear = false) => {
    setSeeding(true);
    setSeedMsg("");
    try {
      const { data } = await axios.post(`${API}/api/seed?clear=${clear}`);
      setSeedMsg(`✅ ${data.message}`);
      await loadGraph();
    } catch (e) {
      setSeedMsg(`❌ ${e.response?.data?.detail || e.message}`);
    } finally {
      setSeeding(false);
    }
  };

  /* ── node canvas renderer ─────────────────────────────────────────── */
  const drawNode = useCallback(
    (node, ctx, globalScale) => {
      const label = node.__label || node.label || "Unknown";
      const color =
        colorMode === "component" && node.__component !== undefined
          ? componentColor(node.__component)
          : node.__color || COLORS[label] || "#ccc";
      const r = 6;

      ctx.beginPath();
      ctx.arc(node.x, node.y, r, 0, 2 * Math.PI);
      ctx.fillStyle = color;
      ctx.fill();

      if (highlightIds.has(node.id)) {
        ctx.beginPath();
        ctx.arc(node.x, node.y, r + 3.5, 0, 2 * Math.PI);
        ctx.strokeStyle = "rgba(255, 230, 128, 0.95)";
        ctx.lineWidth = 2.5;
        ctx.stroke();
      }

      ctx.strokeStyle =
        selectedNode?.id === node.id ? "#fff" : "rgba(255,255,255,0.2)";
      ctx.lineWidth = selectedNode?.id === node.id ? 2 : 0.5;
      ctx.stroke();

      if (globalScale >= 1.2) {
        const fontSize = 3.5;
        ctx.font = `${fontSize}px Inter, sans-serif`;
        ctx.fillStyle = "#fff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(shortId(node.id), node.x, node.y + r + 3);
      }
    },
    [selectedNode, highlightIds, colorMode, componentColor],
  );

  /* ── render ───────────────────────────────────────────────────────── */
  return (
    <div className="app-shell">
      {/* Top bar */}
      <header className="topbar">
        <div className="topbar-brand">
          <Network size={22} />
          <span>Business Graph Explorer</span>
        </div>
        <div className="topbar-actions">
          <button
            className={`tab-btn ${activePanel === "graph" ? "active" : ""}`}
            onClick={() => setActivePanel("graph")}
          >
            <Database size={16} /> Graph
          </button>
          <button
            className={`tab-btn ${activePanel === "chat" ? "active" : ""}`}
            onClick={() => setActivePanel("chat")}
          >
            <MessageSquare size={16} /> Chat
          </button>
          <button
            className="icon-btn"
            onClick={loadGraph}
            title="Refresh graph"
          >
            <RefreshCw size={16} className={loadingGraph ? "spin" : ""} />
          </button>
        </div>
      </header>

      <main className="main-area">
        {/* ── Left: Graph View ──────────────────────────────────────── */}
        <section
          className={`graph-pane ${activePanel !== "graph" ? "hidden-mobile" : ""}`}
        >
          {/* Graph toolbar */}
          <div className="graph-toolbar">
            <span className="stat-badge">
              {filteredGraph.nodes.length} nodes · {filteredGraph.links.length}{" "}
              edges
            </span>
            <div className="graph-tools">
              <div className="search-box">
                <Search size={14} />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") runSearch();
                    if (e.key === "Escape") setSearchResults([]);
                  }}
                  placeholder="Search entities…"
                />
                <button
                  className="tool-btn"
                  onClick={runSearch}
                  disabled={searchLoading || !searchQuery.trim()}
                  title="Search"
                >
                  {searchLoading ? <Loader size={14} className="spin" /> : "Go"}
                </button>
              </div>
              {searchResults.length > 0 && (
                <div className="search-results">
                  {searchResults.map((r) => (
                    <button
                      key={`${r.label}:${r.id}`}
                      className="search-result"
                      onClick={() => {
                        applyHighlights([r.id]);
                        onNodeClick({ id: r.id, label: r.label, properties: {} });
                        setSearchResults([]);
                      }}
                    >
                      <span className="sr-label">{r.label}</span>
                      <span className="sr-id">{r.id}</span>
                    </button>
                  ))}
                </div>
              )}
              <button
                className="tool-btn"
                onClick={() => setHighlightIds(new Set())}
                disabled={!highlightIds.size}
                title="Clear highlights"
              >
                Clear Highlights
              </button>
              <button className="tool-btn" onClick={loadDegreeAnalysis}>
                Top Degree
              </button>
              <button className="tool-btn" onClick={loadComponents}>
                Components
              </button>
              <select
                className="tool-select"
                value={colorMode}
                onChange={(e) => setColorMode(e.target.value)}
              >
                <option value="label">Color: Label</option>
                <option value="component">Color: Component</option>
              </select>
            </div>
            <div className="label-filters">
              {allLabels.map((lbl) => (
                <button
                  key={lbl}
                  className={`filter-pill ${labelFilter.has(lbl) ? "active" : ""}`}
                  style={{ "--pill-color": COLORS[lbl] || "#ccc" }}
                  onClick={() =>
                    setLabelFilter((prev) => {
                      const s = new Set(prev);
                      s.has(lbl) ? s.delete(lbl) : s.add(lbl);
                      return s;
                    })
                  }
                >
                  {ICONS[lbl] || "●"} {lbl}
                </button>
              ))}
            </div>
            <div className="seed-area">
              {seedMsg && <span className="seed-msg">{seedMsg}</span>}
              <button
                className="seed-btn"
                onClick={() => seedDatabase(false)}
                disabled={seeding}
              >
                {seeding ? (
                  <Loader size={14} className="spin" />
                ) : (
                  <Database size={14} />
                )}
                Seed Data
              </button>
              <button
                className="seed-btn danger"
                onClick={() => seedDatabase(true)}
                disabled={seeding}
              >
                Reset & Seed
              </button>
            </div>
          </div>

          {/* Graph canvas */}
          <div className="graph-canvas-wrap">
            {loadingGraph && (
              <div className="graph-loading">
                <Loader className="spin" size={32} />
                <span>Loading graph…</span>
              </div>
            )}
            <ForceGraph2D
              ref={graphRef}
              graphData={filteredGraph}
              nodeCanvasObject={drawNode}
              nodeCanvasObjectMode={() => "replace"}
              linkColor={() => "rgba(255,255,255,0.15)"}
              linkWidth={1}
              linkDirectionalArrowLength={4}
              linkDirectionalArrowRelPos={1}
              linkLabel={(l) => l.__type || l.label || ""}
              onNodeClick={onNodeClick}
              backgroundColor="#0f1117"
              width={undefined}
              height={undefined}
            />
          </div>
        </section>

        {/* ── Right panel: Node detail + Chat ───────────────────────── */}
        <aside className="side-panel">
          {analysis.degree && (
            <div className="analysis-card">
              <div className="analysis-header">
                <span>Analysis</span>
                <button
                  className="icon-btn small"
                  onClick={() => setAnalysis({ degree: null, components: analysis.components })}
                  title="Close"
                >
                  <X size={14} />
                </button>
              </div>
              <div className="analysis-body">
                <div className="analysis-section-title">Top Degree</div>
                <div className="analysis-list">
                  {analysis.degree.map((r, idx) => (
                    <button
                      key={`${r.label}:${r.id}:${idx}`}
                      className="analysis-item"
                      onClick={() => {
                        applyHighlights([r.id]);
                        onNodeClick({ id: r.id, label: r.label, properties: {} });
                      }}
                    >
                      <span className="analysis-item-left">
                        {r.label} {r.id}
                      </span>
                      <span className="analysis-item-right">{r.degree}</span>
                    </button>
                  ))}
                </div>
                {analysis.components?.top_components?.length ? (
                  <>
                    <div className="analysis-section-title">Components</div>
                    <div className="analysis-list">
                      {analysis.components.top_components.slice(0, 6).map((c) => (
                        <button
                          key={c.component_id}
                          className="analysis-item"
                          onClick={() => highlightComponent(c.component_id)}
                        >
                          <span className="analysis-item-left">
                            Component {c.component_id}
                          </span>
                          <span className="analysis-item-right">{c.size}</span>
                        </button>
                      ))}
                    </div>
                  </>
                ) : null}
              </div>
            </div>
          )}
          {/* Node detail card */}
          {selectedNode && (
            <div className="node-card">
              <div
                className="node-card-header"
                style={{ borderColor: COLORS[selectedNode.label] || "#ccc" }}
              >
                <span className="node-icon">
                  {ICONS[selectedNode.label] || "●"}
                </span>
                <div>
                  <div className="node-type">{selectedNode.label}</div>
                  <div className="node-id">{selectedNode.id}</div>
                </div>
                <button
                  className="close-btn"
                  onClick={() => setSelectedNode(null)}
                >
                  <X size={14} />
                </button>
              </div>

              <div className="node-props">
                {Object.entries(selectedNode.properties || {})
                  .filter(([k]) => !["id"].includes(k))
                  .map(([k, v]) => (
                    <div className="prop-row" key={k}>
                      <span className="prop-key">{k}</span>
                      <span className="prop-val">{String(v)}</span>
                    </div>
                  ))}
              </div>

              {nodeDetail && (
                <div className="node-rels">
                  <div className="rel-section">
                    <strong>
                      Outgoing (
                      {nodeDetail.relationships?.outgoing?.length || 0})
                    </strong>
                    {nodeDetail.relationships?.outgoing?.map((r, i) => (
                      <div key={i} className="rel-row out">
                        <span className="rel-type">→ {r.rel}</span>
                        <button
                          className="rel-node-btn"
                          onClick={() =>
                            onNodeClick({
                              id: r.node_id,
                              label: r.node_label,
                              properties: {},
                            })
                          }
                        >
                          {ICONS[r.node_label] || "●"} {r.node_id}
                        </button>
                      </div>
                    ))}
                  </div>
                  <div className="rel-section">
                    <strong>
                      Incoming (
                      {nodeDetail.relationships?.incoming?.length || 0})
                    </strong>
                    {nodeDetail.relationships?.incoming?.map((r, i) => (
                      <div key={i} className="rel-row inc">
                        <span className="rel-type">← {r.rel}</span>
                        <button
                          className="rel-node-btn"
                          onClick={() =>
                            onNodeClick({
                              id: r.node_id,
                              label: r.node_label,
                              properties: {},
                            })
                          }
                        >
                          {ICONS[r.node_label] || "●"} {r.node_id}
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <button
                className="expand-btn"
                onClick={() => expandNode(selectedNode.id)}
              >
                <ZoomIn size={14} /> Expand Neighbours
              </button>
            </div>
          )}

          {/* Chat panel */}
          <div
            className={`chat-panel ${activePanel !== "chat" ? "hidden-mobile" : ""}`}
          >
            <div className="chat-header">
              <MessageSquare size={16} />
              <span>Natural Language Query</span>
              <div className="chat-controls">
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={streaming}
                    onChange={(e) => setStreaming(e.target.checked)}
                  />
                  <span>Stream</span>
                </label>
                <select
                  className="tool-select"
                  value={chatMode}
                  onChange={(e) => setChatMode(e.target.value)}
                >
                  <option value="answer">Answer</option>
                  <option value="cypher">Cypher</option>
                  <option value="sql">SQL</option>
                  <option value="both">Both</option>
                </select>
                <button
                  className="tool-btn"
                  onClick={async () => {
                    try {
                      await axios.post(
                        `${API}/api/chat/session/clear?session_id=${encodeURIComponent(sessionId)}`,
                      );
                    } catch (e) {
                      console.error(e);
                    }
                  }}
                  title="Clear conversation memory"
                >
                  Clear Memory
                </button>
              </div>
            </div>

            {/* Suggestion chips */}
            <div className="suggestion-chips">
              {(suggestions.length ? suggestions : [
                { query: "Show 50 nodes" },
                { query: "Show relationship type counts" },
                { query: "Trace the full flow of billing document 90504248" },
                { query: "Show broken or incomplete order flows" },
              ]).map((s) => (
                <button
                  key={typeof s === "string" ? s : s.query}
                  className="chip"
                  onClick={() => sendMessage(typeof s === "string" ? s : s.query)}
                >
                  {typeof s === "string" ? s : s.query}
                </button>
              ))}
            </div>

            {/* Messages */}
            <div className="messages">
              {messages.map((m, i) => (
                <div
                  key={i}
                  className={`message ${m.role} ${m.rejected ? "rejected" : ""} ${m.error ? "error" : ""}`}
                >
                  <div className="msg-meta">
                    {m.role === "assistant" ? (
                      <Network size={12} />
                    ) : (
                      <span>You</span>
                    )}
                    {m.resultCount !== undefined && m.resultCount !== null && (
                      <span className="result-badge">
                        {m.resultCount} results
                      </span>
                    )}
                    {m.elapsedMs !== undefined && m.elapsedMs !== null && (
                      <span className="result-badge">{m.elapsedMs} ms</span>
                    )}
                    {m.highlightNodes?.length ? (
                      <button
                        className="mini-btn"
                        onClick={() => applyHighlights(m.highlightNodes)}
                      >
                        Highlight
                      </button>
                    ) : null}
                  </div>
                  <div className="msg-body">
                    <ReactMarkdown>{m.content}</ReactMarkdown>
                  </div>
                </div>
              ))}
              {chatLoading && (
                <div className="message assistant">
                  <Loader size={14} className="spin" /> Querying graph…
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Input */}
            <form
              className="chat-input-form"
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage();
              }}
            >
              <input
                className="chat-input"
                placeholder="Ask about orders, invoices, deliveries…"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={chatLoading}
              />
              <button
                type="submit"
                className="send-btn"
                disabled={chatLoading || !input.trim()}
              >
                <Send size={16} />
              </button>
            </form>
          </div>
        </aside>
      </main>
    </div>
  );
}
