# Final third-batch admission snapshot, 2026-11-26

The thirteen-file native source manifest is
`7e8e00b7788de65ae9fe9988325ee08e2ffc947f8981adc57861630ea74f76e9`.
Both methods are conditionally available after independent scientific review and
controller/quality contract checks. `build_irb_profile` still creates a disabled
profile. This is software delivery, not a successful physical calibration or a
measured gate-fidelity result.

The added `timing.py` authenticates an explicit `rabi_time` role using a versioned
copy of the earlier immutable receipt checks, specialized to the legacy DC
policy. It does not alias the record as f01 or pi01 and does not widen the earlier
six-method policy. It checks both native operations and the exact recorded time
protocol, raw hashes, configuration, route, locks and physical working point.

Native fit frequency and model standard error are retained per repeat. The
continuous selection duration, its historical 0.5 ns committed value, the new
0.25 ns window and its at-most-0.125 ns quantization error remain distinct fields.
The new window does not assert a calibrated Gaussian/DRAG rotation. Exact shaped
pi and half-pi sources retain that responsibility. Half-DRAG requires the same
amplitude record as pi01 and an authenticated timing migration. IRB verifies that
both accepted half-DRAG native receipts contain the same lineage and that the
complete current ancestor proof reproduces it.

After these changes, the following command passed 28 outer test entries in
2.263 seconds, exit 0. Numeric delegation executes all four native numeric tests.

```powershell
& D:/Python313/python.exe -B -m unittest tests.test_science_v3_irb_timing tests.test_science_v3_irb tests.test_science_v3_irb_analysis tests.test_science_irb_quality tests.test_science_irb_controller -q
```

The nine timing tests use explicit temporary receipt fixtures. They cover
continuous/committed/window identity, the distinct quantization paths, changed
frequency/readout/route/raw data, forged duration, missing uncertainty, wrong
waveform policy, same amplitude record, double-receipt ancestry and actual
adapter-plan to worker-admission reauthentication. The controller tests exercise
the actual trusted adapter type and lifecycle with clearly injected source or
transport boundaries; those substitutions grant no physical eligibility.

Final source-closure native regression passed three actual native tests in
51.891 seconds: half-DRAG 92-row selection and 96-row independent verification,
cancellation preserving the fresh block and cleaning owned locks, and failed PRE
preventing branch uploads. The earlier full 416-row/eight-native-contract suite
is preserved in `acceptance-1126.md`; compiler, numeric IRB analysis, native pulse
mapping and acquisition behavior did not change in the timing extension.

Logs: `reports/upgrade-1125/third-timing-final-1126.log` and
`reports/upgrade-1125/third-timing-native-subset-1126.log`.
`verify_sources` passed again at the final thirteen-file manifest. All source
hashes for the earlier frozen native and six-method closures remain unchanged.

The independent reviewer separately reran the timing tests, verified source
closure, and checked the timing protocol against an actual legacy ArcLight
61-point plan. The controller owner separately verified positive numerical
receipts and malformed receipt/lineage rejection. Publishing and any physical
execution remain controlled by the parent task and existing controller rules.
