import { useEffect, useState, type ReactNode } from 'react';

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
  input_data?: { trace_id?: string; span_id?: string; parent_span_id?: string | null; span_name?: string };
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
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [connectedKey, setConnectedKey] = useState('');
  const [liveMessage, setLiveMessage] = useState('Waiting for connection');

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
      setOffset(nextTraces.length);
      setHasMore(nextTraces.length === 30);
      setConnectedKey(key.trim());
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') return;
      setError(cause instanceof Error ? cause.message : 'Unable to load dashboard.');
    } finally {
      if (!signal?.aborted) setBusy(false);
    }
  }


  useEffect(() => {
    if (!connectedKey) return;
    const controller = new AbortController();
    let active = true;
    async function listen() {
      try {
        const response = await fetch(API.replace('/api/v1', '') + '/api/v1/events', {
          headers: { 'X-API-Key': connectedKey }, signal: controller.signal,
        });
        if (!response.ok || !response.body) throw new Error('Live event connection unavailable');
        setLiveMessage('Live monitoring connected');
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        while (active) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split('\\n\\n');
          buffer = frames.pop() || '';
          for (const frame of frames) {
            const line = frame.split('\\n').find(item => item.startsWith('data: '));
            if (!line) continue;
            try {
              const event = JSON.parse(line.slice(6)) as { type?: string; trace_id?: string; status?: string };
              setLiveMessage(event.type === 'trace.failed' || event.type === 'trace.alert'
                ? 'Failure detected: ' + (event.trace_id || 'agent trace')
                : 'New telemetry received');
              void refresh(controller.signal);
            } catch { /* Ignore malformed event frames; keep the stream alive. */ }
          }
        }
      } catch (cause) {
        if (active && !(cause instanceof DOMException && cause.name === 'AbortError'))
          setLiveMessage('Live monitoring disconnected; use Refresh to update.');
      }
    }
    void listen();
    return () => { active = false; controller.abort(); };
  }, [connectedKey]);

  async function loadMore() {
    if (!key.trim() || busy || !hasMore) return;
    setBusy(true);
    setError('');
    try {
      const response = await fetch(API + '/traces?limit=30&offset=' + offset, {
        headers: { 'X-API-Key': key.trim() },
      });
      if (!response.ok) {
        throw new Error(response.status === 401
          ? 'API key rejected. Check your backend API_KEY.'
          : 'Unable to load more traces (HTTP ' + response.status + ').');
      }
      const nextPage = await response.json() as Trace[];
      setTraces(current => [...current, ...nextPage]);
      setOffset(current => current + nextPage.length);
      setHasMore(nextPage.length === 30);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load more traces.');
    } finally {
      setBusy(false);
    }
  }

  const traceGroups = traces.reduce<Record<string, Trace[]>>((groups, trace) => {
    const rootId = trace.input_data?.trace_id || trace.trace_id.split(':')[0];
    (groups[rootId] ||= []).push(trace);
    return groups;
  }, {});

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
      <p className="live-status" aria-live="polite">● {liveMessage}</p>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="metrics">
        {cards.map(([label, value, note]) => (
          <article key={label}><small>{label}</small><strong>{value}</strong><span>{note}</span></article>
        ))}
      </section>
      <section className="panel">
        <h2>Distributed trace explorer</h2>
        <p>Parent-child span relationships captured from OTLP exports. Expand a trace to inspect its spans.</p>
        {Object.entries(traceGroups).map(([rootId, spans]) => {
          const spanById = new Map(spans.map(span => [span.input_data?.span_id || span.trace_id.split(':')[1], span]));
          const children = new Map<string, Trace[]>();
          const roots: Trace[] = [];
          spans.forEach(span => {
            const parent = span.input_data?.parent_span_id;
            if (parent && spanById.has(parent)) children.set(parent, [...(children.get(parent) || []), span]);
            else roots.push(span);
          });
          const rendered = new Set<string>();
          const renderSpan = (span: Trace, depth = 0): ReactNode => {
            if (rendered.has(span.id)) return null;
            rendered.add(span.id);
            const id = span.input_data?.span_id || span.trace_id.split(':')[1];
            return <div className="span-node" key={span.id} style={{ marginLeft: `${depth * 18}px` }}>
              <div className="span-line"><strong>{span.input_data?.span_name || span.agent_name}</strong><span>{span.status}</span><small>{span.duration_ms.toFixed(1)} ms · {span.tokens_in + span.tokens_out} tokens</small></div>
              {(children.get(id) || []).map(child => renderSpan(child, depth + 1))}
            </div>;
          };
          const tree = [...roots, ...spans.filter(span => !roots.includes(span))].map(span => renderSpan(span));
          return <details className="trace-group" key={rootId}><summary>{rootId} · {spans.length} span(s) · {spans.some(span => span.status === 'failed') ? 'failure detected' : 'recorded'}</summary>{tree}</details>;
        })}
        {!Object.keys(traceGroups).length && <p className="empty">No distributed spans received yet. Send an OTLP/HTTP JSON trace export.</p>}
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
        {hasMore && <button onClick={() => void loadMore()} disabled={busy}>Load more traces</button>}
      </section>
      <footer>AGENTOPS · Built for reliable AI · <a href={`${API.replace('/api/v1', '')}/docs`}>API docs</a></footer>
    </main>
  );
}
