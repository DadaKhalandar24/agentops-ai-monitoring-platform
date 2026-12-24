import { useEffect, useState } from 'react';

type Metrics = {
  total_traces: number;
  failed_traces: number;
  success_rate: number;
  avg_latency_ms: number;
  total_cost_usd: number;
  total_tokens: number;
  agents: Record<string, number>;
};
type Trace = {
  id: string;
  trace_id: string;
  agent_name: string;
  status: string;
  duration_ms: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
};

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
const empty: Metrics = {
  total_traces: 0,
  failed_traces: 0,
  success_rate: 0,
  avg_latency_ms: 0,
  total_cost_usd: 0,
  total_tokens: 0,
  agents: {},
};

export default function App() {
  const [metrics, setMetrics] = useState<Metrics>(empty);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [key, setKey] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function refresh(signal?: AbortSignal) {
    if (!key.trim()) {
      setError('Enter your API key to connect to the AgentOps API.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const headers = { 'X-API-Key': key.trim() };
      const [metricsResponse, tracesResponse] = await Promise.all([
        fetch(`${API}/metrics`, { headers, signal }),
        fetch(`${API}/traces?limit=30`, { headers, signal }),
      ]);
      if (!metricsResponse.ok || !tracesResponse.ok) {
        const status = !metricsResponse.ok ? metricsResponse.status : tracesResponse.status;
        throw new Error(status === 401 ? 'API key rejected. Check your backend API_KEY.' :
          status === 429 ? 'Rate limit reached. Wait a moment and retry.' :
          `API request failed (HTTP ${status}). Check backend availability.`);
      }
      const [nextMetrics, nextTraces] = await Promise.all([
        metricsResponse.json() as Promise<Metrics>,
        tracesResponse.json() as Promise<Trace[]>,
      ]);
      setMetrics(nextMetrics);
      setTraces(nextTraces);
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') return;
      setError(cause instanceof Error ? cause.message : 'Unable to load dashboard.');
    } finally {
      if (!signal?.aborted) setBusy(false);
    }
  }

  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, []);

  const cards = [
    ['Total runs', metrics.total_traces.toLocaleString(), `${Object.keys(metrics.agents).length} agents observed`],
    ['Success rate', `${(metrics.success_rate * 100).toFixed(1)}%`, `${metrics.failed_traces} failed runs`],
    ['Avg. latency', `${metrics.avg_latency_ms.toFixed(0)} ms`, 'Across recorded runs'],
    ['Total spend', `$${metrics.total_cost_usd.toFixed(4)}`, `${metrics.total_tokens.toLocaleString()} tokens`],
  ];

  return (
    <main className="shell">
      <header>
        <b>◈ agentops</b>
        <span>AI OBSERVABILITY PLATFORM</span>
        <button onClick={() => void refresh()} disabled={busy || !key.trim()}>↻ Refresh</button>
      </header>
      <section className="hero">
        <small>AGENT INTELLIGENCE, UNDER CONTROL</small>
        <h1>See what your agents<br /><em>actually do.</em></h1>
        <p>Trace every execution. Understand every failure. Improve every run.</p>
      </section>
      <section className="toolbar">
        <div><h2>System overview</h2><p>Live telemetry from connected agents</p></div>
        <div>
          <input aria-label="API key" type="password" autoComplete="off" value={key}
            onChange={event => setKey(event.target.value)} placeholder="Enter API key" />
          <button onClick={() => void refresh()} disabled={busy || !key.trim()}>Connect</button>
        </div>
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="metrics">
        {cards.map(([label, value, note]) => (
          <article key={label}><small>{label}</small><strong>{value}</strong><span>{note}</span></article>
        ))}
      </section>
      <section className="panel">
        <h2>Recent executions</h2>
        <table>
          <thead><tr><th>AGENT</th><th>TRACE ID</th><th>STATUS</th><th>LATENCY</th><th>TOKENS</th><th>COST</th></tr></thead>
          <tbody>{traces.map(trace => (
            <tr key={trace.id}>
              <td>{trace.agent_name}</td><td>{trace.trace_id}</td><td>{trace.status}</td>
              <td>{trace.duration_ms.toFixed(0)} ms</td>
              <td>{trace.tokens_in + trace.tokens_out}</td><td>${trace.cost_usd.toFixed(4)}</td>
            </tr>
          ))}</tbody>
        </table>
        {!traces.length && <p className="empty">No traces yet. Connect with an API key and send your first agent run.</p>}
      </section>
      <footer>AGENTOPS · Built for reliable AI · <a href={`${API.replace('/api/v1', '')}/docs`}>API docs</a></footer>
    </main>
  );
}
