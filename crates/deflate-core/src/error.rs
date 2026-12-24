//! The error model (spec §10). Every failure in the core is one of these.
//! No input, however malformed, may produce a panic instead of one of these.

/// Deterministic failure modes. Spec §10, §12 (P12).
///
/// The raw decoder reports only the variants the Lean model has; the container
/// variants come from gzip and ZIP framing, which that model does not name.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum Error {
    /// The stream ended while more bits were required.
    UnexpectedEof,
    /// A block header carried BTYPE = 3.
    InvalidBlockType,
    /// A stored block's NLEN was not the ones' complement of LEN.
    InvalidStoredLength,
    /// A code-length set was over-subscribed, or incomplete where a
    /// complete code is required.
    InvalidHuffmanTree,
    /// A Huffman code was read that the table does not assign a symbol to.
    InvalidCode,
    /// A back-reference distance was 0, or reached before the start of output.
    InvalidDistance,
    /// A length symbol outside 257..=285 appeared where a length was expected.
    InvalidLength,
    /// Decoding would have produced more bytes than the caller allowed.
    OutputLimitExceeded,
    /// A gzip or ZIP header is malformed or uses an unsupported feature.
    InvalidHeader,
    /// A gzip or ZIP checksum does not match the data it covers.
    InvalidChecksum,
    /// A gzip or ZIP size field disagrees with the data or another header.
    InvalidSize,
    /// A value passed to a gzip or ZIP writer does not fit its header field.
    InvalidField,
}

impl core::fmt::Display for Error {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.write_str(match self {
            Self::UnexpectedEof => "unexpected end of compressed input",
            Self::InvalidBlockType => "invalid block type",
            Self::InvalidStoredLength => "invalid stored length",
            Self::InvalidHuffmanTree => "invalid Huffman tree",
            Self::InvalidCode => "invalid Huffman code",
            Self::InvalidDistance => "invalid back-reference distance",
            Self::InvalidLength => "invalid match length",
            Self::OutputLimitExceeded => "decompressed output exceeds the limit",
            Self::InvalidHeader => "invalid or unsupported container header",
            Self::InvalidChecksum => "container checksum mismatch",
            Self::InvalidSize => "container size mismatch",
            Self::InvalidField => "value does not fit the container header field",
        })
    }
}

impl core::error::Error for Error {}
