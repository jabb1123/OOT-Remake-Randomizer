"""Write every file path in a NUP to a text file."""

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "nup" / "tools" / "nup"))

from nup.access import iter_children  # noqa: E402
from nup.read import NupReader  # noqa: E402


def walk(reader, index, prefix, out):
    for ref in iter_children(reader, index):
        name = reader.node_name(ref).decode("utf-8", errors="replace")
        full = f"{prefix}/{name}" if prefix else name
        if ref.is_dir:
            walk(reader, ref.index, full, out)
        else:
            out.append(full)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nup", type=Path, help="path to the .nup file")
    parser.add_argument("-o", "--output", type=Path, default=Path("nup_files.txt"))
    args = parser.parse_args()

    found = []
    with NupReader(str(args.nup)) as reader:
        walk(reader, 0, "", found)

    found.sort()
    args.output.write_text("\n".join(found) + "\n", encoding="utf-8")
    print(f"Wrote {len(found)} paths to {args.output}")


if __name__ == "__main__":
    main()
