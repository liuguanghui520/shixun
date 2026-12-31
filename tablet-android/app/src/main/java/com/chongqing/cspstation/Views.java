package com.chongqing.cspstation;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.Locale;

final class Views {
    static final int BG=0xfff1f5f3, INK=0xff142d2a, DARK=0xff103e38, WHITE=0xffffffff,
        MUTED=0xff526b66, TEAL=0xff097566, SOFT=0xffe3f2ec, BORDER=0xffdfe9e5,
        BLUE=0xff256bb5, AMBER=0xffba591b, RED=0xffab382b;
    static final int M=-1,W=-2;
    final Context c;
    Views(Context c){this.c=c;}
    int d(int v){return v<0?v:Math.round(c.getResources().getDisplayMetrics().density*v);}
    LinearLayout.LayoutParams lp(int w,int h){return new LinearLayout.LayoutParams(d(w),d(h));}
    LinearLayout.LayoutParams grow(){return new LinearLayout.LayoutParams(0,W,1f);}
    LinearLayout.LayoutParams fill(){return new LinearLayout.LayoutParams(M,0,1f);}
    void pad(View v,int x,int y){v.setPadding(d(x),d(y),d(x),d(y));}
    void gap(LinearLayout l,int n){l.addView(new Space(c),lp(n,n));}
    LinearLayout row(){LinearLayout r=new LinearLayout(c);r.setGravity(Gravity.CENTER_VERTICAL);return r;}
    LinearLayout col(){LinearLayout r=new LinearLayout(c);r.setOrientation(LinearLayout.VERTICAL);return r;}
    GradientDrawable bg(int color,int rad){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(d(rad));return g;
    }
    LinearLayout card(){
        LinearLayout v=col();v.setBackground(bg(WHITE,16));pad(v,14,13);return v;
    }
    TextView text(String s,int size,int color,boolean bold){
        TextView t=new TextView(c);t.setText(s);t.setTextSize(size);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL);t.setIncludeFontPadding(false);
        if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));return t;
    }
    TextView button(String s,boolean filled,View.OnClickListener click){
        TextView t=text(s,14,filled?WHITE:TEAL,true);pad(t,10,9);t.setGravity(Gravity.CENTER);
        t.setMinHeight(d(44));t.setBackground(bg(filled?TEAL:SOFT,12));t.setOnClickListener(click);t.setFocusable(true);
        android.util.TypedValue ripple=new android.util.TypedValue();
        if(c.getTheme().resolveAttribute(android.R.attr.selectableItemBackground,ripple,true))t.setForeground(c.getDrawable(ripple.resourceId));
        return t;
    }
    ImageView icon(int res,int tint,int padding){
        ImageView img=new ImageView(c);img.setImageResource(res);img.setColorFilter(tint);pad(img,padding,padding);return img;
    }
    ImageView tool(int res,String description,View.OnClickListener click){
        ImageView i=icon(res,TEAL,11);i.setContentDescription(description);
        i.setBackground(bg(WHITE,12));i.setOnClickListener(click);i.setFocusable(true);return i;
    }
    ScrollView scroll(LinearLayout body){
        ScrollView s=new ScrollView(c);s.setFillViewport(true);s.setVerticalScrollBarEnabled(false);s.addView(body,new ScrollView.LayoutParams(M,W));return s;
    }
    static String state(JSONObject data){
        switch(data.optString("status")){
            case "RUNNING":return "巡检中"; case "PAUSED":return "已暂停"; case "ENDED":return "已结束"; default:return "待启动";
        }
    }
    static String name(String id){return "V07".equals(id)?"07 巡检车":"V02".equals(id)?"02 维修车":"10 清洗车";}
    static int hue(String id){return "V07".equals(id)?BLUE:"V02".equals(id)?AMBER:TEAL;}
    static JSONObject car(JSONObject data,String id){
        JSONArray a=data.optJSONArray("cars");
        if(a!=null)for(int i=0;i<a.length();i++)if(id.equals(a.optJSONObject(i).optString("id")))return a.optJSONObject(i);
        return new JSONObject();
    }
    static String kind(String k){return "BROKEN".equals(k)?"破损":"DIRTY".equals(k)?"污渍":"正常";}
    static int color(String k){return "BROKEN".equals(k)?AMBER:"DIRTY".equals(k)?TEAL:MUTED;}
    static String clock(long ms){return ms<=0?"—":new java.text.SimpleDateFormat("HH:mm:ss",Locale.CHINA).format(new java.util.Date(ms));}
    static JSONObject obj(Object...pairs){
        JSONObject o=new JSONObject();
        try{for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);}catch(JSONException e){throw new IllegalArgumentException(e);}
        return o;
    }
    static void enable(View v,boolean value){v.setEnabled(value);v.setAlpha(value?1:.48f);}
}
