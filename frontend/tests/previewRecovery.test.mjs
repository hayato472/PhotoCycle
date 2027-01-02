import test from 'node:test';
import assert from 'node:assert/strict';
import {nextMode, oncePerViewer, profiles} from '../src/utils/previewRecovery.ts';

test('render failure retains LOD2 once, then light and stop', () => {
  for (const fault of ['render','setup']) {
    let mode='detail';
    for (const expected of ['balanced','light',null]) {
      mode=nextMode(mode,fault);
      assert.equal(mode,expected);
    }
  }
});
test('context loss skips heavy retry and cannot loop', () => {
  assert.equal(nextMode('detail','context'),'light');
  assert.equal(nextMode('balanced','context'),'light');
  assert.equal(nextMode('light','context'),null);
});
test('both manifests failed: wait for explicit retry', () => {
  for (const mode of Object.keys(profiles)) assert.equal(nextMode(mode,'data'),null);
});
test('only one transition per viewer even for reentrant events', () => {
  const calls=[];
  const report=oncePerViewer(f=>{calls.push(f);report('render')});
  report('context');
  report('setup');
  assert.deepEqual(calls,['context']);
});
test('each step decreases cache and pixel workload', () => {
  for (const [a,b] of [[profiles.detail,profiles.balanced],[profiles.balanced,profiles.light]]) {
    assert.ok(a.scale>b.scale && a.cache+a.overflow>b.cache+b.overflow && a.error<b.error);
  }
});
