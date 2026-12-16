# اجرای آفلاین Nexora Test Lab با Termux

این روش برای آزمایش موقت روی همان گوشی Android است. کد اصلی BotEngine تغییر نمی‌کند و APK فقط از طریق localhost به Preview متصل می‌شود.

## آماده‌سازی یک‌باره

1. Termux را نصب کن.
2. یک‌بار در Termux اجرا کن:

```bash
pkg install python
```

3. پوشهٔ کامل پروژهٔ شاخهٔ `Engine` را به گوشی منتقل کن؛ مثلاً در `Download/Nexora-Engine`.
4. در Termux دسترسی فایل را فعال کن و پروژه را به فضای داخلی Termux کپی کن:

```bash
termux-setup-storage
cp -r ~/storage/downloads/Nexora-Engine ~/nexora-engine
```

اگر پوشه را در مسیر دیگری گذاشتی، مسیر دستور کپی را مطابق آن تغییر بده.

## اجرای Preview

```bash
cd ~/nexora-engine
bash scripts/run_test_lab_termux.sh
```

اسکریپت نسخهٔ Python را بررسی می‌کند و سرویس را فقط روی `127.0.0.1:8765` اجرا می‌کند. توکن موقت Bearer در Termux نمایش داده می‌شود.

## اتصال APK

در Nexora → Test Lab → اتصال:

- نشانی: `http://127.0.0.1:8765`
- توکن: همان توکنی که Termux چاپ کرده است.

چون Termux و APK روی یک گوشی هستند، نیازی به LAN، آدرس IP گوشی، Wi-Fi، اینترنت یا API روبیکا نیست.

## پایان آزمایش

برای متوقف‌کردن Engine، در Termux کلید `Ctrl+C` را بزن. توکن موقت با توقف سرویس از اعتبار می‌افتد و نشست‌های Preview نیز از بین می‌روند.

## نکات

- پس از آماده‌سازی و انتقال فایل‌ها، اجرای تست آفلاین است.
- وابستگی خارجی Python برای Engine تعریف نشده؛ فقط Python 3.12 یا جدیدتر لازم است.
- این اسکریپت به‌جای Engine جدید، همان `scripts/run_test_lab.py` و همان `BotEngine.execute()` را اجرا می‌کند.
- سرویس روی loopback محدود است؛ `--allow-lan` لازم نیست و نباید پورت را به اینترنت عمومی منتقل کرد.
- این مسیر موقت است. در مرحلهٔ بعد می‌توانیم Python runtime و Engine را داخل APK ادغام کنیم و Termux را حذف کنیم.
