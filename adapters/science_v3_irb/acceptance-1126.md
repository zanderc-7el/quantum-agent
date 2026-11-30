# Native third-batch delivery snapshot, 2026-11-26 02:46 CST

Historical snapshot before the separately authorized timing-source migration.
The later `acceptance-timing-1126.md` supersedes its admission status and source
manifest; its full 416-row native test evidence remains unchanged.

Status: native implementation and software verification complete for the two
methods in this snapshot. Profile execution is disabled; method capabilities
remain unavailable pending the separately owned controller integration and
complete prerequisite-lineage review. No real hardware measurement or achieved
gate fidelity is claimed.

## Frozen source identity

The twelve-file third source manifest SHA-256 is
`3ce0e3b0bb386e9a0a0ddb72fb65024ba3f484dbeb1f13e90e5d8a298edf9440`.
`verify_sources` independently passed after the final tests and resolves:

| Closure | Files | SHA-256 |
| --- | ---: | --- |
| Original runtime | 99 | `1531ee2cd78774e6c6a5e089be54c3f35a98d8c0fdf03aa0547169106527a322` |
| Configurable runtime and bridge | 108 | `62a0870c30edec3432613f645c4de7e063e1132ba510b71f7a71fd431ed83f2a` |
| Offline science compiler | 6 | `7ad82b2b016481fde5bbec5d1e5f87276f254b863ac82bd5d5fbcaf0c740cb41` |
| Six-method V3 | 8 | `16e986e45cb0a227ae2314d474767a9f55a81838cb78544f982fb65ef30af62c` |

No earlier production Python source was modified for this third-batch snapshot.
The independent reviewer verified this source closure and reported no remaining
native physics blocker at this snapshot. Controller positive receipt tests and
deployment approval are separate responsibilities.

## Actual verification

`D:/Python313/python.exe -B -m unittest tests.test_science_v3_irb tests.test_science_v3_irb_analysis tests.test_science_v3_irb_native -v`
completed successfully: 9 outer test entries, 271.091 seconds, exit 0. The outer
entries comprise 7 pure contracts, a delegate running 4 numeric contracts, and a
delegate running 8 native contracts. Delegation uses the approved existing
Python312 environment; these numeric/native checks are executed, not skipped.

Log: `reports/upgrade-1125/third-native-final-1126.log`, SHA-256
`3c90dbe288774ef0f52a624810d484bdb19dd9d506f11840af577a7c3b4202e9`.

The native contracts include 416 actual native-compiled IRB rows, 832 fresh
synthetic ADC blocks through SequenceRunner, and 832 successful guarded waveform
uploads to the explicit test hardware fixture. Other contracts cover actual
92-row half-DRAG selection and 96-row independent verification, raw preservation
on stop, retained locks after cleanup failure, failed PRE stopping before branch
uploads, independent seeds and byte-identical compilation versus the earlier
segmented compiler. Networking and native instrument access are blocked.

The public isolated `plan_native` API also completed in 1.806 seconds, using its
actual fixed worker. The default fixture plan has 416 rows, 207,168,000 samples,
83,200 shots and 40,248 primitive tokens. It stays within the unreduced operation
budgets. Its sequence manifest is
`216f6793e9fe4a17e978ff775b6bef693546b3d8fa016f0dae45f76a3e1ea3d1`.
Log: `reports/upgrade-1125/third-native-planner-smoke-1126.log`.

## Independent quality fixture

`data/test_fixtures/science_irb_quality_1126.json` contains the full native numeric
analysis of explicitly synthetic data, with `dataKind=fixture`,
`hardwareConnected=false` and `physicalAcceptanceEligible=false`. The separately
implemented API quality checker returns no consistency reasons for this positive
fixture. Its native analysis, PRE/POST, curves, bootstrap intervals, pulse
identity and synthetic dependency closure are available for mutation/rejection
tests. It is never a measurement or calibration record.

Fixture SHA-256:
`36cc980e218f0a43505ec2a4cda92667bb3a0ffd47b2fb69c71cb7bd7ae395a1`.
Reproducible helper: `tests/test_science_v3_irb_fixture.py`.

## Remaining admission work

R11's amplitude/time Rabi lineage remains explicitly under joint review. The
current exact shape-pi and half-pi sources establish actual pulse rotations. A
legacy DC duration scan can only be a separately labeled working-point/time-window
source, not an assertion that it calibrated Gaussian or DRAG rotations. Its
continuous fitted duration also requires an explicit, reviewed 0.25 ns grid
quantization policy before becoming a compiled-duration source. This snapshot
does not silently admit that role or declare the complete physical R11 accepted.

The initial source proof, schema, controller lease/attempt lifecycle, independent
quality admission and UI integration must pass their separately owned tests
before availability changes. Real acquisition and user acceptance remain future
actions under the controller's existing authorization and lease rules.
