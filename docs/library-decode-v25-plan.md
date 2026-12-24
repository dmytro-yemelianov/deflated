# V25: same-executable mode diagnostic

Baseline `606d83c` retains v22 production source. V24's const-policy raw screen
gained 4.81% accelerator and lost 3.61% core, despite equal normalized bodies
of its initialized driver. Investigate before another production candidate.
This is a diagnostic, with no performance promotion or independent release
claim. All prior independent corpora remain spent.

Generate an isolated probe crate from the pinned baseline core and v24's frozen
batch function. Add diagnostic-only templates in that generated copy; leave
production crate source/manifests unchanged. Both kernels use the same table
types, one DynamicTables workspace, input slice and output Vec in a process.
Copy the baseline block/token drivers and parameterize only batch selection:
old uses the original batch, new uses v24 const true for legacy and false for
initialized storage. Preserve canonical results/cursors/errors/limits. This
instrumentation changes callers/code generation; it is not a release adapter.

Compile one executable per host, Rust 1.88 release opt-level 3. Entry wrappers
are non-inlined; driver/token/batch helpers inline inside them. Portable legacy
and portable initialized use ordinary features. On x86 supporting all four
features, legacy BMI1/BMI2/LZCNT/POPCNT wrappers use the production feature set;
unsafe diagnostic calls go through a checked function-pointer list in the probe
binary; BMI entries are inserted only after feature checks. The generated no_std
core still forbids unsafe and has zero dependencies.

Use only the four unchanged v11 development files and three pinned level-6
encoder lineages, raw only. Include all files for legacy; initialized diagnostics
require output >=8192 and compressed input >=64 (exclude OTel). Native references
encode only; this study does not time them, gzip, allocation/fresh APIs or holdouts.

Each packet is one process containing all applicable entry functions. Compare
A/A (old/alias, literally the same function pointer) and A/B (old/new), using
the same workspace and output for every arm. Prepare input/expected output and
prewarm table/buffer allocations outside timing. Eight sessions, each arm >=100
ms, batches targeting 8 MiB decoded, one untimed batch before every arm. Rotate
backend order, pair order and arm order deterministically; pair/arm factors
balance over eight sessions. Log actual order, function/input/output/workspace
addresses, iterations, duration and output verification. Pin Linux to CPU 1.
Do not compile or fuzz concurrently with timings on the same host.

Keep every observation. Report paired old_ns/new_ns - 1 medians, per-file and
per-session results, A/A controls and order splits. Controls outside +/-2% are
reported as instability, not silently rerun or used to select data. No diagnostic
gain overrides v24's failed production gate. Same-executable/shared-buffer setup
reduces cross-process confounds but does not remove function placement, callees,
predictor/cache state, frequency or compiler effects. Do not claim causality.

Before timing, compare both kernels/drivers with the canonical scalar driver on
valid/mixed/stored/dynamic/fixed, stale output, limits, truncations and bad initial
distances. Validate BMI wrappers too where available. Add meaningful generator,
worker-contract and receipt integrity tests. Archive generated source hashes,
compiler/binary/packet bindings, full rows, order/address evidence and logs.
Confirm production source remains identical to baseline. No publication or
packaging action is part of this diagnostic.
