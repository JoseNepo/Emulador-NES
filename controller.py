"""Controle padrão do NES, na ordem de leitura serial."""

import ctypes
from time import monotonic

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


class XboxState(ctypes.Structure):
    _fields_ = [
        ("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16),
        ("triggers", ctypes.c_uint8 * 2), ("x", ctypes.c_int16),
        ("y", ctypes.c_int16), ("right", ctypes.c_int16 * 2),
    ]

    def nes_buttons(self):
        masks = (0x1000, 0x2000, 0x20, 0x10, 1, 2, 4, 8)
        value = sum(1 << i for i, mask in enumerate(masks) if self.buttons & mask)
        if abs(self.x) > 12000:
            value |= 128 if self.x > 0 else 64
        if abs(self.y) > 12000:
            value |= 16 if self.y > 0 else 32
        return value


class Xbox:
    def __init__(self):
        self.state = XboxState()
        self.slot = None
        self.retry = 0
        self.get_state = None
        if hasattr(ctypes, "WinDLL"):
            for dll in ("xinput1_4", "xinput9_1_0"):
                try:
                    self.get_state = ctypes.WinDLL(dll).XInputGetState
                    break
                except OSError:
                    continue

    def read(self):
        if not self.get_state or monotonic() < self.retry:
            return 0
        slots = range(4) if self.slot is None else (self.slot,)
        for slot in slots:
            if self.get_state(slot, ctypes.byref(self.state)) == 0:
                self.slot = slot
                return self.state.nes_buttons()
        self.slot = None
        self.retry = monotonic() + 1
        return 0
