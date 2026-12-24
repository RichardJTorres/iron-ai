import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('./src/units.ts', import.meta.url), 'utf8');
const compiled = ts.transpile(source, { module: ts.ModuleKind.ES2022 });
const u = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);

test('mass converts cleanly between metric kg and imperial lb', () => {
  assert.equal(u.formatValue(100, 'mass', 'metric', { decimals: 1 }), '100.0 kg');
  const imperial = u.convert(100, 'mass', 'imperial');
  assert.ok(Math.abs(imperial - 220.462) < 0.05);
  const back = u.toSI(imperial, 'mass', 'imperial');
  assert.ok(Math.abs(back - 100) < 0.05);
});
