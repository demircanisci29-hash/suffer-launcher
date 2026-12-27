from __future__ import annotations
import shutil
from .listpage import ListPage, ItemRow
from ..core.packs import list_resourcepacks, set_pack_enabled, human_size


class ResourcePacksPage(ListPage):
    SUBDIR = "resourcepacks"
    FILTER = "Resource packs (*.zip)"
    SUFFIXES = (".zip",)
    EMPTY_TEXT = "No resource packs"
    ADD_TEXT = "Add pack"
    ICON = "packs"

    def __init__(self, ctx):
        super().__init__(ctx, "Resource Packs", "Enabled packs are written to the instance's options.txt.")

    def instance_entries(self, d):
        return list_resourcepacks(d)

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
