import { useCallback, useState } from 'react';
import { ChevronDown, Copy, GripVertical, Trash2 } from 'lucide-react';
import type { CaseDoc, CaseStep, StepType } from '../types';
import {
  getStepDefaultExpanded,
  getStepSummaryText,
  getStepTypeLabel,
} from '../utils/caseStepSummary';

interface CaseStepEditorProps {
  caseDoc: CaseDoc;
  onCaseDocChange: (caseDoc: CaseDoc) => void;
  onUpdateStep: (idx: number, patch: Partial<CaseStep>) => void;
  onRemoveStep: (idx: number) => void;
  onDuplicateStep: (idx: number) => void;
  onMoveStep: (idx: number, dir: 'up' | 'down') => void;
}

export default function CaseStepEditor({
  caseDoc,
  onCaseDocChange,
  onUpdateStep,
  onRemoveStep,
  onDuplicateStep,
  onMoveStep,
}: CaseStepEditorProps) {
  const [expandedOverrides, setExpandedOverrides] = useState<Record<number, boolean>>({});
  const [focusedIndex, setFocusedIndex] = useState<number | null>(null);

  const isExpanded = useCallback(
    (idx: number, step: CaseStep): boolean => {
      if (focusedIndex === idx) return true;
      return expandedOverrides[idx] ?? getStepDefaultExpanded(step);
    },
    [expandedOverrides, focusedIndex],
  );

  const handleToggleExpanded = (idx: number) => {
    const step = caseDoc.steps[idx];
    if (!step) return;
    setExpandedOverrides((prev) => ({
      ...prev,
      [idx]: !isExpanded(idx, step),
    }));
  };

  const handleMoveStep = (idx: number, dir: 'up' | 'down') => {
    setExpandedOverrides((prev) => {
      const swapIdx = dir === 'up' ? idx - 1 : idx + 1;
      if (swapIdx < 0 || swapIdx >= caseDoc.steps.length) return prev;
      const next = { ...prev };
      const a = next[idx];
      const b = next[swapIdx];
      if (a !== undefined) next[swapIdx] = a;
      else delete next[swapIdx];
      if (b !== undefined) next[idx] = b;
      else delete next[idx];
      return next;
    });
    onMoveStep(idx, dir);
  };

  const handleRemoveStep = (idx: number) => {
    setExpandedOverrides((prev) => {
      const next: Record<number, boolean> = {};
      for (const [k, v] of Object.entries(prev)) {
        const i = Number(k);
        if (i < idx) next[i] = v;
        else if (i > idx) next[i - 1] = v;
      }
      return next;
    });
    onRemoveStep(idx);
  };

  const handleDuplicateStep = (idx: number) => {
    setExpandedOverrides((prev) => {
      const next: Record<number, boolean> = {};
      for (const [k, v] of Object.entries(prev)) {
        const i = Number(k);
        if (i <= idx) next[i] = v;
        else next[i + 1] = v;
      }
      return next;
    });
    onDuplicateStep(idx);
  };

  const handleFieldFocus = (idx: number) => setFocusedIndex(idx);
  const handleFieldBlur = (idx: number, e: React.FocusEvent<HTMLDivElement>) => {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
      setFocusedIndex((prev) => (prev === idx ? null : prev));
    }
  };

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-6 gap-2 items-center">
        <div className="col-span-1 text-xs text-zinc-500">起始URL</div>
        <input
          value={caseDoc.start_url || ''}
          onChange={(e) => onCaseDocChange({ ...caseDoc, start_url: e.target.value })}
          placeholder="可选：运行前先 page.goto(...)"
          className="col-span-5 bg-white border border-zinc-200 rounded-xl px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none focus:border-[#13966f]/50 focus:ring-2 focus:ring-[#13966f]/15"
        />
      </div>
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold text-zinc-500 uppercase tracking-wide">意图步骤</div>
        <div className="text-[11px] text-zinc-500">优先写清测试意图，selector 可留空交给 SOLO 定位。</div>
      </div>
      <div className="space-y-2">
        {caseDoc.steps.map((s, idx) => {
          const expanded = isExpanded(idx, s);
          const summaryText = getStepSummaryText(s);
          return (
            <div
              key={idx}
              className={`rounded-2xl border border-zinc-200 bg-white p-4 space-y-3 shadow-sm hover:bg-zinc-50 transition-colors ${s.disabled ? 'opacity-50 grayscale' : ''}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <GripVertical className="w-4 h-4 text-zinc-300 shrink-0" />
                  <div className="text-xs text-zinc-400 font-mono">STEP {idx + 1}</div>
                  <div className="px-2 py-1 rounded-lg border border-[#13966f]/20 bg-[#13966f]/10 text-[10px] font-semibold text-[#087653]">
                    {s.type || 'click'}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button onClick={() => handleMoveStep(idx, 'up')} disabled={idx === 0} className="text-xs text-zinc-500 hover:text-[#087653] disabled:opacity-30">↑</button>
                  <button onClick={() => handleMoveStep(idx, 'down')} disabled={idx === caseDoc.steps.length - 1} className="text-xs text-zinc-500 hover:text-[#087653] disabled:opacity-30">↓</button>
                  <button onClick={() => handleDuplicateStep(idx)} className="p-1.5 rounded-lg text-[#087653] hover:bg-[#13966f]/10" title="复制步骤">
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                  <button onClick={() => onUpdateStep(idx, { disabled: !s.disabled })} className="text-xs text-zinc-500 hover:text-[#087653]">{s.disabled ? '启用' : '禁用'}</button>
                  <button onClick={() => handleRemoveStep(idx)} className="p-1.5 rounded-lg text-rose-700 hover:bg-rose-50" title="删除步骤">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
              <button
                type="button"
                onClick={() => handleToggleExpanded(idx)}
                aria-expanded={expanded}
                aria-label={expanded ? '折叠步骤' : '展开步骤'}
                className="group w-full flex items-center gap-2 text-left rounded-lg py-1 hover:bg-zinc-50/50 transition-colors focus:outline-none focus:ring-2 focus:ring-[#13966f]/20"
              >
                <ChevronDown
                  className={`w-4 h-4 text-zinc-400 shrink-0 transition-transform duration-200 ${expanded ? 'rotate-0' : '-rotate-90'}`}
                  aria-hidden="true"
                />
                <span className="flex-1 min-w-0 flex items-center gap-1.5">
                  <span className="text-xs font-medium text-zinc-500 uppercase tracking-wide">
                    {getStepTypeLabel(s.type || 'click')}
                  </span>
                  <span className="text-zinc-300">·</span>
                  <span className="text-sm text-zinc-700 truncate">{summaryText}</span>
                </span>
                {s.disabled && (
                  <span className="shrink-0 text-[10px] font-medium text-rose-700 bg-rose-50 border border-rose-200 rounded-full px-1.5 py-0.5">
                    已禁用
                  </span>
                )}
              </button>
              <div
                className={expanded ? 'space-y-4' : 'hidden'}
                onFocus={() => handleFieldFocus(idx)}
                onBlur={(e) => handleFieldBlur(idx, e)}
              >
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  <select
                    value={s.type}
                    onChange={(e) => onUpdateStep(idx, { type: e.target.value as StepType })}
                    className="bg-white border border-zinc-200 rounded-xl px-2 py-2 text-sm text-zinc-900 outline-none focus:border-[#13966f]/50"
                  >
                    <option value="click">点击</option>
                    <option value="input">输入</option>
                    <option value="wait">等待</option>
                    <option value="assert">断言</option>
                    <option value="hover">悬停</option>
                    <option value="select_option">选择选项</option>
                    <option value="set_checked">勾选/取消勾选</option>
                    <option value="double_click">双击</option>
                    <option value="right_click">右键</option>
                    <option value="press_key">按键</option>
                    <option value="scroll">滚动</option>
                  </select>
                  {s.type === 'assert' ? (
                    <select
                      value={s.assert_type || 'text'}
                      onChange={(e) => onUpdateStep(idx, { assert_type: e.target.value as CaseStep['assert_type'] })}
                      className="md:col-span-2 bg-white border border-zinc-200 rounded-xl px-2 py-2 text-sm text-zinc-900 outline-none focus:border-[#13966f]/50"
                    >
                      <option value="text">页面包含文本</option>
                      <option value="url">URL 包含</option>
                      <option value="visible">元素可见</option>
                    </select>
                  ) : (
                    <input
                      value={s.intent || ''}
                      onChange={(e) => onUpdateStep(idx, { intent: e.target.value })}
                      className="md:col-span-2 bg-white border border-[#13966f]/25 rounded-xl px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#13966f]/50 focus:ring-2 focus:ring-[#13966f]/15"
                      placeholder="测试意图，例如：点击登录按钮"
                    />
                  )}
                </div>
                {(!s.type || !['wait', 'scroll', 'press_key'].includes(s.type) || (s.type === 'assert' && s.assert_type === 'visible')) ? (
                  <div>
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <label className="text-[11px] font-semibold text-zinc-500">定位 selector（可选）</label>
                      {!s.selector ? <span className="text-[10px] text-zinc-400">SOLO 将根据意图自动定位</span> : null}
                    </div>
                    <input
                      value={s.selector || ''}
                      onChange={(e) => onUpdateStep(idx, { selector: e.target.value })}
                      className="w-full bg-white border border-zinc-200 rounded-xl px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#13966f]/50 font-mono"
                      placeholder="可选：Playwright selector"
                    />
                  </div>
                ) : null}
                {(['input', 'wait', 'select_option', 'set_checked', 'press_key', 'scroll'].includes(s.type || '') || (s.type === 'assert' && s.assert_type !== 'visible')) ? (
                  <input
                    value={s.value === undefined || s.value === null ? '' : String(s.value)}
                    onChange={(e) => onUpdateStep(idx, { value: e.target.value })}
                    className="w-full bg-white border border-zinc-200 rounded-xl px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#13966f]/50 font-mono"
                    placeholder={
                      s.type === 'wait' ? '等待毫秒数，例如 1000' :
                      s.type === 'scroll' ? '滚动方向 (up/down)' :
                      s.type === 'press_key' ? '按键名称 (如 Enter, Escape)' :
                      s.type === 'select_option' ? '选项的 value 或 text' :
                      s.type === 'set_checked' ? 'true / false' :
                      s.type === 'assert' ? '预期包含的内容' : '输入值'
                    }
                  />
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
