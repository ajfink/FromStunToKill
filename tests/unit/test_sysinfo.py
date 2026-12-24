"""Each machine's basic properties, in its own device.json in the shared folder (owner, 2026-12-23)."""
from __future__ import annotations

import json
import re

import pytest

from fstk.workspace import device, sysinfo


@pytest.fixture
def folder(tmp_path):
    ident = device.DeviceIdentity("PC-A", "0A1B2C3D")
    return lambda: device.claim_folder(tmp_path / "devices", ident, os_name="linux") / "device.json"


def test_this_computer_is_described_without_naming_anyone():
    info = sysinfo.system_info()
    assert info["os_name"] and info["memory_gb"] > 0 and info["threads"] >= 1 and info["architecture"]
    assert not re.search(r"serial|user|host|address|uuid", " ".join(info), re.I)


def test_an_existing_device_file_gets_the_properties_and_keeps_the_rest(folder, monkeypatch):
    marker = folder()
    doc = json.loads(marker.read_text())
    del doc["system"]
    doc["created_utc"] = "2026-11-24T05:28:58+00:00"
    marker.write_text(json.dumps(doc))                                   # as written before CP300
    folder()
    new = json.loads(marker.read_text())
    assert new["system"].pop("recorded_utc") and new.pop("system") == sysinfo.system_info() and new == doc
    before = marker.read_bytes()
    folder()
    assert marker.read_bytes() == before                                 # nothing changed: not written again
    monkeypatch.setattr(device, "system_info", lambda: {"memory_gb": 64.0})
    folder()
    assert json.loads(marker.read_text())["system"]["memory_gb"] == 64.0


def test_a_property_that_cannot_be_read_never_stops_the_app(monkeypatch):
    def broken():
        raise OSError("no")

    for name in ("_windows", "_mac", "_linux"):
        monkeypatch.setattr(sysinfo, name, broken)
    assert sysinfo.system_info.__wrapped__()["memory_gb"] > 0


def test_windows_11_is_told_from_its_build_number():
    got = sysinfo.windows_os("Windows 10 Home", "26100", 4061, "24H2")
    assert got == {"os_name": "Windows 11 Home", "os_version": "24H2", "os_build": "26100.4061"}
    assert sysinfo.windows_os("Windows 10 Pro", "19045", 1, "22H2")["os_name"] == "Windows 10 Pro"


def test_model_names_skip_placeholders():
    assert sysinfo.model_name("LENOVO", "Legion 5 15ACH6H", "Legion 5 15ACH6H", "82JU") == \
        "LENOVO Legion 5 15ACH6H (82JU)"
    assert sysinfo.model_name("ASUS", "To be filled by O.E.M.", "System Version", "PRIME B550") == "ASUS PRIME B550"
    assert sysinfo.model_name("Default string", "", "System Product Name") == ""


def test_linux_processor_and_graphics():
    assert sysinfo.linux_processor("processor : 0\nmodel name\t: Intel(R) Core(TM) i7-8750H CPU @ 2.20GHz\n") == \
        "Intel Core i7-8750H CPU @ 2.20GHz"
    lines = ('00:02.0 "VGA compatible controller" "Intel Corporation" "UHD Graphics 630" -r00 "Dell" "x"\n'
             '00:1f.3 "Audio device" "Intel Corporation" "Cannon Lake" "Dell" "x"\n'
             '01:00.0 "3D controller" "NVIDIA Corporation" "GP107M [GeForce GTX 1050 Ti Mobile]" "Dell" "x"\n')
    assert [g["name"] for g in sysinfo.linux_graphics(lines)] == \
        ["Intel UHD Graphics 630", "NVIDIA GP107M [GeForce GTX 1050 Ti Mobile]"]
