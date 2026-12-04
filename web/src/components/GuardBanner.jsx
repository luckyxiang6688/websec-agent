import { WarningIcon } from '../icons';

export default function GuardBanner({ guard }) {
  const isInput = guard.stage === 'input';
  return (
    <div className={`guard-banner ${isInput ? 'danger' : 'warn'}`}>
      <WarningIcon />
      <div>
        <strong>{isInput ? '输入被护栏拦截' : '输出已清理可执行载荷'}</strong>
        <p>{guard.reason}</p>
      </div>
    </div>
  );
}
