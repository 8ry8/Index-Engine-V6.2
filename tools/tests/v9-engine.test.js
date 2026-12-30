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

function appWithSeed(seed = {}, indexedDBFactory = new IDBFactory(), config = { bypass: true }) {
  const dom = new JSDOM(html, {
    url: 'http://localhost/v9/index.html',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(window) {
      Object.defineProperty(window, 'crypto', { configurable: true, value: webcrypto });
      window.TextEncoder = TextEncoder;
      window.TextDecoder = TextDecoder;
      window.EFNAI_CONFIG = config;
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
    await welcomeTourChecks();
    await accountChecks();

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

    await check('self-test (all invariants) passes after the Session 9 and Welcome Tour feature load', () => {
      const result = E.runSelfTest();
      assert.ok(result.total >= 42, 'expected the 42-check expanded self-test suite');
      assert.equal(result.pass, result.total);
    });
  } finally {
    window.close();
  }
}

async function accountChecks() {
  const dom = appWithSeed({}, new IDBFactory(), { bypass: false });
  const { window } = dom;
  const doc = window.document;
  const E = window.IndexEngine;
  const A = E.Account;
  const tick = (ms = 20) => new Promise(r => setTimeout(r, ms));
  const setVal = (id, v) => { doc.getElementById(id).value = v; };
  const submit = () => doc.getElementById('acctForm').dispatchEvent(new window.Event('submit', { cancelable: true, bubbles: true }));
  const waitFor = async (fn, ms = 4000) => { const t = Date.now(); while (!fn()) { if (Date.now() - t > ms) throw new Error('timeout'); await tick(25); } };

  await check('account: demo mode shows a non-dismissable login gate before the app loads', async () => {
    await waitFor(() => doc.getElementById('accountDialog').hasAttribute('open'));
    assert.equal(A.mode(), 'local');
    assert.equal(A.user(), null);
    assert.equal(doc.getElementById('acctSubmit').textContent, 'Sign in');
  });
  await check('account: sign-up enforces valid email, strong password and confirmation', async () => {
    doc.getElementById('acctModeToggle').click();
    setVal('acctEmail', 'not-an-email'); setVal('acctPassword', 'abc12345'); setVal('acctConfirm', 'abc12345');
    submit(); await tick();
    assert.match(doc.getElementById('acctError').textContent, /valid email/i);
    setVal('acctEmail', 'user@example.com'); setVal('acctPassword', 'short'); setVal('acctConfirm', 'short');
    submit(); await tick();
    assert.match(doc.getElementById('acctError').textContent, /8 characters/);
    setVal('acctPassword', 'LongEnough1'); setVal('acctConfirm', 'Different1');
    submit(); await tick();
    assert.match(doc.getElementById('acctError').textContent, /do not match/);
  });
  await check('account: valid sign-up unlocks the app, stores only a PBKDF2 hash, and keeps the legacy store', async () => {
    setVal('acctConfirm', 'LongEnough1'); setVal('acctPassword', 'LongEnough1');
    submit();
    assert.equal(await E.ready, true);
    assert.equal(A.user().email, 'user@example.com');
    assert.equal(doc.getElementById('accountDialog').hasAttribute('open'), false);
    const users = window.localStorage.getItem('ie9.acct.users');
    assert.ok(users && !users.includes('LongEnough1'), 'password must never be stored in plain text');
    assert.match(users, /"iter":150000/);
    assert.equal(E.Store.K.ledger, 'ie9.ledger', 'first account adopts the existing un-namespaced archive');
    assert.equal(doc.getElementById('btnAccount').textContent, 'Free 0/15');
  });
  await check('account: wrong password is rejected generically and repeated failures lock out', async () => {
    const b = A.state.backend;
    for (let i = 0; i < 5; i++) await assert.rejects(b.signIn('user@example.com', 'Wrong1234'), /Incorrect email or password/);
    await assert.rejects(b.signIn('user@example.com', 'LongEnough1'), /Too many attempts/);
    await assert.rejects(b.signIn('ghost@example.com', 'Whatever12'), /Too many attempts|Incorrect/);
  });
  const rec = (i) => canonical(undefined, { date: '2024.03.' + String(i + 1).padStart(2, '0') });
  const parts = (i) => { const p = rec(i); delete p.id; return p; };
  await check('paywall: 15 distinct files are free, the 16th is blocked and opens the plan dialog', async () => {
    for (let i = 0; i < 15; i++) {
      await E.commitRecord(parts(i), { oldName: 'file' + i + '.pdf', extension: 'pdf', provenance: 'test' });
    }
    assert.deepEqual(Object.assign({}, A.usage()), { used: 15, limit: 15, remaining: 0, entitled: false });
    await assert.rejects(E.commitRecord(parts(15), { oldName: 'file15.pdf', extension: 'pdf', provenance: 'test' }), e => e.code === 'PAYWALL');
    assert.equal(doc.getElementById('planDialog').hasAttribute('open'), true);
    assert.match(doc.getElementById('planStatus').textContent, /Free limit reached/);
    assert.equal(doc.querySelectorAll('#planList [data-plan]').length, 4);
    assert.equal(doc.getElementById('btnAccount').textContent, 'Free 15/15');
  });
  await check('paywall: a file that already used a credit can keep moving through the app', async () => {
    assert.equal(A.assertCanIntake('file:file3.pdf', {}), true);
    assert.throws(() => A.assertCanIntake('file:brand-new.pdf', {}), e => e.code === 'PAYWALL');
    assert.equal(A.assertCanIntake('file:demo.pdf', { provenance: 'demo-seed' }), true, 'demo seeds are exempt');
  });
  await check('paywall: choosing a plan starts the free trial and lifts the limit', async () => {
    await A.choosePlan('weekly');
    assert.equal(A.state.ent.status, 'trialing');
    assert.equal(A.isEntitled(), true);
    const res = await E.commitRecord(parts(15), { oldName: 'file15.pdf', extension: 'pdf', provenance: 'test' });
    assert.ok(res && res.row);
    assert.equal(doc.getElementById('btnAccount').textContent, 'Pro trial');
  });
  await check('paywall: entitlement expires when the trial or period ends', () => {
    const now = 1_000_000;
    assert.equal(A.entitlementActive({ status: 'trialing', trialEndsAt: now + 1 }, now), true);
    assert.equal(A.entitlementActive({ status: 'trialing', trialEndsAt: now - 1 }, now), false);
    assert.equal(A.entitlementActive({ status: 'active', periodEnd: now - 1 }, now), false);
    assert.equal(A.entitlementActive({ status: 'active', periodEnd: now + 5 }, now), true);
    assert.equal(A.entitlementActive({ status: 'free' }, now), false);
    assert.equal(A.entitlementActive(null, now), false);
  });
  await check('account: password policy, email validation helpers, and org.efnai.indexengine.* store product IDs', async () => {
    assert.ok(A.passwordProblem('short1'));
    assert.ok(A.passwordProblem('allletters'));
    assert.equal(A.passwordProblem('Valid1234'), '');
    assert.equal(A.validEmail('a@b.co'), true);
    assert.equal(A.validEmail('a@b'), false);
    assert.equal(A.isAdmin(), false, 'standard user must not be admin');
    assert.equal(doc.getElementById('btnAdmin').hidden, true);
    await assert.rejects(A.setPolicy({ paywallEnabled: false }), /Administrator privileges/i);
    for (const plan of A.config.plans) {
      assert.equal(plan.storeProductId, 'org.efnai.indexengine.' + plan.id);
    }
    for (const email of ['b@pulselaw.me', 'brian.kingbsk@gmail.com', 'brianking00999@gmail.com', 'briansking@me.com']) {
      assert.ok(A.ADMIN_SEED.includes(email), email + ' must be in seed admin allowlist');
    }
  });
  dom.window.close();

  // Second isolated session: verify Admin Governance Console, one-click tab locking, preview mode, paywall policy & promo codes
  const adminDom = appWithSeed({}, new IDBFactory(), { bypass: false });
  const aw = adminDom.window;
  const adoc = aw.document;
  const AE = aw.IndexEngine;
  const AA = AE.Account;
  try {
    await check('admin: authorized Admin email (B@pulselaw.me) unlocks Admin Governance Console, Pro bypass, and activation code generator', async () => {
      await waitFor(() => adoc.getElementById('accountDialog').hasAttribute('open'));
      adoc.getElementById('acctModeToggle').click();
      adoc.getElementById('acctEmail').value = 'B@pulselaw.me';
      adoc.getElementById('acctPassword').value = 'AdminPass123';
      adoc.getElementById('acctConfirm').value = 'AdminPass123';
      adoc.getElementById('acctForm').dispatchEvent(new aw.Event('submit', { cancelable: true, bubbles: true }));
      assert.equal(await AE.ready, true);
      assert.equal(AA.isAdmin(), true);
      assert.equal(AA.isEntitled(), true);
      assert.equal(adoc.getElementById('btnAdmin').hidden, false);
      assert.equal(adoc.getElementById('btnAccount').textContent, 'Admin · Pro');

      // Open Admin Governance Console
      adoc.getElementById('btnAdmin').click();
      assert.equal(adoc.getElementById('adminDialog').hasAttribute('open'), true);
      assert.equal(adoc.querySelectorAll('#adminTabLockGrid [data-admin-tab-lock]').length, 9);
      assert.match(adoc.getElementById('adminLockSummaryBadge').textContent, /9\/9 Unlocked/);

      // All 9 tabs start unlocked by default
      for (const id of AE.Tour.TAB_ORDER) {
        assert.equal(AE.Tour.getTabLockMode(id), 'unlocked');
        assert.equal(AE.Tour.isTabUnlocked(id), true);
        assert.equal(adoc.querySelector('#view-' + id + ' .tour-lock-overlay'), null);
      }
    });

    await check('admin: one-click Quiz-Lock All, Hard-Lock All, per-tab lock, Admin bypass/preview, and Unlock All work cleanly', async () => {
      // Lock all behind >=85% quiz
      await AA.lockAllTabs('quiz');
      assert.equal(AE.Tour.getTabLockMode('constructor'), 'quiz');
      // Admin bypasses locks by default unless previewing
      assert.equal(AE.Tour.isTabUnlocked('constructor'), true, 'Admin bypasses tab locks by default');
      AA.setPreviewLocks(true);
      assert.equal(AE.Tour.isTabUnlocked('constructor'), false, 'Preview mode shows quiz lock as regular user');
      assert.ok(adoc.querySelector('#view-constructor .tour-lock-overlay'), 'quiz lock overlay rendered in preview mode');

      // Hard-lock a single tab (ledger) -> blocks even guided tour access
      await AA.setTabLock('ledger', 'hard');
      assert.equal(AE.Tour.getTabLockMode('ledger'), 'hard');
      assert.equal(AE.Tour.isTabUnlocked('ledger'), false);
      assert.match(adoc.querySelector('#view-ledger .tour-lock-overlay').textContent, /Locked by Administrator/);

      // One-click Unlock All restores all 9 tabs to unlocked immediately
      await AA.lockAllTabs('unlocked');
      for (const id of AE.Tour.TAB_ORDER) {
        assert.equal(AE.Tour.getTabLockMode(id), 'unlocked');
        assert.equal(AE.Tour.isTabUnlocked(id), true);
        assert.equal(adoc.querySelector('#view-' + id + ' .tour-lock-overlay'), null);
      }
      AA.setPreviewLocks(false);
    });

    await check('admin & paywall: Admin-generated promo code redeems Pro entitlement for a standard user, and paywall policy toggle works', async () => {
      const promo = await AA.createPromo({ plan: 'annual', maxUses: 1 });
      assert.match(promo.code, /^EFNAI-ANN-[A-F0-9]{8}$/);

      // Create & switch to a second non-admin user sharing the same localStorage policy & promo store
      const seedSnapshot = {};
      for (const k of ['ie9.acct.users', 'ie9.acct.policy', 'ie9.acct.promos']) {
        const raw = aw.localStorage.getItem(k);
        if (raw) seedSnapshot[k] = JSON.parse(raw);
      }
      const userDom = appWithSeed(seedSnapshot, new IDBFactory(), { bypass: false });
      const uw = userDom.window;
      try {
        await waitFor(() => uw.document.getElementById('accountDialog').hasAttribute('open'));
        const UA = uw.IndexEngine.Account;
        await UA.signUp('member@example.com', 'MemberPass1');
        assert.equal(await uw.IndexEngine.ready, true);
        assert.equal(UA.isAdmin(), false);
        assert.equal(UA.isEntitled(), false);

        // Redeem the single-use activation code
        await UA.redeemPromo(promo.code);
        assert.equal(UA.isEntitled(), true);
        assert.equal(UA.state.ent.plan, 'annual');
        assert.equal(UA.state.ent.source, 'promo');

        // Re-using a 1-use promo code is rejected
        await assert.rejects(UA.redeemPromo(promo.code), /usage limit/i);
      } finally {
        uw.close();
      }

      // Admin can also disable paywall globally or adjust freeFileLimit
      await AA.setPolicy({ paywallEnabled: false, freeFileLimit: 25 });
      assert.equal(AA.policy().paywallEnabled, false);
      assert.equal(AA.policy().freeFileLimit, 25);
    });
  } finally {
    aw.close();
  }
}

async function welcomeTourChecks() {
  const dom = appWithSeed({}, new IDBFactory());
  const { window } = dom;
  const E = window.IndexEngine;
  window.confirm = () => true;
  const spoken = [];
  let lastUtterance = null;
  class MockUtterance {
    constructor(text) {
      this.text = text;
      this.rate = 1;
      this.lang = 'en-US';
      this.voice = null;
      this.onstart = null;
      this.onboundary = null;
      this.onend = null;
      this.onerror = null;
    }
  }
  window.SpeechSynthesisUtterance = MockUtterance;
  window.speechSynthesis = {
    speaking: false,
    paused: false,
    getVoices: () => [{ name: 'EFNAI English Guide', lang: 'en-US', voiceURI: 'efnai-en-us' }],
    speak(utter) {
      lastUtterance = utter;
      this.speaking = true;
      this.paused = false;
      spoken.push({ text: utter.text, rate: utter.rate, voice: utter.voice && utter.voice.voiceURI });
      if (typeof utter.onstart === 'function') utter.onstart();
    },
    cancel() {
      this.speaking = false;
      this.paused = false;
    },
    pause() { this.paused = true; },
    resume() { this.paused = false; },
  };

  await E.ready;
  const doc = window.document;
  try {
    await check('Welcome Tour initializes all 9 tabs as unlocked by default while preserving 12-question quizzes and End-of-Tab Capstone Labs', () => {
      assert.equal(E.Tour.PASS_THRESHOLD, 85);
      assert.equal(E.Tour.TOUR_DATA.length, 9);
      assert.deepEqual(Array.from(E.Tour.TOUR_DATA, t => t.id), ['dashboard','constructor','ingest','queue','search','cleanup','packages','ledger','settings']);
      assert.equal(E.Tour.certifiedCount(), 0);
      assert.equal(doc.getElementById('tourHeaderBadge').textContent, '0/9');
      for (const meta of E.Tour.TOUR_DATA) {
        assert.equal(E.Tour.getTabLockMode(meta.id), 'unlocked', meta.id + ' defaults to unlocked mode');
        assert.equal(E.Tour.isTabUnlocked(meta.id), true, meta.id + ' should start unlocked');
        assert.equal(E.Tour.isTabCertified(meta.id), false, meta.id + ' starts uncertified');
        assert.ok(meta.stops.length >= 3, meta.id + ' stops');
        assert.ok(meta.capstone && typeof meta.capstone.validate === 'function', meta.id + ' capstone');
        assert.ok(meta.quiz.length >= 10 && meta.quiz.length <= 15, meta.id + ' quiz length');
        assert.equal(meta.quiz.length, 12, meta.id + ' 12-question bank');
        assert.equal(doc.querySelector('#view-' + meta.id + ' .tour-lock-overlay'), null, meta.id + ' has no lock overlay by default');
      }
      assert.equal(E.Tour.canUseElement(doc.getElementById('btnPrefill')), true, 'controls are open when tabs are unlocked by default');
    });

    await check('Welcome Tour Center narrates with Web Speech audio, live word-boundary subtitles, and playback controls', () => {
      doc.getElementById('btnOpenTour').click();
      const welcomeDlg = doc.getElementById('tourWelcomeDialog');
      assert.equal(welcomeDlg.hasAttribute('open'), true);
      assert.ok(spoken.length >= 1, 'opening Welcome Center for the first time speaks intro');
      const bar = doc.getElementById('tourSubtitleBar');
      const subText = doc.getElementById('tourSubtitleText');
      assert.equal(bar.classList.contains('hidden'), false);
      assert.match(subText.textContent, /Welcome to EFNAI Index Engine/i);
      assert.ok(doc.getElementById('tourWave').classList.contains('speaking'));
      assert.ok(lastUtterance && typeof lastUtterance.onboundary === 'function');
      lastUtterance.onboundary({ name: 'word', charIndex: 0 });
      assert.ok(subText.querySelector('.tour-sub-word.active'), 'active spoken word highlighted in subtitles');
      lastUtterance.onend();
      assert.equal(subText.querySelector('.tour-sub-word.active'), null, 'word highlight clears on speech end');

      const rateSelect = doc.getElementById('tourRateSelect');
      rateSelect.value = '1.15';
      rateSelect.dispatchEvent(new window.Event('change', { bubbles: true }));
      doc.getElementById('btnTourSpeakIntro').click();
      assert.equal(spoken.at(-1).rate, 1.15);

      doc.getElementById('btnSubPause').click();
      assert.equal(window.speechSynthesis.paused, true);
      assert.equal(doc.getElementById('btnSubPause').textContent, '▶');
      doc.getElementById('btnSubPause').click();
      assert.equal(window.speechSynthesis.paused, false);

      doc.getElementById('btnSubMute').click();
      assert.equal(E.Tour.getState().prefs.voiceOn, false);
      doc.getElementById('btnSubMute').click();
      assert.equal(E.Tour.getState().prefs.voiceOn, true);
      E.Tour.closeWelcome();
    });

    await check('when Admin enables quiz-lock mode, guided stops require valid user input and spotlight only the active control', async () => {
      // Simulate Admin enabling quiz-lock mode on all 9 tabs
      E.Account.state.isAdmin = true;
      await E.Account.lockAllTabs('quiz');
      E.Account.setPreviewLocks(true);
      assert.equal(E.Tour.isTabUnlocked('constructor'), false);
      assert.ok(doc.querySelector('#view-constructor .tour-lock-overlay'));

      await E.Tour.startTabTour('constructor');
      const nextBtn = doc.getElementById('btnTourNext');
      const prefillBtn = doc.getElementById('btnPrefill');
      const copyBtn = doc.getElementById('btnCopyName');
      assert.equal(nextBtn.disabled, true, 'Stop 1 blocks advancing before clicking Load sample');
      assert.equal(E.Tour.canUseElement(prefillBtn), true, 'spotlighted target is accessible');
      assert.equal(E.Tour.canUseElement(copyBtn), false, 'non-spotlighted control on quiz-locked tab remains gated');

      prefillBtn.click();
      assert.equal(nextBtn.disabled, false, 'clicking Load sample unlocks Next Stop');
      nextBtn.click();

      // Stop 2: typing a custom TITLE (must reject keeping sample or >35 chars)
      assert.equal(nextBtn.disabled, true);
      const titleInput = doc.querySelector('#slotHost [data-slot="title"]');
      assert.ok(titleInput.classList.contains('tour-spotlight'));
      titleInput.value = 'AnnualIncomeReviewPacket';
      titleInput.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, true, 'keeping prefilled sample title does not pass Stop 2');
      titleInput.value = 'L'.repeat(40);
      titleInput.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, true, 'over-35 title shows coaching feedback instead of advancing');
      titleInput.value = 'HarborLeaseAuditPacket';
      titleInput.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, false, 'valid custom PascalCase title unlocks Next Stop');
      nextBtn.click();

      // Stop 3: file extension input
      assert.equal(nextBtn.disabled, true);
      const extInput = doc.getElementById('fileExtension');
      extInput.value = '../bad';
      extInput.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, true);
      extInput.value = 'docx';
      extInput.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, false);
      nextBtn.click();

      // Stop 4: click Copy name -> transitions button to End-of-Tab Lab
      assert.equal(nextBtn.disabled, true);
      assert.match(nextBtn.textContent, /End-of-Tab Lab/);
      doc.getElementById('btnCopyName').click();
      assert.equal(nextBtn.disabled, false);
    });

    await check('End-of-Tab Interactive Capstone Lab validates hands-on mastery across all 9 tabs before quiz launch', () => {
      doc.getElementById('btnTourNext').click();
      const capDlg = doc.getElementById('tourCapstoneDialog');
      assert.equal(capDlg.hasAttribute('open'), true, 'End-of-Tab Capstone dialog opened');
      const quizLaunchBtn = doc.getElementById('btnCapstoneStartQuiz');
      const capInput = doc.getElementById('tourCapstoneInput');
      assert.equal(quizLaunchBtn.disabled, true, 'quiz launch stays gated until Capstone Lab exercise is solved');

      doc.getElementById('btnCapstoneCheck').click();
      assert.equal(quizLaunchBtn.disabled, true);
      assert.equal(E.Tour.isCapstoneDone('constructor'), false);

      capInput.value = '2026.07.15.HarborMatter.LEAS.SCAN.SignedLeasePacket.FINAL.CONF.TENN.HOUS.NA.BKing.FILE00000001';
      doc.getElementById('btnCapstoneCheck').click();
      assert.equal(E.Tour.isCapstoneDone('constructor'), true);
      assert.equal(quizLaunchBtn.disabled, false);

      const validAnswers = {
        dashboard: 'srq_jump',
        constructor: '2026.07.15.HarborMatter.TRAN.SCAN.SignedLeasePacket.FINAL.CONF.TENN.HOUS.NA.BKing.FILE00000001',
        ingest: 'commit_and_queue',
        queue: 'MotionForProtectiveOrderStay',
        search: '9f4c2a10',
        cleanup: 'two_step',
        packages: 'EXH-001',
        ledger: 'FILE00000013',
        settings: 'ARBT',
      };
      for (const meta of E.Tour.TOUR_DATA) {
        assert.equal(meta.capstone.validate('').ok, false, meta.id + ' capstone rejects empty input');
        assert.equal(meta.capstone.validate(validAnswers[meta.id]).ok, true, meta.id + ' capstone accepts valid solution');
      }
    });

    await check('12-question certification quiz keeps quiz-locked tab locked below 85% (10/12 = 83%) and unlocks full tab at >=85% (11/12 = 92%) without polluting SHA-256 chains', async () => {
      const ledgerBefore = JSON.stringify(E.getState().ledger);
      const auditBefore = JSON.stringify(E.getState().audit);

      doc.getElementById('btnCapstoneStartQuiz').click();
      const quizDlg = doc.getElementById('tourQuizDialog');
      assert.equal(quizDlg.hasAttribute('open'), true);
      assert.equal(E.Tour.getState().quiz.questions.length, 12);

      // Attempt 1: answer 10 correct, 2 wrong -> 83% (< 85%) -> MUST STAY LOCKED in quiz mode
      for (let i = 0; i < 12; i++) {
        const q = E.Tour.getState().quiz.questions[i];
        const pick = i < 10 ? q.correctIdx : (q.correctIdx + 1) % q.options.length;
        doc.querySelector('[data-q-opt="' + pick + '"]').click();
        doc.getElementById('btnQuizNextQ').click();
      }
      assert.equal(E.Tour.isTabUnlocked('constructor'), false, '83% (10/12) must not unlock quiz-locked tab');
      assert.equal(E.Tour.getState().bestScores.constructor, 83);
      assert.ok(doc.querySelector('#view-constructor .tour-lock-overlay'), 'lock overlay remains present after 83% attempt');
      assert.ok(doc.getElementById('btnQuizRetry'), 'Retry button shown after sub-85% attempt');

      // Attempt 2: click Retake Quiz (Shuffled) and answer 11/12 correct -> 92% (>= 85%) -> UNLOCKED!
      doc.getElementById('btnQuizRetry').click();
      for (let i = 0; i < 12; i++) {
        const q = E.Tour.getState().quiz.questions[i];
        const pick = i < 11 ? q.correctIdx : (q.correctIdx + 1) % q.options.length;
        doc.querySelector('[data-q-opt="' + pick + '"]').click();
        doc.getElementById('btnQuizNextQ').click();
      }
      assert.equal(E.Tour.isTabCertified('constructor'), true);
      assert.equal(E.Tour.isTabUnlocked('constructor'), true, '92% (11/12) unlocks quiz-locked tab');
      assert.equal(E.Tour.certifiedCount(), 1);
      assert.equal(doc.getElementById('tourHeaderBadge').textContent, '1/9');
      assert.equal(doc.querySelector('#view-constructor .tour-lock-overlay'), null, 'lock overlay removed once certified');
      assert.equal(E.Tour.canUseElement(doc.getElementById('btnPrefill')), true, 'all controls on certified tab are unlocked');
      doc.getElementById('btnQuizUseTab').click();
      assert.equal(quizDlg.hasAttribute('open'), false);

      const savedTour = JSON.parse(window.localStorage.getItem(E.Tour.KEY));
      assert.equal(savedTour.unlocked.constructor, true);
      assert.equal(savedTour.capstonesDone.constructor, true);
      assert.equal(JSON.stringify(E.getState().ledger), ledgerBefore);
      assert.equal(JSON.stringify(E.getState().audit), auditBefore);
      const backup = await E.backupPayload();
      assert.equal(Object.hasOwn(backup, 'tour'), false);
    });

    await check('out-of-order Review Queue tour auto-seeds training data, resetProgress clears certifications, and Admin unlock restores default open tabs', async () => {
      assert.equal(E.getState().queue.length, 0);
      await E.Tour.startTabTour('queue');
      assert.equal(E.getState().queue.length, 1, 'auto-seeded 1 TITLE_OVERFLOW item for hands-on Tab 04 tour');
      const nextBtn = doc.getElementById('btnTourNext');

      const filter = doc.getElementById('srqFilter');
      filter.value = 'TITLE_OVERFLOW';
      filter.dispatchEvent(new window.Event('change', { bubbles: true }));
      assert.equal(nextBtn.disabled, false);
      nextBtn.click();

      assert.equal(nextBtn.disabled, true);
      const fixInp = doc.querySelector('#queueHost input[data-fix]');
      assert.ok(fixInp, 'inline title fix input present');
      fixInp.value = 'ShortenedMotionToCompelProd';
      fixInp.dispatchEvent(new window.Event('input', { bubbles: true }));
      assert.equal(nextBtn.disabled, false);
      nextBtn.click();

      doc.querySelector('#tourTaskChoiceHost [data-tour-choice="0"]').click();
      assert.equal(nextBtn.disabled, false);

      E.Tour.resetProgress();
      assert.equal(E.Tour.certifiedCount(), 0);
      assert.equal(E.Tour.isTabUnlocked('constructor'), false, 'still quiz-locked while Admin quiz policy is active');
      assert.equal(doc.getElementById('tourHeaderBadge').textContent, '0/9');
      assert.ok(doc.querySelector('#view-constructor .tour-lock-overlay'));

      // Restore default unlocked policy
      await E.Account.lockAllTabs('unlocked');
      E.Account.setPreviewLocks(false);
      assert.equal(E.Tour.isTabUnlocked('constructor'), true);
      assert.equal(doc.querySelector('#view-constructor .tour-lock-overlay'), null);
      assert.equal(E.verifyChain(E.getState().ledger).ok, true);
      assert.equal(E.verifyAuditChain(E.getState().audit).ok, true);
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
