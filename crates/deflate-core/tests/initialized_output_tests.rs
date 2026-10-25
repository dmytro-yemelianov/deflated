use deflate_core::bitstream::BitReader;
use deflate_core::bitwriter::BitWriter;
use deflate_core::block::{
    BlockType, decode_huff_block, read_block_header, read_dynamic_tables, read_stored,
};
use deflate_core::encode_fixed::emit_fixed_block;
use deflate_core::tokens::Token;
use deflate_core::{Decompressor, Error, InflateResult};

// Growable canonical decoder: no initialized batch storage or fast tokens.
fn reference(packet: &[u8], limit: usize) -> (Result<InflateResult, Error>, Vec<u8>) {
    let mut r = BitReader::new(packet);
    let mut out = Vec::new();
    let result = (|| loop {
        let h = read_block_header(&mut r)?;
        match h.btype {
            BlockType::Stored => {
                let budget = limit.saturating_sub(out.len());
                read_stored(&mut r, &mut out, budget)?;
            }
            BlockType::Fixed => decode_huff_block(
                &deflate_core::huffman::fixed_litlen(),
                &deflate_core::huffman::fixed_dist(),
                &mut r,
                &mut out,
                limit,
            )?,
            BlockType::Dynamic => {
                let (lit, dist) = read_dynamic_tables(&mut r)?;
                decode_huff_block(&lit, &dist, &mut r, &mut out, limit)?;
            }
        }
        if h.is_final {
            return Ok(InflateResult {
                bytes_consumed: r.bit_pos().div_ceil(8),
                bytes_written: out.len(),
            });
        }
    })();
    if result.is_err() {
        out.clear();
    }
    (result, out)
}

fn mixed_packet() -> Vec<u8> {
    let mut w = BitWriter::new();
    let literals = (0..400).map(|i| Token::Literal((i * 43) as u8));
    let matches = (0..80).map(|_| Token::Match { len: 258, dist: 31 });
    emit_fixed_block(&mut w, false, literals.chain(matches));
    // Stored transition must discard the unused tail before extending Vec.
    w.write_bits(0, 3);
    w.write_bits(0, ((8 - w.bit_len() % 8) % 8) as u32);
    let bytes = b"stored transition".repeat(40);
    w.write_bits(bytes.len() as u32, 16);
    w.write_bits((bytes.len() as u16 ^ 0xffff) as u32, 16);
    for b in bytes {
        w.write_bits(u32::from(b), 8);
    }
    emit_fixed_block(
        &mut w,
        false,
        (0..100).map(|_| Token::Match { len: 258, dist: 1 }),
    );
    // Compact final fixed block uses the scalar Vec path.
    emit_fixed_block(&mut w, true, [Token::Literal(0x7b), Token::Literal(0xff)]);
    w.finish()
}

#[test]
fn stale_output_across_mixed_blocks_truncations_and_limits() {
    let packet = mixed_packet();
    let full = reference(&packet, 65536).1;
    assert!(full.len() > 32768);
    let mut decoder = Decompressor::new();
    for end in (0..=packet.len()).step_by(31).chain([packet.len()]) {
        for limit in [
            0,
            17,
            263,
            264,
            265,
            8191,
            8192,
            full.len() - 1,
            full.len(),
            65536,
        ] {
            let mut out = vec![0xa5; 131072];
            let pointer = out.as_ptr();
            let expected = reference(&packet[..end], limit);
            let result = decoder.inflate_into(&packet[..end], &mut out, limit);
            assert_eq!(
                (result, &out),
                (expected.0, &expected.1),
                "end={end}, limit={limit}"
            );
            assert_eq!(out.as_ptr(), pointer);
        }
    }
}

#[test]
fn consecutive_outputs_never_supply_history_and_recover_after_errors() {
    let large = (0..50000)
        .map(|i| ((i * 43 + i / 137) % 251) as u8)
        .collect::<Vec<_>>();
    let packets = [
        deflate_core::deflate(&large),
        deflate_core::deflate(b"short"),
        deflate_core::deflate(b""),
        deflate_core::deflate_stored(&large),
    ];
    let mut w = BitWriter::new();
    emit_fixed_block(&mut w, true, [Token::Match { len: 3, dist: 1 }]);
    let mut invalid = w.finish();
    invalid.extend_from_slice(&[0xa5; 128]); // force the bulk path
    let mut decoder = Decompressor::new();
    let mut out = vec![0x7b; 131072];
    for round in 0..3 {
        for packet in [
            &packets[0],
            &packets[1],
            &invalid,
            &packets[2],
            &packets[3],
            &packets[0],
        ] {
            let expected = reference(packet, 65536);
            let got = decoder.inflate_into(packet, &mut out, 65536);
            assert_eq!((got, &out), (expected.0, &expected.1));
        }
        for packet in &packets {
            for limit in [0, 8192, 65536] {
                let expected = reference(packet, limit);
                let got = decoder.inflate_into(packet, &mut out, limit);
                assert_eq!((got, &out), (expected.0, &expected.1));
            }
        }
        out.resize(65536, 0xa5);
        assert_eq!(
            decoder.inflate_into(&invalid, &mut out, 8192),
            Err(Error::InvalidDistance)
        );
        assert!(out.is_empty());
        if round == 1 {
            decoder.release_buffers();
        }
    }
}

#[test]
fn large_input_window_boundaries_match_canonical_reader() {
    let mut w = BitWriter::new();
    let literals = (0..100000).map(|i| Token::Literal((i * 17) as u8));
    let matches = (0..10).map(|_| Token::Match {
        len: 258,
        dist: 32768,
    });
    emit_fixed_block(&mut w, true, literals.chain(matches));
    let packet = w.finish();
    assert!(packet.len() > 65536);
    let mut decoder = Decompressor::new();
    for end in [
        0,
        63,
        64,
        65528,
        65529,
        65535,
        65536,
        65537,
        65544,
        packet.len() - 1,
        packet.len(),
    ] {
        for limit in [8192, 65535, 65536, 102579, 102580, 131072] {
            let mut output = vec![0xa5; 131072];
            let expected = reference(&packet[..end], limit);
            let got = decoder.inflate_into(&packet[..end], &mut output, limit);
            assert_eq!(
                (got, &output),
                (expected.0, &expected.1),
                "end={end}, limit={limit}"
            );
        }
    }
}

#[test]
fn initialized_raw_dispatch_boundaries_match_canonical_reader() {
    let mut w = BitWriter::new();
    emit_fixed_block(
        &mut w,
        true,
        [Token::Literal(0x7b)]
            .into_iter()
            .chain((0..34).map(|_| Token::Match { len: 258, dist: 1 })),
    );
    let packet = w.finish();
    assert!(packet.len() < 63);
    let mut decoder = Decompressor::new();
    for input_len in [63, 64, 65] {
        let mut input = packet.clone();
        input.resize(input_len, 0);
        for old_len in [0, 8191, 8192, 8193, 131072] {
            for limit in [8191, 8192, 8193, 8772, 8773, 9000] {
                let mut output = vec![0xa5; old_len];
                let expected = reference(&input, limit);
                let got = decoder.inflate_into(&input, &mut output, limit);
                assert_eq!(
                    (got, &output),
                    (expected.0, &expected.1),
                    "input={input_len}, old={old_len}, limit={limit}"
                );
            }
        }
    }
}
