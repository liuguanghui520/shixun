package com.chongqing.cspstation;

import java.util.*;
import com.chongqing.cspstation.DriveControl.Profile;
import java.util.function.BooleanSupplier;
import org.json.*;
import static com.chongqing.cspstation.IoTCloud.obj;

/** Offline only. No real transport, IAM session, tablet, or motor. */
public final class DriveCheck {
    static class Fake implements DriveControl.Transport {
        final List<String> calls=Collections.synchronizedList(new ArrayList<>());
        boolean refuse,limited;
        public DriveControl.Sample sample(String car){throw new AssertionError();}
        public String device(String car){throw new AssertionError();}
        public boolean send(String car,String command,JSONObject args,BooleanSupplier valid) throws IoTCloud.Failure {
            if(!valid.getAsBoolean())return false;
            if(command.equals("Drive")){
                assert args.optInt("left")==args.optInt("right");
                assert args.optInt("left")>0&&args.optInt("left")<=40;
            }
            if(command.equals("MoveCtrl")&&!"STOP".equals(args.optString("direction"))){
                assert args.optInt("pwmPct")>0&&args.optInt("pwmPct")<=60;
                assert args.optInt("leaseMs")==1000;
            }
            calls.add(command+" "+args.optInt("pwmPct",args.optInt("left",0)));
            if(limited&&command.equals("Drive"))throw new IoTCloud.Failure("云端限流 (429)");
            return !(refuse&&command.equals("MoveCtrl"));
        }
    }
    static DriveControl.Sample sample(int pwm,long age) throws Exception {
        long date=System.currentTimeMillis()/1000*1000;
        return report(pwm,date,date,DriveControl.now()-age);
    }
    static DriveControl.Sample report(int pwm,long at,long date,long requested) throws Exception {
        JSONObject attrs=obj("patrolActive",0,"hatchOpen",0,"alarmOn",0,"seeking",0,"emergency",0,
                "controlMode","MANUAL","patrolState","IDLE","moving",pwm==0?0:1,"pwmPct",pwm);
        String t=java.time.Instant.ofEpochMilli(at).toString();
        return DriveControl.parse("V07",new JSONArray().put(obj("service_id","PatrolVehicle",
                "reported",obj("event_time",t,"properties",attrs))),date,requested);
    }
    static void check(boolean test,boolean refuse) throws Exception {
        Fake fake=new Fake();
        fake.refuse=refuse;
        DriveControl d=new DriveControl(fake);
        try{
            d.visible(true);
            d.update("V07",sample(0,6500),"OFFLINE");
            assert !d.ready("V07");
            assert !d.begin("V07",Profile.CONTINUOUS);
            d.update("V07",sample(0,3000),"ONLINE");
            assert d.fresh("V07")&&!d.ready("V07");
            d.update("V07",sample(0,0),"ONLINE");
            assert d.ready("V07");
            assert !d.begin("V07",null);
            assert d.begin("V07",test?Profile.TEST:Profile.CONTINUOUS);
            assert !d.begin("V07",Profile.CONTINUOUS);
            for(int n=0;n<100&&fake.calls.size()<2;n++){d.tick();Thread.sleep(3);}
            assert fake.calls.get(0).equals("EngineCtrl 0");
            assert fake.calls.get(1).equals("MoveCtrl 60");
            if(refuse){
                for(int i=0;i<50&&d.driving();i++){d.tick();Thread.sleep(4);}
                assert d.status().contains("车端拒绝");
            }else{
                Thread.sleep(570);d.pulse();d.tick();
                assert d.status().contains("心跳中断");
            }
            assert !d.driving();
            d.update("V07",sample(0,0),"ONLINE");d.tick();
            assert !d.ready("V07");
            for(int i=0;i<50&&!d.ready("V07");i++){
                Thread.sleep(4);android.os.SystemClock.advance(100);
                d.update("V07",sample(0,0),"ONLINE");d.tick();
            }
            assert d.ready("V07");
            // A heartbeat loss leaves a pending write. Brake again after it settles.
            assert fake.calls.size()==(refuse?4:6);
            for(int i=2;i<fake.calls.size();i+=2){
                assert fake.calls.get(i).equals("MoveCtrl 0");
                assert fake.calls.get(i+1).equals("EngineCtrl 0");
            }
        }finally{d.closeForTest();}
    }
    static JSONObject row(String service,String stamp,JSONObject attrs) throws Exception {
        return obj("service_id",service,"reported",obj("event_time",stamp,"properties",attrs));
    }
    static void vehicles() throws Exception {
        long date=java.time.Instant.parse("2026-12-31T10:45:47Z").toEpochMilli();
        long now=DriveControl.now();
        JSONObject clean=obj("workMode","IDLE","pumpSt","OFF","brushSt","OFF","brushRpm",0,
                "armState","STOWED","interlockCode",0);
        JSONObject cockpit=obj("carSpd","12","doorSt","OFF","egnSt","ON");
        JSONArray v10=new JSONArray().put(row("CleanVehicle","20261231T104547Z",clean))
                .put(row("SmartCockpit","20261231T104547Z",cockpit));
        DriveControl.Sample s=DriveControl.parse("V10",v10,date,now);
        assert s.safe&&s.enabled&&s.fresh()&&s.speed==12;
        clean.put("interlockCode",1);
        assert !DriveControl.parse("V10",v10,date,now).safe;
        v10.put(1,row("SmartCockpit","20261231T104541Z",cockpit));
        assert !DriveControl.parse("V10",v10,date,now).fresh();
        JSONObject repair=obj("enabled",1,"driveEnabled",1,"taskId",0,"hasTask",0,"emergency",0,
                "repairState",0,"canOnline",0,"fanSpeed",0,"coolingMode",0,"canOverflow",0,
                "leftPwm",0,"rightPwm",0,"moving",0);
        JSONArray v02=new JSONArray().put(row("RepairCar","20261231T104547Z",repair));
        s=DriveControl.parse("V02",v02,date,now);
        assert s.safe&&s.enabled&&s.armed&&s.fresh();
        repair.put("emergency",1);
        assert !DriveControl.parse("V02",v02,date,now).safe;
    }
    static void alignment() throws Exception {
        long now=DriveControl.now();
        long date=1798713924000L;
        DriveControl.Sample s=report(0,date,date,now-100);
        assert s.fresh()&&s.earliest==now-1099;
        assert report(0,date+86400000,date+86400000,now).fresh();
        assert !report(0,date-5000,date,now).fresh();
        assert !report(0,date,date,now-6320).fresh();
        for(long bad:new long[]{0,date-1000}){
            try{report(0,date,bad,now);throw new AssertionError();}
            catch(IoTCloud.Failure expected){}
        }
        Fake fake=new Fake();
        DriveControl d=new DriveControl(fake);
        try{
            d.visible(true);
            d.update("V07",s,"");
            assert d.begin("V07",Profile.CONTINUOUS);
            d.update("V07",report(61,date,date,now),"");
            d.tick();
            assert !d.driving()&&d.status().contains("联锁");
            d.update("V07",report(0,date,date,now),"");
            d.tick();
            assert !d.driving()&&!d.ready("V07");
            assert !fake.calls.contains("MoveCtrl 60");
        }finally{d.closeForTest();}
    }
    static DriveControl.Sample repair(boolean enabled,boolean armed,int duty) throws Exception {
        long date=System.currentTimeMillis()/1000*1000;
        JSONObject p=obj("enabled",enabled?1:0,"driveEnabled",armed?1:0,"taskId",0,"hasTask",0,"emergency",0,
                "repairState",0,"canOnline",0,"fanSpeed",0,"coolingMode",0,"canOverflow",0,
                "leftPwm",duty,"rightPwm",duty,"moving",duty>0?1:0);
        return DriveControl.parse("V02",new JSONArray().put(row("RepairCar",java.time.Instant.ofEpochMilli(date).toString(),p)),
                date,DriveControl.now());
    }
    static void bench(String id,Profile mode,String fault) throws Exception {
        Fake fake=new Fake();
        DriveControl d=new DriveControl(fake);
        boolean repair=id.equals("V02");
        fake.limited=fault.equals("429");
        try{
            d.visible(true);
            d.update(id,repair?repair(false,false,0):sample(0,0),"");
            int fixed=repair?40:60;
            assert !d.begin(id,Profile.LOW)&&!d.begin(id,Profile.VARIABLE);
            assert d.begin(id,mode);
            for(int i=0;i<110&&fake.calls.size()<(repair?3:2);i++){
                d.pulse();d.tick();Thread.sleep(3);
                android.os.SystemClock.advance(40);
                if(repair)d.update(id,repair(true,fake.calls.contains("ArmDrive 0"),0),"");
            }
            assert fake.calls.contains((repair?"Drive ":"MoveCtrl ")+fixed):fake.calls;
            d.update(id,repair?repair(true,true,fixed):sample(fixed,0),"");
            if(fake.limited){
                for(int i=0;i<50&&d.driving();i++){Thread.sleep(3);d.tick();}
                assert d.status().contains("429"):d.status();
            }else if(fault.equals("gap")){
                d.pulse();
                android.os.SystemClock.advance(500);
                if(!repair){
                    d.pulse();
                    android.os.SystemClock.advance(500);
                }
                d.tick();
                assert d.status().contains("续令超时"):d.status();
            }else{
                d.tick();
                assert d.driving();
                for(int i=0;i<32&&d.driving();i++){
                    android.os.SystemClock.advance(100);
                    d.pulse();d.tick();Thread.sleep(3);
                }
                if(mode==Profile.CONTINUOUS){
                    assert d.driving();
                    d.update(id,repair?repair(true,true,22):sample(22,0),"");
                    d.tick();
                    assert d.status().contains("PWM 与所选档位不符");
                }else assert d.status().contains("起转测试结束"):d.status();
            }
            assert !d.driving();
            String off=repair?"StopCar 0":"EngineCtrl 0";
            for(int i=0;i<100&&!fake.calls.contains(off);i++)Thread.sleep(3);
            assert fake.calls.contains(off);
        }finally{d.closeForTest();}
    }
    static void renewalTiming(){
        assert !DriveControl.renewalDue(true,239,0)&&DriveControl.renewalDue(true,240,1);
        assert !DriveControl.renewalDue(false,509,0)&&DriveControl.renewalDue(false,510,0);
        assert !DriveControl.renewalDue(false,649,1)&&DriveControl.renewalDue(false,650,1);
        assert !DriveControl.renewalDue(false,999,2)&&!DriveControl.renewalDue(true,499,2);
        // Replay a serial board taking 420 ms per command, with an occasional slower cycle.
        long sent=-1000,reply=0;
        int count=0;
        for(long t=0;t<60000;t+=20){
            int pending=reply>t?1:0;
            if(!DriveControl.renewalDue(false,t-sent,pending))continue;
            assert pending==0;
            assert count==0||t-sent<1000;
            sent=t;
            reply=t+(++count%10==0?600:420);
        }
        assert count>100&&count<120;
    }
    public static void main(String[] args) throws Exception {
        renewalTiming();
        for(String id:new String[]{"V02","V07"}){
            bench(id,Profile.TEST,"");
            bench(id,Profile.CONTINUOUS,"");
            bench(id,Profile.CONTINUOUS,"gap");
        }
        bench("V02",Profile.CONTINUOUS,"429");
        assert !repair(true,true,60).safe&&!repair(true,true,41).safe&&!sample(61,0).safe;
        vehicles();
        alignment();
        check(false,false);
        check(true,true);
    }
}
