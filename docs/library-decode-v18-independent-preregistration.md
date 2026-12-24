# V18 independent evaluation — preregistration

The earlier validation and release test partitions are spent. This evaluation
uses a new source lock selected by named upstream paths, file types and sizes
from Git tree metadata only. Benchmark bodies have not been fetched or timed.
The TypeScript path preselection was absent at upstream HEAD; ICU UnicodeData
replaces it to supply a full large body. No performance information drove the
replacement. The exact commits, blob hashes, sizes and license paths are fixed
in `scripts/reports/library-v18-independent-sources.json` before acquisition.

| Source | Named input | Class |
|---|---|---|
| microsoft/vscode | package.json | JSON |
| vitejs/vite | package.json | JSON |
| sveltejs/svelte | package.json | JSON |
| reduxjs/redux | package.json | JSON |
| pnpm/pnpm | package.json | JSON |
| rust-lang/rustfmt | README.md | prose |
| psf/requests | README.md | prose |
| fastapi/fastapi | docs/en/docs/index.md | prose |
| pallets/flask | src/flask/app.py | source |
| google/fonts | ofl/lato/Lato-Regular.ttf | font |
| python-pillow/Pillow | Tests/images/hopper.png | binary |
| unicode-org/icu | icu4c/source/data/unidata/UnicodeData.txt | line records |

Acquire all twelve whole bodies, their pinned licenses, twelve 600-byte
prefixes and one concatenation in lock order: 25 cases, 450 packets. Reject
old source IDs or identical pinned historical blobs. Bodies remain private
build artifacts, not repository contents. Tiny prefixes are derived witnesses;
the large concatenation overlaps ICU, so the large interval is not independent
of the standalone ICU case. Several small files share the package.json format;
no claim generalizes to all small messages or all binary data.

Freeze candidate source revision and four Rust 1.88 release workers on each
architecture before fetching benchmark bodies. `library_v18_corpus.py` checks
the actual binary and current source snapshot against that freeze before
acquisition. No source or binary changes are permitted during evaluation.
The source lock and this protocol are committed before body acquisition.

Keep the previous protocol and decision rule: Apple M5/macOS arm64 and Intel
i7-8700/Linux x86-64, Linux CPU 1; locked zlib-ng 2.3.3 and libdeflate 1.26;
three encoder lineages, levels 1/6/9, raw/gzip, fresh/reused state and output.
Run five rotated serial sessions, batched clocks, >=50 ms per sample. Cross
decode exact outputs and run all truncation, suffix, size and CRC rejection
contracts before timing. Both Rust workers need matching source/binary freezes.

Use unchanged bands (tiny <1 KiB, small <64 KiB, medium <1 MiB, large otherwise)
and the v16 analysis: median packet ratio >=1, source-cluster-bootstrap 95%
lower bound >=1 (10,000 resamples, seed 16), and no file geometric-mean ratio
below 0.90, against BOTH references. Report all 64 cells without selecting a
favorable subset. One qualifying cell supports only that declared workload.

Run the same fixed malformed mutations and corrected whole-process RSS checks,
plus linked decoder increments. A Rust correctness disagreement or crash stops
the study, reported without changing its frozen candidate. Shared-host load,
first-call noise, small family counts and overlapping derived cases remain
limitations. Subsequent tuning spends this corpus and needs new independent
data for another release claim. No publication is performed by these checks.
