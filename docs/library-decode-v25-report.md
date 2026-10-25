# V25: same-executable mode diagnostic

The x86 BMI legacy gain survives a same-executable/shared-workspace comparison:
**+6.35% paired median**. Portable initialized still loses **3.19%**, even though
its algorithms and normalized entry/outlined-closure streams agree. One process
and shared buffers do not remove that observation. **Production remains v22.**
This is a diagnostic, not a candidate promotion or new independent evaluation.

## Construction and scope

The [plan](library-decode-v25-plan.md) is fixed before collection. The generator
copies baseline `606d83c` core source into an isolated crate and adds diagnostic
templates there. The original batch stays intact. V24's archived batch function
is added beside it: true for candidate legacy, false for candidate initialized.
The copied block/token drivers differ only in selected batch function. The
generated core remains no_std, dependency-free and forbids unsafe. Production
crate source/manifests are unchanged.

Every packet is one process. All modes share one DynamicTables workspace,
input slice and output Vec. Records verify constant workspace/input/output
addresses across all arms in that process. A/A arms literally use the same
function pointer; A/B uses the corresponding old/new pointers. Entry wrappers
are non-inlined; the templates request inlining for driver/token/batch helpers.
Portable legacy and initialized use ordinary entries. Checked x86 wrappers add
BMI1/BMI2/LZCNT/POPCNT for legacy. Unsafe blocks are confined to calls through
the checked function-pointer list in the binary; there are no unsafe core or
memory operations.

Rust 1.88 opt-level 3, Apple M5/macOS arm64 and Intel i7-8700/Linux x86-64.
Linux preflights/workers use CPU 1; macOS scheduling is not pinned. Both hosts
compile identical generated source. Inputs are the unchanged four-file v11
development pool, three level-6 encoder lineages, raw only. Exact packets are
bound to v22 ARM / v24 x86 receipts; no encoder is timed. Initialized diagnostics
exclude sub-8-KiB OTel. Forced legacy on larger portable inputs is diagnostic
rather than the v22 public API's normal routing.

Eight sessions per backend/packet, A/A and A/B pairs, >=100 ms per arm, batches
targeting 8 MiB decoded and an untimed warm batch before each arm. Backend order
rotates; pair and arm orders form balanced factors over eight sessions. Input,
allocation preparation, output comparison and stdout are outside the timer.
Every timed output is verified. All observations are retained without repeats.

## Results

Percentages are `left_ns / right_ns - 1`; A/B right is candidate, so positive
means faster. There are **1728 timed observations**: 672 ARM and 1056 x86.

| Host / diagnostic entry | A/A paired | A/B paired |
|---|---:|---:|
| ARM portable legacy | -0.04% | -0.04% |
| ARM portable initialized | +0.03% | -1.15% |
| x86 portable legacy | +0.02% | +2.22% |
| x86 portable initialized | +0.14% | -3.19% |
| x86 BMI legacy | +0.07% | +6.35% |

BMI legacy is positive on every file: Go +7.67%, Inter +4.98%, OTel +2.62%,
Vega +8.86%. Its session medians range +4.03%..+7.01%; left-first/right-first
medians are +6.44%/+6.35%. This is a consistent signal in this probe.

X86 initialized file medians are Go -3.80%, Inter -2.09%, Vega -3.93%; every
session median is negative (-4.09%..-2.12%). Order splits are -2.95%/-3.74%.
The regression is not removed by sharing the executable/workspace/output.
These results do not identify which remaining code/callee/layout effects cause it.

ARM initialized is less clear: Go -2.32%, Inter -0.02%, Vega -0.65%. Its A/A
order splits are +1.12%/-0.66%, and one session's A/A median is +2.31%, beyond
the plan's 2% noise boundary. This instability is retained and reported; no
session is discarded or repeated. Do not treat the -1.15% aggregate as a
precise portable slowdown. Other A/A aggregates are close to zero; all per-file,
per-session and order splits remain in the receipt.

## Recorded entry points and callees

Post-collection x86 inspection maps all six observed entry pointers to nm
symbols using a common PIE load bias. Disassembly is bound to the timed binary.
The ordinary legacy entry grows from 1295 to 1367 normalized instructions, BMI
legacy from 1265 to 1295; both streams differ. Static counts are not retired
work or a causal performance budget.

The two initialized entry wrappers have only **47 normalized instructions**
each. They call different `blocks_initialized` closure instantiations. Those
direct callees each have **1332 normalized instructions**, also equal after
address/RIP location and Rust-hash normalization. The complete raw output and
actual distinct call targets are retained. Their locations differ; normalization
does not prove equality of all callees, relocation targets, data, predictor/cache
state or timings. This is precisely why a matching wrapper/body alone cannot
serve as a performance proof. No cause is established here.

## Validation and replay

All 34 packet/fixture preflights pass, totalling **149300 mode/state comparisons**
(59720 ARM / 89580 x86). Each compares internal result, bit cursor and partial
prefix with the canonical scalar driver, then public output/error behavior.
Stored, fixed, dynamic, mixed-block and invalid-initial-distance fixtures join
the exact corpus packets; checks vary limits/truncations and poison old output.
BMI entries are checked only where all required features are available.

Both generated probes pass all-target clippy. Tests regenerate the exact source,
compile the isolated worker and exercise scalar correspondence, empty input and
wrong expected bytes failing before timing. Evidence tests reject lost/unbalanced
arms, different workspaces/executables, changed A/A entry addresses, missing
preflights and assembly mismatches. This is finite checking, not a new Lean
theorem. Production source remains byte-for-byte the pinned baseline, so v22's
prior verification/performance boundary remains unchanged.

The [receipt](../scripts/reports/library-decode-v25-same-executable.json.gz)
contains generated sources/recipe bindings, historical packet pins, full rows,
original worker output, order/address evidence, compiler/binary hashes, x86
entry/callee disassembly and analyses. The checker verifies shared addresses,
same-pointer controls, source transformations, timing/order rosters, packet
bindings and all summaries. No upstream bodies are embedded. Checks run in CI.

```sh
python3 scripts/archive_v25_same_executable.py --check
python3 scripts/test_library_v25.py
```

The BMI signal warrants further isolated work, but these instrumented callers
do not establish a production-safe way to keep it. V24's rejection still stands.
Any next change must preserve the existing initialized implementation and pass
the complete production worker gates; this diagnostic cannot override them.
