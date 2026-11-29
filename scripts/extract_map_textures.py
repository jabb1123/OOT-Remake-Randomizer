#!/usr/bin/env python3
"""
Extract map textures from an OOT NUP ROM and convert them to PNG.

Reads the BNTX map textures under romfs/UI/CustomTex/Map (Field and Dungeon),
decompresses them, de-swizzles the block-linear ASTC data, and writes one PNG
per texture. Output is grouped into Field/ and Dungeon/ subfolders.

Requires: pip install pillow texture2ddecoder

Usage:
    python scripts/extract_map_textures.py --nup "ROM.nup" --output ./maps
    python scripts/extract_map_textures.py --nup "ROM.nup" --output ./maps --filter HyruleField
"""

import argparse
import math
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "nup" / "tools" / "nup"))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

try:
    from nup.read import NupReader
    from nup.access import iter_children
    from oot_randomizer.nup_chest_patcher import _decompress
    import texture2ddecoder
    from PIL import Image
except ImportError as e:
    print(
        f"Error: missing dependency ({e}). Install with:\n"
        "  pip install pillow texture2ddecoder",
        file=sys.stderr,
    )
    sys.exit(1)


MAP_PATH = ("UI", "CustomTex", "Map")
MAP_SUBDIRS = ("Field", "Dungeon")
BNTX_SUFFIX = ".bntx.zs"

# BNTX format codes for ASTC (the fmt_type byte in BRTI) and their block footprints.
ASTC_FOOTPRINTS = {
    0x2D: (4, 4), 0x2E: (5, 4), 0x2F: (5, 5), 0x30: (6, 5), 0x31: (6, 6),
    0x32: (8, 5), 0x33: (8, 6), 0x34: (8, 8), 0x35: (10, 5), 0x36: (10, 6),
    0x37: (10, 8), 0x38: (10, 10), 0x39: (12, 10), 0x3A: (12, 12),
}
ASTC_BYTES_PER_BLOCK = 16


class UnsupportedFormatError(Exception):
    pass


def _find_child(reader: NupReader, dir_index: int, name: str):
    for child in iter_children(reader, dir_index):
        if child.name.decode(errors="replace") == name:
            return child
    return None


def _deswizzle_block_linear(
    src: bytes, base: int, blocks_w: int, blocks_h: int, bytes_per_block: int, block_height_gobs: int
) -> bytes:
    """Convert a block-linear block grid into row-major block order.

    Each 512-byte GOB holds 4 block columns by 8 block rows. Inside a GOB the
    block coordinate bits are placed at (bx0, bx1, by0, by1, by2) -> byte bits
    (6, 8, 4, 5, 7). This differs from the NVIDIA TRM layout, which puts bx0 at
    bit 5 and by1 at bit 6. The TRM layout produces 1-block seams that look hashed.
    """
    bh_rows = block_height_gobs * 8
    gob_col_stride = 512 * block_height_gobs
    gob_stride = gob_col_stride * math.ceil(blocks_w * bytes_per_block / 64)

    out = bytearray(blocks_w * blocks_h * bytes_per_block)
    for by in range(blocks_h):
        band_base = (by // bh_rows) * gob_stride
        ry = by % bh_rows
        ly = ry & 7
        gob_row = (ry >> 3) * 512
        y_bits = ((ly & 1) << 4) | (((ly >> 1) & 1) << 5) | (((ly >> 2) & 1) << 7)
        row = by * blocks_w * bytes_per_block
        for bx in range(blocks_w):
            lx = bx & 3
            x_bits = ((lx & 1) << 6) | (((lx >> 1) & 1) << 8)
            s = base + band_base + (bx >> 2) * gob_col_stride + gob_row + x_bits + y_bits
            d = row + bx * bytes_per_block
            out[d:d + bytes_per_block] = src[s:s + bytes_per_block]
    return bytes(out)


def _decode_brti(data: bytes, off: int) -> tuple[str, Image.Image]:
    """Decode the mip 0 image of one BRTI texture block."""
    fmt_type = data[off + 0x1D]
    width, height = struct.unpack_from("<ii", data, off + 0x24)
    block_height_gobs = 1 << struct.unpack_from("<i", data, off + 0x34)[0]
    data_len = struct.unpack_from("<i", data, off + 0x50)[0]
    name_ptr = struct.unpack_from("<Q", data, off + 0x60)[0]
    ptrs_offset = struct.unpack_from("<Q", data, off + 0x70)[0]
    base = struct.unpack_from("<Q", data, ptrs_offset)[0]

    name_len = struct.unpack_from("<H", data, name_ptr)[0]
    name = data[name_ptr + 2:name_ptr + 2 + name_len].decode(errors="replace")

    if fmt_type not in ASTC_FOOTPRINTS:
        raise UnsupportedFormatError(f"format 0x{fmt_type:02X}")
    fw, fh = ASTC_FOOTPRINTS[fmt_type]
    blocks_w = math.ceil(width / fw)
    blocks_h = math.ceil(height / fh)

    # The header's data_len must match the padded block-linear size, which checks the footprint.
    rows_per_band = block_height_gobs * 8
    padded_h = math.ceil(blocks_h / rows_per_band) * rows_per_band
    gob_stride = 512 * block_height_gobs * math.ceil(blocks_w * ASTC_BYTES_PER_BLOCK / 64)
    expected = gob_stride * (padded_h // rows_per_band)
    if expected != data_len:
        raise ValueError(f"size mismatch for {name}: expected {expected}, header has {data_len}")

    blocks = _deswizzle_block_linear(
        data, base, blocks_w, blocks_h, ASTC_BYTES_PER_BLOCK, block_height_gobs
    )

    pixels = texture2ddecoder.decode_astc(blocks, width, height, fw, fh)
    image = Image.frombuffer("RGBA", (width, height), pixels, "raw", "BGRA", 0, 1)
    return name, image


def decode_bntx(data: bytes) -> list[tuple[str, Image.Image]]:
    """Decode every texture in a decompressed BNTX file."""
    brtd = data.find(b"BRTD")
    end = brtd if brtd > 0 else len(data)
    textures = []
    pos = 0
    while True:
        off = data.find(b"BRTI", pos, end)
        if off < 0:
            break
        textures.append(_decode_brti(data, off))
        pos = off + 4
    return textures


def _iter_map_files(reader: NupReader):
    """Yield (subdir, file_name, file_index) for each map BNTX in the romfs."""
    node = reader.packages[0].romfs_dir
    for part in MAP_PATH:
        child = _find_child(reader, node, part)
        if child is None:
            raise RuntimeError(f"romfs path not found: {'/'.join(MAP_PATH)}")
        node = child.index

    for sub in MAP_SUBDIRS:
        sub_node = _find_child(reader, node, sub)
        if sub_node is None:
            print(f"Warning: {sub} directory not found under map textures", file=sys.stderr)
            continue
        for child in iter_children(reader, sub_node.index):
            if child.is_dir:
                continue
            name = child.name.decode(errors="replace")
            if name.endswith(BNTX_SUFFIX):
                yield sub, name, child.index


def extract_map_textures(nup_path: str | Path, output_dir: str | Path, name_filter: str | None) -> int:
    nup_path = Path(nup_path)
    output_dir = Path(output_dir)

    if not nup_path.exists():
        print(f"Error: NUP not found: {nup_path}", file=sys.stderr)
        return 1

    pattern = re.compile(name_filter) if name_filter else None
    print(f"Opening NUP: {nup_path}")
    print(f"Output dir: {output_dir}")

    reader = NupReader(str(nup_path))
    written = 0
    skipped = 0
    failed = 0
    try:
        for sub, file_name, file_index in _iter_map_files(reader):
            stem = file_name[:-len(BNTX_SUFFIX)]
            if pattern and not pattern.search(stem):
                continue
            try:
                bntx = _decompress(reader.read_file(file_index), {})
                textures = decode_bntx(bntx)
            except UnsupportedFormatError as e:
                skipped += 1
                print(f"  skipped: {sub}/{stem}: {e}")
                continue
            except Exception as e:
                failed += 1
                print(f"  FAILED: {sub}/{stem}: {e}", file=sys.stderr)
                continue

            out_dir = output_dir / sub
            out_dir.mkdir(parents=True, exist_ok=True)
            for i, (_, image) in enumerate(textures):
                suffix = "" if len(textures) == 1 else f"_{i}"
                image.save(out_dir / f"{stem}{suffix}.png")
                written += 1
            print(f"  {sub}/{stem}: {len(textures)} texture(s)")
    finally:
        reader.close()

    print(f"\nWrote {written} PNG(s), skipped {skipped} unsupported, {failed} failure(s)")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(
        description="Extract map textures from an OOT NUP ROM as PNG",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/extract_map_textures.py --nup "ROM.nup" --output ./maps
  python scripts/extract_map_textures.py --nup "ROM.nup" --output ./maps --filter "^Dungeon|ForestTemple"
        """,
    )
    parser.add_argument("--nup", required=True, help="Path to the OOT NUP ROM file")
    parser.add_argument("--output", default="maps", help="Output directory (default: ./maps)")
    parser.add_argument("--filter", default=None, help="Regex matched against the texture file stem")

    args = parser.parse_args()
    return extract_map_textures(args.nup, args.output, args.filter)


if __name__ == "__main__":
    sys.exit(main())
