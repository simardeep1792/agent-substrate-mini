import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, Database, Moon, Play, Server, Zap } from 'lucide-react';
import './styles.css';

const api = async (path, options = {}) => {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
};

function StatCard({ icon: Icon, label, value, accent }) {
  return <div className="stat-card" style={{ '--accent': accent }}>
    <div className="stat-icon"><Icon size={20} /></div>
    <div>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  </div>;
}

function App() {
  const [metrics, setMetrics] = useState({});
  const [sessions, setSessions] = useState([]);
  const [workers, setWorkers] = useState([]);
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState('Remember my project is Aurora');
  const [reply, setReply] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const refresh = async () => {
    const [nextMetrics, nextSessions, nextWorkers] = await Promise.all([
      api('/metrics'),
      api('/sessions'),
      api('/workers'),
    ]);
    setMetrics(nextMetrics);
    setSessions(nextSessions);
    setWorkers(nextWorkers);
    if (!selected && nextSessions.length) setSelected(nextSessions[0].session_id);
  };

  useEffect(() => {
    refresh().catch((err) => setError(err.message));
    const timer = setInterval(() => refresh().catch(() => {}), 3000);
    return () => clearInterval(timer);
  }, []);

  const run = async (fn) => {
    setBusy(true);
    setError('');
    try {
      await fn();
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const selectedSession = sessions.find((item) => item.session_id === selected);

  return <main>
    <section className="hero">
      <div>
        <p className="eyebrow">GKE-first technical POC</p>
        <h1>Agent Substrate Mini</h1>
        <p className="subtitle">A warm worker pool hosts many logical agent sessions, snapshots idle state, and wakes sessions without creating one Kubernetes Pod per agent.</p>
      </div>
      <div className="hero-actions">
        <button disabled={busy} onClick={() => run(() => api('/sessions', { method: 'POST', body: JSON.stringify({ count: 1 }) }))}>Create Agent</button>
        <button disabled={busy} onClick={() => run(() => api('/benchmarks/start', { method: 'POST', body: JSON.stringify({ count: 1000 }) }))}>Create 1,000</button>
        <button disabled={busy} onClick={() => run(() => api('/maintenance/hibernate-idle', { method: 'POST' }))}>Hibernate Idle</button>
      </div>
    </section>

    {error && <div className="error">{error}</div>}

    <section className="stats-grid">
      <StatCard icon={Database} label="Total Sessions" value={metrics.total_sessions ?? 0} accent="#7c3aed" />
      <StatCard icon={Activity} label="Active" value={metrics.active_sessions ?? 0} accent="#16a34a" />
      <StatCard icon={Moon} label="Hibernated" value={metrics.hibernated_sessions ?? 0} accent="#2563eb" />
      <StatCard icon={Server} label="Workers" value={metrics.workers ?? 0} accent="#f97316" />
      <StatCard icon={Zap} label="Avg Wake ms" value={metrics.average_wake_latency_ms ?? 0} accent="#dc2626" />
      <StatCard icon={Play} label="Oversubscription" value={`${metrics.oversubscription_ratio ?? 0}x`} accent="#0891b2" />
    </section>

    <section className="layout">
      <div className="panel">
        <h2>Worker Pool</h2>
        <div className="workers">
          {workers.map((worker) => <div className="worker" key={worker.worker_id}>
            <div className="worker-top"><strong>{worker.worker_id}</strong><span>{worker.unreachable ? 'down' : 'ready'}</span></div>
            <div className="bar"><div style={{ width: `${Math.min(100, ((worker.loaded_sessions || 0) / Math.max(worker.max_sessions || 1, 1)) * 100)}%` }} /></div>
            <p>{worker.loaded_sessions || 0} / {worker.max_sessions || 0} logical sessions loaded</p>
          </div>)}
        </div>
      </div>

      <div className="panel chat">
        <h2>Selected Agent</h2>
        {selectedSession ? <>
          <div className="session-summary">
            <span>{selectedSession.session_id}</span>
            <b className={selectedSession.status}>{selectedSession.status}</b>
          </div>
          <p className="muted">Worker: {selectedSession.assigned_worker || 'none'} | Wake count: {selectedSession.wake_count} | Last wake: {selectedSession.last_wake_latency_ms}ms</p>
          <div className="messages">
            {(selectedSession.history || []).slice(-8).map((item, index) => <div className={`msg ${item.role}`} key={index}>{item.content}</div>)}
            {reply && <div className="msg agent latest">{reply}</div>}
          </div>
          <textarea value={message} onChange={(event) => setMessage(event.target.value)} />
          <div className="chat-actions">
            <button disabled={busy} onClick={() => run(async () => {
              const data = await api(`/sessions/${selected}/message`, { method: 'POST', body: JSON.stringify({ message }) });
              setReply(data.reply);
            })}>Send / Wake</button>
            <button disabled={busy} onClick={() => run(() => api(`/sessions/${selected}/hibernate`, { method: 'POST' }))}>Hibernate</button>
            <button disabled={busy} onClick={() => setMessage('What is my project?')}>Ask Memory</button>
          </div>
        </> : <p>Create a session to start.</p>}
      </div>
    </section>

    <section className="panel">
      <h2>Session Explorer</h2>
      <div className="table">
        <div className="row header"><span>Session</span><span>Status</span><span>Worker</span><span>Wake ms</span><span>Messages</span></div>
        {sessions.slice(0, 200).map((item) => <button className="row" key={item.session_id} onClick={() => setSelected(item.session_id)}>
          <span>{item.session_id}</span><span>{item.status}</span><span>{item.assigned_worker || 'none'}</span><span>{item.last_wake_latency_ms}</span><span>{item.message_count}</span>
        </button>)}
      </div>
    </section>
  </main>;
}

createRoot(document.getElementById('root')).render(<App />);
