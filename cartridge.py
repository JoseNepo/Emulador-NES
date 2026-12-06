"""Cartuchos iNES NROM e CNROM."""

from pathlib import Path

from bus import Bus
from cpu import CPU
from mappers.nrom import NROM
from mappers.cnrom import CNROM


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
        if mapper not in (0, 3):
            raise ValueError(f"Mapper {mapper} sem suporte. Use NROM (0) ou CNROM (3).")
        if header[4] not in (1, 2):
            raise ValueError("A PRG-ROM deve ter 16 ou 32 KiB.")
        if mapper == 0 and header[5] > 1:
            raise ValueError("NROM suporta apenas um banco de CHR-ROM.")
        if mapper == 3 and header[5] not in (1, 2, 4):
            raise ValueError("CNROM requer 1, 2 ou 4 bancos de CHR-ROM de 8 KiB.")
        trainer = read_exact(arquivo, 512) if header[6] & 4 else b""
        prg = read_exact(arquivo, header[4] * 16384)
        chr_data = read_exact(arquivo, header[5] * 8192)
        mirroring = "vertical" if header[6] & 1 else "horizontal"
        if header[6] & 8:
            mirroring = "four-screen"
        cartucho = CNROM if mapper == 3 else NROM
        return cartucho(prg, chr_data, trainer, mirroring)


def carregar_rom(caminho):
    cpu = CPU(Bus(carregar_cartucho(caminho)))
    cpu.pc = cpu.pointer(0xFFFC)
    return cpu
