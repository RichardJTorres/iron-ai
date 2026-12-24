import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('./src/ui/format.ts', import.meta.url), 'utf8');
const compiled = ts.transpile(source, { module: ts.ModuleKind.ES2022 });
const fmt = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);

test('formatDuration handles hours, minutes, and null', () => {
  assert.equal(fmt.formatDuration(null), '—');
  assert.equal(fmt.formatDuration(3660), '1h 01m');
  assert.equal(fmt.formatDuration(2700), '45m');
});
