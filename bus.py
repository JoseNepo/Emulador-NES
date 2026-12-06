"""Barramento da CPU do NES com cartucho NROM."""

from ppu import PPU
from controller import Controller


class Bus:
    def __init__(self, cartridge):
        self.cartridge = cartridge
        self.ram = bytearray(0x800)
        self.ppu = PPU(cartridge)
        self.controllers = (Controller(), Controller())
        self.dma_pending = False
        self.io_registers = bytearray(0x18)

    def __getitem__(self, address):
        if not 0 <= address < 0x10000:
            raise IndexError(address)
        if address < 0x2000:
            return self.ram[address & 0x7FF]
        if address < 0x4000:
            return self.ppu.register_read(address & 7)
        if address in (0x4016, 0x4017):
            return 0x40 | self.controllers[address - 0x4016].read()
        if address < 0x4018:
            return self.io_registers[address - 0x4000]
        if address >= 0x6000:
            return self.cartridge.cpu_read(address)
        return 0

    def __setitem__(self, address, value):
        if not 0 <= address < 0x10000:
            raise IndexError(address)
        if address < 0x2000:
            self.ram[address & 0x7FF] = value
        elif address < 0x4000:
            self.ppu.register_write(address & 7, value)
        elif address == 0x4014:
            for offset in range(256):
                self.ppu.register_write(4, self[(value << 8) + offset])
            self.dma_pending = True
        elif address == 0x4016:
            for controller in self.controllers:
                controller.write(value)
        elif address < 0x4018:
            self.io_registers[address - 0x4000] = value
        elif address >= 0x6000:
            self.cartridge.cpu_write(address, value)
