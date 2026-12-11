import assert from 'node:assert/strict';
import test from 'node:test';
import {
  findNearestLogIndex,
  findNearestShotIndex,
  getShotLogHint,
  linkLogs,
} from '../logTimeline.js';

test('findNearestLogIndex returns the closest log above and below the target', () => {
  const logTs = [1000, 2000, 3000, 4000];
  assert.equal(findNearestLogIndex(logTs, 2100), 1);
  assert.equal(findNearestLogIndex(logTs, 1900), 1);
  assert.equal(findNearestLogIndex(logTs, 3500), 2);
  assert.equal(findNearestLogIndex(logTs, 5000), 3);
});

test('findNearestLogIndex breaks ties in favor of the earlier log', () => {
  const logTs = [1000, 3000, 5000];
  assert.equal(findNearestLogIndex(logTs, 4000), 1);
  assert.equal(findNearestLogIndex(logTs, 2000), 0);
});

test('findNearestLogIndex skips zero or negative timestamps', () => {
  const logTs = [0, 2000, 0, 4000];
  assert.equal(findNearestLogIndex(logTs, 1500), 1);
  assert.equal(findNearestLogIndex(logTs, 3500), 3);
});

test('findNearestLogIndex returns null when all timestamps are zero or empty', () => {
  assert.equal(findNearestLogIndex([], 1000), null);
  assert.equal(findNearestLogIndex([0, 0, 0], 1000), null);
  assert.equal(findNearestLogIndex(undefined, 1000), null);
});

test('findNearestLogIndex returns null for invalid targets', () => {
  const logTs = [1000, 2000];
  assert.equal(findNearestLogIndex(logTs, 0), null);
  assert.equal(findNearestLogIndex(logTs, -100), null);
  assert.equal(findNearestLogIndex(logTs, Number.NaN), null);
  assert.equal(findNearestLogIndex(logTs, Number.POSITIVE_INFINITY), null);
});

test('findNearestShotIndex follows the same rules', () => {
  const shots = [{ ts: 1000 }, { ts: 2500 }, { ts: 5000 }];
  assert.equal(findNearestShotIndex(shots, 2200), 1);
  assert.equal(findNearestShotIndex(shots, 1200), 0);
  assert.equal(findNearestShotIndex(shots, 3750), 1);
  assert.equal(findNearestShotIndex(shots, 6000), 2);
});

test('findNearestShotIndex skips invalid screenshot timestamps', () => {
  const shots = [{ ts: 0 }, { ts: 2000 }, { ts: -1 }];
  assert.equal(findNearestShotIndex(shots, 2100), 1);
  assert.equal(findNearestShotIndex([], 1000), null);
});

test('getShotLogHint describes the matched log or missing timestamps', () => {
  assert.equal(getShotLogHint([1000, 2000], 0), '对应日志第 1 条');
  assert.equal(getShotLogHint([1000, 2000], 3), '对应日志第 4 条');
  assert.equal(getShotLogHint([0, 0], null), '该运行日志没有时间信息，无法联动');
  assert.equal(getShotLogHint(undefined, 0), '该运行日志没有时间信息，无法联动');
  assert.equal(getShotLogHint([1000, 2000], null), '该运行日志没有时间信息，无法联动');
});

test('linkLogs attaches nearest screenshot index to each log row', () => {
  const logs = ['a', 'b', 'c', 'd'];
  const logTs = [1000, 0, 3000, 0];
  const screenshots = [{ ts: 1100 }, { ts: 2900 }];
  const linked = linkLogs(logs, logTs, screenshots);
  assert.deepEqual(linked.map((item) => item.shotIndex), [0, null, 1, null]);
  assert.equal(linked[2].text, 'c');
  assert.equal(linked[2].ts, 3000);
});
