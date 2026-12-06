"""Controle padrão do NES, na ordem de leitura serial."""

BUTTONS = ("A", "B", "Select", "Start", "Cima", "Baixo", "Esquerda", "Direita")
DEFAULT_KEYS = ("x", "z", "shift_r", "return", "up", "down", "left", "right",
                "k", "j", "u", "i", "w", "s", "a", "d")


class Controller:
    def __init__(self):
        self.buttons = 0
        self.shift = 0
        self.strobe = False

    def set_button(self, index, pressed):
        if pressed:
            self.buttons |= 1 << index
        else:
            self.buttons &= ~(1 << index)

    def write(self, value):
        if self.strobe and not value & 1:
            self.shift = self.buttons
        self.strobe = bool(value & 1)

    def read(self):
        if self.strobe:
            return self.buttons & 1
        bit = self.shift & 1
        self.shift = (self.shift >> 1) | 128
        return bit
