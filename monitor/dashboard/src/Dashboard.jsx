import { useState, useEffect, useRef, useCallback } from "react";

const API = "http://localhost:8000";

// ── Helpers ──────────────────────────────────────────────────────────────────

function cn(...classes) {
  return classes.filter(Boolean).join(" ");
}

function timeAgo(iso) {
  const diff = Date.now() - new Date(iso).getTime();
  if (diff < 60000) return `${Math.floor(diff / 1000)}s ago`;
  if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
  return `${Math.floor(diff / 3600000)}h ago`;
}

// ── Agent node positions (manual layout matching archipelago metaphor) ────────

const NODE_POSITIONS = {
  navigator:         { x: 400, y: 60  },
  architect:         { x: 400, y: 180 },
  component_builder: { x: 200, y: 300 },
  brand_guru:        { x: 600, y: 300 },
  token_mapper:      { x: 100, y: 420 },
  a11y_auditor:      { x: 220, y: 420 },
  red_team:          { x: 340, y: 420 },
  storybook_author:  { x: 460, y: 420 },
  test_writer:       { x: 580, y: 420 },
  librarian:         { x: 400, y: 540 },
};

const STATUS_COLORS = {
  idle:     "#334155",
  active:   "#0ea5e9",
  complete: "#22c55e",
  error:    "#ef4444",
  waiting:  "#f59e0b",
};

const STATUS_GLOW = {
  idle:     "none",
  active:   "0 0 16px #0ea5e9, 0 0 32px #0ea5e944",
  complete: "0 0 12px #22c55e88",
  error:    "0 0 16px #ef4444, 0 0 32px #ef444444",
  waiting:  "0 0 12px #f59e0b88",
};

// ── Sub-components ────────────────────────────────────────────────────────────

function TopBar({ stats, connected }) {
  return (
    <div style={{
      display: "flex", alignItems: "center", gap: 32,
      padding: "10px 24px", borderBottom: "1px solid #1e293b",
      fontFamily: "monospace", fontSize: 12, color: "#64748b",
      background: "#020817",
    }}>
      <span style={{ color: "#e2e8f0", fontWeight: 700, fontSize: 14, letterSpacing: 2 }}>
        ARCHIPELAGO
      </span>
      <span>CREW MONITOR</span>
      <div style={{ marginLeft: "auto", display: "flex", gap: 24 }}>
        <Metric label="TASKS" value={stats.total_tasks ?? "—"} />
        <Metric label="APPROVED" value={stats.approved ?? "—"} color="#22c55e" />
        <Metric label="PENDING" value={stats.pending ?? "—"} color="#f59e0b" />
        <Metric label="AVG CONFIDENCE" value={stats.avg_confidence ? `${stats.avg_confidence}/10` : "—"} />
        <span style={{ color: connected ? "#22c55e" : "#ef4444" }}>
          ● {connected ? "LIVE" : "DISCONNECTED"}
        </span>
      </div>
    </div>
  );
}

function Metric({ label, value, color = "#94a3b8" }) {
  return (
    <span>
      <span style={{ color: "#475569" }}>{label} </span>
      <span style={{ color, fontWeight: 700 }}>{value}</span>
    </span>
  );
}

function AgentNode({ agent, status, lastMessage, onClick, selected }) {
  const pos = NODE_POSITIONS[agent.id] || { x: 0, y: 0 };
  const color = STATUS_COLORS[status] || STATUS_COLORS.idle;
  const glow = STATUS_GLOW[status] || "none";
  const isActive = status === "active";

  return (
    <g
      transform={`translate(${pos.x}, ${pos.y})`}
      style={{ cursor: "pointer" }}
      onClick={() => onClick(agent)}
    >
      {/* Pulse ring for active agents */}
      {isActive && (
        <rect
          x={-58} y={-26} width={116} height={52} rx={6}
          fill="none" stroke="#0ea5e9" strokeWidth={1} opacity={0.4}
          style={{ animation: "pulse 1.5s ease-in-out infinite" }}
        />
      )}

      {/* Node body */}
      <rect
        x={-56} y={-24} width={112} height={48} rx={5}
        fill={selected ? "#0f172a" : "#0a0f1e"}
        stroke={color}
        strokeWidth={selected ? 2 : 1}
        style={{ filter: glow !== "none" ? `drop-shadow(${glow.split(",")[0]})` : "none" }}
      />

      {/* Agent name */}
      <text
        textAnchor="middle" y={-6}
        fill="#e2e8f0" fontSize={10} fontFamily="monospace" fontWeight={700}
        letterSpacing={1}
      >
        {agent.label.toUpperCase()}
      </text>

      {/* Role */}
      <text
        textAnchor="middle" y={10}
        fill={color} fontSize={8} fontFamily="monospace"
      >
        {agent.role}
      </text>

      {/* Status dot */}
      <circle cx={44} cy={-16} r={4} fill={color} />
    </g>
  );
}

function EdgeLine({ from, to, active }) {
  const fromPos = NODE_POSITIONS[from];
  const toPos = NODE_POSITIONS[to];
  if (!fromPos || !toPos) return null;

  return (
    <line
      x1={fromPos.x} y1={fromPos.y + 24}
      x2={toPos.x}   y2={toPos.y - 24}
      stroke={active ? "#0ea5e9" : "#1e293b"}
      strokeWidth={active ? 1.5 : 1}
      strokeDasharray={active ? "none" : "4 4"}
      opacity={active ? 0.8 : 0.4}
    />
  );
}

function EventStream({ events }) {
  const ref = useRef();
  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [events]);

  const typeColor = {
    task_start:    "#0ea5e9",
    task_complete: "#22c55e",
    task_error:    "#ef4444",
    task_flag:     "#f59e0b",
    connected:     "#22c55e",
    ping:          "#1e293b",
  };

  return (
    <div style={{
      width: 280, borderLeft: "1px solid #1e293b",
      display: "flex", flexDirection: "column",
      background: "#020817",
    }}>
      <div style={{
        padding: "10px 16px", borderBottom: "1px solid #1e293b",
        fontFamily: "monospace", fontSize: 11, color: "#475569", letterSpacing: 1,
      }}>
        EVENT STREAM
      </div>
      <div ref={ref} style={{
        flex: 1, overflowY: "auto", padding: "8px 0",
        fontFamily: "monospace", fontSize: 11,
      }}>
        {events.filter(e => e.type !== "ping").map((e, i) => (
          <div key={i} style={{
            padding: "4px 16px", borderBottom: "1px solid #0f172a",
            display: "flex", flexDirection: "column", gap: 2,
          }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: typeColor[e.type] || "#64748b" }}>
                {e.type?.replace(/_/g, " ").toUpperCase()}
              </span>
              <span style={{ color: "#334155" }}>{timeAgo(e.timestamp)}</span>
            </div>
            {e.agent && (
              <span style={{ color: "#64748b" }}>{e.agent}</span>
            )}
            {e.message && (
              <span style={{ color: "#94a3b8", fontSize: 10 }}>
                {e.message.length > 60 ? e.message.slice(0, 60) + "…" : e.message}
              </span>
            )}
          </div>
        ))}
        {events.length === 0 && (
          <div style={{ padding: "16px", color: "#334155", textAlign: "center" }}>
            Waiting for events…
          </div>
        )}
      </div>
    </div>
  );
}

function AgentDetail({ agent, logs, onClose }) {
  if (!agent) return null;

  const outcomeColor = {
    approved: "#22c55e",
    revised:  "#f59e0b",
    rejected: "#ef4444",
  };

  return (
    <div style={{
      position: "absolute", right: 296, top: 48, width: 320,
      background: "#0a0f1e", border: "1px solid #1e293b",
      borderRadius: 8, padding: 16, fontFamily: "monospace",
      zIndex: 10,
    }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
        <span style={{ color: "#e2e8f0", fontWeight: 700, fontSize: 12 }}>
          {agent.label.toUpperCase()}
        </span>
        <button
          onClick={onClose}
          style={{ background: "none", border: "none", color: "#475569", cursor: "pointer", fontSize: 16 }}
        >
          ×
        </button>
      </div>
      <div style={{ color: "#64748b", fontSize: 11, marginBottom: 12 }}>{agent.role}</div>

      <div style={{ color: "#475569", fontSize: 10, marginBottom: 8, letterSpacing: 1 }}>
        RECENT TASKS
      </div>

      {logs.length === 0 && (
        <div style={{ color: "#334155", fontSize: 11 }}>No tasks logged yet.</div>
      )}

      {logs.slice(0, 5).map((log, i) => (
        <div key={i} style={{
          padding: "8px 0", borderBottom: "1px solid #0f172a",
          fontSize: 10,
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
            <span style={{ color: "#94a3b8" }}>{log.task_type}</span>
            <span style={{ color: outcomeColor[log.outcome] || "#475569" }}>
              {log.outcome || "pending"}
            </span>
          </div>
          <div style={{ color: "#475569" }}>
            confidence {log.confidence}/10 · {timeAgo(log.created_at)}
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Main Dashboard ────────────────────────────────────────────────────────────

export default function Dashboard() {
  const [agents, setAgents] = useState([]);
  const [edges, setEdges] = useState([]);
  const [agentStatus, setAgentStatus] = useState({});
  const [events, setEvents] = useState([]);
  const [stats, setStats] = useState({});
  const [connected, setConnected] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [selectedLogs, setSelectedLogs] = useState([]);
  const [activeEdges, setActiveEdges] = useState(new Set());

  // Fetch initial data
  useEffect(() => {
    fetch(`${API}/api/agents`)
      .then(r => r.json())
      .then(d => { setAgents(d.agents); setEdges(d.edges); })
      .catch(() => {});

    fetch(`${API}/api/stats`)
      .then(r => r.json())
      .then(setStats)
      .catch(() => {});
  }, []);

  // SSE connection
  useEffect(() => {
    const es = new EventSource(`${API}/api/stream`);

    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);

    es.onmessage = (e) => {
      const event = JSON.parse(e.data);
      setEvents(prev => [...prev.slice(-200), event]);

      if (event.agent) {
        if (event.type === "task_start") {
          setAgentStatus(prev => ({ ...prev, [event.agent]: "active" }));
          // Activate relevant edges
          setActiveEdges(prev => {
            const next = new Set(prev);
            edges.forEach(edge => {
              if (edge.to === event.agent) next.add(`${edge.from}-${edge.to}`);
            });
            return next;
          });
        } else if (event.type === "task_complete") {
          setAgentStatus(prev => ({ ...prev, [event.agent]: "complete" }));
          setTimeout(() => {
            setAgentStatus(prev => ({ ...prev, [event.agent]: "idle" }));
            setActiveEdges(prev => {
              const next = new Set(prev);
              edges.forEach(edge => {
                if (edge.to === event.agent) next.delete(`${edge.from}-${edge.to}`);
              });
              return next;
            });
          }, 3000);
        } else if (event.type === "task_error") {
          setAgentStatus(prev => ({ ...prev, [event.agent]: "error" }));
        }
      }

      // Refresh stats periodically
      if (event.type === "task_complete") {
        fetch(`${API}/api/stats`).then(r => r.json()).then(setStats).catch(() => {});
      }
    };

    return () => es.close();
  }, [edges]);

  const handleAgentClick = useCallback((agent) => {
    setSelectedAgent(prev => prev?.id === agent.id ? null : agent);
    fetch(`${API}/api/logs/${agent.id}`)
      .then(r => r.json())
      .then(d => setSelectedLogs(d.logs))
      .catch(() => setSelectedLogs([]));
  }, []);

  return (
    <div style={{
      display: "flex", flexDirection: "column", height: "100vh",
      background: "#020817", color: "#e2e8f0",
      fontFamily: "monospace",
    }}>
      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 0.4; transform: scale(1); }
          50% { opacity: 0.8; transform: scale(1.05); }
        }
        ::-webkit-scrollbar { width: 4px; }
        ::-webkit-scrollbar-track { background: #0f172a; }
        ::-webkit-scrollbar-thumb { background: #1e293b; border-radius: 2px; }
      `}</style>

      <TopBar stats={stats} connected={connected} />

      <div style={{ display: "flex", flex: 1, overflow: "hidden", position: "relative" }}>
        {/* Main graph area */}
        <div style={{ flex: 1, position: "relative", overflow: "hidden" }}>
          <svg
            width="100%" height="100%"
            viewBox="0 0 800 620"
            preserveAspectRatio="xMidYMid meet"
          >
            {/* Grid */}
            <defs>
              <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#0f172a" strokeWidth="1"/>
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#grid)" />

            {/* Edges */}
            {edges.map((edge, i) => (
              <EdgeLine
                key={i}
                from={edge.from}
                to={edge.to}
                active={activeEdges.has(`${edge.from}-${edge.to}`)}
              />
            ))}

            {/* Agent nodes */}
            {agents.map(agent => (
              <AgentNode
                key={agent.id}
                agent={agent}
                status={agentStatus[agent.id] || "idle"}
                onClick={handleAgentClick}
                selected={selectedAgent?.id === agent.id}
              />
            ))}
          </svg>

          {/* Agent detail panel */}
          {selectedAgent && (
            <AgentDetail
              agent={selectedAgent}
              logs={selectedLogs}
              onClose={() => setSelectedAgent(null)}
            />
          )}

          {/* Legend */}
          <div style={{
            position: "absolute", bottom: 16, left: 16,
            display: "flex", gap: 16, fontSize: 10, color: "#475569",
          }}>
            {Object.entries(STATUS_COLORS).map(([status, color]) => (
              <span key={status} style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: color, display: "inline-block" }} />
                {status}
              </span>
            ))}
          </div>
        </div>

        {/* Event stream sidebar */}
        <EventStream events={events} />
      </div>
    </div>
  );
}
