'use strict';
// The overview and the scene share the same readings. Never put model data
// into a vehicle service, its history, or the gateway's freshness checks.
const StationWeather=(()=>{
  const presets=[
    {name:'敦煌',latitude:40.14,longitude:94.66},
    {name:'德令哈',latitude:37.37,longitude:97.37},
    {name:'哈密',latitude:42.82,longitude:93.51},
    {name:'格尔木',latitude:36.41,longitude:94.9},
    {name:'迪拜',latitude:25.2,longitude:55.27},
    {name:'塞维利亚',latitude:37.39,longitude:-5.99},
    {name:'瓦尔扎扎特',latitude:30.92,longitude:-6.91}
  ];
  const storageKey='helios-weather-location';
  const metrics=[
    {keys:['环境温度 ℃'],field:'temperature_2m',unit:'°C',min:-100,max:70},
    {keys:['环境湿度','湿度 %'],field:'relative_humidity_2m',unit:'%',min:0,max:100},
    {keys:['辐照度 W/m²','光照辐照度 W/m²'],field:'direct_normal_irradiance',unit:'W/m²',min:0,max:1500}
  ];
  const within=(n,min,max)=>Number.isFinite(n)&&n>=min&&n<=max;
  const valid=point=>within(point?.latitude,-90,90)&&within(point?.longitude,-180,180);
  const same=(a,b)=>a.latitude===b.latitude&&a.longitude===b.longitude;
  const minute=60000;
  const fresh=(at,now)=>Number.isSafeInteger(at)&&within(now-at,-minute,30*minute);

  function parse(data,now){
    const current=data?.current,units=data?.current_units;
    if(!Number.isSafeInteger(current?.time)||!fresh(current.time*1000,now))return null;
    const values=metrics.map(({field,unit,min,max})=>
      units?.[field]===unit&&within(current[field],min,max)?current[field]:null);
    return values.some(v=>v!==null)?{at:current.time*1000,values}:null;
  }

  function readings(rows,sample){
    return metrics.map(({keys,min,max},i)=>{
      const row=rows.find(r=>r.number&&keys.includes(r.key)&&within(+r.value,min,max));
      if(row)return {value:row.value,source:row.preview?'网关模拟':row.car+' 上报',at:row.at,car:row.car};
      const value=sample?.values[i];
      return value==null?{value:'—',source:'暂无数据'}:{value,source:i===2?'气象估算 · DNI':'气象估算',estimated:true,at:sample.at};
    });
  }

  function connect(){
    let point=presets[0];
    try{
      const saved=JSON.parse(localStorage.getItem(storageKey));
      if(valid(saved))point=saved;
    }catch{}
    const state=Vue.reactive({
      point,draft:{...point},sample:null,loading:false,error:'',unsaved:false,
      presets,
      get selected(){return this.presets.find(p=>same(this.point,p))},
      get name(){return this.selected?this.selected.name+' · 演示点':'自定义气象点'},
      get changed(){return !same(this.draft,this.point)},
      refresh,apply
    });
    let timer,request,expiry;
    function apply(next=state.draft){
      if(!valid(next))return;
      const {latitude,longitude}=next;
      state.draft={latitude,longitude};
      if(same(next,state.point))return;
      state.sample=null;
      state.point={latitude,longitude};
      try{
        localStorage.setItem(storageKey,JSON.stringify(state.point));
        state.unsaved=false;
      }catch{state.unsaved=true}
      refresh();
    }
    async function refresh(){
      clearTimeout(timer);
      request?.abort();
      const controller=request=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),15000);
      const {latitude,longitude}=state.point;
      const params=new URLSearchParams({latitude,longitude,timeformat:'unixtime',
        current:metrics.map(m=>m.field).join(','),forecast_days:1});
      state.loading=true;
      state.error='';
      try{
        let sample=null;
        for(const url of ['/api/weather?', 'https://api.open-meteo.com/v1/forecast?']){
          try{
            const response=await fetch(url+params,{
              credentials:'omit',referrerPolicy:'no-referrer',signal:controller.signal,cache:'no-store'
            });
            if(response.ok)sample=parse(await response.json(),Date.now());
            if(sample)break;
          }catch{if(controller.signal.aborted)return}
        }
        if(request!==controller)return;
        if(!sample){state.error='气象数据过期或无效';return}
        state.sample=sample;
        if(sample.values.includes(null))state.error='部分气象数据缺失';
        clearTimeout(expiry);
        expiry=setTimeout(()=>state.sample=null,sample.at+30*minute-Date.now());
      }catch{
        if(request===controller)state.error='气象服务暂不可用';
      }finally{
        clearTimeout(timeout);
        if(request===controller){
          state.loading=false;
          // Open-Meteo current conditions advance on quarter-hour boundaries.
          const delay=state.error?minute:Math.max(minute,state.sample.at+15*minute+5000-Date.now());
          timer=setTimeout(refresh,delay);
        }
      }
    }
    Vue.onUnmounted(()=>{
      request?.abort();request=null;
      clearTimeout(timer);clearTimeout(expiry);
    });
    refresh();
    return state;
  }
  return {connect,readings,parse,valid};
})();
if(typeof module!=='undefined')module.exports=StationWeather;
