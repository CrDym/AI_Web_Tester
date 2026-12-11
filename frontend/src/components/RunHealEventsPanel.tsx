import { CheckCircle2, Eye, ShieldCheck } from 'lucide-react';
import type { HealEvent, RunDetail } from '../types';
import { formatTokenUsage } from '../utils/formatters';
import { getHealApprovalCandidate } from '../utils/healApproval';

interface RunHealEventsPanelProps {
  run: RunDetail;
  selectedRunId: string | null;
  approvedHeals: Record<string, boolean>;
  approvingHeals: Record<string, boolean>;
  onOpenCompare: (event: HealEvent) => void;
  onOpenScreenshot: (file: string) => void;
  onApproveHeal: (oldSelector: string, newSelector: string, intent: string, matchCount?: number | null) => void;
}

export default function RunHealEventsPanel({
  run,
  selectedRunId,
  approvedHeals,
  approvingHeals,
  onOpenCompare,
  onOpenScreenshot,
  onApproveHeal,
}: RunHealEventsPanelProps) {
  const events = run.heal_events || [];

  return (
    <div className="pt-2 border-t border-zinc-200">
      <div className="text-xs font-semibold text-zinc-500 mb-3 flex items-center gap-2">
        <ShieldCheck className="w-3.5 h-3.5 text-[#13966f]" />
        SOLO 自愈审计（{events.length}）
      </div>
      {events.length === 0 ? (
        <div className="rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs text-zinc-500">
          本次运行未触发自愈，所有步骤按原定位完成。
        </div>
      ) : (
        <div className="space-y-2 max-h-48 overflow-auto pr-1">
          {events.map((event, idx) => (
            <div key={idx} className="rounded-xl border border-zinc-200 bg-white p-2">
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${event.success ? 'bg-emerald-500' : 'bg-rose-500'}`} />
                <div className="text-xs font-semibold text-zinc-900 truncate flex-1">
                  {event.success ? 'SOLO 已找到更稳定的定位方式' : 'SOLO 自愈未完成'}
                </div>
                <div className="text-[10px] text-zinc-500 font-mono shrink-0">{event.source || ''}</div>
              </div>
              <div className="mt-1 text-[11px] text-zinc-600 break-words">{event.intent || '未记录测试意图'}</div>
              <div className="mt-1 text-[10px] text-zinc-500 font-mono">
                {formatTokenUsage(event.token_usage)}
              </div>
              {event.original_selector ? (
                <div className="mt-2 rounded-lg border border-zinc-200 bg-zinc-50 px-2 py-1.5">
                  <div className="text-[10px] font-semibold text-zinc-500">原 selector</div>
                  <div className="mt-0.5 text-[11px] text-zinc-500 font-mono break-all">{event.original_selector}</div>
                </div>
              ) : null}
              {event.new_selector || event.new_id ? (
                <div className="mt-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] font-semibold text-emerald-700">
                    <CheckCircle2 className="w-3 h-3" />
                    新 selector
                  </div>
                  <div className="mt-0.5 text-[11px] text-emerald-800 font-mono break-all">
                    {event.new_selector ? event.new_selector : `id:${event.new_id}`}
                  </div>
                </div>
              ) : null}
              {event.reason ? (
                <div className="mt-1 text-[11px] text-zinc-600 break-words">
                  {event.reason}
                </div>
              ) : null}
              <div className="mt-2 flex items-center gap-2 flex-wrap">
                {event.before_file && event.after_file && selectedRunId ? (
                  <button
                    onClick={() => onOpenCompare(event)}
                    className="text-[10px] px-2 py-1 rounded-xl border border-zinc-200 bg-zinc-50 hover:bg-zinc-100 text-zinc-700 font-medium flex items-center gap-1 transition-colors"
                  >
                    <Eye className="w-3 h-3" /> 对比视图
                  </button>
                ) : null}
                {event.before_file && selectedRunId && !event.after_file ? (
                  <button
                    onClick={() => onOpenScreenshot(event.before_file as string)}
                    className="text-[10px] px-2 py-1 rounded-xl border border-zinc-200 hover:bg-zinc-100 text-zinc-700"
                  >
                    自愈前截图
                  </button>
                ) : null}
                {event.after_file && selectedRunId && !event.before_file ? (
                  <button
                    onClick={() => onOpenScreenshot(event.after_file as string)}
                    className="text-[10px] px-2 py-1 rounded-xl border border-zinc-200 hover:bg-zinc-100 text-zinc-700"
                  >
                    自愈后截图
                  </button>
                ) : null}
                {event.success && (event.new_selector || event.new_id) ? (
                  <ApproveHealButton
                    run={run}
                    event={event}
                    approvedHeals={approvedHeals}
                    approvingHeals={approvingHeals}
                    onApproveHeal={onApproveHeal}
                  />
                ) : null}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

interface ApproveHealButtonProps {
  run: RunDetail;
  event: HealEvent;
  approvedHeals: Record<string, boolean>;
  approvingHeals: Record<string, boolean>;
  onApproveHeal: (oldSelector: string, newSelector: string, intent: string, matchCount?: number | null) => void;
}

function ApproveHealButton({
  run,
  event,
  approvedHeals,
  approvingHeals,
  onApproveHeal,
}: ApproveHealButtonProps) {
  const candidate = getHealApprovalCandidate(run, event);
  if (!candidate) return null;
  const approved = !!approvedHeals[candidate.key];
  const approving = !!approvingHeals[candidate.key];
  const matchCount = event.match_count ?? null;
  const notUnique = matchCount !== null && matchCount !== 1;

  return (
    <button
      onClick={() => onApproveHeal(candidate.oldSelector, candidate.newSelector, candidate.intent, matchCount)}
      disabled={approved || approving || notUnique}
      title={
        notUnique
          ? `该 selector 自愈时匹配到 ${matchCount} 个元素，写回会引入歧义；请重新录制或手工修正`
          : undefined
      }
      className={`text-[10px] px-2 py-1 rounded-xl border ml-auto transition-colors ${
        approved
          ? 'border-emerald-200 text-emerald-700 bg-emerald-50 cursor-default'
          : 'border-emerald-200 text-emerald-700 hover:bg-emerald-50'
      } ${approving ? 'opacity-70' : ''} disabled:opacity-60`}
    >
      {notUnique ? `不可写回（匹配 ${matchCount} 个）` : approved ? '已批准' : approving ? '审批中...' : '批准写回'}
    </button>
  );
}
