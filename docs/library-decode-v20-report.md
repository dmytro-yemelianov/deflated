# V20: current x86 profiles and rejected distance-path changes

V20 profiles the retained v18 decoder and tests two changes to its distance
dependency chain. **Neither meets the declared raw speed gate. Production
Rust source is restored exactly to `8e4ba6c` / decoder `ae416b9`.** V18's
independent ARM result remains the latest independent evidence. No new
independent body was acquired or used for tuning.

## Profile protocol and build boundary

Intel i7-8700/Linux, Rust 1.88.0 release, CPU 1, raw Python-zlib level-6 Go
and Inter packets from the unchanged v11 development pool. Twenty profiles
cover stock core/accelerator cycles, line-table core/accelerator cycles,
precise retired branch misses and L1 load misses, plus native-reference
cycles. Each run uses the same packet across implementations, a batched
reused-state/output loop lasting >=3 seconds, and an exact output check.
The native workers remain pinned zlib-ng 2.3.3 and libdeflate 1.26.

There are 184,099 cycle samples across twelve cycle records. Precise-event
records contain only 331–365 branch samples and 306–1,139 L1-miss samples;
their shares are descriptive and have material sampling uncertainty.
Requested frequency is 4,999 Hz; actual retained sample counts are reported,
without assuming that the requested frequency was realized for every event.

Adding line tables changes code generation. Core's raw `decode_reusing`
function grows from 1,404 to 1,427 instructions. A three-session paired
control over all four development files shows line-build raw medians +2.40%
core / +2.97% accelerator; gzip is +2.10% / -0.84%. Those differences are as
large as a candidate promotion threshold. Therefore source-category shares
below describe the **line build**, not exact costs of the stock release.
Stock profiles retain actual release PCs/functions and corroborate where
the hot path lives. Both sets of instruction streams and hashes are retained.

V24 clarification: the static counts labeled instructions here use the legacy
objdump normalizer, which retains opcode/relocation bytes and may include
bytes-only continuation rows. Treat them as listing-row counts, rather than
exact instruction counts or mnemonic-only identity. V24 adds a separate
mnemonic comparison. Historical receipt data and timing verdicts are unchanged;
this does not affect hardware retired-instruction counters.

Source maps use the current frozen `block.rs` and `decode_table.rs` hashes,
not v13's old line ranges. Every PC is translated from its recorded mmap and
ELF LOAD segment; all sampled PCs, inline chains and raw perf script records
are retained. The archive checker replays translations and exclusive category
counts. Source attribution is build-specific sampling, not a causal budget.

## What the current profiles show

In stock release, the raw decoder function accounts for 91.84%/87.80% of all
core Go/Inter cycle samples. The runtime BMI path accounts for 91.10%/85.12%
in the accelerator. The native Go profiles put 95.26% in libdeflate's
`deflate_decompress_bmi2` and 93.59% in zlib-ng's `inflate_fast_avx2`.

Exclusive shares of the Rust **line-build binary's** cycle samples:

| Category | Core Go | Core Inter | Accelerator Go | Accelerator Inter |
|---|---:|---:|---:|---:|
| Word match copy | 19.5% | 11.7% | 23.8% | 11.9% |
| Literal path | 15.1% | 22.5% | 13.9% | 21.8% |
| Root lookup | 13.3% | 13.3% | 11.4% | 10.3% |
| Match-value + action-field extraction | 22.2% | 16.4% | 15.1% | 11.7% |
| Refill | 8.4% | 11.0% | 7.7% | 10.4% |

The precise-event profiles change the emphasis of the older v13 attribution:

- **54–65% of L1-load-miss samples land in word match copying**, and 30–35%
  at root lookups. History reads are now the larger sampled source of misses.
- Literal/match dispatch plus literal-group exits account for about **79–95%
  of branch-miss samples**. The old conditional-refill branch is already gone.
- The distance sequence still has a pointer/lookup/value dependency before
  its history address becomes available. In the core line build it includes
  a spilled table-object pointer, its root-pointer load, the entry load and
  mask/shift/base extraction. The same dependency is visible in stock code.

These observations justify testing a shorter distance chain. They do not
establish how many cycles any individual load, branch or source line costs.
The profiles are raw-only and cover two inputs from one encoder lineage.

## Candidate 1: precomputed distance masks

Keep ordinary u32 actions in the low word and precompute their bounded bit
mask in the high word of a u64 distance entry. The bulk lookup returns the
ordinary action and distance value from one load. Literal/length and
code-length roots stay u32; ARM keeps the narrow distance entry. The x86
distance root grows from two to four KiB. No new hot branch, CPU feature,
runtime dependency or unsafe operation is added.

Baseline and candidate are built in the **same checkout and target directory**
with identical flags; baseline binaries are saved before applying the patch.
The single-candidate screen was strengthened to the existing runner's full
five-session matrix before inspecting its timings: both implementations,
four-file and thirteen-case pools, three encoders at level 6, raw/gzip,
batched clocks >=50 ms. Every packet passes the controller's exact-byte and
rejection contracts before timing. Two-session identical-worker controls
have raw/gzip medians -0.03%/-0.11% (real) and -0.45%/+0.18% (small).

Percentages are `baseline_ns / candidate_ns - 1`, positive faster:

| x86 implementation | Real raw | Real gzip | Small raw | Small gzip |
|---|---:|---:|---:|---:|
| Core | +0.70% | +1.86% | +0.82% | +1.04% |
| Accelerator | -1.24% | -1.78% | -0.81% | -1.35% |

Core raw pooled throughput regresses about 1.6%; accelerator about 2.0%.
Both fail the rule: raw paired median >=+2%, or pooled >=+3% with a positive
paired median. Separate complete instruction/cycle screens show only a
1.36% baseline/candidate raw instruction ratio improvement for bulk core;
accelerator is essentially unchanged. The added root footprint and code
generation do not yield a qualifying wall-time improvement. The source,
tests, hashes and all observations are retained as a rejected patch.

## Candidate 2: borrow the distance root once

Restore narrow entries. Expose an immutable root slice and borrow it once
before each batch, preserving the original actions, bounds and scalar
fallback. The nine-line production diff changes the compiled loop: the
dynamic-distance sequence loses one dependent pointer load. Unlike v12's
ARM table-view screen, it is not instruction-identical on current x86.

Hot-function instruction counts are 1,404→1,415 core and 1,165→1,170
accelerator: fewer dependent loads do not imply a smaller whole function.
The comparison is recorded before timing. Three rotated >=50 ms sessions
on the same four-file pool produce:

| x86 implementation | Raw paired | Raw pooled | Gzip paired |
|---|---:|---:|---:|
| Core | +0.47% | +1.37% | +1.47% |
| Accelerator | +1.64% | +1.36% | +2.29% |

Both remain below the unchanged raw threshold. No ARM timing, small-pool
timing or further promotion was performed for this candidate. Gzip gains
alone do not clear the declared raw gate. The root-view patch is restored.

## Correctness, evidence and remaining work

Both candidates pass core correspondence tests on ARM and x86. The wide
candidate additionally checks every length/distance extra value, canonical
prefixes, scalar error cursors, reserved entries and clearing/reuse after
invalid rebuilds. Its ARM run passes the full 20,197 Rust/Lean/zlib streams,
1,654 framing checks, 232 default and 236 all-feature workspace tests and
all-feature clippy. These are finite tests, not a new refinement proof.

After restoration the original 231 workspace tests, formatting and
all-feature clippy pass. Production source matches v18 exactly. Bounded
fuzzing and ARM performance finals were not run for rejected candidates;
the retained v18 source already has its recorded fuzz/differential gates.

The self-contained receipt retains all twenty profiles and raw sample
records, source maps, line controls, assembly comparisons, six masked-entry
timing matrices, four full counter screens, both root-view matrices, patches,
source/binary hashes, host data and validation logs. Upstream bodies and
large binary/perf.data files remain private build artifacts. Integrity tests
reject lost profiles/PCs, mislabeled events, line/stock binary substitution,
missing counters and altered instruction comparisons. These checks are in CI.

```sh
python3 scripts/archive_v20_profile.py --check
python3 scripts/test_v20_profile.py
```

The next structural investigation should account for history-load latency
and literal/match exits together. The rejected mask and borrowed-root changes
shorten local work but do not establish a useful bulk win. No new performance
claim is made against independent data or across other architectures.
