package com.chongqing.cspstation;

import android.app.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import static com.chongqing.cspstation.Views.*;

final class Planner extends LinearLayout {
    private final MainActivity host;
    private final Views v;
    private final FieldMap map;
    private final TextView search,save,explain,discard,add,count,area;
    private final ListView steps;
    private final Rows adapter=new Rows();
    private final List<JSONObject> draft=new ArrayList<>();
    private String selected="",savedSignature="";
    private boolean dirty,wasEditable,conflict,locked,sector;
    private long baseVersion;
    private boolean first=true;

    Planner(MainActivity h){
        super(h);host=h;v=h.v;
        setOrientation(h.wide?HORIZONTAL:VERTICAL);
        FrameLayout mapLayer=new FrameLayout(host);
        map=new FieldMap(host);mapLayer.addView(map,new FrameLayout.LayoutParams(M,M));
        LinearLayout toolbar=v.row();v.pad(toolbar,16,12);
        toolbar.addView(v.utility("返回总览",x->host.show(0)));v.gap(toolbar,8);
        search=v.button("搜索镜号",false,z->searchDialog());
        search.setBackground(v.bg(WHITE,99));toolbar.addView(search);
        v.gap(toolbar,8);toolbar.addView(v.tool(R.drawable.ic_reset,"全站",z->{selected="";map.resetView();labels();}),v.lp(44,44));
        mapLayer.addView(toolbar,new FrameLayout.LayoutParams(W,W,Gravity.END|Gravity.TOP));
        if(h.wide)addView(mapLayer,new LayoutParams(0,M,1));else addView(mapLayer,new LayoutParams(M,0,.39f));
        LinearLayout panel=v.col();v.pad(panel,h.wide?24:16,20);
        if(h.wide)addView(panel,new LayoutParams(0,M,.82f));else addView(panel,new LayoutParams(M,0,.61f));
        area=v.utility("",z->chooseArea());
        area.setBackground(v.bg(WHITE,8));panel.addView(area,v.lp(M,W));v.gap(panel,12);
        LinearLayout header=v.row();count=v.text("",22,INK,true);
        header.addView(count,v.grow());add=v.button("添加镜位",false,z->{if(selected.isEmpty())searchDialog();else change(selected);});
        header.addView(add);panel.addView(header);
        explain=v.text("",14,MUTED,false);v.pad(explain,0,12);panel.addView(explain);
        steps=new ListView(host);steps.setBackground(v.bg(WHITE,18));steps.setClipToOutline(true);steps.setDivider(new android.graphics.drawable.ColorDrawable(BORDER));steps.setDividerHeight(1);
        steps.setSelector(android.R.color.transparent);steps.setAdapter(adapter);panel.addView(steps,v.fill());
        LinearLayout actions=v.row();discard=v.button("撤销编辑",false,z->{
            host.confirm("放弃当前草稿","将恢复到已保存的路线。","放弃",()->{host.storeDraft(null);reload();bind();});
        });
        save=v.button("保存路线",true,z->{
            if(!host.canEdit()||conflict)return;
            if(draft.isEmpty()){host.toast("至少保留一个巡检点");return;}
            host.saveRoute(array());
        });
        v.gap(panel,16);actions.addView(discard,v.grow());v.gap(actions,8);actions.addView(save,new LayoutParams(0,W,1.5f));panel.addView(actions);
        map.setListener(id->select(id,false));
        loadPlan(host.active()||host.hasOpen());
        if(sector)map.post(()->map.focusSector());
    }
    private void chooseArea(){
        if(!host.canEdit()||conflict)return;
        new AlertDialog.Builder(host).setTitle("选择巡检区域")
            .setItems(new String[]{"北向至东北 · 第 18–35 排 · 边缘示例","同一扇区 · 全部正常，自行标记","自选镜位 · 新建点位路线"},(dlg,which)->{
                if(!host.canEdit()||conflict)return;
                JSONArray next=which==2?new JSONArray():SectorRoute.plan();
                if(which==1)for(int i=0;i<next.length();i++)try{
                    next.optJSONObject(i).put("current","NORMAL").put("preset","NORMAL");
                }catch(JSONException ex){throw new IllegalStateException(ex);}
                selected="";readPlan(next);map.resetView();changed();steps.setSelection(0);
                if(sector)map.focusSector();
            }).setNegativeButton("取消",null).show();
    }
    private void loadPlan(boolean active){
        locked=active;
        reload();
        // 选择启动已保存路线后，未保存的草稿不能改变运行中的点位与顺序。
        if(locked)return;
        JSONObject saved=host.readDraft();
        if(saved!=null&&saved.optJSONArray("plan")!=null){
            readPlan(saved.optJSONArray("plan"));dirty=true;baseVersion=saved.optLong("version",-1);
        }
    }
    private JSONArray array(){
        JSONArray out=new JSONArray();
        for(JSONObject p:draft)out.put(obj("mirrorId",p.optString("mirrorId"),"preset",p.optString("preset"),"current",p.optString("preset")));
        return out;
    }
    private int find(String id){for(int i=0;i<draft.size();i++)if(id.equals(draft.get(i).optString("mirrorId")))return i;return -1;}
    private void readPlan(JSONArray a){
        sector=SectorRoute.isSector(a);
        draft.clear();
        for(int i=0;i<a.length();i++){
            JSONObject p=a.optJSONObject(i);
            if(p!=null&&Station.parse(p.optString("mirrorId"))>=0)draft.add(obj("mirrorId",p.optString("mirrorId"),
                    "preset",p.optString("preset"),"current",p.optString("current",p.optString("preset"))));
        }
    }
    private void reload(){
        JSONArray p=host.data.optJSONArray("plan");readPlan(p);
        savedSignature=p.toString();dirty=false;conflict=false;baseVersion=host.data.optLong("version");first=true;
    }
    void select(String id,boolean focus){
        if(Station.parse(id)<0)return;
        selected=id;
        if(focus)map.post(()->map.focus(id));
        int i=find(id);
        if(i>=0)steps.setSelection(i);
        labels();adapter.notifyDataSetChanged();
    }
    private void labels(){
        count.setText((sector?"18 排 · 559 镜":"固定路线 · "+draft.size()+" 点")+(dirty?" *":""));
        area.setText(sector?"北向至东北  ·  S01–S02  /  R02–R03  ⌄":"自选镜位  ·  切换巡检区域  ⌄");
        add.setText(selected.isEmpty()?(sector?"标记镜位":"添加镜位"):(sector||find(selected)>=0?"编辑 ":"添加 ")+selected);
        explain.setText(conflict?"已保存版本变化，请撤销旧草稿后重新编辑":!host.enabled()?host.warning():
                locked?"路线已锁定":"");
        explain.setVisibility(explain.length()==0?GONE:VISIBLE);
        explain.setTextColor(conflict?AMBER:MUTED);
        boolean ok=host.canEdit()&&!conflict;
        enable(area,ok);enable(add,ok);enable(save,ok&&!draft.isEmpty());enable(discard,dirty&&!host.pending);
    }
    void bind(){
        JSONObject data=host.data;
        boolean active=host.active()||host.hasOpen();
        if(active!=locked)loadPlan(active);
        if(!dirty&&!savedSignature.equals(data.optJSONArray("plan").toString()))reload();
        if(!dirty)baseVersion=data.optLong("version");
        conflict=dirty&&baseVersion!=data.optLong("version")&&host.enabled();
        boolean ok=host.canEdit()&&!conflict;
        labels();
        if(first||ok!=wasEditable){adapter.notifyDataSetChanged();wasEditable=ok;first=false;}
        map.bind(dirty?obj("plan",array(),"cars",data.optJSONArray("cars"),"dashboardFleet",data.optJSONArray("dashboardFleet"),"orders",data.optJSONArray("orders"),"status","READY"):data);
    }
    private void changed(){
        dirty=true;host.storeDraft(array());first=true;bind();
    }
    private void searchDialog(){
        EditText input=new EditText(host);input.setHint("H00000 至 H25593");input.setSingleLine();
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
        LinearLayout box=v.col();v.pad(box,22,4);box.addView(input);
        AlertDialog dialog=new AlertDialog.Builder(host).setTitle("按全站镜号查找").setView(box)
            .setNegativeButton("取消",null).setPositiveButton("定位",null).create();
        dialog.setOnShowListener(ignored->dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(x->{
            String id=input.getText().toString().trim().toUpperCase(Locale.ROOT);
            if(Station.parse(id)<0){input.setError("请输入 H 加五位数字，最大 H25593");return;}
            dialog.dismiss();select(id,true);
        }));
        dialog.show();
    }
    private void change(String id){
        if(!host.canEdit()||conflict){select(id,true);return;}
        String[] types={"NORMAL","BROKEN","DIRTY"};
        int index=find(id);
        if(sector&&index<0){host.toast("该点不在当前扇区内，请选择第 18–35 排的扇区镜位");return;}
        String preset=index<0?"NORMAL":draft.get(index).optString("preset");
        int[] choice={Arrays.asList(types).indexOf(preset)};
        AlertDialog.Builder b=new AlertDialog.Builder(host).setTitle(id+" · 镜面预设")
            .setSingleChoiceItems(new String[]{"正常","破损  ·  02 维修","污渍  ·  10 清洗"},Math.max(0,choice[0]),(d,i)->choice[0]=i)
            .setNegativeButton("取消",null).setPositiveButton(index<0?"加入路线":"应用",(d,w)->{
                if(!host.canEdit()||conflict)return;
                int pos=find(id);
                JSONObject row=obj("mirrorId",id,"preset",types[Math.max(0,choice[0])]);
                if(pos<0)draft.add(row);else draft.set(pos,row);
                changed();select(id,true);
            });
        if(index>=0&&!sector)b.setNeutralButton("移除",(d,w)->remove(id));
        b.show();
    }
    private void remove(String id){
        int i=find(id);if(i<0||!host.canEdit()||conflict)return;
        draft.remove(i);if(selected.equals(id))selected="";changed();
    }
    private void move(String id,int delta){
        int i=find(id);if(!host.canEdit()||conflict||i<0||i+delta<0||i+delta>=draft.size())return;
        Collections.swap(draft,i,i+delta);changed();steps.smoothScrollToPosition(i+delta);
    }
    private final class Rows extends BaseAdapter {
        public int getCount(){return draft.size();}
        public Object getItem(int i){return draft.get(i);}
        public long getItemId(int i){return Station.parse(draft.get(i).optString("mirrorId"));}
        @Override public boolean hasStableIds(){return true;}
        public View getView(int index,View recycled,ViewGroup container){
            JSONObject item=draft.get(index);String id=item.optString("mirrorId"),k=item.optString(locked?"current":"preset");
            LinearLayout row=v.row();v.pad(row,12,6);row.setBackgroundColor(selected.equals(id)?SOFT:WHITE);
            TextView number=v.text(""+(index+1),14,selected.equals(id)?BLUE:MUTED,true);number.setGravity(Gravity.CENTER);
            row.addView(number,v.lp(44,44));
            TextView label=v.text(id,17,selected.equals(id)?BLUE:INK,true);
            v.pad(label,8,0);v.feedback(label,8);
            label.setMinHeight(v.d(44));label.setOnClickListener(z->{select(id,true);change(id);});row.addView(label,v.grow());
            TextView state=v.text((locked?"":"预设 ")+kind(k),14,color(k),false);
            state.setMinHeight(v.d(44));state.setOnClickListener(z->label.performClick());
            row.addView(state);v.gap(row,16);
            boolean editable=host.canEdit()&&!conflict;
            if(sector){
                row.addView(v.text("第 "+SectorRoute.row(index)+" 排",14,MUTED,false));
            }else if(editable){
                ImageView up=v.tool(R.drawable.ic_up,id+" 上移",z->move(id,-1));
                ImageView down=v.tool(R.drawable.ic_down,id+" 下移",z->move(id,1));
                ImageView del=v.tool(R.drawable.ic_remove,id+" 移除",z->remove(id));
                enable(up,index>0);enable(down,index+1<draft.size());del.setColorFilter(MUTED);
                row.addView(up,v.lp(44,44));row.addView(down,v.lp(44,44));row.addView(del,v.lp(44,44));
            }
            return row;
        }
    }
}
