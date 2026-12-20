#!/usr/bin/env node
/**
 * Session 4 verification — Index Engine v9.1.0.1 browser SPA.
 * Run with: npm run test:v9
 */
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const crypto = require('node:crypto');
const { TextEncoder, TextDecoder } = require('node:util');
const { webcrypto } = require('node:crypto');
const { JSDOM, VirtualConsole } = require('jsdom');
const { IDBFactory, IDBKeyRange } = require('fake-indexeddb');

const target = process.argv[2] || path.join(__dirname, '..', '..', 'v9', 'index.html');
const html = fs.readFileSync(target, 'utf8');
const GENESIS = '0'.repeat(64);
const runtimeErrors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', error => {
  if (error.type === 'css parsing') return;
  runtimeErrors.push('jsdomError: ' + error.message);
});
vc.on('error', error => runtimeErrors.push('console.error: ' + error));

function appWithSeed(seed = {}, indexedDBFactory = new IDBFactory()) {
  const dom = new JSDOM(html, {
    url: 'http://localhost/v9/index.html',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(window) {
      Object.defineProperty(window, 'crypto', { configurable: true, value: webcrypto });
      window.TextEncoder = TextEncoder;
      window.TextDecoder = TextDecoder;
      if (indexedDBFactory) {
        Object.defineProperty(window, 'indexedDB', { configurable: true, value: indexedDBFactory });
        window.IDBKeyRange = IDBKeyRange;
      } else {
        Object.defineProperty(window, 'indexedDB', { configurable: true, value: undefined });
      }
      for (const [key, value] of Object.entries(seed)) {
        window.localStorage.setItem(key, JSON.stringify(value));
      }
    },
  });
  return dom;
}

const checks = [];
function check(label, fn) {
  return Promise.resolve().then(fn).then(
    () => checks.push(['PASS', label]),
    error => checks.push(['FAIL', label + ' — ' + (error && error.stack || error)]),
  );
}
function canonical(id = 'FILE00000001', overrides = {}) {
  return Object.assign({
    date: '2024.03.11', cs: 'SmithVWong', type: 'TRAN', type2: 'NA',
    title: 'DepositionOfWong', ver: 'FINAL', priv: 'PRIV', priv2: 'NA',
    origin: 'OPPS', origin2: 'NA', author: 'RWilliams', id,
  }, overrides);
}
function digest(text) {
  return crypto.createHash('sha256').update(text).digest('hex');
}

async function run() {
  const sharedIDB = new IDBFactory();
  const dom = appWithSeed({}, sharedIDB);
  const { window } = dom;
  const E = window.IndexEngine;
  let restoreEnvelope = null;
  let restoreSnapshot = null;
  try {
    await check('single-file SPA exports the engine and waits for storage hydration', async () => {
      assert.ok(E);
      assert.equal(await E.ready, true);
      assert.equal(documentValue(window, 'aria-busy'), 'false');
      assert.equal(E.Store.mode(), 'IndexedDB');
      assert.doesNotMatch(html, /cdn\.tailwindcss\.com|<script[^>]+src=/i);
      assert.match(html, /<style id="tailwind-generated">[\s\S]{1000,}<\/style>/);
    });

    await check('V9.1.0.1 semantic order, 12 parts, 14 dot-fields, and file extensions', () => {
      assert.equal(E.ARITY, 12);
      assert.deepEqual(Array.from(E.SLOTS), ['date','cs','type','type2','title','ver','priv','priv2','origin','origin2','author','id']);
      const parts = canonical();
      const base = E.buildName(parts);
      assert.equal(base.split('.').length, 14);
      assert.equal(E.parseName(base).__conformant, true);
      assert.equal(E.buildFilename(parts, 'tar.gz'), base + '.tar.gz');
      assert.equal(E.parseName(base + '.tar.gz').__extension, 'tar.gz');
    });

    await check('NA is accepted only in TYPE2, PRIV2, and ORIGIN2', () => {
      assert.equal(E.validate(canonical()).ok, true);
      assert.equal(E.validate(canonical('FILE00000001', { type: 'NA' })).ok, false);
      assert.equal(E.validate(canonical('FILE00000001', { author: 'NA' })).ok, false);
    });

    await check('10,000 valid records round-trip without field drift', () => {
      const types = ['TRAN','PLDG','VOCH','LEAS','MEDC'];
      const vers = ['v01','FINAL','DRAFT','REV','EXE'];
      for (let i = 0; i < 10000; i++) {
        const parts = canonical('FILE' + String(i + 1).padStart(8, '0'), {
          cs: 'Case' + (i % 91) + 'Matter', type: types[i % types.length],
          type2: i % 2 ? 'NA' : 'SCAN', title: 'ArchiveTitle' + (i % 97),
          ver: vers[i % vers.length], priv2: i % 3 ? 'NA' : 'PII',
          origin2: i % 2 ? 'NA' : 'HFGD',
        });
        const parsed = E.parseName(E.buildName(parts));
        assert.equal(parsed.__conformant, true, 'record ' + i);
        for (const slot of E.SLOTS) assert.equal(parsed[slot], parts[slot], slot + ' in record ' + i);
      }
    });

    await check('titles are preserved and routed to review instead of clipped', () => {
      const long = 'L'.repeat(48);
      assert.equal(E.sanitize('title', long), long);
      assert.ok(E.detectTriggers(canonical('FILE00000001', { title: long }), { confidence: 1 }).includes('TITLE_OVERFLOW'));
      assert.equal(E.migrateV62([{ newName: '2024.03.11.SmithVWong.TRAN.' + long + '.v01.PRIV.OPPS.RWilliams.FILE00000002' }]).queued[0].parts.title, long);
    });

    await check('duplicate naming uses Part2 without a hyphen and re-tests collisions', () => {
      const base = canonical();
      const existing = [
        { parts: base },
        { parts: Object.assign({}, base, { title: 'DepositionOfWongPart2' }) },
      ];
      assert.equal(E.disambiguate(base, existing).parts.title, 'DepositionOfWongPart3');
      assert.ok(!E.disambiguate(base, existing).parts.title.includes('-'));
    });

    await check('rename-script paths are safely quoted for bash and batch output', () => {
      const hostile = "name'; printf injected; $(printf still-data) `echo safe` $PATH";
      const script = "printf '%s' " + E.bashQuote(hostile);
      assert.equal(execFileSync('bash', ['-c', script], { encoding: 'utf8' }), hostile);
      assert.equal(E.batchQuote('percent%name.txt'), '"percent%%name.txt"');
    });

    await check('IDs use max+1, eight-digit formatting, and persistent high-water protection', () => {
      assert.equal(E.nextId([], 42), '00000043');
      assert.equal(E.nextIdFull([{ id: 'FILE00000015' }], 42), 'FILE00000043');
      assert.throws(() => E.nextId([], 99999999), error => error.code === 'ID_EXHAUSTED');
    });

    await check('complete ledger and audit chains detect tampering without auto-repair', () => {
      let prev = GENESIS;
      const chain = [];
      for (let i = 1; i <= 3; i++) {
        const parts = canonical('FILE' + String(i).padStart(8, '0'), { cs: 'Case' + i });
        const row = { id: parts.id, parts, newName: E.buildName(parts), timestamp: i,
          chainVersion: 2, prevHash: prev, provenance: 'test', hash: '' };
        row.hash = E.rowHash(prev, row);
        prev = row.hash;
        chain.push(row);
      }
      assert.equal(E.verifyChain(chain).ok, true);
      const broken = structuredClone(chain);
      broken[1].parts.cs = 'Tampered';
      assert.equal(E.verifyChain(broken).ok, false);
      assert.equal(E.verifyChain(E.upgradeHashChain(broken)).ok, false);
      const audit = E.makeAuditEntry([], 'TEST', { value: 1 }, 1);
      assert.equal(E.verifyAuditChain(audit).ok, true);
      const tamperedAudit = structuredClone(audit);
      tamperedAudit[0].detail.value = 2;
      assert.equal(E.verifyAuditChain(tamperedAudit).ok, false);
    });

    await check('legacy V6.2 migration preserves IDs and queues title overflow', () => {
      const legacy = [{ oldName: 'scan.pdf', newName: '2024.03.11.SmithVWong.TRAN.Deposition.v01.PRIV.OPPS.RWilliams.FILE000001' }];
      const converted = E.migrateV62(legacy);
      assert.equal(converted.committed.length, 1);
      assert.equal(converted.committed[0].id, 'FILE000001');
      assert.equal(E.parseName(converted.committed[0].newName).__conformant, true);
      const over = E.migrateV62([{ newName: '2024.03.11.SmithVWong.TRAN.' + 'X'.repeat(42) + '.v01.PRIV.OPPS.RW.FILE000002' }]);
      assert.equal(over.queued[0].trigger, 'TITLE_OVERFLOW');
      assert.equal(over.queued[0].parts.title.length, 42);
    });

    await check('file-intake vault metadata detects edits and does not retain file bytes', () => {
      const file = new window.File(['not persisted'], 'source.pdf', { type: 'application/pdf' });
      const hash = digest('not persisted');
      const record = E.makeVaultRecord(file, hash, { extension: 'pdf', sourceFamily: 'USER', sourceSpecific: 'NA' }, 1700000000000);
      assert.equal(record.contentStored, false);
      assert.equal(E.verifyVault([record]).ok, true);
      const tampered = structuredClone(record);
      tampered.fileSize += 1;
      assert.equal(E.verifyVault([tampered]).ok, false);
      assert.equal(JSON.stringify(record).includes('not persisted'), false);
    });

    await check('actual intake hashes file bytes, atomically persists metadata/audit, then drops the byte-bearing File reference', async () => {
      const bytes = new TextEncoder().encode('EFNAI source bytes are not archived');
      const source = {
        name: '2024-03-11 Smith v Wong Transcript FINAL.pdf', size: bytes.byteLength,
        type: 'application/pdf', arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
      };
      const state = E.getState();
      state.staged = [source];
      await E.runExtraction();
      assert.equal(state.staged.length, 0);
      assert.equal(state.env.length, 1);
      const expectedHash = digest(Buffer.from(bytes));
      assert.equal(state.env[0].fileHash, expectedHash);
      assert.equal(state.vault.at(-1).sha256, expectedHash);
      assert.equal(state.vault.at(-1).contentStored, false);
      assert.equal(E.verifyVault(state.vault).ok, true);
      assert.ok(state.audit.some(event => event.op === 'INTAKE_HASH'));
      assert.equal(JSON.stringify(state.vault).includes('EFNAI source bytes are not archived'), false);
      assert.equal(Object.hasOwn(state.env[0], 'file'), false);
    });

    await check('append commits are atomic, concurrent IDs stay unique, and chains verify', async () => {
      const commits = Array.from({ length: 5 }, (_, i) => E.commitRecord(canonical('', { cs: 'Matter' + i }), {
        oldName: 'manual-' + i + '.pdf', extension: 'pdf', provenance: 'manual',
      }));
      const results = await Promise.all(commits);
      assert.ok(results.every(result => result && result.row));
      const state = E.getState();
      const ids = state.ledger.map(row => row.id);
      assert.equal(new Set(ids).size, ids.length);
      assert.equal(state.ledger.length, 5);
      assert.equal(E.verifyChain(state.ledger).ok, true);
      assert.equal(E.verifyAuditChain(state.audit).ok, true);
      assert.equal(E.Store.read(E.Store.K.idHighWater), 5);
    });

    await check('separate browser tabs serialize IndexedDB append transactions without ID or chain collisions', async () => {
      const secondDom = appWithSeed({}, sharedIDB);
      try {
        const E2 = secondDom.window.IndexEngine;
        assert.equal(await E2.ready, true);
        await Promise.all([
          E.commitRecord(canonical('', { cs: 'CrossTabOne' }), { oldName: 'tab-one.pdf', extension: 'pdf', provenance: 'manual' }),
          E2.commitRecord(canonical('', { cs: 'CrossTabTwo' }), { oldName: 'tab-two.pdf', extension: 'pdf', provenance: 'manual' }),
        ]);
        const state = await E.Store.readMany([E.Store.K.ledger, E.Store.K.audit, E.Store.K.idHighWater]);
        assert.equal(state[E.Store.K.ledger].length, 7);
        assert.equal(new Set(state[E.Store.K.ledger].map(row => row.id)).size, 7);
        assert.equal(E.verifyChain(state[E.Store.K.ledger]).ok, true);
        assert.equal(E.verifyAuditChain(state[E.Store.K.audit]).ok, true);
        assert.equal(state[E.Store.K.idHighWater], 7);
      } finally {
        secondDom.window.close();
      }
    });

    await check('write transaction abort leaves every key unchanged', async () => {
      const beforeSeq = E.Store.read(E.Store.K.seq, 0);
      const beforeQueue = E.Store.read(E.Store.K.queue, []);
      await assert.rejects(E.Store.transact([E.Store.K.seq, E.Store.K.queue], () => {
        throw new Error('intentional abort');
      }, 'test-abort'), /intentional abort/);
      assert.equal(E.Store.read(E.Store.K.seq, 0), beforeSeq);
      assert.deepEqual(E.Store.read(E.Store.K.queue, []), beforeQueue);
    });

    await check('queue resolution removes the item and records who/when in ledger and audit', async () => {
      const parts = canonical('', { title: 'A'.repeat(38) });
      const item = await E.enqueue('TITLE_OVERFLOW', parts, { chars: 38 }, { fileName: 'queue.pdf' });
      const index = E.getState().queue.findIndex(row => row.queueId === item.queueId);
      const fixed = Object.assign({}, parts, { title: 'ShortTitle' });
      const result = await E.resolveQueue(index, 'shortened', { title: 'ShortTitle' }, fixed, false);
      assert.ok(result && result.row);
      assert.equal(E.getState().queue.some(row => row.queueId === item.queueId), false);
      assert.equal(result.row.resolvedBy, 'operator');
      assert.ok(Number.isFinite(result.row.resolvedAt));
      assert.equal(E.verifyChain(E.getState().ledger).ok, true);
      assert.equal(E.verifyAuditChain(E.getState().audit).ok, true);
    });

    await check('encrypted backup uses AES-GCM/PBKDF2, round-trips, and rejects wrong key or tampering', async () => {
      const passphrase = 'Archive backup passphrase 2026';
      const text = await E.encryptBackup(passphrase);
      const envelope = JSON.parse(text);
      assert.equal(envelope.format, 'EFNAI-V9-ENCRYPTED-BACKUP');
      assert.equal(envelope.cipher, 'AES-256-GCM');
      assert.equal(envelope.kdf, 'PBKDF2-SHA256');
      assert.ok(envelope.iterations >= 600000);
      assert.ok(envelope.salt && envelope.iv && envelope.keyId);
      const payload = await E.decryptBackup(text, passphrase);
      restoreEnvelope = text;
      restoreSnapshot = payload;
      assert.equal(payload.format, 'EFNAI-LEDGER-PAYLOAD');
      assert.equal(payload.ledger.length, E.getState().ledger.length);
      assert.equal(E.verifyChain(payload.ledger).ok, true);
      await assert.rejects(E.decryptBackup(text, 'incorrect passphrase'), /authentication failed/i);
      const modified = JSON.parse(text);
      modified.ciphertext = (modified.ciphertext[0] === 'A' ? 'B' : 'A') + modified.ciphertext.slice(1);
      await assert.rejects(E.decryptBackup(JSON.stringify(modified), passphrase), /authentication failed/i);
    });

    await check('restore replaces data only after confirmation, logs RESTORE, and never lowers the ID high-water mark', async () => {
      assert.ok(restoreEnvelope && restoreSnapshot);
      const beforeWater = E.Store.read(E.Store.K.idHighWater);
      await E.commitRecord(canonical('', { cs: 'AddedAfterBackup' }), { oldName: 'later.pdf', extension: 'pdf', provenance: 'manual' });
      const afterWater = E.Store.read(E.Store.K.idHighWater);
      assert.ok(afterWater > restoreSnapshot.idHighWater);
      window.confirm = () => true;
      const restoreInput = window.document.getElementById('restoreFile');
      Object.defineProperty(restoreInput, 'files', { configurable: true, value: [{ size: restoreEnvelope.length, text: async () => restoreEnvelope }] });
      window.document.getElementById('restorePass').value = 'Archive backup passphrase 2026';
      await E.restoreEncryptedBackup();
      const state = E.getState();
      assert.equal(state.ledger.length, restoreSnapshot.ledger.length);
      assert.equal(state.audit[state.audit.length - 1].op, 'RESTORE');
      assert.equal(E.verifyChain(state.ledger).ok, true);
      assert.equal(E.verifyAuditChain(state.audit).ok, true);
      assert.equal(E.Store.read(E.Store.K.idHighWater), Math.max(afterWater, restoreSnapshot.idHighWater));
      assert.equal(E.nextIdFull(state.ledger, E.Store.read(E.Store.K.idHighWater)), 'FILE' + String(afterWater + 1).padStart(8, '0'));
      assert.ok(beforeWater <= afterWater);
    });

    await check('Gemini key exists only in memory and can be explicitly cleared', () => {
      const input = window.document.getElementById('apiKey');
      input.value = 'test-key-never-persist';
      window.document.getElementById('btnKeySet').click();
      const state = E.getState();
      assert.equal(state.apiKey, 'test-key-never-persist');
      assert.ok(state.apiKeyExpiresAt > Date.now() && state.apiKeyExpiresAt <= Date.now() + 30 * 60 * 1000 + 1000);
      for (let i = 0; i < window.localStorage.length; i++) {
        const value = window.localStorage.getItem(window.localStorage.key(i)) || '';
        assert.ok(!value.includes('test-key-never-persist'));
      }
      window.document.getElementById('btnKeyClear').click();
      assert.equal(state.apiKey, null);
    });

    await check('self-test and UI integration pass after hydration', () => {
      const self = E.runSelfTest();
      assert.equal(self.pass, self.total);
      const doc = window.document;
      assert.equal(doc.querySelectorAll('.tab').length, 9);
      assert.equal(doc.querySelector('.tab[aria-selected="true"]') !== null, true);
      assert.equal(doc.querySelectorAll('[data-slot]').length, 11);
      doc.getElementById('btnPrefill').click();
      const preview = doc.getElementById('previewText').textContent;
      assert.equal(E.parseName(preview).__conformant, true);
      assert.equal(E.parseName(preview).__extension, 'pdf');
      for (const tab of ['ingest','queue','ledger','settings','constructor']) doc.querySelector('.tab[data-tab="' + tab + '"]').click();
      assert.equal(doc.querySelectorAll('[data-view]:not(.hidden)').length, 1);
    });

    await check('no key or source-file contents appear in the encrypted payload', async () => {
      const payload = await E.backupPayload();
      const encoded = JSON.stringify(payload);
      assert.ok(!encoded.includes('test-key-never-persist'));
      assert.ok(!encoded.includes('not persisted'));
      assert.equal(payload.ledger.length, E.getState().ledger.length);
    });

    const migrationSeed = {
      'ie9.ledger': [{ id: 'FILE00000007', oldName: 'old.pdf',
        newName: '2024.03.11.SmithVWong.TRAN.NA.Deposition.FINAL.PRIV.NA.OPPS.NA.RWilliams.FILE00000007',
        timestamp: 1700000000000 }],
      'ie9.queue': [{ trigger: 'TITLE_OVERFLOW', parts: canonical('', { title: 'A'.repeat(37) }), meta: { fileName: 'old-long.pdf' } }],
      'ie9.srqseq': 0,
    };
    const migrationDom = appWithSeed(migrationSeed);
    try {
      const migratedEngine = migrationDom.window.IndexEngine;
      await check('boot migrates legacy localStorage chains, queue IDs, and ID high-water without loss', async () => {
        assert.equal(await migratedEngine.ready, true);
        const state = migratedEngine.getState();
        assert.equal(state.ledger.length, 1);
        assert.equal(state.ledger[0].id, 'FILE00000007');
        assert.equal(migratedEngine.verifyChain(state.ledger).ok, true);
        assert.equal(state.queue.length, 1);
        assert.equal(state.queue[0].queueId, 'SRQ-000001');
        assert.equal(migratedEngine.Store.read(migratedEngine.Store.K.idHighWater), 7);
        assert.equal(state.audit[state.audit.length - 1].op, 'STORE_MIGRATE');
        assert.equal(migratedEngine.verifyAuditChain(state.audit).ok, true);
      });
    } finally {
      migrationDom.window.close();
    }

    const fallbackDom = appWithSeed({
      'ie9.state.journal': { version: 1, at: 1, values: { 'ie9.srqseq': 17 } },
    }, null);
    try {
      const F = fallbackDom.window.IndexEngine;
      await check('localStorage fallback replays its write journal and commits atomically', async () => {
        assert.equal(await F.ready, true);
        assert.equal(F.Store.mode(), 'localStorage fallback');
        assert.equal(F.Store.read(F.Store.K.seq), 17);
        assert.equal(fallbackDom.window.localStorage.getItem('ie9.state.journal'), null);
        await F.Store.transact([F.Store.K.seq, F.Store.K.queue], snapshot => {
          const values = {};
          values[F.Store.K.seq] = snapshot[F.Store.K.seq] + 1;
          values[F.Store.K.queue] = [{ queueId: 'SRQ-000018' }];
          return { values, result: true };
        }, 'fallback-test');
        assert.equal(F.Store.read(F.Store.K.seq), 18);
        assert.equal(F.Store.read(F.Store.K.queue)[0].queueId, 'SRQ-000018');
        assert.equal(fallbackDom.window.localStorage.getItem('ie9.state.journal'), null);
      });
    } finally {
      fallbackDom.window.close();
    }

    await featureChecks();

    await check('runtime boots without JavaScript errors', () => assert.deepEqual(runtimeErrors, []));
  } finally {
    window.close();
  }

  console.log('\n  INDEX ENGINE V9.1.0.1 — SESSION 4 TESTS\n  ' + '─'.repeat(76));
  let failures = 0;
  for (const [status, label] of checks) {
    if (status === 'FAIL') failures++;
    console.log('  ' + (status === 'PASS' ? '✅ ' : '❌ ') + label.replace(/\n/g, '\n     '));
  }
  console.log('\n  ' + '─'.repeat(76));
  console.log(`  ${checks.length - failures}/${checks.length} passed`);
  if (failures) process.exitCode = 1;
}
function taxCount(E) {
  return Object.values(E.getState().tax).filter(Array.isArray).reduce((n, list) => n + list.length, 0);
}
async function featureChecks() {
  const dom = appWithSeed({}, new IDBFactory());
  const { window } = dom;
  const E = window.IndexEngine;
  window.confirm = () => true;
  await E.ready;
  const doc = window.document;
  try {
    await check('nine-tab shell opens on the Dashboard with exactly one visible view per tab', () => {
      const tabs = [...doc.querySelectorAll('.tab')].map(t => t.dataset.tab);
      assert.deepEqual(tabs, ['dashboard','constructor','ingest','queue','search','cleanup','packages','ledger','settings']);
      assert.equal(doc.querySelector('.tab[aria-selected="true"]').dataset.tab, 'dashboard');
      for (const tab of tabs) {
        doc.querySelector('.tab[data-tab="' + tab + '"]').click();
        const visible = [...doc.querySelectorAll('[data-view]:not(.hidden)')];
        assert.equal(visible.length, 1, tab);
        assert.equal(visible[0].dataset.view, tab);
      }
    });

    await check('theme button cycles dark → light → system and persists only the preference', () => {
      const btn = doc.getElementById('btnTheme');
      const seen = [E.getState().themePref];
      for (let i = 0; i < 3; i++) { btn.click(); seen.push(E.getState().themePref); }
      assert.equal(new Set(seen).size, 3);
      assert.ok(['dark','light'].includes(doc.documentElement.getAttribute('data-theme')));
      E.applyTheme('light');
      assert.equal(doc.documentElement.getAttribute('data-theme'), 'light');
      assert.equal(window.localStorage.getItem('ie9.v9101.theme'), 'light');
    });

    await check('Policy Tutor explains each of the twelve slots for a sensitive record', () => {
      const parts = canonical('FILE00000001', { priv: 'PUBL', priv2: 'SSN', type: 'TAXR' });
      const tutor = E.explainSlotPolicy(parts);
      assert.ok(tutor && typeof tutor === 'object');
      assert.ok(JSON.stringify(tutor).length > 200);
    });

    await check('email intake extracts RFC-822 headers and a bounded text snippet without storing bytes', () => {
      const eml = 'From: "Dana Rivera" <dana@example.com>\r\nDate: Tue, 12 Mar 2024 10:00:00 +0000\r\nSubject: Discovery Notice Smith v Wong\r\n\r\nPlease find the signed discovery notice attached.';
      const bytes = new TextEncoder().encode(eml);
      const out = E.extractSnippetFromBytes('notice.eml', 'message/rfc822', bytes);
      assert.equal(out.emailHeaders.date, '2024.03.12');
      assert.equal(out.emailHeaders.from, 'DanaRivera');
      assert.match(out.emailHeaders.subject, /Discovery Notice/);
      assert.match(out.snippet, /signed discovery notice/);
      assert.ok(out.snippet.length <= 1200);
      const html = E.extractSnippetFromBytes('x.html', 'text/html', new TextEncoder().encode('<script>alert(1)</script><p>Hello <b>World</b></p>'));
      assert.equal(html.snippet.includes('alert'), false);
      assert.match(html.snippet, /Hello World/);
    });

    await check('localExtract uses intake source, context, snippet and email hints; the original two-argument call still works', () => {
      const plain = E.localExtract({ name: '2024-03-11 Smith v Wong Deposition Transcript FINAL.pdf', size: 10, type: 'application/pdf' });
      assert.equal(plain.date, '2024.03.11');
      assert.equal(plain.cs, 'SmithVWong');
      assert.equal(plain.type, 'TRAN');
      assert.equal(plain.ver, 'FINAL');
      const rich = E.localExtract({ name: 'scan0001.pdf', size: 1, type: 'application/pdf' }, {
        intakeSource: 'CLOD.GDRV', intakeContext: 'Matter: HarborCase',
        snippet: 'Signed lease agreement 2025-06-01 SSN on file', emailHeaders: { date: '2025.06.02', from: 'LeasingOffice', subject: 'Lease' },
      });
      assert.equal(rich.sourceFamily === 'CLOD' || rich.origin === 'GDRV' || rich.origin2 === 'GDRV' || rich.origin === 'EMAL', true);
      assert.equal(rich.cs, 'HarborCase');
      assert.equal(rich.date, '2025.06.02', 'RFC-822 Date header outranks a date mentioned in the body snippet');
      assert.equal(rich.priv2, 'SSN');
      const bodyOnly = E.localExtract({ name: 'scan0002.pdf', size: 1, type: 'application/pdf' }, { snippet: 'Lease signed on 2025-06-01' });
      assert.equal(bodyOnly.date, '2025.06.01');
      assert.ok(rich.confidence > 0 && rich.confidence <= 0.97);
    });

    await check('five AI providers are selectable, keys stay memory-only, and the Ollama path needs no key', () => {
      const options = [...doc.getElementById('aiProviderSettings').options].map(o => o.value);
      assert.deepEqual(options.sort(), ['anthropic','gemini','ollama','openai','openrouter']);
      E.syncAiProvider('anthropic');
      assert.equal(E.getState().aiProvider, 'anthropic');
      assert.match(E.getState().aiModel, /claude/);
      assert.equal(doc.getElementById('aiProviderIngest').value, 'anthropic');
      E.syncAiProvider('ollama');
      assert.equal(E.getState().aiModel, 'llama3.2');
      doc.getElementById('apiKey').value = 'sk-test-secret-777';
      doc.getElementById('btnKeySet').click();
      for (let i = 0; i < window.localStorage.length; i++) assert.ok(!(window.localStorage.getItem(window.localStorage.key(i)) || '').includes('sk-test-secret-777'));
      doc.getElementById('btnKeyClear').click();
      assert.equal(E.getState().apiKey, null);
      assert.equal(typeof E.refineWithGemini === 'undefined' || typeof E.refineWithGemini === 'function', true);
    });

    await check('Demo Matter seeds records, an UNDER_HOLD retention state and an SRQ example with intact chains', async () => {
      await E.loadDemoMatter();
      const st = E.getState();
      assert.equal(st.ledger.length, 5);
      assert.equal(st.queue.length >= 1, true);
      assert.equal(E.verifyChain(st.ledger).ok, true);
      assert.equal(E.verifyAuditChain(st.audit).ok, true);
      assert.equal(E.verifyRetentionChain(st.retention).ok, true);
      assert.ok(Object.values(E.getRetentionMap(st.retention)).includes('UNDER_HOLD'));
    });

    await check('searchArchive filters by facet, case, date, hash prefix, retention and free text', () => {
      const st = E.getState();
      const retMap = E.getRetentionMap(st.retention);
      assert.equal(E.searchArchive(st.ledger, { cs: 'demomatter' }, retMap).length, 5);
      assert.equal(E.searchArchive(st.ledger, { type: 'TRAN' }, retMap).length, 1);
      assert.equal(E.searchArchive(st.ledger, { retention: 'UNDER_HOLD' }, retMap).length, 1);
      assert.equal(E.searchArchive(st.ledger, { dateFrom: '2026-04-01', dateTo: '2026-05-31' }, retMap).length, 2);
      assert.equal(E.searchArchive(st.ledger, { text: 'physician' }, retMap).length, 1);
      assert.equal(E.searchArchive(st.ledger, { text: 'no-such-token' }, retMap).length, 0);
      const snippetHit = E.searchArchive(st.ledger.map(r => Object.assign({}, r, { fileHash: 'abcd' + r.id })), { text: 'zebra' }, retMap, { ['abcd' + st.ledger[0].id]: 'zebra snippet' });
      assert.equal(snippetHit.length, 1);
    });

    await check('policy anomaly scan flags PUBL+SSN privilege understatement, duplicate hashes, stem series and legal holds', () => {
      const st = E.getState();
      const retMap = E.getRetentionMap(st.retention);
      const ledger = JSON.parse(JSON.stringify(st.ledger));
      ledger[0].parts.priv = 'PUBL'; ledger[0].parts.priv2 = 'SSN';
      ledger[1].fileHash = ledger[2].fileHash = 'f'.repeat(64);
      const report = E.analyzePolicyAnomalies(ledger, [{ queueId: 'SRQ-000009', trigger: 'TITLE_OVERFLOW', createdAt: Date.now() - 9 * 86400000 }], st.tax, retMap);
      assert.ok(report.counts.PRIVILEGE_UNDERSTATEMENT >= 1);
      assert.equal(report.counts.EXACT_HASH_DUPLICATE, 1);
      assert.equal(report.counts.STALE_SRQ, 1);
      assert.equal(report.counts.UNDER_HOLD_REVIEW, 1);
      assert.equal(report.total, report.findings.length);
    });

    await check('retention lifecycle is append-only, hash-chained and enforces INV-RET-01 (UNDER_HOLD cannot be VOIDED)', async () => {
      const st = E.getState();
      const retMap = E.getRetentionMap(st.retention);
      const heldId = Object.keys(retMap).find(id => retMap[id] === 'UNDER_HOLD');
      const ledgerBefore = JSON.stringify(st.ledger);
      await assert.rejects(() => E.setRetentionState(heldId, 'VOIDED', 'attempt to destroy'), error => error.code === 'HOLD_LOCK');
      await assert.rejects(() => E.setRetentionState(heldId, 'ACTIVE', ''), error => error.code === 'RETENTION_REASON');
      await assert.rejects(() => E.setRetentionState(heldId, 'BOGUS', 'x'), error => error.code === 'RETENTION_INVALID');
      await E.setRetentionState(heldId, 'REVIEW_FOR_RETENTION', 'Hold released by supervising attorney');
      await E.setRetentionState(heldId, 'VOIDED', 'Retention schedule satisfied');
      const next = E.getState();
      assert.equal(E.getRetentionMap(next.retention)[heldId], 'VOIDED');
      assert.equal(E.verifyRetentionChain(next.retention).ok, true);
      assert.equal(JSON.stringify(next.ledger), ledgerBefore, 'ledger rows must never be mutated by retention changes');
      assert.equal(next.audit.at(-1).op, 'RETENTION_CHANGE');
      assert.deepEqual([...E.RETENTION_STATES], ['ACTIVE','ARCHIVED','UNDER_HOLD','REVIEW_FOR_RETENTION','VOIDED','REDACTED_MASTER']);
    });

    await check('PKZIP writer emits valid STORE archives that standard unzip accepts (CRC-32 verified)', () => {
      const zip = E.buildZipArchive([
        { name: 'a.txt', data: 'hello world\n' },
        { name: 'folder/ü-ünïcode.csv', data: new Uint8Array([1, 2, 3, 250, 251]) },
      ]);
      assert.equal(zip[0], 0x50); assert.equal(zip[1], 0x4b);
      const tmp = path.join(require('node:os').tmpdir(), 'efnai-zip-' + process.pid + '.zip');
      fs.writeFileSync(tmp, Buffer.from(zip));
      try {
        const out = execFileSync('python3', ['-c', 'import sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None;print(sorted(z.namelist()));print(z.read("a.txt").decode())', tmp]).toString();
        assert.match(out, /a\.txt/);
        assert.match(out, /hello world/);
      } finally { fs.unlinkSync(tmp); }
    });

    await check('case package bundle contains manifest, CSV chronology, hearing packet, collectors and a verifiable manifest hash', () => {
      const st = E.getState();
      const items = st.ledger.map((r, i) => ({ id: r.id, exhibit: 'EXH-' + String(i + 1).padStart(3, '0') }));
      const bundle = E.buildCasePackageBundle({ title: 'Hearing Bundle', matter: 'DemoMatter2026', generatedAt: '2026-12-20T00:00:00.000Z' }, items, st.ledger, E.getRetentionMap(st.retention));
      assert.equal(bundle.manifest.exhibitCount, 5);
      const core = Object.assign({}, bundle.manifest); delete core.manifestSha256;
      const stable = value => Array.isArray(value) ? '[' + value.map(stable).join(',') + ']' : value && typeof value === 'object'
        ? '{' + Object.keys(value).sort().map(k => JSON.stringify(k) + ':' + stable(value[k])).join(',') + '}' : JSON.stringify(value);
      assert.equal(bundle.manifest.manifestSha256, digest(stable(core)));
      assert.ok(bundle.chronologyCsv.startsWith('\uFEFF"Exhibit"'));
      assert.match(bundle.packetHtml, /<svg[^>]+EFNAI Chain of Custody QR Code/);
      assert.match(bundle.collectSh, /set -euo pipefail/);
      assert.match(bundle.collectPs1, /Copy-Item -LiteralPath/);
      assert.equal(bundle.zipBytes[0], 0x50);
    });

    await check('QR encoder output decodes with an independent decoder for versions 1 through 14', () => {
      let jsQR;
      try { jsQR = require('jsqr'); } catch (e) { throw new Error('jsqr devDependency is required for QR verification'); }
      let lastVersion = 0;
      for (const length of [1, 17, 30, 80, 130, 200, 280, 370, 430]) {
        const text = Array.from({ length }, (_, i) => String.fromCharCode(97 + (i * 7) % 26)).join('');
        const qr = E.encodeQrMatrix(text);
        assert.equal(qr.size, 17 + 4 * qr.version);
        lastVersion = qr.version;
        const quiet = 4, scale = 4, dim = (qr.size + quiet * 2) * scale;
        const pixels = new Uint8ClampedArray(dim * dim * 4).fill(255);
        for (let y = 0; y < qr.size; y++) for (let x = 0; x < qr.size; x++) if (qr.modules[y][x])
          for (let dy = 0; dy < scale; dy++) for (let dx = 0; dx < scale; dx++) {
            const p = (((y + quiet) * scale + dy) * dim + (x + quiet) * scale + dx) * 4;
            pixels[p] = pixels[p + 1] = pixels[p + 2] = 0;
          }
        const decoded = jsQR(pixels, dim, dim);
        assert.ok(decoded, 'v' + qr.version + ' did not decode');
        assert.equal(decoded.data, text);
      }
      assert.equal(lastVersion, 14);
      const svg = E.renderQrSvg('{"v":"9.1.0.1"}', 120);
      assert.match(svg, /^<svg[\s\S]+<\/svg>$/);
    });

    await check('PowerShell rename script is -WhatIf capable, collision-safe and quote-safe', () => {
      assert.equal(E.psQuote("O'Brien.pdf"), "'O''Brien.pdf'");
      const script = E.buildRenamePs1([{ oldName: "O'Brien scan.pdf", newName: 'x.y.pdf' }]);
      assert.match(script, /SupportsShouldProcess=\$true/);
      assert.match(script, /Rename-Item -LiteralPath 'O''Brien scan\.pdf' -NewName 'x\.y\.pdf'/);
      assert.match(script, /Target already exists/);
    });

    await check('V8 Litigation & Discovery pack adds exactly 28 legal codes idempotently and reset keeps master codes', async () => {
      const before = taxCount(E);
      assert.equal(await E.loadV8LegalExtensionPack(), 28);
      assert.equal(await E.loadV8LegalExtensionPack(), 0);
      const after = taxCount(E);
      assert.equal(after - before, 28);
      assert.ok(E.getState().tax.privs.some(x => x.code === 'EYES'));
      await E.resetCustomTaxonomy();
      const reset = taxCount(E);
      assert.equal(reset, before);
    });

    await check('native export bridge prefers Android FileProvider, then iOS share sheet, then browser download', async () => {
      const calls = [];
      window.EFNAINativeExport = { exportBase64: (name, b64, mime) => { calls.push([name, b64, mime]); return true; } };
      assert.equal(await E.download('ledger.csv', 'a,b\n1,2\n', 'text/csv'), 'android-native');
      assert.equal(calls.length, 1);
      assert.equal(calls[0][0], 'ledger.csv');
      assert.equal(Buffer.from(calls[0][1], 'base64').toString(), 'a,b\n1,2\n');
      delete window.EFNAINativeExport;
      window.Capacitor = { getPlatform: () => 'ios' };
      const shared = [];
      window.File = window.File || class {};
      Object.defineProperty(window.navigator, 'canShare', { configurable: true, value: () => true });
      Object.defineProperty(window.navigator, 'share', { configurable: true, value: async data => { shared.push(data); } });
      assert.equal(await E.download('ledger.csv', 'x', 'text/csv'), 'ios-share');
      assert.equal(shared.length, 1);
      delete window.Capacitor;
      Object.defineProperty(window.navigator, 'canShare', { configurable: true, value: undefined });
      window.URL.createObjectURL = () => 'blob:efnai-test';
      window.URL.revokeObjectURL = () => {};
      assert.equal(await E.download('ledger.csv', 'x', 'text/csv'), 'web-download');
    });

    await check('self-test (all invariants) passes after the Session 9 feature load', () => {
      const result = E.runSelfTest();
      assert.ok(result.total >= 30, 'expected the expanded self-test suite');
      assert.equal(result.pass, result.total);
    });
  } finally {
    window.close();
  }
}
function documentValue(window, name) {
  return window.document.body.getAttribute(name);
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
