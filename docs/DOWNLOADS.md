# Download Center

One place for everything the launcher downloads (Downloads page).

* **Live progress** per job: bytes, files, speed (4 s moving average), time left, current file.
* **Pause / resume**: pausing closes the connection and keeps the `.part` file; resuming continues with an HTTP `Range` request.
  If a server ignores `Range`, the file restarts from the beginning and the job is flagged "cannot resume mid-file" (shown while paused).
* **Cancel**, **Retry** (queued jobs; actions started elsewhere – launch/install/mod install – are simply started again), **Remove**.
* **Queue**: jobs created with *Download version* wait for a free slot (Settings → Simultaneous downloads, 1–4). The game's own file
  downloads always use several connections (Settings → download workers); a global **speed limit** (Settings) is shared by all jobs.
* **Tracked jobs**: game preparation (Minecraft, loaders, Java runtime) and mod installs report into the same list and can be paused/cancelled
  here. They only show up (and are only written to the history) if something really had to be downloaded.
* **Integrity**: every file is checked against the provider's sha1/size; a mismatch fails the job and nothing corrupted is kept.
* **History**: last 200 finished/failed/cancelled jobs (`~/.suffer_launcher/downloads-history.json`).
