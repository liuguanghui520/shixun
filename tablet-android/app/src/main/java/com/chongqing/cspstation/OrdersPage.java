package com.chongqing.cspstation;

import android.app.AlertDialog;
import android.graphics.drawable.ColorDrawable;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.text.SimpleDateFormat;
import java.util.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;
import static com.chongqing.cspstation.DashboardOrders.*;

/** Master/detail view of the same simulation order book as the desktop workspace. */
final class OrdersPage extends LinearLayout {
    private final MainActivity host;
    private final Views v;
    private final boolean split;
    private final LinearLayout master,detail;
    private final ScrollView side;
    private final TextView connection,empty,filters,vehicleInfo,total;
    private final TextView[] scopes=new TextView[3];
    private final EditText search;
    private final ListView list;
    private final Rows adapter=new Rows();
    private final List<Item> visible=new ArrayList<>();
    private final SimpleDateFormat date=new SimpleDateFormat("MM-dd  HH:mm:ss",Locale.CHINA);
    private DashboardOrders book;
    private int scope,priority;
    private Status status;
    private Fault fault;
    private String vehicle="",external="";
    private Item selected;
    private boolean initialized;

    OrdersPage(MainActivity h){
        super(h);host=h;v=h.v;
        split=h.wide&&getResources().getConfiguration().screenWidthDp>=960;
        setOrientation(HORIZONTAL);setBackgroundColor(BG);
        master=v.col();master.setBackgroundColor(WHITE);v.pad(master,split?28:16,20);
        addView(master,new LayoutParams(0,M,1));
        LinearLayout title=v.row();
        title.addView(v.text("工单中心",28,INK,true),v.grow());
        connection=v.text("",14,MUTED,false);connection.setMinHeight(v.d(44));
        connection.setOnClickListener(x->host.chooseSource());v.feedback(connection,8);
        title.addView(connection);master.addView(title);v.gap(master,12);

        vehicleInfo=v.text("",15,INK,false);vehicleInfo.setVisibility(GONE);
        v.pad(vehicleInfo,12,8);vehicleInfo.setBackground(v.bg(BG,8));master.addView(vehicleInfo);
        LinearLayout scopeBar=v.row();scopeBar.setBackground(v.bg(BG,99));v.pad(scopeBar,4,4);
        for(int i=0;i<scopes.length;i++){
            int n=i;
            TextView b=v.button("",false,x->{scope=n;status=null;refresh(true);});
            v.pad(b,4,4);scopeBar.addView(b,v.grow());scopes[i]=b;
        }
        master.addView(scopeBar);v.gap(master,12);
        LinearLayout tools=v.row();
        search=new EditText(h);search.setSingleLine();search.setTextSize(16);
        search.setHint("搜索镜位或工单号");search.setTextColor(INK);search.setHintTextColor(MUTED);
        search.setBackground(v.outline(WHITE,99,BORDER));v.pad(search,16,6);
        search.setCompoundDrawablesRelativeWithIntrinsicBounds(R.drawable.ic_search,0,0,0);
        search.getCompoundDrawablesRelative()[0].setTint(MUTED);
        search.setCompoundDrawablePadding(v.d(8));search.setMinHeight(v.d(46));
        search.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
        search.setOnEditorActionListener((t,id,e)->{hideKeyboard();return true;});
        search.addTextChangedListener(new TextWatcher(){
            public void onTextChanged(CharSequence s,int start,int before,int count){}
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void afterTextChanged(Editable e){refresh(true);}
        });
        tools.addView(search,v.grow());v.gap(tools,12);
        filters=v.utility("筛选",x->chooseFilter());tools.addView(filters);
        v.gap(tools,8);tools.addView(v.utility("重置",x->reset()));master.addView(tools);
        total=v.text("",14,MUTED,false);v.pad(total,4,12);master.addView(total);
        v.rule(master);
        list=new ListView(h);
        list.setDivider(new ColorDrawable(BORDER));list.setDividerHeight(1);
        list.setAdapter(adapter);
        list.setOnItemClickListener((p,x,i,id)->{hideKeyboard();select(visible.get(i));});
        empty=v.text("",17,MUTED,false);empty.setGravity(Gravity.CENTER);
        master.addView(empty,v.fill());master.addView(list,v.fill());list.setEmptyView(empty);
        detail=v.col();v.pad(detail,24,24);
        side=v.scroll(detail);
        addView(side,split?v.lp(getResources().getConfiguration().screenWidthDp>=1150?404:340,M):v.lp(M,M));
        if(!split)side.setVisibility(GONE);
    }

    private void hideKeyboard(){
        host.getSystemService(android.view.inputmethod.InputMethodManager.class)
                .hideSoftInputFromWindow(search.getWindowToken(),0);
        search.clearFocus();
    }
    void bind(){
        DashboardMap screen=host.screen;
        connection.setText("大屏仿真  ·  "+screen.orderStatus());
        connection.setTextColor(screen.ordersFresh()?MUTED:AMBER);
        if(!external.isEmpty()){
            JSONObject car=Views.car(host.data,external);
            String location=host.data.has("dashboardFleet")?String.format(Locale.CHINA,
                    "\n地图坐标  %.1f m，%.1f m  ·  %s",car.optDouble("x"),car.optDouble("y"),screen.status()):"";
            vehicleInfo.setText(name(external)+"    "+host.drive.label(external)+location);
        }
        if(!initialized||book!=screen.orders){
            initialized=true;book=screen.orders;refresh(false);
        }
        if(book==null)empty.setText(screen.orderStatus());
    }
    void openVehicle(String id){
        external=vehicle=id;
        vehicleInfo.setVisibility(VISIBLE);
        bind();refresh(true);
    }
    boolean back(){
        if(!split&&side.getVisibility()==VISIBLE){
            side.setVisibility(GONE);master.setVisibility(VISIBLE);return true;
        }
        if(!external.isEmpty()){reset();return true;}
        return false;
    }
    private void reset(){
        external=vehicle="";scope=priority=0;fault=null;status=null;
        vehicleInfo.setVisibility(GONE);search.setText("");refresh(true);
    }
    private void chooseFilter(){
        String[] labels={"状态    "+(status==null?"全部":status.label),
                "故障    "+(fault==null?"全部":fault.label),
                "优先级    "+(priority==0?"全部":"P"+priority),
                "车辆    "+(vehicle.isEmpty()?"全部":vehicle)};
        new AlertDialog.Builder(host).setTitle("筛选工单").setItems(labels,(d,n)->pick(n))
                .setNegativeButton("关闭",null).setNeutralButton("重置",(d,w)->reset()).show();
    }
    private void pick(int n){
        List<String> options=new ArrayList<>();options.add("全部");
        if(n==0)for(Status s:Status.values())options.add(s.label);
        if(n==1)for(Fault f:Fault.values())options.add(f.label);
        if(n==2)for(int i=1;i<=4;i++)options.add("P"+i);
        if(n==3)for(int i=1;i<=64;i++)options.add(FieldMap.fleetId(i));
        new AlertDialog.Builder(host).setTitle(new String[]{"状态","故障","优先级","车辆"}[n])
            .setItems(options.toArray(new String[0]),(d,i)->{
                if(n==0){status=i==0?null:Status.values()[i-1];scope=0;}
                if(n==1)fault=i==0?null:Fault.values()[i-1];
                if(n==2)priority=i;
                if(n==3){external="";vehicleInfo.setVisibility(GONE);vehicle=i==0?"":options.get(i);}
                refresh(true);
            }).setNegativeButton("取消",null).show();
    }
    private void refresh(boolean resetScroll){
        int all=book==null?0:book.rows.size(),open=book==null?0:book.open;
        String[] names={"全部","未结","历史"};
        int[] counts={all,open,all-open};
        for(int i=0;i<3;i++){
            TextView b=scopes[i];boolean on=scope==i;
            b.setText(names[i]+"  "+(book==null?"—":counts[i]));
            b.setSelected(on);b.setTextColor(on?WHITE:INK);b.setBackground(v.bg(on?BLUE:0,99));
        }
        List<String> active=new ArrayList<>();
        if(status!=null)active.add(status.label);
        if(fault!=null)active.add(fault.label);
        if(priority!=0)active.add("P"+priority);
        if(!vehicle.isEmpty())active.add(vehicle);
        filters.setText(active.isEmpty()?"筛选  ⌄":"筛选 ("+active.size()+")  ⌄");
        String q=search.getText().toString().trim().toUpperCase(Locale.ROOT);
        visible.clear();Item keep=null;
        if(book!=null)for(Item item:book.rows){
            if(scope==1&&!item.status.open()||scope==2&&item.status.open()
                    ||status!=null&&status!=item.status||fault!=null&&fault!=item.fault
                    ||priority!=0&&priority!=item.priority||!vehicle.isEmpty()&&!vehicle.equals(item.vehicle)
                    ||!item.mirror.contains(q)&&!("#"+item.id).contains(q))continue;
            visible.add(item);
            if(selected!=null&&item.id==selected.id&&item.created==selected.created)keep=item;
        }
        total.setText((book==null?"等待同步":"共 "+visible.size()+" 张")+
                (active.isEmpty()?"":"  ·  "+TextUtils.join("  /  ",active)));
        empty.setText(all==0?"大屏暂无工单":"没有符合条件的工单\n可重置筛选或切换至全部");
        if(keep==null&&!split&&side.getVisibility()==VISIBLE)back();
        select(keep!=null?keep:split&&!visible.isEmpty()?visible.get(0):null);
        if(resetScroll)list.setSelection(0);
    }
    private void select(Item item){
        boolean changed=selected==null||item==null||selected.id!=item.id||selected.created!=item.created;
        selected=item;adapter.notifyDataSetChanged();
        detail.removeAllViews();
        if(changed)side.scrollTo(0,0);
        if(item==null){
            detail.setGravity(Gravity.CENTER);
            detail.addView(v.icon(R.drawable.ic_orders,MUTED,4),v.lp(44,44));v.gap(detail,12);
            detail.addView(v.text("选择工单查看详情",17,MUTED,false));return;
        }
        detail.setGravity(Gravity.START);
        if(!split){
            master.setVisibility(GONE);side.setVisibility(VISIBLE);
            detail.addView(v.utility("返回列表",x->back()));v.gap(detail,12);
        }
        LinearLayout head=v.row();
        head.addView(v.text("工单  #"+item.id,17,MUTED,true),v.grow());
        head.addView(v.text(item.status.label,15,stateColor(item),true));
        detail.addView(head);v.gap(detail,12);
        detail.addView(v.text(item.issue,26,INK,true));v.gap(detail,16);
        LinearLayout card=v.card();
        field(card,"镜位",item.mirror);
        field(card,"优先级",(item.pinned?"置顶  ·  ":"")+"P"+item.priority);
        field(card,"执行车辆",item.vehicle.isEmpty()?"未分配":item.vehicle);
        v.rule(card);
        field(card,"创建时间",date.format(new Date(item.created)));
        field(card,"最后更新",date.format(new Date(item.updated)));
        detail.addView(card);v.gap(detail,16);
        FieldMap preview=new FieldMap(host);preview.previewMirror(item.mirror);
        detail.addView(preview,v.lp(M,164));v.gap(detail,16);
        detail.addView(v.button("在地图上定位  "+item.mirror,true,x->host.locateOrder(item.mirror)),v.lp(M,W));

    }
    private void field(LinearLayout parent,String label,String value){
        LinearLayout row=v.row();row.setMinimumHeight(v.d(38));
        row.addView(v.text(label,14,MUTED,false),v.grow());
        row.addView(v.text(value,16,INK,true));parent.addView(row);
    }
    private int stateColor(Item item){
        return item.status==Status.help?RED:item.status.open()?INK:MUTED;
    }
    private final class Rows extends BaseAdapter {
        public int getCount(){return visible.size();}
        public Item getItem(int i){return visible.get(i);}
        public long getItemId(int i){return visible.get(i).id;}
        public boolean hasStableIds(){return true;}
        public View getView(int i,View recycled,ViewGroup parent){
            Row row=recycled instanceof Row?(Row)recycled:new Row();
            row.show(getItem(i));return row;
        }
    }
    private final class Row extends LinearLayout {
        final TextView mirror,number,issue,priority,state,car;
        final View bar;
        Row(){
            super(host);setGravity(Gravity.CENTER_VERTICAL);
            bar=new View(host);addView(bar,v.lp(4,48));v.gap(this,12);
            LinearLayout a=v.col(),b=v.col(),c=v.col();
            mirror=v.text("",17,INK,true);number=v.text("",14,MUTED,false);
            issue=v.text("",17,INK,true);priority=v.text("",14,MUTED,false);
            state=v.text("",15,INK,true);car=v.text("",14,MUTED,false);
            c.setGravity(Gravity.END);a.addView(mirror);a.addView(number);b.addView(issue);b.addView(priority);
            c.addView(state);c.addView(car);
            v.pad(this,0,14);addView(a,v.lp(getResources().getConfiguration().screenWidthDp<600?96:144,W));
            addView(b,v.grow());addView(c);v.gap(this,16);
        }
        void show(Item item){
            boolean on=split&&item==selected;
            setBackgroundColor(on?SOFT:0);bar.setBackgroundColor(on?BLUE:0);
            mirror.setText(item.mirror);mirror.setTextColor(on?BLUE:INK);
            number.setText("#"+item.id);issue.setText(item.issue);
            priority.setText((item.pinned?"置顶  ·  ":"")+"P"+item.priority+"  ·  "+clock(item.created));
            state.setText(item.status.label);state.setTextColor(stateColor(item));
            car.setText(item.vehicle.isEmpty()?"未分配":item.vehicle);
        }
    }
}
