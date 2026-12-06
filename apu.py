"""APU NTSC. Os contadores avançam com a CPU e o mixer recebe o estado dos canais."""

from collections import deque

CLOCK = 1789773
RATE = 44100
LENGTH = (10,254,20,2,40,4,80,6,160,8,60,10,14,12,26,14,
          12,16,24,18,48,20,96,22,192,24,72,26,16,28,32,30)
NOISE = (4,8,16,32,64,96,128,160,202,254,380,508,762,1016,2034,4068)
DMC = (428,380,340,320,286,254,226,214,190,160,142,128,106,84,72,54)


class APU:
    def __init__(self, cartridge):
        self.cart = cartridge
        self.reg = bytearray(24)
        self.length = [0] * 4
        self.period = [0] * 3
        self.decay = [0] * 4
        self.divider = [0] * 4
        self.restart = [False] * 4
        self.sweep = [0, 0]
        self.reload = [False, False]
        self.linear = 0
        self.elapsed = self.phase = 0
        self.frame_irq = self.dmc_irq = False
        self.remaining = self.bits = self.level = 0
        self.dmc_timer = self.shift = self.address = 0
        self.dmc_samples = deque(maxlen=RATE // 4)
        self.sample_fraction = 0

    def status(self):
        result = sum(1 << i for i, length in enumerate(self.length) if length)
        if self.remaining:
            result |= 16
        if self.frame_irq:
            result |= 64
        if self.dmc_irq:
            result |= 128
        self.frame_irq = False
        return result

    def start_sample(self):
        self.address = 0xc000 + self.reg[18] * 64
        self.remaining = self.reg[19] * 16 + 1

    def write(self, address, value):
        reg = address - 0x4000
        self.reg[reg] = value
        if reg < 16:
            channel, part = divmod(reg, 4)
            if part == 1 and channel < 2:
                self.reload[channel] = True
            if channel < 3 and part == 2:
                self.period[channel] = (self.period[channel] & 0x700) | value
            if part == 3:
                if channel < 3:
                    self.period[channel] = (self.period[channel] & 255) | ((value & 7) << 8)
                if self.reg[21] & (1 << channel):
                    self.length[channel] = LENGTH[value >> 3]
                self.restart[channel] = True
        elif reg == 16 and not value & 128:
            self.dmc_irq = False
        elif reg == 17:
            self.level = value & 127
        elif reg == 21:
            for i in range(4):
                if not value & (1 << i):
                    self.length[i] = 0
            self.dmc_irq = False
            if not value & 16:
                self.remaining = 0
            elif not self.remaining:
                self.start_sample()
        elif reg == 23:
            self.elapsed = self.phase = 0
            if value & 64:
                self.frame_irq = False
            if value & 128:
                self.quarter()
                self.half()

    def quarter(self):
        for i in (0, 1, 3):
            control = self.reg[4*i]
            if self.restart[i]:
                self.decay[i] = 15
                self.restart[i] = False
            elif self.divider[i]:
                self.divider[i] -= 1
                continue
            elif self.decay[i] or control & 32:
                self.decay[i] = (self.decay[i] - 1) & 15
            self.divider[i] = control & 15
        if self.restart[2]:
            self.linear = self.reg[8] & 127
        elif self.linear:
            self.linear -= 1
        if not self.reg[8] & 128:
            self.restart[2] = False

    def target(self, i):
        sweep = self.reg[4*i+1]
        delta = self.period[i] >> (sweep & 7)
        if sweep & 8:
            delta = -delta - (i == 0)
        return self.period[i] + delta

    def half(self):
        for i in range(4):
            halt = 128 if i == 2 else 32
            if self.length[i] and not self.reg[4*i] & halt:
                self.length[i] -= 1
        for i in range(2):
            sweep = self.reg[4*i+1]
            if not self.sweep[i] and sweep & 128 and sweep & 7:
                target = self.target(i)
                if self.period[i] >= 8 and 0 <= target <= 2047:
                    self.period[i] = target
            if self.reload[i] or not self.sweep[i]:
                self.sweep[i] = (sweep >> 4) & 7
                self.reload[i] = False
            else:
                self.sweep[i] -= 1

    def tick(self, cycles):
        self.elapsed += cycles
        five = self.reg[23] & 128
        steps = (7457,14913,22371,29829,37281) if five else (7457,14913,22371,29829)
        if self.elapsed >= steps[self.phase]:
            if self.phase != 3 or not five:
                self.quarter()
                if self.phase == 1 or self.phase == len(steps)-1:
                    self.half()
            self.phase += 1
            if self.phase == len(steps):
                if not self.reg[23] & 192:
                    self.frame_irq = True
                self.elapsed -= steps[-1] + 1
                self.phase = 0
        if self.remaining or self.bits:
            self.dmc_timer -= cycles
            while self.dmc_timer <= 0 and (self.remaining or self.bits):
                self.dmc_timer += DMC[self.reg[16] & 15]
                if not self.bits:
                    self.shift = self.cart.cpu_read(self.address)
                    self.address = 0x8000 if self.address == 0xffff else self.address + 1
                    self.bits = 8
                    self.remaining -= 1
                    if not self.remaining:
                        if self.reg[16] & 64:
                            self.start_sample()
                        elif self.reg[16] & 128:
                            self.dmc_irq = True
                level = self.level + (2 if self.shift & 1 else -2)
                if 0 <= level <= 127:
                    self.level = level
                self.sample_fraction += RATE * DMC[self.reg[16] & 15]
                count, self.sample_fraction = divmod(self.sample_fraction, CLOCK)
                self.dmc_samples.extend([self.level] * count)
                self.shift >>= 1
                self.bits -= 1

    def volume(self, i):
        if not self.length[i]:
            return 0
        control = self.reg[i*4]
        return control & 15 if control & 16 else self.decay[i]

    def voices(self):
        pulses = []
        for i in range(2):
            active = self.period[i] >= 8 and self.target(i) <= 2047
            frequency = CLOCK / (16 * (self.period[i] + 1))
            duty = (0.125, 0.25, 0.5, 0.75)[self.reg[4*i] >> 6]
            pulses.append((frequency, duty, self.volume(i) if active else 0))
        triangle = 0
        if self.length[2] and self.linear and self.period[2] >= 2:
            triangle = CLOCK / (32 * (self.period[2] + 1))
        noise = (CLOCK / NOISE[self.reg[14] & 15], 6 if self.reg[14] & 128 else 1, self.volume(3))
        return pulses, triangle, noise, self.level
