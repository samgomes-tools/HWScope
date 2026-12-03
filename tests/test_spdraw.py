"""Leitura direta do SPD pelo SMBus (sem os drivers ee1004/at24), com barramento simulado."""
import pytest

from core import spd, spdraw
from test_spd import _ddr3_kingston


def _ddr4(serial=(0x11, 0x22, 0x33, 0x44)):
    import conftest  # noqa: F401  (garante o PC simulado montado)
    path = conftest.FAKE_ROOT + "/sys/bus/i2c/drivers/ee1004/0-0050/eeprom"
    b = bytearray(open(path, "rb").read())
    b[325:329] = bytes(serial)
    return bytes(b)


class FakeBus:
    """SMBus simulado: pentes por endereço; DDR4 com página selecionada por SPA0/SPA1."""

    def __init__(self, dimms, page_fails=False):
        self.dimms, self.page, self.page_fails = dimms, 0, page_fails
        self.writes = []
        self.closed = False

    def funcs(self):
        return spdraw.I2C_FUNC_SMBUS_READ_BYTE_DATA

    def read_byte_data(self, addr, reg):
        data = self.dimms.get(addr)
        if data is None:
            raise OSError(6, "No such device or address")
        off = reg + (256 * self.page if len(data) > 256 else 0)
        return data[off]

    def write_byte(self, addr, value=0):
        self.writes.append(addr)
        assert addr in (spdraw.DDR4_SPA0, spdraw.DDR4_SPA1), "só os comandos de página podem ser escritos"
        if self.page_fails:
            raise OSError(5, "I/O error")
        self.page = 0 if addr == spdraw.DDR4_SPA0 else 1

    def close(self):
        self.closed = True


def _run(dimms, **kw):
    bus = FakeBus(dimms, **kw)
    out, logs = {}, []
    n = spdraw.read_all(lambda label, data: out.__setitem__(label, data), logs.append,
                        adapters=[(0, "SMBus PIIX4 adapter port 0 at 0b00")], open_bus=lambda _n: bus)
    return n, out, logs, bus


def test_ddr4_two_pages_kingston():
    n, out, logs, bus = _run({0x50: _ddr4(), 0x52: _ddr4((0x55, 0x66, 0x77, 0x88))})
    assert n == 2 and set(out) == {"raw:i2c-0-0050", "raw:i2c-0-0052"}
    assert all(len(v) == 512 for v in out.values())
    assert bus.page == 0 and bus.closed                     # devolve o barramento na página 0
    assert set(bus.writes) <= {spdraw.DDR4_SPA0, spdraw.DDR4_SPA1}
    # o app decodifica igual ao lido pelo driver: fabricante, part number e XMP (página 1)
    text = "\n".join(f"=={k}\n" + " ".join(f"{x:02x}" for x in v) for k, v in out.items())
    mods, msg = spd.parse_priv_output(text)
    assert msg == "" and len(mods) == 2
    m = {x["address"]: x for x in mods}["0x50"]
    assert m["type"] == "DDR4" and m["manufacturer"] == "Kingston"
    assert m["part"].startswith("KF436C17BB/16") and m["xmp"] == "XMP 2.0"


def test_ddr3_single_page_and_empty_slots():
    n, out, logs, bus = _run({0x51: _ddr3_kingston()})
    assert n == 1 and len(out["raw:i2c-0-0051"]) == 256
    assert bus.writes == []                                 # DDR3: nenhuma escrita no barramento
    assert spd.decode(out["raw:i2c-0-0051"])["type"] == "DDR3"


def test_ddr5_is_not_read_directly():
    b = bytearray(1024)
    b[2] = 0x12
    n, out, logs, bus = _run({0x50: bytes(b)})
    assert n == 0 and bus.writes == [] and any("DDR5" in l for l in logs)


def test_ddr4_page_switch_failure_keeps_page0():
    n, out, logs, bus = _run({0x50: _ddr4()}, page_fails=True)
    assert n == 1 and len(out["raw:i2c-0-0050"]) == 256
    assert any("troca de página falhou" in l for l in logs)
    assert spd.decode(out["raw:i2c-0-0050"])["type"] == "DDR4"


@pytest.mark.parametrize("name,ok", [
    ("SMBus PIIX4 adapter port 0 at 0b00", True), ("SMBus PIIX4 adapter port 2 at 0b00", True),
    ("SMBus I801 adapter at efa0", True), ("SMBus nForce2 adapter at 4d00", True),
    ("SMBus Via Pro adapter at 0400", True), ("AMDGPU DM i2c hw bus 0", False),
    ("i915 gmbus dpb", False), ("NVIDIA i2c adapter 1 at 1:00.0", False), ("AUX B/DDI B/PHY B", False)])
def test_memory_adapter_filter(tmp_path, name, ok):
    d = tmp_path / "i2c-3"
    d.mkdir()
    (d / "name").write_text(name + "\n")
    assert bool(spdraw.memory_adapters(str(tmp_path))) is ok


def test_broker_embeds_raw_reader():
    from core import rootbroker
    src = rootbroker.BROKER % {"surface": "", "spd": "", "spdraw": rootbroker._spdraw_source(), "modules": ""}
    compile(src, "broker", "exec")
    assert "SPDRAW" in src and "def read_all" in rootbroker._spdraw_source()
