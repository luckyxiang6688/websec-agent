import { useState } from 'react';
import { SendIcon, ArrowPathIcon } from '../icons';

const EXAMPLES = [
  { label: '明文 SQLi', text: "1' OR '1'='1--" },
  { label: '双层编码', text: '%2527%2520OR%25201%253D1--' },
  {
    label: 'HTTP 报文',
    text: "GET /search?q=1' OR '1'='1-- HTTP/1.1\nHost: example.com\nUser-Agent: Mozilla/5.0\n\n",
  },
  { label: '正常请求', text: 'GET /products?page=2&sort=date HTTP/1.1\nHost: shop.example.com\n\n' },
];

export default function InputBar({ value, onChange, onSubmit, disabled, runs, onReplay }) {
  const [selected, setSelected] = useState('');

  const pick = (text) => {
    onChange(text);
    setSelected('');
  };

  const selectRun = async (id) => {
    setSelected(id);
    if (!id) return;
    try {
      // 选中历史 run 时，把该次运行的原始输入回填到输入框（列表里的 input 是截断版）
      const meta = await fetch(`/api/runs/${id}`).then((r) => r.json());
      if (typeof meta.input === 'string') onChange(meta.input);
    } catch {
      /* ignore */
    }
  };

  return (
    <section className="input-card">
      <div className="input-head">
        <h2>待研判输入</h2>
        <div className="examples">
          {EXAMPLES.map((ex) => (
            <button key={ex.label} type="button" className="chip" onClick={() => pick(ex.text)} disabled={disabled}>
              {ex.label}
            </button>
          ))}
        </div>
      </div>

      <textarea
        className="payload-input"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={"粘贴可疑 payload、HTTP 报文或日志片段…\n\n示例：%2527%2520OR%25201%253D1--"}
        rows={5}
        disabled={disabled}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            onSubmit();
          }
        }}
      />

      <div className="input-actions">
        <div className="replay-group">
          <select
            className="run-select"
            value={selected}
            onChange={(e) => selectRun(e.target.value)}
            disabled={disabled || !runs.length}
          >
            <option value="">{runs.length ? '选择历史 run 回放…' : '暂无历史 run'}</option>
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.input || '(空输入)'} · {r.termination || '?'} · {r.steps ?? '?'} 步
              </option>
            ))}
          </select>
          <button
            type="button"
            className="ghost-btn"
            disabled={disabled || !selected}
            onClick={() => onReplay(selected)}
          >
            <ArrowPathIcon /> 回放
          </button>
        </div>

        <button type="button" className="primary-btn" onClick={onSubmit} disabled={disabled || !value.trim()}>
          {disabled ? <span className="spinner" /> : <SendIcon />}
          {disabled ? '研判中…' : '开始研判'}
        </button>
      </div>
      <p className="hint-line">⌘/Ctrl + Enter 提交 · 支持裸 payload 与完整 HTTP 报文</p>
    </section>
  );
}
