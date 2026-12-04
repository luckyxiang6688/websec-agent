import { DocumentIcon, WarningIcon } from '../icons';

const VERDICT = {
  malicious: { label: '恶意', cls: 'danger' },
  benign: { label: '正常', cls: 'ok' },
  suspicious: { label: '可疑', cls: 'warn' },
};

const TERMINATION_TEXT = {
  guard: '输入被护栏拦截，未启动分析。',
  max_steps: '达到最大步数，分析中断，无可信结论。',
  parse_fail: '模型连续输出格式错误，分析中断。',
  loop: '检测到重复调用，分析中断。',
  error: '运行发生异常，未产出报告。',
};

function Section({ title, children }) {
  if (!children) return null;
  return (
    <section className="report-section">
      <h4>{title}</h4>
      <p>{children}</p>
    </section>
  );
}

export default function ReportPanel({ report, running, termination }) {
  if (running && !report) {
    return (
      <div className="report-panel waiting">
        <div className="report-head">
          <DocumentIcon />
          <h3>研判报告</h3>
        </div>
        <div className="skeleton">
          <span />
          <span />
          <span />
        </div>
        <p className="waiting-text">Agent 正在分析，结论将在 RunFinished 后生成。</p>
      </div>
    );
  }

  if (!report) {
    const text = TERMINATION_TEXT[termination] || '尚未产生报告。';
    return (
      <div className="report-panel empty">
        <div className="report-head">
          <WarningIcon />
          <h3>无报告</h3>
        </div>
        <p>{termination ? text : '提交输入后，这里会显示结构化研判结论。'}</p>
      </div>
    );
  }

  const verdict = VERDICT[report.verdict] || { label: report.verdict, cls: 'warn' };

  return (
    <div className="report-panel">
      <div className="report-head">
        <DocumentIcon />
        <h3>研判报告</h3>
        <span className={`verdict ${verdict.cls}`}>{verdict.label}</span>
      </div>

      <dl className="report-meta">
        <div>
          <dt>攻击类型</dt>
          <dd>{report.attack_type || '—'}</dd>
        </div>
        <div>
          <dt>置信度</dt>
          <dd className={`conf ${report.confidence}`}>{report.confidence || '—'}</dd>
        </div>
      </dl>

      {Array.isArray(report.evidence) && report.evidence.length > 0 && (
        <section className="report-section">
          <h4>证据</h4>
          <ul className="evidence-list">
            {report.evidence.map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        </section>
      )}

      <Section title="原理">{report.principle}</Section>
      <Section title="危害">{report.impact}</Section>
      <Section title="修复建议">{report.remediation}</Section>
    </div>
  );
}
