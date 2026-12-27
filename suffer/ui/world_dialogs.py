from __future__ import annotations
from ..core.packs import human_size
from ..worlds import manager as wm
from .busy import run_with_progress
from .instance_dialogs import BackupListDialog
from .liquid import ask, tell, warn


class WorldBackupsDialog(BackupListDialog):
    def __init__(self, ctx, inst, world, parent=None):
        super().__init__(f"Backups of “{world.name}”", "Restoring replaces the world with the backup. The world as it is now is kept in the instance's “world-restore-undo” folder.",
                         "Optional label", "No backups of this world yet.", parent)
        self.ctx, self.inst, self.world = ctx, inst, world
        self.root = ctx.store.backups_dir / inst.id / "worlds"
        self._fill()

    def items(self):
        return wm.list_world_backups(self.root, self.world.folder)

    def describe(self, b) -> str:
        return human_size(b.size)

    def remove(self, b):
        wm.delete_backup(b.path)

    def _running(self) -> bool:
        if self.ctx.launcher.busy and self.ctx.launcher.running_id == self.inst.id:
            warn(self, "Worlds", "Close Minecraft first.")
            return True
        return False

    def _create(self):
        d, folder, root, lab = self.ctx.instance_dir(self.inst), self.world.folder, self.root, self.name.text().strip()
        run_with_progress(self, self.ctx, "Backing up world", lambda c: wm.backup_world(d, folder, root, lab, lambda a, t, f: c.progress(100 * a / max(t, 1), f), c.cancel),
                          lambda r, e: (warn(self, "Backup failed", e) if e and e != "Cancelled" else None, self.name.clear(), self._fill()))

    def _restore(self, b):
        if self._running():
            return
        if not ask(self, "Restore backup", f"Replace “{self.world.name}” with this backup?", yes="Restore", danger=True, info="Changes made since will be moved to the undo folder."):
            return
        d, folder, path = self.ctx.instance_dir(self.inst), self.world.folder, b.path

        def done(res, e):
            if e and e != "Cancelled":
                warn(self, "Restore failed", e)
            elif not e:
                tell(self, "Restore", "World restored.", "success", f"The previous version was kept in:\n{res}" if res else "")
            self.accept()
        run_with_progress(self, self.ctx, "Restoring world", lambda c: wm.restore_world(d, folder, path, lambda a, t, f: c.progress(100 * a / max(t, 1), f), c.cancel), done)
