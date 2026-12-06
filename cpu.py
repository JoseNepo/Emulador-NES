"""Núcleo de execução da CPU do NES, por instrução."""

C, Z, I, D, B, U, V, N = (1 << i for i in range(8))


class CPU:
    def __init__(self, bus=None):
        self.memory = bytearray(65536) if bus is None else bus
        self.a = self.x = self.y = 0
        self.sp = 0xFD
        self.status = U | I
        self.pc = 0
        self.cycles = 7
        self.defer_nmi = False
        self.prg_loaded = bus is not None
        self.program = bus.cartridge.program if bus is not None else None

    def fetch(self):
        pc = self.pc
        if pc >= 0x8000 and self.program:
            value = self.program[(pc >> 13) - 4][pc & 8191]
        else:
            value = self.memory[pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return value

    def immediate(self):
        address = self.pc
        self.pc = (address + 1) & 0xffff
        return address

    def zero_page(self):
        return self.fetch()

    def zero_x(self):
        return (self.fetch() + self.x) & 255

    def zero_y(self):
        return (self.fetch() + self.y) & 255

    def absolute(self):
        return self.fetch() | (self.fetch() << 8)

    def absolute_x(self):
        return (self.absolute() + self.x) & 0xFFFF

    def absolute_y(self):
        return (self.absolute() + self.y) & 0xFFFF

    def pointer(self, address):
        # O segundo byte permanece na mesma página (inclusive no JMP indireto).
        high = (address & 0xFF00) | ((address + 1) & 255)
        return self.memory[address] | (self.memory[high] << 8)

    def indirect(self):
        return self.pointer(self.absolute())

    def indexed_indirect(self):
        return self.pointer(self.zero_x())

    def indirect_indexed(self):
        return (self.pointer(self.fetch()) + self.y) & 0xFFFF

    def relative(self):
        offset = self.fetch()
        if offset >= 128:
            offset -= 256
        return (self.pc + offset) & 0xFFFF

    def flag(self, mask, enabled):
        if enabled:
            self.status |= mask
        else:
            self.status &= ~mask

    def nz(self, value):
        value &= 255
        self.status = (self.status & 0x7d) | (value & N) | (Z if value == 0 else 0)
        return value

    def push(self, value):
        self.memory[0x100 + self.sp] = value & 255
        self.sp = (self.sp - 1) & 255

    def pop(self):
        self.sp = (self.sp + 1) & 255
        return self.memory[0x100 + self.sp]

    def write(self, address, value):
        self.memory[address] = value

    def run_frame(self):
        ppu = self.memory.ppu
        frame = ppu.frame
        while ppu.frame == frame:
            start = self.pc
            op = self.step()
            if ppu.frame != frame:
                break
            if op == "JMP" and self.pc == start and 0x8000 <= start <= 0xfffd:
                if self.memory[start] == 0x4c:
                    self.skip_wait(3)
            elif op in ("BEQ", "BNE") and self.pc == start - 2 and 0x8002 <= start <= 0xfffd:
                # LDA zp seguido de desvio para o próprio LDA. Apenas a CPU
                # escreve na RAM interna. Confira o estado antes de repetir.
                if self.memory[self.pc] == 0xa5:
                    value = self.memory.ram[self.memory[self.pc + 1]]
                    flags = (value & N) | (Z if value == 0 else 0)
                    if self.a == value and self.status & (N | Z) == flags:
                        self.skip_wait(6 + ((start + 2) >> 8 != self.pc >> 8))

    def skip_wait(self, period):
        ppu = self.memory.ppu
        apu = self.memory.apu
        if ppu.nmi or ppu.dot == 0:
            return
        # Não atravesse uma possível IRQ do MMC3 ou da APU.
        limit = 339
        # Em blocos menores que um quarto de quadro da APU, pare antes
        # do VBlank ou da linha de pré-renderização que encerra o quadro.
        if self.status & I or (not apu.reg[16] & 128 and apu.reg[23] & 192
                              and not apu.frame_irq and not apu.dmc_irq
                              and not self.memory.cartridge.irq
                              and not (ppu.clock_irq and self.memory.cartridge.irq_enabled)):
            boundary = 241 if ppu.scanline < 241 else 261
            limit = min(18000, (boundary - ppu.scanline) * 341 - 1)
        if not self.status & I:
            if apu.frame_irq or apu.dmc_irq or self.memory.cartridge.irq or (apu.remaining and apu.reg[16] & 128):
                return
            if ppu.clock_irq and self.memory.cartridge.irq_enabled and ppu.dot < 325:
                limit = 256 if ppu.dot < 257 else (ppu.irq_dots[0] - 1 if ppu.irq_dots else 339)
            if apu.phase == 3 and not apu.reg[23] & 192:
                limit = min(limit, ppu.dot + 3 * (29828 - apu.elapsed))
        cycles = (limit - ppu.dot) // (period * 3) * period
        if cycles > 0:
            self.cycles += cycles
            ppu.tick(cycles * 3)
            apu.tick(cycles)

    def step(self, log=None):
        ppu = self.memory.ppu if self.prg_loaded else None
        apu = self.memory.apu if self.prg_loaded else None
        irq = apu and not self.status & I and (apu.frame_irq or apu.dmc_irq or self.memory.cartridge.irq)
        if ppu and not self.defer_nmi and (ppu.nmi or irq):
            vector = 0xfffa if ppu.nmi else 0xfffe
            ppu.nmi = False
            self.push(self.pc >> 8)
            self.push(self.pc)
            self.push((self.status | U) & ~B)
            self.flag(I, True)
            self.pc = self.pointer(vector)
            self.cycles += 7
            ppu.tick(21)
            apu.tick(7)
        self.defer_nmi = False
        start = self.pc
        if start >= 0x8000 and self.program:
            opcode = self.program[(start >> 13) - 4][start & 8191]
        else:
            opcode = self.memory[start]
        if opcode not in OPCODES:
            raise ValueError(f"Opcode ${opcode:02X} sem suporte em ${start:04X}.")
        op, mode, cycles, page_index = DECODE[opcode]
        self.pc = (start + 1) & 0xffff
        address = mode(self) if mode else None
        next_pc = self.pc
        if page_index:
            index = self.x if page_index == "x" else self.y
            cycles += (address & 255) < index
        if log is not None:
            from trace_nes import format_line
            log.write(format_line(self, start, op, mode, address) + "\n")
        if op in MODIFY_OPS:
            shift = COMBINED.get(op, (op, None))[0]
            value = self.a if address is None else self.memory[address]
            carry = self.status & C
            if shift in ("ASL", "ROL"):
                self.flag(C, value & 128)
                value = (value << 1) | (carry if shift == "ROL" else 0)
            elif shift in ("LSR", "ROR"):
                self.flag(C, value & 1)
                value = (value >> 1) | (carry << 7 if shift == "ROR" else 0)
            else:
                value += 1 if shift == "INC" else -1
            value = self.nz(value)
            if address is None:
                self.a = value
            else:
                self.write(address, value)
            op = COMBINED.get(op, (op, None))[1] or op
        if op in ("CMP", "CPX", "CPY"):
            register = {"CMP": self.a, "CPX": self.x, "CPY": self.y}[op]
            delta = register - self.memory[address]
            self.flag(C, delta >= 0)
            self.nz(delta)
        elif op in ("INX", "INY", "DEX", "DEY"):
            reg = op[-1].lower()
            setattr(self, reg, self.nz(getattr(self, reg) + (1 if op.startswith("IN") else -1)))
        elif op == "LAX":
            self.a = self.x = self.nz(self.memory[address])
        elif op == "SAX":
            self.write(address, self.a & self.x)
        elif op in ("LDA", "LDX", "LDY"):
            setattr(self, op[-1].lower(), self.nz(self.memory[address]))
        elif op in ("STA", "STX", "STY"):
            self.write(address, getattr(self, op[-1].lower()))
        elif op in TRANSFERS:
            source, dest = TRANSFERS[op]
            value = getattr(self, source)
            setattr(self, dest, value if dest == "sp" else self.nz(value))
        elif op in ("ADC", "SBC"):
            value = self.memory[address]
            if op == "SBC":
                value ^= 255
            total = self.a + value + (self.status & C)
            self.flag(C, total > 255)
            self.flag(V, ~(self.a ^ value) & (self.a ^ total) & N)
            self.a = self.nz(total)
        elif op in ("AND", "ORA", "EOR", "BIT"):
            value = self.memory[address]
            if op == "BIT":
                self.flag(Z, (self.a & value) == 0)
                self.flag(N, value & N)
                self.flag(V, value & V)
            elif op == "AND":
                self.a = self.nz(self.a & value)
            elif op == "ORA":
                self.a = self.nz(self.a | value)
            else:
                self.a = self.nz(self.a ^ value)
        elif op in BRANCHES:
            mask, expected = BRANCHES[op]
            if bool(self.status & mask) == expected:
                cycles += 1 + ((next_pc >> 8) != (address >> 8))
                self.pc = address
        elif op in FLAGS:
            self.flag(*FLAGS[op])
        elif op == "JMP":
            self.pc = address
        elif op == "JSR":
            ret = (self.pc - 1) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret)
            self.pc = address
        elif op == "RTS":
            self.pc = ((self.pop() | (self.pop() << 8)) + 1) & 0xFFFF
        elif op == "PHA":
            self.push(self.a)
        elif op == "PHP":
            self.push(self.status | B | U)
        elif op == "PLA":
            self.a = self.nz(self.pop())
        elif op in ("PLP", "RTI"):
            self.status = (self.pop() & ~B) | U
            if op == "RTI":
                self.pc = self.pop() | (self.pop() << 8)
        elif op == "BRK":
            ret = (self.pc + 1) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret)
            self.push(self.status | B | U)
            self.flag(I, True)
            self.pc = self.pointer(0xFFFE)
        # NOP consome apenas o opcode.
        self.cycles += cycles
        if ppu:
            if self.memory.dma_pending:
                stall = 513 + (self.cycles & 1)
                self.cycles += stall
                cycles += stall
                self.memory.dma_pending = False
            # A CPU consulta as interrupções antes do último ciclo da instrução.
            # Uma borda tardia só será atendida após a instrução seguinte.
            pending = ppu.nmi
            ppu.tick(cycles * 3)
            self.defer_nmi = not pending and ppu.nmi and ppu.scanline == 241 and ppu.dot <= 3
            apu.tick(cycles)
        return op if opcode in OFFICIAL else OPCODES[opcode][0]


TRANSFERS = dict(TAX=("a", "x"), TAY=("a", "y"), TXA=("x", "a"),
                 TYA=("y", "a"), TSX=("sp", "x"), TXS=("x", "sp"))
BRANCHES = dict(BCC=(C, False), BCS=(C, True), BEQ=(Z, True), BNE=(Z, False),
                BMI=(N, True), BPL=(N, False), BVC=(V, False), BVS=(V, True))
FLAGS = dict(CLC=(C, False), SEC=(C, True), CLI=(I, False), SEI=(I, True),
             CLD=(D, False), SED=(D, True), CLV=(V, False))

OPCODES = {}


def register(mode, entries):
    for entry in entries.split():
        code, name = entry.split(":")
        OPCODES[int(code, 16)] = name, mode


register(CPU.immediate, "A9:LDA A2:LDX A0:LDY 69:ADC E9:SBC 29:AND 09:ORA 49:EOR")
register(CPU.zero_page, "A5:LDA A6:LDX A4:LDY 85:STA 86:STX 84:STY 65:ADC E5:SBC 25:AND 05:ORA 45:EOR 24:BIT")
register(CPU.zero_x, "B5:LDA B4:LDY 95:STA 94:STY 75:ADC F5:SBC 35:AND 15:ORA 55:EOR")
register(CPU.zero_y, "B6:LDX 96:STX")
register(CPU.absolute, "AD:LDA AE:LDX AC:LDY 8D:STA 8E:STX 8C:STY 6D:ADC ED:SBC 2D:AND 0D:ORA 4D:EOR 2C:BIT 4C:JMP 20:JSR")
register(CPU.absolute_x, "BD:LDA BC:LDY 9D:STA 7D:ADC FD:SBC 3D:AND 1D:ORA 5D:EOR")
register(CPU.absolute_y, "B9:LDA BE:LDX 99:STA 79:ADC F9:SBC 39:AND 19:ORA 59:EOR")
register(CPU.indexed_indirect, "A1:LDA 81:STA 61:ADC E1:SBC 21:AND 01:ORA 41:EOR")
register(CPU.indirect_indexed, "B1:LDA 91:STA 71:ADC F1:SBC 31:AND 11:ORA 51:EOR")
register(CPU.indirect, "6C:JMP")
register(CPU.relative, "90:BCC B0:BCS F0:BEQ D0:BNE 30:BMI 10:BPL 50:BVC 70:BVS")
register(None, "AA:TAX A8:TAY 8A:TXA 98:TYA BA:TSX 9A:TXS 48:PHA 08:PHP 68:PLA 28:PLP 60:RTS 40:RTI 00:BRK EA:NOP")
register(None, "18:CLC 38:SEC 58:CLI 78:SEI D8:CLD F8:SED B8:CLV")

COMBINED = dict(SLO=("ASL", "ORA"), RLA=("ROL", "AND"), SRE=("LSR", "EOR"),
                RRA=("ROR", "ADC"), DCP=("DEC", "CMP"), ISB=("INC", "SBC"))
MODIFY_OPS = frozenset(("ASL", "LSR", "ROL", "ROR", "INC", "DEC", *COMBINED))
register(None, "E8:INX C8:INY CA:DEX 88:DEY 0A:ASL 4A:LSR 2A:ROL 6A:ROR")
register(CPU.immediate, "C9:CMP E0:CPX C0:CPY")
register(CPU.zero_page, "C5:CMP E4:CPX C4:CPY 06:ASL 46:LSR 26:ROL 66:ROR E6:INC C6:DEC")
register(CPU.zero_x, "D5:CMP 16:ASL 56:LSR 36:ROL 76:ROR F6:INC D6:DEC")
register(CPU.absolute, "CD:CMP EC:CPX CC:CPY 0E:ASL 4E:LSR 2E:ROL 6E:ROR EE:INC CE:DEC")
register(CPU.absolute_x, "DD:CMP 1E:ASL 5E:LSR 3E:ROL 7E:ROR FE:INC DE:DEC")
register(CPU.absolute_y, "D9:CMP")
register(CPU.indexed_indirect, "C1:CMP")
register(CPU.indirect_indexed, "D1:CMP")

OFFICIAL = frozenset(OPCODES)
register(None, "1A:NOP 3A:NOP 5A:NOP 7A:NOP DA:NOP FA:NOP")
register(CPU.immediate, "80:NOP 82:NOP 89:NOP C2:NOP E2:NOP EB:SBC")
register(CPU.zero_page, "04:NOP 44:NOP 64:NOP A7:LAX 87:SAX")
register(CPU.zero_x, "14:NOP 34:NOP 54:NOP 74:NOP D4:NOP F4:NOP")
register(CPU.zero_y, "B7:LAX 97:SAX")
register(CPU.absolute, "0C:NOP AF:LAX 8F:SAX")
register(CPU.absolute_x, "1C:NOP 3C:NOP 5C:NOP 7C:NOP DC:NOP FC:NOP")
register(CPU.absolute_y, "BF:LAX")
register(CPU.indexed_indirect, "A3:LAX 83:SAX")
register(CPU.indirect_indexed, "B3:LAX")
for base, operation in [(0,"SLO"), (0x20,"RLA"), (0x40,"SRE"), (0x60,"RRA"),
                        (0xC0,"DCP"), (0xE0,"ISB")]:
    for offset, addressing in [(3,CPU.indexed_indirect), (7,CPU.zero_page), (15,CPU.absolute),
                               (19,CPU.indirect_indexed), (23,CPU.zero_x),
                               (27,CPU.absolute_y), (31,CPU.absolute_x)]:
        OPCODES[base + offset] = operation, addressing

BASE_CYCLES = {None:2, CPU.immediate:2, CPU.relative:2, CPU.zero_page:3,
               CPU.zero_x:4, CPU.zero_y:4, CPU.absolute:4, CPU.absolute_x:4,
               CPU.absolute_y:4, CPU.indexed_indirect:6, CPU.indirect_indexed:5}
FIXED_CYCLES = dict(JSR=6, RTS=6, RTI=6, BRK=7, PHP=3, PHA=3, PLA=4, PLP=4)


def decode(op, mode):
    if op == "JMP":
        return op, mode, 5 if mode == CPU.indirect else 3, None
    cycles = FIXED_CYCLES.get(op, BASE_CYCLES[mode])
    if op in MODIFY_OPS and mode:
        cycles += 2
    page_index = None
    if mode in (CPU.absolute_x, CPU.absolute_y, CPU.indirect_indexed):
        if op in MODIFY_OPS or op == "STA":
            cycles += 1
        else:
            page_index = "x" if mode == CPU.absolute_x else "y"
    return op, mode, cycles, page_index


DECODE = {code: decode(op, mode) for code, (op, mode) in OPCODES.items()}
