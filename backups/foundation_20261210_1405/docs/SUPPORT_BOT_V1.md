# قابلیت‌های ربات پشتیبانی - قرارداد موتور v3

## قرارداد NXB
- موتور قراردادهای v2 و v3 را می‌پذیرد؛ گراف‌های قدیمی v2 همچنان قابل واردسازی هستند.
- قرارداد v3 بلوک‌های ورودی چندمرحله‌ای و پشتیبانی از تیکت را اضافه می‌کند.
- migration افزایشی `010_support_tickets.sql` جدول‌های `support_tickets` و `support_ticket_events` را ایجاد می‌کند.

## بلوک‌ها
| نوع | پیکربندی | خروجی |
| --- | --- | --- |
| `input.capture` | نام متغیر، prompt، نوع text/number/choice، حدود، TTL و پیام نامعتبر | captured / waiting / invalid |
| `support.ticket_create` | متغیر عنوان و شرح، دسته‌بندی یا عنوان ثابت | next |
| `support.ticket_lookup` | متغیر شناسه | found / not_found |
| `support.ticket_update` | متغیر شناسه و وضعیت جدید | updated / not_found |
| `support.handoff` | شناسه گفتگوی اپراتور و شناسه فرستنده مجاز | sent / unconfigured |

## ماندگاری
- وضعیت ورودی‌های معلق بر اساس bot و chat ذخیره می‌شود.
- پس از ساخت مجدد Engine، پیام کاربر از همان گره دریافت ورودی ادامه می‌یابد.
- ورودی نامعتبر وضعیت انتظار را حفظ می‌کند تا کاربر دوباره تلاش کند.
- تیکت‌ها و رویدادهای آن‌ها در SQLite ذخیره می‌شوند.
- دسترسی خواندن تیکت برای کاربر به bot_id و chat_id محدود است.

## امنیت اپراتور
- دستور `/reply NX-XXXXXXXXXX متن پاسخ` پاسخ را به مالک تیکت ارسال و رویداد را ثبت می‌کند.
- دستور `/resolve NX-XXXXXXXXXX` تیکت را حل‌شده می‌کند و به کاربر اطلاع می‌دهد.
- هر دستور با bot_id، operator_chat_id، operator_sender_id و ticket_id بررسی می‌شود.

## مهاجرت و اعتبارسنجی
```powershell
.\.venv\Scripts\python.exe -m scripts.initialize_database
.\.venv\Scripts\python.exe -m scripts.verify_database
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

برای بارگذاری کد جدید در پردازهٔ مرکزی، پردازه باید به‌صورت کنترل‌شده دوباره راه‌اندازی شود. این تغییرات گراف منتشرشده یا وضعیت فعال/غیرفعال ربات‌ها را خودکار تغییر نمی‌دهند.
