"""Cartuchos iNES NROM, CNROM e MMC3."""

from pathlib import Path

from bus import Bus
from cpu import CPU
from mappers.nrom import NROM
from mappers.cnrom import CNROM
from mappers.mmc3 import MMC3

MAPPERS = {0: NROM, 3: CNROM, 4: MMC3}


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
        if mapper not in MAPPERS:
            raise ValueError(f"Mapper {mapper} sem suporte. Use NROM (0), CNROM (3) ou MMC3 (4).")
        if mapper == 4:
            if not 2 <= header[4] <= 32 or header[5] > 32:
                raise ValueError("MMC3 requer 32 a 512 KiB de PRG e até 256 KiB de CHR.")
        elif header[4] not in (1, 2):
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
        cartucho = MAPPERS[mapper]
        return cartucho(prg, chr_data, trainer, mirroring)


def carregar_rom(caminho):
    cpu = CPU(Bus(carregar_cartucho(caminho)))
    cpu.pc = cpu.pointer(0xFFFC)
    return cpu
