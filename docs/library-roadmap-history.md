> Historical snapshot captured on 2026-10-25, before the optimization audit.
> Its proposed next steps are superseded by [the current roadmap](library-roadmap.md).
> Retained for experiment chronology and reproduction.

# Library development: DEFLATE / GZIP

Restarted 2026-10-14 by the maintainer. The first product target is **fast
whole-buffer decompression with an ergonomic Rust API**, compared directly with
zlib-ng and libdeflate. Compression remains available; the cancelled encoder
and DSC1 campaigns are not resumed by this scope.

## Release contract

- Keep raw DEFLATE and gzip interoperability, deterministic errors, explicit
  output limits, and the documented verification boundary.
- Keep `no_std` + `alloc`, zero runtime dependencies and no unsafe code in the
  portable core. No native codec is linked into the library.
- Provide allocating convenience calls and reusable output buffers, with
  explicit consumption and member boundaries. Preserve existing raw suffix
  and gzip concatenation behavior.
- Judge speed against the **same compressed packets**, including state/output
  allocation and native gzip checksums. Evaluate reuse separately for every
  implementation; never compare our reused state against fresh native state.
- A competitive release requires a declared useful workload on which we match
  or beat both references, independent validation beyond tuning inputs, and
  documented tradeoffs on the other workloads. The initial diagnostic does
  not satisfy that release gate.

## Current implementation

`inflate_into` returns consumed/written byte counts and reuses a `Vec`.
`gunzip_into` reuses the first member's output, isolates later member history,
and clears output on failure. The existing wrappers delegate to these paths.
Errors implement the standard Rust error interfaces without adding dependencies.
Fixed Huffman tables are immutable shared tables; CRC32 processes sixteen bytes
per iteration. A proposed wide-load bit reader was slower in diagnostic runs
and was removed. The next iteration adds bounded lookahead for an entire
Huffman/LZ77 token, with exact scalar fallback on misses/short input. See the
[bulk decoder report](library-decode-v2-report.md). The third iteration retains
unused lookahead bits across tokens; its
[real-file diagnostic](library-decode-v3-report.md) includes pinned historical
training sources and per-file tradeoffs. Overflow handling for
skipped-past-end readers was retained.

The fourth iteration grows dynamic Huffman tables through contiguous prefix
copies, constructs the owned lookup buffer in the builder, and uses a bounded
316-byte temporary array for dynamic code lengths. Public Huffman construction
also rejects overflowing counts and unrepresentable symbol indices. See the
[table-construction report](library-decode-v4-report.md). The fifth iteration adds
`Decompressor`, retaining checked dynamic-table allocations and gzip scratch
storage across independent streams. `release_buffers()` releases that working
memory. The [reusable decoder report](library-decode-v5-report.md) compares
fresh calls and state/output reuse separately against both native libraries.
No decoder history crosses calls, including after errors.

The [native source/AST and profile audit](native-decode-audit.md) now ties the
remaining gap to short match copying, per-token bit/output bookkeeping and gzip
CRC. It includes build-specific Clang ASTs, exact-worker profiles, token counts
and isolated CRC measurements. The following
[implementation report](library-decode-v6-report.md) applies those findings:
initialized output batches, fixed-size short copies, packed actions, specialized
table roots and wider portable CRC. Tiny fixed blocks retain the compact decoder.
The [v7 follow-up](library-decode-v7-report.md) profiles that implementation and
loads the next Huffman action before copying a match. Two initial word copies
remove the copy loop for lengths up to sixteen. Paired measurements improve raw
throughput by about 9%; the six-file pool still trails both native references.
The [v8 follow-up](library-decode-v8-report.md) then adapts the native loop's
total-bit actions, groups of literals and byte-cursor bit-buffer refill together.
Raw throughput improves another 19–22% and exceeds pinned zlib-ng by about 7%
on this arm64 development pool. Libdeflate remains 43–45% faster raw, and both
native gzip implementations remain faster. This does not satisfy the independent
evaluation or both-reference release gates.

The [v9 copy follow-up](library-decode-v9-report.md) combines a checked relative
copy region, five initial word copies and a separate small-distance helper.
The final ARM64 continuation is unrolled by LLVM; the whole token function is
smaller than v8. Paired real-pool throughput improves another 4% raw and 3.4%
gzip. The expanded synthetic pool is effectively unchanged, with CSV and tiny
gzip regressions documented. This is still an incremental development result.

The [v10 gzip follow-up](library-decode-v10-report.md) consumes valid headers
without allocating discarded metadata and computes header CRC only for FHCRC.
Malformed/unaligned headers preserve the public parser's exact fallback state.
Short gzip latency improves 28–35%, optional-header examples improve further,
and paired bulk raw throughput regresses about 1%. A dedicated header benchmark
and public-parser differential fuzz target retain that tradeoff and validation.
The [fresh v10 runtime profiles](library-decode-v10-profile.md) expose material
per-call timer overhead on tiny inputs. Batch clock reads consistently across
Rust/native workers before further decoder-only latency claims; prior tiny
results describe instrumented workers. Bulk profiles still prioritize CRC,
token lookup/extraction/copy, and small-stream table/header preparation.

The [v11 CRC backend report](library-decode-v11-crc-accelerator.md) adds the
optional `deflate-accel` crate. It preserves the portable core and routes GZIP
payload checksums through `crc32fast`; in a four-file reused-state diagnostic,
this improved GZIP throughput by 24.5% over the rebuilt core and edged
zlib-ng, while libdeflate stayed ahead. Tiny CRCs can favor the portable path.
Cross-architecture and independent-corpus measurements remain open.

The historical receipt audit now checks the old core against its pinned Git
revision, rather than requiring the current library to equal the old control.
CI fetches that history. Old source hashes and measurement receipts are unchanged.
The historical `new_methods_rust_build.py` must still run from its pinned source
checkout when reconstructing that study; it intentionally rejects current code.

## Next milestones

1. **Decompression foundation:** reusable buffers, native reference harness,
   fixed-table and CRC improvements, correctness and fuzz gates. Implemented;
   measurements are recorded in the [diagnostic report](library-decode-report.md).
2. **Bulk decoder:** a first token lookahead implementation and profile are
   complete, with scalar state-equivalence tests and an expanded synthetic
   check. Bit buffering and a first real-file diagnostic are now implemented;
   two further literal/copy specializations were screened and rejected. Dynamic
   table construction and temporary header storage have also been improved.
   Reusable decoder state and fair native state/output reuse comparisons are
   implemented. Remaining decode/checksum costs have now been profiled against
   the compiled native paths. Bounded output batches, packed entries and
   specialized roots are implemented and measured. Next-action lookahead and
   unrolled short copies are also implemented and measured. Native-style action
   counters, literal grouping and byte-cursor refill are now measured together.
   Copy-region checks and small-distance call-state overhead have now also been
   screened and reduced. Gzip header consumption without metadata allocation is
   implemented and measured. An optional CRC backend is implemented and
   measured on the current arm64 host. A [v12 hot-loop screen](library-decode-v12-report.md)
   rejected three safe match-path reshapings (no paired improvement; one
   compiled identically). [v13 x86-64 counters](library-decode-v13-x86-counters.md)
   attribute the libdeflate gap mainly to instructions per token, then to
   mispredicts at refill and literal exits and to L1D misses at the 16 KiB
   literal/length table. The [v14 candidates](library-decode-v14-report.md)
   (11-bit root with subtables, branch-free refill, BMI2 dispatch in
   `deflate-accel`) were kept: final raw paired medians are +7.0%/+8.7% on
   arm64 and +19.2%/+23.2% on x86-64 (core/accelerator), where the core now
   matches zlib-ng. [v15](library-decode-v15-report.md) adds a batched
   small-input timer and fused code-length decoding (small-input paired
   medians +6.0% raw / +5.1% gzip, dynamic 100 B–1 KiB +9–17%); a `peek_bits`
   fast path and a wide-counter `prepare` were rejected. Next investigate table
   construction for small dynamic blocks, the remaining large-input decode gap,
   small-input behavior on x86-64, and allocator/peak-memory costs.
   Evaluate whether the optional package boundary should cover more backends.
   Each change must
   preserve exact errors/limits or document an approved
   contract change. Keep scalar/table correspondence tests and Lean differentials.
   The [v19 x86 screen](library-decode-v19-report.md) rejects paired literal
   actions, an explicit pair branch, short-length extraction and short-copy
   exits. Some variants retire fewer instructions but add branch misses and
   fail the raw timing gate. Production remains the v18 implementation.
   The [v20 current profile](library-decode-v20-report.md) samples stock and
   line-table v18 workers separately. Most L1-miss samples now land in history
   copying; literal/match exits dominate branch misses. Precomputed distance
   masks and a borrowed distance root shorten local work but miss the raw
   promotion threshold. Production remains v18; subsequent work needs to
   address these memory and control dependencies together.
   The [v21 output-reuse screen](library-decode-v21-report.md) separates logical
   output from initialized storage. A core raw gain fails the accelerator guard;
   exposing the full initialized region regresses both backends. Both changes
   are removed. Public stale-output correspondence tests and persistent-output
   fuzz targets are retained; v18 remains production.
   The [v22 isolated raw path](library-decode-v22-report.md) retains initialized
   output reuse in a separate portable driver. Five-session real-file raw
   paired medians improve 6.9% on x86 and 1.1% on ARM; accelerator, fresh and
   overall small-input guards pass. Tiny x86 reused gzip calls still regress
   by about 5–6 ns, and linked reusable-core code grows. This supersedes v18
   in production; the independent evidence below remains specific to v18.
   The [v23 literal fall-through screen](library-decode-v23-report.md) improves
   x86 accelerator raw by 6.2% but regresses core raw by 7.4%. It is removed;
   fewer retired branches do not override the cross-backend wall-time guard.
   Specializing legacy batches separately from initialized-output batches is
   an unmeasured follow-up; production stays v22.
   The [v24 private const-policy screen](library-decode-v24-report.md) tests that
   follow-up. Accelerator raw improves 4.8%, core raw regresses 3.6%, and the
   change is removed. Equal normalized initialized-driver instruction streams
   do not establish equal whole-worker timing. A same-executable diagnostic is
   the next measurement target before more kernel/layout changes.
   The [v25 same-executable probe](library-decode-v25-report.md) completes that
   diagnostic with shared workspace/output, same-pointer controls and balanced
   mode order. BMI legacy gains 6.35%, initialized loses 3.19% on x86. Matching
   normalized entries and their outlined callees do not settle the cause. ARM
   initialized controls show order/session instability. Production remains v22;
   diagnostic percentages do not replace production acceptance gates.
   The [v26 dedicated legacy helper](library-decode-v26-report.md) preserves the
   original kernel and source positions but fails core protection (+6.25% x86
   accelerator raw / -3.75% core raw). It is removed. A separate implementation
   owned by the optional accelerator crate, with byte-identical default core
   workers, is the next isolation boundary.
   The [v27 accelerator-owned diagnostic](library-decode-v27-report.md) tests
   that boundary: core-only worker bytes remain unchanged. Copying alone loses
   2.59% raw; copy plus fall-through gains 3.97% paired / 2.61% pooled x86 raw,
   with +0.27% gzip paired. Production stays v22. The copy adds 1370 private
   runtime lines, ~33 KiB linked text and a separate lazy table cache. Next
   assess those costs, then run ARM/small/fresh/final and full correctness gates
   before retention. This three-variant diagnostic does not prove statistical
   synergy or extend independent qualification.
3. **Independent release evaluation:** licensed application corpora, varied
   encoder levels and block types, malformed data, tiny through multi-MiB inputs,
   both arm64 and x86-64. Measure first call, warm fresh calls, reuse, peak memory
   and linked size. Freeze candidates before independent evaluation; include
   uncertainty and per-file regressions, not only aggregate throughput.
   The first preregistered evaluation ([v16](library-decode-v16-holdout-report.md))
   froze `2222a1d` and used the pinned validation partition on arm64 and x86-64.
   No workload met the both-references rule: libdeflate led every cell.
   `deflate-accel` beat zlib-ng on most arm64 bands, and the portable core beat
   it only on arm64 raw. Malformed-input agreement with zlib was complete. The
   test partition was reserved for the release decision. That study left Linux
   peak RSS (its method was invalid there) and decoder-only linked size open.
   The [v17 completion](library-decode-v17-report.md) improves core development
   paired medians by 11.9% raw / 33.6% gzip on arm64 and 8.0% / 13.1% on x86-64;
   the x86 accelerator bulk-raw path is approximately unchanged. Small-case
   and individual-file regressions are reported. Default/all-feature tests,
   Lean differentials and bounded ARM/x86 fuzzing pass. The
   [reserved-test protocol](library-release-preregistration.md) fixes the next
   independent evaluation before test-body acquisition. Linux peak RSS now
   uses tested direct-child accounting rather than the v16 fork artifact.
   The [final reserved-test evaluation](library-release-evaluation.md) freezes
   `4ac77c2` and completes both contexts on both hosts: 33,120 observations,
   2,484 malformed mutations without disagreements, corrected RSS and linked
   decoder increments. No cell meets the both-reference performance rule.
   The test partition is now spent; subsequent tuning needs new independent
   release data. Remaining algorithmic targets are small dynamic-table setup
   and the x86 bulk loop, including multi-literal actions.
   The [v18 header cache](library-decode-v18-report.md) improves small core
   development medians by 6.4% raw / 6.3% gzip on arm64 and 3.0% / 3.5% on
   x86-64. Smaller roots and wider copies failed their screens and were removed.
   A [new independent evaluation](library-decode-v18-independent.md) freezes
   `ae416b9` before acquiring twelve new upstream bodies. Seven of 64 cells
   meet the unchanged both-reference rule, all on arm64: four fresh tiny cells
   and three small/raw cells. All 36,000 observations, 2,700 malformed mutations,
   RSS and size checks pass. The small/raw confidence margins are narrow;
   x86, bulk, larger gzip inputs and tiny reuse gaps remain. This new corpus is now spent.
4. **Packaging:** external consumers of both extracted library archives and a
   separate `no_std` core consumer now pass. The accelerator declares a registry
   version for its core dependency. API maturity and evaluated targets are
   documented. Nothing has been published. The performance criterion now has
   independent support only for the declared v18 arm64 cells. V22's changed
   production code needs a new frozen evaluation on new data; broader
   competitiveness remains open.

Streaming, C ABI, preset dictionaries, zlib framing and new compression
algorithms are separate follow-up scopes. A gzip convenience API does not imply
zlib ABI compatibility. The references' APIs and intended use differ:
[libdeflate](https://github.com/ebiggers/libdeflate#api) targets whole buffers;
[zlib-ng](https://github.com/zlib-ng/zlib-ng) also offers a zlib-compatible build.

## Reproduce the first diagnostic

The reference acquisition helper currently targets macOS/clang. These are pinned
references (zlib-ng 2.3.3, libdeflate 1.26), not a promise of latest releases.
Run each output directory once; use a fresh directory for later measurements.
No historical worker directory is replaced.

```sh
python3 scripts/new_methods_references.py --out target/library-v1/references \
  --codec zlib-ng --codec libdeflate \
  --source-lock scripts/reports/new-methods-reference-sources.json
python3 scripts/library_bench.py build --references target/library-v1/references \
  --out target/library-v1/workers
cargo build --locked --release -p deflate-core --example library_decode
python3 scripts/library_bench.py measure --workers target/library-v1/workers \
  --out target/library-v1/run --sessions 5
```

An optional `--baseline PATH` adds the decoder-only historical adapter built
from revision `03f70cc6de6032f7cc74a0f08c5e45059ee98c90`. Build it in an isolated
checkout with `cargo build --locked --release --manifest-path
tools/new-methods-decode/Cargo.toml`; retain the binary before updating sources.
It grows a fresh output buffer; the candidate preallocates the supplied expected
size inside the timer. This before/after comparison includes both API/allocation
and kernel changes, not just an isolated instruction optimization. The baseline
uses the historical canonical gzip adapter; native references use their actual
gzip APIs, including accelerated checksums.

The controller validates packets with Python zlib, runs every decoder on every
packet, rejects truncation/suffix/wrong-size and gzip checksum corruption, rotates
serial method order, and checks exact bytes after every timed batch. It records
source, binary and reference-library hashes, compiler details and all rows.
Its built-in corpus is two repository files, three synthetic regimes and two
short witnesses. This is development evidence; it is not a representative or
independent release benchmark. Tiny-input MB/s is especially misleading; inspect
per-call nanoseconds for those witnesses.
