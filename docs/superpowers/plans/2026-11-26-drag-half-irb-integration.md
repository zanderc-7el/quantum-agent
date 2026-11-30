# Exact X/2 DRAG and independent IRB implementation plan

> For agentic workers: use `superpowers:subagent-driven-development` or `superpowers:executing-plans`, completing each test cycle before advancing. This document is not registration, execution permission, or evidence of physical acceptance.

**Goal:** connect a new, genuinely half-rotation DRAG coefficient calibration to an independent characterization of exactly that X/2 pulse using paired reference/interleaved RB, through the existing controller.

**Architecture:** an explicitly selected `science-v3-irb` profile, disabled on creation, owns `sq_drag_half_scan` and `sq_drag_irb`. The six-method second-batch profile and legacy workflows retain their existing meaning. All execution uses the existing controller lease, effects, attempts, independent verification, shared physical locks, and final human acceptance.

**Tech stack:** existing Python controller/SQLite, native Science V3 compiler and transport, isolated IRB worker, React/TypeScript forms. No additional hardware dispatcher.

**Status, 2026-11-26:** source inspection and integration plan only. Root approved the explicit half-scan approach. Native IRB implementation remains under test; do not advertise availability until the whole contract passes. Second-batch evidence-capacity defects take priority. Changes below must not enter its deployment manifest.

## Requirement and exact gate identity

Source: `D:/文档/量子测控系统功能需求详述_1125.docx`, section 11, paragraphs 120–137 extracted from `word/document.xml`.

R11 calls for effective amplitude/time Rabi records, a fixed target rotation during the coefficient scan, independently verified coefficient, actual uploaded XY I/Q, and separate characterization of the same gate with uncertainty. A DRAG scan alone remains “门保真度待测”. Leakage improvement requires a separately justified leakage measurement and cannot be inferred from binary IQ or IRB.

The second-batch `sq_drag_scan` generates default π rotations and records `rotationRad=π`. The isolated IRB presently targets X/2 by halving amplitude. Those identities are different. An independently calibrated π diagnostic must not be silently relabeled as an X/2 coefficient calibration. Root chose a new `sq_drag_half_scan` with physical θ=π/2 rows, explicit half-amplitude identity and existing independently accepted `half01` proof. Its zero and candidate λ captures must keep exactly the same duration, sigma, carrier, phase, amplitude, sample rate, buffer, readout context and physical binding.

The final IRB `targetPulseIdentity` must equal the accepted half-scan candidate identity byte-for-byte, including digest. Source π and half calibration records remain separately linked. Reference Cliffords may use the declared pulse family, but the UI must distinguish their full π primitives from the characterized X/2 target. Do not label reference Clifford fidelity as π-gate fidelity.

## Proposed public contract

- Read-only catalog: existing `/api/catalog?executionProfile=science-v3-irb` with either published chip/deployment/resource identity or explicit observed-resource `sourceWorkflowId` and resource identity. No extra execute endpoint.
- Creation: existing workflow POST with `executionProfile: science-v3-irb`, strict policy, one resource, one explicit `manualProcedureId`, bounded `manualParameters`, and server record IDs in `manualScienceReferences`.
- Half-scan roles: `pi01`, `half01`, `anharmonicity`, `readout`. IRB additionally requires `drag`, whose accepted method is exclusively `sq_drag_half_scan`.
- Do not expand the generic `gate_characterization` whitelist into automatic R11 acceptance. In particular, legacy `sq_rb` and full-π `sq_drag_scan` cannot establish corrected-X/2 characterization.
- IRB defaults from the adapter: lengths `[1,4,16,64,128]`, 20 random sequences per length, 2 fresh captures, 4 PRE/POST captures per prepared state, master seed, 1000 bootstrap replicates, target `X/2`. Exact bounded schemas remain adapter-owned. `rb_lengths` needs an integer-array schema; the current scalar UI cannot submit it correctly.
- IRB candidate publication is empty. It measures a frozen gate and must not optimize λ, retune amplitude, or commit its verification seed as calibration. Half-scan publication must be explicitly bound to the half-rotation source identity; agree its coefficient parameter key with the native owner before implementation to prevent confusing the second-batch π coefficient.

## Work packages and failing tests

### 1. Native exact half scan and immutable source identity

Owner: native implementation agent.

- [ ] Add independent half-scan planning in the third-batch directory. Verify the actual compiled waveform, θ, amplitude and target digest; reject old π sources even when λ/shape coincide.
- [ ] Require current independently accepted `half01` and `pi01`; freeze zero-λ and candidate-λ arrays and acquire the candidate in both selection and verification. Do not infer a half calibration merely by dividing a seed amplitude.
- [ ] Require final IRB target equality with the accepted half-scan candidate, not its full-π parent. Mutate each pulse/readout/configuration field independently in rejection tests.
- [ ] Complete real native compilation/SequenceRunner tests with injected hardware only, including full finite campaign budget, stop, unknown cleanup and artifact identities. Publish the third-batch source manifest after all changes.

### 2. Fresh server-resolved dependency graph

Owner: dependency reviewer.

- [ ] Add exact execution roles for both new procedures and the narrow `drag` role. Keep old method roles and stored proof semantics unchanged.
- [ ] Add a realistic source chain that uses accepted controller effect results, real registered file identities and actual independent criteria; verify closure currentness through measure, verify, and human approval.
- [ ] Reject forged flags, full-π replacement, stale selected attempt, modified artifact, changed readout/configuration, unrelated observed-resource fork and old RB evidence. A valid origin/same-binding descendant remains usable.
- [ ] Preserve all source/raw hashes and bounded proof sizes; apply the second-batch capacity fix without weakening authenticity.

### 3. Explicit controller/profile registration and finite parameters

Owner: controller integration agent, after deployment thaw.

Files: `backend/controller.py`, `backend/catalog.py`, `backend/experiment_setup.py`, `backend/server.py`.

- [ ] TDD explicit opt-in catalog/create; normal and six-method catalogs do not acquire IRB capability.
- [ ] Import and trust only the exact new adapter type. `with_binding` must dispatch the IRB policy before its shared V3 pulse policy; never accept arbitrary subclasses.
- [ ] Preserve observed-resource origin profile/route/readout binding and disabled creation. Add the exact type to audited lineage handling only where required, never use the label alone.
- [ ] Make method membership, selected profile, allowed parameter projection and static planner route explicit. Current `_parameters` filters to V3 `BOUNDS` and would silently discard RB fields; current `manual_selection` calls the six-method planner and must not do so for IRB.
- [ ] Add integer-array admission: 5–12 strictly increasing integers in 1–512, no booleans, strings, duplicates, NaN or nested objects. Scalar/enum bounds and the aggregate row/sample/shot limits remain authoritative. Parameter names must stay in `explicitParameterKeys`.
- [ ] Budget IRB as two complete campaigns. Call the adapter's verification builder with `{}`; it changes only master seed by its nonzero modulo-2^32 offset. Assert different circuits/raw PRE and the same target pulse in two effects under one lease/attempt. Reserve both campaigns before dispatch.
- [ ] Reuse fresh proof resolution and exact persisted verify-plan context on human approval. No automatic approval, continuation, parameter changes, or new Agent bypass.

### 4. Versioned scientific quality and publication

Files: `backend/quality.py`, controller integration points. Introduce a separate frozen IRB quality version; do not mutate second-batch workflow gates.

- [ ] Half scan: native accepted analysis plus scan fit/curvature and independent candidate agreement checks, including every capture. Exact thresholds must be supplied by the implemented half-scan analysis, not assumed from the π diagnostic.
- [ ] IRB: native reportable result, minimum R² of the two independent fits ≥ .95; reference drift and conservative upper diagnostic ≤ .1; ≥20 independent sequences per length; ≥2 captures; finite conditional gate and Clifford estimates inside [0,1]. These are reportability gates, not an invented user fidelity target.
- [ ] Persist the unclipped paired-bootstrap interval and uncertainty scope, two fit curves, PRE training/held-out split, POST diagnostics, sequence/operation IDs and exact X/2 pulse digest. Do not hide a failed fit with a scalar “fidelity”.
- [ ] Independent controller verification repeats the entire campaign with fresh seed/PRE/raw data. Test reuse, mismatched seed, altered λ, missing interval, drift, unresolved fits and changed closure at approval.
- [ ] IRB accepts no candidate calibration values. Keep any hardware calibration publication hook closed unless it is explicitly updated to validate exact accepted IRB receipts; inherited old-RB publication is not applicable.

### 5. Catalog-driven UI and separately linked R11 result

Files: `frontend/src/types.ts`, `ScienceExecutionSetup.tsx`, `scienceExecutionDraft.ts`, `ManualExperimentWorkspace.tsx`, `ScienceWorkbench.tsx`, gateway types and dedicated QA files.

- [ ] Add explicit third-batch profile selection and use returned profile/method schemas. Preserve six-method defaults.
- [ ] Implement bounded integer-array editing and labels for RB parameters and half-DRAG source. Do not turn unknown arrays into scalar inputs or silently discard supplied values.
- [ ] List only server-qualified half-scan sources for IRB. Explain missing prerequisite with its actionable experiment and save-record path.
- [ ] Link separate pulse, zero/candidate coefficient scan, selection/verification and gate-characterization records. Display actual uploaded XY I/Q separately from acquired readout I/Q.
- [ ] Show X/2 target identity, estimate, interval/assumptions, PRE/POST checks and currentness. Without a current accepted same-gate IRB link, retain “门保真度待测”. Old π diagnostics remain labeled π diagnostics.
- [ ] R11's amplitude-and-time Rabi provenance must be explicitly accounted for. Current execution roles give π/half evidence; do not claim the full R11 lineage unless both required source records are current and compatible with the actual pulse. If no compatible shape/time calibration exists, state the remaining prerequisite and implement it separately rather than inventing evidence.

### 6. Verification and deployment boundary

- [ ] New controller tests cover explicit registration, arrays, full two-campaign budgeting, one lease/two effects, fresh verification, stale source rejection and empty calibration publication.
- [ ] HTTP temporary-database tests cover catalog/create/run_step boundaries and unchanged legacy/second-batch behavior. They never use production state or devices.
- [ ] Frontend tests cover profile selection, array parsing, same-half-source filtering, disabled capabilities and separated record links.
- [ ] Run native/dependency/controller/frontend regressions, then independent scientific review. Create a distinct third-batch allowlist/baseline/manifest; exclude all unfinished third-batch code from second-batch deployment.
- [ ] Only root performs deployment or actual instrument trials, after an idle/known hardware state. Software tests and synthetic ADC fixtures do not establish physical gate fidelity.

## Explicit remaining implementation risks

The native full 416-row IRB compile trial hit a CPU deadline; an IRB-only equivalent compiler optimization is being verified and must prove waveform identity before use. Source role and half-coefficient parameter contracts are not yet finalized. Existing UI and service records do not yet turn a matching independently accepted IRB result into an R11 link. None of these gaps is closed by this plan.
