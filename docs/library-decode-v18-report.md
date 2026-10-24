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
all-feature Rust tests, format and all-feature clippy pass. Bounded ARM fuzzing
is running; x86 accelerator fuzzing completed 278,725 inputs without a finding.
The complete receipt is retained after validation finishes. Independent
timings must wait for all bounded fuzz targets to pass.

The previous validation and test partitions are spent. The new
[preregistration](library-decode-v18-independent-preregistration.md) fixes
twelve upstream bodies from metadata only, plus prefixes and concatenation.
The unchanged both-reference gate determines any later release claim.

```sh
python3 scripts/archive_library_development.py --check
```
