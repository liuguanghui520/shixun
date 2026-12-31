package com.chongqing.cspstation;

import android.content.Context;
import java.io.*;
import java.util.Locale;
import org.json.JSONArray;

final class Station {
    static final String VERSION="CSP01-5210d3075d";
    static final int COUNT=25594;
    static final float[] points=new float[COUNT*2];
    static JSONArray roads=new JSONArray();
    static boolean ready;

    static synchronized void load(Context context) throws Exception {
        if(ready) return;
        try(DataInputStream in=new DataInputStream(new BufferedInputStream(context.getAssets().open("csp01.bin")))){
            if(in.readInt()!=COUNT) throw new IOException("镜位数量不匹配");
            for(int i=0;i<points.length;i+=2){
                points[i]=in.readInt()/100000f;
                points[i+1]=-in.readInt()/100000f;
            }
            if(in.read()!=-1) throw new IOException("镜位数据长度异常");
        }
        try(InputStream in=context.getAssets().open("roads.json"); ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[4096];int n;
            while((n=in.read(b))!=-1) out.write(b,0,n);
            roads=new JSONArray(out.toString("UTF-8"));
        }
        try(InputStream in=context.getAssets().open("sector.json")){
            SectorRoute.load(in);
        }
        ready=true;
    }
    static int parse(String s){
        if(s==null||s.length()!=6||s.charAt(0)!='H') return -1;
        int n=0;
        for(int i=1;i<6;i++){int d=s.charAt(i)-'0';if(d<0||d>9)return -1;n=n*10+d;}
        return n<COUNT?n:-1;
    }
    static String label(int n){return n>=0&&n<COUNT?String.format(Locale.ROOT,"H%05d",n):"待确认";}
}
