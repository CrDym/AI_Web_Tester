import assert from 'node:assert/strict';
import test from 'node:test';
import {
  EMPTY_SUMMARY_TEXT,
  getStepDefaultExpanded,
  getStepSummaryText,
  getStepTypeLabel,
  isStepEmpty,
} from '../caseStepSummary.js';
import type { CaseStep } from '../../types.js';

const baseStep = (overrides: Partial<CaseStep> = {}): CaseStep => ({
  type: 'click',
  selector: '#login',
  intent: '点击登录按钮',
  value: '',
  ...overrides,
});

test('getStepSummaryText returns intent when present', () => {
  assert.equal(getStepSummaryText(baseStep()), '点击登录按钮');
});

test('getStepSummaryText falls back to selector when intent is missing', () => {
  assert.equal(getStepSummaryText(baseStep({ intent: undefined })), '#login');
});

test('getStepSummaryText falls back to value when intent and selector are missing', () => {
  assert.equal(
    getStepSummaryText(baseStep({ intent: undefined, selector: '', value: 'alice' })),
    'alice',
  );
});

test('getStepSummaryText returns placeholder when nothing is filled', () => {
  assert.equal(
    getStepSummaryText(baseStep({ intent: undefined, selector: '', value: '' })),
    EMPTY_SUMMARY_TEXT,
  );
});

test('getStepSummaryText keeps a non-empty string value of 0 or false', () => {
  assert.equal(getStepSummaryText(baseStep({ intent: undefined, selector: '', value: '0' })), '0');
  assert.equal(getStepSummaryText(baseStep({ intent: undefined, selector: '', value: 'false' })), 'false');
});

test('isStepEmpty returns true only when intent, selector and value are all blank', () => {
  assert.equal(isStepEmpty(baseStep({ intent: undefined, selector: '', value: '' })), true);
  assert.equal(isStepEmpty(baseStep({ intent: undefined, selector: '', value: null })), true);
});

test('isStepEmpty returns false if any of intent, selector or value is filled', () => {
  assert.equal(isStepEmpty(baseStep({ intent: 'x', selector: '', value: '' })), false);
  assert.equal(isStepEmpty(baseStep({ intent: undefined, selector: 'x', value: '' })), false);
  assert.equal(isStepEmpty(baseStep({ intent: undefined, selector: '', value: 'x' })), false);
});

test('isStepEmpty treats an empty string value as empty', () => {
  assert.equal(isStepEmpty(baseStep({ intent: undefined, selector: '', value: '' })), true);
});

test('getStepDefaultExpanded expands empty steps and collapses content steps', () => {
  assert.equal(getStepDefaultExpanded(baseStep({ intent: undefined, selector: '', value: '' })), true);
  assert.equal(getStepDefaultExpanded(baseStep()), false);
  assert.equal(getStepDefaultExpanded(baseStep({ intent: undefined, selector: '#x', value: '' })), false);
  assert.equal(getStepDefaultExpanded(baseStep({ intent: undefined, selector: '', value: 'x' })), false);
});

test('getStepTypeLabel maps step types to Chinese labels', () => {
  assert.equal(getStepTypeLabel('click'), '点击');
  assert.equal(getStepTypeLabel('assert'), '断言');
  assert.equal(getStepTypeLabel('select_option'), '选择选项');
  assert.equal(getStepTypeLabel('scroll'), '滚动');
});

test('getStepTypeLabel falls back to the raw type for unknown values', () => {
  assert.equal(getStepTypeLabel('unknown_type' as CaseStep['type']), 'unknown_type');
});
