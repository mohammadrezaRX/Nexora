package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import com.azrael.nexora.graph.GraphDocument;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Independent, module-oriented group management editor.
 * Configuration is stored locally as a versioned JSON document. Runtime
 * execution is still delegated to the shared Nexora Engine and advanced graph.
 */
public final class GroupManagerActivity extends Activity {
    private static final int BG=0xFF080D17, CARD=0xFF142235, BORDER=0xFF263F56;
    private static final int TEXT=0xFFEEF7FF, MUTED=0xFF91A9BD, ACCENT=0xFFFF9A78;
    private static final String PREFS="nexora_group_manager", CONFIG_KEY="config_v1";
    private JSONObject config;
    private LinearLayout content;

    private static final String[][] MODULES = {
        {"link_filter","فیلتر لینک","حذف پیام‌های دارای لینک از اعضای عادی","نظارت و ضداسپم"},
        {"slow_mode","Slow Mode","محدودکردن فاصلهٔ ارسال پیام هر عضو","نظارت و ضداسپم"},
        {"duplicate","پیام تکراری","شناسایی پیام‌های تکراری در بازهٔ زمانی","نظارت و ضداسپم"},
        {"keyword_filter","فیلتر کلمات","مدیریت واژه‌ها و عبارت‌های ممنوع","نظارت و ضداسپم"},
        {"welcome","ورود و خروج اعضا","پیام خوش‌آمدگویی و ثبت رویداد خروج","اعضا و دسترسی"},
        {"member_tools","اطلاعات اعضا","اطلاعات عضو، تعداد اعضا و مدیران","اعضا و دسترسی"},
        {"warnings","سیستم اخطار","شمارش اخطار و سیاست تخلف تکراری","اقدامات مدیریتی"},
        {"moderation","اقدامات مدیریتی","حذف پیام، مسدودسازی و رفع مسدودیت","اقدامات مدیریتی"},
        {"rules","قوانین گروه","متن قوانین و دستور مشاهدهٔ آن","قوانین و گزارش‌ها"},
        {"reports","گزارش فعالیت","ثبت رخدادها و مرور گزارش‌های مدیریتی","قوانین و گزارش‌ها"}
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        loadConfig();
        buildScreen();
    }

    private void loadConfig() {
        try {
            String raw=getSharedPreferences(PREFS,MODE_PRIVATE).getString(CONFIG_KEY,null);
            config=raw==null?new JSONObject():new JSONObject(raw);
            if(config.optInt("schemaVersion",0)!=1) {
                config=new JSONObject(); config.put("schemaVersion",1);
            }
            for(String[] m:MODULES) {
                JSONObject item=config.optJSONObject(m[0]);
                if(item==null) { item=new JSONObject(); item.put("enabled",defaultEnabled(m[0])); config.put(m[0],item); }
            }
        } catch(Exception e) { config=new JSONObject(); }
    }

    private boolean defaultEnabled(String key) { return "link_filter".equals(key)||"rules".equals(key); }
    private JSONObject item(String key) {
        JSONObject value=config.optJSONObject(key);
        if(value==null) { value=new JSONObject(); try { value.put("enabled",false); config.put(key,value); } catch(Exception ignored){} }
        return value;
    }
    private boolean enabled(String key) { return item(key).optBoolean("enabled",false); }
    private void setEnabled(String key,boolean value) { try { item(key).put("enabled",value); persist(); } catch(Exception ignored){} }
    private void persist() {
        try { config.put("schemaVersion",1); getSharedPreferences(PREFS,MODE_PRIVATE).edit().putString(CONFIG_KEY,config.toString()).apply(); }
        catch(Exception e) { Toast.makeText(this,"ذخیره تنظیمات انجام نشد.",Toast.LENGTH_SHORT).show(); }
    }

    private void buildScreen() {
        ScrollView scroll=new ScrollView(this); scroll.setFillViewport(true); scroll.setBackgroundColor(BG);
        content=new LinearLayout(this); content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18),dp(22),dp(18),dp(28)); content.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        scroll.addView(content);
        content.addView(text("NEXORA  /  GROUP MANAGER",11,ACCENT,true));
        addText("مدیریت گروه",27,TEXT,true,8,0);
        addText("ماژول‌ها را فعال کن و تنظیمات هرکدام را جداگانه تعیین کن. تنظیمات به‌صورت محلی ذخیره می‌شوند.",13,MUTED,false,6,16);
        addSummary();
        String last="";
        for(String[] m:MODULES) {
            if(!last.equals(m[3])) { section(m[3]); last=m[3]; }
            addModule(m);
        }
        section("ابزارها");
        content.addView(button("اعتبارسنجی تنظیمات",true,v->validateConfig()));
        content.addView(button("پیش‌نمایش پیکربندی",false,v->showPreview()));
        content.addView(button("ورود به گراف حرفه‌ای",false,v->openGraph()));
        content.addView(button("بازگشت",false,v->finish()));
        setContentView(scroll);
    }

    private void addSummary() {
        LinearLayout box=new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setPadding(dp(13),dp(12),dp(13),dp(12));
        box.setBackground(panel(0xFF10283A,BORDER,14));
        TextView title=text("وضعیت پیکربندی",13,TEXT,true); box.addView(title);
        TextView desc=text(enabledCount()+" ماژول از "+MODULES.length+" ماژول فعال است. تغییرات به‌صورت خودکار ذخیره می‌شوند.",11,MUTED,false);
        LinearLayout.LayoutParams p=params(-1,-2); p.topMargin=dp(5); box.addView(desc,p);
        LinearLayout.LayoutParams bp=params(-1,-2); bp.bottomMargin=dp(12); content.addView(box,bp);
    }

    private int enabledCount() { int n=0; for(String[] m:MODULES) if(enabled(m[0])) n++; return n; }

    private void section(String title) { addText(title,17,TEXT,true,18,3); }
    private void addModule(String[] m) {
        String key=m[0]; LinearLayout card=new LinearLayout(this); card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(13),dp(10),dp(13),dp(10)); card.setBackground(panel(CARD,BORDER,14));
        LinearLayout.LayoutParams cp=params(-1,-2); cp.topMargin=dp(8); content.addView(card,cp);
        LinearLayout row=new LinearLayout(this); row.setGravity(Gravity.CENTER_VERTICAL); row.setOrientation(LinearLayout.HORIZONTAL);
        TextView name=text(m[1],14,TEXT,true); row.addView(name,new LinearLayout.LayoutParams(0,-2,1));
        Switch toggle=new Switch(this); toggle.setChecked(enabled(key));
        toggle.setOnCheckedChangeListener((b,on)->{setEnabled(key,on);});
        row.addView(toggle); card.addView(row);
        TextView desc=text(m[2],11,MUTED,false); LinearLayout.LayoutParams dpv=params(-1,-2); dpv.topMargin=dp(4); card.addView(desc,dpv);
        TextView edit=text("تنظیمات ماژول  ›",11,ACCENT,true); LinearLayout.LayoutParams ep=params(-1,dp(34)); ep.topMargin=dp(5);
        card.addView(edit,ep); edit.setOnClickListener(v->editModule(m));
    }

    private void editModule(String[] m) {
        final String key=m[0]; final JSONObject old=item(key);
        LinearLayout form=new LinearLayout(this); form.setOrientation(LinearLayout.VERTICAL); form.setPadding(dp(4),dp(4),dp(4),dp(4));
        java.util.ArrayList<EditText> fields=new java.util.ArrayList<>();
        java.util.ArrayList<String> fieldKeys=new java.util.ArrayList<>();
        java.util.ArrayList<CheckBox> checks=new java.util.ArrayList<>();
        java.util.ArrayList<String> checkKeys=new java.util.ArrayList<>();
        if("slow_mode".equals(key)) {
            addField(form,fields,fieldKeys,old,"seconds","فاصله ارسال (ثانیه)", "10",InputType.TYPE_CLASS_NUMBER);
            addCheck(form,checks,checkKeys,old,"exempt_admins","مدیران از محدودیت مستثنا باشند",true);
        } else if("duplicate".equals(key)) {
            addField(form,fields,fieldKeys,old,"window_seconds","بازه تشخیص (ثانیه)","30",InputType.TYPE_CLASS_NUMBER);
            addField(form,fields,fieldKeys,old,"max_repeats","حداکثر تکرار مجاز","3",InputType.TYPE_CLASS_NUMBER);
            addCheck(form,checks,checkKeys,old,"delete_message","حذف پیام تکراری",true);
        } else if("keyword_filter".equals(key)) {
            addField(form,fields,fieldKeys,old,"keywords","کلمات ممنوع (هر خط یک مورد)","",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            addCheck(form,checks,checkKeys,old,"delete_message","حذف پیام دارای کلمه ممنوع",true);
        } else if("welcome".equals(key)) {
            addField(form,fields,fieldKeys,old,"welcome_text","متن خوش‌آمدگویی","به گروه خوش آمدی!",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            addField(form,fields,fieldKeys,old,"leave_text","متن خروج عضو","یکی از اعضا گروه را ترک کرد.",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("warnings".equals(key)) {
            addField(form,fields,fieldKeys,old,"warning_limit","حد اخطار پیش از اقدام","3",InputType.TYPE_CLASS_NUMBER);
            addField(form,fields,fieldKeys,old,"action","اقدام نهایی (delete/ban)","ban",InputType.TYPE_CLASS_TEXT);
            addField(form,fields,fieldKeys,old,"warning_text","متن اخطار","لطفاً قوانین گروه را رعایت کن.",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("rules".equals(key)) {
            addField(form,fields,fieldKeys,old,"command","دستور نمایش قوانین","/rules",InputType.TYPE_CLASS_TEXT);
            addField(form,fields,fieldKeys,old,"rules_text","متن قوانین","۱. احترام به اعضا\n۲. ارسال اسپم ممنوع\n۳. تبلیغات بدون اجازه ممنوع",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("reports".equals(key)) {
            addField(form,fields,fieldKeys,old,"retention_days","مدت نگهداری گزارش (روز)","30",InputType.TYPE_CLASS_NUMBER);
            addCheck(form,checks,checkKeys,old,"log_deletions","ثبت حذف پیام",true);
            addCheck(form,checks,checkKeys,old,"log_members","ثبت رویداد اعضا",true);
            addCheck(form,checks,checkKeys,old,"log_moderation","ثبت اقدامات مدیریتی",true);
        } else if("link_filter".equals(key)) {
            addCheck(form,checks,checkKeys,old,"exempt_admins","مدیران از فیلتر مستثنا باشند",true);
            addCheck(form,checks,checkKeys,old,"warn_user","پس از حذف پیام اخطار بده",true);
        } else if("member_tools".equals(key)) {
            addCheck(form,checks,checkKeys,old,"allow_member_lookup","اطلاعات عضو",true);
            addCheck(form,checks,checkKeys,old,"allow_admin_list","فهرست مدیران",true);
            addCheck(form,checks,checkKeys,old,"allow_member_count","تعداد اعضا",true);
        } else if("moderation".equals(key)) {
            addCheck(form,checks,checkKeys,old,"delete_message","حذف پیام",true);
            addCheck(form,checks,checkKeys,old,"ban_member","مسدودسازی عضو",true);
            addCheck(form,checks,checkKeys,old,"unban_member","رفع مسدودیت عضو",true);
            addCheck(form,checks,checkKeys,old,"admin_only", "فقط مدیران مجاز به اجرای دستورات باشند",true);
        }
        new AlertDialog.Builder(this).setTitle("تنظیمات: "+m[1]).setView(form)
            .setNegativeButton("انصراف",null).setPositiveButton("ذخیره",(d,w)->{
                try {
                    JSONObject updated=new JSONObject(old.toString());
                    for(int i=0;i<fields.size();i++) updated.put(fieldKeys.get(i),fields.get(i).getText().toString().trim());
                    for(int i=0;i<checks.size();i++) updated.put(checkKeys.get(i),checks.get(i).isChecked());
                    String error=validateModule(key,updated);
                    if(error!=null) { Toast.makeText(this,error,Toast.LENGTH_LONG).show(); return; }
                    config.put(key,updated); persist(); buildScreen();
                } catch(Exception e) { Toast.makeText(this,"ذخیره تنظیمات ناموفق بود.",Toast.LENGTH_SHORT).show(); }
            }).show();
    }

    private void addField(LinearLayout parent,java.util.List<EditText> fields,java.util.List<String> keys,
                          JSONObject old,String key,String label,String fallback,int type) {
        TextView caption=text(label,11,MUTED,true); LinearLayout.LayoutParams cp=params(-1,-2); cp.topMargin=dp(7); parent.addView(caption,cp);
        EditText input=new EditText(this); input.setText(old.optString(key,fallback)); input.setTextSize(13); input.setTextColor(TEXT);
        input.setHintTextColor(MUTED); input.setHint(label); input.setInputType(type); input.setSingleLine((type&InputType.TYPE_TEXT_FLAG_MULTI_LINE)==0);
        input.setPadding(dp(9),dp(6),dp(9),dp(6)); input.setBackground(panel(0xFF0B1725,BORDER,9)); parent.addView(input,params(-1,-2));
        fields.add(input); keys.add(key);
    }
    private void addCheck(LinearLayout parent,java.util.List<CheckBox> checks,java.util.List<String> keys,
                          JSONObject old,String key,String label,boolean fallback) {
        CheckBox check=new CheckBox(this); check.setText(label); check.setTextColor(TEXT);
        check.setTextSize(12); check.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
        check.setChecked(old.optBoolean(key,fallback)); parent.addView(check); checks.add(check); keys.add(key);
    }

    private String validateModule(String key,JSONObject value) {
        if("slow_mode".equals(key)) return range(value.optString("seconds"),1,3600,"فاصله ارسال باید بین ۱ تا ۳۶۰۰ ثانیه باشد.");
        if("duplicate".equals(key)) {
            String a=range(value.optString("window_seconds"),1,3600,"بازه تشخیص باید بین ۱ تا ۳۶۰۰ ثانیه باشد.");
            return a!=null?a:range(value.optString("max_repeats"),2,100,"حد تکرار باید بین ۲ تا ۱۰۰ باشد.");
        }
        if("warnings".equals(key)) {
            String error=range(value.optString("warning_limit"),1,100,"حد اخطار باید بین ۱ تا ۱۰۰ باشد.");
            if(error!=null) return error;
            String action=value.optString("action","ban");
            if(!"warn".equals(action) && !"ban".equals(action)) return "اقدام نهایی باید warn یا ban باشد.";
            return null;
        }
        if("reports".equals(key)) return range(value.optString("retention_days"),1,365,"نگهداری گزارش باید بین ۱ تا ۳۶۵ روز باشد.");
        if("rules".equals(key) && value.optString("rules_text").trim().isEmpty()) return "متن قوانین نمی‌تواند خالی باشد.";
        if("keyword_filter".equals(key) && value.optString("keywords").trim().isEmpty()) return "حداقل یک کلمه ممنوع وارد کن.";
        if("welcome".equals(key) && value.optString("welcome_text").trim().isEmpty()) return "متن خوش‌آمدگویی نمی‌تواند خالی باشد.";
        return null;
    }
    private String range(String raw,int min,int max,String message) {
        try { int n=Integer.parseInt(raw.trim()); return n<min||n>max?message:null; }
        catch(Exception e) { return message; }
    }

    private void validateConfig() {
        for(String[] m:MODULES) if(enabled(m[0])) {
            String error=validateModule(m[0],item(m[0]));
            if(error!=null) { Toast.makeText(this,m[1]+": "+error,Toast.LENGTH_LONG).show(); return; }
        }
        Toast.makeText(this,"تنظیمات محلی معتبر هستند. اتصال اجرایی همه ماژول‌ها هنوز نیازمند تکمیل Engine است.",Toast.LENGTH_LONG).show();
    }

    private void showPreview() {
        StringBuilder out=new StringBuilder("پیکربندی مدیریت گروه\n\n");
        for(String[] m:MODULES) {
            JSONObject value=item(m[0]); out.append(enabled(m[0])?"● ":"○ ").append(m[1]);
            if("slow_mode".equals(m[0])&&enabled(m[0])) out.append(" — هر ").append(value.optString("seconds","10")).append(" ثانیه");
            if("duplicate".equals(m[0])&&enabled(m[0])) out.append(" — بازه ").append(value.optString("window_seconds","30")).append(" ثانیه");
            out.append("\n");
        }
        new AlertDialog.Builder(this).setTitle("پیش‌نمایش").setMessage(out.toString()).setPositiveButton("بستن",null).show();
    }

    private void openGraph() {
        try {
            JSONObject moderation = new JSONObject();
            JSONObject links = item("link_filter");
            JSONObject slow = item("slow_mode");
            JSONObject duplicate = item("duplicate");
            JSONObject words = item("keyword_filter");
            JSONObject warnings = item("warnings");
            JSONObject reports = item("reports");
            moderation.put("link_filter", enabled("link_filter"));
            moderation.put("keyword_filter", enabled("keyword_filter"));
            moderation.put("keywords", words.optString("keywords", ""));
            moderation.put("slow_mode_seconds", enabled("slow_mode") ? slow.optInt("seconds", 10) : 0);
            moderation.put("duplicate_window_seconds", enabled("duplicate") ? duplicate.optInt("window_seconds", 30) : 0);
            moderation.put("max_repeats", duplicate.optInt("max_repeats", 3));
            moderation.put("warning_limit", enabled("warnings") ? warnings.optInt("warning_limit", 3) : 0);
            moderation.put("warning_action", warnings.optString("action", "warn"));
            moderation.put("warning_text", warnings.optString("warning_text", "لطفاً قوانین گروه را رعایت کن."));
            boolean exemptAdmins = (!enabled("link_filter") || links.optBoolean("exempt_admins", true))
                    && (!enabled("slow_mode") || slow.optBoolean("exempt_admins", true));
            moderation.put("exempt_admins", exemptAdmins);
            moderation.put("log_activity", enabled("reports"));
            moderation.put("report_retention_days", reports.optInt("retention_days", 30));
            JSONObject memberTools = item("member_tools");
            JSONObject moderationTools = item("moderation");
            moderation.put("allow_member_lookup", enabled("member_tools") && memberTools.optBoolean("allow_member_lookup", true));
            moderation.put("allow_admin_list", enabled("member_tools") && memberTools.optBoolean("allow_admin_list", true));
            moderation.put("allow_member_count", enabled("member_tools") && memberTools.optBoolean("allow_member_count", true));
            moderation.put("allow_ban", enabled("moderation") && moderationTools.optBoolean("ban_member", true));
            moderation.put("allow_unban", enabled("moderation") && moderationTools.optBoolean("unban_member", true));
            moderation.put("allow_delete", enabled("moderation") && moderationTools.optBoolean("delete_message", true));
            GraphDocument graph=GraphDocument.createGroupManagementBlueprint(moderation);
            Intent intent=new Intent(this,MainActivity.class);
            intent.putExtra(MainActivity.EXTRA_PROJECT_JSON,graph.toProjectJson().toString());
            intent.putExtra(MainActivity.EXTRA_PROJECT_NAME,"مدیریت گروه");
            startActivity(intent);
        } catch(Exception error) { Toast.makeText(this,"بازکردن گراف انجام نشد: "+error.getMessage(),Toast.LENGTH_LONG).show(); }
    }

    private void addText(String value,int size,int color,boolean bold,int top,int bottom) {
        TextView v=text(value,size,color,bold); LinearLayout.LayoutParams p=params(-1,-2);
        p.topMargin=dp(top); p.bottomMargin=dp(bottom); content.addView(v,p);
    }
    private View button(String label,boolean primary,View.OnClickListener click) {
        TextView v=text(label+"   ›",13,primary?0xFF07131C:TEXT,true); v.setGravity(Gravity.CENTER);
        v.setBackground(panel(primary?ACCENT:CARD,primary?ACCENT:BORDER,12)); v.setOnClickListener(click);
        LinearLayout.LayoutParams p=params(-1,dp(46)); p.topMargin=dp(9); v.setLayoutParams(p); return v;
    }
    private TextView text(String value,int size,int color,boolean bold) {
        TextView v=new TextView(this); v.setText(value); v.setTextSize(size); v.setTextColor(color);
        v.setTypeface(Typeface.create("sans-serif",bold?Typeface.BOLD:Typeface.NORMAL));
        v.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL); v.setLayoutDirection(View.LAYOUT_DIRECTION_RTL); return v;
    }
    private LinearLayout.LayoutParams params(int w,int h) { return new LinearLayout.LayoutParams(w,h); }
    private GradientDrawable panel(int fill,int stroke,int radius) {
        GradientDrawable d=new GradientDrawable(); d.setColor(fill); d.setCornerRadius(dp(radius));
        if(stroke!=0)d.setStroke(dp(1),stroke); return d;
    }
    private int dp(float v) { return Math.round(v*getResources().getDisplayMetrics().density); }
}
