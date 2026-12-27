// Morning Brief page and notification settings. Uses the state and helpers in app.js.
const BRIEF_HOURS=[6,7,8,9,10];
function readStore(key){try{return JSON.parse(localStorage[key]||'null')}catch{return null}}
function briefRead(){const saved=readStore('tw_brief');return state.brief&&saved?.date===state.brief.date&&Array.isArray(saved.read)?saved.read:[]}
function briefLeft(){const read=briefRead();return (state.brief?.items||[]).filter(x=>!read.includes(x.release_id)).length}
function briefDate(){const [y,m,d]=state.brief.date.split('-').map(Number);return new Date(y,m-1,d).toLocaleDateString(undefined,{weekday:'long',day:'numeric',month:'long'})}
function localZone(){try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch{return ''}}
function hourLabel(hour){return new Date(2000,0,1,hour).toLocaleTimeString(undefined,{hour:'numeric',minute:'2-digit'})}

async function loadBrief(){
  try{
    state.brief=await api(`/v1/brief?${new URLSearchParams({tz:localZone(),offset:String(-new Date().getTimezoneOffset())})}`);
    state.briefError=false;
  }catch{state.briefError=true}
}
async function openBriefPage(){
  state.page='brief';state.briefReading=false;state.error=null;render();window.scrollTo(0,0);
  await loadBrief();await refreshPushState();
  if(state.page==='brief')render();
}
function markBriefRead(item){
  if(!state.briefReading||!item?.release_id||!state.brief)return;
  const read=briefRead();
  if(!read.includes(item.release_id))localStorage.tw_brief=JSON.stringify({date:state.brief.date,read:[...read,item.release_id]});
}
function startBrief(id){openStories(state.brief.items,id,'Morning Brief',true)}

function briefStrip(){
  if(state.briefReading){
    const done=!briefLeft();
    return `<button class="brief-strip" data-action="brief">${icon('arrow-right')}<span><strong>${done?'You’re all caught up':'Morning Brief'}</strong></span><small>${done?'Back to brief':'All stories'}</small></button>`;
  }
  const count=state.brief?.items.length,left=briefLeft();
  if(!count||!left)return '';
  return `<button class="brief-strip" data-action="brief">${icon('sparkles')}<span><strong>Morning Brief</strong></span><small>${left===count?`${count} ${count===1?'story':'stories'}`:`${left} left`}</small><b aria-hidden="true">›</b></button>`;
}
function briefEntry(){
  const count=state.brief?.items.length;if(!count)return '';
  const left=briefLeft();
  return `<button class="brief-entry" data-action="brief"><span class="brief-entry-icon">${icon(left?'sparkles':'check')}</span><span><strong>Morning Brief</strong><small>${left?`${left} of ${count} ${count===1?'story':'stories'} to read`:'You’re all caught up'}</small></span><b aria-hidden="true">›</b></button>`;
}
function briefPage(){
  const brief=state.brief,items=brief?.items||[],read=briefRead(),left=briefLeft();
  const row=(x,i)=>`<li><button class="brief-row ${read.includes(x.release_id)?'read':''}" data-action="brief-open:${escapeHtml(x.id)}"><span class="brief-number">${read.includes(x.release_id)?icon('check'):i+1}</span><span class="brief-copy"><strong>${escapeHtml(x.title)}</strong><span>${escapeHtml(x.why_it_matters||x.summary)}</span><small>${escapeHtml(x.technology)} · ${x.earlier?'Earlier · ':''}${escapeHtml(storyDate(x))}</small></span></button></li>`;
  const part=(name,title)=>{const rows=items.map((x,i)=>[x,i]).filter(([x])=>x.part===name);return rows.length?`<h2>${title}</h2><ol class="brief-list">${rows.map(([x,i])=>row(x,i)).join('')}</ol>`:''};
  const next=brief?.next_at?new Date(brief.next_at).toLocaleTimeString(undefined,{hour:'numeric',minute:'2-digit'}):'';
  const minutes=Math.max(1,Math.round(items.reduce((n,x)=>n+`${x.title} ${x.summary}`.split(/\s+/).length,0)/200));
  return `${headerHtml()}<section class="brief-page"><div class="health-overline">${brief?escapeHtml(briefDate()):'TODAY'}</div><h1>Morning Brief</h1>${
    state.briefError&&!brief?`<div class="empty">Could not load your brief. Check your connection and try again. ${button('Retry','brief')}</div>`
    :!brief?'<p class="muted">Preparing your brief…</p>'
    :!items.length?'<div class="empty"><h2>A quiet morning</h2><p>No major developer news since yesterday’s brief.</p></div>'
    :`<p class="muted">${items.length} ${items.length===1?'story':'stories'} · about ${minutes} min</p>${left?`<button class="btn brief-start" data-action="brief-open:${escapeHtml((items.find(x=>!read.includes(x.release_id))||items[0]).id)}">${left===items.length?'Start reading':'Continue reading'}</button>`:''}${part('ai','AI')}${part('more','More to know')}<div class="brief-end">${left?`<span>${left} ${left===1?'story':'stories'} to go</span>`:`<span class="brief-done">${icon('check')}</span><strong>You’re all caught up</strong>`}<small>Next brief at ${escapeHtml(next)}</small></div>`
  }${notificationPanel()}</section>${nav()}`;
}

function pushSupport(){
  if(!state.push?.key)return 'unavailable';
  if(!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){
    return /iPad|iPhone|iPod/.test(navigator.userAgent)?'install':'unsupported';
  }
  return Notification.permission==='denied'?'blocked':state.push.on?'on':'off';
}
function pushChoice(){const saved=readStore('tw_push')||{};return {hour:BRIEF_HOURS.includes(saved.hour)?saved.hour:7,launches:!!saved.launches}}
function notificationPanel(){
  const support=pushSupport(),choice=pushChoice();
  if(support==='unavailable')return '';
  const message=state.push.message?`<p class="notify-message" role="status">${escapeHtml(state.push.message)}</p>`:'';
  const body={
    install:'<p>On iPhone and iPad, add TechWatch to your Home Screen first: tap Share, then Add to Home Screen. Open it from there to turn on notifications.</p>',
    unsupported:'<p>This browser does not support notifications.</p>',
    blocked:'<p>Notifications are blocked for TechWatch. Allow them in your browser’s site settings, then come back.</p>',
    off:`<p>One notification each morning when your brief is ready.</p><button class="btn" data-action="push-on" ${state.push.busy?'disabled':''}>${state.push.busy?'Turning on…':'Notify me every morning'}</button>`,
    on:`<label>Morning Brief at<select class="field" id="brief-hour">${BRIEF_HOURS.map(h=>`<option value="${h}" ${h===choice.hour?'selected':''}>${escapeHtml(hourLabel(h))}</option>`).join('')}</select></label><label class="notify-check"><input type="checkbox" id="brief-launches" ${choice.launches?'checked':''}><span>Major AI launches and critical incidents<small>At most two a day, never at night.</small></span></label><button class="btn ghost" data-action="push-off">Turn off notifications</button>`,
  }[support];
  return `<section class="notify-panel"><h2>${icon('bell')} Notifications</h2>${body}${message}</section>`;
}
async function refreshPushState(){
  try{
    if(!state.push?.key)state.push={...state.push,key:(await api('/v1/push/config')).public_key};
    if(!state.push.key||!('serviceWorker' in navigator)||!('PushManager' in window))return;
    const registration=await navigator.serviceWorker.getRegistration('/');
    const subscription=await registration?.pushManager.getSubscription();
    state.push.on=!!subscription&&Notification.permission==='granted';
    // Browsers renew addresses and people travel, so keep the server's copy current.
    if(state.push.on)await savePush(subscription);
  }catch{}
}
async function savePush(subscription){
  const choice=pushChoice(),{endpoint,keys}=subscription.toJSON();
  await api('/v1/push/subscription',{method:'PUT',body:JSON.stringify({endpoint,keys,timezone:localZone()||'UTC',brief_hour:choice.hour,launches:choice.launches})});
}
function keyBytes(key){const text=atob(key.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-key.length%4)%4));return Uint8Array.from(text,c=>c.charCodeAt(0))}
async function enablePush(){
  if(state.push?.busy||pushSupport()!=='off')return;
  state.push={...state.push,busy:true,message:''};render();
  try{
    // Asked first, while the browser still counts this as the reader's own tap.
    if(await Notification.requestPermission()!=='granted'){state.push.message='Notifications were not allowed.';return}
    await navigator.serviceWorker.register('/sw.js');
    const registration=await navigator.serviceWorker.ready;
    const subscription=await registration.pushManager.getSubscription()||await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:keyBytes(state.push.key)});
    try{await savePush(subscription)}catch(error){await subscription.unsubscribe();throw error}
    state.push.on=true;
    state.push.message=`Done. Your next brief arrives at ${hourLabel(pushChoice().hour)}.`;
  }catch{state.push.message='Could not turn on notifications. Check your connection and try again.'}
  finally{state.push.busy=false;render()}
}
async function disablePush(){
  const registration=await navigator.serviceWorker.getRegistration('/');
  const subscription=await registration?.pushManager.getSubscription();
  if(subscription){await api('/v1/push/unsubscribe',{method:'POST',body:JSON.stringify({endpoint:subscription.endpoint})});await subscription.unsubscribe()}
  state.push={...state.push,on:false,message:'Notifications are off.'};render();
}
async function changePush(change){
  const before=localStorage.tw_push;
  localStorage.tw_push=JSON.stringify({...pushChoice(),...change});
  try{
    const registration=await navigator.serviceWorker.getRegistration('/');
    const subscription=await registration?.pushManager.getSubscription();
    if(!subscription)throw Error('Not subscribed');
    await savePush(subscription);state.push.message='Saved.';
  }catch{
    if(before===undefined)localStorage.removeItem('tw_push');else localStorage.tw_push=before;
    state.push.message='Could not save. Check your connection and try again.';
  }
  render();
}

async function openLink(){
  // Shared stories are /story/<id>; notifications use /?story=<id> and /?brief=1.
  // A shared story opens at once, even for someone who has not set up TechWatch.
  const query=new URLSearchParams(location.search),shared=location.pathname.match(/^\/story\/([^/]+)\/?$/);
  const story=shared?.[1]||query.get('story');
  if(!story&&!(query.has('brief')&&state.prefs.onboarded))return 'none';
  history.replaceState(null,'','/');
  if(!story){await openBriefPage();return 'opened'}
  let item;
  try{item=await api(`/v1/events/${encodeURIComponent(story)}`)}catch{return 'missing'}
  openStories([item],item.id,shared?'Shared story':'From notification');return 'opened';
}
// An app left open overnight shows the new edition when the reader returns.
document.addEventListener('visibilitychange',async()=>{
  if(document.visibilityState!=='visible'||!state.brief||state.briefReading||Date.now()<Date.parse(state.brief.next_at))return;
  await loadBrief();if(['briefs','brief','explore'].includes(state.page)&&!activeDrag&&!cardMotionBusy&&document.activeElement?.id!=='search')render();
});
