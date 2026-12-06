"""Mapper 3 com PRG fixa e seleção de bancos de CHR-ROM de 8 KiB."""

from .nrom import NROM


class CNROM(NROM):
    def cpu_write(self, address, value):
        if address < 0x8000:
            super().cpu_write(address, value)
            return
        # Na placa CNROM original a CPU e a ROM dirigem o barramento juntas.
        bank_mask = len(self.chr) // 8192 - 1
        self.chr_bank = value & self.cpu_read(address) & bank_mask

    def ppu_read(self, address):
        return self.chr[self.chr_bank * 8192 + address]
