# V27: accelerator-owned raw decoder diagnostic

Baseline `9d64985` retains v22. This study tests whether a private accelerator
copy can transfer the BMI fall-through signal without changing core code or
core worker images. It is a feasibility/primary-screen diagnostic, not a
production promotion; the generated copies stay outside the retained library.

Build three variants in the same checkout/target paths: A unchanged baseline;
B accelerator-owned raw driver/tables with unchanged batch; C exactly B except
the v23 batch body. Generate the private snapshot deterministically from pinned
baseline source and the immutable v23 receipt. Reuse public core reader,
block header/stored/tiny-fixed helpers and LZ77 operations. A call-local reader
adapter carries the original input for the two private lookahead methods;
checked/scalar operations still use the public reader. Private packed
tables/Huffman support, dynamic-header parsing and raw bulk driver must be
copied because they are not public. No new core hook, Cargo feature, dependency,
unsafe memory operation, CPU detection or gzip algorithm. Preserve public
results, limits, clearing and suffix consumption. Raw tables are lazy and
separate from inner gzip tables; release frees both. Record the added source,
state size and linked code cost. ARM continues through the original fallback.

Before timing, require both core-only worker images byte-identical A/B/C on
each host, plus byte-identical ARM accelerator workers. `decode_count` links
both backends, so it belongs to the accelerator-containing set on x86.
Build/save all five
workers, source strings/hashes, generator/templates and test/clippy logs.
Generated raw equivalence checks exercise both variants on x86, including
poison/reuse, invalid streams, output limits, truncation and release/interleaved
gzip. Do not run multiple builds/timings against a changing checkout.

Only unchanged v11 four-file development inputs; prior independent corpora
remain spent. X86 CPU 1, Rust 1.88 release. First run two-session >=20 ms A/A
with byte-identical A images in the *actual distinct A/C executable paths*.
If either raw/gzip paired aggregate exceeds +/-2%, retain and repeat once;
require the repeat within bounds. Then freeze B/C and run A versus B, A versus
C, B versus C: three rotated serial sessions >=50 ms, three level-6 encoders,
raw/gzip, reused state/output, pinned zlib-ng 2.3.3/libdeflate 1.26 references.
Do not select another copy layout or kernel after observing timings.

A useful C signal needs raw paired >=+2% and pooled >=0 versus A, with gzip
paired >=-2%. B/C comparison attributes the incremental effect of fall-through
in the isolated arrangement. This is not a complete 2x2 factorial: shared-core
fall-through is absent, so it cannot establish statistical synergy with prior
studies. General synergy requires same-study A, X, Y, X+Y and a fresh evaluation
after development selection. This study claims neither independent throughput
nor causal microarchitecture attribution.

Restore production exactly to A after this bounded diagnostic, even on a
positive result. Verify all baseline worker hashes on both hosts, archive all
observations and replay generation, isolation, hashes and analyses in CI.
A positive result warrants a separate maintenance decision and full
ARM/small/fresh/final/correctness/fuzz/package gates before library retention.
