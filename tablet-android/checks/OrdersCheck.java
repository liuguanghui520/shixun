package com.chongqing.cspstation;

import java.io.IOException;
import org.json.*;

public final class OrdersCheck {
    public static void main(String[] args) throws Exception {
        JSONObject first=new JSONObject().put("id",1).put("device","H00000").put("type","heat")
                .put("priority",4).put("pin",false).put("status","done").put("created",1).put("updated",2);
        JSONObject next=new JSONObject(first.toString()).put("id",2).put("device","H25593")
                .put("type","part").put("part",2).put("vehicle","V64").put("status","help");
        JSONObject frame=new JSONObject().put("revision","bdd8b084-f806-42ee-a512-da8546e289cd")
                .put("orders",new JSONArray().put(first).put(next));
        DashboardOrders book=DashboardOrders.parse(frame,null);
        assert book.rows.size()==2 && book.open==1;
        assert book.rows.get(0).id==2 && book.rows.get(0).issue.equals("零件损坏 · 零件 2");
        assert book.rows.get(1).vehicle.isEmpty();
        frame.remove("orders");
        assert book==DashboardOrders.parse(frame,book);
        frame.put("revision","8ba73be8-943f-49f7-8758-b23a91ba476a").put("orders",new JSONArray());
        assert DashboardOrders.parse(frame,book).rows.isEmpty();
        frame.getJSONArray("orders").put(next.put("device","H25594"));
        try{
            DashboardOrders.parse(frame,book);
            throw new AssertionError("Invalid mirror accepted");
        }catch(IOException expected){
            assert book.rows.get(0).mirror.equals("H25593");
        }
    }
}
