"""Síntese mono e reprodução em blocos com waveOut do Windows."""

import ctypes as ct
import struct
from array import array
from threading import Event, Thread

from apu import RATE


class Mixer:
    def __init__(self):
        self.phase = [0.0] * 4
        self.noise = 1
        self.dc = 0.0

    def render(self, voices, volume, count, dmc_samples=None):
        pulses, triangle, noise, level = voices
        samples = array("h")
        phase = self.phase
        for _ in range(count):
            pulse = 0
            for i, (frequency, duty, amplitude) in enumerate(pulses):
                phase[i] = (phase[i] + frequency / RATE) % 1
                if phase[i] < duty:
                    pulse += amplitude
            phase[2] = (phase[2] + triangle / RATE) % 1
            step = int(phase[2] * 32)
            tri = min(step, 31 - step) if triangle else 0
            frequency, tap, amplitude = noise
            if amplitude:
                phase[3] += frequency / RATE
                while phase[3] >= 1:
                    feedback = (self.noise ^ (self.noise >> tap)) & 1
                    self.noise = (self.noise >> 1) | (feedback << 14)
                    phase[3] -= 1
            hiss = 0 if self.noise & 1 else amplitude
            dac = dmc_samples.popleft() if dmc_samples else level
            tnd = tri / 8227 + hiss / 12241 + dac / 22638
            mixed = 95.88 * pulse / (8128 + 100 * pulse) + 159.79 * tnd / (1 + 100 * tnd)
            self.dc += 0.005 * (mixed - self.dc)
            samples.append(int((mixed - self.dc) * volume * 32000))
        return samples.tobytes()


class WaveHeader(ct.Structure):
    _fields_ = [("data", ct.c_void_p), ("size", ct.c_uint32), ("recorded", ct.c_uint32),
                ("user", ct.c_size_t), ("flags", ct.c_uint32), ("loops", ct.c_uint32),
                ("next", ct.c_void_p), ("reserved", ct.c_size_t)]


class Audio:
    def __init__(self):
        self.volume = 0.35
        self.stop_event = Event()
        self.thread = None
        self.error = None

    def start(self, apu):
        self.stop()
        self.error = None
        if not hasattr(ct, "windll"):
            raise OSError("A saída de áudio requer Windows.")
        self.api = ct.windll.winmm
        self.handle = ct.c_void_p()
        # WAVEFORMATEX PCM, um canal de 16 bits.
        fmt = struct.pack("<HHIIHHH", 1, 1, RATE, RATE * 2, 2, 16, 0)
        self.check(self.api.waveOutOpen(ct.byref(self.handle), -1, fmt, 0, 0, 0))
        self.stop_event.clear()
        self.thread = Thread(target=self.play, args=(apu,), daemon=True)
        self.thread.start()

    @staticmethod
    def check(result):
        if result:
            raise OSError(f"Falha na saída de áudio do Windows (código {result}).")

    def play(self, apu):
        mixer = Mixer()
        buffers = [ct.create_string_buffer(2048) for _ in range(3)]
        headers = []
        try:
            for buffer in buffers:
                header = WaveHeader(ct.addressof(buffer), len(buffer))
                self.check(self.api.waveOutPrepareHeader(self.handle, ct.byref(header), ct.sizeof(header)))
                headers.append(header)
            while not self.stop_event.is_set():
                for header in headers:
                    if header.flags & 16:  # WHDR_INQUEUE
                        continue
                    pcm = mixer.render(apu.voices(), self.volume, header.size // 2, apu.dmc_samples)
                    ct.memmove(header.data, pcm, header.size)
                    self.check(self.api.waveOutWrite(self.handle, ct.byref(header), ct.sizeof(header)))
                self.stop_event.wait(0.004)
        except OSError as error:
            self.error = error
        finally:
            self.api.waveOutReset(self.handle)
            for header in headers:
                self.api.waveOutUnprepareHeader(self.handle, ct.byref(header), ct.sizeof(header))
            self.api.waveOutClose(self.handle)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join()
            self.thread = None
