import type { CaseStep } from '../types';

export const EMPTY_SUMMARY_TEXT = '未填写';

const STEP_TYPE_LABELS: Record<CaseStep['type'], string> = {
  click: '点击',
  input: '输入',
  wait: '等待',
  assert: '断言',
  hover: '悬停',
  select_option: '选择选项',
  set_checked: '勾选/取消勾选',
  double_click: '双击',
  right_click: '右键',
  press_key: '按键',
  scroll: '滚动',
};

/** Human-readable label for a step type. */
export function getStepTypeLabel(type: CaseStep['type']): string {
  return STEP_TYPE_LABELS[type] ?? type;
}

/**
 * Chooses the one-line summary text for a step, in order of preference:
 * intent -> selector -> value -> placeholder.
 */
export function getStepSummaryText(step: CaseStep): string {
  const valueText = step.value == null || step.value === '' ? '' : String(step.value);
  return step.intent || step.selector || valueText || EMPTY_SUMMARY_TEXT;
}

/** True when the step has no content to summarize. */
export function isStepEmpty(step: CaseStep): boolean {
  const valueText = step.value == null || step.value === '' ? '' : String(step.value);
  return !step.intent && !step.selector && !valueText;
}

/**
 * Default expanded state for a step.
 * Empty steps start expanded so users can fill them immediately;
 * steps with content start collapsed to keep the case compact.
 */
export function getStepDefaultExpanded(step: CaseStep): boolean {
  return isStepEmpty(step);
}
