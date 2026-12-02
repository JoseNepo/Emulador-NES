"""Cartuchos iNES com mapper 0 (NROM)."""

from pathlib import Path

from bus import Bus
from cpu import CPU


class NROM:
    def __init__(self, prg, chr_data, trainer, mirroring):
        self.prg_rom = prg
        self.prg_ram = bytearray(8192)
        self.prg_ram[0x1000:0x1000 + len(trainer)] = trainer
        self.chr = chr_data or bytearray(8192)
        self.mirroring = mirroring

    def cpu_read(self, address):
        if address < 0x8000:
            return self.prg_ram[address - 0x6000]
        return self.prg_rom[(address - 0x8000) % len(self.prg_rom)]

    def cpu_write(self, address, value):
        if address < 0x8000:
            self.prg_ram[address - 0x6000] = value

    def ppu_read(self, address):
        return self.chr[address]

    def ppu_write(self, address, value):
        if isinstance(self.chr, bytearray):
            self.chr[address] = value


def read_exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("O arquivo de ROM está incompleto.")
    return data


def carregar_cartucho(caminho):
    with Path(caminho).open("rb") as arquivo:
        header = read_exact(arquivo, 16)
        if header[:4] != b"NES\x1a":
            raise ValueError("Cabeçalho iNES inválido.")
        if header[7] & 0x0C == 8:
            raise ValueError("O formato NES 2.0 ainda não é suportado.")
        mapper = (header[6] >> 4) | (header[7] & 0xF0)
        if mapper or header[4] not in (1, 2) or header[5] > 1:
            raise ValueError("Selecione um cartucho NROM (mapper 0) de 16 ou 32 KiB de PRG.")
        trainer = read_exact(arquivo, 512) if header[6] & 4 else b""
        prg = read_exact(arquivo, header[4] * 16384)
        chr_data = read_exact(arquivo, header[5] * 8192)
        mirroring = "vertical" if header[6] & 1 else "horizontal"
        if header[6] & 8:
            mirroring = "four-screen"
        return NROM(prg, chr_data, trainer, mirroring)


def carregar_rom(caminho):
    cpu = CPU(Bus(carregar_cartucho(caminho)))
    cpu.pc = cpu.pointer(0xFFFC)
    return cpu
