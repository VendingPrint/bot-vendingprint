# Bot Telegram VendingPrint

Cara menjalankan:

1. Buat file `.env`
2. Isi `.env` dengan:
```
TELEGRAM_BOT_TOKEN=xxx...
```

3. Buat environment python:
```
python3 -m venv venv
source venv/bin/activate
```

3. Install dependencies:
```
pip install -r requirements.txt
```
4. Jalankan program:
```
python3 main.py
```

5. Test kirim pesan dan file di bot telegram yang dibuat (dalam kasus ini https://t.me/vendingprint_syuhada_taufiq_bot)



## Integrasi ESP32 (servo power printer + sensor kertas)

1. Colok ESP32 ke STB via USB, cek port: `ls /dev/ttyUSB* /dev/ttyACM*`
2. Beri izin akses serial: `sudo usermod -aG dialout $USER` (lalu login ulang)
3. Isi `.env`: `ESP32_PORT=/dev/ttyUSB0` dan `ADMIN_IDS=<id telegram kamu>` (wajib untuk notifikasi)
4. `pip install -r requirements.txt` (menambah `pyserial`)

Command Telegram (khusus admin):
- `/power` — tekan tombol power singkat (kirim `p` ke ESP32)
- `/powerlama` — tekan tombol power lama 3 detik (kirim `l`)
- `/kertas` — cek status sensor kertas (kirim `s`)

Kalau notifikasi terbalik (kertas cukup dibilang habis atau sebaliknya), set `ESP32_SENSOR_INVERT=true` di `.env` dan restart bot. Tidak perlu compile ulang ESP32.

Saat sensor mendeteksi kertas habis, bot otomatis mengirim notifikasi ke semua `ADMIN_IDS`, dan memberi kabar lagi saat kertas sudah diisi.
