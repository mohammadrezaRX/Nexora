# NEXORA Foundation — Progress 2026-12-10

## قطعیات محصول (نسخهٔ معتبر)

- محیط سازنده کاملاً بصری است؛ سازنده نباید کد یا JSON بنویسد/ویرایش کند.
- بلوک‌های بدون انتخاب مسیر باید مستقل روی بوم قرار گیرند؛ بلوک‌ها فقط با انتخاب مسیر مشخص به آن متصل شوند.
- خروجی‌های بی‌اتصال می‌توانند پایان طبیعی مسیر باشند؛ اتصال به `flow.end` برای هر خروجی اجباری نیست.
- `data.record` جزء معماری هدف یا هستهٔ محصول نیست و نباید محور طراحی جدید شود. سازگاری پروژه‌های قدیمی تا زمان مهاجرت امن جداگانه بررسی می‌شود.
- Work Item System، Conversation Routing و Activity/History به‌عنوان زیرسیستم‌های مستقل ساخته نمی‌شوند. شناسهٔ گفتگو برای شناسایی همان گفتگو کافی است.
- چندحسابی و نقش/مجوز ادمین‌ها به مرحلهٔ آینده موکول شده‌اند.
- Spinnerهای بومی Android باید در ادامه با کنترل‌های بازشوی گرافیکی Nexora جایگزین شوند.

## اصلاحات انجام‌شده در این مرحله

1. در `GraphDocument.terminals()` نبود انتخاب دیگر به معنای انتخاب خودکار اولین پایان نیست.
2. افزودن Action، بلوک شاخه‌ای، شرط منفرد و گروه شرط در حالت بدون انتخاب، یک بلوک مستقل می‌سازد.
3. اعتبارسنجی اندروید خروجی‌های بدون اتصال را می‌پذیرد؛ مسیر می‌تواند به‌طور طبیعی تمام شود.
4. اعتبارسنجی موتور Python نیز دیگر اتصال همهٔ خروجی‌ها را اجباری نمی‌کند.
5. `GraphDocument.fromProjectJson()` قرارداد نسخهٔ ۵ را می‌پذیرد؛ این همان نسخه‌ای است که نویسندهٔ فعلی پروژه ذخیره می‌کند.
6. اسکریپت بیلد برای تحمل پیام‌های stderr استاندارد javac اصلاح شد، بدون نادیده‌گرفتن کد خروجی واقعی javac.

## تأییدها

- بکاپ سورس Nexora: `D:\NEXORA\backups\foundation_20261210_1405`
- بکاپ سورس موتور: `D:\Rubika Bot Builder\backups\foundation_20261210_1405`
- مجموعهٔ تست‌های Python موتور: موفق، کد خروجی ۰.
- بیلد Android: موفق؛ APK در `D:\NEXORA\build\NEXORA-debug.apk` ساخته و امضای آن بررسی شد.
- APK روی دستگاه نصب یا از نظر ظاهری/تعامل واقعی آزمایش نشده است.
- فرایند `YourWorldSandbox.exe` در زمان بررسی در حال اجرا بود و دست‌نخورده باقی ماند. بات مرکزی در فهرست پردازش‌ها پیدا نشد و راه‌اندازی نشد.

## یافته‌های باز برای سیستم متغیرها

- `data.set_variable` فقط متغیر زمان اجرای همان پیام را تنظیم می‌کند.
- `data.set_conversation` مقدار را ماندگار می‌کند، اما ذخیره‌سازی فعلی با `bot_id + chat_id` کلید می‌خورد؛ این برای وضعیت مستقل هر فرستنده در گروه کافی نیست.
- `logic.condition` در صورت نبود متغیر، رشتهٔ خالی می‌خواند؛ باید متغیر تعریف‌نشده/مقداردهی‌نشده به‌صورت صریح تشخیص داده شود.
- برای سناریوی login نیاز به مقداردهی اولیه فقط هنگام نبود مقدار، مقدار پایدار per-user، و بلوک تنظیم مقدار پس از موفقیت ورود است.
- اجرای «فقط بار اول» یا «پس از سپری‌شدن بازه» نیازمند gate پایدار با دامنهٔ کاربر/گفتگو/ربات و زمان آخرین اجرا است؛ زمان‌بندی دقیق مستقل از پیام کاربر مرحلهٔ جداگانه‌ای است.
- Input Capture در حال حاضر وضعیت انتظار و شناسهٔ بلوک فعال را ذخیره می‌کند و اجرا را از همان بلوک دریافت ورودی از سر می‌گیرد؛ شمارندهٔ تلاش ناموفق و مسیر پایان تلاش‌ها هنوز نیازمند تکمیل است.
- ارتباط واقعی button ID از ساخت صفحه‌کلید تا callback روبیکا و متغیر `button_id` باید end-to-end آزموده شود.

## گام‌های بعدی

1. مدل متغیرها: موقت، conversation-scoped و user-scoped؛ نوع داده، مقدار اولیه، مقداردهی فقط در صورت نبود مقدار.
2. اصلاح خطایابی شرط‌ها و انتخاب متغیرهای معتبر در UI.
3. بررسی و تست end-to-end شناسهٔ دکمه‌ها و callbackها.
4. افزودن gate «اولین بار/پس از بازه» با ذخیره‌سازی پایدار.
5. تکمیل retry/حداکثر تلاش Input Capture و سپس Loopهای محدود.
6. حذف بلوک‌ها و رابط پشتیبانی از محصول جدید، با حفظ مسیر مهاجرت امن برای فایل‌های قدیمی.
7. جایگزینی Spinnerهای اندرویدی با کنترل‌های بصری Nexora.


## Branding update — 2026-12-10

- Source asset: `D:\Rubika Bot Builder\nexora_icon.png` (1254×1254 RGBA, transparent corner).
- Derived Android launcher asset: `app/src/main/res/drawable-nodpi/ic_launcher.png` (512×512 RGBA; transparency preserved).
- Manifest now sets both `android:icon` and `android:roundIcon` to `@drawable/ic_launcher`, and application label to `Nexora`.
- In-app header uses the same launcher image and shows `Nexora` (English brand spelling).
- Backup: `D:\NEXORA\backups\branding_20261210_1415`.
- Rebuilt APK: `D:\NEXORA\build\NEXORA-debug.apk`; build exit code 0. APK badging confirms `application-label:'Nexora'` and launcher icon resource `res/drawable-nodpi-v4/ic_launcher.png`.
- App was not installed or launched on a device in this step.
