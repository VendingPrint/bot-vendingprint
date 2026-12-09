"""
Komunikasi serial dengan ESP32 (servo tombol power printer + sensor kertas).

Protokol (sesuai firmware .ino):
  Kirim : 'p' = tekan singkat, 'l' = tekan lama, 's' = minta status kertas
  Terima: ">> Selesai"                      -> perintah tekan sudah dieksekusi
          "!! PERINGATAN: KERTAS MENIPIS"   -> kertas habis/menipis (kejadian)
          "Kertas cukup"                    -> kertas sudah diisi lagi
          "Status: KERTAS MENIPIS|kertas cukup" -> balasan perintah 's'

Satu thread latar membaca serial terus-menerus dan otomatis menyambung ulang
kalau kabel USB dicabut.
"""
import asyncio
import logging
import threading
import time
from typing import Awaitable, Callable, Optional

import serial  # pyserial

log = logging.getLogger("esp32")

PRESS_SHORT = "p"
PRESS_LONG = "l"
DURATION = {PRESS_SHORT: 0.3 + 0.5, PRESS_LONG: 3.0 + 0.5}  # lama tekan + jeda firmware (detik)


class Esp32Error(Exception):
    pass


class Esp32Client:
    def __init__(self, port: str, baud: int,
                 on_paper_change: Callable[[bool], Awaitable[None]],
                 invert_sensor: bool = False):
        self.port, self.baud = port, baud
        self._invert = invert_sensor              # True = balik arti sensor di sisi bot
        self._on_paper_change = on_paper_change   # dipanggil dengan low=True/False
        self._ser: Optional[serial.Serial] = None
        self._write_lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop = threading.Event()
        self._done = threading.Event()            # di-set saat ">> Selesai" diterima
        self._status_evt = threading.Event()
        self.connected = False
        self.paper_low: Optional[bool] = None     # None = belum diketahui
        self.busy = False

    # ── lifecycle ──────────────────────────────────────────
    def start(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop
        threading.Thread(target=self._reader, name="esp32-reader", daemon=True).start()

    def stop(self):
        self._stop.set()

    # ── thread pembaca ─────────────────────────────────────
    def _reader(self):
        while not self._stop.is_set():
            try:
                self._ser = serial.Serial(self.port, self.baud, timeout=1)
                time.sleep(2)  # ESP32 reset saat port dibuka; tunggu boot
                self.connected = True
                log.info("ESP32 terhubung di %s", self.port)
                self._write("s")  # minta status kertas awal
                while not self._stop.is_set():
                    raw = self._ser.readline()
                    if raw:
                        self._handle_line(raw.decode("utf-8", "ignore").strip())
            except (serial.SerialException, OSError) as e:
                if self.connected:
                    log.warning("ESP32 terputus: %s", e)
                self.connected = False
                self.paper_low = None
                if self._ser:
                    try:
                        self._ser.close()
                    except Exception:
                        pass
                self._ser = None
                self._stop.wait(5)  # coba sambung ulang tiap 5 detik

    def _handle_line(self, line: str):
        if not line:
            return
        log.info("ESP32 >> %s", line)
        up = line.upper()
        if line.startswith(">> Selesai"):
            self._done.set()
        elif "PERINGATAN: KERTAS MENIPIS" in up or "STATUS: KERTAS MENIPIS" in up:
            self._set_paper(True)
        elif line == "Kertas cukup" or "STATUS: KERTAS CUKUP" in up:
            self._set_paper(False)

    def _set_paper(self, low: bool):
        if self._invert:
            low = not low
        prev = self.paper_low
        self.paper_low = low
        self._status_evt.set()
        # Peringatan "habis": kirim tiap status BERUBAH jadi habis (termasuk saat startup,
        #   dari status belum diketahui, supaya kertas yang sudah habis sebelum bot jalan tetap terlapor).
        # Kabar "terisi": hanya kalau sebelumnya memang diketahui habis (hindari
        #   notifikasi palsu dari event yang selalu dikirim ESP32 saat boot).
        if prev != low and (low or prev is True) and self._loop:
            asyncio.run_coroutine_threadsafe(self._on_paper_change(low), self._loop)

    def _write(self, ch: str):
        with self._write_lock:
            if not self._ser or not self.connected:
                raise Esp32Error("ESP32 tidak terhubung")
            self._ser.write(ch.encode())
            self._ser.flush()

    # ── API untuk bot (BLOCKING, panggil via asyncio.to_thread) ──
    def press(self, mode: str) -> None:
        if not self.connected:
            raise Esp32Error("ESP32 tidak terhubung")
        if self.busy:
            raise Esp32Error("Servo sedang bekerja, tunggu sebentar")
        self.busy = True
        try:
            self._done.clear()
            self._write(mode)
            if not self._done.wait(DURATION[mode] + 3):
                raise Esp32Error("ESP32 tidak membalas (tidak ada konfirmasi selesai)")
        finally:
            self.busy = False

    def refresh_status(self) -> Optional[bool]:
        """Minta status kertas terbaru. True = menipis, None = tidak ada balasan."""
        if not self.connected:
            raise Esp32Error("ESP32 tidak terhubung")
        self._status_evt.clear()
        self._write("s")
        self._status_evt.wait(3)
        return self.paper_low
