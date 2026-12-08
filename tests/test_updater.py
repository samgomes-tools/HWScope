"""Atualização automática: versões, leitura da release do GitHub e download com conferência.
O download usa arquivos locais (file://), sem acessar a internet."""
import hashlib
import os

import pytest

from core import updater

FAKE_APPIMAGE = b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\x00" * 5 + b"conteudo do appimage" * 100


def test_versions():
    assert updater.parse_version("v1.2.0") == (1, 2)
    assert updater.parse_version("0.9.2") == (0, 9, 2)
    assert updater.parse_version("HWScope 1.10.0-beta") == (1, 10)
    assert updater.parse_version("sem número") == ()
    assert updater.is_newer("v1.1.0", "1.0.1")
    assert updater.is_newer("1.10", "1.9.9")
    assert not updater.is_newer("v1.1.0", "1.1")
    assert not updater.is_newer("1.0.1", "1.1.0")
    assert not updater.is_newer("", "1.0")


def test_parse_release_picks_appimage_and_digest():
    data = {"tag_name": "v1.2.0", "name": "HWScope 1.2.0", "body": "## Novidades\n- algo",
            "html_url": "https://github.com/x/y/releases/tag/v1.2.0",
            "assets": [{"name": "codigo.zip", "browser_download_url": "https://x/codigo.zip", "size": 10},
                       {"name": "HWScope-1.2.0-x86_64.appimage", "browser_download_url": "https://x/a",
                        "size": 41, "digest": "sha256:ABCDEF"}]}
    info = updater.parse_release(data)
    assert info["version"] == "1.2.0" and info["tag"] == "v1.2.0"
    assert info["asset_name"] == "HWScope-1.2.0-x86_64.appimage" and info["asset_size"] == 41
    assert info["sha256"] == "abcdef" and info["notes"].startswith("## Novidades")
    no_asset = updater.parse_release({"tag_name": "v2.0", "assets": []})
    assert no_asset["asset_url"] is None
    assert updater.parse_release({"tag_name": "rascunho"}) is None


def _release_for(tmp_path, payload, sha=True):
    src = tmp_path / "remoto.AppImage"
    src.write_bytes(payload)
    return {"version": "9.9", "asset_url": src.as_uri(), "asset_size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest() if sha else None}


def test_download_replaces_appimage(tmp_path):
    target = tmp_path / "HWScope-x86_64.AppImage"
    target.write_bytes(b"versao antiga")
    target.chmod(0o755)
    seen = []
    path = updater.download(_release_for(tmp_path, FAKE_APPIMAGE), str(target), "1.0",
                            progress=lambda a, b: seen.append((a, b)))
    assert path == str(target) and target.read_bytes() == FAKE_APPIMAGE
    assert os.access(target, os.X_OK)
    assert seen and seen[-1][0] == len(FAKE_APPIMAGE)
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".part")]


@pytest.mark.parametrize("case", ["sha", "size", "not_appimage", "cancel", "no_asset"])
def test_download_rejects_bad_files(tmp_path, case):
    target = tmp_path / "HWScope-x86_64.AppImage"
    target.write_bytes(b"versao antiga")
    info = _release_for(tmp_path, FAKE_APPIMAGE)
    cancelled = None
    if case == "sha":
        info["sha256"] = "0" * 64
    elif case == "size":
        info["asset_size"] += 1
    elif case == "not_appimage":
        info = _release_for(tmp_path, b"<html>pagina de erro</html>", sha=False)
    elif case == "cancel":
        cancelled = lambda: True  # noqa: E731
    elif case == "no_asset":
        info["asset_url"] = None
    with pytest.raises(updater.UpdateError):
        updater.download(info, str(target), "1.0", cancelled=cancelled)
    assert target.read_bytes() == b"versao antiga", "o arquivo em uso não pode ser alterado"
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".part")]


def test_restart_env_drops_appimage_vars(monkeypatch):
    monkeypatch.setenv("APPDIR", "/tmp/.mount_x")
    monkeypatch.setenv("APPIMAGE", "/home/u/HWScope.AppImage")
    monkeypatch.setenv("HWSCOPE_ORIG_LD_LIBRARY_PATH", "")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/.mount_x/usr/lib/hwscope-qt")
    env = updater.restart_env()
    assert "APPDIR" not in env and "APPIMAGE" not in env and "LD_LIBRARY_PATH" not in env


def test_update_dialog_offers_install(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from ui import theme
    from ui.update import UpdateDialog

    app = QApplication.instance() or QApplication([])
    theme.apply_theme(app)
    img = tmp_path / "HWScope-x86_64.AppImage"
    img.write_bytes(b"x")
    info = dict(_release_for(tmp_path, FAKE_APPIMAGE), notes="- novidade", page="https://x", tag="v9.9",
                title="9.9", asset_name="a.AppImage")
    monkeypatch.setenv("APPIMAGE", str(img))
    d = UpdateDialog(None, info)
    assert d.go.text() == "Baixar e instalar"
    d.close()
    monkeypatch.delenv("APPIMAGE")
    d = UpdateDialog(None, info)
    assert d.go.text() == "Abrir página de download"   # rodando do código-fonte
    d.close()
