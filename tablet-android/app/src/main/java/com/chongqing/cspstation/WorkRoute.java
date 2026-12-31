package com.chongqing.cspstation;

import java.util.*;
import org.json.*;

/** Presentation route. Snap each mirror to its closest road and keep turns on the five rings. */
final class WorkRoute {
    static final int LIMIT=10;
    final List<String> stops=new ArrayList<>();
    final List<double[]> pins=new ArrayList<>();
    final JSONArray path=new JSONArray();
    double length;

    // Fixed departure, open tour. At most 10 stops, so subset DP is inexpensive.
    static int[] shortest(double[][] cost){
        int n=cost.length-1, full=(1<<n)-1;
        double[][] best=new double[full+1][n];
        int[][] prev=new int[full+1][n];
        for(int mask=1;mask<=full;mask++){
            for(int i=0;i<n;i++){
                if((mask&(1<<i))==0)continue;
                int rest=mask^(1<<i);
                best[mask][i]=rest==0?cost[n][i]:Double.POSITIVE_INFINITY;
                for(int j=0;j<n;j++)if((rest&(1<<j))!=0){
                    double d=best[rest][j]+cost[j][i];
                    if(d<best[mask][i]){
                        best[mask][i]=d;prev[mask][i]=j;
                    }
                }
            }
        }
        int[] order=new int[n];
        int last=0;
        for(int i=1;i<n;i++)if(best[full][i]<best[full][last])last=i;
        for(int k=n-1;k>=0;k--){
            order[k]=last;
            int next=prev[full][last];full^=1<<last;last=next;
        }
        return order;
    }
    static WorkRoute[] build(double x,double y,List<String> ids){
        int n=ids.size();
        if(n<1||n>LIMIT)throw new IllegalArgumentException();
        double[][] cost=new double[n+1][n];
        RoadRouter.Path[][] legs=new RoadRouter.Path[n+1][n];
        for(int i=n;i>=0;i--){
            double[] start=i==n?new double[]{x,y}:legs[n][i].at(1);
            for(int j=0;j<n;j++)if(i!=j){
                legs[i][j]=RoadRouter.toMirror(start[0],start[1],ids.get(j));
                cost[i][j]=legs[i][j].length;
            }
        }
        int[] original=new int[n];
        for(int i=0;i<n;i++)original[i]=i;
        WorkRoute ordered=new WorkRoute(ids,legs,original);
        WorkRoute best=new WorkRoute(ids,legs,shortest(cost));
        return new WorkRoute[]{best.length+0.1<ordered.length?best:ordered,ordered};
    }
    private WorkRoute(List<String> ids,RoadRouter.Path[][] legs,int[] order){
        int from=ids.size();
        for(int i:order){
            RoadRouter.Path leg=legs[from][i];
            stops.add(ids.get(i));pins.add(leg.at(1));length+=leg.length;
            // Keep bends while reducing the LAN payload. Every leg retains both endpoints.
            int steps=Math.max(1,(int)Math.ceil(leg.length/20));
            for(int k=path.length()==0?0:1;k<=steps;k++){
                double[] p=leg.at((double)k/steps);
                path.put(new JSONArray().put((Object)(Math.round(p[0]*100)/100d))
                        .put((Object)(Math.round(p[1]*100)/100d)));
            }
            from=i;
        }
    }
    String distance(){return length<1000?Math.round(length)+" m":String.format(Locale.CHINA,"%.2f km",length/1000);}
}
