# Flat NUP RESTBL growth differs from folder output

## Summary

The flat `export_mod` path (`NupChestPatcher`) writes RESTBL size words that are higher than the folder output (`--mod-dir`) for the same seed. Folder output otherwise matches the flat NUP. This is the only known byte-level difference left for seed 6260.

## Affected output

Seed 6260, ROM `The Legend of Zelda Ocarina of Time   U2.0.0.nup`.

- `System/Resource/ResourceSizeTable.Product.100.Nin_Ounce_NVN2.rsizetable.zs`: 5 size words differ. Flat is higher by 1856 or 1888. Entry count matches (219,233).
- `System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs`: matching size words differ.
- `Event/EventFlow/Dm_Awake_{Water,Shadow,Spirit,Fire,Forest}_Get.bfevfl.zs`: differ only from a duplicate copy inside the flat NUP. The first copy matches the folder file. These files are byte-identical to the reference, so growth should not be applied to them.

Example hashes (package 100), flat vs folder:

| Hash | Flat | Folder |
|---|---|---|
| `0x2e530c38` | 28816 | 26960 |
| `0x3de51b99` | 30384 | 28496 |
| `0x5f5552f1` | 28816 | 26960 |
| `0xa166582d` | 31536 | 29680 |
| `0xf88f07c5` | 30576 | 28720 |

## Suspected cause

`NupChestPatcher.update_resource_size_tables` grows RESTBL size words. Growth is idempotent per instance (`_grown_base[(file_index, path)] + growth`), but the base is read from the on-disk table, not the untouched source NUP. Two suspected problems:

1. Growth is applied twice on the flat path, or a new patcher instance stacks growth on an already-grown NUP. An earlier measurement showed +1024 on hash `0x4adc3c5` before the shared-instance fix. This has not been re-measured.
2. Growth is recorded for byte-identical files (`Dm_Awake_*`), which should be skipped by comparing decompressed lengths first.

This is a hypothesis. It has not been confirmed with a call-count trace.

## Reproduction

```sh
PYTHONPATH=src:nup/tools/nup .venv/bin/python -m oot_randomizer.cli randomize \
  --rom "/Users/jacob/Desktop/Roms/The Legend of Zelda Ocarina of Time + U2/The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --seed 6260 --output /tmp/verify6260/flat_cur.nup

PYTHONPATH=src:nup/tools/nup .venv/bin/python -m oot_randomizer.cli randomize \
  --rom "/Users/jacob/Desktop/Roms/The Legend of Zelda Ocarina of Time + U2/The Legend of Zelda Ocarina of Time   U2.0.0.nup" \
  --seed 6260 --mod-dir /tmp/verify6260/mods/cur
```

Compare each folder romfs file with the flat NUP copies using `NupReader` and `nup_mod_export._romfs_files`. Compare RESTBL entries by CRC hash, not index, since entry counts can differ.

Use the absolute ROM path. Relative paths raise `FileNotFoundError`.

## Next steps

1. Count calls to `update_resource_size_tables` on the flat path for seed 6260 with a scratch wrapper, entered via `oot_randomizer.cli.main`.
2. Base flat growth on the untouched source NUP (`_base_len`-style read of the RESTBL).
3. Skip growth for files whose decompressed length is unchanged.
4. Re-run the parity check. Target: folder romfs byte-identical to the flat NUP for seed 6260.

## Impact

The folder-output feature is otherwise complete. This bug affects only RESTBL size accounting in the flat path. Runtime impact has not been assessed.
