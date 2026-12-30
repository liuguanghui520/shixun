'use strict';
const q=id=>document.getElementById(id);
const quick=q('quick');
quick.querySelector('[data-view="south"]').remove();
quick.querySelector('[data-view="fleet"]').textContent='车队';
const add=(label,fn)=>{
 const b=document.createElement('button'); b.textContent=label;b.onclick=fn;quick.appendChild(b);return b;
};
function vehicle(id){
 if(!['V02','V07','V10'].includes(id))return;
 q('tree').querySelector('[data-id="'+id+'"]')?.click();
}
add('02 维修车',()=>vehicle('V02'));
const arm=add('机械臂',()=>q('armView').click());
const toggle=add('二维图',()=>q(q('map').hidden?'plan':'space').click());
const state=()=>{
 const is3d=q('map').hidden;
 toggle.textContent=is3d?'二维图':'三维图';
 arm.hidden=!is3d;
 if(!is3d && q('space').disabled)toggle.hidden=true;
};
new MutationObserver(state).observe(q('map'),{attributes:true,attributeFilter:['hidden']});
state();
window.addEventListener('message',e=>{
 if(e.origin===location.origin && e.source===parent && e.data?.type==='focusVehicle')vehicle(e.data.id);
});
