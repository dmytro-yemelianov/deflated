# V21: reuse initialized output storage

Baseline `f9531c8` retains the v18 decoder `ae416b9`. All previous independent
corpora are spent. Use only the unchanged v11 four-file and v15 thirteen-case
development pools. Build/save baseline and candidate workers in the same
checkout/target directory on each host with identical Rust 1.88 flags.

Keep a logical produced-byte cursor separate from the initialized Vec length
inside the bulk decoder. Reused raw calls start that cursor at zero, without
discarding initialization of the caller's existing bytes. Grow/zero storage
only when a batch needs bytes beyond its initialized length. Bound the actual
slice passed to a batch by the current output limit. Old bytes beyond the
cursor must never count as LZ history. No new buffer, dependency or unsafe
operation is permitted.

At a stored block, compact fixed block or scalar tail, truncate to the logical
cursor and use the existing scalar routines. Preserve their exact partial
output, error and bit-reader behavior. Preserve initialization across bulk
blocks; truncate to the logical result before returning, and clear all output
on public errors. Only reusable raw entry stops clearing at entry; allocating
raw and gzip retain their entry clearing/history policy. The shared batch
helper can also avoid re-zeroing overlap within one fresh/gzip call.

First compare scalar results, positions and partial output with nonzero stale
storage, all bit offsets, truncations, limits and mixed block transitions.
Exercise large/small/error/empty sequences and invalid initial backreferences.
Then screen x86 core and accelerator on the real pool: three rotated serial
sessions, three encoders at level 6, raw/gzip, reused state/output, batched
clocks >=50 ms. Run an identical-worker A/A control first.

Promotion requires x86 core raw paired median >=+2%, nonnegative pooled raw
throughput and no accelerator raw/gzip median regression worse than -2%.
On both architectures, small raw/gzip and ARM real medians must stay >=-2%.
Investigate file medians worse than -5%, including absolute ns for tiny calls.
Fresh calls also need a regression screen. Do not relax these rules after
timing. Preserve rejected patches and complete observations.

A retained implementation needs five-session finals on both hosts, exact
scalar/Lean differentials, both Rust test configs/clippy, bounded core and
accelerator fuzzing (including consecutive output reuse), package-consumer
checks and replayable evidence. Development measurements do not extend v18's
independent performance claims; another release claim needs new preregistered
independent data.

The initial bounded-output-slice screen gives core +2.66% raw but accelerator
-5.05% raw / -7.61% gzip, failing the backend regression guard. Preserve it.
The next variant exposes the whole initialized output region, capped by the
limit, to each batch. This keeps Vec length equal to the slice bound and lets
reuse process larger regions without repeated batch setup. Cap each input
window at 64 KiB so byte-to-bit arithmetic remains bounded. Keep all scalar,
history and error contracts, and apply the same thresholds without changes.
