import { useEffect, useState } from 'react';
import { ChevronIcon, CheckIcon, WarningIcon, ClockIcon } from '../icons';

function ResultBody({ result }) {
  if (!result) return null;
  if (!result.ok) {
    return (
      <div className="result error">
        <span className="result-label">工具错误</span>
        <code>{result.error?.code}</code>
        <p>{result.error?.message}</p>
        {result.hint && <p className="hint">{result.hint}</p>}
      </div>
    );
  }
  const data = result.data || {};
  if (Array.isArray(data.matches)) {
    return (
      <div className="result">
        <div className="result-line">
          <span className="result-label">命中</span>
          <span className={data.hit_count ? 'badge danger' : 'badge ok'}>{data.hit_count} 条</span>
        </div>
        {data.matches.length > 0 && (
          <div className="chips">
            {data.matches.map((m, i) => (
              <span key={i} className="chip static">
                {m.category} · {m.rule}
              </span>
            ))}
          </div>
        )}
      </div>
    );
  }
  if (typeof data.decoded === 'string') {
    return (
      <div className="result">
        <div className="result-line">
          <span className="result-label">解码 · {data.encoding}</span>
          {data.layer_detected && <span className="badge warn">仍有编码痕迹</span>}
        </div>
        <pre className="mono-block">{data.decoded}</pre>
      </div>
    );
  }
  return (
    <div className="result">
      <pre className="mono-block">{JSON.stringify(data, null, 2).slice(0, 1200)}</pre>
    </div>
  );
}

function StepCard({ step, isLast, running, defaultOpen }) {
  const [open, setOpen] = useState(defaultOpen);

  useEffect(() => {
    if (!isLast && running) setOpen(false);
    if (isLast) setOpen(true);
  }, [isLast, running]);

  const kind = step.tool || (step.parseOk === false ? '格式重试' : '研判结论');
  const ok = step.result ? step.result.ok : true;

  return (
    <article className={`step-card ${isLast && running ? 'current' : ''}`}>
      <header className="step-head" onClick={() => setOpen((v) => !v)}>
        <span className={`step-dot ${step.result ? (ok ? 'ok' : 'err') : ''}`} />
        <span className="step-no">{String(step.no).padStart(2, '0')}</span>
        <span className="step-kind">{kind}</span>
        {step.result?.ok === false && <WarningIcon />}
        {step.result?.ok && <CheckIcon />}
        {typeof step.duration === 'number' && (
          <span className="step-time">
            <ClockIcon /> {step.duration}ms
          </span>
        )}
        <span className="step-chevron">
          <ChevronIcon open={open} />
        </span>
      </header>

      {open && (
        <div className="step-body">
          {step.thought && (
            <div className="thought">
              <span className="section-label">思考</span>
              <p>{step.thought}</p>
            </div>
          )}
          {step.tool && (
            <div className="tool-call">
              <span className="section-label">调用</span>
              <div className="tool-line">
                <code className="tool-name">{step.tool}</code>
                <code className="tool-args">{JSON.stringify(step.args || {})}</code>
              </div>
            </div>
          )}
          {step.result && <ResultBody result={step.result} />}
          {step.result?.hint && step.result.ok && <p className="hint">{step.result.hint}</p>}
        </div>
      )}
    </article>
  );
}

export default function Timeline({ steps, running }) {
  if (!steps.length) {
    return (
      <div className="timeline-empty">
        <p>执行时间线</p>
        <span>提交输入后，思考、工具调用与结果会逐步出现在这里。</span>
      </div>
    );
  }
  return (
    <div className="timeline">
      {steps.map((s, i) => (
        <StepCard
          key={s.no}
          step={s}
          isLast={i === steps.length - 1}
          running={running}
          defaultOpen={i === steps.length - 1}
        />
      ))}
    </div>
  );
}
