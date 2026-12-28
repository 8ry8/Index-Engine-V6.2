#!/usr/bin/env node
/**
 * Verifies exact parity between the centralized taxonomy/*.json dictionaries
 * and the canonical DEFAULT_TAX embedded in v9/index.html, and validates the
 * V8F Litigation/Discovery extension pack against V9.1.0.1 slot constraints.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { TextEncoder, TextDecoder } from 'node:util';
import { webcrypto } from 'node:crypto';
import { JSDOM, VirtualConsole } from 'jsdom';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = await fs.readFile(path.join(root, 'v9', 'index.html'), 'utf8');

const vc = new VirtualConsole();
const dom = new JSDOM(html, {
  url: 'http://localhost/v9/index.html',
  runScripts: 'dangerously',
  virtualConsole: vc,
  beforeParse(window) {
    Object.defineProperty(window, 'crypto', { configurable: true, value: webcrypto });
    window.TextEncoder = TextEncoder;
    window.TextDecoder = TextDecoder;
    window.EFNAI_CONFIG = { bypass: true };
    Object.defineProperty(window, 'indexedDB', { configurable: true, value: undefined });
  },
});

try {
  const E = dom.window.IndexEngine;
  assert.ok(E, 'v9/index.html must expose window.IndexEngine');
  await E.ready;
  const spaTax = E.DEFAULT_TAX || E.getState().tax;
  assert.ok(spaTax, 'SPA must expose canonical master taxonomy');

  const mapping = [
    ['types', 'types.json', 'TYPE', false],
    ['types2', 'types2.json', 'TYPE2', true],
    ['privs', 'privileges.json', 'PRIV', false],
    ['privs2', 'privileges2.json', 'PRIV2', true],
    ['origins', 'origins.json', 'ORIGIN', false],
    ['origins2', 'origins2.json', 'ORIGIN2', true],
    ['versions', 'versions.json', 'VER', false],
  ];

  const masterCodesByCat = {};
  let totalMaster = 0;

  for (const [cat, fileName, expectedSlot, allowNA] of mapping) {
    const raw = await fs.readFile(path.join(root, 'taxonomy', fileName), 'utf8');
    const json = JSON.parse(raw);
    assert.equal(json.schemaVersion, '9.1.0.1', `${fileName} must declare schemaVersion 9.1.0.1`);
    assert.equal(json.slot, expectedSlot, `${fileName} slot mismatch`);
    assert.equal(json.allowNA, allowNA, `${fileName} allowNA mismatch`);
    assert.ok(json.codes && typeof json.codes === 'object', `${fileName} missing codes object`);

    const spaEntries = spaTax[cat];
    assert.ok(Array.isArray(spaEntries), `SPA taxonomy missing category ${cat}`);
    const spaMap = Object.fromEntries(spaEntries.map((item) => [item.code, item.desc]));

    assert.deepEqual(
      Object.keys(json.codes),
      Object.keys(spaMap),
      `taxonomy/${fileName} keys must match v9/index.html DEFAULT_TAX.${cat} exactly`
    );
    assert.deepEqual(
      json.codes,
      spaMap,
      `taxonomy/${fileName} labels must match v9/index.html DEFAULT_TAX.${cat} exactly`
    );

    if (!allowNA) {
      assert.equal(Object.hasOwn(json.codes, 'NA'), false, `${fileName} must not allow NA in primary slot ${expectedSlot}`);
    } else {
      assert.equal(Object.hasOwn(json.codes, 'NA'), true, `${fileName} must include NA in secondary slot ${expectedSlot}`);
    }

    masterCodesByCat[cat] = new Set(Object.keys(json.codes));
    totalMaster += Object.keys(json.codes).length;
  }

  // Validate V8F litigation/discovery extension pack
  const extPack = JSON.parse(await fs.readFile(path.join(root, 'taxonomy', 'extensions_v8_legal.json'), 'utf8'));
  assert.equal(extPack.schemaVersion, '9.1.0.1');
  assert.ok(extPack.slots && typeof extPack.slots === 'object');
  let totalExt = 0;
  for (const [cat, codes] of Object.entries(extPack.slots)) {
    assert.ok(masterCodesByCat[cat], `Extension pack references unknown slot category: ${cat}`);
    const isSecondary = cat.endsWith('2');
    for (const [code, desc] of Object.entries(codes)) {
      assert.match(code, /^[A-Z0-9]{2,8}$/, `Extension code ${cat}.${code} violates V9 code pattern`);
      assert.ok(typeof desc === 'string' && desc.trim().length > 0, `Extension code ${cat}.${code} missing description`);
      if (!isSecondary) {
        assert.notEqual(code, 'NA', `Extension pack cannot introduce NA into primary slot ${cat}`);
      }
      assert.equal(
        masterCodesByCat[cat].has(code),
        false,
        `Extension code ${cat}.${code} duplicates an existing master taxonomy code`
      );
      totalExt++;
    }
  }

  console.log(
    `Taxonomy verified: ${totalMaster} master codes across 7 JSON dictionaries match v9/index.html byte-for-byte; ` +
      `${totalExt} V8 legal extension codes validated.`
  );
} finally {
  dom.window.close();
}
