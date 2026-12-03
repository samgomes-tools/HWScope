"""Diagnóstico das causas de falha do SPD e dos sensores da placa-mãe."""
import os

from core import diagnose

# log real de uma Gigabyte B550M AORUS ELITE (Arch, kernel 7.3)
SAMUEL_LOG = """[   13.008045] ACPI Warning: SystemIO range 0x0000000000000B00-0x0000000000000B08 conflicts with OpRegion 0x0000000000000B00-0x0000000000000B0F (\\GSA1.SMBI) (20260408/utaddress-204)
[   13.008054] ACPI: OSL: Resource conflict; ACPI support missing from driver?
[ 6432.671911] ACPI Warning: SystemIO range 0x0000000000000A45-0x0000000000000A46 conflicts with OpRegion 0x0000000000000A45-0x0000000000000A46 (\\GSA1.SIO1) (20260408/utaddress-204)
[ 6432.671918] ACPI: OSL: Resource conflict; ACPI support missing from driver?
"""


def _w(root, path, text):
    p = os.path.join(root, path.lstrip("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def _pc(tmp_path, distro="arch", boot="grub", driver=False, smbus_bus=False, cmdline="", hwmon=None,
        chassis="3", smbus_pci=True):
    r = str(tmp_path)
    _w(r, "/etc/os-release", {"arch": "ID=arch\n", "fedora": "ID=fedora\n", "ubuntu": "ID=ubuntu\nID_LIKE=debian\n"}[distro])
    if boot == "grub":
        _w(r, "/etc/default/grub", 'GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 quiet"\n')
    elif boot == "systemd-boot":
        os.makedirs(os.path.join(r, "boot/loader/entries"))
    _w(r, "/proc/cmdline", cmdline or "BOOT_IMAGE=/vmlinuz-linux root=UUID=x rw loglevel=3 quiet\n")
    _w(r, "/sys/class/dmi/id/chassis_type", chassis + "\n")
    if smbus_pci:
        d = "/sys/bus/pci/devices/0000:00:14.0"
        _w(r, d + "/class", "0x0c0500\n")
        _w(r, d + "/vendor", "0x1022\n")
        _w(r, d + "/device", "0x790b\n")
        if driver:
            os.makedirs(os.path.join(r, "sys/bus/pci/drivers/piix4_smbus"), exist_ok=True)
            os.symlink(os.path.join(r, "sys/bus/pci/drivers/piix4_smbus"), os.path.join(r, d.lstrip("/"), "driver"))
    for i, n in enumerate(["AMDGPU SMU 0", "AMDGPU DM i2c hw bus 0", "AMDGPU DM aux hw bus 0"]):
        _w(r, f"/sys/bus/i2c/devices/i2c-{i}/name", n + "\n")
    if smbus_bus:
        _w(r, "/sys/bus/i2c/devices/i2c-9/name", "SMBus PIIX4 adapter port 0 at 0b00\n")
    for i, n in enumerate(hwmon or ["amdgpu", "k10temp", "nvme"]):
        _w(r, f"/sys/class/hwmon/hwmon{i}/name", n + "\n")
    return r


FORBIDDEN = ("acpi_enforce_resources", "sudo", "grub", "modprobe.d", "ignore_resource_conflict", "parâmetro")


def _only_informs(c):
    """O aviso só informa o erro: nenhum comando, parâmetro de kernel ou passo de correção."""
    assert set(c) == {"code", "level", "title", "text", "evidence"}
    txt = (c["title"] + " " + c["text"]).lower()
    assert not any(w in txt for w in FORBIDDEN), txt


def test_samuel_b550m_reports_both_errors(tmp_path):
    r = _pc(tmp_path)
    c = diagnose.spd_cause(SAMUEL_LOG, [], "DDR4", "DIMM", root=r, admin=True)
    assert c["code"] == "smbus_acpi" and "SMBI" in c["evidence"][0]
    _only_informs(c)
    s = diagnose.sensors_cause(SAMUEL_LOG, root=r, admin=True)
    assert s["code"] == "sio_acpi" and "SIO1" in s["evidence"][0]
    _only_informs(s)


def test_param_already_active_means_kernel_too_old(tmp_path):
    r = _pc(tmp_path, cmdline="root=x quiet acpi_enforce_resources=lax\n")
    c = diagnose.spd_cause(SAMUEL_LOG, [], "DDR4", root=r, admin=True)
    assert c["code"] == "smbus_nodriver"
    _only_informs(c)


def test_unbound_without_log_before_admin(tmp_path):
    c = diagnose.spd_cause("", [], "DDR4", root=_pc(tmp_path), admin=False)
    assert c["code"] == "smbus_unknown"


def test_no_controller_and_soldered(tmp_path):
    for c in (diagnose.spd_cause("", [], "DDR4", root=_pc(tmp_path / "a", smbus_pci=False), admin=True),
              diagnose.spd_cause("", [], "LPDDR5", "Row Of Chips", root=_pc(tmp_path / "b")),
              diagnose.spd_cause("", [], "DDR5", root=_pc(tmp_path / "c", driver=True, smbus_bus=True), admin=True)):
        _only_informs(c)
    assert diagnose.spd_cause("", [], "DDR4", root=_pc(tmp_path / "d", smbus_pci=False), admin=True)["code"] == "smbus_missing"
    assert diagnose.spd_cause("", [], "LPDDR5", "Row Of Chips", root=_pc(tmp_path / "e"))["code"] == "soldered"


def test_working_pc_has_no_cause(tmp_path):
    r = _pc(tmp_path, driver=True, smbus_bus=True, hwmon=["it8688", "k10temp"])
    assert diagnose.spd_cause("", [{"type": "DDR4"}], "DDR4", root=r, admin=True) is None
    assert diagnose.sensors_cause("", root=r, admin=True) is None
    # barramento ok mas nenhum pente respondeu
    assert diagnose.spd_cause("", [], "DDR4", root=r, admin=True)["code"] == "no_dimms"


def test_laptop_without_board_sensors_is_not_an_error(tmp_path):
    assert diagnose.sensors_cause(SAMUEL_LOG, root=_pc(tmp_path, chassis="10"), admin=True) is None


def test_relevant_lines_filter():
    out = diagnose.relevant_lines(SAMUEL_LOG + "[1.0] usb 1-1: new device\n")
    assert "SMBI" in out and "usb 1-1" not in out
