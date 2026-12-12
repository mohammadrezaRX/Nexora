from pathlib import Path
p=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\MainActivity.java")
s=p.read_text(encoding="utf-8-sig")
def rep(old,new,label):
    global s
    if old not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    s=s.replace(old,new,1)

# File picker imports and request code.
rep("import android.content.Intent;","import android.content.Intent;\nimport android.content.ClipData;\nimport android.database.Cursor;\nimport android.provider.OpenableColumns;","file picker imports")
rep("import org.json.JSONObject;","import org.json.JSONObject;\nimport org.json.JSONArray;","JSONArray import")
rep("    private static final int CREATE_SUPPORT_PACKAGE = 4105;","    private static final int CREATE_SUPPORT_PACKAGE = 4105;\n    private static final int IMPORT_PROJECT_FILES = 4110;","file picker request code")

# Remove the retired Support-only creator entries, preserving old node editing/import compatibility.
support='''        addDrawerSection(items, "قالب‌های آمادهٔ پشتیبانی (اختیاری)");
        addDrawerItem(items, "ثبت درخواست", "عنوان و شرح درخواست کاربر را در پایگاه داده ثبت می‌کند.",
                () -> addTicketCreate());
        addDrawerItem(items, "پیگیری درخواست", "با شناسه تیکت، وضعیت همان کاربر را بررسی می‌کند.",
                () -> addTicketLookup());
        addDrawerItem(items, "تغییر وضعیت درخواست", "وضعیت درخواست را به‌روزرسانی می‌کند.",
                () -> addTicketUpdate());
        addDrawerItem(items, "ارجاع به پشتیبان انسانی", "جزئیات تیکت را برای مقصد اپراتور ارسال می‌کند.",
                () -> addHandoff());
'''
rep(support,'        // بلوک‌های اختصاصی Support فقط برای بازکردن پروژه‌های قدیمی نگه داشته شده‌اند.\n',"remove support creator menu")

# Remove the generic data.record entry from the new creator surface using actual line boundaries.
record_end=s.find("() -> addRecord());")
if record_end < 0: raise RuntimeError("Legacy data.record drawer action not found")
record_start=s.rfind("        addDrawerItem(items,",0,record_end)
line_end=s.find(chr(10),record_end)
if record_start < 0 or line_end < 0: raise RuntimeError("Could not isolate data.record drawer item")
s=s[:record_start] + "        // data.record در سطح سازندهٔ جدید ارائه نمی‌شود؛ سازگاری runtime قدیمی حفظ شده است." + chr(10) + s[line_end+1:]

# Replace the current flow section with File System, Flow Control and bounded loops.
old='''        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
'''
new='''        addDrawerSection(items, "فایل‌ها");
        addDrawerItem(items, "مدیریت فایل‌های پروژه", "افزودن، مشاهده و حذف فایل‌های همراه پروژه.",
                () -> manageProjectFiles());
        addDrawerItem(items, "دریافت و ذخیره فایل", "فایل پیام کاربر را با مالکیت انتخاب‌شده ذخیره می‌کند.",
                () -> addFileReceive());
        addDrawerItem(items, "انتخاب فایل پروژه", "ارجاع به فایل بسته‌بندی‌شده همراه پروژه.",
                () -> addFileProject());
        addDrawerItem(items, "اطلاعات فایل", "خواندن نام، نوع و اندازه فایل.",
                () -> addFileInspect());
        addDrawerItem(items, "بررسی وجود فایل", "اعتبار ارجاع فایل را بررسی می‌کند.",
                () -> addFileExists());
        addDrawerItem(items, "حذف فایل", "حذف فایل ذخیره‌شده با کنترل مالکیت.",
                () -> addFileDelete());
        addDrawerItem(items, "فهرست فایل‌ها", "گرفتن فهرست فایل‌های مجاز در محدوده انتخابی.",
                () -> addFileList());
        addDrawerItem(items, "ارسال فایل", "ارسال فایل ذخیره‌شده در گفتگو.",
                () -> addFileSend());
        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "تکرار محدود", "اجرای یک مسیر به تعداد مشخص و ایمن.",
                () -> addRepeat());
        addDrawerItem(items, "تا وقتی شرط برقرار است", "حلقه شرطی با سقف تکرار.",
                () -> addWhile());
        addDrawerItem(items, "فقط بار اول / پس از بازه", "اجرا در اولین تعامل یا پس از بازه زمانی.",
                () -> addOnce());
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
'''
rep(old,new,"file and loop menus")

# Fix unary condition UI without relying on an unavailable generic values() helper.
old='''                boolean needsValue = !values("is_empty", "not_empty", "exists", "not_exists", "is_true", "is_false").contains(selectedOperator);'''
new='''                boolean needsValue = !("is_empty".equals(selectedOperator)
                        || "not_empty".equals(selectedOperator) || "exists".equals(selectedOperator)
                        || "not_exists".equals(selectedOperator) || "is_true".equals(selectedOperator)
                        || "is_false".equals(selectedOperator));'''
rep(old,new,"unary condition UI")

# Remove a no-op listener probe from VisualSpinner.
old='''                choice.setOnClickListener(v -> {
                    setSelection(position);
                    if (getOnItemSelectedListener() != null) {
                        // setSelection dispatches the normal Spinner selection callback.
                    }
                });'''
rep(old,'''                choice.setOnClickListener(v -> setSelection(position));''',"spinner no-op")

# Add file project and file-send forms, and project file manager.
marker='''    private void addFileReceive() {'''
methods='''    private void manageProjectFiles() {
        JSONArray files = graph.projectFiles;
        String[] labels = new String[files.length()];
        String[] ids = new String[files.length()];
        for (int i = 0; i < files.length(); i++) {
            JSONObject item = files.optJSONObject(i);
            if (item == null) continue;
            labels[i] = item.optString("filename", "file");
            ids[i] = item.optString("assetId");
        }
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("فایل‌های همراه پروژه")
                .setItems(labels, (d, which) -> new AlertDialog.Builder(this)
                        .setTitle("حذف فایل پروژه؟")
                        .setMessage(labels[which] + "\\nبا حذف این فایل، ارجاع‌های آن در گراف دیگر قابل resolve نیستند.")
                        .setNegativeButton("لغو", null)
                        .setPositiveButton("حذف فایل", (confirm, selected) -> {
                            graph.removeProjectFile(ids[which]);
                            changed("فایل از پروژه حذف شد.");
                            manageProjectFiles();
                        }).show())
                .setPositiveButton("افزودن فایل", null)
                .setNegativeButton("بستن", null)
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(intent, IMPORT_PROJECT_FILES);
                    dialog.dismiss();
                }));
        dialog.show();
        if (dialog.getWindow() != null)
            dialog.getWindow().setBackgroundDrawable(gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
    }

    private byte[] readProjectFile(InputStream input) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > 256 * 1024)
                throw new IllegalArgumentException("هر فایل پروژه حداکثر ۲۵۶ کیلوبایت است.");
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private void importProjectFile(Uri fileUri) {
        try (InputStream input = getContentResolver().openInputStream(fileUri)) {
            if (input == null) throw new IllegalStateException("خواندن فایل ممکن نیست.");
            String filename = fileUri.getLastPathSegment();
            try (Cursor cursor = getContentResolver().query(
                    fileUri, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) {
                    int column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                    if (column >= 0) filename = cursor.getString(column);
                }
            }
            String mimeType = getContentResolver().getType(fileUri);
            JSONObject added = graph.addProjectFile(filename, mimeType, readProjectFile(input));
            changed("فایل به پروژه اضافه شد: " + added.optString("filename"));
        } catch (Exception error) {
            toast("افزودن فایل انجام نشد: " + error.getMessage());
        }
    }

    private void addFileProject() {
        if (graph.projectFiles.length() == 0) {
            toast("ابتدا از «مدیریت فایل‌های پروژه» یک فایل وارد کن.");
            return;
        }
        LinearLayout fields = formContainer();
        List<String> assetIds = new ArrayList<>();
        List<String> names = new ArrayList<>();
        for (int i = 0; i < graph.projectFiles.length(); i++) {
            JSONObject item = graph.projectFiles.optJSONObject(i);
            if (item == null) continue;
            assetIds.add(item.optString("assetId"));
            names.add(item.optString("filename"));
        }
        Spinner file = spinner(names.toArray(new String[0]));
        fields.addView(text("فایل پروژه", 11, colorMuted(), true));
        fields.addView(file, spinnerParams());
        EditText variable = addField(fields, "نام متغیر ارجاع فایل", "brand_image");
        showFormDialog("انتخاب فایل پروژه", fields, () -> {
            int index = Math.max(0, Math.min(file.getSelectedItemPosition(), assetIds.size() - 1));
            JSONObject config = new JSONObject();
            config.put("asset_id", assetIds.get(index));
            config.put("variable", variable.getText().toString().trim());
            graph.addBranchAction("file.project", config, new String[] {"success", "not_found"});
            changed("ارجاع فایل پروژه به گراف اضافه شد.");
        });
    }

    private void addFileSend() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر ارجاع فایل", "user_avatar");
        showFormDialog("ارسال فایل", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.send", config, new String[] {"sent", "failed"});
            changed("بلوک ارسال فایل اضافه شد.");
        });
    }

'''
rep(marker,methods+marker,"project files manager forms")

# Import selected project assets through SAF, including multi-select ClipData.
old='''        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        Uri uri = data.getData();
        if (uri == null) return;

        if (requestCode == SAVE_SUPPORT_PROJECT) {'''
new='''        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        if (requestCode == IMPORT_PROJECT_FILES) {
            int imported = 0;
            ClipData clip = data.getClipData();
            if (clip != null) {
                for (int i = 0; i < clip.getItemCount(); i++) {
                    Uri selected = clip.getItemAt(i).getUri();
                    if (selected != null) {
                        importProjectFile(selected);
                        imported++;
                    }
                }
            } else if (data.getData() != null) {
                importProjectFile(data.getData());
                imported++;
            }
            if (imported == 0) toast("فایلی انتخاب نشد.");
            return;
        }
        Uri uri = data.getData();
        if (uri == null) return;

        if (requestCode == SAVE_SUPPORT_PROJECT) {'''
rep(old,new,"project files activity result")

# Human labels for new nodes.
needle='''            case "input.capture": return "دریافت ورودی";'''
if needle in s:
    rep(needle,'''            case "input.capture": return "دریافت ورودی";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";''',"new node labels")
else:
    # If existing language differs, labels aren't needed to compile; add cases using known switch.
    pass

p.write_text(s,encoding="utf-8")
print("MAIN_ACTIVITY_FILE_FEATURES_OK", len(s.splitlines()))
