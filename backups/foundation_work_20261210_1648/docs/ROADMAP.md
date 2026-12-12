# Roadmap

## Phase 0 — Foundation
- [x] نیازمندی‌ها، معماری، مرزبندی امنیتی و قرارداد API
- [x] ساختار پروژه و migrationهای SQLite

## Phase 1 — Rubika adapter and secure connection
- [x] Token مرکزی از فایل محرمانهٔ محلی
- [x] getMe، getUpdates، sendMessage و Chat Keypad
- [x] اعتبارسنجی Token ربات کاربر با getMe در CLI مخفی
- [x] Windows DPAPI و جلوگیری از ثبت Token خام در SQLite
- [ ] self-service امن برای اتصال Token از سمت کاربر
- [ ] آزمون کنترل‌شدهٔ نرخ درخواست و چند Token واقعی

## Phase 2 — Bot Engine and graph lifecycle
- [x] مدل BotDefinition، Node، Edge و Registry مجاز
- [x] اعتبارسنجی گراف، تنظیمات، یال‌ها، دسترسی‌پذیری و نبود چرخه
- [x] اجرای Trigger، Send Text، Temporary Variable، Condition، Delay و End
- [x] Conversation State با TTL، جداسازی bot/chat و بلوک حذف
- [x] گزارش Execution و trace امن Nodeها
- [x] محدودیت زمان، گام، تأخیر و طول خروجی
- [x] مخزن گراف SQLite، ذخیرهٔ Draft، clone نسخه و انتشار نسخهٔ معتبر
- [x] گراف منتشرشده بدون تغییر می‌ماند؛ ویرایش روی Draft جدید انجام می‌شود
- [x] کنترل خطای گراف خراب، متن خروجی خالی و لغو اجرای در حال انجام
- [ ] صف پایدار، idempotency سراسری و بازیابی اجرای نیمه‌تمام
- [ ] گسترش بلوک‌ها با Wait/Resume، رسانه، فایل، کیبورد و زمان‌بندی

## Phase 3 — Central chat application
- [x] منوی فارسی و Chat Keypadهای زمینه‌ای
- [x] ساخت و مدیریت ربات، تغییر نام، فعال/غیرفعال و حذف تأییدشده
- [x] Graph Builder گفتگومحور: پاسخ، شرط برابر/شامل، متغیر موقت و پایدار، حذف حافظه، مکث و پیش‌نمایش
- [x] اعتبارسنجی و انتشار از داخل چت
- [x] session مالک‌محور و جلوگیری از ویرایش هم‌زمان گراف یک ربات
- [x] قالب‌بندی پیام‌های منو، مدیریت، راهنما و پیام‌های وضعیت
- [ ] پذیرش دستی رابط در چت زنده پس از آخرین تغییر
- [ ] تست سرتاسری یک ربات مشتری با Token واقعی و پیام آزمایشی
- [ ] پاسخ‌های قابل‌مشاهدهٔ خطا و گزارش اجرا برای صاحب ربات

## Phase 4 — Template library
- [ ] ساخت قالب‌های داخلی و دسته‌بندی
- [ ] کپی مستقل همراه نسخه‌بندی و پاک‌سازی داده‌های شخصی
- [ ] اعتبارسنجی، moderation و انتشار قالب

## Phase 5 — Extended block language
- [ ] Wait for reply و ادامهٔ اجرای مکالمه
- [ ] کیبوردهای ربات مشتری و callbackها
- [ ] رسانه، فایل، زمان‌بندی و یکپارچه‌سازی‌های مجاز
- [ ] حلقه‌های محدود و subflowهای قابل استفادهٔ مجدد

## Phase 6 — Reliability and deployment
- [ ] صف پایدار، retry policy و recovery پس از restart
- [ ] rate-limit و مانیتورینگ چندرباته
- [ ] پشتیبان‌گیری و بازیابی خودکار
- [ ] HTTPS Webhook و Inline Keypad
- [ ] پنل وب روی همان Application Services و Engine

## معیار عبور
برای هر قابلیت: قرارداد روشن، پیاده‌سازی، تست خودکار، تست عملی و تأیید مالک پروژه. «تست خودکار موفق» به‌تنهایی معادل پذیرش زنده نیست.
