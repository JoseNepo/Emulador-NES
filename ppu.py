"""PPU NTSC com composição de vídeo por linha."""

from functools import lru_cache

RGB = bytes.fromhex("""
666666 002a88 1412a7 3b00a4 5c007e 6e0040 6c0600 561d00
333500 0b4800 005200 004f08 00404d 000000 000000 000000
adadad 155fd9 4240ff 7527fe a01acc b71e7b b53120 994e00
6b6d00 388700 0c9300 008f32 007c8d 000000 000000 000000
fffeff 64b0ff 9290ff c676ff f36aff fe6ecc fe8170 ea9e22
bcbe00 88d800 5ce430 45e082 48cdde 4f4f4f 000000 000000
fffeff c0dfff d3d2ff e8c8ff fbc2ff fec4ea feccc5 f7d8a5
e4e594 cfef96 bdf4ab b3f3cc b5ebf2 b8b8b8 000000 000000
""")
TILE_PALETTES = [bytes([0, i+1, i+2, i+3]) + bytes(252) for i in range(0, 16, 4)]


@lru_cache(maxsize=4096)
def decode_row(low, high):
    return bytes(((low >> bit) & 1) | (((high >> bit) & 1) << 1) for bit in range(7, -1, -1))


class PPU:
    def __init__(self, cart):
        self.cart = cart
        self.clock_irq = getattr(cart, "clock_irq", None)
        self.irq_dots = []
        self.background_cache = {}
        self.tables = bytearray(4096 if cart.mirroring == "four-screen" else 2048)
        self.palette = bytearray(32)
        self.oam = bytearray(256)
        self.sprite_key = None
        self.framebuffer = bytearray(256 * 240)
        self.ctrl = self.mask = self.status = self.oam_addr = 0
        self.v = self.t = self.fine_x = 0
        self.second = False
        self.buffer = self.latch = 0
        self.scanline, self.dot, self.frame = 0, 21, 0
        self.nmi = False
        self.hit_dot = -1

    def table_index(self, address):
        page, offset = divmod(address & 0xfff, 1024)
        if self.cart.mirroring == "vertical":
            page &= 1
        elif self.cart.mirroring == "horizontal":
            page >>= 1
        return page * 1024 + offset

    @staticmethod
    def palette_index(address):
        index = address & 31
        return index - 16 if index in (16, 20, 24, 28) else index

    def read(self, address):
        address &= 0x3fff
        if address < 0x2000:
            return self.cart.ppu_read(address)
        if address < 0x3f00:
            return self.tables[self.table_index(address)]
        return self.palette[self.palette_index(address)]

    def write(self, address, value):
        address &= 0x3fff
        if address < 0x2000:
            self.cart.ppu_write(address, value)
        elif address < 0x3f00:
            index = self.table_index(address)
            if self.tables[index] != value:
                self.tables[index] = value
        else:
            self.palette[self.palette_index(address)] = value & 63

    def register_read(self, reg, peek=False):
        value = self.latch
        if reg == 2:
            value = self.status | (self.latch & 31)
            if not peek:
                self.status &= 0x7f
                self.second = False
        elif reg == 4:
            value = self.oam[self.oam_addr]
        elif reg == 7:
            address = self.v & 0x3fff
            value = self.buffer
            if address >= 0x3f00:
                value = self.read(address) | (self.latch & 0xc0)
                address -= 0x1000
            if not peek:
                self.buffer = self.read(address)
                self.increment_port()
        if not peek:
            self.latch = value
        return value

    def increment_port(self):
        if self.mask & 24 and (self.scanline < 240 or self.scanline == 261):
            self.v = (self.v ^ 0x41f) if self.v & 31 == 31 else self.v + 1
            self.increment_y()
            return
        self.v = (self.v + (32 if self.ctrl & 4 else 1)) & 0x7fff

    def register_write(self, reg, value):
        self.latch = value
        if reg == 0:
            if value & 128 and not self.ctrl & 128 and self.status & 128:
                self.nmi = True
            self.ctrl = value
            self.t = (self.t & ~0xc00) | ((value & 3) << 10)
        elif reg == 1:
            self.mask = value
        elif reg == 3:
            self.oam_addr = value
        elif reg == 4:
            self.oam[self.oam_addr] = value
            self.oam_addr = (self.oam_addr + 1) & 255
        elif reg == 5:
            if self.second:
                self.t = (self.t & ~0x73e0) | ((value & 7) << 12) | ((value & 248) << 2)
            else:
                self.t = (self.t & ~31) | (value >> 3)
                self.fine_x = value & 7
            self.second = not self.second
        elif reg == 6:
            if self.second:
                self.v = self.t = (self.t & 0x7f00) | value
            else:
                self.t = ((value & 63) << 8) | (self.t & 255)
            self.second = not self.second
        elif reg == 7:
            self.write(self.v, value)
            self.increment_port()

    def tile_row(self, address):
        low = self.cart.ppu_read(address)
        high = self.cart.ppu_read(address + 8)
        return decode_row(low, high)

    def patterns(self):
        pixels = bytearray(256 * 128)
        for tile in range(512):
            x = (tile // 256) * 128 + (tile % 16) * 8
            y = (tile % 256 // 16) * 8
            for row in range(8):
                start = (y + row) * 256 + x
                pixels[start:start + 8] = bytes((0x0f, 0, 16, 32)[p] for p in self.tile_row(tile * 16 + row))
        return pixels

    def background_row(self, v):
        # A chave contém apenas a linha de tiles e os atributos usados.
        # Assim, atualizar o placar não invalida o restante do cenário.
        start = self.table_index(v & 0xfe0)
        attr = self.table_index(0x3c0 | (v & 0xc00) | ((v >> 4) & 56))
        tiles = bytes(self.tables[start:start + 32])
        attributes = bytes(self.tables[attr:attr + 8])
        shift = (v >> 4) & 4
        base = (self.ctrl & 16) * 256 + (v >> 12)
        key = (self.cart.chr_bank, base, shift, tiles, attributes)
        cached = self.background_cache.get(key)
        if cached is not None:
            return cached
        pixels = bytearray()
        for col, tile in enumerate(tiles):
            palette = (attributes[col >> 2] >> (shift | (col & 2))) & 3
            pixels.extend(self.tile_row(base + tile * 16).translate(TILE_PALETTES[palette]))
        if isinstance(self.cart.chr, bytes):
            if len(self.background_cache) >= 4096:
                self.background_cache.clear()
            self.background_cache[key] = pixels
        return pixels

    def background(self):
        if not self.mask & 8:
            return bytes(256)
        offset = (self.v & 31) * 8 + self.fine_x
        pixels = self.background_row(self.v)[offset:]
        if offset:
            pixels.extend(self.background_row(self.v ^ 0x400)[:offset])
        if not self.mask & 2:
            pixels[:8] = bytes(8)
        return pixels

    def render_line(self):
        bg = self.background()
        colors = bytearray(bg)
        if self.mask & 16:
            self.render_sprites(bg, colors)
        mask = 0x30 if self.mask & 1 else 63
        start = self.scanline * 256
        palette = self.palette + bytes(224)
        if mask != 63:
            palette = bytes(value & mask for value in palette)
        self.framebuffer[start:start + 256] = colors.translate(palette)

    def sprites_on_line(self, line, height):
        key = (bytes(self.oam[::4]), height)
        if key != self.sprite_key:
            self.sprite_key = key
            self.sprite_lines = [[] for _ in range(263)]
            for index, y in enumerate(key[0]):
                for row in range(y + 1, min(y + height + 1, 263)):
                    self.sprite_lines[row].append(index * 4)
        return self.sprite_lines[line]

    def render_sprites(self, bg, colors):
        height = 16 if self.ctrl & 32 else 8
        count = 0
        occupied = bytearray(256)
        for i in self.sprites_on_line(self.scanline, height):
            row = self.scanline - self.oam[i] - 1
            tile, attr, x = self.oam[i+1:i+4]
            if count == 8:
                self.status |= 32
                break
            count += 1
            if attr & 128:
                row = height - 1 - row
            if height == 16:
                base = (tile & 1) * 4096 + ((tile & 254) + row // 8) * 16
            else:
                base = (self.ctrl & 8) * 512 + tile * 16
            pixels = self.tile_row(base + row % 8)
            if attr & 64:
                pixels = pixels[::-1]
            for col, pixel in enumerate(pixels):
                pos = x + col
                if not pixel or pos >= 256 or occupied[pos] or (pos < 8 and not self.mask & 4):
                    continue
                occupied[pos] = 1
                if i == 0 and bg[pos] and pos < 255 and self.hit_dot < 0:
                    self.hit_dot = pos + 1
                if not (attr & 32 and bg[pos]):
                    colors[pos] = 16 + (attr & 3) * 4 + pixel

    def increment_y(self):
        if self.v & 0x7000 != 0x7000:
            self.v += 0x1000
            return
        y = (self.v >> 5) & 31
        if y == 29:
            self.v ^= 0x800
        y = 0 if y in (29, 31) else y + 1
        self.v = (self.v & ~0x73e0) | (y << 5)

    def schedule_irq_edges(self):
        # Aproxima as subidas de A12 pelos acessos a padrões dos oito sprites
        # da próxima linha e pelo retorno às buscas do fundo no ciclo 325.
        background = bool(self.ctrl & 16)
        if self.ctrl & 32:
            indices = self.sprites_on_line(self.scanline + 1, 16)
            sprites = [bool(self.oam[i + 1] & 1) for i in indices[:8]]
            sprites.extend([True] * (8 - len(sprites)))
        else:
            sprites = [bool(self.ctrl & 8)] * 8
        previous = background
        for index, high in enumerate([*sprites, background]):
            if high and not previous:
                self.irq_dots.append(261 + 8 * index)
            previous = high

    def tick(self, dots):
        while dots:
            # Avança até o próximo evento observável desta linha.
            end = 340 if self.scanline == 261 and self.frame & 1 and self.mask & 24 else 341
            if self.dot == 0:
                event = 1
            elif self.dot < self.hit_dot:
                event = self.hit_dot
            elif self.dot < 256:
                event = 256
            elif self.dot == 256:
                event = 257
            elif self.scanline == 261 and self.dot < 304:
                event = max(280, self.dot + 1)
            else:
                event = end
            if self.irq_dots:
                event = min(event, self.irq_dots[0])
            distance = event - self.dot
            if dots < distance:
                self.dot += dots
                return
            self.dot = event
            dots -= distance
            if self.irq_dots and self.dot == self.irq_dots[0]:
                self.irq_dots.pop(0)
                if self.mask & 24:
                    self.clock_irq()
            if self.dot == end:
                self.dot = 0
                self.scanline += 1
                self.hit_dot = -1
                if self.scanline == 262:
                    self.scanline = 0
                    self.frame += 1
            if self.scanline == 241 and self.dot == 1:
                self.status |= 128
                if self.ctrl & 128:
                    self.nmi = True
            if self.scanline == 261 and self.dot == 1:
                self.status &= 31
            if self.scanline < 240 and self.dot == 1:
                self.render_line()
            if self.dot == self.hit_dot:
                self.status |= 64
            if (self.scanline < 240 or self.scanline == 261) and self.mask & 24:
                if self.dot == 256:
                    self.increment_y()
                elif self.dot == 257:
                    if self.clock_irq:
                        self.schedule_irq_edges()
                    self.v = (self.v & ~0x41f) | (self.t & 0x41f)
                elif self.scanline == 261 and 280 <= self.dot <= 304:
                    self.v = (self.v & ~0x7be0) | (self.t & 0x7be0)
