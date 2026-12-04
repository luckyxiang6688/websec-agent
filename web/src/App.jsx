import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import InputBar from './components/InputBar';
import Timeline from './components/Timeline';
import ReportPanel from './components/ReportPanel';
import GuardBanner from './components/GuardBanner';
import { ShieldIcon } from './icons';

const EVENT_TYPES = [
  'RunStarted',
  'StepStarted',
  'StepFinished',
  'ReasoningMessageContent',
  'ToolCallStart',
  'ToolCallEnd',
  'ToolCallResult',
  'GuardBlock',
  'RunFinished',
  'RunError',
];

function buildSteps(events) {
  const steps = [];
  const guards = [];
  let current = null;
  for (const ev of events) {
    if (ev.type === 'StepStarted') {
      current = {
        no: ev.payload?.step,
        retry: ev.payload?.retry_count || 0,
        thought: '',
        tool: null,
        args: null,
        result: null,
        duration: null,
        parseOk: null,
      };
      steps.push(current);
      continue;
    }
    if (!current) continue;
    if (ev.type === 'ReasoningMessageContent') current.thought = ev.payload?.text || '';
    if (ev.type === 'ToolCallEnd') {
      current.tool = ev.payload?.tool;
      current.args = ev.payload?.args;
    }
    if (ev.type === 'ToolCallResult') current.result = ev.payload;
    if (ev.type === 'StepFinished') {
      current.duration = ev.payload?.duration_ms;
      current.parseOk = ev.payload?.parse_ok;
    }
    if (ev.type === 'GuardBlock') guards.push(ev.payload);
  }
  return { steps, guards };
}

export default function App() {
  const [input, setInput] = useState('');
  const [events, setEvents] = useState([]);
  const [status, setStatus] = useState('idle'); // idle | running | done | error
  const [report, setReport] = useState(null);
  const [termination, setTermination] = useState(null);
  const [runId, setRunId] = useState(null);
  const [runs, setRuns] = useState([]);
  const esRef = useRef(null);

  const loadRuns = useCallback(async () => {
    try {
      const list = await fetch('/api/runs').then((r) => r.json());
      setRuns(Array.isArray(list) ? list : []);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  useEffect(() => () => esRef.current?.close(), []);

  const handleEvent = useCallback(
    (ev) => {
      setEvents((prev) => [...prev, ev]);
      if (ev.type === 'RunFinished') {
        setReport(ev.payload?.report || null);
        setTermination(ev.payload?.termination || null);
        setStatus('done');
        esRef.current?.close();
        loadRuns();
      }
      if (ev.type === 'RunError') {
        setStatus('error');
        esRef.current?.close();
        loadRuns();
      }
    },
    [loadRuns]
  );

  const connect = useCallback(
    (url) => {
      esRef.current?.close();
      const es = new EventSource(url);
      for (const type of EVENT_TYPES) {
        es.addEventListener(type, (e) => {
          try {
            handleEvent(JSON.parse(e.data));
          } catch {
            /* ignore malformed */
          }
        });
      }
      es.onerror = () => {
        setStatus((s) => (s === 'running' ? 'error' : s));
      };
      esRef.current = es;
    },
    [handleEvent]
  );

  const start = useCallback(async () => {
    const text = input.trim();
    if (!text || status === 'running') return;
    try {
      const res = await fetch('/api/runs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ input: text }),
      });
      if (!res.ok) {
        setStatus('error');
        return;
      }
      const data = await res.json();
      setRunId(data.run_id);
      setEvents([]);
      setReport(null);
      setTermination(null);
      setStatus('running');
      connect(`/api/runs/${data.run_id}/events`);
    } catch {
      setStatus('error');
    }
  }, [input, status, connect]);

  const replay = useCallback(
    async (id) => {
      if (!id || status === 'running') return;
      try {
        const meta = await fetch(`/api/runs/${id}`).then((r) => r.json());
        if (meta.input) setInput(meta.input);
        setRunId(id);
        setEvents([]);
        setReport(null);
        setTermination(null);
        setStatus('running');
        connect(`/api/runs/${id}/replay?speed=1.2`);
      } catch {
        setStatus('error');
      }
    },
    [status, connect]
  );

  const { steps, guards } = useMemo(() => buildSteps(events), [events]);
  const inputGuard = guards.find((g) => g.stage === 'input');

  const statusLabel = {
    idle: '待命',
    running: '分析中',
    done: '已完成',
    error: '异常',
  }[status];

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="mark">
            <ShieldIcon size={18} />
          </span>
          <div className="brand-text">
            <h1>WEB SEC</h1>
            <p>告警研判控制台</p>
          </div>
        </div>
        <div className="topbar-right">
          <span className={`status-pill ${status}`}>
            <i />
            {statusLabel}
          </span>
          <span className="model-tag">DeepSeek V4.1 Flash · prompt v1</span>
        </div>
      </header>

      <main className="console">
        <section className="main-col">
          <InputBar
            value={input}
            onChange={setInput}
            onSubmit={start}
            disabled={status === 'running'}
            runs={runs}
            onReplay={replay}
          />
          {inputGuard && <GuardBanner guard={inputGuard} />}
          <Timeline steps={steps} running={status === 'running'} />
        </section>

        <aside className="side-col">
          <ReportPanel report={report} running={status === 'running'} termination={termination} />
        </aside>
      </main>

      <footer className="footer">
        <span>防御性分析 · 不执行扫描/发包</span>
        {runId && <span className="run-id">run_id: {runId}</span>}
      </footer>
    </div>
  );
}
