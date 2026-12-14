# Diagnostik SIM800L (terpisah dari firmware utama)

Sketch `SIM800L_Diagnostic.ino` menggunakan ESP32 Dev Module, USB Serial 115200, dan SIM800L pada UART1 RX GPIO18 / TX GPIO19 / 115200. Tidak ada GPS, MQTT, TLS, relay, FIFO, atau telemetri produksi. Jangan jalankan jika hardware belum dinyatakan aman.

## Kompilasi dan upload

Gunakan Arduino CLI dari Arduino IDE 2. Pastikan port benar-benar milik ESP32 dan Serial Monitor lain ditutup. Dari PowerShell:

```powershell
$cli = 'C:\Users\Lenovo\AppData\Local\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe'
& $cli compile --fqbn esp32:esp32:esp32 'D:\Proyek Mandiri\PM-TRAVEL\firmware\SIM800L_Diagnostic'
& $cli compile --fqbn esp32:esp32:esp32 --upload --port COM11 'D:\Proyek Mandiri\PM-TRAVEL\firmware\SIM800L_Diagnostic'
```

Setelah monitor serial 115200 terhubung, kirim `p` untuk respons AT mentah sebelum dan setelah satu `modem.init()`. `s` mengambil snapshot mentah lagi tanpa mengubah status modem. Jika diperlukan sebagai pembanding dan kondisi hardware tetap aman, `r` melakukan **satu** `modem.restart()` setelah `p`, lalu snapshot lagi. Tidak ada restart otomatis. Simpan seluruh output serial beserta timestamp; jangan simpulkan kondisi sinyal dari nilai parsing saja.

## Mengembalikan firmware utama

Sebelum tes diagnostik, source firmware utama dibackup di `C:\Users\Lenovo\Downloads\PM_TRAVEL_Firmware_Recovery\PM_TRAVEL_Firmware_Recovery.ino.backup-20261212-before-sim800-diagnostic`. Backup ini identik dengan source firmware utama saat backup dibuat. Setelah selesai, pastikan hardware aman dan port ESP32 benar, lalu:

```powershell
$cli = 'C:\Users\Lenovo\AppData\Local\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe'
& $cli compile --fqbn esp32:esp32:esp32 --upload --port COM11 'C:\Users\Lenovo\Downloads\PM_TRAVEL_Firmware_Recovery'
```

Perintah restore **tidak** dijalankan otomatis dalam tahap pembuatan sketch. Jangan gunakan firmware PM_08 lama untuk restore karena menggunakan broker publik tanpa TLS. Pastikan versi utama masih memakai `nexus-tracker.duckdns.org`, `3.24.114.164`, dan sertifikat MQTT yang sesuai sebelum upload.
