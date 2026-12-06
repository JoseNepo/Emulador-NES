class NROM:
    chr_bank = 0
    irq = False

    def __init__(self, prg, chr_data, trainer, mirroring):
        self.prg_rom = prg
        self.prg_pages = [memoryview(prg)[i:i + 8192] for i in range(0, len(prg), 8192)]
        self.program = [self.prg_pages[i % len(self.prg_pages)] for i in range(4)]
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
