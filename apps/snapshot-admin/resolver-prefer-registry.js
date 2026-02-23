'use strict';

function normalizeSnapshotId(v) {
  if (!v) return null;
  const s = String(v).trim().toLowerCase();
  if (!s.startsWith('0x')) return null;
  return s.length === 66 ? s : s.padEnd(66, '0');
}

function toBigIntOrNull(v) {
  try {
    if (v === null || v === undefined || v === '') return null;
    return BigInt(v);
  } catch (_) {
    return null;
  }
}

/**
 * Prefer SnapshotLinkRegistry mapping; fallback to legacy metadata only when registry has no mapping.
 */
async function resolveSnapshotLink({ snapshotId, futarchyId, registryLookup, legacyLookup }) {
  const sid = normalizeSnapshotId(snapshotId);
  const fid = toBigIntOrNull(futarchyId);

  if (!registryLookup || !legacyLookup) {
    throw new Error('registryLookup and legacyLookup are required');
  }

  if (sid) {
    const fromRegistry = await registryLookup({ snapshotId: sid, futarchyId: null });
    if (fromRegistry && fromRegistry.exists) {
      return { source: 'registry', snapshotId: sid, futarchyId: BigInt(fromRegistry.futarchyId) };
    }
  }

  if (fid !== null) {
    const fromRegistry = await registryLookup({ snapshotId: null, futarchyId: fid });
    if (fromRegistry && fromRegistry.exists) {
      return {
        source: 'registry',
        snapshotId: normalizeSnapshotId(fromRegistry.snapshotId),
        futarchyId: fid,
      };
    }
  }

  const fromLegacy = await legacyLookup({ snapshotId: sid, futarchyId: fid });
  if (fromLegacy && fromLegacy.exists) {
    return {
      source: 'legacy_fallback',
      snapshotId: normalizeSnapshotId(fromLegacy.snapshotId || sid),
      futarchyId: BigInt(fromLegacy.futarchyId ?? fid),
    };
  }

  return { source: 'none', snapshotId: sid, futarchyId: fid, exists: false };
}

module.exports = { resolveSnapshotLink, normalizeSnapshotId };
