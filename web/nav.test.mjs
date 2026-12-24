import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('./src/nav.ts', import.meta.url), 'utf8');
const compiled = ts.transpile(source, { module: ts.ModuleKind.ES2022 });
const nav = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);

const route = (tab, param = null) => ({ tab, param });

test('plain tabs and defaults', () => {
  assert.deepEqual(nav.parseHash('#today'), route('today'));
  assert.deepEqual(nav.parseHash('#chat'), route('chat'));
  assert.deepEqual(nav.parseHash('#workouts'), route('workouts'));
  assert.deepEqual(nav.parseHash('#routines'), route('routines'));
  assert.deepEqual(nav.parseHash('#analytics'), route('analytics'));
  assert.deepEqual(nav.parseHash(''), route('today'));
  assert.deepEqual(nav.parseHash('#unknown/abc'), route('today'));
});

test('HEVY UUID params and analytics section params are kept', () => {
  assert.deepEqual(
    nav.parseHash('#workouts/8c4f1c90-7b11-4f8e-a123-001122334455'),
    route('workouts', '8c4f1c90-7b11-4f8e-a123-001122334455'),
  );
  assert.deepEqual(nav.parseHash('#routines/rt-uuid-001'), route('routines', 'rt-uuid-001'));
  assert.deepEqual(nav.parseHash('#analytics/muscles'), route('analytics', 'muscles'));
});

test('invalid params are dropped', () => {
  assert.deepEqual(nav.parseHash('#workouts/<script>'), route('workouts'));
  assert.deepEqual(nav.parseHash('#workouts/a/b'), route('workouts'));
  assert.deepEqual(nav.parseHash('#settings/foo'), route('settings'));
});

test('hrefFor round-trips through parseHash', () => {
  assert.equal(nav.hrefFor('workouts', 'wk-001'), '#workouts/wk-001');
  assert.deepEqual(nav.parseHash(nav.hrefFor('routines', 'rt-1')), route('routines', 'rt-1'));
});
