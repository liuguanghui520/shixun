package com.chongqing.cspstation;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.Locale;

final class Views {
    static final int BG=0xfff5f5f7, INK=0xff1d1d1f, DARK=0xff000000, WHITE=0xffffffff,
        MUTED=0xff636368, BLUE=0xff0066cc, SOFT=0xffeaf3ff, BORDER=0xffe0e0e0,
        FOCUS=0xff0071e3, SKY=0xff2997ff, PEARL=0xfffafafc, TILE=0xff272729,
        AMBER=0xffa04e0a, RED=0xffb42318, WASH=0xff42666e, SERVICE=0xff885628;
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
        LinearLayout v=col();v.setBackground(bg(WHITE,18));pad(v,20,16);return v;
    }
    TextView text(String s,int size,int color,boolean bold){
        TextView t=new TextView(c);t.setText(s);t.setTextSize(size);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL);t.setIncludeFontPadding(false);
        t.setTypeface(Typeface.create(Typeface.SANS_SERIF,bold?600:400,false));
        if(size>=17)t.setLetterSpacing(-.012f);
        t.setFontFeatureSettings("tnum");
        if(!bold)t.setLineHeight(Math.round(t.getTextSize()*1.47f));
        return t;
    }
    GradientDrawable outline(int color,int rad,int stroke){
        GradientDrawable g=bg(color,rad);g.setStroke(d(1),stroke);return g;
    }
    void feedback(View view,int radius){
        view.setFocusable(true);
        android.animation.StateListAnimator press=new android.animation.StateListAnimator();
        for(boolean down:new boolean[]{true,false}){
            float scale=down?.95f:1f;
            press.addState(new int[]{down?android.R.attr.state_pressed:-android.R.attr.state_pressed},
                android.animation.ObjectAnimator.ofPropertyValuesHolder(view,
                    android.animation.PropertyValuesHolder.ofFloat("scaleX",scale),
                    android.animation.PropertyValuesHolder.ofFloat("scaleY",scale)).setDuration(100));
        }
        view.setStateListAnimator(press);
        android.graphics.drawable.StateListDrawable ring=new android.graphics.drawable.StateListDrawable();
        GradientDrawable focus=bg(0,radius);focus.setStroke(d(2),FOCUS);
        ring.addState(new int[]{android.R.attr.state_focused},focus);
        view.setForeground(ring);
    }
    TextView button(String s,boolean filled,View.OnClickListener click){
        TextView t=text(s,filled?17:15,filled?WHITE:BLUE,false);pad(t,14,8);t.setGravity(Gravity.CENTER);
        t.setMinHeight(d(44));t.setMinimumWidth(d(44));
        t.setBackground(filled?bg(BLUE,99):outline(WHITE,99,BLUE));
        t.setOnClickListener(click);feedback(t,99);
        return t;
    }
    TextView utility(String label,View.OnClickListener click){
        TextView t=button(label,false,click);t.setTextSize(14);pad(t,10,6);
        t.setBackground(bg(BG,8));feedback(t,8);return t;
    }
    void rule(LinearLayout box){
        View line=new View(c);line.setBackgroundColor(BORDER);box.addView(line,new LinearLayout.LayoutParams(M,1));
    }
    ImageView icon(int res,int tint,int padding){
        ImageView img=new ImageView(c);img.setImageResource(res);img.setColorFilter(tint);pad(img,padding,padding);return img;
    }
    ImageView tool(int res,String description,View.OnClickListener click){
        ImageView i=icon(res,BLUE,11);i.setContentDescription(description);
        i.setBackground(bg(WHITE,99));i.setOnClickListener(click);feedback(i,99);return i;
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
    static int hue(String id){return "V07".equals(id)?BLUE:"V02".equals(id)?SERVICE:WASH;}
    static JSONObject car(JSONObject data,String id){
        JSONArray a=data.optJSONArray("cars");
        if(a!=null)for(int i=0;i<a.length();i++)if(id.equals(a.optJSONObject(i).optString("id")))return a.optJSONObject(i);
        return new JSONObject();
    }
    static String kind(String k){return "BROKEN".equals(k)?"破损":"DIRTY".equals(k)?"污渍":"正常";}
    static int color(String k){return "BROKEN".equals(k)?AMBER:"DIRTY".equals(k)?WASH:MUTED;}
    static String clock(long ms){return ms<=0?"—":new java.text.SimpleDateFormat("HH:mm:ss",Locale.CHINA).format(new java.util.Date(ms));}
    static JSONObject obj(Object...pairs){
        JSONObject o=new JSONObject();
        try{for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);}catch(JSONException e){throw new IllegalArgumentException(e);}
        return o;
    }
    static void enable(View v,boolean value){v.setEnabled(value);v.setAlpha(value?1:.48f);}
}
