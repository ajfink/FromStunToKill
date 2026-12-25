"""Tool discovery, install providers, the setup wizard and the launcher core (all without touching the machine)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from fstk.config.profile import Profile
from fstk.install import discover as disc
from fstk.install import providers as prov
from fstk.install import wizard as wiz
from tests.fake_tools import existing_executable, fake_tool

ROOT = Path(__file__).resolve().parents[2]


_REAL_LOCATIONS = disc._locations
_REAL_GUI_PATH = disc.GUI_PATH


@pytest.fixture(autouse=True)
def _no_system_tools(monkeypatch):
    """Discovery also looks in fixed system folders (/usr/bin/7z, /opt/homebrew/bin, Program Files). The tests stand
    in a made-up machine, so only the made-up tools may be found: a CI runner has 7-Zip and FFmpeg in /usr/bin, which
    the tests found as "known location" (GitHub, 2026-12-17). Kept: the machine's own tools folder and ``~`` paths,
    both inside the test's folders."""
    def locations(name, system, tools):
        return [p for p in _REAL_LOCATIONS(name, system, tools) if p.startswith(("~", "%", str(tools)))]

    monkeypatch.setattr(disc, "_locations", locations)
    # the folders a double-clicked launcher adds to PATH (/opt/homebrew/bin ...): a macOS runner has 7-Zip there
    monkeypatch.setattr(disc, "GUI_PATH", {})


def _exe(path: Path) -> Path:
    if path.suffix.lower() == ".exe":
        return existing_executable(path)
    return fake_tool(path, "pass\n")


# ---------------------------------------------------------------- discovery

def test_discover_prefers_environment_then_path_then_known_locations(tmp_path):
    venv = tmp_path / "venv" / "bin"
    existing_executable(venv / "vspipe")
    on_path = tmp_path / "path"
    _exe(on_path / "vspipe")
    found = disc.discover("vspipe", system="linux", env={"PATH": str(on_path)}, home=tmp_path, venv_bin=venv)
    assert [f.how for f in found] == ["this environment", "PATH"]


def test_discover_finds_mac_homebrew_and_orc_app_without_running_anything(tmp_path):
    assert disc.discover("orc", system="macos", env={"PATH": ""}, home=tmp_path) == []
    cli = existing_executable(tmp_path / "Applications" / "orc-gui.app" / "Contents" / "MacOS" / "orc-cli")
    found = disc.discover("orc", system="macos", env={"PATH": ""}, home=tmp_path)
    assert [Path(f.path) for f in found] == [cli]


def test_discover_windows_locations_need_their_environment_variables(tmp_path):
    exe = _exe(tmp_path / "pf" / "Decode-Orc" / "bin" / "orc-cli.exe")
    env = {"PATH": "", "ProgramFiles": str(tmp_path / "pf")}
    assert [Path(f.path) for f in disc.discover("orc", system="windows", env=env, home=tmp_path)] == [exe]
    assert disc.discover("orc", system="windows", env={"PATH": ""}, home=tmp_path) == []


def test_search_path_adds_the_folders_a_double_click_cannot_see(tmp_path, monkeypatch):
    monkeypatch.setattr(disc, "GUI_PATH", _REAL_GUI_PATH)       # this test is about the real list
    path = disc.search_path("macos", {"PATH": os.pathsep.join(["/usr/bin"])}, tmp_path)
    parts = path.split(os.pathsep)
    assert parts[0] == "/usr/bin"                       # what the process was given is never dropped or reordered
    assert "/opt/homebrew/bin" in parts and "/opt/local/bin" in parts
    assert tmp_path / ".local" / "bin" in [Path(part) for part in parts]
    assert "/opt/homebrew/bin" not in disc.search_path("windows", {"PATH": "C:/w"}, tmp_path)
    assert "/home/linuxbrew/.linuxbrew/bin" in disc.search_path("linux", {"PATH": ""}, tmp_path)
    once = disc.search_path("macos", {"PATH": "/opt/homebrew/bin"}, tmp_path).split(os.pathsep)
    assert once.count("/opt/homebrew/bin") == 1


def test_a_tool_on_a_homebrew_style_path_is_found_with_no_PATH_at_all(tmp_path):
    """The real macOS case: Finder gives the launcher the system PATH, so Homebrew must be searched by location."""
    brew = tmp_path / "opt" / "homebrew" / "bin"
    fake = _exe(brew / "7zz")
    monkey = {"macos": (str(brew),)}
    original, disc.GUI_PATH = disc.GUI_PATH, monkey
    try:
        found = disc.discover("sevenzip", system="macos", env={"PATH": ""}, home=tmp_path)
    finally:
        disc.GUI_PATH = original
    assert [Path(f.path) for f in found] == [fake]


def test_sevenzip_is_looked_for_where_it_really_lives_on_a_mac():
    spots = _REAL_LOCATIONS("sevenzip", "macos", Path("/t"))
    assert "/opt/homebrew/bin/7zz" in spots and "/usr/local/bin/7z" in spots
    assert _REAL_LOCATIONS("sevenzip", "linux", Path("/t")) != []


def test_a_shared_tools_folder_serves_every_machine(tmp_path):
    shared = tmp_path / "shared" / "tools"
    shared.mkdir(parents=True)
    (shared / "7zz").write_text("", encoding="utf-8")        # no exec bit: a Windows share often drops it
    found = disc.discover("sevenzip", system="macos", env={"PATH": ""}, home=tmp_path, extra_dirs=[shared])
    assert [f.how for f in found] == ["shared folder"] and Path(found[0].path) == shared / "7zz"


def test_tools_dir_is_per_machine_never_the_app_folder(tmp_path):
    assert disc.tools_dir("windows", {"LOCALAPPDATA": str(tmp_path / "L")}, tmp_path) == tmp_path / "L" / "fstk" / "tools"
    assert "Application Support" in str(disc.tools_dir("macos", {}, tmp_path))
    assert disc.tools_dir("linux", {"XDG_DATA_HOME": str(tmp_path / "x")}, tmp_path) == tmp_path / "x" / "fstk" / "tools"


# ---------------------------------------------------------------- providers

def test_install_commands_per_manager_and_ffprobe_rides_with_ffmpeg():
    assert prov.install_command("ffmpeg", "winget")[:3] == ["winget", "install", "-e"]
    assert prov.install_command("ffprobe", "brew") == prov.install_command("ffmpeg", "brew")
    assert prov.install_command("ffmpeg", "dnf") is None            # needs RPM Fusion: guidance only
    assert prov.install_command("orc", "brew") is None              # Orc is fetched from its release, not a manager


def test_detect_manager_uses_the_given_path():
    which = lambda name, path=None: "/x/" + name if name == "brew" else None  # noqa: E731
    assert prov.detect_manager("macos", {"PATH": "p"}, which) == "brew"
    assert prov.detect_manager("windows", {"PATH": "p"}, which) is None


def test_homebrew_is_found_by_its_own_location_when_it_is_not_on_PATH():
    nothing = lambda name, path=None: None                                    # noqa: E731
    assert prov.find_manager("macos", {"PATH": ""}, nothing, lambda p: False) is None
    found = prov.find_manager("macos", {"PATH": ""}, nothing, lambda p: p == "/opt/homebrew/bin/brew")
    assert found == ("brew", "/opt/homebrew/bin/brew")
    assert prov.detect_manager("macos", {"PATH": ""}, lambda n, path=None: "/usr/local/bin/brew") == "brew"


def test_the_install_runs_the_manager_that_was_actually_found():
    assert prov.install_command("sevenzip", "brew", "/opt/homebrew/bin/brew") == \
        ["/opt/homebrew/bin/brew", "install", "sevenzip"]
    assert prov.install_command("ffmpeg", "apt", "/usr/bin/apt-get")[:2] == ["sudo", "/usr/bin/apt-get"]
    assert prov.install_command("ffmpeg", "brew") == ["brew", "install", "ffmpeg"]
    assert prov.install_command("orc", "brew", "/opt/homebrew/bin/brew") is None


def test_guidance_names_the_version_pin_and_the_mac_quarantine_step():
    text = prov.guidance("orc", "macos")
    assert "2.11.1" in text and "xattr" in text
    assert "libx265" in prov.guidance("ffmpeg", "linux")


def test_mac_guidance_says_how_to_install_7zip():
    assert "brew install sevenzip" in prov.guidance("sevenzip", "macos")
    assert "winget" in prov.guidance("sevenzip", "windows")


def test_flatpak_wrapper_runs_orc_cli_inside_the_flatpak(tmp_path):
    wrapper = prov.write_orc_flatpak_wrapper(tmp_path / "tools")
    text = wrapper.read_text(encoding="utf-8")
    assert prov.ORC_FLATPAK in text and "--command=orc-cli" in text and "--filesystem=host" in text


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not expose POSIX executable permission bits")
def test_flatpak_wrapper_is_executable_on_posix(tmp_path):
    wrapper = prov.write_orc_flatpak_wrapper(tmp_path / "tools")
    assert wrapper.stat().st_mode & stat.S_IXUSR


def test_flatpak_probe_and_x265_probe_fail_safe():
    assert prov.flatpak_has_orc(lambda cmd: 0) is True
    assert prov.flatpak_has_orc(lambda cmd: 1) is False

    def missing(cmd):
        raise OSError("no flatpak")

    assert prov.flatpak_has_orc(missing) is False
    assert prov.ffmpeg_has_x265("ffmpeg", lambda cmd: " V..... libx265 HEVC") is True
    assert prov.ffmpeg_has_x265("ffmpeg", lambda cmd: " V..... libx264") is False
    assert prov.ffmpeg_has_x265("ffmpeg", missing) is None


# ---------------------------------------------------------------- console

def test_console_never_asks_or_installs_when_not_interactive():
    c = wiz.Console(interactive=False, ask_fn=lambda q: pytest.fail("asked"), out=lambda t: None)
    assert c.ask("x?", "d") == "d"
    assert c.confirm("ok?") is False
    assert wiz.Console(interactive=False, assume_yes=True, out=lambda t: None).confirm("ok?") is True


def test_console_default_and_eof():
    answers = iter(["", "n"])
    c = wiz.Console(ask_fn=lambda q: next(answers), out=lambda t: None)
    assert c.confirm("go?") is True
    assert c.confirm("go?") is False

    def eof(question):
        raise EOFError

    assert wiz.Console(ask_fn=eof, out=lambda t: None).ask("x?", "dflt") == "dflt"


# ---------------------------------------------------------------- wizard

def _fake_machine(tmp_path: Path):
    bin_dir = tmp_path / "bin"
    for name in ("ffmpeg", "ffprobe"):
        _exe(bin_dir / name)
    env = {"PATH": str(bin_dir), "XDG_DATA_HOME": str(tmp_path / "data")}
    return env, bin_dir


def _doctor_ok(profile):
    return {"ok": True, "checks": [{"name": "x", "status": "PASS", "detail": ""}]}


def test_setup_creates_a_profile_with_the_tools_it_found_and_never_installs_when_check_only(tmp_path):
    env, _ = _fake_machine(tmp_path)
    lines: list[str] = []
    console = wiz.Console(interactive=False, out=lines.append)
    path = tmp_path / "profile" / "machine.json"
    result = wiz.run_setup(console, profile_path=path, system="linux", env=env, home=tmp_path,
                           run=lambda c: pytest.fail("ran " + " ".join(c)),
                           run_text=lambda c: " V..... libx265", install=False, doctor=_doctor_ok,
                           venv_bin=tmp_path / "nope")
    assert result.ok and result.created and path.is_file()
    prof = Profile.load(path)
    assert Path(prof.tool("ffmpeg")).stem == "ffmpeg" and Path(prof.tool("ffprobe")).stem == "ffprobe"
    assert any("[setup]" in n for n in prof.notes)


def test_setup_check_only_writes_nothing(tmp_path):
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "profile" / "machine.json"
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, system="linux", env=env,
                  home=tmp_path, run_text=lambda c: "", check_only=True, doctor=_doctor_ok, venv_bin=tmp_path / "x")
    assert not path.exists()


def test_setup_keeps_a_valid_configured_tool_on_a_second_run(tmp_path):
    env, bin_dir = _fake_machine(tmp_path)
    path = tmp_path / "profile" / "machine.json"
    kw = {"profile_path": path, "system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265",
          "install": False, "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), **kw)
    first = Profile.load(path).tool("ffmpeg")
    other = _exe(tmp_path / "other" / "ffmpeg")
    env["PATH"] = os.pathsep.join((str(other.parent), str(bin_dir)))
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), **kw)
    assert Profile.load(path).tool("ffmpeg") == first


def test_setup_offers_the_package_manager_install_and_only_after_confirmation(tmp_path):
    env = {"PATH": str(tmp_path / "pm"), "XDG_DATA_HOME": str(tmp_path / "data")}
    apt_get = _exe(tmp_path / "pm" / "apt-get")
    ran: list[list[str]] = []

    def run(cmd):
        if cmd[0] == "flatpak":                      # the read-only "is Orc installed as a Flatpak" probe
            return 1
        ran.append(cmd)
        if cmd[-1] == "ffmpeg":                      # the package installs what it names
            _exe(tmp_path / "pm" / "ffmpeg")
            _exe(tmp_path / "pm" / "ffprobe")
        else:
            _exe(tmp_path / "pm" / "7z")
        return 0

    path = tmp_path / "p" / "machine.json"
    declined = wiz.Console(ask_fn=lambda q: "n", out=lambda t: None)
    wiz.run_setup(declined, profile_path=path, system="linux", env=env, home=tmp_path, run=run,
                  run_text=lambda c: " libx265", doctor=_doctor_ok, venv_bin=tmp_path / "x")
    assert ran == []
    accepted = wiz.Console(assume_yes=True, ask_fn=lambda q: "", out=lambda t: None)
    wiz.run_setup(accepted, profile_path=path, system="linux", env=env, home=tmp_path, run=run,
                  run_text=lambda c: " libx265", doctor=_doctor_ok, venv_bin=tmp_path / "x",
                  orc_installer=lambda *a, **k: False)
    # the made-up machine has neither FFmpeg nor 7-Zip (system folders are not searched in these tests)
    assert all(Path(c[1]).stem.casefold() == apt_get.stem.casefold() for c in ran)
    normalized = [(c[0], Path(c[1]).stem.casefold(), *c[2:]) for c in ran]
    assert normalized == [("sudo", "apt-get", "install", "-y", "ffmpeg"),
                         ("sudo", "apt-get", "install", "-y", "p7zip-full")]


def test_setup_takes_a_tool_from_the_shared_folder_when_the_machine_has_none(tmp_path):
    shared = tmp_path / "shared"
    (shared / "tools").mkdir(parents=True)
    (shared / "tools" / "7zz").write_text("", encoding="utf-8")
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, **kw)
    prof = Profile.load(path)
    assert prof.tools.get("sevenzip") is None           # not shared with this profile yet
    prof.shared_root = shared
    prof.save(path)
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, **kw)
    assert Path(Profile.load(path).tool("sevenzip")) == shared / "tools" / "7zz"


def test_setup_restores_a_damaged_profile_from_its_backup(tmp_path):
    """CP152: the prompt promised a .bak and wrote defaults; a readable backup is now put back instead."""
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"profile_path": path, "system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265",
          "install": False, "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), **kw)
    prof = Profile.load(path)
    prof.media_root = tmp_path / "media-on-the-big-disk"
    prof.save()                                         # .bak: the first profile
    prof.save()                                         # .bak: the profile with the chosen media root
    wanted = Profile.load(path).media_root
    path.write_text("{", encoding="utf-8")              # machine.json truncated to a single brace
    lines: list[str] = []
    result = wiz.run_setup(wiz.Console(ask_fn=lambda q: "y", out=lines.append), **kw)
    assert result.restored_from == path.with_name(path.name + ".bak")
    assert Profile.load(path).media_root == wanted      # the settings survived, they are not defaults
    assert list(path.parent.glob(path.name + ".bad-*"))  # the damaged file is still there to look at
    assert any("Restored" in line for line in lines)


def test_setup_will_not_replace_a_damaged_profile_without_a_readable_backup(tmp_path):
    """Non-interactive setup refuses (it used to write defaults over the operator's settings)."""
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"profile_path": path, "system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265",
          "install": False, "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), **kw)
    path.write_text("{", encoding="utf-8")
    path.with_name(path.name + ".bak").write_text("{", encoding="utf-8")
    refused = wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), **kw)
    assert refused.problems and path.read_text(encoding="utf-8") == "{"
    fresh = wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), reset_profile=True, **kw)
    assert fresh.created and Profile.load(path)          # --reset-profile is the deliberate way out


def test_user_path_for_a_mac_app_bundle_becomes_its_cli(tmp_path):
    cli = existing_executable(tmp_path / "orc-gui.app" / "Contents" / "MacOS" / "orc-cli")
    assert wiz._resolve_user_path("orc", f'"{tmp_path / "orc-gui.app"}"') == str(cli)
    assert wiz._resolve_user_path("orc", str(tmp_path / "missing")) is None


# ---------------------------------------------------------------- launcher core

@pytest.fixture
def launch(monkeypatch):
    spec = importlib.util.spec_from_file_location("fstk_launch_under_test", ROOT / "tools" / "fstk_launch.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    yield mod
    sys.modules.pop(spec.name, None)


def test_launcher_pins_the_locked_plugin_set(launch):
    reqs = launch.requirements()
    pins = {n: i["version"] for n, i in launch.lock()["packages"].items()}
    assert pins["vapoursynth-tivtc"] and f"vapoursynth-tivtc=={pins['vapoursynth-tivtc']}" in reqs
    assert f"vsjetpack=={pins['vsjetpack']}" in reqs
    assert not [r for r in reqs if r.startswith(("vapoursynth>=", "vsjetpack>="))]
    assert any(r.startswith("PySide6") for r in reqs)           # extras are installed too


def test_every_locked_package_is_declared_by_pyproject(launch):
    import tomllib
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    declared = {launch._name(r) for r in meta["optional-dependencies"]["media"]}
    assert set(launch.lock()["packages"]) == declared


def test_vendored_macos_wheels_match_their_recorded_hashes(launch):
    lock = launch.lock()
    assert lock["macos_min_version"] >= 15 and len(lock["packages"]) == 12
    for name, info in lock["packages"].items():
        data = (launch.LOCK_FILE.parent / info["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == info["sha256"], name
        assert len(data) == info["size"], name
        assert info["upstream"].startswith("https://github.com/"), name
        assert "arm64" in info["file"] or info["file"].endswith("-any.whl"), name


def test_vendored_wheels_are_used_only_on_apple_silicon_and_only_when_verified(launch, monkeypatch, tmp_path):
    monkeypatch.setattr(launch, "system", lambda: "linux")
    assert launch.vendored_wheels() is None
    monkeypatch.setattr(launch, "system", lambda: "macos")
    monkeypatch.setattr(launch.platform, "machine", lambda: "arm64")
    wheels = launch.vendored_wheels()
    assert wheels and len(wheels) == 12 and all(w.is_file() for w in wheels)
    # a tampered copy is refused (PyPI is used instead), never installed
    fake = tmp_path / "vendor" / "vapoursynth-plugins"
    (fake / "macos-arm64").mkdir(parents=True)
    lock = json.loads(launch.LOCK_FILE.read_text(encoding="utf-8"))
    first = next(iter(lock["packages"].values()))
    (fake / first["file"]).write_bytes(b"tampered")
    (fake / "LOCK.json").write_text(json.dumps({"packages": {"x": first}}), encoding="utf-8")
    monkeypatch.setattr(launch, "LOCK_FILE", fake / "LOCK.json")
    assert launch.vendored_wheels() is None


def test_launcher_keeps_everything_outside_the_app_folder(launch, monkeypatch, tmp_path):
    monkeypatch.setattr(launch.Path, "home", classmethod(lambda cls: tmp_path))
    for system in ("windows", "macos", "linux"):
        monkeypatch.setattr(launch, "system", lambda s=system: s)
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        assert tmp_path in launch.venv_dir().parents
        assert launch.APP not in launch.venv_dir().parents
    env = launch.child_env()
    assert env["PYTHONPATH"].split(launch.os.pathsep)[0] == str(launch.APP / "src")
    assert str(launch.APP) not in env["PYTHONPYCACHEPREFIX"]


def test_launcher_rejects_unsupported_python(launch, monkeypatch, capsys):
    monkeypatch.setattr(launch, "python_ok", lambda: False)
    assert launch.main([]) == 3
    assert "3.12 to 3.15" in capsys.readouterr().out


def test_each_platform_has_a_launcher_that_reaches_the_core():
    cmd = (ROOT / "FromStunToKill.cmd").read_text(encoding="utf-8")
    assert "tools\\launch.ps1" in cmd
    ps1 = (ROOT / "tools" / "launch.ps1").read_text(encoding="utf-8")
    assert "fstk_launch.py" in ps1 and "SHA256" in ps1 and "3.12" in ps1
    # GitHub serves SHA256SUMS as application/octet-stream: Windows PowerShell 5.1 returns bytes, which must be decoded
    # before the lines are searched (a PC without Python stopped with "no Python 3.12 build for x86_64-pc-windows-msvc").
    assert "-is [byte[]]" in ps1 and "GetString($reply.Content)" in ps1
    for name in ("FromStunToKill.command", "FromStunToKill.sh"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert text.startswith("#!/bin/sh") and "tools/launch.sh" in text
    sh = (ROOT / "tools" / "launch.sh").read_text(encoding="utf-8")
    assert "fstk_launch.py" in sh and "sha256" in sh


# ---------------------------------------------------------------- first Mac run (debug bundle 2026-11-23)

def _profile_with_vspipe(tmp_path: Path, venv_bin: Path) -> Path:
    env, _ = _fake_machine(tmp_path)
    existing_executable(venv_bin / "vspipe")
    existing_executable(venv_bin / "vapoursynth")
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": venv_bin, "run": lambda _cmd: 0}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, **kw)
    assert Path(Profile.load(path).tool("vspipe")).parent == venv_bin
    return path


def test_setup_runs_vapoursynth_config_when_vspipe_exits_non_zero(tmp_path):
    """The Mac's vspipe exited 1 ("Python executable and library path couldn't be determined") until
    `vapoursynth config` had run for that environment."""
    venv_bin = tmp_path / "fake-env" / "bin"
    path = _profile_with_vspipe(tmp_path, venv_bin)
    configured = {"done": False}
    calls: list[list[str]] = []

    def run(cmd):
        calls.append(cmd)
        if cmd[-1] == "config":
            configured["done"] = True
            return 0
        if cmd[-1] == "--version" and Path(cmd[0]).stem == "vspipe":
            return 0 if configured["done"] else 1
        return 1                                   # the flatpak probe etc.

    lines: list[str] = []
    res = wiz.run_setup(wiz.Console(interactive=False, out=lines.append), profile_path=path, system="linux",
                        env={"PATH": ""}, home=tmp_path, run=run, run_text=lambda c: " libx265", install=False,
                        doctor=_doctor_ok, venv_bin=venv_bin)
    assert [str(venv_bin / "vapoursynth"), "config"] in calls
    assert "vapoursynth config" in res.changes
    assert not [x for x in res.problems if "vspipe" in x]          # (Orc is absent in this fake machine)
    assert any("vspipe now runs" in ln for ln in lines)


def test_setup_leaves_a_working_vspipe_alone_and_check_only_never_configures(tmp_path):
    venv_bin = tmp_path / "fake-env" / "bin"
    path = _profile_with_vspipe(tmp_path, venv_bin)
    kw = {"profile_path": path, "system": "linux", "env": {"PATH": ""}, "home": tmp_path,
          "run_text": lambda c: " libx265", "doctor": _doctor_ok, "venv_bin": venv_bin}
    seen: list[list[str]] = []
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None),
                  run=lambda c: seen.append(c) or 0, install=False, **kw)
    assert not [c for c in seen if c[-1] == "config"]
    seen.clear()
    res = wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None),
                        run=lambda c: seen.append(c) or 1, install=False, check_only=True, **kw)
    assert not [c for c in seen if c[-1] == "config"]
    assert any("not configured" in p for p in res.problems)


def test_an_existing_profile_is_asked_for_a_missing_downloads_folder(tmp_path, monkeypatch):
    """The Mac's profile had no sources.downloads_root, so the first intake failed at the download step."""
    monkeypatch.setenv("FSTK_HOME", str(tmp_path / "home"))
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    # a profile an older setup left without the folder (a skipped question used to leave it unset)
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, **kw)
    prof = Profile.load(path)
    prof.sources.pop("downloads_root", None)
    prof.save(path)
    captures = tmp_path / "captures"
    captures.mkdir()
    asked: list[str] = []

    def ask(question):
        asked.append(question)
        return str(captures) if "capture folders" in question else ""

    wiz.run_setup(wiz.Console(ask_fn=ask, out=lambda t: None), profile_path=path, **kw)
    assert Profile.load(path).sources["downloads_root"] == str(captures)
    assert not [q for q in asked if "Shared workspace" in q]       # only the unset roots, not the whole tour
    asked.clear()
    wiz.run_setup(wiz.Console(ask_fn=ask, out=lambda t: None), profile_path=path, **kw)
    assert not [q for q in asked if "capture folders" in q]       # once set, it is not asked again


def test_skipping_the_capture_and_dvd_questions_uses_the_default_folders(tmp_path, monkeypatch):
    """Minty 2026-12-21: Enter at the capture question left it unset and the first intake failed at the download."""
    home = tmp_path / "home"
    monkeypatch.setenv("FSTK_HOME", str(home))
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    asked: list[str] = []

    def ask(question):
        asked.append(question)
        return ""                                                   # Enter at every question

    wiz.run_setup(wiz.Console(ask_fn=ask, out=lambda t: None), profile_path=path, **kw)
    sources = Profile.load(path).sources
    assert sources["downloads_root"] == str(home / "captures") and sources["dvd_root"] == str(home / "dvd")
    assert (home / "captures").is_dir() and (home / "dvd").is_dir()
    assert any(f"Enter = {home / 'captures'}" in q for q in asked)    # the prompt says what Enter does


def test_a_typed_folder_that_is_not_there_falls_back_to_the_default(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("FSTK_HOME", str(home))
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    said: list[str] = []
    wiz.run_setup(wiz.Console(ask_fn=lambda q: str(tmp_path / "nope") if "capture folders" in q else "",
                              out=said.append), profile_path=path, **kw)
    assert Profile.load(path).sources["downloads_root"] == str(home / "captures")
    assert any("not reachable" in t and "instead" in t for t in said)


def test_a_non_interactive_setup_still_gets_the_default_folders(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("FSTK_HOME", str(home))
    env, _ = _fake_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    kw = {"system": "linux", "env": env, "home": tmp_path, "run_text": lambda c: " libx265", "install": False,
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x"}
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, **kw)
    assert Profile.load(path).sources["downloads_root"] == str(home / "captures")


def test_a_profile_without_a_capture_folder_downloads_to_the_default(tmp_path, monkeypatch):
    """The Minty profile was saved with ``"sources": {}``: the download step must not fail on it."""
    from fstk.config.profile import EpisodeId

    home = tmp_path / "home"
    monkeypatch.setenv("FSTK_HOME", str(home))
    prof = Profile.from_dict({"schema": "fstk-machine-profile-v1", "machine": "m", "os": "linux",
                              "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m"), "sources": {}})
    ep = EpisodeId.parse("DS9:S02E02")
    assert prof.effective_downloads_root() == home / "captures"
    assert prof.root("downloads_root", ep) == home / "captures"
    assert prof.downloads_dir(ep).parent == home / "captures"
    assert prof.downloads_dir(ep, tmp_path / "mine").parent == tmp_path / "mine"      # an episode's own choice wins
    prof.sources["downloads_root"] = str(tmp_path / "set")
    assert prof.downloads_dir(ep).parent == tmp_path / "set"                          # Settings wins over the default


def test_doctor_fails_a_vspipe_that_prints_an_error_and_exits_non_zero(tmp_path, monkeypatch):
    from fstk.tools import doctor

    fake = _exe(tmp_path / "bin" / "vspipe")
    seen = []

    class Res:
        returncode = 1
        stdout = b"Failed to initialize VSScript. Run `vapoursynth config` to set it\n"
        tail = ()

    def run(*args, **kwargs):
        seen.append(kwargs)
        return Res()

    monkeypatch.setattr(doctor.process, "run", run)
    ok, line = doctor._first_line([str(fake), "--version"], strict=True)
    assert ok is False and "vapoursynth config" in line
    assert doctor._first_line([str(fake), "--version"])[0] is True          # other tools keep the lenient rule
    assert all(call["timeout"] == doctor.VERSION_PROBE_TIMEOUT_S == 5.0 for call in seen)


def test_doctor_warns_when_state_lives_inside_the_shared_app_folder(tmp_path, monkeypatch):
    from fstk.tools import doctor

    app = tmp_path / "app"
    app.mkdir()
    monkeypatch.setenv("FSTK_APP_ROOT", str(app))
    prof = Profile.from_dict({"schema": "fstk-machine-profile-v1", "machine": "m", "os": "linux",
                              "data_root": str(app / "data"), "media_root": str(tmp_path / "elsewhere")})
    rows = {c["name"]: c for c in doctor.run_doctor(prof)["checks"]}
    assert rows["root:data_root:location"]["status"] == "WARN" and "app folder" in rows["root:data_root:location"]["detail"]
    assert "root:media_root:location" not in rows


def test_the_launcher_configures_vapoursynth_and_re_runs_it_for_existing_environments(launch):
    assert launch.stamp()["vsconfig"] >= 1
    assert callable(launch.configure_vapoursynth)


# ---------------------------------------------------------------- a vanished tool is offered for repair at start

def test_profile_problems_names_tools_that_disappeared(tmp_path):
    venv_bin = tmp_path / "fake-env" / "bin"
    path = _profile_with_vspipe(tmp_path, venv_bin)
    before = wiz.profile_problems(path)             # whatever this fake machine lacks (it has no Decode-Orc)
    assert not any("FFmpeg" in p for p in before)
    gone = Path(Profile.load(path).tool("ffmpeg"))
    gone.unlink()                                   # what happened to ~/tools/ffmpeg/ffmpeg on the Mac
    new = [p for p in wiz.profile_problems(path) if p not in before]
    assert len(new) == 1 and "FFmpeg" in new[0] and str(gone) in new[0]
    assert wiz.profile_problems(tmp_path / "nowhere.json") == []          # no readable profile: nothing to report here


def test_launcher_offers_setup_when_a_tool_vanished_and_only_in_a_terminal(tmp_path, monkeypatch, launch):
    mod = launch
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "child_env", lambda: {})
    monkeypatch.setattr(mod, "say", lambda *a, **k: None)
    monkeypatch.setattr(mod, "run_fstk", lambda vpy, args, **k: calls.append(args) or 0)

    class Done:
        stdout = "FFmpeg is gone: /x/ffmpeg\n"

    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: Done())
    tty = type("T", (), {"isatty": staticmethod(lambda: True)})
    monkeypatch.setattr(mod.sys, "stdin", tty)
    monkeypatch.setattr("builtins.input", lambda *_: "")                   # Enter = yes
    mod.repair_tools(tmp_path / "python")
    assert calls == [["setup"]]
    calls.clear()
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    mod.repair_tools(tmp_path / "python")
    assert calls == []
    monkeypatch.setattr(mod.sys, "stdin", type("T", (), {"isatty": staticmethod(lambda: False)}))
    mod.repair_tools(tmp_path / "python")                                  # a shortcut or scheduled start never asks
    assert calls == []


# ---------------------------------------------------------------- Decode-Orc download and install

from fstk.install import orc as orc_inst  # noqa: E402


def _release(version, names, *, draft=False, pre=False, digests=None):
    assets = [{"name": n, "browser_download_url": f"https://example.invalid/{version}/{n}", "size": 4,
               **({"digest": "sha256:" + digests[n]} if digests and n in digests else {})} for n in names]
    return {"tag_name": f"v{version}", "draft": draft, "prerelease": pre, "assets": assets}


ALL = lambda v: [f"Decode-Orc-{v}-windows-x64.msi", f"Decode-Orc-{v}-macos-arm64.dmg",   # noqa: E731
                 f"Decode-Orc-{v}-linux.flatpak", f"Decode-Orc-{v}-source.zip"]


def test_pick_asset_prefers_the_pinned_version_and_skips_prereleases():
    rels = [_release("2.12.0-rc1", ALL("2.12.0-rc1"), pre=True), _release("2.12.0", ALL("2.12.0")),
            _release("2.11.1", ALL("2.11.1"))]
    pinned, newest = orc_inst.pick_asset(rels, "windows", version="2.11.1")
    assert pinned.name == "Decode-Orc-2.11.1-windows-x64.msi" and pinned.version == "2.11.1"
    assert newest.version == "2.12.0"
    assert orc_inst.pick_asset(rels, "linux", version="2.11.1")[0].name.endswith("linux.flatpak")
    assert orc_inst.pick_asset(rels, "macos", "arm64", version="2.11.1")[0].name.endswith("macos-arm64.dmg")
    assert orc_inst.pick_asset(rels, "macos", "x86_64", version="2.11.1") == (None, None)   # Apple silicon only
    assert orc_inst.pick_asset("not a list", "windows", version="2.11.1") == (None, None)


def test_verify_checks_size_and_checksum(tmp_path):
    f = tmp_path / "x"
    f.write_bytes(b"data")
    good = hashlib.sha256(b"data").hexdigest()
    assert orc_inst.verify(orc_inst.Asset("x", "u", 4, good), f) == good
    with pytest.raises(orc_inst.OrcInstallError, match="cut off"):
        orc_inst.verify(orc_inst.Asset("x", "u", 9, good), f)
    with pytest.raises(orc_inst.OrcInstallError, match="checksum"):
        orc_inst.verify(orc_inst.Asset("x", "u", 4, "0" * 64), f)


class _Con:
    def __init__(self, answer=True):
        self.lines, self.answer, self.asked = [], answer, []

    def say(self, t=""):
        self.lines.append(t)

    def confirm(self, q, default=True):
        self.asked.append(q)
        return self.answer


def _fetchers(tmp_path, version="2.11.1", **kw):
    rels = [_release("2.12.0", ALL("2.12.0")), _release(version, ALL(version), **kw)]
    got = []

    def fetch_file(url, dest):
        got.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"data")

    return (lambda url: rels), fetch_file, got


def test_windows_install_runs_the_msi_and_first_the_vc_runtime_when_missing(tmp_path):
    fetch, fetch_file, got = _fetchers(tmp_path)
    ran = []
    con = _Con()
    ok = orc_inst.install_orc(con, system="windows", env={"SystemRoot": str(tmp_path / "win")}, home=tmp_path,
                              run=lambda c: ran.append(c) or 0, machine="AMD64", fetch=fetch, fetch_file=fetch_file,
                              work_dir=tmp_path / "w")
    assert ok
    assert got[0].endswith("2.11.1/Decode-Orc-2.11.1-windows-x64.msi") and got[1] == orc_inst.VC_REDIST_URL
    assert ran[0][0].endswith("vc_redist.x64.exe") and ran[1][:2] == ["msiexec", "/i"]   # runtime before Orc
    # with the runtime present nothing extra is fetched, and 3010 (restart needed) still counts as installed
    sys32 = tmp_path / "win2" / "System32"
    sys32.mkdir(parents=True)
    for n in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
        (sys32 / n).write_bytes(b"")
    fetch, fetch_file, got = _fetchers(tmp_path)
    ran.clear()
    assert orc_inst.install_orc(_Con(), system="windows", env={"SystemRoot": str(tmp_path / "win2")}, home=tmp_path,
                                run=lambda c: ran.append(c) or 3010, machine="AMD64", fetch=fetch,
                                fetch_file=fetch_file, work_dir=tmp_path / "w2")
    assert len(got) == 1 and len(ran) == 1


def test_windows_installer_failure_is_reported_with_the_manual_instructions(tmp_path):
    fetch, fetch_file, _ = _fetchers(tmp_path)
    con = _Con()
    ok = orc_inst.install_orc(con, system="windows", env={"SystemRoot": str(tmp_path)}, home=tmp_path,
                              run=lambda c: 1603 if c[0] == "msiexec" else 0, machine="AMD64", fetch=fetch,
                              fetch_file=fetch_file, work_dir=tmp_path / "w")
    text = "\n".join(con.lines)
    assert not ok and "Windows Installer failed" in text and "Decode-Orc is not installed" in text


def test_a_corrupt_download_is_never_installed(tmp_path):
    rels = [_release("2.11.1", ALL("2.11.1"), digests={"Decode-Orc-2.11.1-linux.flatpak": "0" * 64})]
    ran = []

    def fetch_file(url, dest):
        dest.write_bytes(b"data")

    con = _Con()
    ok = orc_inst.install_orc(con, system="linux", env={}, home=tmp_path, run=lambda c: ran.append(c) or 0,
                              machine="x86_64", fetch=lambda u: rels, fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert not ok and ran == [] and "checksum" in "\n".join(con.lines)


def test_macos_install_copies_the_app_to_user_applications_and_clears_quarantine(tmp_path):
    fetch, fetch_file, _ = _fetchers(tmp_path)
    ran = []

    def run(cmd):
        ran.append(cmd)
        if cmd[0] == "hdiutil" and cmd[1] == "attach":
            (Path(cmd[cmd.index("-mountpoint") + 1]) / "orc-gui.app").mkdir(parents=True)
        if cmd[0] == "ditto":
            existing_executable(Path(cmd[2]) / "Contents" / "MacOS" / "orc-cli")
        return 0

    assert orc_inst.install_orc(_Con(), system="macos", env={}, home=tmp_path, run=run, machine="arm64",
                                fetch=fetch, fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert [c[0] for c in ran] == ["hdiutil", "ditto", "hdiutil", "xattr"] and ran[2][1] == "detach"
    assert ran[3][-1] == str(tmp_path / "Applications" / "orc-gui.app")
    found = disc.discover("orc", system="macos", env={"PATH": ""}, home=tmp_path)
    assert [Path(f.path).name for f in found] == ["orc-cli"]


def test_macos_detaches_the_image_even_when_the_copy_fails(tmp_path):
    fetch, fetch_file, _ = _fetchers(tmp_path)
    ran = []

    def run(cmd):
        ran.append(cmd[0] + " " + (cmd[1] if len(cmd) > 1 else ""))
        if cmd[0] == "hdiutil" and cmd[1] == "attach":
            (Path(cmd[cmd.index("-mountpoint") + 1]) / "orc-gui.app").mkdir(parents=True)
        return 1 if cmd[0] == "ditto" else 0

    con = _Con()
    assert not orc_inst.install_orc(con, system="macos", env={}, home=tmp_path, run=run, machine="arm64",
                                    fetch=fetch, fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert "hdiutil detach" in ran


def test_linux_install_needs_flatpak_and_installs_for_this_user(tmp_path, monkeypatch):
    fetch, fetch_file, _ = _fetchers(tmp_path)
    ran = []
    monkeypatch.setattr(orc_inst.shutil, "which", lambda n: None)
    con = _Con()
    assert not orc_inst.install_orc(con, system="linux", env={}, home=tmp_path, run=lambda c: 0, machine="x86_64",
                                    fetch=fetch, fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert "Flatpak is not installed" in "\n".join(con.lines)
    monkeypatch.setattr(orc_inst.shutil, "which", lambda n: "/usr/bin/flatpak")
    assert orc_inst.install_orc(_Con(), system="linux", env={}, home=tmp_path, run=lambda c: ran.append(c) or 0,
                                machine="x86_64", fetch=fetch, fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert ran[-1][:4] == ["flatpak", "install", "--user", "-y"]


def test_a_missing_pinned_version_asks_before_installing_another(tmp_path):
    rels = [_release("2.12.0", ALL("2.12.0"))]
    ran = []

    def fetch_file(url, dest):
        dest.write_bytes(b"data")

    no = _Con(answer=False)
    assert not orc_inst.install_orc(no, system="windows", env={"SystemRoot": str(tmp_path)}, home=tmp_path,
                                    run=lambda c: ran.append(c) or 0, machine="AMD64", fetch=lambda u: rels,
                                    fetch_file=fetch_file, work_dir=tmp_path / "w")
    assert ran == [] and any("2.12.0" in q for q in no.asked)


def test_no_network_is_a_message_not_a_crash(tmp_path):
    def boom(url):
        raise orc_inst.OrcInstallError("could not read the release list from GitHub (offline)")

    con = _Con()
    assert not orc_inst.install_orc(con, system="windows", env={}, home=tmp_path, run=lambda c: 0,
                                    machine="AMD64", fetch=boom, fetch_file=lambda u, d: None)
    assert "offline" in "\n".join(con.lines) and "Decode-Orc is not installed" in "\n".join(con.lines)


def test_setup_installs_orc_after_confirmation_and_records_it(tmp_path):
    env = {"PATH": "", "XDG_DATA_HOME": str(tmp_path / "data")}
    _exe(tmp_path / "pm" / "apt-get")
    asked: list[str] = []

    def installer(console, **kw):
        asked.append(kw["system"])
        existing_executable(tmp_path / "Applications" / "orc-gui.app" / "Contents" / "MacOS" / "orc-cli")
        return True

    path = tmp_path / "p" / "machine.json"
    kw = {"profile_path": path, "system": "macos", "env": env, "home": tmp_path, "run": lambda c: 0,
          "run_text": lambda c: " libx265", "doctor": _doctor_ok, "venv_bin": tmp_path / "x",
          "orc_installer": installer}
    wiz.run_setup(wiz.Console(ask_fn=lambda q: "n", out=lambda t: None), **kw)
    assert asked == []                                                # declined: nothing downloaded
    wiz.run_setup(wiz.Console(ask_fn=lambda q: "", assume_yes=True, out=lambda t: None), **kw)
    assert asked == ["macos"]
    assert Path(Profile.load(path).tool("orc")).name == "orc-cli"


def test_linux_flatpak_wrapper_uses_the_installed_application_id(tmp_path):
    assert prov.orc_flatpak_id(lambda c: 0 if c[-1] == prov.ORC_FLATPAKS[1] else 1) == prov.ORC_FLATPAKS[1]
    wrapper = prov.write_orc_flatpak_wrapper(tmp_path, prov.ORC_FLATPAKS[1])
    assert prov.ORC_FLATPAKS[1] in wrapper.read_text(encoding="utf-8")
    assert prov.ORC_FLATPAK == "io.github.decode_orc.decode-orc"




def test_launcher_check_also_reports_optional_tools_that_were_never_set_up(tmp_path):
    venv_bin = tmp_path / "fake-env" / "bin"
    path = _profile_with_vspipe(tmp_path, venv_bin)
    problems = wiz.profile_problems(path)
    assert any("7-Zip" in p for p in problems) and not any("RIFE" in p for p in problems)


@pytest.fixture(autouse=True)
def _no_real_downloads(monkeypatch):
    """Nothing in this file may reach the network: a test that wants a download injects its own fetcher."""
    def refuse(*a, **k):
        raise orc_inst.OrcInstallError("network is off in tests")

    for module in (orc_inst,):
        monkeypatch.setattr(module, "fetch_json", refuse)
        monkeypatch.setattr(module, "download", refuse)


def test_setup_prefers_the_install_kit_and_runs_a_local_copy(tmp_path):
    """P2: a kit's FFmpeg beats the machine's own, is copied to this machine's tools folder, and is used from
    there; a kit copy that does not run here is skipped."""
    from fstk.install.kit import platform_tag

    env, _ = _fake_machine(tmp_path)
    kit_tools = tmp_path / "kit" / platform_tag() / "tools"
    for name in ("ffmpeg", "ffprobe"):
        existing_executable(kit_tools / name / name)
    env = {**env, "FSTK_KIT": str(tmp_path / "kit")}
    path = tmp_path / "p" / "machine.json"
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path, system="linux", env=env,
                  home=tmp_path, run_text=lambda c: " libx265", install=False, doctor=_doctor_ok,
                  venv_bin=tmp_path / "x")
    chosen = Path(Profile.load(path).tool("ffmpeg"))
    assert "kit" in chosen.parts and kit_tools not in chosen.parents and chosen.is_file()
    path2 = tmp_path / "p2" / "machine.json"
    wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=path2, system="linux", env=env,
                  home=tmp_path, run_text=lambda c: "" if "kit" in str(c[0]) else " libx265", install=False,
                  doctor=_doctor_ok, venv_bin=tmp_path / "x")
    assert "kit" not in Path(Profile.load(path2).tool("ffmpeg")).parts     # the kit's copy did not run: not used


# ---------------------------------------------------------------- the local copy (2026-12-12)
def _app_folder(root: Path, cp: str = "CP1") -> Path:
    (root / "src" / "fstk").mkdir(parents=True)
    (root / "src" / "fstk" / "__init__.py").write_text("")
    (root / "src" / "fstk" / "build.py").write_text((ROOT / "src" / "fstk" / "build.py").read_text())
    (root / "tools").mkdir()
    (root / "tools" / "fstk_launch.py").write_text("# launcher\n")
    (root / "pyproject.toml").write_text("[project]\nname='fstk'\n")
    (root / "BUILD.json").write_text(json.dumps({"checkpoint": cp, "commit": "a" * 40}))
    return root


@pytest.fixture
def local(launch, monkeypatch, tmp_path):
    monkeypatch.setattr(launch, "machine_dir", lambda: tmp_path / "machine")
    share = _app_folder(tmp_path / "share")
    monkeypatch.setattr(launch, "APP", share)
    return launch, share


def test_the_local_copy_is_made_and_refreshed_only_when_the_app_folder_changed(local):
    """Mac 2026-12-12: the app ran from the share and lost its own code when the SMB mount went stale."""
    launch, share = local
    assert launch.code_root() == share                          # off: runs from the app folder
    launch.save_launch_settings({"local_copy": True, "source": str(share)})
    root = launch.code_root()
    assert root == launch.local_app_dir() and (root / "src" / "fstk" / "__init__.py").is_file()
    assert json.loads((root / "BUILD.json").read_text())["checkpoint"] == "CP1"     # no .git in the copy
    assert launch.refresh_local_copy(share) == "up to date"
    (share / "src" / "fstk" / "new.py").write_text("x = 1\n")
    assert launch.refresh_local_copy(share).startswith("copied")
    assert (root / "src" / "fstk" / "new.py").is_file()
    env = launch.child_env(root)
    assert env["PYTHONPATH"].split(launch.os.pathsep)[0] == str(root / "src")
    assert env["FSTK_APP_ROOT"] == str(root) and env["FSTK_SOURCE_ROOT"] == str(share)


def test_with_the_app_folder_out_of_reach_the_copy_already_here_runs(local, monkeypatch):
    launch, share = local
    launch.save_launch_settings({"local_copy": True, "source": str(share)})
    root = launch.code_root()
    monkeypatch.setattr(launch, "readable", lambda p: p == root)   # the share went stale
    assert launch.code_root() == root


def test_the_local_copy_shares_the_app_folders_environment(local, monkeypatch):
    """The copy runs in the same Python environment as the app folder (no second multi-minute build)."""
    launch, share = local
    before = launch.venv_dir()
    launch.save_launch_settings({"local_copy": True, "source": str(share)})
    root = launch.code_root()
    monkeypatch.setattr(launch, "APP", root)                      # the copy's own launcher, after a restart
    assert launch.is_local_copy() and launch.source_root() == share and launch.venv_dir() == before


def test_local_copy_on_and_off_from_the_launcher(local, capsys):
    launch, share = local
    launch.main(["local-copy", "on"])
    assert launch.launch_settings() == {"local_copy": True, "source": str(share)}
    launch.main(["local-copy", "off"])
    assert launch.launch_settings()["local_copy"] is False
    assert "local copy: off" in capsys.readouterr().out


def test_leftover_app_new_and_app_old_no_longer_stop_the_refresh(local, monkeypatch):
    """Mac 2026-12-13: an app.old that could not be emptied stopped the swap; the app.new it left stopped every
    refresh after it ("File exists"); the app restarted every 4 minutes for 80 minutes on the old copy."""
    launch, share = local
    launch.save_launch_settings({"local_copy": True, "source": str(share)})
    root = launch.code_root()
    stuck = []
    real = launch._remove_tree

    def cannot_empty(path):
        if path.name in ("app.new", "app.old") and path.exists() and path not in stuck:
            stuck.append(path)
            raise OSError(f"[Errno 66] Directory not empty: {path}")
        real(path)

    for name in ("app.new", "app.old"):
        (root.parent / name / "src").mkdir(parents=True)
        (root.parent / name / "src" / "busy.pyc").write_text("x")
    monkeypatch.setattr(launch, "_remove_tree", cannot_empty)
    (share / "src" / "fstk" / "new.py").write_text("x = 1\n")
    assert launch.refresh_local_copy(share).startswith("copied")
    assert (root / "src" / "fstk" / "new.py").is_file()
    assert len(list(root.parent.glob("app.*-stale-*"))) == 2         # moved aside, tidied at a later start
    monkeypatch.setattr(launch, "_remove_tree", real)
    (share / "src" / "fstk" / "newer.py").write_text("y = 2\n")
    launch.refresh_local_copy(share)
    assert not list(root.parent.glob("app.*-stale-*"))


def test_a_failed_refresh_is_recorded_for_its_build_and_cleared_after_a_good_one(local, monkeypatch):
    launch, share = local
    launch.save_launch_settings({"local_copy": True, "source": str(share)})
    launch.code_root()
    (share / "BUILD.json").write_text(json.dumps({"checkpoint": "CP2", "commit": "b" * 40}))
    (share / "src" / "fstk" / "new.py").write_text("x = 1\n")

    def boom(source):
        raise OSError("[Errno 17] File exists: app.new")
    real = launch.refresh_local_copy
    monkeypatch.setattr(launch, "refresh_local_copy", boom)
    launch.code_root()
    err = json.loads((launch.machine_dir() / launch.COPY_ERROR).read_text())
    assert err["build"]["checkpoint"] == "CP2" and "File exists" in err["error"]
    monkeypatch.setattr(launch, "refresh_local_copy", real)
    launch.code_root()
    assert not (launch.machine_dir() / launch.COPY_ERROR).exists()


# ---------------------------------------------------------------- Decode-Orc's Flatpak (Minty, 2026-12-21)

def _flatpak_machine(tmp_path, *, version="2.11.1", runs=True):
    """A Linux machine with ffmpeg on PATH, a `flatpak` program and Decode-Orc installed as a Flatpak."""
    env, bin_dir = _fake_machine(tmp_path)
    _exe(bin_dir / "flatpak")
    ran: list[list[str]] = []

    def run(cmd):
        ran.append(cmd)
        if cmd[:2] == ["flatpak", "info"]:
            return 0 if cmd[-1] == prov.ORC_FLATPAKS[0] else 1
        if cmd[-1] == "--version" and Path(cmd[0]).name == "orc-cli":
            return 0 if runs else 1
        return 1

    def run_text(cmd):
        if cmd[:2] == ["flatpak", "info"]:
            return f"Decode Orc - ...\n\n          ID: {cmd[-1]}\n     Version: {version}\n"
        return " libx265"

    return env, run, run_text, ran


def test_the_wrapper_setup_writes_is_found_without_a_question(tmp_path):
    """Minty: setup wrote …/tools/bin/orc-cli, then looked for …/tools/bin/orc and asked for a path."""
    env, run, run_text, ran = _flatpak_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    asked: list[str] = []
    lines: list[str] = []

    def ask(q):
        asked.append(q)
        return ""

    res = wiz.run_setup(wiz.Console(ask_fn=ask, out=lines.append), profile_path=path, system="linux", env=env,
                        home=tmp_path, run=run, run_text=run_text, install=False, doctor=_doctor_ok,
                        venv_bin=tmp_path / "x")
    wrapper = tmp_path / "data" / "fstk" / "tools" / "bin" / "orc-cli"
    assert str(Profile.load(path).tool("orc")) == str(wrapper)
    assert not [q for q in asked if "Decode-Orc" in q or "orc-cli" in q]           # no wrapper or path question
    assert [str(wrapper), "--version"] in ran                                       # proven to run
    assert any("Decode-Orc 2.11.1 runs" in ln for ln in lines)
    assert not [p for p in res.problems if "Decode-Orc" in p]
    assert "--die-with-parent" in wrapper.read_text()


def test_discover_finds_the_wrapper_in_fstks_own_tools_folder(tmp_path):
    from fstk.install.discover import discover

    env = {"PATH": "", "XDG_DATA_HOME": str(tmp_path / "data")}
    wrapper = prov.write_orc_flatpak_wrapper(tmp_path / "data" / "fstk" / "tools" / "bin")
    assert [f.path for f in discover("orc", system="linux", env=env, home=tmp_path)] == [str(wrapper)]


def test_a_flatpak_that_will_not_run_is_a_problem_and_a_different_version_is_said(tmp_path):
    env, run, run_text, _ = _flatpak_machine(tmp_path, runs=False)
    res = wiz.run_setup(wiz.Console(interactive=False, out=lambda t: None), profile_path=tmp_path / "p.json",
                        system="linux", env=env, home=tmp_path, run=run, run_text=run_text, install=False,
                        doctor=_doctor_ok, venv_bin=tmp_path / "x")
    assert any("did not run" in p for p in res.problems)
    env, run, run_text, _ = _flatpak_machine(tmp_path / "b", version="2.12.0")
    lines: list[str] = []
    wiz.run_setup(wiz.Console(interactive=False, out=lines.append), profile_path=tmp_path / "b" / "p.json",
                  system="linux", env=env, home=tmp_path / "b", run=run, run_text=run_text, install=False,
                  doctor=_doctor_ok, venv_bin=tmp_path / "x")
    assert any("tested with Decode-Orc 2.11.1; this machine has 2.12.0" in ln for ln in lines)


def test_every_start_repairs_a_profile_that_cannot_reach_the_flatpak(tmp_path):
    """A gone wrapper (cleared ~/.local/share, a new user) is written again and the profile pointed at it."""
    env, run, _run_text, _ = _flatpak_machine(tmp_path)
    path = tmp_path / "p" / "machine.json"
    prof = Profile.from_dict({"schema": "fstk-machine-profile-v1", "machine": "m", "os": "linux",
                              "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m"),
                              "tools": {"orc": str(tmp_path / "gone" / "orc-cli")}})
    prof.save(path)
    changed = wiz.heal_tools(path, system="linux", env=env, home=tmp_path, run=run)
    wrapper = tmp_path / "data" / "fstk" / "tools" / "bin" / "orc-cli"
    assert changed and str(Profile.load(path).tool("orc")) == str(wrapper) and wrapper.is_file()
    assert wiz.heal_tools(path, system="linux", env=env, home=tmp_path, run=run) == []       # once only
    own = _exe(tmp_path / "mine" / "orc-cli")                     # an owner's own Decode-Orc is left alone
    prof = Profile.load(path)
    prof.tools["orc"] = str(own)
    prof.save(path)
    assert wiz.heal_tools(path, system="linux", env=env, home=tmp_path, run=run) == []
    assert str(Profile.load(path).tool("orc")) == str(own)
    assert wiz.heal_tools(path, system="windows", env=env, home=tmp_path, run=run) == []


def test_an_older_wrapper_is_rewritten_with_die_with_parent(tmp_path):
    old = tmp_path / "orc-cli"
    old.write_text(f'#!/bin/sh\nexec flatpak run --filesystem=host --command=orc-cli {prov.ORC_FLATPAK} "$@"\n')
    assert prov.is_orc_flatpak_wrapper(old)
    prov.write_orc_flatpak_wrapper(tmp_path)
    assert "--die-with-parent" in old.read_text()
    assert prov.orc_flatpak_version(prov.ORC_FLATPAK, lambda c: "   Version: 2.11.1\n") == "2.11.1"
    assert prov.orc_flatpak_version(prov.ORC_FLATPAK, lambda c: "") is None


# ---------------------------------------------------------------- SoX and the AC-3 programs (owner 2026-12-21)

def test_sox_and_the_ac3_programs_are_offered_with_no_as_the_default(tmp_path, monkeypatch):
    from fstk.install import ac3tools

    env, bin_dir = _fake_machine(tmp_path)
    _exe(bin_dir / "apt-get")
    ran: list[list[str]] = []
    installs: list[str] = []

    def run(cmd):
        ran.append(cmd)
        if cmd[-1] == "sox":
            _exe(bin_dir / "sox")
        return 0 if cmd[0] != "flatpak" else 1

    def fake_install(tools, system, **kw):
        installs.append(system)
        for p in ac3tools.PROGRAMS:
            existing_executable(ac3tools.folder(tools) / p)
        return ac3tools.installed(tools, system)

    monkeypatch.setattr(ac3tools, "install", fake_install)
    monkeypatch.setattr(ac3tools, "bundle_for", lambda system, machine=None: ac3tools.Bundle("t", 55_000_000, "0"))
    kw = {"system": "linux", "env": env, "home": tmp_path, "run": run, "run_text": lambda c: " libx265",
          "doctor": _doctor_ok, "venv_bin": tmp_path / "x", "orc_installer": lambda *a, **k: False}
    asked: list[str] = []

    def enter(q):                                       # Enter at every question
        asked.append(q)
        return ""

    path = tmp_path / "p" / "machine.json"
    wiz.run_setup(wiz.Console(ask_fn=enter, out=lambda t: None), profile_path=path, **kw)
    assert not [c for c in ran if c[-1] == "sox"] and installs == []
    assert len([q for q in asked if "Download them now" in q]) == 1               # asked once for both programs
    assert any("SoX is missing" in q and "apt-get" in q and "install -y sox" in q for q in asked)
    yes = wiz.Console(ask_fn=lambda q: "n" if "ld-decode" in q and "raw RF" in q else "y", out=lambda t: None)
    wiz.run_setup(yes, profile_path=path, **kw)
    prof = Profile.load(path)
    assert Path(prof.tool("sox")).stem == "sox" and installs == ["linux"]
    assert Path(prof.tool("ldac3demodulate")).parent.name == "ld-ac3"


def test_ac3_extras_are_never_installed_under_yes(tmp_path, monkeypatch):
    from fstk.install import ac3tools

    env, bin_dir = _fake_machine(tmp_path)
    _exe(bin_dir / "apt-get")
    ran: list[list[str]] = []
    monkeypatch.setattr(ac3tools, "install", lambda *a, **k: pytest.fail("installed under --yes"))
    wiz.run_setup(wiz.Console(assume_yes=True, ask_fn=lambda q: "", out=lambda t: None),
                  profile_path=tmp_path / "p.json", system="linux", env=env, home=tmp_path,
                  run=lambda c: ran.append(c) or 1, run_text=lambda c: " libx265", doctor=_doctor_ok,
                  venv_bin=tmp_path / "x", orc_installer=lambda *a, **k: False)
    assert not [c for c in ran if c[-1] == "sox"]


# ---------------------------------------------------------------- deep analysis 4 (2026-12-24)

def test_the_launcher_stops_when_the_tested_plugin_versions_cannot_be_read(launch, tmp_path, monkeypatch):
    """A share that did not answer for a moment got the newest plugins installed, which do not all work together."""
    monkeypatch.setattr(launch.time, "sleep", lambda _s: None)
    monkeypatch.setattr(launch, "LOCK_FILE", tmp_path / "LOCK.json")
    with pytest.raises(SystemExit, match="cannot be read"):
        launch.requirements()
    (tmp_path / "LOCK.json").write_text('{"packages": {}}', encoding="utf-8")
    with pytest.raises(SystemExit, match="lists nothing"):
        launch.requirements()


def test_a_moment_without_the_list_is_waited_out(launch, tmp_path, monkeypatch):
    path = tmp_path / "LOCK.json"
    monkeypatch.setattr(launch, "LOCK_FILE", path)
    monkeypatch.setattr(launch.time, "sleep",
                        lambda _s: path.write_text('{"packages": {"numpy": {"version": "2.2"}}}', encoding="utf-8"))
    assert launch.lock()["packages"]


def test_both_lists_of_minimum_versions_say_the_same():
    """pyproject.toml decides what is installed, tools/requirements.py what the check before a run accepts."""
    import re
    import tomllib

    from fstk.tools.requirements import PACKAGES

    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    said = {}
    for r in [*meta["dependencies"], *(x for extra in meta["optional-dependencies"].values() for x in extra)]:
        m = re.match(r"([A-Za-z0-9_-]+)\s*>=\s*([0-9.]+)", r)
        if m:
            said[m[1].lower()] = m[2]
    for req in PACKAGES:
        assert req.minimum == said[req.name.lower().replace("-headless", "")], req.name


def test_the_tested_plugins_are_within_the_ranges_pyproject_allows():
    import tomllib

    from packaging.requirements import Requirement as Req

    locked = json.loads((ROOT / "vendor" / "vapoursynth-plugins" / "LOCK.json").read_text(encoding="utf-8"))["packages"]
    media = {Req(r).name: Req(r) for r in tomllib.loads((ROOT / "pyproject.toml").read_text(
        encoding="utf-8"))["project"]["optional-dependencies"]["media"]}
    assert set(locked) == set(media)
    for name, info in locked.items():
        assert media[name].specifier.contains(info["version"]), name
