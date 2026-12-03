"""Leitura direta do SPD pelo barramento SMBus (/dev/i2c-N), sem depender dos drivers
ee1004/at24/spd5118 do kernel. É o mesmo método do decode-dimms (i2c-tools).

Usado pelo processo root quando o kernel não expõe os EEPROMs — comum em placas AMD
(AM4/AM5) e em alguns chipsets Intel, onde o driver ee1004 não se associa ao pente.

Segurança: só LÊ os endereços 0x50-0x57. As únicas escritas são os comandos de troca de
página do DDR4 (SPA0 no 0x36 e SPA1 no 0x37, definidos pelo JEDEC e sem dados), sempre
voltando à página 0 no fim. DDR5 não é lido por aqui: trocar a página do hub SPD5118 exige
gravar num registrador do próprio pente, então fica só com o driver spd5118 do kernel.

Este arquivo usa apenas a biblioteca padrão: o processo root o executa com o python3 do
sistema, fora do AppImage.
"""
import ctypes
import fcntl
import glob
import os
import struct

I2C_SLAVE_FORCE = 0x0706
I2C_FUNCS = 0x0705
I2C_SMBUS = 0x0720
I2C_SMBUS_READ, I2C_SMBUS_WRITE = 1, 0
I2C_SMBUS_QUICK, I2C_SMBUS_BYTE, I2C_SMBUS_BYTE_DATA = 0, 1, 2
I2C_FUNC_SMBUS_READ_BYTE_DATA = 0x00080000

SPD_ADDRS = range(0x50, 0x58)
DDR4_SPA0, DDR4_SPA1 = 0x36, 0x37

# nomes de adaptadores que não são o SMBus da memória (vídeo, DDC, AUX...)
_NOT_MEMORY = ("i915", "gmbus", "AUX", "DPDDC", "NVIDIA i2c", "AMDGPU", "amdgpu", "nouveau", "radeon",
               "DP-", "HDMI", "Synopsys", "DesignWare", "Fintek", "ELAN", "Touchpad", "MCP2221")


def memory_adapters(sysfs="/sys/bus/i2c/devices"):
    """[(número do barramento, nome)] dos controladores SMBus onde ficam os pentes."""
    out = []
    for a in sorted(glob.glob(os.path.join(sysfs, "i2c-*")), key=lambda p: int(p.rsplit("-", 1)[1])):
        try:
            with open(os.path.join(a, "name")) as f:
                name = f.read().strip()
        except OSError:
            continue
        if "smbus" not in name.lower() or any(x in name for x in _NOT_MEMORY):
            continue
        out.append((int(a.rsplit("-", 1)[1]), name))
    return out


class Bus:
    """Acesso SMBus a /dev/i2c-N via ioctl."""

    def __init__(self, n):
        self.fd = os.open(f"/dev/i2c-{n}", os.O_RDWR)
        self._addr = None

    def close(self):
        os.close(self.fd)

    def funcs(self):
        buf = struct.pack("L", 0)
        return struct.unpack("L", fcntl.ioctl(self.fd, I2C_FUNCS, buf))[0]

    def _select(self, addr):
        if self._addr != addr:
            fcntl.ioctl(self.fd, I2C_SLAVE_FORCE, addr)
            self._addr = addr

    def _smbus(self, rw, cmd, size, data=None):
        # struct i2c_smbus_ioctl_data { u8 read_write; u8 command; u32 size; union i2c_smbus_data *data; }
        blk = ctypes.create_string_buffer(34)
        if data is not None:
            blk[0] = data
        arg = struct.pack("BBxxIP", rw, cmd, size, ctypes.addressof(blk))
        fcntl.ioctl(self.fd, I2C_SMBUS, arg)
        return blk.raw[0]

    def read_byte_data(self, addr, reg):
        self._select(addr)
        return self._smbus(I2C_SMBUS_READ, reg, I2C_SMBUS_BYTE_DATA)

    def write_byte(self, addr, value=0):
        self._select(addr)
        self._smbus(I2C_SMBUS_WRITE, value, I2C_SMBUS_BYTE)


def _read_page(bus, addr, n=256):
    return bytes(bus.read_byte_data(addr, r) for r in range(n))


def read_slot(bus, addr, log):
    """Lê um pente. Devolve os bytes do SPD ou None se não houver pente ali."""
    try:
        first = bus.read_byte_data(addr, 0)
    except OSError:
        return None  # nada responde neste endereço
    if first == 0xFF:
        return None
    try:
        kind = bus.read_byte_data(addr, 2)
    except OSError:
        return None
    if kind == 0x12 or kind == 0x13:
        log(f"0x{addr:02x}: DDR5 encontrado — leitura direta não é feita em DDR5 (fica com o driver spd5118)")
        return None
    if kind in (0x0C, 0x0E):  # DDR4 / DDR4E: 512 bytes em 2 páginas de 256
        try:
            bus.write_byte(DDR4_SPA0)
            low = _read_page(bus, addr)
            bus.write_byte(DDR4_SPA1)
            high = _read_page(bus, addr)
        except OSError as e:
            log(f"0x{addr:02x}: DDR4 respondeu mas a troca de página falhou ({e}); lendo só a página 0")
            high = b""
            try:
                low = _read_page(bus, addr)
            except OSError:
                return None
        finally:
            try:
                bus.write_byte(DDR4_SPA0)  # deixa o barramento na página 0, como o BIOS espera
            except OSError:
                pass
        return low + high
    # DDR3 e anteriores: 256 bytes numa página só
    try:
        return _read_page(bus, addr)
    except OSError:
        return None


def read_all(emit, log, adapters=None, open_bus=Bus):
    """Varre os controladores SMBus e emite cada pente encontrado: emit(rótulo, bytes)."""
    adapters = memory_adapters() if adapters is None else adapters
    if not adapters:
        log("leitura direta: nenhum controlador SMBus de memória (o kernel não carregou o driver do "
            "chipset, ou o firmware bloqueia o acesso)")
        return 0
    found = 0
    for n, name in adapters:
        try:
            bus = open_bus(n)
        except OSError as e:
            log(f"leitura direta: não abriu /dev/i2c-{n} ({name}): {e}")
            continue
        try:
            try:
                if not bus.funcs() & I2C_FUNC_SMBUS_READ_BYTE_DATA:
                    log(f"leitura direta: i2c-{n} ({name}) não suporta leitura byte a byte")
                    continue
            except OSError:
                pass
            for addr in SPD_ADDRS:
                data = read_slot(bus, addr, log)
                if data and len(data) >= 128:
                    log(f"leitura direta: pente em i2c-{n} 0x{addr:02x} ({len(data)} bytes)")
                    emit(f"raw:i2c-{n}-00{addr:02x}", data)
                    found += 1
        finally:
            bus.close()
    if not found:
        log("leitura direta: nenhum pente respondeu em " + ", ".join(f"i2c-{n}" for n, _ in adapters))
    return found
