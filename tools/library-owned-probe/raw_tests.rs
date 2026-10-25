//! Correspondence checks for both generated accelerator-owned raw variants.
use deflate_core::{CompressionLevel, Decompressor, deflate_with_level, gzip::gzip};

fn same(input: &[u8], limit: usize, decoder: &mut deflate_accel::Decompressor, out: &mut Vec<u8>) {
    out.clear();
    out.resize(20_000, 0xa5);
    let mut expected = vec![0x5a; 20_000];
    let reference = Decompressor::new().inflate_into(input, &mut expected, limit);
    assert_eq!(decoder.inflate_into(input, out, limit), reference, "input={} limit={limit}", input.len());
    assert_eq!(*out, expected);
}

#[test]
fn owned_raw_matches_core_through_failures_reuse_and_interleaved_gzip() {
    eprintln!("decoder state bytes: core={} accel={}", std::mem::size_of::<Decompressor>(), std::mem::size_of::<deflate_accel::Decompressor>());
    let mut decoder = deflate_accel::Decompressor::new();
    let mut out = Vec::new();
    let mut seed = 0x1951_2026_u64;
    for len in [0, 1, 63, 264, 8191, 8192, 16_385, 40_000] {
        let data: Vec<_> = (0..len).map(|i| {
            seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
            if i % 23 < 18 { b"abcdefg"[i % 7] } else { seed as u8 }
        }).collect();
        for level in [CompressionLevel::Fast, CompressionLevel::Balanced, CompressionLevel::Best] {
            let stream = deflate_with_level(&data, level);
            for limit in [0, len.saturating_sub(1), len, len + 1, usize::MAX] {
                same(&stream, limit, &mut decoder, &mut out);
            }
            for cut in 0..=stream.len().min(100) {
                same(&stream[..cut], usize::MAX, &mut decoder, &mut out);
            }
            for pos in [0, stream.len() / 2, stream.len() - 1] {
                let mut bad = stream.clone(); bad[pos] ^= 0xff;
                same(&bad, 100_000, &mut decoder, &mut out);
            }
            let mut suffix = stream.clone(); suffix.extend([0xde, 0xad, 0xbe, 0xef]);
            same(&suffix, usize::MAX, &mut decoder, &mut out);
            decoder.gunzip_into(&gzip(&data, 0).unwrap(), &mut out, len).unwrap();
            assert_eq!(out, data);
            same(&stream, usize::MAX, &mut decoder, &mut out);
            decoder.release_buffers();
            same(&stream, usize::MAX, &mut decoder, &mut out);
        }
    }
    for len in 0..256 {
        let bytes: Vec<_> = (0..len).map(|_| {
            seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; seed as u8
        }).collect();
        same(&bytes, 100_000, &mut decoder, &mut out);
    }
}
