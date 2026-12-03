from pathlib import Path

from PI_HoppieBridge import scripts

VERSION_FILE = Path(scripts.__file__).resolve().parents[1] / "version.txt"


def test_version_comes_from_version_txt():
    assert scripts.__version__ == VERSION_FILE.read_text(encoding="utf-8").strip() != ""


def test_version_has_no_trailing_whitespace_in_the_file():
    text = VERSION_FILE.read_text(encoding="utf-8")
    assert text == text.strip()                          # the SkunkCrafts depot lists hash this file as is


def test_missing_version_file_gives_unknown_and_says_so(monkeypatch, capsys):
    def unreadable(self, *args, **kwargs):
        raise OSError("no such file")

    monkeypatch.setattr(Path, "read_text", unreadable)
    assert scripts.load_version() == "unknown"
    assert "Unable to load plugin version" in capsys.readouterr().out


def test_undecodable_version_file_gives_unknown(monkeypatch):
    def garbage(self, *args, **kwargs):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    monkeypatch.setattr(Path, "read_text", garbage)
    assert scripts.load_version() == "unknown"


def test_without_x_plane_the_xp_helpers_are_none():
    # the unit tests import the plugin with no xp: that is what makes them possible
    assert scripts.xp is None and scripts.create_dataref is None and scripts.DataRef is None
