import json, tempfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.core.instances import InstanceStore, Instance
from suffer.core.packs import *
from suffer.core.config import Settings

def test_all():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        st = InstanceStore(t); a = st.add(Instance("Test", "1.21.11", "Fabric"))
        assert InstanceStore(t).get(a.id).name == "Test"
        base = st.path_for(a)
        (base/"mods"/"a.jar").write_bytes(b"x"*2048); (base/"mods"/"b.jar.disabled").write_bytes(b"y")
        mods = list_mods(base); assert [(m.name, m.enabled) for m in mods] == [("a", True), ("b", False)]
        p = set_mod_enabled(mods[0].path, False); assert p.name == "a.jar.disabled" and p.exists()
        p = set_mod_enabled(p, True); assert p.name == "a.jar"
        (base/"resourcepacks"/"Foo.zip").write_bytes(b"z"); (base/"resourcepacks"/"DirPack").mkdir()
        (base/"options.txt").write_text('lang:en_us\nresourcePacks:["vanilla"]\nfov:0.5\n')
        packs = list_resourcepacks(base); assert len(packs) == 2 and not any(p.enabled for p in packs)
        foo = [p for p in packs if p.name == "Foo"][0]
        set_pack_enabled(base, foo, True)
        assert get_active_packs(base) == ["vanilla", "file/Foo.zip"]
        txt = (base/"options.txt").read_text(); assert "lang:en_us" in txt and "fov:0.5" in txt
        assert [p.enabled for p in list_resourcepacks(base)] == [False, True]
        set_pack_enabled(base, foo, False); assert get_active_packs(base) == ["vanilla"]
        s = Settings(); s.ram_mb = 8192; s.save(t/"s.json"); assert Settings.load(t/"s.json").ram_mb == 8192
        st.remove(a.id); assert not base.exists()
    assert human_size(2048) == "2.0 KB"
    print("core OK")
test_all()
