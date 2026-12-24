# V18: cached dynamic-header lookahead

V18 keeps real lookahead bits across code-length symbols instead of loading an
overlapping word for each symbol. The dynamic header has a conservative
fourteen-bit token guard; code and repeat bits still advance the checked
reader separately. Short input and lookup misses use the existing scalar
decoder. The public API, table widths and copy loop are unchanged.

The core remains dependency-free `no_std` and forbids unsafe Rust. This is a
Rust optimization tested against the model, not a new formal refinement proof.

## Development results

Five rotated sessions, batched clocks and >=50 ms samples compare v18 with the
frozen v17 workers on the unchanged v11 four-file and v15 thirteen-case pools.
Three encoder lineages at level 6, reused state/output, both raw and gzip.
The numbers are median paired throughput changes, not independent release
evidence. Native reference workers remain zlib-ng 2.3.3 and libdeflate 1.26.

| Host / implementation | Small raw | Small gzip | Four-file raw | Four-file gzip |
|---|---:|---:|---:|---:|
| Apple M5 core | +6.38% | +6.32% | +1.16% | +1.13% |
| Apple M5 accelerator | +5.78% | +5.33% | +1.93% | +2.46% |
| Intel i7-8700 core | +2.96% | +3.52% | +0.62% | +1.49% |
| Intel i7-8700 accelerator | +2.95% | +3.20% | +0.21% | +2.15% |

ARM `inter-1k` core raw improves 21.7%. The worst core per-file median is
`go` raw on ARM (-0.56%) and `hello` raw on x86 (-0.96%). The worst
accelerator median is `hello` raw on x86 (-2.24%); bulk x86 `inter` raw is
-2.12%. None exceeds the preregistered investigation threshold of 5%.

Identical-worker A/A medians range from -0.36% to +0.56%. Tiny individual
calls are noisier: ARM `hello` A/A raw differs 3.9%, so tiny-call ratios do
not establish a broad latency claim. Counter screens separately support
lower cycles: small-pool core raw baseline/candidate ratios improve 7.6% on
ARM and 3.6% on x86. Instructions are essentially flat (ARM adds ~0.4%).
The benefit comes from avoiding repeated loads/dependencies rather than a
general reduction in instruction count.

The ARM small screen cleared the 3% selection target; x86 final raw is just
below that target but has positive small/bulk medians and stays within the
cross-host regression guard. No threshold was lowered to claim C parity.

## Rejected and deferred alternatives

The 8/9/10-bit small roots changed ARM small raw by -0.11%, +1.17%, +0.82%;
none cleared the 3% screen, and root 8 regressed `inter-1k` by 8.7%.
Two sixteen-byte safe copies for distances >=16 changed real-pool ARM raw
paired median by +0.84%, but pooled throughput by -0.17%; gzip paired was
-0.50%. Both experiments were restored before the final runs. Their patches,
binary hashes and complete observations are retained in the development
receipt. Neither was screened on x86 after failing ARM.

`library_v18_roots.py` is the historical experiment driver. To reproduce that
screen, apply a stored root patch to a clean `e709816` checkout first, then
copy the driver and restore the declared baseline/native-worker/corpus paths.
The retained v18 source deliberately has no experimental `SmallLitTable` alias.

Multi-literal bulk actions remain deferred. They require separate table-format
and constructor-cost work; this iteration promotes only the isolated header
change. The bulk gap against libdeflate is not resolved by these small gains.

## Validation and independent evaluation

The new boundary test compares exact parser results and reader position with
an independent scalar decoder when a maximum fourteen-bit repeat consumes
the lookahead guard exactly. It covers all eight bit offsets, every byte
truncation and padded input, alongside the existing state/random-header tests.

`make test` passes the Lean/standard-axiom gates, 20,197 three-oracle
differential streams and 1,654 framing checks. The 231 default and 235
all-feature Rust tests, format and all-feature clippy pass. All ten bounded ARM
fuzz targets (45,159,803 inputs) and x86 accelerator fuzzing (278,725 inputs) finished without a
finding before independent timing began. The two-host development receipt
retains complete observations, counter screens, sources, rejected patches,
validation logs and package-consumer results.

The previous validation and test partitions are spent. The new
[preregistration](library-decode-v18-independent-preregistration.md) fixes
twelve upstream bodies from metadata only, plus prefixes and concatenation.
Candidate `ae416b9` and four workers on each architecture were frozen before
the new bodies were fetched. The [independent result](library-decode-v18-independent.md)
meets the unchanged both-reference rule in seven of 64 cells, all on arm64:
four fresh tiny cells and three small/raw cells. No x86, medium or large cell
qualifies. The new corpus is now spent; this does not establish general C parity.

```sh
python3 scripts/archive_library_development.py --check
```
