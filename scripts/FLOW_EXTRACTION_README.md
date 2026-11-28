# Event Flow Extraction and Analysis Scripts

This directory contains three complementary Python scripts for extracting and analyzing OOT event flows from the NUP ROM file.

## Prerequisites

```bash
# Activate venv
source .venv/bin/activate

# Ensure dependencies are installed
pip install -e .
```

You also need:
- **ZsDic.pack** in the project root (or use `extract_zsdic.py` to generate it)
- An OOT NUP ROM file

## Scripts

### 1. `extract_zsdic.py` — Extract ZsDic.pack from NUP

**Purpose**: Extracts the ZSTD dictionaries from the NUP archive.

The game uses ZSTD compression with per-type dictionaries for compressed files. These dictionaries are stored in `Pack/ZsDic.pack.zs` inside the NUP and must be decompressed to use in other tools.

**Usage**:
```bash
python scripts/extract_zsdic.py \
  --nup "The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --output ZsDic.pack
```

**Output**:
- `ZsDic.pack` — Binary SARC archive containing ZSTD dictionaries (IDs 1-4)

### 2. `extract_flows.py` — Extract Event Flow Files from NUP

**Purpose**: Extracts all `.bfevfl.zs` event flow files from the NUP.

The game's event flows (cutscenes, NPC logic, item grants, etc.) are stored compressed in `Event/EventFlow/` directory. This script extracts them all to a local folder.

**Usage**:
```bash
python scripts/extract_flows.py \
  --nup "The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --output ./tmp/flows
```

**Output**:
- `./tmp/flows/*.bfevfl.zs` — Compressed event flow files (still need decompression)

### 3. `dump_all.py` — Decompress and Analyze All Event Flows

**Purpose**: Decompresses event flows and generates human-readable summaries and Graphviz visualizations.

This is the Python equivalent of the Windows `dump_all.ps1` PowerShell script.

**Usage**:

**Option A** — With pre-extracted flows:
```bash
python scripts/extract_flows.py \
  --nup "The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --output ./tmp/flows

python scripts/dump_all.py \
  --nup "ROM.nup" \
  --zsdic ZsDic.pack \
  --input ./tmp/flows \
  --output ./tmp/events \
  --dot  # Optional: generate Graphviz files
```

**Option B** — All-in-one (auto-extract + decompress):
```bash
python scripts/dump_all.py \
  --nup "The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --zsdic ZsDic.pack \
  --output ./tmp/events \
  --dot
```

**Output**:
- `./tmp/events/*.txt` — Parsed event flow structure (human-readable)
- `./tmp/events/*.dot` — Graphviz DOT files (if `--dot` specified)
- `./tmp/events/raw/` — Decompressed binary files

**Visualizing DOT files**:
```bash
# Convert DOT to PNG (requires Graphviz)
dot -Tpng ./tmp/events/Dm_Kokiri_0030.bfevfl.zs.dot -o ./tmp/events/Dm_Kokiri_0030.png

# Or generate all at once
for f in ./tmp/events/*.dot; do
  dot -Tpng "$f" -o "${f%.dot}.png"
done
```

## Cross-Platform

These Python scripts work on **Windows, macOS, and Linux**. The original `dump_all.ps1` was Windows-only PowerShell.

## Example Workflow

```bash
# 1. Extract ZsDic (one-time, if not already present)
python scripts/extract_zsdic.py \
  --nup "ROM.nup" \
  --output ZsDic.pack

# 2. Extract and analyze all flows
python scripts/dump_all.py \
  --nup "ROM.nup" \
  --zsdic ZsDic.pack \
  --output ./tmp/events \
  --dot

# 3. View results
ls -la ./tmp/events/
# Shows: *.txt (summaries), *.dot (graphs), raw/* (binary)
```

## File Format Notes

- **`.bfevfl.zs`** — Compressed event flow (ZSTD + dictionary)
  - Magic: `28 B5 2F FD` (ZSTD frame header)
  - Stored compressed in NUP, need dictionary from `ZsDic.pack`
  - After decompression: `BFEVFL\x00\x00` magic

- **`ZsDic.pack.zs`** — Compressed SARC archive with dictionaries
  - Magic: `28 B5 2F FD` (ZSTD, no dictionary needed)
  - After decompression: `SARC` magic
  - Contains 4 ZSTD dictionaries (IDs 1-4)

- **Event Flow Structure**:
  - **Entry points**: Named entry points (e.g., "Opening_LoadingKokiriForest")
  - **Events**: Nodes in the flow graph (action, switch, fork, join, return, etc.)
  - **Links**: Directed edges between events (next, switch cases, forks)

## See Also

- [event_flow_analysis.md](../docs/event_flow_analysis.md) — Detailed flow format documentation
- [decomp_and_parse.py](./decomp_and_parse.py) — Original single-file analyzer (used by `dump_all.py`)
