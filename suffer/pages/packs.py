from __future__ import annotations
import shutil
from .listpage import ListPage, ItemRow
from ..core import gamepack
from ..core.packs import list_resourcepacks, set_pack_enabled, human_size
from ..ui.liquid import LiquidGlassButton, warn


class ResourcePacksPage(ListPage):
    SUBDIR = "resourcepacks"
    FILTER = "Resource packs (*.zip)"
    SUFFIXES = (".zip",)
    EMPTY_TEXT = "No resource packs"
    ADD_TEXT = "Add pack"
    ICON = "packs"
    HOLE = {"add": "Add black hole pack", "update": "Update black hole pack", "recolour": "Recolour black hole pack"}

    def __init__(self, ctx):
        super().__init__(ctx, "Resource Packs", "Enabled packs are written to the instance's options.txt.")

    def header_buttons(self):
        self.b_hole = LiquidGlassButton(self.HOLE["add"], "palette", "secondary"); self.b_hole.clicked.connect(self.add_hole); self.b_hole.hide()
        self.b_hole.setToolTip("A black hole behind your inventory, the chests and every other window of the game, in the colours of the launcher's theme")
        return [self.b_hole]

    def instance_entries(self, d):
        return list_resourcepacks(d)

    def reload(self, *_, force: bool = False):
        super().reload(force=force)
        inst = self.ctx.selected()
        what = gamepack.state(self.ctx.instance_dir(inst), self.ctx.settings.theme) if inst and gamepack.fits(inst.mc_version) else ""
        if what:
            self.b_hole.setText(self.HOLE[what])
        self.b_hole.setVisible(bool(what))

    def add_hole(self):
        """The launcher's own resource pack, see core/gamepack.py."""
        inst = self.ctx.selected()
        if not inst or not self.b_hole.isEnabled():
            return
        if self.ctx.launcher.busy and self.ctx.launcher.running_id == inst.id:          # the game writes its own list of packs when it closes
            warn(self, "Black hole pack", "Close Minecraft first.", "The game keeps its own list of packs while it is running and would forget this one."); return
        self.b_hole.setEnabled(False)
        d, theme = self.ctx.instance_dir(inst), self.ctx.settings.theme

        def done(_, err):
            if self.closed:
                return
            self.b_hole.setEnabled(True)
            self.reload(force=True)
            if err:
                warn(self, "Black hole pack", "The pack could not be added.", str(err))
            else:
                self.notify("Black hole pack is on", f"Start {inst.name} and open your inventory.", "success")
        self.ctx.tasks.submit(lambda c: gamepack.install(d, theme), done)

    def make_row(self, pack, inst, d):
        kind = "Folder" if pack.kind == "folder" else "ZIP"
        return ItemRow("packs", pack.name, f"{kind}  ·  {human_size(pack.size)}", pack.enabled,
                       lambda on, p=pack, dd=d: self._toggle(p, on, dd), lambda pos, p=pack: self._row_menu(p, pos), "accent2")

    def _toggle(self, pack, on: bool, d):
        set_pack_enabled(d, pack, on); pack.enabled = on
        self._shown = self._signature(self.ctx.selected(), self._entries)
        self.summary.setFullText(self.summary_text(self._entries))

    def summary_text(self, entries):
        on = sum(1 for p in entries if p.enabled)
        return f"{on} of {len(entries)} packs enabled"

    def delete_entry(self, pack):
        if pack.kind == "folder":
            shutil.rmtree(pack.path, ignore_errors=True)
        else:
            pack.path.unlink(missing_ok=True)
