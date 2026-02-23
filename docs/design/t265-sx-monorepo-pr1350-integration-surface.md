# T265 — sx-monorepo PR #1350 integration surface (Townhall)

Date: 2026-02-16
Source analyzed: `https://github.com/snapshot-labs/sx-monorepo/pull/1350` patch stream (`.patch`)

## Scope summary
- PR patch size observed: ~1.2MB
- Unique files touched: 104
- Townhall-focused files (directly relevant): 22

## File-level map (Townhall-relevant)

### Reuse-first (high signal for MVP parity)
1. `apps/ui/src/helpers/townhall/api.ts` (+414/-170)
   - API contract surface and request patterns.
   - Reuse value: strongest source for endpoint/shape compatibility.
2. `apps/ui/src/queries/townhall.ts` (+913/-150)
   - Query model for Townhall state.
   - Reuse value: canonical field-level map for data adapter design.
3. `apps/ui/src/composables/useTownhall.ts` (+573/-191)
   - Client orchestration logic (loading/mutations/state).
   - Reuse value: action flow and derived-state patterns.
4. `apps/ui/src/helpers/townhall.ts` (+124/-4)
   - Shared helpers; low-risk logic extraction candidate.
5. `apps/highlight/src/agents/townhall.ts` (+550/-173)
   - Agent-side Townhall logic for automation integration.
   - Reuse value: useful for deterministic endpoint parity in our `:3001` app.

### Adapt-with-care (UI structure useful, but heavy coupling)
6. `apps/ui/src/views/Townhall/Create.vue` (+204/-84)
7. `apps/ui/src/views/Townhall/Discussion.vue` (+360/-305)
8. `apps/ui/src/views/Townhall/Topics.vue` (+295/-50)
9. `apps/ui/src/views/Townhall/Topic.vue` (+427/-370)
10. `apps/ui/src/views/Townhall/Settings.vue` (+275/-33)
11. `apps/ui/src/views/Townhall/Roles.vue` (+122/-64)
12. `apps/ui/src/components/TownhallTopicsList.vue` (+87/-4)
13. `apps/ui/src/components/Townhall/Statements.vue` (+48/-79)
14. `apps/ui/src/components/Townhall/StatementItem.vue` (+58/-43)
15. `apps/ui/src/components/Townhall/Posts.vue` (+32/-31)
16. `apps/ui/src/components/Townhall/PostItem.vue` (+27/-30)

### Lower immediate ROI (for later parity rounds)
17. `apps/ui/src/composables/useTownhallSpace.ts` (+18/-4)
18. `apps/ui/src/views/Townhall/Space.vue` (+91/-91)
19. `apps/ui/src/views/Townhall/Townhall.vue` (+40/-165)
20. `apps/ui/src/views/Townhall/Discussion.vue` (already above; keep as phase-2 due to complexity)
21. `apps/ui/src/queries/proposals.ts` (+4/-2)
22. `apps/ui/src/helpers/townhall/types.ts` (+20/-42)

## Recommended extraction order into current Townhall MVP (:3001)
1. **Contracts first**: align our local API schema using `helpers/townhall/api.ts` + `queries/townhall.ts`.
2. **Composable/action parity**: port minimal logic from `useTownhall.ts` for create/discussion/topic loading.
3. **UI primitives**: adopt `TownhallTopicsList.vue` + selected list/item patterns (not full Settings/Roles yet).
4. **Agent integration**: cherry-pick deterministic parts from `apps/highlight/src/agents/townhall.ts` to align with T261 endpoints.

## Risk notes
- **Coupling risk**: PR #1350 assumes monorepo-level UI infra (routing, auth, query client, store conventions). Blind copy will break in standalone MVP.
- **Scope creep risk**: Roles/Settings/Discussion are broad slices; importing all now could stall visible delivery.
- **Contract drift risk**: If we port UI before query/api shapes, we may create temporary incompatible adapters.
- **Mitigation**: contract-first import, then composables, then UI; keep each step shippable and testable.

## Directly reusable in current task queue
- Feeds T266 (first UI primitives), T267 (compatibility matrix), T268 (adapter migration), T286 (docs commit).

## Next steps (parent worker)
1. Create a focused follow-up note for **T266** listing 2–3 concrete components to port first.
2. Start **T267** with a strict ownership matrix: upstream-native vs local futarchy-specific.
3. Keep Townhall delivery as vertical slices (visible UI delta each run), per T276.
