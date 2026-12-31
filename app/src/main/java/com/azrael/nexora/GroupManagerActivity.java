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
    private static final int TEXT=0xFFEEF7FF, MUTED=0xFF91A9BD, ACCENT=NexoraVisuals.GROUP_TEAL;
    private static final String PREFS="nexora_group_manager", CONFIG_KEY="config_v1";
    private JSONObject config;
    private LinearLayout content;

    private static final String[][] MODULES = {
        {"link_filter","حذف پیام‌های دارای پیوند","پیام‌هایی را که پیوند یا نشانی اینترنتی دارند شناسایی و حذف می‌کند.","نظارت بر پیام‌ها","مثلاً اگر عضوی پیوند یک سایت یا کانال را در گروه بفرستد، پیامش حذف می‌شود."},
        {"slow_mode","فاصلهٔ ارسال پیام","برای پیام‌های هر عضو فاصلهٔ زمانی تعیین می‌کند تا گفتگو پشت سر هم و شلوغ نشود.","نظارت بر پیام‌ها","مثلاً با تنظیم ۱۰ ثانیه، هر عضو باید پس از ارسال یک پیام ۱۰ ثانیه صبر کند."},
        {"flood","جلوگیری از پیام‌های پیاپی","تعداد پیام‌های هر عضو را در یک بازهٔ کوتاه می‌شمارد و ارسال بیش از حد را تشخیص می‌دهد.","نظارت بر پیام‌ها","مثلاً اگر حد را ۵ پیام در ۱۰ ثانیه بگذاری، پیام ششم در همان بازه تخلف محسوب می‌شود."},
        {"duplicate","جلوگیری از پیام تکراری","فرستادن یک متن یکسان را چند بار در فاصلهٔ کوتاه تشخیص می‌دهد.","نظارت بر پیام‌ها","مثلاً فرستادن چندبارهٔ «یکی جواب بده» در کمتر از نیم دقیقه شناسایی می‌شود."},
        {"keyword_filter","حذف واژه‌های ممنوع","واژه‌ها و عبارت‌هایی را که خودت مشخص می‌کنی در پیام‌ها جست‌وجو می‌کند.","نظارت بر پیام‌ها","مثلاً اگر عبارت «تبلیغ کانال» را اضافه کنی، پیام‌های شامل آن عبارت شناسایی می‌شوند."},
        {"warnings","اخطار به اعضا","تخلف‌های عضو را می‌شمارد و پس از رسیدن به حد تعیین‌شده، اخطار یا مسدودسازی را اجرا می‌کند.","واکنش به تخلف","مثلاً پس از ۳ تخلف، ربات یک اخطار نهایی می‌دهد یا عضو را مسدود می‌کند."},
        {"rules","قوانین گروه","متن قوانین را نگه می‌دارد و با دستور مشخص‌شده برای اعضا می‌فرستد.","راهنما و گزارش","مثلاً عضو دستور «/قوانین» را می‌فرستد و متن قوانین گروه را دریافت می‌کند."},
        {"reports","ثبت گزارش فعالیت","پیام‌ها و تخلف‌های شناسایی‌شده را برای بررسی بعدی ثبت می‌کند.","راهنما و گزارش","مثلاً می‌توانی بعداً بررسی کنی چه تخلف‌هایی ثبت شده‌اند؛ نمایش این گزارش‌ها در برنامه هنوز در حال تکمیل است."}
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
            // Remove obsolete manual-administration and unsupported membership modules
            // from configurations created by earlier Group Manager builds.
            config.remove("welcome");
            config.remove("member_tools");
            config.remove("moderation");
            JSONObject slow = config.optJSONObject("slow_mode");
            if(slow!=null) slow.remove("exempt_admins");
            JSONObject links = config.optJSONObject("link_filter");
            if(links!=null) { links.remove("exempt_admins"); links.remove("warn_user"); }
            JSONObject duplicate = config.optJSONObject("duplicate");
            if(duplicate!=null) duplicate.remove("delete_message");
            JSONObject keywords = config.optJSONObject("keyword_filter");
            if(keywords!=null) keywords.remove("delete_message");
            JSONObject reports = config.optJSONObject("reports");
            if(reports!=null) {
                reports.remove("log_deletions");
                reports.remove("log_members");
                reports.remove("log_moderation");
            }
            persist();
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
        ScrollView scroll=new ScrollView(this); scroll.setFillViewport(true); scroll.setBackground(NexoraVisuals.backdrop(this, ACCENT));
        content=new LinearLayout(this); content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18),dp(22),dp(18),dp(28)); content.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        scroll.addView(content);
        content.addView(text("NEXORA",11,ACCENT,true));
        addText("مدیریت گروه",27,TEXT,true,7,0);
        addText("رفتار ربات را برای گروهت تنظیم کن. هر قابلیتی را که لازم داری روشن کن و نمونه و توضیحش را قبل از تغییر تنظیمات بخوان.",13,MUTED,false,7,16);
        addSummary();
        String last="";
        for(String[] m:MODULES) {
            if(!last.equals(m[3])) { section(m[3]); last=m[3]; }
            addModule(m);
        }
        section("ابزارهای مدیریت");
        content.addView(button("بررسی تنظیمات",true,v->validateConfig()));
        content.addView(button("دیدن خلاصهٔ تنظیمات",false,v->showPreview()));
        content.addView(button("ویرایش منطق پیشرفته",false,v->openGraph()));
        content.addView(button("بازگشت",false,v->finish()));
        setContentView(scroll);
        NexoraMotion.revealChildren(content);
    }

    private void addSummary() {
        LinearLayout box=new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setPadding(dp(13),dp(12),dp(13),dp(12));
        box.setBackground(NexoraVisuals.card(this,0xFF10283A,ACCENT,14));
        box.setElevation(dp(3));
        TextView title=text("وضعیت ربات",14,TEXT,true); box.addView(title);
        TextView desc=text(enabledCount()+" قابلیت از "+MODULES.length+" قابلیت روشن است. تغییرات بعد از هر بار ذخیره، روی همین دستگاه نگهداری می‌شوند.",12,MUTED,false);
        LinearLayout.LayoutParams p=params(-1,-2); p.topMargin=dp(5); box.addView(desc,p);
        LinearLayout.LayoutParams bp=params(-1,-2); bp.bottomMargin=dp(12); content.addView(box,bp);
    }

    private int enabledCount() { int n=0; for(String[] m:MODULES) if(enabled(m[0])) n++; return n; }

    private void section(String title) { addText(title,17,ACCENT,true,22,4); }
    private void addModule(String[] m) {
        String key=m[0];
        LinearLayout card=new LinearLayout(this); card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(15),dp(13),dp(15),dp(13)); card.setBackground(NexoraVisuals.card(this,CARD,ACCENT,17));
        card.setElevation(dp(3));
        LinearLayout.LayoutParams cp=params(-1,-2); cp.topMargin=dp(9); content.addView(card,cp);

        LinearLayout row=new LinearLayout(this); row.setGravity(Gravity.CENTER_VERTICAL);
        row.setOrientation(LinearLayout.HORIZONTAL);
        TextView name=text(m[1],15,TEXT,true);
        row.addView(name,new LinearLayout.LayoutParams(0,-2,1));
        TextView state=text(enabled(key)?"روشن":"خاموش",10,enabled(key)?ACCENT:MUTED,true);
        state.setPadding(dp(8),dp(4),dp(8),dp(4));
        state.setBackground(NexoraVisuals.chip(this, ACCENT, enabled(key)));
        row.addView(state);
        Switch toggle=new Switch(this); toggle.setChecked(enabled(key));
        toggle.setOnCheckedChangeListener((b,on)->{
            setEnabled(key,on);
            state.setText(on?"روشن":"خاموش");
            state.setTextColor(on?ACCENT:MUTED);
            state.setBackground(NexoraVisuals.chip(this, ACCENT, on));
        });
        LinearLayout.LayoutParams tp=params(-2,-2); tp.setMarginStart(dp(9)); row.addView(toggle,tp);
        card.addView(row);

        TextView desc=text(m[2],12,MUTED,false);
        desc.setLineSpacing(dp(3),1f);
        LinearLayout.LayoutParams dpv=params(-1,-2); dpv.topMargin=dp(8); card.addView(desc,dpv);

        TextView example=text("مثال: "+m[4],11,0xFFC1D2E0,false);
        example.setLineSpacing(dp(3),1f);
        example.setPadding(dp(10),dp(9),dp(10),dp(9));
        example.setBackground(NexoraVisuals.panelSurface(this,0xFF101D2B,ACCENT,10));
        LinearLayout.LayoutParams xp=params(-1,-2); xp.topMargin=dp(10); card.addView(example,xp);

        if(!"link_filter".equals(key)) {
            TextView edit=text("تغییر تنظیمات  ←",12,ACCENT,true);
            edit.setGravity(Gravity.CENTER_VERTICAL|Gravity.RIGHT);
            edit.setPadding(0,dp(5),0,0);
            LinearLayout.LayoutParams ep=params(-1,dp(38)); ep.topMargin=dp(5);
            card.addView(edit,ep); edit.setOnClickListener(v->editModule(m));
            NexoraMotion.press(edit);
        }
    }

    private void editModule(String[] m) {
        final String key=m[0]; final JSONObject old=item(key);
        LinearLayout form=new LinearLayout(this); form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(12),dp(11),dp(12),dp(11));
        form.setBackground(NexoraVisuals.panelSurface(this,0xFF102030,ACCENT,15));
        TextView explanation=text(m[2],12,MUTED,false);
        explanation.setLineSpacing(dp(3),1f); form.addView(explanation);
        TextView example=text("نمونه: "+m[4],11,0xFFC1D2E0,false);
        example.setLineSpacing(dp(3),1f); example.setPadding(dp(10),dp(9),dp(10),dp(9));
        example.setBackground(NexoraVisuals.panelSurface(this,0xFF10283A,ACCENT,10));
        LinearLayout.LayoutParams exampleParams=params(-1,-2); exampleParams.topMargin=dp(10); exampleParams.bottomMargin=dp(7);
        form.addView(example,exampleParams);
        java.util.ArrayList<EditText> fields=new java.util.ArrayList<>();
        java.util.ArrayList<String> fieldKeys=new java.util.ArrayList<>();
        java.util.ArrayList<CheckBox> checks=new java.util.ArrayList<>();
        java.util.ArrayList<String> checkKeys=new java.util.ArrayList<>();
        if("slow_mode".equals(key)) {
            addField(form,fields,fieldKeys,old,"seconds","چند ثانیه بین دو پیام هر عضو فاصله باشد؟","10",InputType.TYPE_CLASS_NUMBER);
        } else if("flood".equals(key)) {
            addField(form,fields,fieldKeys,old,"window_seconds","بازهٔ بررسی چند ثانیه باشد؟","10",InputType.TYPE_CLASS_NUMBER);
            addField(form,fields,fieldKeys,old,"max_messages","در این مدت چند پیام مجاز باشد؟","5",InputType.TYPE_CLASS_NUMBER);
        } else if("duplicate".equals(key)) {
            addField(form,fields,fieldKeys,old,"window_seconds","پیام‌های تکراری در چه بازه‌ای بررسی شوند؟ (ثانیه)","30",InputType.TYPE_CLASS_NUMBER);
            addField(form,fields,fieldKeys,old,"max_repeats","چند بار تکرار، تخلف محسوب شود؟","3",InputType.TYPE_CLASS_NUMBER);
        } else if("keyword_filter".equals(key)) {
            addField(form,fields,fieldKeys,old,"keywords","واژه‌ها یا عبارت‌های ممنوع را هرکدام در یک خط بنویس.","",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("warnings".equals(key)) {
            addField(form,fields,fieldKeys,old,"warning_limit","پس از چند تخلف اقدام انجام شود؟","3",InputType.TYPE_CLASS_NUMBER);
            TextView actionLabel=text("پس از رسیدن به این تعداد تخلف چه کاری انجام شود؟",11,MUTED,true);
            LinearLayout.LayoutParams alp=params(-1,-2); alp.topMargin=dp(10); form.addView(actionLabel,alp);
            android.widget.RadioGroup actionGroup=new android.widget.RadioGroup(this);
            actionGroup.setOrientation(android.widget.RadioGroup.VERTICAL);
            android.widget.RadioButton warnChoice=new android.widget.RadioButton(this);
            warnChoice.setText("ارسال اخطار نهایی"); warnChoice.setTextColor(TEXT); warnChoice.setId(View.generateViewId());
            android.widget.RadioButton banChoice=new android.widget.RadioButton(this);
            banChoice.setText("مسدود کردن عضو"); banChoice.setTextColor(TEXT); banChoice.setId(View.generateViewId());
            actionGroup.setTag("warning_action");
            actionGroup.addView(warnChoice); actionGroup.addView(banChoice);
            boolean ban="ban".equals(old.optString("action","ban"));
            actionGroup.check(ban?banChoice.getId():warnChoice.getId());
            form.addView(actionGroup);
            addField(form,fields,fieldKeys,old,"warning_text","متنی که همراه اخطار فرستاده می‌شود","لطفاً از فرستادن پیام تبلیغاتی خودداری کن.",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("rules".equals(key)) {
            addField(form,fields,fieldKeys,old,"command","اعضای گروه با فرستادن چه دستوری قوانین را ببینند؟","/قوانین",InputType.TYPE_CLASS_TEXT);
            addField(form,fields,fieldKeys,old,"rules_text","متن قوانینی که برای عضو فرستاده می‌شود","لطفاً پیش از ارسال پیام، این چند نکته را رعایت کن:\n۱. از فرستادن پیام‌های پشت سر هم خودداری کن.\n۲. تبلیغ کانال یا گروه دیگر فقط با اجازهٔ مدیران مجاز است.\n۳. با دیگر اعضا محترمانه گفتگو کن.",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        } else if("reports".equals(key)) {
            addField(form,fields,fieldKeys,old,"retention_days","گزارش‌ها چند روز نگهداری شوند؟","30",InputType.TYPE_CLASS_NUMBER);
            addCheck(form,checks,checkKeys,old,"log_activity","ثبت پیام‌ها و تخلف‌های شناسایی‌شده",true);
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("تنظیمات: "+m[1]).setView(form)
            .setNegativeButton("انصراف",null).setPositiveButton("ذخیره",(d,w)->{
                try {
                    JSONObject updated=new JSONObject(old.toString());
                    for(int i=0;i<fields.size();i++) updated.put(fieldKeys.get(i),fields.get(i).getText().toString().trim());
                    for(int i=0;i<checks.size();i++) updated.put(checkKeys.get(i),checks.get(i).isChecked());
                    if("warnings".equals(key)) {
                        android.widget.RadioGroup group=(android.widget.RadioGroup)form.findViewWithTag("warning_action");
                        android.widget.RadioButton choice=group.findViewById(group.getCheckedRadioButtonId());
                        updated.put("action",choice!=null && choice.getText().toString().contains("مسدود")?"ban":"warn");
                    }
                    String error=validateModule(key,updated);
                    if(error!=null) { Toast.makeText(this,error,Toast.LENGTH_LONG).show(); return; }
                    config.put(key,updated); persist(); buildScreen();
                } catch(Exception e) { Toast.makeText(this,"ذخیره تنظیمات ناموفق بود.",Toast.LENGTH_SHORT).show(); }
            }).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private void addField(LinearLayout parent,java.util.List<EditText> fields,java.util.List<String> keys,
                          JSONObject old,String key,String label,String fallback,int type) {
        TextView caption=text(label,12,TEXT,true); LinearLayout.LayoutParams cp=params(-1,-2); cp.topMargin=dp(7); parent.addView(caption,cp);
        EditText input=new EditText(this); input.setText(old.optString(key,fallback)); input.setTextSize(14); input.setTextColor(TEXT);
        input.setHintTextColor(MUTED); input.setHint("اینجا بنویس"); input.setInputType(type); input.setSingleLine((type&InputType.TYPE_TEXT_FLAG_MULTI_LINE)==0);
        input.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL); input.setPadding(dp(12),dp(9),dp(12),dp(9));
        input.setBackground(NexoraVisuals.field(this,0xFF0B1725,ACCENT,11)); parent.addView(input,params(-1,-2));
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
        if("flood".equals(key)) {
            String a=range(value.optString("window_seconds"),2,120,"بازه سیل پیام باید بین ۲ تا ۱۲۰ ثانیه باشد.");
            return a!=null?a:range(value.optString("max_messages"),2,100,"حد پیام باید بین ۲ تا ۱۰۰ باشد.");
        }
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
        if("rules".equals(key)) {
            if(!value.optString("command","/قوانین").trim().startsWith("/")) return "دستور باید با / شروع شود؛ برای نمونه /قوانین.";
            if(value.optString("rules_text").trim().isEmpty()) return "متن قوانین نمی‌تواند خالی باشد.";
        }
        if("keyword_filter".equals(key) && value.optString("keywords").trim().isEmpty()) return "حداقل یک کلمه ممنوع وارد کن.";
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
        Toast.makeText(this,"تنظیمات همهٔ قابلیت‌های روشن معتبر هستند.",Toast.LENGTH_LONG).show();
    }

    private void showPreview() {
        StringBuilder out=new StringBuilder("خلاصهٔ تنظیمات مدیریت گروه\n\n");
        for(String[] m:MODULES) {
            JSONObject value=item(m[0]); out.append(enabled(m[0])?"● ":"○ ").append(m[1]);
            if("slow_mode".equals(m[0])&&enabled(m[0])) out.append(" — هر ").append(value.optString("seconds","10")).append(" ثانیه یک پیام");
            if("duplicate".equals(m[0])&&enabled(m[0])) out.append(" — ").append(value.optString("max_repeats","3")).append(" بار در ").append(value.optString("window_seconds","30")).append(" ثانیه");
            if("flood".equals(m[0])&&enabled(m[0])) out.append(" — ").append(value.optString("max_messages","5")).append(" پیام در ").append(value.optString("window_seconds","10")).append(" ثانیه");
            out.append("\n");
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("پیش‌نمایش")
                .setMessage(out.toString()).setPositiveButton("بستن",null).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private void openGraph() {
        try {
            JSONObject moderation = new JSONObject();
            JSONObject slow = item("slow_mode");
            JSONObject flood = item("flood");
            JSONObject duplicate = item("duplicate");
            JSONObject words = item("keyword_filter");
            JSONObject warnings = item("warnings");
            JSONObject reports = item("reports");
            JSONObject rules = item("rules");
            moderation.put("rules_enabled", enabled("rules"));
            moderation.put("rules_command", rules.optString("command", "/قوانین"));
            moderation.put("rules_text", rules.optString("rules_text", "لطفاً از فرستادن پیام‌های پشت سر هم و تبلیغ بدون اجازه خودداری کن."));
            moderation.put("link_filter", enabled("link_filter"));
            moderation.put("keyword_filter", enabled("keyword_filter"));
            moderation.put("keywords", words.optString("keywords", ""));
            moderation.put("slow_mode_seconds", enabled("slow_mode") ? slow.optInt("seconds", 10) : 0);
            moderation.put("flood_window_seconds", enabled("flood") ? flood.optInt("window_seconds", 10) : 0);
            moderation.put("flood_max_messages", flood.optInt("max_messages", 5));
            moderation.put("duplicate_window_seconds", enabled("duplicate") ? duplicate.optInt("window_seconds", 30) : 0);
            moderation.put("max_repeats", duplicate.optInt("max_repeats", 3));
            moderation.put("warning_limit", enabled("warnings") ? warnings.optInt("warning_limit", 3) : 0);
            moderation.put("warning_action", warnings.optString("action", "warn"));
            moderation.put("warning_text", warnings.optString("warning_text", "لطفاً قوانین گروه را رعایت کن."));
            moderation.put("log_activity", enabled("reports") && reports.optBoolean("log_activity", true));
            moderation.put("report_retention_days", reports.optInt("retention_days", 30));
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
        v.setBackground(primary?NexoraVisuals.actionButton(this,ACCENT):NexoraVisuals.secondaryButton(this,CARD,ACCENT));
        v.setElevation(dp(primary?4:1)); v.setOnClickListener(click); NexoraMotion.press(v);
        LinearLayout.LayoutParams p=params(-1,dp(46)); p.topMargin=dp(9); v.setLayoutParams(p); return v;
    }
    private TextView text(String value,int size,int color,boolean bold) {
        TextView v=new TextView(this); v.setText(value); v.setTextSize(size); v.setTextColor(color);
        v.setTypeface(Typeface.create("sans-serif",bold?Typeface.BOLD:Typeface.NORMAL));
        v.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL); v.setLayoutDirection(View.LAYOUT_DIRECTION_RTL); return v;
    }
    private LinearLayout.LayoutParams params(int w,int h) { return new LinearLayout.LayoutParams(w,h); }
    private GradientDrawable panel(int fill,int stroke,int radius) {
        return NexoraVisuals.panel(this,fill,ACCENT,radius);
    }
    private int dp(float v) { return Math.round(v*getResources().getDisplayMetrics().density); }
}
