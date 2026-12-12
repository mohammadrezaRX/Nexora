from pathlib import Path
p=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\MainActivity.java")
s=p.read_text(encoding="utf-8-sig")

def rep(old,new,label):
    global s
    if old not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    s=s.replace(old,new,1)

# Imports and request code
rep("import android.content.Intent;","import android.content.Intent;\nimport android.content.ClipData;\nimport android.database.Cursor;\nimport android.provider.OpenableColumns;","Android file picker imports")
rep("    private static final int CREATE_SUPPORT_PACKAGE = 4105;","    private static final int CREATE_SUPPORT_PACKAGE = 4105;\n    private static final int IMPORT_PROJECT_FILES = 4110;","project file picker code")

# Creator drawer: retire support and data.record from the new UI; add files and flow controls.
old='''        addDrawerSection(items, "قالب‌های آمادهٔ پشتیبانی (اختیاری)");
        addDrawerItem(items, "ثبت درخواست", "عنوان و شرح درخواست کاربر را در پایگاه داده ثبت می‌کند.",
                () -> addTicketCreate());
        addDrawerItem(items, "پیگیری درخواست", "با شناسه تیکت، وضعیت همان کاربر را بررسی می‌کند.",
                () -> addTicketLookup());
        addDrawerItem(items, "تغییر وضعیت درخواست", "وضعیت درخواست را به‌روزرسانی می‌کند.",
                () -> addTicketUpdate());
        addDrawerItem(items, "ارجاع به پشتیبان انسانی", "جزئیات تیکت را برای مقصد اپراتور ارسال می‌کند.",
                () -> addHandoff());
'''
rep(old,'''        // پشتیبانی اختصاصی و بلوک‌های قدیمی آن فقط برای سازگاری پروژه‌های قبلی نگه داشته شده‌اند.
''',"hide Support category")
old='''        addDrawerItem(items, "\\\\u0645\\\\u062f\\\\u06cc\\\\u0631\\\\u06cc\\\\u062a \\\\u0631\\\\u06a9\\\\u0648\\\\u0631\\\\u062f",
                "\\\\u0633\\\\u0627\\\\u062e\\\\u062a\\\\u060c \\\\u062e\\\\u0648\\\\u0627\\\\u0646\\\\u062f\\\\u0646\\\\u060c \\\\u0648\\\\u06cc\\\\u0631\\\\u0627\\\\u06cc\\\\u0634\\\\u060c \\\\u062d\\\\u0630\\\\u0641 \\\\u0648 \\\\u0641\\\\u0647\\\\u0631\\\\u0633\\\\u062a \\\\u0631\\\\u06a9\\\\u0648\\\\u0631\\\\u062f\\\\u0647\\\\u0627\\\\u06cc \\\\u0627\\\\u062e\\\\u062a\\\\u0635\\\\u0627\\\\u0635\\\\u06cc.",
                () -> addRecord());
'''
if old in s:
    s=s.replace(old,"        // data.record is not part of the current Nexora creator foundation.\\n",1)
else:
    # Equivalent raw text line pattern may be written as unicode escapes.
    record_end = s.find("() -> addRecord());")
    if record_end < 0: raise RuntimeError("Could not locate legacy record drawer action")
    record_start = s.rfind("        addDrawerItem(items,", 0, record_end)
    line_end = s.find("\\n", record_end)
    s = s[:record_start] + "        // data.record is not part of the current Nexora creator foundation.\\n" + s[line_end+1:]

# Extend input capture edit form with max retry control.
rep('''            EditText invalid = addField(fields, "پیام خطای ورودی", node.config.optString("invalid_message"));
            addVariableInsertionRow(fields, invalid);
            Runnable refreshInputFields = () -> {''','''            EditText invalid = addField(fields, "پیام خطای ورودی", node.config.optString("invalid_message"));
            addVariableInsertionRow(fields, invalid);
            Spinner attempts = spinner(new String[] {"یک تلاش", "دو تلاش", "سه تلاش", "پنج تلاش", "ده تلاش"});
            int attemptValue = node.config.optInt("max_attempts", 1);
            int[] attemptOptions = {1, 2, 3, 5, 10};
            for (int i = 0; i < attemptOptions.length; i++) if (attemptOptions[i] == attemptValue) attempts.setSelection(i);
            fields.addView(text("حداکثر تلاش برای پاسخ معتبر", 11, colorMuted(), true));
            fields.addView(attempts, spinnerParams());
            Runnable refreshInputFields = () -> {''',"input editor retries")
rep('''                    node.config.put("invalid_message", invalid.getText().toString().trim());
                    node.config.remove("choices");''','''                    node.config.put("invalid_message", invalid.getText().toString().trim());
                    node.config.put("max_attempts", new int[] {1, 2, 3, 5, 10}[
                            Math.max(0, Math.min(attempts.getSelectedItemPosition(), 4))]);
                    node.config.remove("choices");''',"save capture retries")

# Add project files manager + file project/send node forms before addFileReceive.
marker='''    private void addFileReceive() {'''
new_funcs='''    private void manageProjectFiles() {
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
rep(marker,new_funcs+marker,"project file manager forms")

# onActivityResult: accept a single URI or ClipData before requiring data.getData.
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
rep(old,new,"project files on activity result")

p.write_text(s,encoding="utf-8")
print("MAIN_ACTIVITY_FILE_SYSTEM_UI_OK")
