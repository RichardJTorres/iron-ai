import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('./src/pages/today/prompts.ts', import.meta.url), 'utf8');
const compiled = ts.transpile(source, { module: ts.ModuleKind.ES2022 });
const prompts = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);

test('formatGreeting covers morning, afternoon, evening', () => {
  assert.equal(prompts.formatGreeting(8), 'Good morning');
  assert.equal(prompts.formatGreeting(14), 'Good afternoon');
  assert.equal(prompts.formatGreeting(20), 'Good evening');
});

test('buildLiftingStarters includes recent workout debrief and flags', () => {
  const starters = prompts.buildLiftingStarters({
    todayStr: '2026-04-15',
    recentWorkout: { id: 'wk-1', title: 'Upper Body A', local_date: '2026-04-14' },
    hasHighRpeFlag: true,
    hasImbalanceFlag: false,
    routineCount: 3,
  });
  assert.equal(starters.length, 4);
  assert.equal(starters[0].id, 'debrief-recent');
  assert.equal(starters[0].attachWorkout.id, 'wk-1');
  assert.ok(starters.some((s) => s.id === 'deload-check'));
  assert.ok(starters.some((s) => s.id === 'tune-routine'));
});
