"""MMC3B/C (mapper 4), com bancos de PRG de 8 KiB e CHR de 1 KiB."""

from .nrom import NROM


class MMC3(NROM):
    def __init__(self, prg, chr_data, trainer, mirroring):
        super().__init__(prg, chr_data, trainer, mirroring)
        self.select = 0
        self.banks = [0, 2, 4, 5, 6, 7, 0, 1]
        self.ram_control = 0x80
        self.irq = False
        self.irq_enabled = False
        self.irq_reload = False
        self.counter = self.latch = 0
        self.update_banks()

    def update_banks(self):
        r = self.banks
        prg = [r[6] & 63, r[7] & 63, -2, -1]
        if self.select & 0x40:
            prg[0], prg[2] = prg[2], prg[0]
        self.prg_offsets = [(bank * 8192) % len(self.prg_rom) for bank in prg]
        tiles = [r[0] & 254, r[0] | 1, r[1] & 254, r[1] | 1, *r[2:6]]
        if self.select & 0x80:
            tiles = tiles[4:] + tiles[:4]
        self.chr_bank = tuple((bank * 1024) % len(self.chr) for bank in tiles)

    def cpu_read(self, address):
        if address < 0x8000:
            return self.prg_ram[address - 0x6000] if self.ram_control & 128 else 0
        offset = self.prg_offsets[(address - 0x8000) >> 13]
        return self.prg_rom[offset + (address & 0x1fff)]

    def cpu_write(self, address, value):
        if address < 0x8000:
            if self.ram_control & 0xc0 == 0x80:
                self.prg_ram[address - 0x6000] = value
            return
        reg = address & 0xe001
        if reg == 0x8000:
            changed = (value ^ self.select) & 0xc0
            self.select = value
            if changed:
                self.update_banks()
        elif reg == 0x8001:
            self.banks[self.select & 7] = value
            self.update_banks()
        elif reg == 0xa000 and self.mirroring != "four-screen":
            self.mirroring = "horizontal" if value & 1 else "vertical"
        elif reg == 0xa001:
            self.ram_control = value
        elif reg == 0xc000:
            self.latch = value
        elif reg == 0xc001:
            self.irq_reload = True
        elif reg == 0xe000:
            self.irq_enabled = self.irq = False
        elif reg == 0xe001:
            self.irq_enabled = True

    def ppu_read(self, address):
        return self.chr[self.chr_bank[address >> 10] + (address & 1023)]

    def ppu_write(self, address, value):
        if isinstance(self.chr, bytearray):
            self.chr[self.chr_bank[address >> 10] + (address & 1023)] = value

    def clock_irq(self):
        if self.irq_reload or not self.counter:
            self.counter = self.latch
            self.irq_reload = False
        else:
            self.counter -= 1
        if self.counter == 0 and self.irq_enabled:
            self.irq = True
