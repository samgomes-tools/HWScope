"""Descobre POR QUE o SPD dos pentes ou os sensores da placa-mãe não foram lidos e descreve o
erro. Só informa: não sugere mudanças no kernel nem no sistema.

Fontes: sysfs (controlador SMBus no PCI e se há driver associado, barramentos i2c, sensores
hwmon), /proc/cmdline e as mensagens do kernel (dmesg/journal). Nada aqui precisa de root;
as mensagens do kernel, quando restritas, chegam pelo Modo administrador.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess

LAX = "acpi_enforce_resources=lax"  # só para saber se já está ativo; nunca é sugerido

# nomes de região ACPI do firmware que costumam reservar cada coisa
_SMBUS_REGION = re.compile(r"conflicts with OpRegion[^\n]*\((?:[^)]*\.)?(SMB\w*|SMBI|SMBS|SMBX)\)", re.I)
_SIO_REGION = re.compile(r"conflicts with OpRegion[^\n]*\((?:[^)]*\.)?(SIO\w*|HWM\w*|SNSR|ITE\w*|NCT\w*|SENS\w*|EC\w*)\)", re.I)
_SMBUS_DRV = re.compile(r"(piix4_smbus|i801_smbus|i2c[-_]piix4|i2c[-_]i801)[^\n]*(conflict|ACPI|BIOS|not enabled|uninitiali[sz]ed|disabled)", re.I)
_SIO_DRV = re.compile(r"(it87|nct6775|nct6683|w83627|f71882fg)[^\n]*(conflict|ACPI|resource)", re.I)
_SIO_CHIP = re.compile(r"\b(it87|nct67\d\d|nct6683|w836\d\d|f718\d\d)\b", re.I)

BOARD_SENSOR_CHIPS = ("nct6", "it87", "it86", "w836", "f718", "f719", "asus", "gigabyte_wmi",
                      "asus_wmi", "asusec", "dell_smm", "thinkpad", "hp_wmi", "corsair", "nzxt")


def _rd(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


# ------------------------------------------------------------------ coleta
def kernel_log():
    """Mensagens do kernel desta inicialização (vazio se o sistema restringe o acesso)."""
    for cmd in (["dmesg"], ["journalctl", "-k", "-b", "--no-pager", "-q", "-o", "cat"]):
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        try:
            r = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=8)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
    return ""


def relevant_lines(text):
    """Só as linhas do log que interessam ao diagnóstico (para guardar/mostrar)."""
    keep = re.compile(r"OpRegion|resource conflict|smbus|piix4|i801|it87|nct6|spd5118|ee1004|jc42|gigabyte_wmi", re.I)
    return "\n".join(l for l in (text or "").splitlines() if keep.search(l))


def smbus_controllers(root=""):
    """Controladores SMBus no PCI (classe 0x0c05) e o driver associado a cada um."""
    out = []
    for d in sorted(glob.glob(root + "/sys/bus/pci/devices/*")):
        if not _rd(os.path.join(d, "class")).startswith("0x0c05"):
            continue
        drv = os.path.join(d, "driver")
        out.append({"pci": os.path.basename(d), "vendor": _rd(os.path.join(d, "vendor")),
                    "device": _rd(os.path.join(d, "device")),
                    "driver": os.path.basename(os.path.realpath(drv)) if os.path.exists(drv) else None})
    return out


def memory_buses(root=""):
    from . import spdraw
    return spdraw.memory_adapters(root + "/sys/bus/i2c/devices")


def board_sensor_chips(root=""):
    out = []
    for h in glob.glob(root + "/sys/class/hwmon/hwmon*"):
        n = _rd(os.path.join(h, "name")).lower()
        if n and any(n.startswith(p) for p in BOARD_SENSOR_CHIPS):
            out.append(n)
    return out


def is_desktop(root=""):
    # tipos de gabinete SMBIOS de desktop: 3 desktop, 4 low profile, 5 pizza, 6 mini tower, 7 tower,
    # 13 all-in-one, 15 space-saving, 16 lunch box, 24 sealed, 35 mini PC, 36 stick
    t = _rd(root + "/sys/class/dmi/id/chassis_type")
    return t in ("3", "4", "5", "6", "7", "13", "15", "16", "24", "35", "36") or not t


# ------------------------------------------------------------------ diagnósticos
def _cause(code, level, title, text, evidence=None):
    return {"code": code, "level": level, "title": title, "text": text, "evidence": evidence or []}


def spd_cause(log="", mods=(), mem_type="", form_factor="", root="", admin=False):
    """Por que o SPD não foi lido. None quando foi lido."""
    if mods:
        return None
    mem_type = (mem_type or "").upper()
    ff = (form_factor or "").lower()
    if "row of chips" in ff or mem_type.startswith("LPDDR"):
        return _cause("soldered", "info", "Memória soldada na placa",
                      "Esta memória é soldada na placa (LPDDR) e não tem chip SPD para ser lido. "
                      "Os dados básicos dos módulos estão na aba Memória.")
    m = _SMBUS_REGION.search(log or "") or _SMBUS_DRV.search(log or "")
    ctrls = smbus_controllers(root)
    buses = memory_buses(root)
    lax_on = LAX in _rd(root + "/proc/cmdline")
    unbound = [c for c in ctrls if not c["driver"]]
    if m and not buses and not lax_on:
        return _cause("smbus_acpi", "warn", "Erro: o firmware da placa reservou o barramento SMBus",
                      "O BIOS/UEFI reservou para si o controlador SMBus, onde ficam os chips SPD dos pentes, "
                      "e o Linux não assume um controlador reservado pelo firmware. Sem acesso a esse "
                      "barramento, o SPD não pode ser lido. Os dados básicos dos pentes estão na aba Memória.",
                      [m.group(0).strip()])
    if unbound and not buses:
        cid = f"{unbound[0]['vendor']}:{unbound[0]['device']}".replace("0x", "")
        if lax_on:
            return _cause("smbus_nodriver", "bad", "Erro: o kernel não reconhece o controlador SMBus",
                          f"O controlador SMBus [{cid}] existe, mas nenhum driver do kernel instalado o reconhece. "
                          "Sem ele o SPD não pode ser lido.")
        if not admin and not log:
            return _cause("smbus_unknown", "info", "Controlador SMBus sem driver",
                          f"O controlador SMBus [{cid}] existe, mas nenhum driver se associou a ele. Ative o Modo "
                          "administrador para o HWScope ler o log do kernel e identificar a causa.")
        return _cause("smbus_nodriver", "warn", "Erro: o controlador SMBus está sem driver",
                      f"O controlador SMBus [{cid}] existe, mas nenhum driver do kernel se associou a ele. "
                      "Sem esse driver o SPD não pode ser lido.")
    if not ctrls and not buses:
        return _cause("smbus_missing", "bad", "Erro: nenhum controlador SMBus visível",
                      "O sistema não mostra nenhum controlador SMBus — o fabricante pode tê-lo escondido no BIOS, "
                      "o que é comum em notebooks. Sem ele o SPD não pode ser lido. Os dados básicos dos pentes "
                      "estão na aba Memória.")
    if mem_type == "DDR5":
        return _cause("ddr5_driver", "warn", "Erro: o driver de SPD para DDR5 não está disponível",
                      "Pentes DDR5 só são lidos pelo driver spd5118, que existe a partir do Linux 6.11 e não "
                      "respondeu neste sistema.")
    if buses and not admin:
        return _cause("need_admin", "info", "Leitura do SPD precisa do Modo administrador",
                      "O barramento dos pentes está acessível. Ative o Modo administrador para ler o SPD.")
    if buses:
        return _cause("no_dimms", "warn", "Erro: nenhum pente respondeu no barramento",
                      "O controlador SMBus está ativo, mas nenhum pente respondeu nos endereços do SPD. "
                      "Pode ser um controlador de LEDs (RGB) ocupando o barramento ou o firmware bloqueando a leitura.")
    return None


def sensors_cause(log="", root="", admin=False):
    """Por que os sensores/ventoinhas da placa-mãe não aparecem. None quando aparecem."""
    if board_sensor_chips(root) or not is_desktop(root):
        return None
    m = _SIO_REGION.search(log or "") or _SIO_DRV.search(log or "")
    if m:
        return _cause("sio_acpi", "warn", "Erro: o firmware reservou o chip de sensores da placa-mãe",
                      "O BIOS/UEFI reservou para si o chip de sensores da placa-mãe (Super I/O, que mede "
                      "temperaturas, tensões e as ventoinhas), e o driver do Linux não usa um chip reservado "
                      "pelo firmware. Por isso as ventoinhas e temperaturas da placa não aparecem aqui.",
                      [m.group(0).strip()])
    if not admin:
        return _cause("sio_unknown", "info", "Sensores da placa-mãe não encontrados",
                      "Nenhum chip de sensores da placa-mãe foi carregado. Ative o Modo administrador para o "
                      "HWScope carregar os drivers (nct6775/it87) e identificar a causa se eles falharem.")
    return _cause("sio_missing", "info", "Erro: chip de sensores não reconhecido",
                  "Os drivers nct6775 e it87 não reconheceram o chip de sensores desta placa, por isso as "
                  "ventoinhas e temperaturas da placa não aparecem.")
