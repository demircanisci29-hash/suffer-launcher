# Mods, Mod Store and instance tools

## Mod Store
* **Modrinth** works without a key (unique User-Agent, request throttling, 429 handling). Search is filtered by the selected instance's
  Minecraft version and loader (Quilt also shows Fabric mods).
* **CurseForge** needs *your own* API key (Settings → Mods, or `SUFFER_CURSEFORGE_API_KEY`). The key is stored like sign-in tokens and
  is never logged. If an author disabled third-party downloads the file is shown as **not downloadable** with a link to the project page –
  the launcher never works around that.
* Installing resolves **required dependencies** (cycle-safe), warns about declared incompatibilities with installed mods, shows the plan
  before downloading, verifies every file (sha1/size), accepts downloads only from the provider's own CDN over https, rejects unsafe
  file names, and removes everything it already downloaded if any file fails.
* Dependencies are installed into the instance's **dependency list** (same mechanism as per-version mod sets) and remember which mod needs them;
  removing a mod offers to remove dependencies nothing needs any more.
* **Updates**: Modrinth matches installed jars by hash (also mods you added by hand); CurseForge uses the install record. Pre-releases are
  ignored unless no release exists. A failed update keeps the old file; a disabled mod stays disabled. A mod is only updated to a version for the
  same loader, also in a Vanilla instance, which has no loader of its own.
* **Vanilla** instances accept mods but Minecraft does not load them there. The install window says so and names the loader the file is for. The Mods page of such an instance has a button *Choose a loader*.
* Mods that were copied into the folder count as installed (Modrinth recognises them by hash), so they are not installed a second time as a dependency.
* **History**: every install/update/remove is recorded (last 500 events) per instance.

## Problems detection (Mods page → Problems)
Reads fabric.mod.json / quilt.mod.json / mods.toml / neoforge.mods.toml and reports: wrong loader, duplicate mod ids, missing or disabled
required dependencies, dependency/Minecraft version ranges not satisfied, declared `breaks`/incompatible mods.
Mods that are packed inside another mod's file count as present. It is a heuristic: it can miss things and can warn about setups that still work.

## From Vanilla to a loader
Every combination of Minecraft version and loader has its own set of mods. When an instance changes from Vanilla to a loader, the mods of its Vanilla set for the same Minecraft version come along (`suffer/mods/adopt.py`):
* Files that the loader can read move to its set. Files for another loader and files that are no mods stay where they are, and the message says how many.
* Of several files of the same mod the newest stays on. Mods that another one declares as incompatible (`breaks`) and mods whose requirements are missing are switched off, so that the game can start. Nothing is deleted;
  every one of them can be switched on again on the Mods page.
* Before version 0.5 they did not come along and were only visible as "stored" in the last line of the Mods page. For such instances *Launch* asks once: **Use them**, **Start without them** or **Cancel**. The Mods page shows
  the button *Use … stored mods* as long as there are any.

## Instances (Instances page → ⋯)
Duplicate · Export/Import (`.zip`, worlds optional, machine-specific Java path not exported, hostile archives rejected) ·
Backups (whole instance; restore replaces files only after the backup is fully extracted, with rollback) · Per-instance Java/RAM/JVM args ·
Custom icon (PNG/JPEG ≤ 2 MB) · Change version/loader (mods follow per-version sets).
