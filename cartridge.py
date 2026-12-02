"""Carregamento de PRG-ROM de cartuchos iNES com mapper 0 (NROM)."""

from pathlib import Path

from cpu import CPU


def carregar_rom(caminho):
    with Path(caminho).open("rb") as arquivo:
        header = arquivo.read(16)
        if len(header) != 16 or header[:4] != b"NES\x1a":
            raise ValueError("Cabeçalho iNES inválido.")
        if header[7] & 0x0C == 8:
            raise ValueError("O formato NES 2.0 ainda não é suportado.")
        mapper = (header[6] >> 4) | (header[7] & 0xF0)
        if mapper or header[4] not in (1, 2) or header[5] > 1:
            raise ValueError("Selecione um cartucho NROM (mapper 0) de 16 ou 32 KiB de PRG.")
        trainer = arquivo.read(512) if header[6] & 4 else b""
        tamanho = header[4] * 16384
        prg = arquivo.read(tamanho)
        chr_size = header[5] * 8192
        if len(prg) != tamanho or len(arquivo.read(chr_size)) != chr_size:
            raise ValueError("O arquivo de ROM está incompleto.")

    cpu = CPU()
    cpu.memory[0x7000:0x7000 + len(trainer)] = trainer
    cpu.memory[0x8000:] = prg * (2 if header[4] == 1 else 1)
    cpu.prg_loaded = True
    cpu.pc = cpu.pointer(0xFFFC)
    return cpu
