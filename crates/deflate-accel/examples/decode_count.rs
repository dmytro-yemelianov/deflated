//! Fixed-work decode loop for per-process counter screening (for example,
//! macOS `/usr/bin/time -l` instructions retired and cycles elapsed). There is
//! no timer.
use std::{fs, hint::black_box};

fn main() {
    let args: Vec<_> = std::env::args().collect();
    if args.len() != 6 {
        eprintln!("decode_count core|accel raw|gzip PACKET EXPECTED_OUTPUT CALLS");
        std::process::exit(2);
    }
    let packet = fs::read(&args[3]).expect("packet");
    let expected = fs::read(&args[4]).expect("expected output");
    let calls: u64 = args[5].parse().expect("calls");
    let mut core = deflate_core::Decompressor::new();
    let mut accel = deflate_accel::Decompressor::new();
    let mut out = Vec::with_capacity(expected.len());
    for call in 0..calls {
        let packet = black_box(&packet[..]);
        let result = match (args[1].as_str(), args[2].as_str()) {
            ("core", "raw") => core
                .inflate_into(packet, &mut out, expected.len())
                .map(|_| ()),
            ("core", "gzip") => core
                .gunzip_into(packet, &mut out, expected.len())
                .map(|_| ()),
            ("accel", "raw") => accel
                .inflate_into(packet, &mut out, expected.len())
                .map(|_| ()),
            ("accel", "gzip") => accel
                .gunzip_into(packet, &mut out, expected.len())
                .map(|_| ()),
            _ => panic!("invalid implementation or framing"),
        };
        result.expect("decode");
        // Compare the first and last outputs so the check does not dilute
        // per-byte decode counts; every call still reports decode errors.
        if call == 0 || call + 1 == calls {
            assert!(out == expected, "output mismatch");
        }
    }
}
