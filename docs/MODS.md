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
* **Vanilla** instances accept mods but Minecraft does not load them there. The install window says so and names the loader the file is for.
* Mods that were copied into the folder count as installed (Modrinth recognises them by hash), so they are not installed a second time as a dependency.
* **History**: every install/update/remove is recorded (last 500 events) per instance.

## Problems detection (Mods page → Problems)
Reads fabric.mod.json / quilt.mod.json / mods.toml / neoforge.mods.toml and reports: wrong loader, duplicate mod ids, missing or disabled
required dependencies, dependency/Minecraft version ranges not satisfied, declared `breaks`/incompatible mods.
It is a heuristic: it can miss things (e.g. nested jars) and can warn about setups that still work.

## Instances (Instances page → ⋯)
Duplicate · Export/Import (`.zip`, worlds optional, machine-specific Java path not exported, hostile archives rejected) ·
Backups (whole instance; restore replaces files only after the backup is fully extracted, with rollback) · Per-instance Java/RAM/JVM args ·
Custom icon (PNG/JPEG ≤ 2 MB) · Change version/loader (mods follow per-version sets).
