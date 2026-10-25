//! Generated private snapshot for the v27 diagnostic; not a retained backend.
#![forbid(unsafe_code)]

use alloc::vec::Vec;
use deflate_core::{Error, InflateResult};
use deflate_core::block::{BlockType, CL_ORDER, decode_huff_block, read_block_header, read_stored};
use canonical::Completeness;
use deflate_core::lz77::{copy_back, read_distance, read_length};
use decode_table::{CodeTable, DistTable, END, LITERAL, LitTable, PackedTable, TokenTable,
    code_bits, fixed_tables, is_subtable, match_value, value};

// The snapshot includes unused public canonical-table helpers to keep its
// private prepare/fixed-parts arithmetic unchanged from the pinned source.
#[allow(dead_code)]
mod canonical;
mod decode_table;

// Keep the public reader for checked/scalar operations. Its private bulk
// lookahead needs the original input slice, carried only for this call.
pub(crate) struct BitReader<'a> {
    bytes: &'a [u8],
    inner: deflate_core::bitstream::BitReader<'a>,
}

impl<'a> BitReader<'a> {
    fn new(bytes: &'a [u8]) -> Self {
        Self { bytes, inner: deflate_core::bitstream::BitReader::new(bytes) }
    }
    fn byte_window(&self) -> &[u8] {
        self.bytes.get(self.inner.bit_pos() / 8..).unwrap_or(&[])
    }
    #[inline]
    fn peek_word(&self) -> Option<u64> {
        let word = self.bytes.get(self.inner.bit_pos() / 8..)?.first_chunk::<8>()?;
        Some(u64::from_le_bytes(*word) >> (self.inner.bit_pos() % 8))
    }
}

impl<'a> core::ops::Deref for BitReader<'a> {
    type Target = deflate_core::bitstream::BitReader<'a>;
    fn deref(&self) -> &Self::Target { &self.inner }
}
impl core::ops::DerefMut for BitReader<'_> {
    fn deref_mut(&mut self) -> &mut Self::Target { &mut self.inner }
}

#[inline(always)]
pub(super) fn inflate_into(
    tables: &mut DynamicTables,
    input: &[u8],
    out: &mut Vec<u8>,
    limit: usize,
) -> Result<InflateResult, Error> {
    out.clear();
    let mut reader = BitReader::new(input);
    if let Err(error) = decode_reusing(tables, &mut reader, out, limit) {
        out.clear();
        return Err(error);
    }
    Ok(InflateResult {
        bytes_consumed: reader.bit_pos().div_ceil(8),
        bytes_written: out.len(),
    })
}
