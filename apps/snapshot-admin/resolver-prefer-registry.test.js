'use strict';
const assert = require('assert');
const { resolveSnapshotLink } = require('./resolver-prefer-registry');

(async () => {
  const both = await resolveSnapshotLink({
    snapshotId: '0xabc',
    registryLookup: async ({ snapshotId }) => snapshotId ? { exists: true, futarchyId: 42n } : { exists: false },
    legacyLookup: async () => ({ exists: true, snapshotId: '0xdef', futarchyId: 99n }),
  });
  assert.equal(both.source, 'registry');
  assert.equal(both.futarchyId, 42n);

  const fallback = await resolveSnapshotLink({
    snapshotId: '0xabc',
    registryLookup: async () => ({ exists: false }),
    legacyLookup: async () => ({ exists: true, snapshotId: '0xabc', futarchyId: 77n }),
  });
  assert.equal(fallback.source, 'legacy_fallback');
  assert.equal(fallback.futarchyId, 77n);

  const missing = await resolveSnapshotLink({
    futarchyId: 1,
    registryLookup: async () => ({ exists: false }),
    legacyLookup: async () => ({ exists: false }),
  });
  assert.equal(missing.source, 'none');

  console.log('PASS resolver-prefer-registry');
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
