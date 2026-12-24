import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('./src/pages/chatAdmission.ts', import.meta.url), 'utf8');
const compiled = ts.transpile(source, { module: ts.ModuleKind.ES2022 });
const { handleChatAdmission } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`);

test('accepted stream clears composer once and errors preserve draft', () => {
  let clears = 0;
  assert.equal(handleChatAdmission({ ok: true, status: 200 }, () => { clears++; }, () => assert.fail()), true);
  assert.equal(clears, 1);

  let err = '';
  assert.equal(handleChatAdmission({ ok: false, status: 409 }, () => assert.fail(), (m) => { err = m; }), false);
  assert.match(err, /already responding/);
});
