#!/usr/bin/env python3
"""
Extract ZsDic.pack from an OOT NUP ROM file.

The ZsDic.pack file contains ZSTD compression dictionaries used by the game
to compress various file types. It's stored in the NUP archive at:
    Pack/ZsDic.pack.zs (ZSTD-compressed without a dictionary)

This script extracts it and saves it as a plain binary SARC archive.

Usage:
    python scripts/extract_zsdic.py --nup "ROM.nup" --output ZsDic.pack
    python scripts/extract_zsdic.py --nup "ROM.nup"  # outputs to current dir
"""

import argparse
import struct
import sys
import zstandard as zstd
from pathlib import Path

# Add the repository's local packages
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent / "nup" / "tools" / "nup"))

try:
    from nup.read import NupReader
    from nup.access import iter_children
except ImportError as e:
    print(
        "Error: NUP tools not found. Install with:\n"
        "  pip install ./tools/nup",
        file=sys.stderr,
    )
    sys.exit(1)


def _find_file(reader: NupReader, dir_idx: int, filename: str) -> int | None:
    """Find a file by name in a NUP directory. Returns file index or None."""
    for ref in iter_children(reader, dir_idx):
        if not ref.is_dir and ref.name.decode(errors="replace") == filename:
            return ref.index
        if ref.is_dir:
            result = _find_file(reader, ref.index, filename)
            if result is not None:
                return result
    return None


def extract_zsdic(nup_path: str | Path, output_path: str | Path | None = None) -> Path:
    """
    Extract ZsDic.pack from NUP and save it.
    
    Args:
        nup_path: Path to the NUP ROM file
        output_path: Where to save ZsDic.pack (defaults to current dir)
    
    Returns:
        Path to the extracted ZsDic.pack file
    
    Raises:
        FileNotFoundError: If NUP not found or ZsDic.pack.zs not in NUP
        RuntimeError: If decompression fails
    """
    nup_path = Path(nup_path)
    if not nup_path.exists():
        raise FileNotFoundError(f"NUP not found: {nup_path}")
    
    if output_path is None:
        output_path = Path.cwd() / "ZsDic.pack"
    else:
        output_path = Path(output_path)
    
    print(f"Opening NUP: {nup_path}")
    reader = NupReader(str(nup_path))
    
    try:
        # Get the base package (pkg_index=0)
        pkg = reader.packages[0]
        print(f"Reading from base package (romfs_dir={pkg.romfs_dir})")
        
        # Find ZsDic.pack.zs in the romfs recursively
        dic_file_idx = _find_file(reader, pkg.romfs_dir, "ZsDic.pack.zs")
        
        if dic_file_idx is None:
            raise FileNotFoundError("ZsDic.pack.zs not found in NUP romfs")
        
        # Read the compressed file
        print("Reading ZsDic.pack.zs from NUP...")
        raw = reader.read_file(dic_file_idx)
        print(f"Compressed size: {len(raw)} bytes")
        
    finally:
        reader.close()
    
    # Decompress: ZsDic.pack.zs is ZSTD without a dictionary (meta-compressed)
    print("Decompressing with ZSTD...")
    decompressor = zstd.ZstdDecompressor()
    sarc_bytes = decompressor.stream_reader(raw).read()
    print(f"Decompressed size: {len(sarc_bytes)} bytes")
    
    # Validate it's a SARC archive
    if not sarc_bytes.startswith(b"SARC"):
        raise RuntimeError("Decompressed data is not a valid SARC archive")
    
    # Write to output
    print(f"Writing to: {output_path}")
    output_path.write_bytes(sarc_bytes)
    print(f"✓ Successfully extracted ZsDic.pack ({len(sarc_bytes)} bytes)")
    
    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Extract ZsDic.pack from an OOT NUP ROM file",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/extract_zsdic.py --nup "The Legend of Zelda Ocarina of Time   U2.0.0.nup"
  python scripts/extract_zsdic.py --nup ROM.nup --output ./ZsDic.pack
        """,
    )
    parser.add_argument(
        "--nup",
        required=True,
        type=str,
        help="Path to the OOT NUP ROM file",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output path for ZsDic.pack (default: current directory)",
    )
    
    args = parser.parse_args()
    
    try:
        output = extract_zsdic(args.nup, args.output)
        print(f"\nDone! ZsDic.pack saved to: {output}")
        return 0
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
