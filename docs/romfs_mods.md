# RomFS and loose-file mods

This explains what the RomFS is, how the randomizer writes its changes as a loose-file mod, and how to load that mod into Eden or Lichii.

## What the RomFS is

The game's data lives in a RomFS: a read-only tree of files addressed by path, such as `Pack/Actor/Item_Hookshot.pack.zs` or `Banc/Market/Market_Adult_Static.bcett.byml.zs`. Paths are relative to the RomFS root and use `/` separators. Most files are zstd-compressed (`.zs`), and the game reads them by path.

A `.nup` file is a packed copy of that tree, with a table of contents (TOC) that maps each path to its bytes. The randomizer reads and writes `.nup` files through the `nup` tools in `nup/tools/nup`. See `nup/SPEC.md` for the format.

## Two ways to ship a randomized game

| Output | Option | What it contains |
| --- | --- | --- |
| Patched ROM copy | `--output PATH` (default) | A full `.nup` with the changes written into it. About the size of the source file. |
| Loose-file mod | `--mod-dir DIR` | Only the RomFS files that changed or are new, under `romfs/`. Much smaller. |

Both come from the same patched data. The randomizer writes the changes to a scratch copy, then compares it with the source.

## How the loose-file mod is built

The export is in `src/oot_randomizer/nup_mod_export.py`:

1. `_romfs_index` walks every package's RomFS directory and maps each path to its file index. If a path appears in several packages, the first copy is kept.
2. `changed_romfs_files` compares the source and patched indexes. A file counts as changed when it is new, or when its stored size and SHA-256 in the TOC differ. Unchanged files are skipped.
3. `export_mod` deletes any old `romfs/` folder under the mod directory, then writes each changed file to the same relative path it has in the RomFS.

When the randomizer runs with `--mod-dir DIR`, the output goes to `DIR/<stem>_seed<N>/`:

```
<stem>_seed<N>/
    romfs/                  changed and new RomFS files, at their RomFS paths
    <stem>.json             randomization manifest
    <stem>.patch.json       patch manifest
    <stem>.spoiler.*        spoiler log
```

The `romfs/` folder is written from a staged overlay (`src/oot_randomizer/staged_romfs.py`). Its `commit` method writes only the files whose bytes differ from the base game, so the output matches what a ROM copy would contain.

## Loading the mod into Eden or Lichii

Eden and Lichii load a RomFS mod from the title's mod folder:

```
load/<TitleID>/<mod name>/romfs/
```

For Ocarina of Time Remake the title ID is `0400486024DEC000`, so the folder is:

```
load\0400486024DEC000\<mod name>\romfs\
```

To install:

1. Run the randomizer with `--mod-dir`:

   ```bash
   oot-randomizer --rom "/path/to/The Legend of Zelda Ocarina of Time   U2.0.0.nup" --seed 12345 --mod-dir "/path/to/mods"
   ```

2. Copy the `romfs` folder from `<stem>_seed<N>/` into the emulator's `load\0400486024DEC000\<mod name>\` folder. The `romfs` folder must sit directly inside the mod folder.
3. Start the game. Eden or Lichii reads each loose file in place of the base game file with the same path.

Paths in the mod match the package RomFS root exactly, so a file at `Pack/Actor/Item_Hookshot.pack.zs` in the mod replaces the base file at that path. Other files are not touched.

## Notes

- Only one mod folder for this title should set a given file. If two mods change the same path, the one the emulator loads last wins.
- The manifests and spoiler log are for reference. The emulator does not read them.
- To check that the mod matches a seed, compare the `romfs/` file list with the patch manifest.
