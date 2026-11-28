#!/usr/bin/env python3
"""
Extract all event flow files from an OOT NUP ROM.

This extracts all .bfevfl.zs files from the romfs Event/EventFlow directory
to a local folder. The files are still compressed; use dump_all.py to 
decompress and analyze them.

Usage:
    python scripts/extract_flows.py --nup "ROM.nup" --output ./tmp/flows
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "nup" / "tools" / "nup"))

try:
    from nup.read import NupReader
    from nup.access import iter_children
except ImportError:
    print(
        "Error: NUP tools not found. Install with:\n"
        "  pip install ./tools/nup",
        file=sys.stderr,
    )
    sys.exit(1)


def _find_child(reader: NupReader, dir_index: int, name: str):
    """Find a child directory or file by name."""
    for child in iter_children(reader, dir_index):
        child_name = child.name.decode(errors="replace")
        if child_name == name:
            return child
    return None


def extract_flows(nup_path: str | Path, output_dir: str | Path) -> int:
    """
    Extract all event flow files from NUP.
    
    Args:
        nup_path: Path to the NUP ROM file
        output_dir: Directory where flow files will be extracted
    
    Returns:
        Exit code (0 = success)
    """
    nup_path = Path(nup_path)
    output_dir = Path(output_dir)
    
    if not nup_path.exists():
        print(f"Error: NUP not found: {nup_path}", file=sys.stderr)
        return 1
    
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Opening NUP: {nup_path}")
    print(f"Output dir: {output_dir}")
    
    reader = NupReader(str(nup_path))
    
    try:
        # Navigate to Event/EventFlow directory
        pkg = reader.packages[0]
        d = pkg.romfs_dir
        
        # Find Event directory
        event_dir = _find_child(reader, d, "Event")
        if event_dir is None:
            print("Error: Event directory not found in romfs", file=sys.stderr)
            return 1
        
        # Find EventFlow directory
        flow_dir = _find_child(reader, event_dir.index, "EventFlow")
        if flow_dir is None:
            print("Error: EventFlow directory not found", file=sys.stderr)
            return 1
        
        # Extract all files from EventFlow
        count = 0
        for child in iter_children(reader, flow_dir.index):
            if child.is_dir:
                continue
            
            child_name = child.name.decode(errors="replace")
            if not child_name.endswith(".bfevfl.zs"):
                continue
            
            # Read file from NUP
            raw = reader.read_file(child.index)
            
            # Write to disk
            output_path = output_dir / child_name
            output_path.write_bytes(raw)
            count += 1
            print(f"  Extracted: {child_name} ({len(raw)} bytes)")
        
        print(f"\n✓ Extracted {count} event flow files")
        return 0
        
    finally:
        reader.close()


def main():
    parser = argparse.ArgumentParser(
        description="Extract all event flow files from an OOT NUP ROM",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/extract_flows.py --nup "ROM.nup" --output ./tmp/flows
  python scripts/extract_flows.py --nup ROM.nup  # outputs to ./flows
        """,
    )
    parser.add_argument(
        "--nup",
        required=True,
        help="Path to the OOT NUP ROM file",
    )
    parser.add_argument(
        "--output",
        default="flows",
        help="Directory for extracted flow files (default: ./flows)",
    )
    
    args = parser.parse_args()
    return extract_flows(args.nup, args.output)


if __name__ == "__main__":
    sys.exit(main())
