"""Formatação do rastreamento de instruções no padrão nestest."""

from cpu import CPU, OFFICIAL


def format_line(cpu, start, op, mode, address):
    mem = cpu.memory
    length = (cpu.pc - start) & 0xFFFF
    raw = " ".join(f"{mem[(start + i) & 0xffff]:02X}" for i in range(length))
    byte = mem[(start + 1) & 0xffff]
    word = byte | (mem[(start + 2) & 0xffff] << 8)
    operand = ""
    if mode == CPU.immediate:
        operand = f"#${byte:02X}"
    elif mode == CPU.relative:
        operand = f"${address:04X}"
    elif mode == CPU.indirect:
        operand = f"(${word:04X}) = {address:04X}"
    elif mode == CPU.indexed_indirect:
        operand = f"(${byte:02X},X) @ {(byte + cpu.x) & 255:02X} = {address:04X}"
    elif mode == CPU.indirect_indexed:
        operand = f"(${byte:02X}),Y = {cpu.pointer(byte):04X} @ {address:04X}"
    elif mode in (CPU.zero_page, CPU.absolute):
        operand = f"${byte:02X}" if length == 2 else f"${word:04X}"
    elif mode in (CPU.zero_x, CPU.zero_y, CPU.absolute_x, CPU.absolute_y):
        index = "X" if mode in (CPU.zero_x, CPU.absolute_x) else "Y"
        width = 2 if length == 2 else 4
        base = byte if length == 2 else word
        operand = f"${base:0{width}X},{index} @ {address:0{width}X}"
    elif op in ("ASL", "LSR", "ROL", "ROR"):
        operand = "A"
    if mode and mode not in (CPU.immediate, CPU.relative) and op not in ("JSR", "JMP"):
        # Convenção do rastreamento nestest para a inspeção da faixa de E/S.
        if cpu.prg_loaded and 0x2000 <= address < 0x4000:
            value = mem.ppu.register_read(address & 7, peek=True)
        else:
            value = 255 if cpu.prg_loaded and 0x4000 <= address <= 0x4017 else mem[address]
        operand += f" = {value:02X}"
    marker = " " if mem[start] in OFFICIAL else "*"
    assembly = f"{start:04X}  {raw:<8} {marker}{op} {operand}"
    scanline, dot = divmod((cpu.cycles * 3) % (262 * 341), 341)
    if cpu.prg_loaded:
        scanline, dot = mem.ppu.scanline, mem.ppu.dot
    return (f"{assembly:<48}A:{cpu.a:02X} X:{cpu.x:02X} Y:{cpu.y:02X} "
            f"P:{cpu.status:02X} SP:{cpu.sp:02X} PPU:{scanline:3},{dot:3} CYC:{cpu.cycles}")
