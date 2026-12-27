# Worlds and Screenshots

## Worlds (per selected instance)
* Detected from `saves/*/level.dat`. Name, game version, game mode, hardcore and last-played come from the world's own `level.dat` (parsed with a small,
  bounds-checked NBT reader – corrupt or hostile files only produce an "unreadable" entry). Folder size is computed in the background.
* **Back up** (zip with a manifest, stored in `backups/<instance>/worlds/<world>/`, outside the instance so instance copies/backups do not recurse),
  **Restore** (extracted to a temp folder first; the current world is moved to the instance's `world-restore-undo/` – never deleted; automatic rollback if the swap fails),
  **Export** (standard zip with one top-level folder), **Import** (finds `level.dat` at the root or in exactly one folder; never overwrites – a clash gets a suffix; hostile paths/symlinks are rejected),
  **Delete** (explicit confirmation, offers a backup first and aborts the deletion if that backup fails; only a real world folder directly inside `saves/` can be deleted, never a symlink),
  **Open folder**.
* Changing operations (import / restore / delete) are refused while the game runs for that instance; backups/exports warn first. `session.lock` is never copied.

## Screenshots
* Lists `screenshots/*.png|jpg|jpeg` (newest first). Thumbnails are decoded on worker threads, scaled while reading, cached on disk-free LRU (300) and tiles are created
  lazily (30 at a time while you scroll) so thousands of screenshots stay light on an 8 GB machine.
* Preview with ← → navigation, open location, **export** (copies; never overwrites existing files) and **delete** with confirmation (all paths are validated before anything is deleted).
