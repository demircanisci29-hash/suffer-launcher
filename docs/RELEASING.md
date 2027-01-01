# Publishing a version

1. Set the version in `suffer/__init__.py`, describe it in `CHANGELOG.md` and `docs/RELEASE_NOTES.md` (the text of the release), adjust the file name in `README.md`.
2. Run the tests (README).
3. Commit, tag and push:

       git tag v0.4.1-dev
       git push origin main v0.4.1-dev

GitHub then builds `Suffer Launcher.exe` on a clean Windows computer (`.github/workflows/windows.yml`), starts it with `--self-test`, creates the release if it does not exist yet and adds the
ZIP file and its checksum. A tag with a hyphen becomes a pre-release. If the self-test fails, nothing is published; the picture of its window is kept with the workflow run.

**In-game menu:** if `ingame_menu/` has changed, run `gradlew` there first; the finished files in `assets/ingame/` are part of the repository.
The same goes for the resource pack: `python tools/make_texture_pack.py` writes `assets/packs/black-hole.zip` (docs/RESOURCE_PACK.md).

**Signing:** the program is not signed, so Windows warns about it, and Smart App Control can block it. With a code signing certificate the place for `signtool` is in
`tools/build_exe.py`, after PyInstaller and before the self-test.

**The web page** <https://demircanisci29-hash.github.io/suffer-launcher/> is `docs/index.html` with the files of `docs/site/`. GitHub publishes the folder `docs` about a minute after every push to `main`.
Its black hole uses the video, colours and light of the in-game menu (`docs/site/site.js`); after a change there, change it here as well.

**Pictures and clips** of the README are in `docs/media/`. The clips are animated WebP files, because GitHub does not play videos of a repository inside a README.
