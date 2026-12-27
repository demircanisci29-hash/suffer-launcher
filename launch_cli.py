"""Launch an instance WITHOUT the GUI, using exactly the same engine the Play button uses.
Useful to tell engine problems from UI problems:

    python launch_cli.py                                  # list instances
    python launch_cli.py "My instance"                    # install if needed + launch (name or id)
    python launch_cli.py "My instance" --prepare-only     # download/verify only, do not start the game
    python launch_cli.py --version 1.21.4 --loader Vanilla   # temporary instance (not saved)
"""
import argparse
import sys
import time
from pathlib import Path

from suffer import __version__
import os
from suffer.accounts.microsoft import AuthError, MicrosoftAuth
from suffer.accounts.secrets import default_secret_store
from suffer.accounts.store import AccountManager, AccountStore, ensure_default_account
from suffer.core.config import Settings
from suffer.core.instances import Instance, InstanceStore
from suffer.minecraft.launch import LaunchError
from suffer.minecraft.progress import fmt_eta, fmt_speed
from suffer.paths import LOG_DIR, USER_DIR
from suffer.services.engine import JavaError, LaunchConfig, prepare_launch, run_game
from suffer.utils.logging_setup import setup_logging


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("instance", nargs="?", help="instance name or id")
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--version"), ap.add_argument("--loader", default="Vanilla")
    ap.add_argument("--account", help="account username or id (default: the active account)")
    a = ap.parse_args()

    st = Settings.load()
    setup_logging("DEBUG", LOG_DIR)
    store = InstanceStore(Path(st.game_dir))
    if a.version:
        inst = Instance("cli-temp", a.version, a.loader)
    elif not a.instance:
        print(f"Game dir: {st.game_dir}")
        for i in store.items:
            print(f"  {i.name:<30} {i.meta:<24} id={i.id}")
        return 0
    else:
        inst = next((i for i in store.items if a.instance in (i.id, i.name)), None)
        if inst is None:
            print(f"No instance named {a.instance!r}. Run without arguments to list them."); return 2

    cfg = LaunchConfig(Path(st.game_dir), st.java_path, inst.ram_mb or st.ram_mb, inst.ram_min_mb or st.ram_min_mb,
                       inst.jvm_args or st.jvm_args, st.download_limit_kbps, max(1, st.download_workers),
                       launcher_version=__version__)
    game_dir = store.path_for(inst)
    last = [0.0, ""]

    def on_event(e):
        now = time.monotonic()
        if e.message != last[1] or now - last[0] > 0.5:
            last[0], last[1] = now, e.message
            extra = f"  {fmt_speed(e.speed_bps)}  {fmt_eta(e.eta_s)}" if e.speed_bps else ""
            print(f"[{e.stage:<8}] {max(e.percent, 0):5.1f}%  {e.message}{extra}", flush=True)

    try:
        mgr = AccountManager(AccountStore(USER_DIR / "accounts.json"), default_secret_store(USER_DIR),
                             lambda: MicrosoftAuth((os.environ.get("SUFFER_MS_CLIENT_ID") or st.ms_client_id).strip()))
        ensure_default_account(mgr, st.offline_username)
        acc = next((x for x in mgr.store.accounts if a.account in (x.id, x.username)), None) if a.account else mgr.store.active()
        if acc is None:
            print("Account not found. Known accounts:", ", ".join(f"{x.username} ({x.kind_label})" for x in mgr.store.accounts)); return 2
        print(f"Account: {acc.username} ({acc.kind_label})")
        auth = mgr.session_for(acc.id)
        prep = prepare_launch(inst, cfg, auth, game_dir, on_event)
    except (LaunchError, JavaError, AuthError, ValueError) as e:
        print(f"\nFAILED: {e}\nLog: {LOG_DIR / 'launcher.log'}"); return 1
    print(f"\nJava {prep.java.major}: {prep.java.path}")
    for w in prep.warnings:
        print("warning:", w)
    if a.prepare_only:
        print("Prepared OK (not starting the game)."); return 0
    print("Starting Minecraft…\n")
    code, crash = run_game(prep, lambda line: print(line, flush=True))
    print(f"\nGame exited with code {code}")
    if crash:
        print(crash.text())
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
