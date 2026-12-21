'use strict';
const ids = [219,10,126,141,170,432,469,645,666,766,756,833,862,960,964];
const weights={base:'Base',sft:'Epoch 1',ep2:'Epoch 2',ep3:'Epoch 3'};
const modes={S:'直接生图',F:'自主改写',A1:'搜索 + 总结',A2:'搜索原文',P:'原题预检索'};
const kinds={reader:'GPT 总结',raw:'原始片段',snippet_reader:'片段总结',snippet_raw:'原始片段',empty:'无返回'};
const errors={missing_call_or_draw:'缺少有效调用或绘图指令',extra_or_truncated_output:'多余输出或截断',fabricated_return:'生成了工具返回标记'};
const fallback={no_tool:'未解析到有效指令，触发兜底',force_draw_round:'到达轮次上限，强制绘图',missing_reference_image:'未取得参考图，仅使用文本'};
const $=id=>document.getElementById(id);
const e=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const num=n=>Number(n).toFixed(2).replace(/\.00$/,'');
const file=(i,w,m)=>'img/'+i+'-'+w+'-'+m+'.jpg';
let id,w,m,view;
const dialog=$('zoom');
function read(){
 const [i,a,b,c]=location.hash.slice(1).split('/');
 id=ids.includes(+i)?+i:ids[0];
 w=Object.hasOwn(weights,a)?a:'ep3';
 m=Object.hasOwn(modes,b)?b:'A2';
 view=c==='weights'?'weights':'modes';
 render();
}
function go(i=id,a=w,b=m,c=view){
 const changed=i!==id;
 history.replaceState(null,'','#'+[i,a,b,c].join('/'));
 read();
 if(changed) window.scrollTo(0,0);
}
function move(dir){go(ids[(ids.indexOf(id)+dir+ids.length)%ids.length])}
function segment(value,options,attr){
 return '<div class="seg">'+Object.entries(options).map(([k,label])=>'<button data-'+attr+'="'+k+'" aria-pressed="'+(k===value)+'">'+label+'</button>').join('')+'</div>';
}
function render(){
 const q=wise[id],v=q.v[w+'-'+m],fixed=view==='modes',pos=ids.indexOf(id);
 document.title=q.title+' · WISE 100 同题生图对比';
 $('list').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.id===id));
 const sel=$('list').querySelector('[aria-pressed=true]');
 const box=$('list');
 if(sel.offsetTop<box.scrollTop || sel.offsetTop+sel.offsetHeight>box.scrollTop+box.clientHeight)box.scrollTop=sel.offsetTop-50;
 if(innerWidth<=850)box.scrollLeft=sel.offsetLeft-12;
 $('question').innerHTML='<div class="line"><div class="meta">'+q.cat+'　/　WISE #'+id+'　/　Seed '+q.seed+'</div><div class="step"><button data-dir="-1" aria-label="上一题">←</button> '+(pos+1)+' / 15 <button data-dir="1" aria-label="下一题">→</button></div></div>'+
 '<h1>'+e(q.title)+'</h1><div class="en" lang="en">'+e(q.prompt)+'</div><div class="zh">'+e(q.zh)+'</div>'+
 '<div class="focus"><b>评分要点</b>　'+e(q.core.join('、'))+(q.secondary.length?'　<span>次要项　'+e(q.secondary.join('、'))+'</span>':'')+'</div>';
 $('controls').innerHTML=segment(view,{modes:'对比策略',weights:'对比权重'},'view')+segment(fixed?w:m,fixed?weights:Object.fromEntries(Object.keys(modes).map(k=>[k,k])),'fixed');
 $('grid').className=fixed?'five':'four';
 $('grid').innerHTML=Object.keys(fixed?modes:weights).map(k=>{
  const a=fixed?w:k,b=fixed?k:m,cur=a===w&&b===m,t=q.v[a+'-'+b],title=weights[a]+' · '+b+' '+modes[b];
  return '<article class="'+(cur?'active':'')+'"><button class="card" data-card="'+k+'" aria-pressed="'+cur+'" aria-label="查看'+title+'轨迹"><img src="'+file(id,a,b)+'" alt="'+e(q.title)+' '+title+'"><span><b>'+(fixed?b:weights[a])+'</b><strong>'+num(t.score)+'</strong></span><small>'+(fixed?modes[b]:modes[b]+' · '+b)+'</small></button><button class="expand" data-zoom="'+k+'" title="放大图片" aria-label="放大'+title+'">⤢</button></article>';
 }).join('');
 let steps='',last=-1;
 for(const o of v.obs){
  if(last!==o.round){
   if(last!==-1)steps+='</div>';
   steps+='<div class="round"><h4>'+(m==='P'?'系统预检索':'第 '+o.round+' 轮检索')+'</h4>';last=o.round;
  }
  steps+='<div class="query"><b>'+(o.type==='image_search'?'搜图':'搜文')+'</b> '+e(o.query)+(o.logic!=null?'<small>请求 '+num(o.logic)+' 分</small>':'')+'</div><p><em>'+kinds[o.kind]+(o.label?' · 图 '+o.label:'')+'</em> '+e(o.text)+'</p>';
 }
 if(last!==-1)steps+='</div>';
 for(const [n,a] of v.end)if(a==='malformed')steps+='<div class="round"><h4>第 '+n+' 轮 · 指令格式异常</h4></div>';
 let notes=[fallback[v.fallback],...v.errors.map(k=>errors[k]),v.compacted?'已压缩上下文':''].filter(Boolean).join(' · ');
 const title=m==='S'?'原题直接绘图':v.fallback==='force_draw_round'||v.fallback==='no_tool'?'兜底绘图指令':(m==='F'||m==='P'?'改写后绘图':v.obs.length?'检索后绘图':'未发起检索，直接绘图');
 steps+='<div class="round"><h4>'+title+'</h4>'+(notes?'<div class="warn">'+notes+'</div>':'')+'<div class="caption">'+e(v.caption||q.prompt)+'</div></div>';
 $('details').innerHTML='<div class="line"><h2>生成轨迹 <span>'+weights[w]+'　'+m+' '+modes[m]+'</span></h2><small>点图切换轨迹 · 右上角放大</small></div>'+
 '<div class="columns"><div class="steps">'+steps+'</div><div class="judge"><h3>单图评分 <strong>'+num(v.score)+' <small>/ 100</small></strong></h3>'+
 v.axes.map((n,i)=>'<div class="stat">'+['图文一致性','真实性','美观度'][i]+'<meter min="0" max="5" value="'+n+'"></meter><b>'+num(n)+'</b></div>').join('')+
 '<h4>一致性判定</h4>'+v.why.map(s=>'<p>'+e(s)+'</p>').join('')+
 (v.logic?'<hr><div class="line">轨迹合理性 <b>'+num(v.logic)+' / 100</b></div>':'')+'</div></div>';
}
$('list').innerHTML=ids.map(i=>'<button data-id="'+i+'"><img alt="" src="'+file(i,'ep3','A2')+'"><span>'+e(wise[i].title)+'<small>'+wise[i].cat+'　#'+i+'</small></span></button>').join('');
document.addEventListener('click',ev=>{
 const d=ev.target.closest('button')?.dataset;
 if(!d)return;
 const fixed=view==='modes';
 if(d.id)go(+d.id);
 if(d.dir)move(+d.dir);
 if(d.view)go(id,w,m,d.view);
 if(d.fixed)go(id,fixed?d.fixed:w,fixed?m:d.fixed);
 if(d.card)go(id,fixed?w:d.card,fixed?d.card:m);
 if(d.zoom){
  const a=fixed?w:d.zoom,b=fixed?d.zoom:m;
  dialog.querySelector('img').src=file(id,a,b);
  dialog.querySelector('strong').textContent=wise[id].title+'　'+weights[a]+' · '+b+' '+modes[b]+'　'+num(wise[id].v[a+'-'+b].score)+' 分';
  dialog.showModal();
 }
});
dialog.addEventListener('click',ev=>{if(ev.target===dialog)dialog.close()});
window.addEventListener('keydown',ev=>{
 if(dialog.open||ev.altKey||ev.ctrlKey||ev.metaKey)return;
 if(ev.key==='ArrowLeft'||ev.key==='ArrowRight')move(ev.key==='ArrowLeft'?-1:1);
});
window.addEventListener('hashchange',read);
read();
