package com.chongqing.cspstation;

import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;
import static com.chongqing.cspstation.IoTCloud.obj;

/** Offline only. No real transport, IAM session, tablet, or motor. */
public final class DriveCheck {
    static class Fake implements DriveControl.Transport {
        final List<String> calls=Collections.synchronizedList(new ArrayList<>());
        boolean refuse;
        public DriveControl.Sample sample(String car){throw new AssertionError();}
        public String device(String car){throw new AssertionError();}
        public boolean send(String car,String command,JSONObject args,BooleanSupplier valid){
            if(!valid.getAsBoolean())return false;
            calls.add(command+" "+args.optInt("pwmPct",0));
            return !(refuse&&command.equals("MoveCtrl"));
        }
    }
    static DriveControl.Sample sample(int pwm,long age) throws Exception {
        JSONObject attrs=obj("patrolActive",0,"hatchOpen",0,"alarmOn",0,"seeking",0,"emergency",0,
                "controlMode","MANUAL","patrolState","IDLE","moving",pwm==0?0:1,"pwmPct",pwm);
        String t=java.time.Instant.ofEpochMilli(System.currentTimeMillis()-age).toString();
        return DriveControl.parse("V07",new JSONArray().put(obj("service_id","PatrolVehicle",
                "reported",obj("event_time",t,"properties",attrs))));
    }
    static void check(boolean boost,boolean refuse) throws Exception {
        Fake fake=new Fake();
        fake.refuse=refuse;
        DriveControl d=new DriveControl(fake);
        try{
            d.visible(true);
            d.update("V07",sample(0,6500),"OFFLINE");
            assert !d.ready("V07");
            assert !d.begin("V07",false,false);
            d.update("V07",sample(0,0),"ONLINE");
            assert d.ready("V07");
            assert !d.begin("V07",true,true);
            assert d.begin("V07",false,boost);
            assert !d.begin("V07",false,false);
            for(int n=0;n<100&&fake.calls.size()<2;n++){d.tick();Thread.sleep(3);}
            assert fake.calls.get(0).equals("EngineCtrl 0");
            assert fake.calls.get(1).equals("MoveCtrl "+(boost?18:10));
            if(refuse){
                for(int i=0;i<50&&d.driving();i++){d.tick();Thread.sleep(4);}
                assert d.status().contains("车端拒绝");
            }else{
                Thread.sleep(570);d.pulse();d.tick();
                assert d.status().contains("心跳中断");
            }
            assert !d.driving();
            for(int i=0;i<50&&!d.ready("V07");i++){
                Thread.sleep(4);d.update("V07",sample(0,0),"ONLINE");d.tick();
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
    public static void main(String[] args) throws Exception {
        check(false,false);
        check(true,true);
        assert !sample(20,0).safe;
    }
}
