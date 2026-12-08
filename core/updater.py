"""Atualização automática pelas releases do GitHub (sem Qt).

Fluxo: latest_release() consulta a última release publicada, is_newer() compara com a versão
em uso e download() baixa o AppImage anexado, confere (tamanho, SHA-256 informado pelo GitHub e
cabeçalho de AppImage) e só então substitui o arquivo em uso. A troca é atômica (rename): o
HWScope aberto continua rodando a versão antiga até ser reiniciado.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from typing import Callable, Optional

REPO = "samgomes-tools/HWScope"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


class UpdateError(Exception):
    """Falha que deve ser mostrada ao usuário (mensagem já em português)."""


def parse_version(text: str) -> tuple:
    """'v1.2.0' / '1.2' / 'HWScope 1.2.0-beta' → (1, 2, 0). Sem número → ()."""
    m = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not m:
        return ()
    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()          # 1.2.0 == 1.2
    return tuple(parts)


def is_newer(remote: str, local: str) -> bool:
    r, l_ = parse_version(remote), parse_version(local)
    return bool(r) and r > l_


def _pick_asset(assets: list) -> Optional[dict]:
    """O AppImage x86_64 anexado à release (o nome pode estar em minúsculas)."""
    imgs = [a for a in assets or [] if str(a.get("name", "")).lower().endswith(".appimage")]
    imgs.sort(key=lambda a: ("x86_64" not in a["name"].lower(), a["name"]))
    return imgs[0] if imgs else None


def parse_release(data: dict) -> Optional[dict]:
    """Resumo da resposta da API. None se a release não tiver versão."""
    tag = data.get("tag_name") or data.get("name") or ""
    if not parse_version(tag):
        return None
    asset = _pick_asset(data.get("assets"))
    digest = (asset or {}).get("digest") or ""
    return {
        "version": re.search(r"\d+(?:\.\d+)*", tag).group(0),   # como publicado: "1.2.0"
        "tag": tag,
        "title": data.get("name") or tag,
        "notes": (data.get("body") or "").strip(),
        "page": data.get("html_url") or RELEASES_PAGE,
        "asset_name": asset["name"] if asset else None,
        "asset_url": asset.get("browser_download_url") if asset else None,
        "asset_size": int(asset.get("size") or 0) if asset else 0,
        "sha256": digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None,
    }


def _request(url: str, user_agent: str, accept: str = "*/*"):
    return urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": accept})


def latest_release(current_version: str, timeout: float = 8.0) -> Optional[dict]:
    """Última release publicada no GitHub (rascunhos e pré-lançamentos ficam de fora)."""
    req = _request(API, f"HWScope/{current_version}", "application/vnd.github+json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None   # ainda não há release publicada
        raise UpdateError(f"O GitHub respondeu com erro {e.code}.") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise UpdateError("Não foi possível falar com o GitHub. Verifique a conexão com a internet.") from e
    return parse_release(data)


def running_appimage() -> Optional[str]:
    """Caminho do AppImage em uso (o runtime do AppImage define $APPIMAGE)."""
    p = os.environ.get("APPIMAGE")
    return p if p and os.path.isfile(p) else None


def can_replace(path: Optional[str]) -> bool:
    return bool(path) and os.access(os.path.dirname(os.path.abspath(path)), os.W_OK) and \
        os.access(path, os.W_OK)


def _looks_like_appimage(path: str) -> bool:
    with open(path, "rb") as f:
        head = f.read(16)
    return head[:4] == b"\x7fELF" and head[8:11] == b"AI\x02"


def download(info: dict, target: str, current_version: str,
             progress: Optional[Callable[[int, int], None]] = None,
             cancelled: Optional[Callable[[], bool]] = None, timeout: float = 30.0) -> str:
    """Baixa o AppImage da release e substitui target. Devolve o caminho final.

    progress(baixados, total) é chamado durante o download; cancelled() → True interrompe."""
    url = info.get("asset_url")
    if not url:
        raise UpdateError("Esta versão ainda não tem o AppImage anexado na página de releases.")
    folder = os.path.dirname(os.path.abspath(target))
    fd, part = tempfile.mkstemp(prefix=".hwscope-update-", suffix=".part", dir=folder)
    try:
        h = hashlib.sha256()
        got = 0
        try:
            with os.fdopen(fd, "wb") as out, \
                    urllib.request.urlopen(_request(url, f"HWScope/{current_version}"), timeout=timeout) as r:
                total = int(r.headers.get("Content-Length") or info.get("asset_size") or 0)
                while True:
                    if cancelled and cancelled():
                        raise UpdateError("Atualização cancelada.")
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if progress:
                        progress(got, total)
        except (urllib.error.URLError, OSError) as e:
            raise UpdateError("O download foi interrompido. Tente de novo mais tarde.") from e
        size = info.get("asset_size") or 0
        if size and got != size:
            raise UpdateError("O arquivo baixado está incompleto.")
        if info.get("sha256") and h.hexdigest() != info["sha256"]:
            raise UpdateError("O arquivo baixado não confere com o publicado no GitHub (SHA-256 diferente).")
        if not _looks_like_appimage(part):
            raise UpdateError("O arquivo baixado não é um AppImage válido.")
        mode = os.stat(target).st_mode & 0o777 if os.path.exists(target) else 0o755
        os.chmod(part, mode | 0o111)
        os.replace(part, target)   # troca atômica; o processo em uso continua com o arquivo antigo
        return target
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


def restart_env() -> dict:
    """Ambiente para abrir o AppImage novo, sem as variáveis do AppImage em uso."""
    from core.hwinfo import clean_env
    env = clean_env()
    env.pop("LC_ALL", None)
    if "LC_ALL" in os.environ:
        env["LC_ALL"] = os.environ["LC_ALL"]
    for k in ("APPDIR", "APPIMAGE", "ARGV0", "OWD"):
        env.pop(k, None)
    return env
