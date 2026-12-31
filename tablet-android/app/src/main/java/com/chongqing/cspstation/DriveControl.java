package com.chongqing.cspstation;

import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;
import org.json.*;
import static com.chongqing.cspstation.IoTCloud.obj;

/** Process-wide guard. Only a fresh foreground confirmation can create a session. */
final class DriveControl {
    static final int TEST_MS=3000;
    // Each V07 command also triggers two MQTT publications in main.c.
    // Give the board time to finish one cycle. Allow one overlap only for
    // slow responses, with 350 ms left before the 1 s watchdog.
    static boolean renewalDue(boolean repair,long gap,int pending){
        if(pending>=2)return false;
        return gap>=(repair?240:pending==0?510:650);
    }
    // Match the cloud parsers in repair_cloud.c and patrol.c, not the motor driver limits.
    static int maxPwm(String id){return "V07".equals(id)?60:"V02".equals(id)?40:0;}
    static final String[] IDS={"V07","V02","V10"};
    interface Transport {
        Sample sample(String car) throws Exception;
        String device(String car) throws Exception;
        boolean send(String car,String cmd,JSONObject args,BooleanSupplier valid) throws Exception;
    }
    static final class Sample {
        final long at,earliest,latest,cloudDate;
        final boolean safe,idle,enabled,armed;
        final int speed;
        final String text;
        Sample(long at,long date,long requested,boolean safe,boolean idle,boolean enabled,boolean armed,int speed,String text){
            // HTTP Date has whole-second precision. Charge the full round trip and
            // rounding uncertainty to the report age, even across tablet clock changes.
            cloudDate=date;
            earliest=requested-(date+999-at);
            latest=now()-Math.max(0,date-at);
            this.at=at;this.safe=safe;this.idle=idle;this.enabled=enabled;this.armed=armed;
            this.speed=speed;this.text=text;
        }
        boolean fresh(){long age=now()-earliest;return age>=0&&age<=5000;}
    }
    private static boolean match(JSONObject p,Object... pairs){
        for(int i=0;i<pairs.length;i+=2)if(!pairs[i+1].equals(p.opt((String)pairs[i])))return false;
        return true;
    }
    private static JSONObject report(JSONArray rows,String id) throws JSONException {
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            if(id.equals(r.optString("service_id")))return r.getJSONObject("reported");
        }
        throw new JSONException("missing report");
    }
    private static long stamp(JSONObject r,long date) throws JSONException,IoTCloud.Failure {
        String t=r.getString("event_time");
        if(t.matches("[0-9]{8}T[0-9]{6}Z"))
            t=t.substring(0,4)+"-"+t.substring(4,6)+"-"+t.substring(6,11)+":"+t.substring(11,13)+":"+t.substring(13);
        long at=Instant.parse(t).toEpochMilli();
        if(date<=0)throw new IoTCloud.Failure("云端响应缺少时间");
        if(at<=0||at>date+999)throw new IoTCloud.Failure("上报时间异常，正在重新校时");
        return at;
    }
    static Sample parse(String car,JSONArray rows,long date,long requested) throws Exception {
        JSONObject r=report(rows,car.equals("V07")?"PatrolVehicle":car.equals("V02")?"RepairCar":"CleanVehicle");
        long at=stamp(r,date);
        JSONObject p=r.getJSONObject("properties");
        if(car.equals("V07")){
            int duty=p.getInt("pwmPct");
            boolean ok=duty>=0&&duty<=maxPwm(car)&&match(p,"patrolActive",0,"hatchOpen",0,"alarmOn",0,
                    "seeking",0,"emergency",0,"controlMode","MANUAL","patrolState","IDLE",
                    "pwmPct",duty,"moving",duty==0?0:1);
            return new Sample(at,date,requested,ok,match(p,"moving",0,"pwmPct",0),false,false,duty,"PWM "+duty+"%");
        }
        if(car.equals("V02")){
            int duty=p.getInt("leftPwm");
            boolean en=match(p,"enabled",1), arm=match(p,"driveEnabled",1);
            boolean ok=duty>=0&&duty<=maxPwm(car)&&match(p,"taskId",0,"hasTask",0,"emergency",0,"repairState",0,
                    "canOnline",0,"fanSpeed",0,"coolingMode",0,"canOverflow",0,"leftPwm",duty,"rightPwm",duty,
                    "enabled",en?1:0,"driveEnabled",arm?1:0,"moving",duty==0?0:1);
            return new Sample(at,date,requested,ok,match(p,"enabled",0,"driveEnabled",0,"moving",0,"leftPwm",0,"rightPwm",0),
                    en,arm,duty,"PWM "+duty+"/"+p.getInt("rightPwm")+"%");
        }
        JSONObject cabin=report(rows,"SmartCockpit"), c=cabin.getJSONObject("properties");
        at=Math.min(at,stamp(cabin,date));
        String speed=c.getString("carSpd");
        boolean ok=match(p,"workMode","IDLE","pumpSt","OFF","brushSt","OFF","brushRpm",0,
                "armState","STOWED","interlockCode",0)&&match(c,"doorSt","OFF")
                &&speed.matches("0|12|24")&&c.getString("egnSt").matches("OFF|ON");
        return new Sample(at,date,requested,ok,speed.equals("0")&&match(c,"egnSt","OFF"),match(c,"egnSt","ON"),
                false,Integer.parseInt(speed),"档位 "+speed+" km/h");
    }

    private final Transport cloud;
    private final java.util.function.Consumer<String> trace;
    private void record(String event){trace.accept(System.currentTimeMillis()+" "+event);}
    private final ScheduledExecutorService guard=Executors.newSingleThreadScheduledExecutor();
    private final ExecutorService move=Executors.newFixedThreadPool(2), brake=Executors.newSingleThreadExecutor();
    private final Map<String,Sample> samples=new HashMap<>();
    private final Map<String,String> faults=new HashMap<>();
    private final List<Future<String>> pending=new ArrayList<>();
    private Future<Long> stopping;
    private long started,heartbeat,lastIssue,after,retry,runAt;
    private int step,target;
    enum Profile { LOW, VARIABLE, TEST, CONTINUOUS }
    private Profile profile;
    private String selected="";
    private int fixedPwm;
    private volatile boolean monitoring;
    private String car="",reason="",message="";
    private enum Stage {IDLE, ARM, RUN, STOP}
    private Stage stage=Stage.IDLE;
    static long now(){return android.os.SystemClock.elapsedRealtime();}

    DriveControl(Transport transport){this(transport,line->{});}
    DriveControl(Transport transport,java.util.function.Consumer<String> logger){cloud=transport;trace=logger;}
    void monitor(){
        guard.scheduleWithFixedDelay(()->{
            synchronized(this){
                try{tick();}catch(Exception e){stop("控制异常");}
            }
        },0,20,TimeUnit.MILLISECONDS);
        for(String id:IDS){
            Thread reader=new Thread(()->poll(id),"shadow-"+id);
            reader.setDaemon(true);reader.start();
        }
    }
    void visible(boolean value){monitoring=value;}
    // Start fast reads in the confirmation dialog, before sending EnableCar.
    synchronized void select(String id){
        if(!selected.equals(id)){selected=id;notifyAll();}
    }
    private synchronized boolean focused(String id){
        return id.equals(car)||id.equals(selected);
    }
    private synchronized int pollDelay(String id,Sample s){
        if(!focused(id))return s.fresh()?1800:3000;
        // V02 reports about every two seconds. Avoid repeatedly fetching the
        // same shadow alongside renewals. Keep fast reads for arm and brake.
        return stage==Stage.RUN&&id.equals("V02")&&s.speed>0?750:350;
    }
    private void poll(String id){
        long nextLookup=0;
        String status="";
        int delay=1000;
        while(!Thread.currentThread().isInterrupted()){
            boolean focused=focused(id);
            int wait=400;
            if(monitoring||focused){
                try{
                    Sample s=cloud.sample(id);
                    if(!s.fresh()&&!id.equals(activeCar())&&now()>=nextLookup){
                        nextLookup=now()+15000;
                        status=cloud.device(id);
                    }
                    if(s.fresh()){status="";nextLookup=0;}
                    update(id,s,status);
                    delay=1000;
                    wait=pollDelay(id,s);
                }catch(Exception e){
                    synchronized(this){
                        samples.remove(id);
                        faults.put(id,e instanceof IoTCloud.Failure?e.getMessage():
                                e instanceof JSONException?"云端属性不全":e instanceof java.net.UnknownHostException?
                                "无法解析云端地址":"网络异常，重连中");
                        record(id+" shadow "+e.getClass().getSimpleName()+" "+faults.get(id));
                    }
                    wait=delay;delay=Math.min(15000,delay*2);
                }
            }
            synchronized(this){
                long until=now()+wait;
                while(focused==focused(id)){
                    long left=until-now();
                    if(left<=0)break;
                    try{wait(left);}catch(InterruptedException e){return;}
                }
            }
        }
    }
    synchronized void update(String id,Sample s,String status){
        Sample old=samples.get(id);
        if(old!=null&&old.fresh()&&s.at<old.at)return;
        if(old==null||(faults.containsKey(id)&&s.fresh())||
                (id.equals(car)&&(s.at!=old.at||s.speed!=old.speed||s.safe!=old.safe)))
            record(id+" report="+s.at+" output="+s.speed+" safe="+s.safe+" armed="+s.armed
                    +" date="+s.cloudDate+" maxAgeMs="+(now()-s.earliest));
        samples.put(id,s);
        if(s.fresh())faults.remove(id);
        else faults.put(id,"OFFLINE".equals(status)?"设备离线":"上报过期");
    }
    synchronized String label(String id){
        Sample s=samples.get(id);
        if(s==null)return faults.getOrDefault(id,"正在读取华为云");
        if(!s.fresh())return faults.getOrDefault(id,"上报过期");
        if(s.safe&&s.idle&&stage==Stage.IDLE&&!ready(id))return "等待更新 · "+s.text;
        return (s.safe?(s.idle?"可用":"已启用"):"联锁限制")+" · "+s.text;
    }
    synchronized long reported(String id){Sample s=samples.get(id);return s==null?0:s.at;}
    synchronized boolean fresh(String id){Sample s=samples.get(id);return s!=null&&s.fresh();}
    synchronized boolean ready(String id){
        Sample s=samples.get(id);
        // Reserve time for another poll before the unchanged 5 s expiry.
        return stage==Stage.IDLE&&s!=null&&s.safe&&s.idle&&s.fresh()&&now()-s.earliest<=3500;
    }
    synchronized String activeCar(){return car;}
    synchronized boolean driving(){return stage==Stage.ARM||stage==Stage.RUN;}
    synchronized String movingCar(){
        Sample s=samples.get(car);
        return stage==Stage.RUN&&s!=null&&s.safe&&s.fresh()&&s.earliest>=runAt&&s.speed>0?car:"";
    }
    synchronized String status(){return message;}
    synchronized void clear(){if(stage==Stage.IDLE)message="";}
    synchronized void pulse(){if(driving()&&now()-heartbeat<550)heartbeat=now();}
    synchronized boolean begin(String id,Profile mode){
        if(mode==null||!ready(id)||!monitoring)return false;
        boolean pwm=mode==Profile.CONTINUOUS||mode==Profile.TEST;
        if(pwm?maxPwm(id)==0:!"V10".equals(id))return false;
        car=id;stage=Stage.ARM;profile=mode;
        fixedPwm=maxPwm(id);
        notifyAll();
        step=target=0;after=lastIssue=0;started=heartbeat=now();
        record(id+" start profile="+profile+" fixedPwm="+fixedPwm+" maxAgeMs="+(started-samples.get(id).earliest));
        message=id+" 正在申请驱动授权";
        return true;
    }
    private String invalidReason(long t,Sample s){
        if(t-started>=60000)return "已到 60 秒";
        if(t-heartbeat>=550)return "前台心跳中断";
        if(s==null)return faults.getOrDefault(car,"未收到车辆上报");
        if(!s.fresh())return faults.getOrDefault(car,"上报过期");
        if(!s.safe)return "车辆联锁状态不符";
        if(profile==Profile.TEST&&stage==Stage.RUN&&t-runAt>=TEST_MS)return "起转测试结束";
        if(fixedPwm>0&&s.speed!=0){
            if(stage==Stage.ARM)return "授权期间已有驱动输出";
            if(s.speed!=fixedPwm)return "PWM 与所选档位不符";
        }
        return null;
    }
    private synchronized boolean valid(){
        return driving()&&invalidReason(now(),samples.get(car))==null;
    }
    private void issue(String name,JSONObject args){
        String id=car;
        long previous=lastIssue;
        lastIssue=now();
        final long issued=lastIssue;
        if(stage==Stage.RUN&&!id.equals("V10"))
            record(id+" issue "+name+" gapMs="+(previous==0?0:issued-previous)+" pending="+pending.size());
        pending.add(move.submit(()->{
            try{
                if(!valid())return "已撤销";
                boolean success=cloud.send(id,name,args,this::valid);
                record(id+" "+name+" "+args+" accepted="+success+" latency="+(now()-issued));
                return success?"":name+" 车端拒绝";
            }catch(Exception e){record(id+" "+name+" "+e.getClass().getSimpleName()+" latency="+(now()-issued));return name+" "+(e instanceof IoTCloud.Failure?e.getMessage():"通信超时");}
        }));
    }
    private boolean halt(String id){
        String[] cmds=id.equals("V02")?new String[]{"StopDrive","StopCar"}:
                id.equals("V07")?new String[]{"MoveCtrl","EngineCtrl"}:new String[]{"enGin"};
        boolean ok=false;
        for(String cmd:cmds){
            try{
                JSONObject args=cmd.equals("MoveCtrl")?obj("direction","STOP"):cmd.equals("EngineCtrl")?
                        obj("action","OFF"):cmd.equals("enGin")?obj("engin","OFF"):obj();
                ok=cloud.send(id,cmd,args,()->true);
            }catch(Exception e){ok=false;}
        }
        return ok;
    }
    private void shutdown(){
        String id=car;
        List<Future<String>> late=new ArrayList<>(pending);
        pending.clear();
        stopping=brake.submit(()->{
            boolean ok=halt(id);
            for(Future<String> f:late)try{f.get();}catch(Exception ignored){}
            if(!late.isEmpty()||!ok)ok=halt(id);
            return ok?now():0L;
        });
    }
    synchronized void stop(String why){
        if(!driving())return;
        record(car+" stop "+why);
        stage=Stage.STOP;reason=why;
        message=car+" "+why+" · 停车待确认，必要时立即断电";
        after=retry=0;
        shutdown();
    }
    synchronized void tick() throws Exception {
        if(stage==Stage.IDLE)return;
        Sample s=samples.get(car);
        long t=now();
        if(stage==Stage.STOP){
            if(stopping!=null){
                if(!stopping.isDone())return;
                after=stopping.get();stopping=null;retry=t+(after>0?6000:2000);
            }
            if(after>0&&s!=null&&s.fresh()&&s.earliest>after&&s.idle){
                message=car+" "+reason+" · 云端已确认停用归零，请核对车轮";
                record(car+" confirmed zero");
                car="";stage=Stage.IDLE;
            }else if(t>=retry)shutdown();
            return;
        }
        String problem=invalidReason(t,s);
        if(problem!=null){stop(problem);return;}
        boolean repair=car.equals("V02"),clean=car.equals("V10");
        for(Iterator<Future<String>> it=pending.iterator();it.hasNext();){
            Future<String> f=it.next();
            if(!f.isDone())continue;
            it.remove();
            String error=f.get();
            if(!error.isEmpty()){stop(error);return;}
            if(stage==Stage.ARM){step++;after=now();}
            else if(clean)after=now();
        }
        if(stage==Stage.ARM){
            if(t-started>14000){stop("授权超时");return;}
            if(!pending.isEmpty())return;
            if(step==0){
                if(!s.idle){stop("车辆状态变化");return;}
                if(repair)issue("EnableCar",obj());
                else if(clean)issue("enGin",obj("engin","ON"));
                else issue("EngineCtrl",obj("action","ON"));
                return;
            }
            if(repair||clean){
                if(s.earliest<=after)return;
                if(!s.enabled||s.speed!=0||(repair&&s.armed!=(step==2))){stop("授权上报不符");return;}
                if(repair&&step==1){issue("ArmDrive",obj("taskId",0));return;}
            }
            stage=Stage.RUN;runAt=t;lastIssue=0;
        }
        boolean high=profile==Profile.VARIABLE&&((t-runAt)/8000)%2==1;
        long left=60000-(t-started);
        if(profile==Profile.TEST)left=Math.min(left,TEST_MS-(t-runAt));
        message=car+" · "+s.text
                +" · 剩余 "+((left+999)/1000)+" 秒";
        if(clean){
            if(!s.enabled){stop("引擎关闭");return;}
            if(!pending.isEmpty()||s.earliest<=after)return;
            if(s.speed!=target){stop("档位反馈不符");return;}
            int goal=high?24:12;
            if(target!=goal&&(target==0||t-lastIssue>=7000)){
                target=goal;issue("CarSpeed",obj("speed",goal>s.speed?"ADD":"DEC"));
            }
            return;
        }
        if(repair&&(!s.enabled||!s.armed)){stop("车端撤销授权");return;}
        // A zero output may require braking. Use the later bound here, unlike positive confirmations.
        if(s.latest>runAt+1500&&s.speed==0){stop("运动上报归零");return;}
        int lease=repair?500:1000;
        if(lastIssue!=0&&t-lastIssue>=lease){
            record(car+" renewal gapMs="+(t-lastIssue)+" leaseMs="+lease+" pending="+pending.size());
            stop("续令超时");return;
        }
        // Keep two in-flight requests at most. Never replay a missed renewal.
        if(lastIssue==0||renewalDue(repair,t-lastIssue,pending.size())){
            if(repair)issue("Drive",obj("taskId",0,"left",fixedPwm,"right",fixedPwm));
            else issue("MoveCtrl",obj("direction","FORWARD","pwmPct",fixedPwm,"leaseMs",lease));
        }
    }
    void closeForTest(){guard.shutdownNow();move.shutdownNow();brake.shutdownNow();}
}
