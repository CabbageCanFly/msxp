"use strict";

const view=document.body.dataset.view;
if(view==='board')NumberTween.duration=1750;
// The town background and its mobs can be switched off with the picture tab; only "off" is remembered, in this
// browser (localStorage), like the time zone. Nothing about it leaves the browser.
let sceneryOn=(()=>{try {return localStorage.getItem('scenery')!=='off';} catch {return true;}})();
if(view==='board' || view==='player') {
  TownBackground.set(sceneryOn);
  NumberTween.enabled=sceneryOn;
  try {
    if(!sessionStorage.getItem('site-intro-seen'))document.body.dataset.intro='true';
    sessionStorage.setItem('site-intro-seen','true');
  } catch {} // Storage can be unavailable; the header stays visible.
}
const channel=view==='overlay'?location.pathname.split('/')[3]:view==='player'?location.pathname.split('/')[2]:null;
// The static Pages export names its API origin on <html data-api> (tools/export_pages.py); the Python server
// leaves it unset, so requests stay same-origin. Same exact-origin rule as the server's --cors-origin.
const apiOrigin=document.documentElement?.dataset.api ?? '';
if(apiOrigin && !/^(https:\/\/[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+|http:\/\/(?:localhost|127\.0\.0\.1))(?::[0-9]{1,5})?$/.test(apiOrigin))
  throw new Error(`Invalid data-api origin: ${apiOrigin}`);
const endpoint=channel?`${apiOrigin}/api/players/${encodeURIComponent(channel)}`:`${apiOrigin}/api/players`;
// The server lowercases logins; an empty path keeps the static HTML title.
if(view==='player' && channel){
  const login=channel.toLowerCase(),canonical=document.createElement('link');
  document.title=`${login} · MapleStory Classic EXP Tracker`;
  document.querySelectorAll('meta[name=description]')[0]?.setAttribute('content',`${login}'s MapleStory Classic level, EXP per hour, time to next level and EXP history, tracked live from Twitch.`);
  // One indexed URL per channel, whatever its case or trailing slash; alt characters keep their own.
  const character=new URLSearchParams(location.search).get('character');
  canonical.rel='canonical';canonical.href=`${location.origin}/stream/${encodeURIComponent(login)}${character?`?character=${encodeURIComponent(character)}`:''}`;document.head?.append(canonical);
}
const numbers=new Intl.NumberFormat('en-US'),shortNumber=new Intl.NumberFormat('en-US',{maximumSignificantDigits:3});
const wholeNumbers=new Intl.NumberFormat('en-US',{maximumFractionDigits:0});
// Times use the visitor's zone, or one they picked (remembered in this browser only).
let timeZone,localDates,clockMinutes,clockSeconds,monthDay,monthDayYear,yearOf;
function setTimeZone(zone) {
  try {new Intl.DateTimeFormat('en-US',{timeZone:zone || undefined});} catch {zone=null;}
  timeZone=zone || undefined;
  localDates=new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'long',timeZone});
  clockMinutes=new Intl.DateTimeFormat('en-GB',{hour:'2-digit',minute:'2-digit',timeZone});
  clockSeconds=new Intl.DateTimeFormat('en-GB',{hour:'2-digit',minute:'2-digit',second:'2-digit',timeZone});
  // Chart dates read 'Nov 16' everywhere (a browser's own numeric order flips day and month), with the year only
  // when it is not this year.
  monthDay=new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',timeZone});
  monthDayYear=new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone});
  yearOf=new Intl.DateTimeFormat('en-US',{year:'numeric',timeZone});
}
const dayLabel=at=>(yearOf.format(at)===yearOf.format(Date.now())?monthDay:monthDayYear).format(at);
setTimeZone((()=>{try {return localStorage.getItem('timezone');} catch {return null;}})());
function zoneLabel() { return new Intl.DateTimeFormat('en-US',{timeZone,timeZoneName:'short'}).formatToParts(new Date()).find(p=>p.type==='timeZoneName')?.value ?? 'local time'; }
// Live updates wait while the visitor has text selected, so re-rendering doesn't clear the selection.
let deferredRender=false,characterFade=false;
const selecting=()=>{const s=globalThis.getSelection?.();return !!s && s.rangeCount>0 && !s.isCollapsed;};
const sorts=new Set(['exp_hour','level','day']);
let data=null,receivedAt=0,failed=false,sort='level',characterSort='level',windowMinutes=view==='player'?15:5,chartMode='exp',bucketSeconds=1800,pollTimer=null,activeController=null;
// The character page's charts keep their own time windows, separate from the stat cards above them.
let chartWindow=60,longChartWindow=1440,lineWindow=15,paceWindow=10,paceRange=120,bucketDecided=false,syncBuilder=null,syncOverlayMotion=null;
let dailyDays=30,dailyKey='',dailyData=null,dailyRequested=false,dailyController=null,dailyError=false,dailyDrawKey='';
const dailyCache=new Map();
// Overlay options come from the copied overlay URL; anything unknown falls back to the first choice.
const OVERLAY_CHOICES={layout:['card','bar','rates','chart'],plot:['bars','pace'],pacerange:['120','5','10','15','30','60'],pacewindow:['10','5','15','30','60'],title:['site','tracker','none'],icon:['off','on'],job:['off','on'],showlevel:['on','off'],name:['both','character','twitch','none'],corners:['rounded','square'],updated:['on','off'],animation:['on','off'],theme:['night','day','red','green','blue','purple'],interval:['60','300','1800'],range:['60','15','30','720','1440']};
const compactOverlayHeader=o=>o.title==='none' && o.name==='none';
const {colors: OVERLAY_COLORS, themes: THEME_COLORS, headerInk, randomOverlayColors} = OverlayStyle;
// Colors dim only once values are this old; the ~1 min stale flag is too twitchy for a cosmetic cue.
const FADE_AFTER_SECONDS=300;
function faded(age) { return failed || age==null || age>FADE_AFTER_SECONDS; }
function overlayOptions(search) {
  return Object.assign(OverlayStyle.options(search, OVERLAY_CHOICES), OverlayStats.read(search));
}
// Also called by the character page's live preview (same origin) as options change.
let overlayStatsOptions = {};
function applyOverlay(o) {
  NumberTween.enabled = o.animation !== 'off';
  o={...o,pacerange:String(paceRangeFor(Number(o.pacerange),Number(o.pacewindow)))};  // A hand-typed 2 h with a 30-60 min average.
  overlayStatsOptions = o;
  Object.assign(document.body.dataset,{layout:o.layout,plot:o.plot,pacerange:o.pacerange,pacewindow:o.pacewindow,theme:o.theme,name:o.name,icon:o.icon,job:o.job,showlevel:o.showlevel,title:o.title,interval:o.interval,range:o.range});
  Object.assign(document.body.dataset,{compact:String(compactOverlayHeader(o)),corners:o.corners ?? 'rounded',updated:o.updated ?? 'on'});
  document.body.dataset.headerInk=headerInk(o.header ?? THEME_COLORS[o.theme].header);
  document.body.dataset.panelInk=o.background?headerInk(o.background):'';
  const historyLabel=`${Number(o.interval)/60} min · ${o.range==='1440'?'24h':o.range==='720'?'12h':o.range==='60'?'last hour':`last ${o.range} min`}`;
  if(view==='overlay'){
    el('general-history-caption').textContent=historyLabel;
    el('general-chart').setAttribute('aria-label',`EXP history: ${historyLabel}; dashes mean no data`);
    // The EXP chart layout follows the same interval and window as the General card (and the chart panel's pills).
    // Or, with plot=pace, the profile's Pace line over the chosen range and average.
    const paceLabel=`EXP / hour · last ${{60:'hour',120:'2 hours'}[o.pacerange] ?? o.pacerange+' min'}`;
    el('hour-caption').textContent=o.plot==='pace'?paceLabel:`EXP per ${historyLabel}`;
    el('overlay-chart').setAttribute('aria-label',o.plot==='pace'?paceLabel:`EXP gained per ${historyLabel}`);
  }
  for(const key of OVERLAY_COLORS)if(/^[0-9a-f]{6}$/.test(o[key] ?? ''))document.body.style.setProperty('--'+key,'#'+o[key]);else document.body.style.removeProperty?.('--'+key);
  el('overlay-brand').textContent={site:'msxp.pages.dev',tracker:'EXP TRACKER',none:''}[o.title];
  OverlayStats.apply(o);
  if(data?.player)renderPlayer();
}
let rollingData=null,rollingReceived=0,rollingRevision=null,rollingFailed=false,rollingController=null,rollingTimer=null;
let tip=null,tipKey=null,tipPosition=null,tipDismissed=false,lastPointer=null;
let currentLevelOnly=false,warming=false;
// View-only character choice (?character=ID); null follows whichever character is being tracked.
const characterParam=()=>{const id=new URLSearchParams(location.search).get('character');return view==='overlay'?id || null:view==='player' && /^[1-9][0-9]{0,17}$/.test(id ?? '')?id:null;};
let viewCharacter=characterParam(),roster=[],rosterKey='',rosterViewing=null;
const boardParam=()=>new URLSearchParams(location.search).get('mode')==='characters'?'characters':'streamers';
let boardMode=boardParam(),shownMode=boardMode;  // shownMode: the list on screen, which switches only once its data has arrived.
const inactiveView=()=>view!=='board' && data?.view?.current===false;
const el=id=>document.getElementById(id);
let plannerState={},expTable=null,levelNeeds=null;
// The same table supplies presentation-only EXP when the accepted percentage outlives a readable level badge.
const loadExpTable=()=>expTable??=fetch('/static/local/community-exp.json',{credentials:'omit'}).then(r=>r.ok?r.json():null).catch(()=>null).then(t=>t ?? (expTable=null));
loadExpTable().then(t=>{levelNeeds=t?.to_next ?? null;});
el('exp-table')?.addEventListener('toggle',async e=>{if(e.newState==='open')(await import('/static/local/exp-table.js')).openExpTable(el('exp-table-body'),await loadExpTable());});
function node(tag,className,text) { const n=document.createElement(tag);if(className)n.className=className;if(text!=null)n.textContent=text;return n; }
// Each job's skill icon is web/jobs/<slug of the job name>.png.
const jobSrc=job=>`/static/jobs/${job.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')}.png`;
// A list row's name line: the name, then the job icon when known (its alt text and tooltip are the job).
function nameLine(name,job,interactive) {
  const line=node('span','name-line');line.append(name);
  if(job){
    const image=node('img');image.src=jobSrc(job);image.alt=job;image.setAttribute('width',24);image.setAttribute('height',24);
    // Desktop rows: the icon is a button that adds its job to the filter; phone rows are one profile link, so it stays an image there.
    const icon=interactive?node('button','job-icon'):image;
    if(interactive){icon.type='button';icon.dataset.job=job;icon.title=`${job} · show only ${job}`;icon.append(image);}else{icon.className='job-icon';icon.title=job;}
    line.append(icon);
  }
  return line;
}
function hideTip() { if(tip)tip.hidden=true;tipKey=null;tipPosition=null; }
function showTip(target,position=null) {
  if(tipDismissed)return;
  if(!tip){tip=node('div','chart-tooltip');tip.id='chart-tooltip';tip.setAttribute('role','tooltip');document.body.append(tip);}
  tipKey=target.dataset.tipKey;tipPosition=position;tip.textContent=target.dataset.tipText;tip.hidden=false;
  target.setAttribute('aria-describedby','chart-tooltip');
  const box=target.getBoundingClientRect(),size=tip.getBoundingClientRect();
  const x=position?.x ?? box.left+box.width/2,y=position?.y ?? box.top;
  tip.style.left=Math.max(8,Math.min(innerWidth-size.width-8,x-size.width/2))+'px';
  tip.style.top=Math.max(8,Math.min(innerHeight-size.height-8,y-size.height-12>=8?y-size.height-12:box.bottom+10))+'px';
}
function inspect(target,key,text) {
  target.dataset.tipKey=key;target.dataset.tipText=text;target.setAttribute('tabindex','0');target.setAttribute('role','img');target.setAttribute('aria-label',text);
  target.addEventListener('pointerenter',e=>{if(e.pointerType!=='touch')showTip(target,{x:e.clientX,y:e.clientY});});
  target.addEventListener('pointerleave',()=>{if(document.activeElement!==target)hideTip();});
  target.addEventListener('focus',()=>showTip(target));target.addEventListener('blur',hideTip);
  target.addEventListener('pointerdown',e=>{tipDismissed=false;if(e.pointerType==='touch'){if(tipKey===key)hideTip();else showTip(target);}});
  return target;
}
function localTime(stamp) { return localDates.format(new Date(stamp)); }
// One unit only; the exact time is in the hover text. Years are capped so the fixed-width roster chip never overflows.
function ageText(seconds) { if(seconds==null)return 'No reading yet';if(seconds<60)return `${Math.floor(seconds)}s ago`;if(seconds<3600)return `${Math.floor(seconds/60)}m ago`;if(seconds<86400)return `${Math.floor(seconds/3600)}h ago`;if(seconds<7*86400)return `${Math.floor(seconds/86400)}d ago`;if(seconds<365*86400)return `${Math.floor(seconds/(7*86400))}w ago`;return `${Math.min(99,Math.floor(seconds/(365*86400)))}y ago`; }
function expText(value,full=false) { if(value==null)return '—';if(full)return wholeNumbers.format(typeof value==='string'?BigInt(value):value);const n=Number(value),scale=n>=1e9?1e9:n>=1e6?1e6:n>=1e3?1e3:1;return (scale===1?numbers:shortNumber).format(n/scale)+({1:'',1000:'K',1000000:'M',1000000000:'B'}[scale]); }
let numberScope='';
const expValue=r=>r?.exp!=null?Number(r.exp):r?.estimated_exp?.value.approximate ?? null;
const expPrefix=r=>r?.estimated_exp?'~':r?.exp!=null && ['grammar_recovered','conditional_symbol'].includes(r.evidence)?'~ ':'';
function amount(id,value,format=expText,scope=id) {
  const target=el(id),text=(v,full)=>v==null?'—':format(v,full);
  target.dataset.fullNumber=text(value,true);target.dataset.compactNumber=text(value,false);
  target.dataset.numberFormat=view==='player' || id==='exp'?'full':'compact';
  NumberTween.set(target,value,v=>text(v,target.dataset.numberFormat==='full'),`${numberScope}:${scope}`);
}
function fitAmounts() {
  const targets=['movement','rate','tracked-exp','window-rate','eta'].map(el).filter(n=>n.dataset.fullNumber!=null);
  const narrow=targets.filter(n=>n.clientWidth>0 && n.scrollWidth>n.clientWidth+1);
  narrow.forEach(n=>{n.dataset.numberFormat='compact';n.textContent=n.dataset.compactNumber;});
}
function displayedExp(r,full=false) {
  return r?.exp!=null?(['grammar_recovered','conditional_symbol'].includes(r.evidence)?'~ ':'')+expText(r.exp,full):
    r?.estimated_exp?`~${expText(r.estimated_exp.value.approximate,full)}`:'—';
}
// Public hover text stays short; the evidence behind each value is in the local Advanced pages.
function expTitle(r) {
  if(r?.estimated_exp)return 'Estimated from the level %; the exact EXP isn\'t shown on stream.';
  if(r?.evidence==='level_start')return 'Start of the new level · no EXP read at this level yet';
  return r?.exp_validity?.status==='invalid'?'EXP hidden: it didn\'t match the level and %':r?.exp==null?'EXP not available yet':`${numbers.format(BigInt(r.exp))} EXP${['grammar_recovered','conditional_symbol'].includes(r.evidence)?' · partly unclear on stream, may be slightly off':''}`;
}
function percentageText(r) { return r?.percentage!=null?`${r.estimated_percentage?'~':''}${r.percentage}%`:'—'; }
function sourceText(p) { return `${p.source_kind==='file'?'Video · ':p.source_kind==='twitch'?'ttv/':''}${p.channel}`; }
function rowContent(row,profile,hasHistory=false) {
  if(hasHistory || !globalThis.matchMedia?.('(max-width:650px)').matches)return row;
  const link=node('a','row-profile');link.href=profile;row.append(link);return link;
}
// The mobile row already links to its profile; keep its labels free of nested links.
function sourceLink(p,profile) {
  if(profile && globalThis.matchMedia?.('(max-width:650px)').matches) {
    return historicalSource(node('span','channel',sourceText(p)),p);
  }
  const source=node(p.source_kind==='twitch'?'a':'span','channel',sourceText(p));
  if(p.source_kind==='twitch') {
    source.href=`https://www.twitch.tv/${encodeURIComponent(p.channel)}`;source.target='_blank';source.rel='noopener noreferrer';
    source.title=`Watch ${p.channel} on Twitch`;
    const icon=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS('http://www.w3.org/2000/svg','path');
    for(const [key,value] of Object.entries({class:'channel-glyph',viewBox:'0 0 24 24',width:13,height:15,'aria-hidden':'true'}))icon.setAttribute(key,value);
    path.setAttribute('d','M11.571 4.714h1.715v5.143H11.57zm4.715 0H18v5.143h-1.714zM6 0 1.714 4.286v15.428h5.143V24l4.286-4.286h3.428L22.286 12V0zm14.571 11.143-3.428 3.428h-3.429l-3 3v-3H6.857V1.714h13.714Z');
    icon.append(path);source.append(icon);
  }
  return historicalSource(source,p);
}
function historicalSource(source,p) {
  if(!p.previous_usernames?.length)return source;
  return UsernameHistory.decorate(source,p,view==='board'?el('character-filter').value:'');
}
function lastSeenReading(p) { return p.last_seen?.reading ?? p.last_seen?.full_exp ?? null; }
// A level newer than the reading's: show that level's start, never the old level's % beside it.
function shownReading(r,level) {
  if(r?.level?.value!=null && level?.value!=null && level.value>r.level.value && Date.parse(level.timestamp)>Date.parse(r.timestamp))
    return {...r,exp:'0',percentage:'0.00',bp:0,estimated_exp:null,estimated_percentage:false,exp_validity:null,evidence:'level_start'};
  if(!r || r.exp!=null || r.estimated_exp || r.level?.status==='conflict')return r;
  const known=r.level?.value ?? level?.value,need=levelNeeds?.[known],bp=r.bp ?? (r.percentage!=null?Number(r.percentage)*100:null);
  // A later badge cannot assign an older, unlevelled percentage to its new level.
  if(!need || bp==null || !Number.isFinite(bp) || bp<0 || bp>10000 || r.level?.value==null && !(Date.parse(level?.timestamp)<=Date.parse(r.timestamp)))return r;
  return {...r,estimated_exp:{value:{approximate:Math.min(need-1,Math.round(bp*need/10000))},level_evidence:{value:known},presentation_only:true}};
}
function displayLevel(p) { return p.display_level?.evidence ?? p.reading?.level; }
function lastKnown(p) { const l=p.display_level;return !!l && (l.last_known || l.age_seconds+(performance.now()-receivedAt)/1000>p.stale_after_seconds); }
// Public labels follow accepted display evidence; possible wraps stay in the status and hover text.
const LEVEL_SOURCES={exp_derived:'Level worked out from EXP; not read from the screen.',
  retained_level:'Last confirmed level.',
  provisional_level_up:'Likely level-up; waiting for confirmation.',
  validated_level_floor:'Last confirmed level for this character.'};
function levelTransition(p) { const t=p.level_context?.transition;return t?.phase==='possible'?t:null; }
function levelText(p) {
  const level=displayLevel(p);
  return level?.value==null?'—':String(level.value);
}
function levelTitle(p) {
  const l=displayLevel(p),saved=p.display_level,t=levelTransition(p);
  if(t)return `Possible level-up to Lv. ${t.to_level}; waiting for confirmation.`;
  if(saved && LEVEL_SOURCES[saved.evidence.status])return LEVEL_SOURCES[saved.evidence.status];
  if(saved)return `${lastKnown(p)?'Last known level':'Level'} · read ${ageText(saved.age_seconds+(performance.now()-receivedAt)/1000)}`;
  return l?.status==='conflict'?'Level unclear':l?.value!=null?'Level read from the stream':'Waiting for level';
}
function earlyText(p) {
  if(p.responsive_pace) {
    const pace=publicPace(p);if(!pace)return null;const e=pace.estimates;
    const rate=e.exp_per_hour?`${expText(e.exp_per_hour.value.approximate)} EXP/hour`:e.percentage_per_hour?`${e.percentage_per_hour.value.approximate.toFixed(2)}% / hour`:null;
    return rate?`${rate} · ${pace.label}`:'Paused';
  }
  const early=p.early_pace;
  if(!early?.active || current(p).stale || failed)return null;
  const e=early.estimates;
  const rate=e.exp_per_hour?`${expText(e.exp_per_hour.value.approximate)} EXP/hour`:e.percentage_per_hour?`${e.percentage_per_hour.value.approximate.toFixed(2)}% / hour`:null;
  return rate?`${rate} · Early estimate`:null;
}
// A window that crosses a level-up has no % pace of its own; the EXP rate over this level's requirement stands in.
const percentPerHour=e=>e?.percentage_per_hour?.value.approximate ?? (e?.exp_per_hour?.requirement?.to_next?100*e.exp_per_hour.value.approximate/e.exp_per_hour.requirement.to_next:null);
function publicPace(p,minutes=null) {
  // minutes reads that lookback's saved pace (overlay rates); otherwise the page's own selection.
  const windowed=view==='player' || view==='overlay' || minutes!=null,recent=minutes!=null?p.recent_windows?.[String(minutes)]:recentWindow(p);
  if(windowed && recent?.status==='history_limit')return null;
  const compatible=p.responsive_pace?.level==null || p.responsive_pace.level===(p.reading?.level?.value ?? p.display_level?.value);
  const pace=windowed && recent?(recent.pace ?? recent.last_observed_pace ?? ((minutes ?? windowMinutes)===5 && compatible?p.responsive_pace:null)):p.responsive_pace;
  if(!pace)return null;
  const age=pace.age_seconds+(performance.now()-receivedAt)/1000;
  const policy=pace.presentation;
  const active=pace.active && !inactiveView() && !(windowed && recent && !recent.pace) && !current(p).stale && !failed && (!policy || policy.state==='observed');
  let estimates=active?pace.estimates:{...pace.estimates,eta:null};
  const expired=policy?.state==='paused' || policy?.running && age>=(policy.expire_after_seconds ?? policy.pause_after_seconds);
  if(expired)estimates={exp_per_hour:null,percentage_per_hour:null,eta:null};
  return {active,age,label:expired?'Paused':failed?`As of ${ageText(age)}`:active?(pace.tentative?'Early estimate':'Recent pace'):`As of ${ageText(age)}`,
    estimates,source:pace};
}
function publicETA(p,minutes=null) {
  const recent=minutes==null?recentWindow(p):p.recent_windows?.[String(minutes)],saved=recent?.eta;
  if(!saved)return null;
  const age=saved.age_seconds+(performance.now()-receivedAt)/1000;
  const pace=recent?.pace;
  return {...saved,age,historical:saved.historical || inactiveView() || failed || current(p).stale || !pace?.active || (pace.presentation && pace.presentation.state!=='observed')};
}
function current(p) {
  const age=p.age_seconds==null?null:p.age_seconds+(performance.now()-receivedAt)/1000;
  const review=p.percentage_state;
  const deadline=review?.verification_deadline || review?.confirmation_deadline;
  const expired=review?.public_eligible===false && deadline && p.reading?.timestamp && age>(Date.parse(deadline)-Date.parse(p.reading.timestamp))/1000;
  const stale=p.stale || expired || age==null || age>p.stale_after_seconds;
  const metrics=!stale && !failed?(view==='overlay'?p.estimates:selectedWindow(p)?.eligible?selectedWindow(p).estimates:null):null;
  return {age,stale,metrics};
}
function selectedWindow(p) { return p.windows?.[String(windowMinutes)]; }
function recentWindow(p) { return (view==='player' && currentLevelOnly?p.current_level_windows:p.recent_windows)?.[String(windowMinutes)]; }
function observedWindow(p) {
  const windows=view==='player' && currentLevelOnly?p.tracked_current_level_windows:p.tracked_windows;
  if(p.tracked_status)return windows?.[String(windowMinutes)]?.observed?.available?windows[String(windowMinutes)].observed:null;
  const o=recentWindow(p)?.observed ?? selectedWindow(p)?.observed;return o?.available?o:null;
}
function spanText(seconds) { const s=Math.floor(seconds);return s<60?`${s}s`:s<3600?`${Math.floor(s/60)}m ${s%60}s`:`${Math.floor(s/3600)}h ${Math.floor(s%3600/60)}m`; }
function windowNote(p) {
  if(p.tracked_status && p.tracked_status!=='ready' || recentWindow(p)?.status==='history_limit')return 'History unavailable';
  const limitation={level_transition_requirement_unavailable:'Can\'t total EXP across the level-up',
    percentage_requirement_unavailable:'EXP needed for this level isn\'t known yet',
    observed_exp_decrease:'EXP went down',observed_level_decrease:'Level went down',level_unavailable:'Level unknown'}[recentWindow(p)?.reason];
  if(limitation)return limitation;
  const w=selectedWindow(p);
  const o=observedWindow(p);
  if(o)return o.span_seconds.approximate>=windowMinutes*60?`Based on the full ${windowMinutes} min`:`Based on ${spanText((o.coverage_seconds ?? o.span_seconds).approximate)} tracked`;
  if(inactiveView())return 'Saved history';
  if(current(p).stale || failed)return 'Waiting for an update';
  if(w?.eligible)return `Based on the full ${windowMinutes} min`;
  return 'Calculating…';
}
function streamUptime(p) {
  const status=p?.twitch,now=data?.served_at?Date.parse(data.served_at)+(performance.now()-receivedAt):Date.now();
  const start=typeof status?.started_at==='string'?Date.parse(status.started_at):NaN;
  if(status?.status!=='live' || !Number.isFinite(now) || !Number.isFinite(start) || start>now)return null;
  const seconds=Math.floor((now-start)/1000),minutes=Math.floor(seconds/60),clock=`${minutes%60}m ${seconds%60}s`;
  return minutes>=60?`${Math.floor(minutes/60)}h ${clock}`:minutes?clock:`${seconds}s`;
}
function statusText(p) {
  // Another character's saved state: never the tracked character's capture or Twitch status.
  if(inactiveView())return `Not currently tracked · ${p.reading?'updated '+ageText(current(p).age):'nothing saved yet'}`;
  // Public status is deliberately two-state; delays and capture issues still read as Online.
  if(p.twitch?.status==='offline')return 'Offline';
  // Live in another category (e.g. Just Chatting) isn't tracked, so it doesn't read as Online either.
  const game=p.twitch?.status==='live' && p.twitch.game_name?.trim();
  return game && !/maplestory/i.test(game)?'Not in MapleStory':'Online';
}
function etaText(value,compact=false) {
  const seconds=typeof value==='number'?value:value?.seconds?.approximate;
  if(!Number.isFinite(seconds) || seconds<0)return '—';
  const minutes=Math.round(seconds/60);
  if(!minutes)return seconds>0?'<1m':'0m';
  const days=Math.floor(minutes/1440),hours=Math.floor(minutes%1440/60),rest=minutes%60;
  const parts=[];if(days)parts.push(`${days}d`);if(hours)parts.push(`${hours}h`);
  if(rest && !(compact && days))parts.push(`${rest}m`);
  return parts.join(' ');
}
function rateTitle(rate) { return rate?'Estimated from recent stream updates.':'Not enough recent updates yet.'; }
function metricValue(p,key,minutes=windowMinutes) {
  if(key==='level')return displayLevel(p)?.value ?? null;
  // A saved 24h total, so it ranks whether or not the stream is live right now.
  if(key==='day')return p.tracked_status==='ready' && p.tracked_windows?.['1440']?.available?p.tracked_windows['1440'].gain?.approximate ?? null:null;
  if(failed)return null;
  // The selected lookback also limits how old a ranked pace can be.
  const pace=publicPace(p,minutes);
  return pace && pace.age>=0 && pace.age<=minutes*60?pace.estimates.exp_per_hour?.value.approximate ?? null:null;
}
// Level ties break on EXP % within the level (Lv. 65 at 75% ranks above Lv. 65 at 50%).
function levelOrder(p,level) { return level==null?null:level+(shownReading(p.reading,p.display_level)?.bp ?? 0)/10000; }
function sortValue(p,key) { const value=metricValue(p,key);return key==='level'?levelOrder(p,value):value; }
function ranked(players,key) {
  const rows=players.map(player=>({player,value:metricValue(player,key),order:sortValue(player,key)})).sort((a,b)=>(a.order==null)-(b.order==null)||(b.order??0)-(a.order??0)||a.player.channel.localeCompare(b.player.channel));
  let rank=null,previous=null;
  return rows.map(({player,value,order},i)=>{if(order!=null && order!==previous)rank=i+1;previous=order;return {player,value,rank:order==null?null:rank};});
}
// A row's 24 h at a glance: tracked EXP per 30 min, a dash where nothing was tracked (never zero).
function dayChart(values) {
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),top=Math.max(1,...values.map(v=>v ?? 0));
  for(const [k,v] of Object.entries({class:'day-chart',viewBox:`0 0 ${values.length*3} 16`,preserveAspectRatio:'none','aria-hidden':'true'}))svg.setAttribute(k,v);
  const title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent='Tracked EXP per 30 min over the last 24 hours. Dashes mean no data.';svg.append(title);
  values.forEach((v,i)=>{
    const bar=document.createElementNS('http://www.w3.org/2000/svg','rect'),height=v==null?1:Math.max(1.5,Math.max(0,v)/top*16);
    for(const [k,a] of Object.entries({x:i*3,y:16-height,width:2,height}))bar.setAttribute(k,a);
    if(v==null)bar.setAttribute('class','missing');
    svg.append(bar);
  });
  return svg;
}
// The EXP bar and beneath it the 24 h chart, today's total, the next-level ETA and the reading's age.
// The homepage keeps these short: no ~ marks, since nearly every number here is an estimate.
function expSection(r,{label,scope,buckets,day,eta,age,ageTitle,empty='Waiting for EXP'}) {
  const section=node('div','exp-section'),bar=node('div','exp-bar'),progress=node('progress');progress.max=100;progress.value=r?.bp!=null?r.bp/100:0;progress.hidden=r?.bp==null;progress.setAttribute('aria-label',`${label} EXP progress`);
  const levelScope=`${scope}:${r?.level?.value ?? r?.estimated_exp?.level_evidence?.value ?? ''}`;
  NumberTween.set(progress,r?.bp!=null?r.bp/100:0,null,levelScope);
  bar.dataset.missing=String(!r);  // Partly unclear EXP keeps its ~ and hover note; the bar's border stays the same as every row's.
  const text=node('span','exp-label'),integer=node('span','exp-number',displayedExp(r,true));
  NumberTween.set(integer,expValue(r),v=>v==null?'—':expPrefix(r)+expText(v,true),levelScope);
  const percentage=node('span','percentage');
  NumberTween.set(percentage,r?.percentage!=null?Number(r.percentage):null,v=>v==null?empty:`[${r?.estimated_percentage?'~':''}${v.toFixed(2)}%]`,levelScope);
  text.title=expTitle(r);text.append(node('small','','EXP'),integer,percentage);
  bar.append(progress,text);
  const meta=node('div','exp-meta');
  if(buckets?.length)meta.append(dayChart(buckets));
  if(day!=null){const total=NumberTween.set(node('span','fact'),day,v=>`${expText(v)} today`,scope);total.title=`${expText(day,true)} EXP tracked in the last 24 hours`;meta.append(total);}
  if(eta){
    const title=`At the ${eta.minutes} min pace, estimated ${ageText(eta.age)}. Not a live countdown.`;
    const soon=node('span','fact eta',`Next level in ${eta.text}`),short=node('span','fact eta-short',`ETA ${eta.text}`);  // Phones show the short one; CSS adds its ↑.
    NumberTween.set(soon,eta.seconds,v=>`Next level in ${etaText(v)}`,`${scope}:eta:${eta.minutes}`);
    NumberTween.set(short,eta.seconds,v=>`ETA ${etaText(v)}`,`${scope}:eta:${eta.minutes}`);
    soon.title=short.title=title;meta.append(soon,short);
  }
  const updated=node('span','updated',age);if(ageTitle)updated.title=ageTitle;
  meta.append(updated);section.append(bar,meta);return section;
}
// Phones show the reading's age beside the score label instead of under the EXP bar; CSS draws its ◎ mark.
function scoreAge(score,ago,title) { if(!ago)return;const seen=node('small','score-age',ago);if(title)seen.title=title;score.append(seen); }
// The level badge with an indicator light in its corner: lit while online, dark otherwise.
function levelPill(text,online,label) {
  const level=node('span','level'),led=node('span','led');led.dataset.on=String(online);led.setAttribute('role','img');led.setAttribute('aria-label',label);led.title=label;
  level.append(node('small','','LV.'),node('strong','',text),led);return level;
}
// Online/offline filter, shared by Streamers and Characters until the page reloads: All, then Online only, then Offline only.
const PRESENCE={all:{label:'All',next:'online',title:'Showing everyone · click for online only'},
  online:{label:'Online',next:'offline',title:'Showing online only · click for offline only'},
  offline:{label:'Offline',next:'all',title:'Showing offline only · click to show everyone'}};
let presence='all';
// Job filter, a multiselect: each pick is 'class:Thief' (the class with its advancements) or 'job:Rogue' (exactly that job);
// a row shows when it matches any pick, and no picks shows everyone. Rows without a known job never match a pick.
// Mirrors data/jobs.json (checked by tests/test_jobs.py). Top-level picks (a class, or Beginner) show their old badge
// (web/classes/<name>.gif); an exact job shows its skill icon, as in the rows.
const JOB_CLASSES=[{"class":"Warrior","all":"All Warriors","jobs":["Swordsman","Fighter","Page","Spearman"]},
  {"class":"Magician","all":"All Magicians","jobs":["Magician","Wizard (Fire,Poison)","Wizard (Ice,Lightning)","Cleric"]},
  {"class":"Bowman","all":"All Bowmen","jobs":["Archer","Hunter","Crossbowman"]},
  {"class":"Thief","all":"All Thieves","jobs":["Rogue","Assassin","Bandit"]}];
const JOB_FILTERS=new Set(['','job:Beginner',...JOB_CLASSES.flatMap(c=>[`class:${c.class}`,...c.jobs.map(j=>`job:${j}`)])]);
let jobFilter=[],jobBoxes=[],jobAllBox=null;  // Picks in the order chosen.
function jobMatches(job,picks=jobFilter) {
  return !picks.length || picks.some(pick=>{
    const [kind,name]=pick.split(':');
    return kind==='job'?job===name:!!JOB_CLASSES.find(c=>c.class===name)?.jobs.includes(job);
  });
}
const jobLabel=pick=>{const [kind,name]=pick.split(':');return kind==='class'?JOB_CLASSES.find(c=>c.class===name).all:name;};
// Top-level picks (a class, or Beginner) show their old badge; an exact job shows its skill icon, as in the rows.
const jobBadgeSrc=pick=>{const [kind,name]=pick.split(':');return kind==='class' || name==='Beginner'?`/static/classes/${name.toLowerCase()}.gif`:jobSrc(name);};
// The menu is a <details> panel of checkboxes, so several can be ticked while it stays open.
function buildJobFilter() {
  const option=value=>{
    const row=node('label','job-option'),box=node('input'),icon=node('img');box.type='checkbox';box.value=value;jobBoxes.push(box);
    icon.src=jobBadgeSrc(value);icon.alt='';icon.loading='lazy';icon.setAttribute('width',22);icon.setAttribute('height',22);
    row.append(box,icon,node('span',null,jobLabel(value)));return row;
  };
  // "All jobs" is ticked exactly when nothing is picked; ticking it clears the picks.
  const all=node('label','job-option job-all'),spacer=node('span','job-all-spacer');jobAllBox=node('input');jobAllBox.type='checkbox';jobAllBox.value='';
  all.append(jobAllBox,spacer,node('span',null,'All jobs'));
  el('job-panel').replaceChildren(all,option('job:Beginner'),...JOB_CLASSES.map(c=>{
    const group=node('div','job-group');group.append(node('span','job-group-name',c.class),option(`class:${c.class}`),...c.jobs.map(j=>option(`job:${j}`)));return group;
  }));
}
function setJobs(picks) { jobFilter=picks;showJobFilter();renderBoard(); }
function addJob(pick) { if(pick && JOB_FILTERS.has(pick) && !jobFilter.includes(pick))setJobs([...jobFilter,pick]); }
// Count before the job selection, so other choices stay useful while filtering.
function showJobCounts(jobs) {
  for(const box of [jobAllBox,...jobBoxes]) {
    const count=box.value?jobs.filter(job=>jobMatches(job,[box.value])).length:jobs.length;
    const label=box.parentElement.lastElementChild,text=`${box.value?jobLabel(box.value):'All jobs'} (${count})`;
    if(label.textContent!==text)label.textContent=text;
  }
}
function showJobFilter() {
  for(const box of jobBoxes)box.checked=jobFilter.includes(box.value);
  jobAllBox.checked=!jobFilter.length;
  el('job-summary').textContent=jobFilter.length>1?'Multiple jobs':jobFilter.length?jobLabel(jobFilter[0]):'All jobs';
  el('job-filter-control').dataset.active=String(jobFilter.length>0);
  // Each pick's icon removes it; focus returns to the menu so keyboard users are not dropped.
  el('job-filter-icons').replaceChildren(...jobFilter.map(pick=>{
    const chip=node('button','job-chip'),icon=node('img');chip.type='button';chip.title=`Remove ${jobLabel(pick)}`;chip.setAttribute('aria-label',chip.title);
    icon.src=jobBadgeSrc(pick);icon.alt='';icon.setAttribute('width',26);icon.setAttribute('height',26);chip.append(icon);
    chip.addEventListener('click',()=>{setJobs(jobFilter.filter(p=>p!==pick));el('job-summary').focus();});
    return chip;
  }));
}
const shown=online=>presence==='all' || online===(presence==='online');
// Long lists: online rows first, under Online and Offline labels (ranks stay those of the whole list), then a page at a time.
// Pages grow with "Show more" rather than turning, so rows that move on the 4 s refresh never jump between pages.
const PAGE=50;
let pageLimit=PAGE,pageKey=null,onlineFirst=true;  // Off: one ranking for everyone, as before; a filter still labels its one group.
const grouped=()=>onlineFirst || presence!=='all';
function arrange(rows,online,grouped=true) {
  const live=grouped?rows.filter(online):[],rest=grouped?rows.filter(r=>!online(r)):rows,limit=Math.max(pageLimit,live.length);
  return {rows:[...live,...rest].slice(0,limit),live:live.length,rest:rest.length,hidden:Math.max(0,live.length+rest.length-limit),grouped};
}
// Each group's label sits on its first row (CSS draws it), also when the Online or Offline filter leaves one group.
// Ungrouped lists keep an unlabeled rule in the same place, so switching sorts and filters never moves the rows.
function divide(nodes,{live,rest,grouped}) {
  if(!grouped){if(nodes[0])nodes[0].dataset.divider='';return nodes;}
  if(live)nodes[0].dataset.divider=`Online · ${live}`;
  if(rest && nodes[live])nodes[live].dataset.divider=`Offline · ${rest}`;
  return nodes;
}
// Above the button, how many of the list's rows are on screen, as a caption and a full-width bar, so the totals never look wrong while paged.
function showMore({live,rest,hidden}) {
  el('more-row').hidden=!hidden;
  if(!hidden)return;
  const total=live+rest;el('more-count').textContent=`${total-hidden} of ${total}`;el('more-fill').style.width=`${(total-hidden)/total*100}%`;
}
// Search text matches a streamer row by its character, channel, former usernames or, failing those, the channel's other characters.
const nameText=row=>`${row?.label??''} ${(row?.search_aliases??[]).join(' ')}`.trim().toLowerCase();
const ownText=p=>`${nameText(p.character)} ${p.channel} ${(p.previous_usernames ?? []).join(' ')}`.toLowerCase();
const altMatch=(p,search)=>search && !ownText(p).includes(search)?(p.alts ?? []).find(a=>nameText(a).includes(search)):null;
function showPresence() {
  const toggle=el('presence'),{label,title}=PRESENCE[presence];toggle.dataset.presence=presence;toggle.title=title;toggle.setAttribute('aria-label',title);
  if(toggle.textContent!==label)toggle.textContent=label;
}
function rowETA(p,minutes=windowMinutes) {
  // Retain dated durations within the selected window; never turn them into a countdown.
  const saved=publicETA(p,minutes);
  return saved && saved.age>=0 && saved.age<=minutes*60 && etaText(saved.estimate)!=='—'
    ?{text:etaText(saved.estimate),seconds:saved.estimate.seconds.approximate,minutes:saved.window_minutes,age:saved.age}:null;
}
function entry({player:p,value,rank},search='') {
  const r=shownReading(p.reading,p.display_level),s=current(p),row=node('li','entry streamer-entry');row.dataset.channel=p.channel;row.dataset.rank=rank??'';row.dataset.stale=String(s.stale && faded(s.age));
  row.dataset.metric=sort;
  const badge=node('span','rank',rank??'—');badge.dataset.medal=rank!=null && rank<=3?rank:'';badge.setAttribute('aria-label',rank==null?'Not ranked yet':`Rank ${rank}`);
  const level=levelPill(levelText(p),statusText(p)==='Online',statusText(p));level.title=levelTitle(p);
  const profile=`/stream/${p.channel}`,content=rowContent(row,profile,!!p.previous_usernames?.length);
  const identity=node('div','identity'),name=fitName(node(content===row?'a':'span','character',p.character?.label ?? 'Character not selected'),p.character?.label ?? '');
  if(content===row)name.href=profile;name.title=name.textContent;
  const found=altMatch(p,search);  // The alt the search found takes the channel's line, so every row keeps one height.
  identity.append(nameLine(name,p.character?.job,content===row),found?altsNote(p,found,content===row):sourceLink(p,profile));
  const ago=r?ageText(s.age):null,seenAt=r?.timestamp?localTime(r.timestamp):'';
  const scope=`${p.channel}:${p.character?.id ?? p.character?.label}:${p.session_id ?? ''}`;
  const section=expSection(r,{label:p.character?.label ?? p.channel,scope,buckets:p.day_buckets,day:metricValue(p,'day'),eta:rowETA(p),age:ago?'Updated '+ago:'No reading yet',ageTitle:seenAt});
  content.append(badge,level,identity,section);
  if(sort==='level')value=metricValue(p,'exp_hour',5);
  const score=node('div','score');score.append(NumberTween.set(node('strong','score-value'),value,expText,`${scope}:${sort}:${windowMinutes}`),node('small','score-label',sort==='day'?'EXP · 24h':'EXP / hour'));
  score.title=sort!=='day'?rateTitle(value):value==null?'No tracked EXP in the last 24 hours':`${expText(value,true)} EXP in the last 24 hours while tracked`;
  scoreAge(score,ago,seenAt);content.append(score);return row;
}
// The channel's other character that the search found; on wide screens it links to that character's saved profile.
function altsNote(p,found,linked) {
  const note=node(linked?'a':'span','alts',`also ${found.label}${found.level!=null?` · Lv. ${found.level}`:''}`);
  if(linked)note.href=`/stream/${encodeURIComponent(p.channel)}?character=${found.id}`;
  note.title=`${sourceText(p)} also plays ${p.alts.map(a=>`${a.label}${a.level!=null?` (Lv. ${a.level})`:''}`).join(', ')}`;
  return note;
}
// Rows update in place instead of being replaced, so hover, open tooltips and selections survive the 1 s refresh.
function patch(live,fresh) {
  if(live.nodeName!==fresh.nodeName){live.replaceWith(fresh);return;}
  if(live.nodeType!==1){if(live.nodeValue!==fresh.nodeValue)live.nodeValue=fresh.nodeValue;return;}
  for(const {name} of [...live.attributes])if(!fresh.hasAttribute(name))live.removeAttribute(name);
  for(const {name,value} of fresh.attributes){
    if(name==='style'){  // CSP blocks style attributes; CSSOM updates preserve the name's fit when rows are reused.
      if(live.style.cssText!==fresh.style.cssText)live.style.cssText=fresh.style.cssText;
    }else if(live.getAttribute(name)!==value)live.setAttribute(name,value);
  }
  if(!NumberTween.copy(live,fresh))patchChildren(live,[...fresh.childNodes]);
}
function patchChildren(parent,nodes) {
  if(!parent.childNodes){parent.replaceChildren(...nodes);return;}  // The Node tests' stand-in DOM.
  nodes.forEach((n,i)=>{const live=parent.childNodes[i];if(live)patch(live,n);else parent.append(n);});
  while(parent.childNodes.length>nodes.length)parent.lastChild.remove();
}
// Phones have no hover: a finger on a row (a tap, or the start of a scroll) shows its job icon until shortly after it lifts.
// Kept by key, because the 1 s refresh patches rows and would drop a plain attribute.
let touchedRow=null,touchTimer;
const rowKey=row=>`${row.dataset.channel}:${row.dataset.character ?? ''}`;
function touchMark(row) { if(touchedRow===rowKey(row))row.dataset.touched='';return row; }
function touchRow(row) {
  clearTimeout(touchTimer);for(const live of el('entries').children)delete live.dataset.touched;
  touchedRow=row?rowKey(row):null;if(row)row.dataset.touched='';
}
// Long names shrink to fit their column (down to 13px, then wrap in CSS) instead of being cut off. --fit is 22 / the name's width at
// 22px, measured from the font once per name without laying out the page; CSS fits it to any column width, so a refresh
// or a resize costs nothing.
const NAME_FONT='600 22px Fredoka, Nunito, "Trebuchet MS", system-ui, sans-serif',nameFits=new Map();let nameContext=null;
function fitName(n,label) {
  if(!nameFits.has(label)){
    if(!document.fonts?.check?.(NAME_FONT))return n;  // Until the display font arrives (the list re-renders then), long names wrap.
    nameContext??=document.createElement('canvas').getContext('2d');nameContext.font=NAME_FONT;nameContext.letterSpacing='-0.2px';
    nameFits.set(label,(22/nameContext.measureText(label).width).toFixed(4));
  }
  n.style.setProperty('--fit',nameFits.get(label));return n;
}
document.fonts?.load?.(NAME_FONT).then(()=>{if(view==='board' && data)renderBoard();},()=>{});

function renderBoard() {
  const characters=shownMode==='characters';
  const key=JSON.stringify([shownMode,el('character-filter').value.trim().toLowerCase(),presence,jobFilter]);
  if(pageKey!==null && key!==pageKey)pageLimit=PAGE;pageKey=key;
  el('board-count').dataset.loading=String(!failed && (!data || !!data.warming?.length));
  document.querySelectorAll('[data-mode]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.mode===boardMode)));
  el('entries').setAttribute('aria-busy',String(boardMode!==shownMode));  // The other list is on its way.
  el('streamer-metrics').hidden=characters;el('streamer-windows').hidden=characters || sort!=='exp_hour';el('character-sort-control').hidden=!characters;
  el('connection').textContent=failed?'Reconnecting':'';  // CSS animates the dots; the numbers shown are the last known.
  showPresence();
  const first=el('online-first');first.hidden=characters && characterSort==='name';first.setAttribute('aria-pressed',String(onlineFirst));
  first.title=onlineFirst?'Online sort on: online players first · click to rank everyone together':'Online sort off: everyone ranked together · click to list online players first';
  if(characters){renderCharacters();return;}
  const search=el('character-filter').value.trim().toLowerCase();
  const all=data?.players ?? [],matching=all.filter(p=>shown(statusText(p)==='Online') && (ownText(p).includes(search) || altMatch(p,search)));
  showJobCounts(matching.map(p=>p.character?.job));
  const ranks=ranked(matching.filter(p=>jobMatches(p.character?.job)),sort),page=arrange(ranks,({player})=>statusText(player)==='Online',grouped()),rows=page.rows;
  const focus=document.activeElement?.closest?.('#entries a')?.getAttribute('href');
  patchChildren(el('entries'),divide(rows.map(r=>entry(r,search)),page).map(touchMark));showMore(page);
  if(focus) [...el('entries').querySelectorAll('a')].find(a=>a.getAttribute('href')===focus)?.focus({preventScroll:true});
  el('empty').hidden=rows.length>0 || !data;
  el('empty').textContent=search?'No streamers match your search.':jobFilter.length && all.length?'No streamers with these jobs.':all.length?`No ${presence} players right now.`:'No players are being tracked yet.';
  el('board-count').textContent=data?`${ranks.length<all.length?`${ranks.length} of `:''}${all.length} player${all.length===1?'':'s'}${data.warming?.length?` · ${data.warming.length} more loading`:''}`:failed?'Tracker unavailable':'Loading players…';
  el('ranking-count').textContent='';el('ranking-note').textContent='';
  document.querySelectorAll('[data-sort]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.sort===sort)));
  // Only EXP / hour ranks by the short time window, so the window buttons are shown only then.
  document.querySelectorAll('[data-window]').forEach(button=>button.setAttribute('aria-pressed',String(Number(button.dataset.window)===windowMinutes)));
}
function renderCharacters() {
  const search=el('character-filter').value.trim().toLowerCase(),order=characterSort;
  document.querySelectorAll('[data-character-sort]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.characterSort===order)));
  const all=data?.characters ?? [],matching=all.filter(r=>shown(!!r.online) && `${nameText(r)} ${r.channel} ${(r.previous_usernames ?? []).join(' ')}`.toLowerCase().includes(search));
  showJobCounts(matching.map(r=>r.job));
  const filtered=matching.filter(r=>jobMatches(r.job));
  filtered.sort((a,b)=>(order==='level'?(levelOrder(b,b.level) ?? -1)-(levelOrder(a,a.level) ?? -1):order==='name'?a.label.localeCompare(b.label):
    (Date.parse(b.reading?.timestamp) || 0)-(Date.parse(a.reading?.timestamp) || 0)) || a.channel.localeCompare(b.channel) || a.id-b.id);
  const page=arrange(filtered.map((r,index)=>({...r,rank:index+1})),r=>!!r.online,order!=='name' && grouped()),rows=page.rows;
  const focus=document.activeElement?.closest?.('#entries a')?.getAttribute('href');
  const now=data?.served_at?Date.parse(data.served_at)+(performance.now()-receivedAt):Date.now();
  patchChildren(el('entries'),divide(rows.map(r=>{
    const row=node('li','entry character-entry');row.dataset.channel=r.channel;row.dataset.character=r.id;row.dataset.rank=order==='level'?r.rank:'';
    const badge=node('span','rank',r.rank);badge.dataset.medal=order==='level' && r.rank<=3?r.rank:'';badge.setAttribute('aria-label',`Rank ${r.rank}`);
    const level=levelPill(r.level ?? '—',!!r.online,r.online?'Online':r.current?'Offline':'Not currently tracked');
    const profile=`/stream/${encodeURIComponent(r.channel)}${r.current?'':`?character=${r.id}`}`,content=rowContent(row,profile,!!r.previous_usernames?.length);
    const identity=node('div','identity'),link=fitName(node(content===row?'a':'span','character',r.label),r.label);
    if(content===row)link.href=profile;  // The plain profile shows the current character.
    identity.append(nameLine(link,r.job,content===row),sourceLink({...r,source_kind:r.source_kind ?? 'twitch'},profile));
    // The refresher's saved summary: undefined until it is built, null reading if nothing was ever read.
    const at=r.reading?.timestamp ?? r.last_seen_at,ago=at?ageText(Math.max(0,(now-Date.parse(at))/1000)):null;
    const section=expSection(shownReading(r.reading,r.display_level) ?? null,{label:r.label,scope:`${r.channel}:${r.id}`,buckets:r.day_buckets,day:r.day,eta:rowETA(r,5),empty:r.reading===undefined?'Loading EXP…':'No saved EXP',
      age:ago?`Updated ${ago}`:'Not seen yet',ageTitle:at?localTime(at):''});
    const value=metricValue(r,'exp_hour',5),score=node('div','score');
    score.append(NumberTween.set(node('strong','score-value'),value,expText,`${r.channel}:${r.id}:rate`),node('small','score-label','EXP / hour'));score.title=rateTitle(value);scoreAge(score,ago,at?localTime(at):'');
    content.append(level,identity,section,badge,score);return row;
  }),page).map(touchMark));showMore(page);
  if(focus)[...el('entries').querySelectorAll('a')].find(a=>a.getAttribute('href')===focus)?.focus({preventScroll:true});
  el('empty').hidden=rows.length>0 || !data;
  el('empty').textContent=search?'No characters match your search.':jobFilter.length && all.length?'No characters with these jobs.':all.length?`No ${presence} characters right now.`:'No saved characters yet.';
  el('board-count').textContent=data?`${filtered.length<all.length?`${filtered.length} of `:''}${all.length} character${all.length===1?'':'s'}${data.warming?.length?` · ${data.warming.length} more loading`:''}`:failed?'Tracker unavailable':'Loading characters…';
  el('ranking-note').textContent='';el('ranking-count').textContent='';  // The header count covers search and filter results.
}
function selectBoard(mode,historyMode='push') {
  if(!['streamers','characters'].includes(mode) || mode===boardMode)return;
  boardMode=mode;
  if(historyMode!=='none'){
    const url=new URL(location.href);if(mode==='characters')url.searchParams.set('mode',mode);else url.searchParams.delete('mode');
    history.pushState(null,'',url);
  }
  renderBoard();  // Only the pressed button changes; the current list stays until the other arrives (see poll).
  if(activeController)activeController.abort();else poll();
}
function renderPlayer() {
  if(view==='player')syncDailyHistory();
  const p=data?.player,r=p?.reading;
  numberScope=`${channel}:${p?.character?.id ?? p?.character?.label ?? viewCharacter ?? ''}:${p?.session_id ?? ''}`;
  // The chart opens on 1 min bars over the last hour while EXP is being read (46% of profile views, 2026-12-03), else on
  // 30 min bars over 24h, since the hour ends now and would be empty. When only the % is read, EXP moves in 0.01% steps:
  // where a minute's bar holds fewer than 5 (Lv. 91-92 held 1-2 on 2026-12-03, Lv. 69-85 held 9-21), 1 min bars look like a
  // picket fence, so 5 min bars open instead, or 24h once 8 of the 48 bars hold EXP (4 h; streams last a median 4.3 h),
  // and the overlay builder preselects Pace for its EXP chart. The chart always opens on bars: the small view beside it
  // shows Pace. Decided once per visit; a pressed interval wins.
  if(view==='player' && p && !bucketDecided){
    bucketDecided=true;
    const tracked=rollingData && rollingData.character_id===p.character?.id?rollingData:null;
    const filled=(tracked?.buckets ?? []).filter(b=>b.chart_value?.approximate>0).length;
    const live=Date.parse(data.served_at)-Date.parse(r?.timestamp)<=600000,smooth=r?.exp!=null || stepsPerMinute(p,tracked)>=5;
    bucketSeconds=!live?1800:smooth?60:filled>=8?1800:300;
    syncBuilder?.(live && !smooth && r?.percentage!=null);
  }
  if(view==='player') {
    const uptime=streamUptime(p),label=uptime?`Live for ${uptime}`:'';
    el('stream-uptime').hidden=!uptime;
    el('stream-uptime-text').textContent=uptime ?? '';
    el('stream-uptime').setAttribute('aria-label',label);
    el('stream-uptime').title=uptime?`${p.twitch.source==='synthetic_demo'?'Simulated broadcast · ':''}${label} · Started ${localTime(p.twitch.started_at)}`:'';
  }
  if(!p) {
    if(warming || view==='overlay' && viewCharacter && failed) {
      // Warming can mean ownership changed: never retain another character's display.
      for(const id of ['level','exp','percentage','movement','rate','pp-rate','eta','age','tracked-exp','tracked-note','early-value','eta-note','segment-note','history-note','window-rate']) {
        const target=el(id);if(target){amount(id,null);target.title='';}
      }
      el('level').textContent='Lv. —';el('progress').hidden=true;NumberTween.set(el('progress'),0,null,numberScope);
      if(view==='overlay'){
        el('general-chart').replaceChildren();el('overlay-chart').replaceChildren();el('hour-total').textContent='—';
        document.querySelectorAll('[data-rate-window]').forEach(n=>NumberTween.set(n,null,expText,numberScope));
      }
      for(const id of ['player-name','player-source','streamer','character'])if(el(id)){el(id).textContent=channel;el(id).title='';}
      if(el('player-job'))el('player-job').hidden=true;
      if(!data?.summary?.day_buckets)el('history-chart')?.replaceChildren();if(el('level-event'))el('level-event').hidden=true;
      // A chosen saved character keeps its roster name, level and last sighting while its history loads.
      const chosen=view==='player' && roster.find(r=>viewCharacter?String(r.id)===viewCharacter:r.current);
      if(chosen){el('player-name').textContent=chosen.label;el('level').textContent=`Lv. ${chosen.level ?? '—'}`;
        if(chosen.last_seen_at)el('age').textContent=`Updated ${ageText(Math.max(0,(Date.now()-Date.parse(chosen.last_seen_at))/1000))}`;}
      const saved=chosen && String(data?.summary?.character_id)===String(chosen.id)?data.summary:null,reading=shownReading(saved?.reading,saved?.display_level);
      if(reading) {
        const bp=reading.bp ?? (reading.percentage!=null?Math.round(Number(reading.percentage)*100):null);
        el('progress').hidden=bp==null;NumberTween.set(el('progress'),bp==null?0:bp/100,null,`${numberScope}:${reading.level?.value}`);
        amount('exp',expValue(reading),v=>expPrefix(reading)+expText(v,true)+' EXP',`exp:${reading.level?.value}`);el('exp').title=expTitle(reading);
        el('percentage').textContent=percentageText(reading);
        el('age').textContent=`Updated ${ageText(Math.max(0,(Date.now()-Date.parse(reading.timestamp))/1000))}`;el('age').title=localTime(reading.timestamp);
      }
      if(saved?.day!=null) {
        amount('tracked-exp',saved.day);
        el('tracked-note').textContent='Saved · preparing history';
      }
      hideTip();
    }
    el('status').textContent=warming?'Preparing saved history…':failed?'Tracker unavailable':'Waiting for EXP';return;
  }
  const s=current(p),pace=publicPace(p),m=pace?.estimates ?? (p.recent_windows?null:s.metrics),last=lastSeenReading(p);
  if(view==='overlay') { el('overlay-job').textContent=p.character?.job ?? '';el('streamer').textContent=p.channel;el('character').textContent=p.character?.label ?? p.channel;el('character').title=el('character').textContent;el('streamer').title=sourceText(p);el('card').dataset.stale=String((s.stale||failed) && faded(s.age));el('card').dataset.recovered=String(['grammar_recovered','conditional_symbol'].includes(r?.evidence)); }
  else {
    el('player-name').textContent=p.character?.label ?? p.channel;el('player-source').textContent=p.channel;
    // A character restarted under the same name (opted-in resets): a restart icon and how often, beside the name.
    // The page's own tooltip (hover, focus or tap), wired once; later renders only change its text.
    const resets=p.character?.resets,mark=el('player-resets');
    if(mark) {
      mark.hidden=!resets;
      if(resets) {
        const count=node('span','');count.textContent=String(resets.count);
        mark.replaceChildren(PIP_ICON('M13 8a5 5 0 1 1-1.5-3.55M12 1.6v3.2H8.8'),count);
        const last=resets.events.at(-1),text=`Restarted ${resets.count===1?'once':`${resets.count} times`}\nLast: ${dayLabel(new Date(last.received_at))}, from Lv. ${last.from_level}`;
        if(mark.dataset.tipKey)Object.assign(mark.dataset,{tipText:text}),mark.setAttribute('aria-label',text);else inspect(mark,'resets',text);
      }
    }
    // Each job shows its skill icon from web/jobs (slug of the job name); the name stays readable for assistive tech and tooltips.
    const job=p.character?.job;el('player-job').hidden=!job;el('player-job').title=job ?? '';el('player-job-name').textContent=job ?? '';
    if(job)el('player-job-icon').src=jobSrc(job);
    // Video and demo sources have no channel page, so they link to Twitch itself.
    el('twitch-link').href=p.source_kind==='twitch'?`https://www.twitch.tv/${encodeURIComponent(p.channel)}`:'https://www.twitch.tv/';
    el('twitch-link').title=p.source_kind==='twitch'?`Watch ${p.channel} on Twitch`:'Open Twitch';
    const previous=el('previous-username');
    if(previous){
      previous.hidden=!p.previous_usernames?.length;
      previous.dataset.previousUsernames=JSON.stringify(p.previous_usernames ?? []);
    }
  }
  el('level').textContent=`Lv. ${levelText(p)}`;el('level').title=levelTitle(p);
  el('level').dataset.lastKnown=String(lastKnown(p));
  el('level').dataset.inferred=String(!!levelTransition(p) || !!LEVEL_SOURCES[displayLevel(p)?.status]);
  const shown=shownReading(r ?? (s.stale?last:null),p.display_level);
  const shownBp=shown?.bp ?? (shown?.percentage!=null?Math.round(Number(shown.percentage)*100):null);
  const levelScope=displayLevel(p)?.value ?? shown?.level?.value;
  NumberTween.set(el('progress'),shownBp!=null?shownBp/100:0,null,`${numberScope}:${levelScope}`);
  el('progress').hidden=shownBp==null;
  amount('exp',expValue(shown),v=>expPrefix(shown)+expText(v,true)+(view==='player'?' EXP':''),`exp:${levelScope}`);el('exp').title=expTitle(shown);
  amount('percentage',shown?.percentage!=null?Number(shown.percentage):null,v=>`${shown?.estimated_percentage?'~':''}${v.toFixed(2)}%`,`percentage:${levelScope}`);el('percentage').title='';
  el('status').textContent=statusText(p);el('status').dataset.online=String(statusText(p)==='Online');
  // Skip "Updated …" when the status already says how long ago, e.g. "Not currently tracked · updated 13m ago".
  const lastAge=p.last_seen?.age_seconds==null?s.age:p.last_seen.age_seconds+(performance.now()-receivedAt)/1000;
  el('age').textContent=/\bago\b/.test(el('status').textContent)?'':shown && s.stale?`Updated ${ageText(lastAge)}`:r?`Updated ${ageText(s.age)}`:'';el('age').title=shown?.timestamp?localTime(shown.timestamp):'';
  if(view==='overlay' && inactiveView())el('age').textContent=r?`Updated ${ageText(s.age)}`:'No saved reading';
  const observed=observedWindow(p);
  let movement=observed?.difference_percentage_points ?? null;
  if(movement==null && !p.recent_windows && !p.tracked_status)
    movement=view==='overlay'?(p.segment?.readings>=2?p.segment.difference_percentage_points:null):selectedWindow(p)?.eligible?selectedWindow(p).difference_percentage_points:null;
  const summary=observed ?? (movement!=null?{difference_percentage_points:movement}:null);
  const gain=(observed || !s.stale && !failed)?summary?.estimated_exp?.value.approximate ?? (movement!=null?Number(movement):null):null;
  amount('movement',gain,(v,full)=>summary?.estimated_exp?`+${expText(v,full)}`:`+${v.toFixed(2)}%`,`movement:${windowMinutes}:${summary?.estimated_exp?'exp':'percent'}`);
  el('movement').dataset.paused=String(!!observed && (observed.paused || s.stale || failed) && faded(s.age));
  el('movement').title=observed?`${el('movement').dataset.fullNumber}${summary?.estimated_exp?' EXP':''}${movement!=null?` (+${movement}% of level)`:''} gained between the first and last update in this time.`:windowNote(p);
  amount('rate',m?.exp_per_hour?.value.approximate ?? null,expText,`rate:${windowMinutes}:exp`);el('rate').title=(view==='overlay' && earlyText(p)?earlyText(p)+'. ':'')+rateTitle(m?.exp_per_hour);
  let ppHour=percentPerHour(m);
  amount('pp-rate',ppHour,v=>v.toFixed(2),`pp-rate:${windowMinutes}`);
  el('pp-rate').title='Estimated level % per hour.';
  const savedETA=publicETA(p),eta=p.recent_windows?savedETA?.estimate:m?.eta;
  // What the level planner starts from (static/local/level-plan.js): the shown reading and the rate.
  plannerState={level:displayLevel(p)?.value ?? null,exp:shown?.exp!=null && shown.exp!==''?Number(shown.exp):null,bp:shownBp,rate:m?.exp_per_hour?.value.approximate ?? savedETA?.rate?.approximate ?? null,pph:m?.percentage_per_hour?.value.approximate ?? null,
    tracked:rollingData && rollingData.character_id===p.character?.id?rollingData.coverage_seconds?.approximate ?? null:null};
  amount('eta',eta?.seconds?.approximate ?? null,etaText,`eta:${windowMinutes}:${levelScope}`);el('eta').title=eta?`${etaText(eta)} to the next level at ${savedETA?`the ${savedETA.window_minutes} min pace${Date.parse(savedETA.estimated_at)?`, estimated ${localTime(savedETA.estimated_at)}`:''}`:'the recent pace'}. Not a live countdown.`:'Needs recent EXP gains';
  if(view==='overlay')el('eta').textContent=etaText(eta);
  if(view==='overlay') for(const id of ['exp','movement','rate','pp-rate','eta']) el(id).dataset.size=el(id).textContent.length>(id==='exp'?16:8)?'long':'normal';
  el('rate').dataset.paused=String(!!pace && !pace.active && faded(pace.age));
  if(pace)el('rate').title=`${pace.label} · ${rateTitle(m?.exp_per_hour ?? m?.percentage_per_hour)}`;
  if(view==='overlay') {
    if(el('eta').clientWidth>0 && el('eta').scrollWidth>el('eta').clientWidth+1){el('eta').dataset.numberFormat='compact';el('eta').textContent=etaText(eta,true);}
    if(pace && !pace.active && !failed && !p.twitch && !levelTransition(p) && !p.percentage_state?.pending_since && !['capture_finished','capture_interrupted','historical_session','stopped','coordinator_stopped'].includes(p.activity?.state))el('status').textContent=`Last estimate ${ageText(pace.age)}`;
    el('rate-label').textContent=pace && !pace.active?'Last EXP / hour':'EXP / hour';
    for(const n of document.querySelectorAll('[data-rate-window]')) {
      const windowPace=publicPace(p,Number(n.dataset.rateWindow)),rate=windowPace?.estimates.exp_per_hour;
      NumberTween.set(n,rate?.value.approximate ?? null,expText,`${numberScope}:rate:${n.dataset.rateWindow}`);n.dataset.paused=String(!!windowPace && !windowPace.active && faded(windowPace.age));
    }
    OverlayStats.render(overlayStatsOptions, (metric, minutes) => {
      const lookback=Number(minutes), maxAge=lookback*60;
      if(metric==='eta'){
        const saved=publicETA(p,lookback);
        return {value:saved && saved.age<maxAge?saved.estimate?.seconds?.approximate ?? null:null,format:etaText};
      }
      const pace=publicPace(p,lookback), estimates=pace && pace.age<maxAge?pace.estimates:null;
      if(metric==='rate')return {value:estimates?.exp_per_hour?.value.approximate ?? null,format:expText};
      if(metric==='percent')return {value:percentPerHour(estimates),format:v=>v==null?'—':v.toFixed(2)+'%'};
      const total=p.tracked_windows?.[minutes];
      return {value:total?.available?total.gain?.approximate ?? null:null,format:expText};
    },`${numberScope}:${levelScope}`);
    if(document.body.dataset.layout==='card')drawHourChart(el('general-chart'),Number(document.body.dataset.interval),Number(document.body.dataset.range)*60);
    else if(document.body.dataset.layout==='chart' && document.body.dataset.plot==='pace')drawOverlayPace(el('overlay-chart'),Number(document.body.dataset.pacerange)*60,Number(document.body.dataset.pacewindow)*60);
    else if(document.body.dataset.layout==='chart')drawHourChart(el('overlay-chart'),Number(document.body.dataset.interval),Number(document.body.dataset.range)*60);
  }
  if(view==='player') {
    const rolling=rollingData?.character_id===p.character?.id?rollingData:null;
    amount('tracked-exp',rolling?.tracked_exp?.approximate ?? null);
    el('tracked-exp').title=rolling?`${el('tracked-exp').dataset.fullNumber} EXP gained in the last 24 hours while tracked.`:'';
    const rollingAge=(performance.now()-rollingReceived)/1000;
    el('tracked-note').textContent=rollingFailed?(rolling?`Saved · updated ${ageText(rollingAge)}`:'History unavailable'):rolling?.status==='history_limit'?'History unavailable':rolling?(rolling.tracked_exp?`${spanText(rolling.coverage_seconds.approximate)} tracked`:'Not enough data'):'Loading history';
    const early=p.early_pace,text=earlyText(p);
    el('early-value').textContent=pace?(pace.label==='Recent pace' && ppHour!=null?'':pace.label):text ?? (early?.segment?'Paused':'Calculating…');
    el('rate-label').textContent=m?.exp_per_hour?'EXP / hour':'% / hour';
    if(!m?.exp_per_hour && m?.percentage_per_hour)amount('rate',m.percentage_per_hour.value.approximate,v=>v.toFixed(2)+'%',`rate:${windowMinutes}:percent`);
    // No current pace, but an ETA kept from the last time they were seen: the EXP / hour that ETA was estimated at.
    const lastRate=!m?.exp_per_hour && !m?.percentage_per_hour && savedETA?.rate?.approximate?savedETA:null;
    if(lastRate) {
      amount('rate',lastRate.rate.approximate,expText,`rate:${windowMinutes}:exp`);
      el('rate-label').textContent='Last EXP / hour';el('rate').dataset.paused='true';
      // The saved rate has no requirement with it; this level's comes from the EXP table the site already ships.
      if(!levelNeeds)loadExpTable().then(t=>{levelNeeds=t?.to_next ?? null;});
      const need=levelNeeds?.[displayLevel(p)?.value];ppHour=need?100*lastRate.rate.approximate/need:null;
      if(ppHour!=null)amount('pp-rate',ppHour,v=>v.toFixed(2),`pp-rate:${windowMinutes}`);
      el('early-value').textContent=`Last seen ${ageText((lastRate.rate_age_seconds ?? lastRate.age)+(performance.now()-receivedAt)/1000)}`;
    }
    el('movement-label').textContent=`${observed?.historical || s.stale && ['completed','interrupted'].includes(p.capture_lifecycle)?'Saved':'Last'} ${windowMinutes} min`;
    el('segment-note').textContent=windowNote(p);
    el('window-rate').textContent=selectedWindow(p)?.eligible && s.metrics?.exp_per_hour?`${expText(s.metrics.exp_per_hour.value.approximate)}`:observed?(s.stale || failed || observed.paused?'Paused':`Needs a full ${windowMinutes} min`):'Calculating…';
    if(selectedWindow(p)?.eligible && s.metrics?.exp_per_hour)amount('window-rate',s.metrics.exp_per_hour.value.approximate,expText,`window-rate:${windowMinutes}`);
    else {NumberTween.clear(el('window-rate'));delete el('window-rate').dataset.fullNumber;delete el('window-rate').dataset.compactNumber;}
    el('window-rate-label').textContent=`${windowMinutes} min EXP / hour`;
    el('pp-stat').hidden=ppHour==null || !m?.exp_per_hour && !lastRate;
    el('eta-stat').hidden=false;
    el('eta-note').textContent=savedETA?(savedETA.historical?`Estimated ${ageText(savedETA.age)} · ${savedETA.window_minutes} min pace`:savedETA.tentative?'Early estimate':`At ${savedETA.window_minutes} min pace`):eta?`At ${windowMinutes} min pace`:'Needs recent EXP gains';
    document.querySelectorAll('[data-window]').forEach(button=>button.setAttribute('aria-pressed',String(Number(button.dataset.window)===windowMinutes)));
    fitAmounts();
  }
}
// An interval longer than about two capture cycles (readings are 20 s apart) spans a capture gap or restart. Its EXP
// is left out of the 1 and 5 min bars, so the gap shows as blank instead of one tall bar; totals and rates keep it.
const CHART_GAP_MS=45000;
// How many 0.01% steps a typical minute of the last hour gained: the median filled 1 min bar, or the cards' recent pace
// while fewer than 5 bars are filled. Infinity when the level's requirement is unknown or nothing was gained yet.
function stepsPerMinute(p,tracked) {
  const step=p.reading?.estimated_exp?.requirement?.to_next/10000;
  if(!(step>0))return Infinity;
  const rows=(tracked?.chart_intervals ?? []).map(g=>({gain:g,connect_previous:true}));
  const bars=(bucketHistory(rows,Date.parse(tracked?.as_of),60,3600)?.bins ?? []).map(b=>b.value).filter(v=>v>0).sort((a,b)=>a-b);
  const perMinute=bars.length>=5?bars[bars.length>>1]:p.responsive_pace?.estimates?.exp_per_hour?.value?.approximate/60;
  return perMinute>0?perMinute/step:Infinity;
}
function bucketHistory(history,anchor,seconds,rangeSeconds=null) {
  const range=rangeSeconds ?? ({60:1800,300:7200,1800:86400})[seconds];
  if(!range || !Number.isFinite(anchor))return null;
  const step=seconds*1000,end=rangeSeconds==null?Math.ceil(anchor/step)*step:anchor,start=end-range*1000;
  const bins=Array.from({length:range/seconds},(_,i)=>({start:start+i*step,end:start+(i+1)*step,value:null,covered:0,intervals:0}));
  let previousEnd=-Infinity;
  for(const row of history) {
    const g=row.gain,a=Date.parse(g?.start),b=Date.parse(g?.end),amount=g?.value?.approximate;
    const rolling=g?.policy==='public_endpoint_window_v2';
    if(!row.connect_previous || !Number.isFinite(a) || !Number.isFinite(b) || b<=a || b-a>CHART_GAP_MS || a<previousEnd || (rolling?b<start || b-a>range*1000:a<start) || b>anchor || !Number.isFinite(amount) || amount<0 && g.policy!=='public_endpoint_window_v1')continue;
    previousEnd=b;
    if(rolling || g.policy==='public_endpoint_window_v1') {
      const bin=bins[Math.min(bins.length-1,Math.floor((b-start)/step))];
      bin.value=(bin.value ?? 0)+amount;bin.covered=Math.min(seconds,bin.covered+(b-a)/1000);bin.intervals++;bin.gap=true;
      continue;
    }
    for(const bin of bins) {
      const overlap=Math.max(0,Math.min(b,bin.end,anchor)-Math.max(a,bin.start));
      if(!overlap)continue;
      // Visualization only: uniform allocation within an eligible captured interval.
      // Intervals crossing missing samples never arrive here from the server.
      bin.value=(bin.value ?? 0)+amount*overlap/(b-a);
      bin.covered+=overlap/1000;bin.intervals++;
      bin.gap ||= g.kind==='endpoint_supported';
    }
  }
  for(const bin of bins)bin.state=bin.value==null?'missing':bin.covered<seconds-.01 || bin.gap?'partial':'covered';
  return {start,end,bins,range,seconds};
}
function chartBucketValue(bucket) { return (bucket.chart_value===undefined?bucket.value:bucket.chart_value)?.approximate ?? null; }
function drawExpHistory() {
  const svg=el('history-chart');svg.replaceChildren();
  delete svg.dataset.start;delete svg.dataset.end;
  const rolling=rollingData?.character_id===data?.player?.character?.id?rollingData:null;
  const intervals=currentLevelOnly?rolling?.current_level_chart_intervals ?? rolling?.chart_intervals:rolling?.chart_intervals;
  const history=intervals?intervals.map(g=>({gain:g,connect_previous:true,level:{value:g.level}})):data?.history ?? [],level=rolling?.current_level ?? displayLevel(data?.player ?? {})?.value;
  const rows=currentLevelOnly?history.filter(p=>p.level.value===level):history,anchor=Date.parse(rolling?.as_of ?? data?.player?.recent_windows?.[String(windowMinutes)]?.end ?? data?.player?.latest_attempt_at ?? history.at(-1)?.timestamp);
  const saved=!data?.player && data?.summary?.character_id===Number(viewCharacter ?? roster.find(r=>r.current)?.id)?data.summary:null;
  const savedEnd=Date.parse(saved?.as_of);
  const chart=bucketSeconds===1800 && saved?.day_buckets?.length===48 && Number.isFinite(savedEnd) && !currentLevelOnly?{
    start:savedEnd-86400000,end:savedEnd,seconds:1800,range:86400,
    bins:saved.day_buckets.map((value,i)=>({start:savedEnd-(48-i)*1800000,end:savedEnd-(47-i)*1800000,value,state:value==null?'missing':'saved'}))
  }:bucketSeconds===1800 && rolling?{
    start:Date.parse(rolling.start),end:Date.parse(rolling.end),seconds:1800,range:86400,
    bins:rolling.buckets.map(b=>({...b,start:Date.parse(b.start),end:Date.parse(b.end),value:chartBucketValue(b),state:chartBucketValue(b)==null?'missing':b.state,covered:b.covered.approximate}))
  }:bucketHistory(bucketSeconds===1800?[]:rows,bucketSeconds===1800?Date.parse(data?.served_at):anchor,bucketSeconds,bucketSeconds===1800?null:chartWindow*60);
  if(!chart || !Number.isFinite(chart.start) || !Number.isFinite(chart.end)){el('history-note').textContent='';return;}
  if(bucketSeconds===1800 && longChartWindow===720){chart.bins=chart.bins.slice(-24);chart.range=43200;chart.start=chart.end-43200000;}
  const width=Math.max(300,svg.clientWidth||960),plotWidth=width-72;
  // Starts at y=20: nothing is drawn above the bars' hover area (y=25), and 230 tall matches the CSS box, so it is not shrunk.
  svg.setAttribute('viewBox',`0 20 ${width} 230`);svg.setAttribute('aria-label','EXP gained over time; dashes mean no data');
  svg.dataset.start=new Date(chart.start).toISOString();svg.dataset.end=new Date(chart.end).toISOString();
  const values=chart.bins.map(b=>b.value ?? 0),bottom=Math.min(0,...values);
  const {top,ticks:axisTicks}=ExpBars.axis(bottom,Math.max(0,...values),4),yValue=v=>200-(v-bottom)/(top-bottom)*168;
  const x=t=>60+(t-chart.start)/(chart.end-chart.start)*plotWidth;
  function shape(tag,attrs,title){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(title)n.append(node('title','',title));svg.append(n);return n;}
  for(const value of axisTicks){
    const y=yValue(value);
    shape('line',{x1:60,x2:width-12,y1:y,y2:y,class:'chart-grid'});
    shape('text',{x:50,y:y+4,'text-anchor':'end'}).textContent=ExpBars.axisLabel(value,expText);
  }
  for(const bin of chart.bins){
    const left=x(bin.start)+2,w=Math.max(2,x(bin.end)-x(bin.start)-4),height=bin.value==null?0:Math.max(2,Math.abs(yValue(bin.value)-yValue(0)));
    shape('rect',{x:left,y:bin.state==='missing'?205:Math.min(yValue(bin.value),yValue(0)),width:w,height:bin.state==='missing'?2:height,rx:2,
      class:bin.state==='missing'?'exp-column missing':'exp-column'});
    inspect(shape('rect',{x:left,y:25,width:w,height:183,fill:'transparent',class:'bar-hit'}),`bar:${bin.start}:${bin.end}`,
      `${localTime(bin.start)}\n${bin.value==null?'No data (not zero EXP)':`${expText(bin.value,true)} EXP`}`);
  }
  const ticks=width<600?3:5;
  for(let i=0;i<ticks;i++){
    const tick=new Date(chart.start+(chart.end-chart.start)*i/(ticks-1)).toISOString();
    const attrs={x:60+plotWidth*i/(ticks-1),'text-anchor':i===0?'start':i===ticks-1?'end':'middle'};
    shape('text',{...attrs,y:232}).textContent=clockMinutes.format(new Date(tick));
    if(chart.range>=43200)shape('text',{...attrs,y:248}).textContent=dayLabel(new Date(tick));
  }
  const count=chart.bins.filter(b=>b.value!=null).length;
  el('history-note').textContent=`${chart.seconds/60} min per bar · last ${chart.range<3600?chart.range/60+' min':chart.range/3600+' hours'} · times in ${zoneLabel()}${count?'':' · no data in this period'}`;
  el('history-note').title='The 24h view always includes all levels.';
}
// The EXP chart overlay's Pace graph: the profile's Pace line over the last range seconds, with the bars' axis.
function drawOverlayPace(svg,range=7200,window=600) {
  const source=paceSource(data?.tracked_history);
  // The overlay renders every second; rebuild only when a reading, the range, the step or the size changed (colours are CSS).
  const key=[source.rows.length,source.latest,Math.floor(source.anchor/(range<=900?20000:60000)),range,window,svg.clientWidth,svg.clientHeight].join('|');
  if(key===svg.dataset.paceKey && svg.children.length)return;
  svg.dataset.paceKey=key;svg.replaceChildren();
  const series=paceSeries(source.rows,source.anchor,window,range,source.horizon),span=paceSpan(series,range/60,window/60)*60;
  const start=series?series.end-span*1000:0,points=series?.points.filter(p=>p.time>=start) ?? [];
  el('hour-total').textContent=points.length?`${expText(points.at(-1).value)} / h`:'—';
  const minutes=span/60,caption=`EXP / hour · last ${({60:'hour',120:'2 hours'})[minutes] ?? paceSpanText(minutes)}`;  // As the span grows.
  el('hour-caption').textContent=caption;svg.setAttribute('aria-label',caption);
  if(points.length<2)return;
  const width=svg.clientWidth || 462,height=svg.clientHeight || 90,left=38,top=15,bottom=height-15;
  const scale=ExpBars.axis(0,Math.max(...points.map(p=>p.value)),3);
  // The line stops 6 px short of the right edge so its round end and the latest-point dot aren't clipped.
  const x=t=>left+(t-start)/(span*1000)*(width-left-6),y=v=>bottom-Math.max(0,v)/scale.top*(bottom-top);
  const shape=(tag,attrs)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);svg.append(n);return n;};
  svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
  for(const value of scale.ticks.slice(1).reverse()){
    shape('line',{x1:left,x2:width,y1:y(value),y2:y(value),class:'grid'});
    shape('text',{x:left-5,y:y(value)+3,'text-anchor':'end',class:'axis'}).textContent=ExpBars.axisLabel(value,expText);
  }
  paceShapes(svg,shape,points.map(p=>[x(p.time),y(p.value)]),bottom,'pace-fill-overlay',source.latest);
  shape('text',{x:left,y:height-4,'text-anchor':'start',class:'axis pace-time'}).textContent=`${paceSpanText(span/60)} ago`;
  shape('text',{x:width-2,y:height-4,'text-anchor':'end',class:'axis pace-time'}).textContent='now';
}
// Overlay history uses the same minute intervals and 24h buckets as the player chart.
function drawHourChart(svg=el('overlay-chart'),seconds=300,range=3600) {
  delete svg.dataset.paceKey;  // Bars replace a Pace drawing, so switching back must redraw it.
  const tracked=data?.tracked_history;svg.replaceChildren();
  const chart=seconds===1800?(tracked?.buckets?.length===48?{bins:tracked.buckets.slice(range===43200?-24:0).map(b=>({value:chartBucketValue(b)}))}:null)
    :bucketHistory((tracked?.chart_intervals ?? []).map(g=>({gain:g,connect_previous:true})),Date.parse(tracked?.as_of),seconds,range);
  if(!chart){el('hour-total').textContent='—';return;}
  ExpBars.overlay(svg,chart.bins,svg===el('overlay-chart'),expText);
  const seen=chart.bins.filter(b=>b.value!=null);
  el('hour-total').textContent=seen.length?`${expText(seen.reduce((sum,b)=>sum+b.value,0))} EXP`:'—';
}
// A small view of the chart the panel isn't showing: Pace beside the bars or Level %, 5 min bars beside Pace. Clicking it
// swaps the two. On wide screens it floats over the chart's top right (faint while the pointer is near) and folds into a chip in
// the same row (remembered in this browser); on phones it is always that chip, on the note line under the chart.
const PIP_PHONE=globalThis.matchMedia?.('(max-width: 760px)');  // Absent in the Node tests: a wide screen.
let pipFolded=(()=>{try {return localStorage.getItem('pip')==='folded';} catch {return false;}})();
function miniSvg(host,id) {
  let svg=el(id);
  if(!svg){svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.id=id;svg.setAttribute('class','mini-chart');svg.setAttribute('aria-hidden','true');host.append(svg);}
  return svg;
}
// Draws only when a reading, the window or the size changed. Returns the latest pace, null when there is none, or
// undefined when nothing changed.
function drawMiniPace(svg,window,range,fill) {
  const source=paceSource(rollingData?.character_id===data?.player?.character?.id?rollingData:null);
  const width=svg.clientWidth || 200,height=svg.clientHeight || 40;
  const key=['pace',source.rows.length,source.latest,Math.floor(source.anchor/60000),window,range,width,height].join('|');
  if(svg.dataset.key===key)return undefined;
  svg.dataset.key=key;svg.replaceChildren();svg.setAttribute('viewBox',`0 0 ${width} ${height}`);svg.setAttribute('preserveAspectRatio','xMidYMid meet');  // The bars stretch.
  const series=paceSeries(source.rows,source.anchor,window*60,range*60,source.horizon),points=series?.points ?? [];
  if(points.length<2)return null;
  const top=Math.max(1,...points.map(p=>p.value))*1.1,start=series.end-range*60000,inset=Math.min(4,height/8);
  const shape=(tag,attrs)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);svg.append(n);return n;};
  paceShapes(svg,shape,points.map(p=>[inset+(p.time-start)/(range*60000)*(width-2.5*inset),height-inset-p.value/top*(height-2*inset)]),height,fill,source.latest);
  return points.at(-1).value;
}
function drawMiniBars(svg) {
  const source=paceSource(rollingData?.character_id===data?.player?.character?.id?rollingData:null);
  const key=['bars',source.rows.length,source.latest,Math.floor(source.anchor/60000)].join('|');
  if(svg.dataset.key===key)return;
  svg.dataset.key=key;svg.replaceChildren();svg.setAttribute('viewBox','0 0 462 76');svg.setAttribute('preserveAspectRatio','none');
  const chart=bucketHistory(source.rows,source.anchor,300,3600);
  if(chart)ExpBars.overlay(svg,chart.bins,false,expText);
  svg.dataset.empty=chart?.bins.some(b=>b.value>0)?'':'1';
}
let pipParts=null;
// Arrows pointing in to fold, out to expand; SVG so every system draws them alike.
function PIP_ICON(d) {
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS('http://www.w3.org/2000/svg','path');
  svg.setAttribute('viewBox','0 0 16 16');svg.setAttribute('aria-hidden','true');path.setAttribute('d',d);svg.append(path);return svg;
}
const PIP_FOLD='M13.5 2.5 9.5 6.5M9.5 3v3.5H13M2.5 13.5l4-4M6.5 13V9.5H3',PIP_EXPAND='M9.5 2.5h4v4M13.5 2.5 9 7M6.5 13.5h-4v-4M2.5 13.5 7 9';
function drawPip() {
  if(view!=='player' || !data?.player)return;
  if(!pipParts){
    const box=node('div','pip'),swap=node('button','pip-swap'),fold=node('button','pip-fold'),label=node('span','pip-label'),value=node('span','pip-value');
    box.id='pip';box.setAttribute('role','group');box.setAttribute('aria-label','Other chart');swap.type=fold.type='button';
    swap.append(label,value);box.append(swap,fold);
    swap.addEventListener('click',()=>{chartMode=chartMode==='pace'?'exp':'pace';syncDailyHistory();drawHistory();});  // As the mode pills do.
    fold.addEventListener('click',()=>{pipFolded=!pipFolded;try {localStorage.setItem('pip',pipFolded?'folded':'open');} catch {}drawPip();});
    PIP_PHONE?.addEventListener('change',drawPip);
    // Faint while the pointer is on the chart close to it, so the bars and line under it stay readable.
    const chartSvg=el('history-chart');
    chartSvg?.addEventListener('pointermove',e=>{const r=box.getBoundingClientRect();box.dataset.dim=String(e.clientX>=r.left-24 && e.clientY<=r.bottom+24);});
    chartSvg?.addEventListener('pointerleave',()=>{box.dataset.dim='false';});
    pipParts={box,swap,fold,label,value,svg:miniSvg(swap,'mini-pip')};
  }
  const {box,swap,fold,label,value,svg}=pipParts,phone=!!PIP_PHONE?.matches,chip=phone || pipFolded,pace=chartMode!=='pace';
  // Wide: the pill row's end; phone: the note line, which becomes a row of note and chip.
  if(phone){
    let foot=el('history-foot');
    if(!foot){foot=node('div','history-foot');foot.id='history-foot';el('history-note').before(foot);foot.append(el('history-note'));}
    if(box.parentElement!==foot)foot.append(box);
  } else if(box.parentElement!==el('history-controls'))el('history-controls').append(box);
  let float=false;
  if(!chip){
    const row=el('history-controls'),edge=row.getBoundingClientRect().right-25;  // Its right padding on wide screens.
    const pills=Math.max(0,...[...row.children].filter(n=>n!==box && n.offsetParent).flatMap(n=>[...(n.children ?? [])]).map(n=>n.getBoundingClientRect().right));  // The groups stretch: their pills.
    float=edge-230>=pills+16;  // .pip's width.
  }
  box.className=`pip${chip?' pip-chip':''}${pace?'':' pip-bars'}${float?' pip-float':''}`;
  fold.hidden=phone;fold.replaceChildren(PIP_ICON(chip?PIP_EXPAND:PIP_FOLD));fold.title=chip?'Expand':'Fold into a chip';
  fold.setAttribute('aria-label',fold.title);fold.setAttribute('aria-expanded',String(!chip));
  swap.title=pace?'Show the Pace chart':'Show the bar chart';
  // A new stream's few minutes would hug the right edge of 2h: the range follows the readings (whole minutes up to 5,
  // then 5 min steps, so it moves rarely), up to 2h, and the line always fills the box.
  const source=paceSource(rollingData?.character_id===data?.player?.character?.id?rollingData:null),cap=paceRangeFor(120,paceWindow);
  const range=paceSpan(paceSeries(source.rows,source.anchor,paceWindow*60,cap*60,source.horizon),cap,paceWindow);
  label.textContent=chip?(pace?'Pace':'EXP'):pace?`Pace · last ${paceSpanText(range)}`:'EXP · last hour';
  if(pace){
    const latest=drawMiniPace(svg,paceWindow,range,'pace-fill-pip');
    if(latest!==undefined){value.textContent=latest==null?'':`${expText(latest)} / h`;box.hidden=latest==null;}
  } else {drawMiniBars(svg);value.textContent='';box.hidden=svg.dataset.empty==='1';}
  box.style.visibility=chartMode==='daily'?'hidden':'';
}
function drawHistory() {
  const focus=document.activeElement?.dataset?.tipKey,openKey=tipKey,position=tipPosition;
  document.querySelectorAll('[data-chart]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.chart===chartMode)));
  document.querySelectorAll('[data-bucket]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.bucket)===bucketSeconds)));
  document.querySelectorAll('[data-chart-window]').forEach(b=>{const minutes=Number(b.dataset.chartWindow);b.disabled=(minutes>=720)!==(bucketSeconds===1800);b.setAttribute('aria-pressed',String(!b.disabled && minutes===(bucketSeconds===1800?longChartWindow:chartWindow)));});
  document.querySelectorAll('[data-line-window]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.lineWindow)===lineWindow)));
  document.querySelectorAll('[data-pace-window]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.paceWindow)===paceWindow)));
  document.querySelectorAll('[data-pace-range]').forEach(b=>{b.setAttribute('aria-pressed',String(Number(b.dataset.paceRange)===paceRange));
    b.disabled=paceRangeFor(Number(b.dataset.paceRange),paceWindow)!==Number(b.dataset.paceRange);b.title=b.disabled?`Needs more than the 2 hours of readings kept; try a ${paceWindow<30?'':'5-15 min '}average`:'';});
  const daily=chartMode==='daily';
  el('history-controls').hidden=daily;el('daily-controls').hidden=!daily;
  el('history-note').hidden=false;el('history-note').style.visibility=daily?'hidden':'';
  if(daily)el('history-note').textContent='\u00a0';
  el('bucket-controls').hidden=chartMode!=='exp';el('line-controls').hidden=chartMode!=='percentage';el('pace-controls').hidden=chartMode!=='pace';
  if(daily)drawDailyHistory();else {dailyDrawKey='';if(chartMode==='exp')drawExpHistory();else if(chartMode==='pace')drawPaceHistory();else drawPercentageHistory();}
  const all=data?.history ?? [],anchor=Date.parse(data?.tracked_history?.as_of ?? data?.player?.recent_windows?.[String(windowMinutes)]?.end ?? data?.player?.latest_attempt_at ?? all.at(-1)?.timestamp);
  const event=(data?.player?.level_events ?? []).filter(e=>Date.parse(e.timestamp)>=anchor-(chartMode==='pace'?paceRange:chartMode!=='exp'?lineWindow:bucketSeconds===1800?longChartWindow:chartWindow)*60000).at(-1);
  const label=!event?'':event.inferred?`Level ${event.level} reached`:`Level ${event.level} reached!`;
  if(el('level-event').textContent!==label)el('level-event').textContent=label;
  el('level-event').hidden=daily || !event;
  el('level-event').title=!event?'':event.inferred?`Up from Lv. ${event.previous_level}, spotted when EXP reset${event.status==='corroborated'?' and since confirmed':'; not confirmed yet'}.`:`Reached ${localTime(event.timestamp)}.`;
  const targets=[...document.querySelectorAll('#history-chart [data-tip-key]')];
  if(focus){targets.find(n=>n.dataset.tipKey===focus)?.focus({preventScroll:true});if(!openKey)hideTip();}
  // A tooltip outside the chart (the restart chip) stays open across redraws.
  if(openKey){const target=targets.find(n=>n.dataset.tipKey===openKey);if(target)showTip(target,position);else if(![...document.querySelectorAll('[data-tip-key]')].some(n=>n.dataset.tipKey===openKey))hideTip();}
  drawPip();
}
function syncDailyHistory() {
  const id=viewCharacter ?? data?.view?.character_id ?? data?.player?.character?.id ?? roster.find(r=>r.current)?.id;
  const key=id?String(id):'';
  if(key!==dailyKey) {
    dailyController?.abort();dailyController=null;dailyKey=key;dailyDrawKey='';
    const saved=dailyCache.get(key);dailyData=saved?.body ?? null;dailyError=saved?.error ?? false;dailyRequested=!!saved;
    if(tipKey?.startsWith('daily:'))hideTip();
    if(chartMode==='daily')drawHistory();
  }
  if(key && chartMode==='daily' && !dailyRequested)loadDailyHistory();
}
async function loadDailyHistory() {
  if(!dailyKey)return;
  dailyController?.abort();
  const controller=dailyController=new AbortController(),key=dailyKey,id=key;
  const timeout=setTimeout(()=>controller.abort(),10000);
  dailyRequested=true;dailyError=false;if(chartMode==='daily')drawHistory();
  try {
    const response=await fetch(`${apiOrigin}/api/players/${encodeURIComponent(channel)}/daily-history?character=${id}&days=365`,
      {signal:controller.signal,cache:'no-store'});
    if(!response.ok)throw new Error('Daily history unavailable');
    const body=await response.json();
    if(String(body.character_id)!==id || !Array.isArray(body.points) || body.points.length>365)throw new Error('Invalid daily history');
    if(dailyController!==controller || dailyKey!==key)return;
    dailyData=body;dailyCache.set(key,{body,error:false});
  } catch {if(dailyController===controller && dailyKey===key){dailyError=true;dailyCache.set(key,{body:null,error:true});}}
  finally {
    clearTimeout(timeout);
    if(dailyController===controller){dailyController=null;if(chartMode==='daily')drawHistory();}
  }
}
function drawDailyHistory() {
  const svg=el('history-chart'),key=JSON.stringify([dailyKey,dailyDays,timeZone,svg.clientWidth,dailyData?.served_at,dailyError,!!dailyController,data?.player?.character?.resets?.count]);
  if(dailyDrawKey===key)return;dailyDrawKey=key;svg.replaceChildren();
  svg.setAttribute('aria-label','Historical level and EXP progress');
  const end=Date.parse(dailyData?.served_at),start=end-dailyDays*86400000;
  const points=(dailyData?.points ?? []).filter(r=>r.level!=null && r.percentage_bp!=null && Date.parse(r.observed_at)>=start)
    .map(r=>({...r,time:Date.parse(r.observed_at),value:r.level*10000+r.percentage_bp}));
  const width=Math.max(300,svg.clientWidth||960),left=60,right=width-40;
  svg.setAttribute('viewBox',`0 0 ${width} 230`);
  const shape=(tag,attrs)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);svg.append(n);return n;};
  if(!points.length) {
    shape('text',{x:width/2,y:110,'text-anchor':'middle'}).textContent=dailyController?'Loading history…':dailyError?'History couldn’t load. Refresh the page.':'This character’s history is still building.';
    return;
  }
  let first=points[0].time,last=points.at(-1).time;
  if(first===last){first-=43200000;last+=43200000;}
  const min=Math.min(...points.map(r=>r.value)),max=Math.max(...points.map(r=>r.value)),padding=Math.max(100,max-min)*.1;
  const low=Math.max(10000,Math.floor(min-padding)),high=Math.ceil(max+padding);
  const x=t=>left+(t-first)/(last-first)*(right-left),y=v=>190-(v-low)/(high-low)*170;
  const ticks=Math.max(2,Math.min(7,Math.floor((right-left)/110)+1,Math.floor((last-first)/86400000)+1));
  for(let i=1;i<(ticks-1)*2;i++) {
    const position=left+(right-left)*i/((ticks-1)*2);
    shape('line',{x1:position,x2:position,y1:20,y2:190,class:'line-grid'});
  }
  for(let i=0;i<=4;i++) {
    const value=Math.round(low+(high-low)*i/4),level=Math.floor(value/10000),pct=numbers.format((value%10000)/100);
    shape('line',{x1:left,x2:right,y1:y(value),y2:y(value),class:i?'line-grid':'chart-axis'});
    if(i%2===0) {
      shape('line',{x1:left-4,x2:left,y1:y(value),y2:y(value),class:'chart-tick'});
      const label=shape('text',{x:left-8,y:y(value)-3,'text-anchor':'end'});label.textContent=level;
      const percent=document.createElementNS('http://www.w3.org/2000/svg','tspan');percent.setAttribute('x',left-8);percent.setAttribute('dy',14);percent.textContent=`(${pct}%)`;label.append(percent);
    }
  }
  shape('line',{x1:left,x2:left,y1:20,y2:190,class:'chart-axis'});
  points.forEach((r,i)=>{
    const previous=points[i-1];
    // Only a restarted character's level falls: no line across it (its restart is marked below).
    if(previous && r.level>=previous.level)shape('line',{x1:x(previous.time),y1:y(previous.value),x2:x(r.time),y2:y(r.value),class:'trend'});
    shape('circle',{cx:x(r.time),cy:y(r.value),r:4,class:'sample'});
  });
  // A day that reached a new level: its dot in gold with the level above (a label too close to the last is left out).
  let marked=-Infinity;
  points.forEach((r,i)=>{
    if(!i || r.level<=points[i-1].level)return;
    shape('circle',{cx:x(r.time),cy:y(r.value),r:5,class:'sample level-up'});
    if(x(r.time)-marked<40)return;
    marked=x(r.time);
    shape('text',{x:Math.min(right-16,x(r.time)),y:Math.max(14,y(r.value)-10),'text-anchor':'middle',class:'level-mark'}).textContent=`Lv. ${r.level}`;
  });
  const shownDates=new Set();
  for(let i=0;i<ticks;i++) {
    const stamp=first+(last-first)*i/(ticks-1),label=dayLabel(new Date(stamp));
    if(shownDates.has(label))continue;shownDates.add(label);
    shape('line',{x1:x(stamp),x2:x(stamp),y1:190,y2:195,class:'chart-tick'});
    shape('text',{x:x(stamp),y:218,'text-anchor':i===0?'start':i===ticks-1?'end':'middle'}).textContent=label;
  }
  points.forEach((r,i)=>{
    const start=i?(x(points[i-1].time)+x(r.time))/2:left;
    const end=i+1<points.length?(x(r.time)+x(points[i+1].time))/2:right;
    const restarted=i && r.level<points[i-1].level?'\nRestarted':'';
    const text=`${localTime(r.observed_at)}\n${r.job?`${r.job} · `:''}Lv. ${r.level} · ${(r.percentage_bp/100).toFixed(2)}%\n${expText(r.current_exp,true)} EXP${restarted}`;
    inspect(shape('rect',{x:start,y:20,width:end-start,height:182,fill:'transparent',class:'point-hit'}),
      `daily:${dailyKey}:${r.utc_date}`,text);
    shape('line',{x1:x(r.time),x2:x(r.time),y1:20,y2:202,class:'point-guide','aria-hidden':'true'});
  });
  // Each restart in the range: a faint dashed rule at its time, with its own tooltip (after the day strips, so on top).
  (data?.player?.character?.resets?.events ?? []).forEach((e,i)=>{
    const t=Date.parse(e.received_at);
    if(!(t>=start && t<=end+86400000))return;
    const at=Math.min(right,Math.max(left,x(t)));
    shape('line',{x1:at,x2:at,y1:20,y2:190,class:'reset-mark'});
    shape('text',{x:at,y:14,'text-anchor':'middle',class:'reset-label'}).textContent='↻';
    inspect(shape('rect',{x:at-8,y:4,width:16,height:186,fill:'transparent',class:'reset-hit'}),
      `reset:${dailyKey}:${i}`,`${ordinal(i+1)} restart\n${localTime(e.received_at)}\nFrom Lv. ${e.from_level}`);
  });
}
function ordinal(n) { return n+(n%100>=11 && n%100<=13?'th':({1:'st',2:'nd',3:'rd'})[n%10] ?? 'th'); }
// Pace: the EXP read over the average window before each point, per hour. A missed capture loses no EXP: the next reading
// holds what was gained across the gap, counted evenly over it (as the window averages anyway), so the line stays smooth.
// Time between readings that don't join (a new session, a reset, an invalid reading) counts as no EXP: a gradual dip.
// window: the average's seconds; range: how far back, at most the 125 min of readings the profile carries
// (rolling_history.recent_snapshot). Short ranges get a point every 20 s (a reading's spacing), longer ones every minute.
// The line starts at the first reading, not a full average later: like the cards, gained EXP over the whole average, so it grows in.
// Draws a Pace line as a smooth curve through every point (monotone, so it never overshoots a reading), a fill fading
// down to the axis, and a dot on the latest point that pulses when a new reading arrives (latest: its timestamp).
// pts: [[x,y]...] left to right; base: the y of 0.
const PACE_PULSE_MS=2800,pacePulses={};
function paceShapes(svg,shape,pts,base,id,latest) {
  const n=pts.length,d=[],m=[];
  for(let i=0;i<n-1;i++)d.push((pts[i+1][1]-pts[i][1])/(pts[i+1][0]-pts[i][0]));
  for(let i=0;i<n;i++)m.push(i===0?d[0] ?? 0:i===n-1?d[n-2]:d[i-1]*d[i]<=0?0:2/(1/d[i-1]+1/d[i]));
  let line=`M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
  for(let i=0;i<n-1;i++){
    const [x0,y0]=pts[i],[x1,y1]=pts[i+1],h=(x1-x0)/3;
    line+=`C${(x0+h).toFixed(1)},${(y0+m[i]*h).toFixed(1)} ${(x1-h).toFixed(1)},${(y1-m[i+1]*h).toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
  }
  const gradient=shape('linearGradient',{id,x1:0,y1:0,x2:0,y2:1});
  for(const [offset,cls] of [[0,'pace-fill-top'],[1,'pace-fill-bottom']]){
    const stop=document.createElementNS('http://www.w3.org/2000/svg','stop');stop.setAttribute('offset',offset);stop.setAttribute('class',cls);gradient.append(stop);
  }
  shape('path',{d:`${line}L${pts[n-1][0].toFixed(1)},${base}L${pts[0][0].toFixed(1)},${base}Z`,fill:`url(#${id})`,class:'pace-area'});
  shape('path',{d:line,class:'pace-line'});
  // Two rings, once per new reading, then nothing animates: a redraw mid-pulse resumes it rather than restarting it.
  if(!pacePulses[id] || pacePulses[id].latest!==latest)pacePulses[id]={latest,at:performance.now()};
  const age=performance.now()-pacePulses[id].at;
  if(age<PACE_PULSE_MS)shape('circle',{cx:pts[n-1][0].toFixed(1),cy:pts[n-1][1].toFixed(1),r:3.5,class:'pace-pulse',style:`animation-delay:-${Math.round(age)}ms`});
  shape('circle',{cx:pts[n-1][0].toFixed(1),cy:pts[n-1][1].toFixed(1),r:3.5,class:'pace-now'});
}
// Pace reads the profile's 125 min of readings, with its last hour replaced by the intervals the EXP bars and the cards
// use (level-ups and unread frames bridged, so it agrees with the cards). tracked: rolling_history; latest: the newest
// reading's time, for the pulse; horizon: where the readings begin (125 min before the server's build, which follows
// the latest attempt within seconds: a minute is kept spare).
const PACE_HISTORY_MINUTES=124;
function paceSource(tracked) {
  const history=data?.history ?? [],intervals=tracked?.chart_intervals ?? [],first=Date.parse(intervals[0]?.start);
  const anchor=Date.parse(intervals.length?tracked.as_of:data?.player?.latest_attempt_at ?? history.at(-1)?.timestamp);
  const older=intervals.length?history.filter(r=>Date.parse(r.gain?.end)<=first):history;
  return {rows:[...older,...intervals.map(g=>({gain:g,connect_previous:true}))],anchor,
    latest:intervals.length?intervals.at(-1).end:history.at(-1)?.timestamp,horizon:anchor-PACE_HISTORY_MINUTES*60000};
}
// 2 h with a 30 or 60 min average would need 150-180 min of readings: those choices go to 1 h instead.
function paceRangeFor(range,window){return window>=30 && range>60?60:range;}
// The minutes a small Pace view (the panel's small view, the overlay) spans: what the profile's Pace chart draws (the
// stream so far, after a break too), in whole minutes up to 5, then 5 min steps so it moves rarely, up to cap.
// A line as long as the readings allow (its average can't reach back past the horizon) is the full cap.
function paceSpan(series,cap,window){
  const have=series?(series.end-series.start)/60000:NaN;
  if(!Number.isFinite(have) || have>=Math.min(cap,PACE_HISTORY_MINUTES-window)-1)return cap;
  return Math.min(cap,have<5?Math.max(1,Math.ceil(have)):Math.ceil(have/5)*5);
}
function paceSpanText(minutes){return minutes<60?`${minutes} min`:`${Math.floor(minutes/60)}h${minutes%60?` ${minutes%60}m`:''}`;}
// A point whose average reaches back past the horizon would miss EXP it never received and sag, so it isn't drawn;
// unless the first reading came over a minute after the horizon: the stream began inside, and the zeros are real.
function paceSeries(history,anchor,window=600,range=125*60,horizon=-Infinity) {
  if(!Number.isFinite(anchor))return null;
  const step=range<=900?20000:60000,end=Math.floor(anchor/step)*step,from=end-(range+window)*1000;
  const spans=[];let previousEnd=-Infinity;
  for(const row of history) {
    const g=row.gain,a=Date.parse(g?.start),b=Date.parse(g?.end),amount=g?.value?.approximate;
    if(!row.connect_previous || !Number.isFinite(a) || !Number.isFinite(b) || b<=a || a<previousEnd || b>anchor || !Number.isFinite(amount) || amount<0)continue;
    previousEnd=b;if(b>from)spans.push({a,b,amount});  // A day of intervals: average only those reaching the range.
  }
  if(!spans.length)return null;
  const cut=spans[0].a-horizon<=60000?horizon+window*1000:-Infinity;
  const start=Math.max(Math.ceil(Math.max(spans[0].a,cut)/step)*step,end-range*1000);
  const points=[];
  for(let t=start;t<=end;t+=step) {
    let gained=0;
    for(const s of spans) {
      const overlap=Math.min(s.b,t)-Math.max(s.a,t-window*1000);
      if(overlap>0)gained+=s.amount*overlap/(s.b-s.a);
    }
    points.push({time:t,value:gained/window*3600});
  }
  return {start:points[0]?.time ?? Math.max(spans[0].a,end-range*1000),end,points};  // The axis spans what is drawn.
}
function drawPaceHistory() {
  const svg=el('history-chart');svg.replaceChildren();
  svg.setAttribute('aria-label','EXP per hour over time');
  delete svg.dataset.start;delete svg.dataset.end;
  const source=paceSource(rollingData?.character_id===data?.player?.character?.id?rollingData:null);
  const series=paceSeries(source.rows,source.anchor,paceWindow*60,paceRange*60,source.horizon);
  const width=Math.max(300,svg.clientWidth||960),plotWidth=width-72;
  svg.setAttribute('viewBox',`0 20 ${width} 230`);
  if(!series || !series.points.length){
    const collecting=source.rows.length>0,seen=Date.parse(data?.player?.latest_attempt_at);
    svg.setAttribute('viewBox',`0 20 ${width} 230`);
    const text=(y,cls,content)=>{const n=document.createElementNS('http://www.w3.org/2000/svg','text');n.setAttribute('x',width/2);n.setAttribute('y',y);
      n.setAttribute('text-anchor','middle');n.setAttribute('class',cls);n.textContent=content;svg.append(n);return n;};
    text(118,'empty-title',collecting?'Collecting readings':'No EXP in the last 2 hours');
    text(142,'empty-detail',collecting?'The line starts after a few minutes of play.':Number.isFinite(seen)?`Last seen ${ageText(Math.max(0,(Date.now()-seen)/1000))}`:'');
    if(!collecting){
      const link=text(172,'empty-link','See past days in History');link.setAttribute('role','button');link.setAttribute('tabindex','0');
      const open=()=>document.querySelector('[data-chart="daily"]')?.click();
      link.addEventListener('click',open);link.addEventListener('keydown',e=>{if(e.key==='Enter' || e.key===' '){e.preventDefault();open();}});
    }
    el('history-note').textContent='EXP / hour';el('history-note').title='';return;
  }
  svg.dataset.start=new Date(series.start).toISOString();svg.dataset.end=new Date(series.end).toISOString();
  function shape(tag,attrs,title){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(title)n.append(node('title','',title));svg.append(n);return n;}
  const values=series.points.map(p=>p.value),bottom=0;
  const {top,ticks:axisTicks}=ExpBars.axis(bottom,Math.max(0,...values),4);
  const x=t=>60+(t-series.start)/Math.max(1,series.end-series.start)*plotWidth,y=v=>200-(v-bottom)/(top-bottom)*168;
  for(const value of axisTicks){
    shape('line',{x1:60,x2:width-12,y1:y(value),y2:y(value),class:'chart-grid'});
    shape('text',{x:50,y:y(value)+4,'text-anchor':'end'}).textContent=ExpBars.axisLabel(value,expText);
  }
  paceShapes(svg,shape,series.points.map(p=>[x(p.time),y(p.value)]),y(0),'pace-fill-profile',source.latest);
  const ticks=width<600?3:5;
  for(let i=0;i<ticks;i++){
    const time=series.start+(series.end-series.start)*i/(ticks-1);
    shape('text',{x:60+plotWidth*i/(ticks-1),y:232,'text-anchor':i===0?'start':i===ticks-1?'end':'middle'}).textContent=clockMinutes.format(new Date(time));
  }
  series.points.forEach((p,i)=>{
    const left=i?(x(series.points[i-1].time)+x(p.time))/2:60,right=i+1<series.points.length?(x(p.time)+x(series.points[i+1].time))/2:width-12;
    inspect(shape('rect',{x:left,y:25,width:Math.max(1,right-left),height:183,fill:'transparent',class:'point-hit'}),`pace:${p.time}`,
      `${localTime(new Date(p.time).toISOString())}\n${expText(p.value,true)} EXP / hour`);
  });
  const span=series.end-series.start,hours=Math.floor(span/3600000),minutes=Math.round(span%3600000/60000);
  el('history-note').replaceChildren(`EXP / hour · last ${hours?hours+'h ':''}${minutes}m · times in ${zoneLabel()}`);
  el('history-note').title='';
}
function drawPercentageHistory() {
  const svg=el('history-chart');svg.replaceChildren();
  svg.setAttribute('aria-label','Level % over time; level-ups are marked');
  delete svg.dataset.start;delete svg.dataset.end;
  const width=Math.max(300,svg.clientWidth||960),plotWidth=width-100;
  svg.setAttribute('viewBox',`0 0 ${width} 230`);
  const all=(data?.history ?? []).map(r=>({...r,time:Date.parse(r.timestamp)})).filter(r=>Number.isFinite(r.time));
  const anchor=Date.parse(data?.tracked_history?.as_of ?? data?.player?.recent_windows?.[String(windowMinutes)]?.end) || (all.length?Math.max(...all.map(p=>p.time)):0);
  const first=anchor-lineWindow*60000,last=anchor;
  const windowPoints=all.filter(p=>p.time>=first && p.time<=last);
  const level=displayLevel(data?.player ?? {})?.value;
  const points=currentLevelOnly?windowPoints.filter(p=>!p.reading || p.level.value===level):windowPoints;
  // Unknown level points are retained as gaps, never assigned to the displayed level.
  const visible=p=>p.reading && p.reading.bp!=null && p.level.value!=null && (!currentLevelOnly || p.level.value===level);
  const values=points.filter(visible).map(p=>p.reading.bp/100),min=values.length?Math.min(...values):0,max=values.length?Math.max(...values):100;
  const padding=Math.max(.01,(max-min)*.1),low=Math.max(0,min-padding),high=Math.min(100,max+padding);
  function shape(tag,attrs,title) { const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(title)n.append(node('title','',title));svg.append(n);return n; }
  if(!points.length)shape('text',{x:60,y:100}).textContent='';
  const x=t=>60+(t-first)/Math.max(1,last-first)*plotWidth,y=v=>190-(v-low)/Math.max(.01,high-low)*165;
  const ticks=width<600?3:5;
  for(let i=1;i<(ticks-1)*2;i++) {
    const position=60+plotWidth*i/((ticks-1)*2);
    shape('line',{x1:position,x2:position,y1:20,y2:190,class:'line-grid'});
  }
  for(let i=0;i<=4;i++) {
    const value=low+(high-low)*i/4;
    shape('line',{x1:60,x2:width-40,y1:y(value),y2:y(value),class:i?'line-grid':'chart-axis'});
    shape('line',{x1:56,x2:60,y1:y(value),y2:y(value),class:'chart-tick'});
    shape('text',{x:52,y:y(value)+4,'text-anchor':'end'}).textContent=value.toFixed(2)+'%';
  }
  shape('line',{x1:60,x2:60,y1:20,y2:190,class:'chart-axis'});
  // Display only: each readable point joins the previous readable one; unreadable points stay hoverable off the line.
  points.filter(visible).forEach((p,i,readable)=>{
    const previous=readable[i-1];
    if(previous)shape('line',{x1:x(previous.time),y1:y(previous.reading.bp/100),x2:x(p.time),y2:y(p.reading.bp/100),class:'trend'});
  });
  points.forEach(p=>{
    if(visible(p))shape('circle',{cx:x(p.time),cy:y(p.reading.bp/100),r:4,class:'sample'});
    else shape('path',{d:`M${x(p.time)-3} 194l6 6m0-6-6 6`,class:'missing'});
  });
  let previousLevel=null;
  for(const p of windowPoints.filter(p=>p.reading && p.level.value!=null)) {
    if(previousLevel!=null && p.level.value!==previousLevel) {
      const event=(data.player.level_events ?? []).find(e=>e.level===p.level.value && Date.parse(e.first_observed_at)<=p.time);
      shape('line',{x1:x(p.time),x2:x(p.time),y1:20,y2:190,class:'level-transition'});
      shape('text',{x:Math.min(width-75,x(p.time)+4),y:16,class:'level-transition-label'}).textContent=
        !event?`Lv. ${p.level.value}`:event.inferred && event.status!=='corroborated'?`Lv. ${p.level.value}`:`Level ${p.level.value}!`;
    }
    previousLevel=p.level.value;
  }
  for(let i=0;i<ticks;i++) {
    const time=first+(last-first)*i/(ticks-1);
    shape('line',{x1:x(time),x2:x(time),y1:190,y2:195,class:'chart-tick'});
    shape('text',{x:60+plotWidth*i/(ticks-1),y:218,'text-anchor':i===0?'start':i===ticks-1?'end':'middle'}).textContent=clockSeconds.format(new Date(time));
  }
  // Full-height strips choose the nearest capture by time, including unreadable captures.
  points.forEach((p,i)=>{
    const left=i?(x(points[i-1].time)+x(p.time))/2:60;
    const right=i+1<points.length?(x(p.time)+x(points[i+1].time))/2:width-40;
    inspect(shape('rect',{x:left,y:20,width:right-left,height:182,fill:'transparent',class:'point-hit'}),
      `point:${p.event_id}`,visible(p)?`${localTime(p.timestamp)}\n${p.level.value!=null?'Lv. '+p.level.value+' · ':''}${p.reading.percentage}%\n${p.reading.exp!=null || p.reading.estimated_exp?displayedExp(p.reading,true)+' EXP':'EXP unavailable'}`:
        `${localTime(p.timestamp)}\nCouldn't read EXP`);
    shape('line',{x1:x(p.time),x2:x(p.time),y1:20,y2:202,class:'point-guide','aria-hidden':'true'});
  });
  svg.dataset.start=new Date(first).toISOString();svg.dataset.end=new Date(last).toISOString();
  const readable=points.filter(visible).length,unavailable=points.length-readable;
  el('history-note').textContent=`${currentLevelOnly && level!=null?'Lv. '+level+' · ':''}Last ${lineWindow} min · times in ${zoneLabel()}${readable?'':' · no data in this period'}${unavailable?' · ✕ couldn\'t read EXP':''}`;
  el('history-note').title='';
}
// Rows change about once per capture (~40 s each), so the list refreshes every 4 s, and every 30 s while
// its tab is hidden (returning refreshes at once). An empty list retries after 1 s. Profiles and OBS overlays keep
// 2 s; their polls are small.
function pollDelay() { return view!=='board'?2000:document.hidden?30000:data?4000:1000; }
// Rows a Streamers poll left out are as this page holds them apart from their ages, which move on with the clock.
function aged(value,seconds) {
  if(Array.isArray(value))value.forEach(v=>aged(v,seconds));
  else if(value && typeof value==='object')for(const [k,v] of Object.entries(value))
    if(k.endsWith('age_seconds') && typeof v==='number')value[k]=v+seconds;else aged(v,seconds);
  return value;
}
async function poll() {
  if(activeController)return;
  clearTimeout(pollTimer);
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),5000),requested=performance.now();
  const requestedView=viewCharacter;
  const requestedMode=boardMode,unchanged=()=>requestedView===viewCharacter && requestedMode===boardMode;
  activeController=controller;
  try {
    // Name the chart history and tracked packet already held; the server omits them while unchanged.
    const held=channel && data?.history!==undefined && data.tracked_history!==undefined && data.history_revision && data.tracked_revision;
    const query=new URLSearchParams(held?{history:data.history_revision,tracked:data.tracked_revision}:{});
    if(requestedView)query.set('character',requestedView);
    if(view==='board' && requestedMode==='characters')query.set('mode','characters');
    // The list version this page holds: the server then sends only the rows that changed (~4 of 144).
    else if(view==='board' && data?.players_revision && Array.isArray(data.players))query.set('since',data.players_revision);
    const response=await fetch(String(query)?`${endpoint}?${query}`:endpoint,{cache:'no-store',signal:controller.signal});
    const body=await response.json().catch(()=>({}));
    if(!unchanged())return;  // The visitor chose another character or homepage mode meanwhile.
    if(channel && response.redirected && body.player && (body.player.channel!==channel ||
        requestedView && String(body.view?.character_id)!==requestedView)) {
      const canonical=new URL(location.href);
      canonical.pathname=`/${view==='overlay'?'live/overlay':'stream'}/${encodeURIComponent(body.player.channel)}`;
      if(requestedView)canonical.searchParams.set('character',String(body.view.character_id));
      location.replace(canonical.href);return;
    }
    // The first publication or a changed character/session is not ready yet.
    warming=response.status===503 && body.error==='warming_up';
    if(warming){
      data=body.summary?body:null;rollingData=null;rollingRevision=null;failed=false;
      if(Array.isArray(body.roster))roster=body.roster;
      fadeSwitch(render);return;
    }
    if(response.status===404 && body.error==='unknown_character'){
      if(view==='player'){selectCharacter(null,'replace');return;}
      data=null;throw new Error();
    }
    if(!response.ok)throw new Error();
    if(view==='overlay' && requestedView && String(body.player?.character?.id)!==requestedView)throw new Error();
    // An omitted section is the same revision this page holds; anything else arrives in full.
    if(held && body.history===undefined && body.history_revision===data.history_revision)body.history=data.history;
    if(held && body.tracked_history===undefined && body.tracked_revision===data.tracked_revision)body.tracked_history=data.tracked_history;
    if(body.since){
      const fresh=new Map(body.players.map(p=>[p.channel,p])),held=new Map(data.players.map(p=>[p.channel,p]));
      const elapsed=(requested-receivedAt)/1000,order=body.channels ?? data.players.map(p=>p.channel);
      // Cannot happen (the server names a version only it and this page hold); the next poll asks for everything.
      if(body.since!==data.players_revision || order.some(c=>!fresh.has(c) && !held.has(c))){data.players_revision=null;throw new Error();}
      body.players=order.map(c=>fresh.get(c) ?? aged(held.get(c),elapsed));
    }
    data=body;receivedAt=requested;failed=false;
    const swap=view==='board' && shownMode!==requestedMode;shownMode=requestedMode;
    if(view==='player' && Array.isArray(data.roster))roster=data.roster;
    if(view==='player' && data.tracked_history){rollingData=data.tracked_history;rollingReceived=performance.now();rollingFailed=false;}
    if(selecting())deferredRender=true;else if(swap)crossFade(render);else fadeSwitch(render);
    if(view==='player' && Array.isArray(data.history))pollRolling();
  } catch { if(!unchanged())return;failed=true;if(view==='board')renderBoard();else renderPlayer(); }
  finally { clearTimeout(timeout);activeController=null;delete document.body.dataset.loading;pollTimer=setTimeout(poll,unchanged()?pollDelay():0); }
}

function rosterReading(r) {
  const p=data?.player,reading=String(p?.character?.id)===String(r.id)?p.reading ?? lastSeenReading(p):null;
  return reading ?? (r.last_exp_at?{timestamp:r.last_exp_at}:null);
}
function rosterStamp(r) {
  return rosterReading(r)?.timestamp ?? (r.last_exp_at===undefined?r.last_seen_at:r.last_exp_at);
}
function rosterSeenText(r) {
  const reading=rosterReading(r);
  const stamp=rosterStamp(r),now=data?.served_at?Date.parse(data.served_at)+(performance.now()-receivedAt):Date.now();
  const age=(now-Date.parse(stamp))/1000;
  if(!Number.isFinite(age))return 'Pending';
  if(r.current && reading && age>=0 && age<=300)return 'Current';
  return ageText(Math.max(0,age));
}
function rosterLink(r,viewing,className) {
  const link=node('a',className),seen=node('span','roster-seen',rosterSeenText(r));seen.dataset.character=String(r.id);seen.dataset.seen=r.last_seen_at ?? '';
  // The tracked character's link follows live tracking; others are stable, shareable views.
  link.href=r.current?location.pathname:`${location.pathname}?character=${r.id}`;link.dataset.character=r.id;
  if(String(r.id)===viewing)link.setAttribute('aria-current','page');
  const meta=node('span','roster-meta',`Lv. ${r.level ?? '—'} · `);meta.append(seen);
  link.append(node('span','roster-name',r.label),meta);
  const stamp=rosterStamp(r);
  link.title=`${r.label} · ${r.current?'currently tracked':stamp?'updated '+localTime(stamp):'pending'}`;
  link.addEventListener('click',e=>{
    if(e.button!==0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)return;
    e.preventDefault();el('roster-all').open=false;selectCharacter(r.current?null:String(r.id));
  });
  return link;
}
function rosterEdges() {
  const track=el('roster-track'),start=track.scrollLeft>1,end=track.scrollLeft+track.clientWidth<track.scrollWidth-1;
  track.dataset.more=start && end?'both':start?'start':end?'end':'';
}
function rosterAges() {
  const characters=new Map(roster.map(r=>[String(r.id),r]));
  document.querySelectorAll('#roster [data-seen]').forEach(n=>{const r=characters.get(n.dataset.character);if(r)n.textContent=rosterSeenText(r);});
}
function renderRoster() {
  renderOverlayCharacters();
  // Two or more saved characters; the server already excludes the unrecognized placeholder.
  el('roster').hidden=roster.length<2;
  const viewing=viewCharacter ?? String(roster.find(r=>r.current)?.id ?? '');
  const key=JSON.stringify([roster.map(r=>[r.id,r.label,r.level,r.current,r.current?null:r.last_seen_at,r.last_exp_at]),viewing]);
  if(key!==rosterKey) {
    rosterKey=key;
    const track=el('roster-track'),left=track.scrollLeft,focused=document.activeElement?.closest?.('#roster a');
    const focus=focused && [focused.dataset.character,focused.closest('#roster-list')?'roster-list':'roster-track'];
    track.replaceChildren(...roster.map(r=>rosterLink(r,viewing,'roster-chip')));track.scrollLeft=left;
    el('roster-list').replaceChildren(...roster.map(r=>{const item=node('li');item.dataset.name=nameText(r);item.append(rosterLink(r,viewing,'roster-option'));return item;}));
    el('roster-all').hidden=roster.length<7;
    el('roster-count').textContent=`All ${roster.length}`;el('roster-count').setAttribute('aria-label',`All ${roster.length} characters`);
    filterRoster();
    if(focus)el(focus[1]).querySelector(`[data-character="${focus[0]}"]`)?.focus({preventScroll:true});
  }
  // Ages change chip widths; fill them before positioning the viewed character.
  rosterAges();
  if(viewing!==rosterViewing)el('roster-track').querySelector('[aria-current]')?.scrollIntoView({block:'nearest',inline:'center'});
  rosterViewing=viewing;rosterEdges();
}
function renderOverlayCharacters() {
  const select=el('overlay-character'),key=JSON.stringify(roster.map(r=>[r.id,r.label,r.current]));
  if(select.dataset.roster===key)return;
  const selected=select.value,automatic=node('option','','Automatic (most recent character)');automatic.value='';
  const options=roster.map(r=>{const option=node('option','',r.label);option.value=String(r.id);return option;});
  if(selected && !roster.some(r=>String(r.id)===selected)){
    const missing=node('option','','Locked character unavailable');missing.value=selected;options.push(missing);
  }
  select.replaceChildren(automatic,...options);select.value=selected;select.dataset.roster=key;
}
function filterRoster() {
  const text=el('roster-search').value.trim().toLowerCase();
  for(const item of el('roster-list').children)item.hidden=!!text && !item.dataset.name.includes(text);
}
function savedBoardSettings() {
  try {return JSON.parse(sessionStorage.getItem('player-list'));} catch {return null;}
}
function selectCharacter(id,mode='push') {
  if(id===viewCharacter)return;
  viewCharacter=id;
  if(mode!=='none') {
    const url=new URL(location.href);if(id)url.searchParams.set('character',id);else url.searchParams.delete('character');
    history[mode==='replace'?'replaceState':'pushState'](history.state,'',url);
  }
  // Never show the previous character's numbers while the chosen one loads.
  data=null;rollingData=null;rollingRevision=null;warming=true;
  crossFade(()=>{renderPlayer();renderRoster();},true);hideTip();
  characterFade=true;  // The chosen character's first numbers fade in too.
  if(activeController)activeController.abort();else poll();
}

async function pollRolling(force=false) {
  if(data?.tracked_history)return;
  if(view!=='player' || rollingController)return;
  const revision=JSON.stringify([data?.player?.character?.id,data?.player?.session_id,data?.player?.latest_attempt_at,data?.player?.manual_correction?.id]);
  if(!force && rollingRevision===revision && performance.now()-rollingReceived<30000)return;
  clearTimeout(rollingTimer);
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),30000);
  rollingController=controller;
  try {
    const response=await fetch(`${apiOrigin}/api/players/${encodeURIComponent(channel)}/history`,{cache:'no-store',signal:controller.signal});
    if(!response.ok)throw new Error('History unavailable');
    const result=await response.json();
    if(!Array.isArray(result.buckets) || result.buckets.length!==48)throw new Error('Invalid history');
    if(result.character_id!==data?.player?.character?.id)return;
    rollingData=result;rollingReceived=performance.now();rollingRevision=revision;rollingFailed=false;
  } catch { rollingFailed=true; }
  finally { clearTimeout(timeout);rollingController=null;if(selecting())deferredRender=true;else {renderPlayer();drawHistory();}rollingTimer=setTimeout(()=>pollRolling(true),30000); }
}
document.addEventListener?.('visibilitychange',()=>{if(!document.hidden)poll();});
globalThis.addEventListener?.('pageshow',poll);
if(view==='board')globalThis.addEventListener?.('resize',renderBoard);
if(view==='board') {
  const fromHistory=performance.getEntriesByType?.('navigation')?.[0]?.type==='back_forward';
  const restore=new URLSearchParams(location.search).get('restore')==='list';
  const saved=fromHistory?history.state?.board:restore?savedBoardSettings():null;
  if(restore) {
    const url=new URL(location.href);url.searchParams.delete('restore');
    try {history.replaceState({...history.state,board:saved},'',url);} catch {}
  }
  if(saved){
    if(sorts.has(saved.sort))sort=saved.sort;
    if(['name','level','recent'].includes(saved.characterSort))characterSort=saved.characterSort;
    if(Object.hasOwn(PRESENCE,saved.presence))presence=saved.presence;
    if([5,10,15,30].includes(saved.windowMinutes))windowMinutes=saved.windowMinutes;
    if(typeof saved.search==='string')el('character-filter').value=saved.search.slice(0,100);
    if(typeof saved.onlineFirst==='boolean')onlineFirst=saved.onlineFirst;
    if(Number.isInteger(saved.pageLimit) && saved.pageLimit>PAGE)pageLimit=Math.min(saved.pageLimit,PAGE*40);
    if(Array.isArray(saved.jobFilter))jobFilter=[...new Set(saved.jobFilter.filter(p=>p && JOB_FILTERS.has(p)))];
  }
  // Every load in this tab draws the rows the list last showed (ages moved on) instead of an empty list until a poll
  // succeeds, which on a phone can take several seconds. Only the filters above depend on how the visitor got here.
  const held=(()=>{try {return JSON.parse(sessionStorage.getItem('player-list-rows'));} catch {return null;}})(),away=Date.now()-held?.at;
  if(held?.mode===boardMode && held.data && away>=0){
    data=held.data;receivedAt=performance.now()-away;
    queueMicrotask(()=>{renderBoard();delete document.body.dataset.loading;});  // Once the rest of this script has run.
  }
  buildJobFilter();showJobFilter();
  el('job-panel').addEventListener('change',event=>{  // Ticking adds a pick, unticking removes it; the menu stays open.
    const value=event.target.value;
    if(event.target===jobAllBox){setJobs([]);return;}  // Clears the picks; with none left it stays ticked.
    if(!value || !JOB_FILTERS.has(value))return;
    setJobs(event.target.checked?[...jobFilter.filter(p=>p!==value),value]:jobFilter.filter(p=>p!==value));
  });
  // The menu closes on Escape or a click elsewhere, like a dropdown.
  // The open menu ends above the bottom of the window, so its own scrollbar shows there is more instead of the page cutting it off.
  el('job-menu').addEventListener('toggle',()=>{
    const panel=el('job-panel');panel.style.maxHeight='';
    if(el('job-menu').open)panel.style.maxHeight=`${Math.max(160,Math.min(panel.offsetHeight,innerHeight-panel.getBoundingClientRect().top-16))}px`;
  });
  el('job-menu').addEventListener('keydown',event=>{if(event.key==='Escape' && el('job-menu').open){el('job-menu').open=false;el('job-summary').focus();}});
  document.addEventListener('click',event=>{if(el('job-menu').open && !el('job-menu').contains(event.target))el('job-menu').open=false;});
  // Desktop: a row's job icon adds that job to the filter (on phones the whole row opens the profile).
  el('entries').addEventListener('click',event=>{const icon=event.target.closest?.('button.job-icon');if(icon){event.preventDefault();addJob(`job:${icon.dataset.job}`);}});
  globalThis.addEventListener?.('pagehide',()=>{
    const board={mode:boardMode,sort,characterSort,presence,windowMinutes,search:el('character-filter').value,jobFilter,pageLimit,onlineFirst};
    try {history.replaceState({...history.state,board},'');} catch {}
    try {sessionStorage.setItem('player-list',JSON.stringify(board));} catch {}
    try {if(data)sessionStorage.setItem('player-list-rows',JSON.stringify({mode:shownMode,data,at:Date.now()-(performance.now()-receivedAt)}));} catch {}
  });
  document.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',()=>selectBoard(button.dataset.mode)));
  el('character-filter').addEventListener('input',renderBoard);
  el('more').addEventListener('click',()=>{pageLimit+=PAGE;renderBoard();});
  el('online-first').addEventListener('click',()=>{onlineFirst=!onlineFirst;renderBoard();});
  // Phones: the count and the online controls fill the job row's empty right side instead of a header row of their own.
  const phoneLayout=globalThis.matchMedia?.('(max-width:650px)'),tools=el('board-tools'),toolsHome=tools.parentElement;
  if(phoneLayout && toolsHome){
    const placeTools=()=>(phoneLayout.matches?el('job-filter-control'):toolsHome).append(tools);
    placeTools();phoneLayout.addEventListener('change',placeTools);
  }
  // Esc leaves the search box and keeps its text (a search field would otherwise clear itself).
  el('character-filter').addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();el('character-filter').blur();}});
  document.addEventListener('keydown',event=>{
    const target=event.target;
    if(event.key!=='/' || event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented || target?.isContentEditable
      || target?.closest?.('input,textarea,select'))return;
    event.preventDefault();el('character-filter').focus();el('character-filter').select?.();
  });
  el('entries').addEventListener('touchstart',event=>touchRow(event.target.closest?.('.entry') ?? null),{passive:true});
  for(const name of ['touchend','touchcancel'])el('entries').addEventListener(name,()=>{clearTimeout(touchTimer);touchTimer=setTimeout(()=>touchRow(null),1200);},{passive:true});
  document.querySelectorAll('[data-character-sort]').forEach(button=>button.addEventListener('click',()=>{
    if(!['name','level','recent'].includes(button.dataset.characterSort))return;
    characterSort=button.dataset.characterSort;renderBoard();
  }));
  globalThis.addEventListener?.('popstate',()=>selectBoard(boardParam(),'none'));
}
if(view==='board')el('presence').addEventListener('click',()=>{presence=PRESENCE[presence].next;renderBoard();});
if(view==='board') document.querySelectorAll('[data-sort]').forEach(button=>button.addEventListener('click',()=>{sort=button.dataset.sort;if(sorts.has(sort))renderBoard();}));
document.querySelectorAll('[data-window]').forEach(button=>button.addEventListener('click',()=>{
  const minutes=Number(button.dataset.window);if(![5,10,15,30,60].includes(minutes))return;windowMinutes=minutes;
  if(view==='board')renderBoard();else if(data?.player){renderPlayer();drawHistory();}
}));
if(view==='player') {
  document.querySelectorAll('[data-daily-days]').forEach(button=>button.addEventListener('click',()=>{
    const days=Number(button.dataset.dailyDays);if(![30,90,365].includes(days))return;
    dailyDays=days;
    document.querySelectorAll('[data-daily-days]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.dailyDays)===days)));
    drawHistory();
  }));
  const saved=savedBoardSettings();
  el('back-to-list').href=saved?`/?${saved.mode==='characters'?'mode=characters&':''}restore=list`:'/';
  el('current-level-only').addEventListener('change',e=>{currentLevelOnly=e.target.checked;if(data?.player){renderPlayer();drawHistory();}});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){tipDismissed=true;hideTip();}else if(e.key==='Tab')tipDismissed=false;});
  document.addEventListener('pointermove',e=>{if(!lastPointer || lastPointer.x!==e.clientX || lastPointer.y!==e.clientY)tipDismissed=false;lastPointer={x:e.clientX,y:e.clientY};});
  document.addEventListener('pointerdown',e=>{if(!e.target.closest?.('[data-tip-key]'))hideTip();});
  globalThis.addEventListener?.('scroll',hideTip,true);
  document.querySelectorAll('[data-chart]').forEach(b=>b.addEventListener('click',()=>{if(!['exp','percentage','pace','daily'].includes(b.dataset.chart))return;chartMode=b.dataset.chart;syncDailyHistory();drawHistory();}));
  document.querySelectorAll('[data-bucket]').forEach(b=>b.addEventListener('click',()=>{if(![60,300,1800].includes(Number(b.dataset.bucket)))return;bucketSeconds=Number(b.dataset.bucket);bucketDecided=true;drawHistory();updateBuilder();}));
  document.querySelectorAll('[data-chart-window]').forEach(b=>b.addEventListener('click',()=>{const minutes=Number(b.dataset.chartWindow);if(![15,30,60,720,1440].includes(minutes) || (minutes>=720)!==(bucketSeconds===1800))return;if(bucketSeconds===1800)longChartWindow=minutes;else chartWindow=minutes;drawHistory();updateBuilder();}));
  // The Pace pills on the chart and in the overlay builder are one choice, as the bar pills are.
  document.querySelectorAll('[data-pace-window]').forEach(b=>b.addEventListener('click',()=>{const minutes=Number(b.dataset.paceWindow);if(![5,10,15,30,60].includes(minutes))return;paceWindow=minutes;paceRange=paceRangeFor(paceRange,minutes);drawHistory();updateBuilder();}));
  document.querySelectorAll('[data-pace-range]').forEach(b=>b.addEventListener('click',()=>{const minutes=Number(b.dataset.paceRange);if(![5,10,15,30,60,120].includes(minutes))return;paceRange=minutes;drawHistory();updateBuilder();}));
  document.querySelectorAll('[data-line-window]').forEach(b=>b.addEventListener('click',()=>{if(![5,10,15,30,60].includes(Number(b.dataset.lineWindow)))return;lineWindow=Number(b.dataset.lineWindow);drawHistory();}));
  globalThis.addEventListener?.('resize',()=>{renderPlayer();drawHistory();rosterEdges();scalePreview();});
  const builder={...overlayOptions(''),animation:sceneryOn?'on':'off'},SIZES={card:[500,160],bar:[500,160],rates:[500,110],chart:[500,180]};
  let animationChosen=false;
  syncOverlayMotion=on=>{if(!animationChosen){builder.animation=on?'on':'off';updateBuilder();}};
  const frame=el('overlay-preview');
  const overlayURL=()=>{
    const q=new URLSearchParams();
    const chartOnly=new Set(builder.layout==='chart'?[]:['plot','pacerange','pacewindow']);  // Only the EXP chart reads them.
    for(const [key,allowed] of Object.entries(OVERLAY_CHOICES))if(builder[key]!==allowed[0] && !chartOnly.has(key))q.set(key,builder[key]);
    for(const key of OVERLAY_COLORS)if(builder[key])q.set(key,builder[key]);
    OverlayStats.query(q,builder);
    if(el('overlay-character').value)q.set('character',el('overlay-character').value);
    return `${location.origin}/live/overlay/${encodeURIComponent(channel)}${String(q)?'?'+q:''}`;
  };
  function scalePreview() {
    const scale=Math.min(1,((el('overlay-stage').clientWidth || 524)-26)/frame.width);
    frame.style.transform=`scale(${scale})`;el('overlay-stage').style.height=`${Math.ceil(frame.height*scale)+26}px`;
  }
  // The overlay builder transfers the chart's interval and window, including the opening choice. It always opens on
  // General; a profile that opens on Pace preselects Pace as the EXP chart's graph, should that layout be picked.
  syncBuilder=pace=>{if(pace)builder.plot='pace';updateBuilder();};
  function updateBuilder() {
    builder.interval=String(bucketSeconds);builder.range=String(bucketSeconds===1800?longChartWindow:chartWindow);
    builder.pacewindow=String(paceWindow);builder.pacerange=String(paceRange);
    OverlayStats.editor(el('overlay-stat-controls'),builder,false,updateBuilder);
    const url=overlayURL(),[defaultWidth,fullHeight]=SIZES[builder.layout];
    const width=OverlayStats.statWidth(builder,defaultWidth);
    const height=fullHeight-(compactOverlayHeader(builder)?14:0)-(builder.updated==='off'?21:0);
    el('overlay-url').value=url;el('overlay-link').href=url;el('overlay-size').textContent=`OBS size · ${width} × ${height}`;el('copy-status').textContent='';
    document.querySelectorAll('[data-option] button').forEach(b=>{
      const key=b.closest('[data-option]').dataset.option;
      const selected=key==='showlevel'?OverlayStats.levelMode(builder):builder[key];
      if(key==='showlevel'){
        b.disabled=OverlayStats.statCount(builder)===1;
        b.title=b.disabled?'The level badge is hidden with one stat.':'';
      }
      b.setAttribute('aria-pressed',String(selected===b.dataset.value && (key!=='theme' || !OVERLAY_COLORS.some(color=>builder[color]))));
    });
    document.querySelectorAll('[data-color]').forEach(input=>{input.value='#'+(builder[input.dataset.color] ?? THEME_COLORS[builder.theme][input.dataset.color]);});
    document.querySelectorAll('[data-for-layout]').forEach(row=>{row.hidden=!row.dataset.forLayout.split(' ').includes(builder.layout);});
    // The EXP chart chooses Bars (interval and window) or Pace (1 or 2 hours); the General card always has bars.
    const pace=builder.layout==='chart' && builder.plot==='pace';
    el('overlay-plot').hidden=builder.layout!=='chart';el('overlay-pace-window').hidden=!pace;el('overlay-pace-range').hidden=!pace;
    el('overlay-bar-interval').hidden=pace;el('overlay-bar-window').hidden=pace;
    frame.width=width;frame.height=height;scalePreview();
    // The preview is this site's own overlay page, so options apply in place without reloading it.
    const character=el('overlay-character').value || '';
    if((frame.dataset.character ?? '')!==character){
      frame.dataset.character=character;frame.dataset.loaded='';frame.src=url;
    } else if(frame.dataset.loaded)frame.contentWindow?.applyOverlay?.(builder);else if(!frame.src)frame.src=url;
  }
  frame.addEventListener('load',()=>{frame.dataset.loaded='true';frame.contentWindow?.applyOverlay?.(builder);});
  el('overlay-character').addEventListener('change',updateBuilder);
  document.querySelectorAll('[data-option] button').forEach(b=>b.addEventListener('click',()=>{
    const key=b.closest('[data-option]').dataset.option;if(!OVERLAY_CHOICES[key]?.includes(b.dataset.value))return;
    if(key==='animation')animationChosen=true;
    if(key==='theme')for(const color of OVERLAY_COLORS)delete builder[color];
    builder[key]=b.dataset.value;updateBuilder();
  }));
  document.querySelectorAll('[data-color]').forEach(input=>input.addEventListener('input',()=>{builder[input.dataset.color]=input.value.slice(1).toLowerCase();updateBuilder();}));
  el('overlay-randomize').addEventListener('click',()=>{
    for(const key of OVERLAY_COLORS)delete builder[key];
    Object.assign(builder,{theme:'night'},randomOverlayColors());updateBuilder();
  });
  el('overlay-reset').addEventListener('click',()=>{for(const key of OVERLAY_COLORS)delete builder[key];updateBuilder();});
  updateBuilder();
  el('diagnostics').href=`/dashboard/${channel}`;el('history-link').href=`/dashboard/${channel}`;
  const track=el('roster-track'),all=el('roster-all');
  const modified=e=>e.ctrlKey || e.metaKey || e.shiftKey || e.altKey;
  let drag=null,suppressClick=false;
  track.addEventListener('wheel',e=>{
    if(modified(e) || e.deltaX || !e.deltaY)return;
    const before=track.scrollLeft,max=track.scrollWidth-track.clientWidth;
    const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?track.clientWidth:1);
    if(max<=1 || delta<0 && before<=1 || delta>0 && before>=max-1)return;
    track.scrollLeft=Math.max(0,Math.min(max,before+delta));
    if(track.scrollLeft!==before)e.preventDefault();
  },{passive:false});
  const finishDrag=e=>{
    if(!drag || e.pointerId!==drag.id)return;
    const id=drag.id;drag=null;delete track.dataset.dragging;
    if(track.hasPointerCapture(id))track.releasePointerCapture(id);
  };
  track.addEventListener('pointerdown',e=>{
    suppressClick=false;
    if(e.pointerType!=='mouse' || e.isPrimary===false || e.button!==0 || modified(e) || track.scrollWidth<=track.clientWidth+1)return;
    drag={id:e.pointerId,x:e.clientX,left:track.scrollLeft,moved:false};
  });
  track.addEventListener('pointermove',e=>{
    if(!drag || drag.id!==e.pointerId)return;
    if(!(e.buttons&1) || modified(e)){finishDrag(e);return;}
    const distance=e.clientX-drag.x;
    if(!drag.moved && Math.abs(distance)<6)return;
    if(!drag.moved){drag.moved=true;suppressClick=true;track.dataset.dragging='true';track.setPointerCapture(e.pointerId);}
    e.preventDefault();track.scrollLeft=drag.left-distance;
  });
  for(const type of ['pointerup','pointercancel','lostpointercapture'])track.addEventListener(type,finishDrag);
  track.addEventListener('pointerleave',e=>{if(drag && !drag.moved)finishDrag(e);});
  track.addEventListener('dragstart',e=>{if(drag)e.preventDefault();});
  // Capture phase prevents the character link from handling the click after a drag.
  track.addEventListener('click',e=>{
    if(!suppressClick || e.detail===0 || e.button!==0 || modified(e))return;
    suppressClick=false;e.preventDefault();e.stopImmediatePropagation();
  },true);
  track.addEventListener('scroll',rosterEdges,{passive:true});
  track.addEventListener('keydown',e=>{
    const links=[...track.querySelectorAll('a')],at=links.indexOf(document.activeElement);
    const next={ArrowRight:at+1,ArrowLeft:at-1,Home:0,End:links.length-1}[e.key];
    if(at<0 || next==null || !links[next])return;
    e.preventDefault();links[next].focus();links[next].scrollIntoView({block:'nearest',inline:'nearest'});
  });
  el('roster-search').addEventListener('input',filterRoster);
  // The whole Next level card opens the planner; its pencil stays the keyboard's way in.
  el('eta-stat')?.addEventListener('click',e=>{if(el('planner') && !e.target.closest('button'))el('planner').showPopover();});
  el('planner')?.addEventListener('toggle',async e=>{
    if(e.newState!=='open')return;
    loadExpTable();
    // Starts from the EXP / hour the card shows (the chosen window's), else the pace estimate.
    const shownRate=el('rate-label').textContent.startsWith('EXP')?Number((el('rate').dataset.fullNumber ?? '').replace(/\D/g,''))||null:null;
    (await import('/static/local/level-plan.js')).openPlanner(el('planner-body'),await expTable,{...plannerState,rate:shownRate ?? plannerState.rate});
  });
  all.addEventListener('toggle',()=>{if(all.open){el('roster-search').value='';filterRoster();el('roster-search').focus();}});
  all.addEventListener('keydown',e=>{if(e.key==='Escape' && all.open){e.stopPropagation();all.open=false;all.querySelector('summary').focus();}});
  document.addEventListener('pointerdown',e=>{if(all.open && !all.contains(e.target))all.open=false;});
  globalThis.addEventListener?.('popstate',()=>selectCharacter(characterParam(),'none'));
  el('copy-overlay').addEventListener('click',async()=>{const [width,height]=SIZES[builder.layout];try {await navigator.clipboard.writeText(overlayURL());el('copy-status').textContent=`Copied · use a ${width} × ${height} Browser Source`;}catch{el('copy-status').textContent='Select the URL above and copy it';}});
}
function render() { if(view==='board')renderBoard();else {renderPlayer();if(view==='player'){renderRoster();drawHistory();}} }
// A Streamers/Characters switch lands all at once with a short cross-fade, never seen half rebuilt.
let fadeTransition=null;
function crossFade(update,slow=false) {
  if(!sceneryOn || !document.startViewTransition || !globalThis.matchMedia?.('(prefers-reduced-motion: no-preference)').matches){update();return;}
  const transition=fadeTransition=document.startViewTransition(update),root=document.documentElement;
  if(slow)root.dataset.fade='slow';else delete root.dataset.fade;
  // A newer transition skips this one; only the latest may clear the slower timing.
  transition.finished.finally(()=>{if(fadeTransition===transition)delete root.dataset.fade;});
}
// Unchanged panels look identical in both snapshots, so only the text and bars that change visibly fade.
// Stays armed through "preparing saved history" replies until the character's own numbers arrive.
function fadeSwitch(update) { if(!characterFade){update();return;}if(data?.player)characterFade=false;crossFade(update,true); }
const zoneSelect=view==='overlay'?null:el('timezone');
if(zoneSelect) {
  const local=new Intl.DateTimeFormat().resolvedOptions().timeZone,zones=Intl.supportedValuesOf?.('timeZone') ?? [];
  const option=(value,text)=>{const o=node('option','',text);o.value=value;return o;};
  zoneSelect.append(option('',`${local.replaceAll('_',' ')} (local)`),...(zones.includes('UTC')?zones:['UTC',...zones]).map(z=>option(z,z.replaceAll('_',' '))));
  zoneSelect.value=timeZone ?? '';
  zoneSelect.addEventListener('change',()=>{
    setTimeZone(zoneSelect.value);
    try {if(zoneSelect.value)localStorage.setItem('timezone',zoneSelect.value);else localStorage.removeItem('timezone');} catch {}
    if(data)render();
  });
}
if(view==='overlay')applyOverlay(overlayOptions(location.search));
poll();setInterval(()=>{
  if(selecting())return;
  if(deferredRender){deferredRender=false;if(data)render();}
  else if(view==='board')renderBoard();else renderPlayer();
  if(view==='player')rosterAges();
},1000);

// Decorative MapleStory mobs (sprites credited in README) wander along the first card: hover flinches, a click does something random.
const MOBS=['snail','blue-snail','red-snail','shroom','slime','orange-mushroom','ribbon-pig','stump','green-mushroom','lupin','pig'],BOSSES=['mano','mushmom'];
const pick=list=>list[Math.floor(Math.random()*list.length)],sprite=(slug,action)=>`/static/mobs/${slug}-${action}.${slug==='slime'?'webp':'gif'}`;  // The slime's soft edges need WebP alpha; as GIF they dither.
function spawnBoss() {
  // A rare faded boss floats slowly across the background behind the cards: a steady drift (translate) plus a gentle bob and sway (transform).
  const boss=node('img','boss'),ltr=Math.random()<.5,[from,to]=ltr?[-150,innerWidth+150]:[innerWidth+150,-150],y=innerHeight*(.08+Math.random()*.32);
  boss.src=sprite(pick(BOSSES),'stand');boss.alt='';document.body.prepend(boss);
  boss.animate([{translate:`${from}px ${y}px`},{translate:`${to}px ${y+(Math.random()-.5)*160}px`}],{duration:28000}).finished.then(()=>boss.remove());
  boss.animate([{transform:'translateY(-14px) rotate(-7deg)'},{transform:'translateY(14px) rotate(7deg)'}],{duration:3200,iterations:Infinity,direction:'alternate',easing:'ease-in-out'});
}
function spawnMob(lane) {
  const slug=pick(MOBS),mob=node('div','mob'),img=node('img');img.alt='';img.draggable=false;img.src=sprite(slug,'move');mob.append(img);
  img.decode().then(()=>{
    if(document.hidden || lane.querySelectorAll('.mob').length>=3)return;
    lane.append(mob);
    // Sprites face left, so walking right mirrors the mob. It walks until half its body hangs over the card's edge.
    const half=img.naturalWidth/2,width=lane.clientWidth,right=Math.random()<.5;
    const at=f=>`translateX(${right?half+f*(width-half):(width-half)*(1-f)}px) scaleX(${right?-1:1})`;
    const walk=mob.animate([{transform:at(0)},{transform:at(1)}],{duration:(width-half)/(25+Math.random()*15)*1000,fill:'forwards'});
    let gone=false;
    const end=(frames,duration)=>{gone=true;walk.pause();img.style.pointerEvents='none';img.animate(frames,{duration,easing:'ease-in',fill:'forwards'}).finished.then(()=>mob.remove());};
    const fall=()=>{img.src=sprite(slug,'hit');end([{transform:'none'},{transform:`translate(-${half+10}px,260px) rotate(-110deg)`,opacity:0}],900);};
    const die=()=>{
      img.src=sprite(slug,'die');
      end([{opacity:1},{opacity:1,offset:.6},{opacity:0}],1100);
    };
    const hop=()=>img.animate([{transform:'none'},{transform:'translateY(-28px)'},{transform:'none'}],{duration:450,easing:'ease-out'});
    const reactions=[()=>walk.updatePlaybackRate(3),hop,fall,die];
    walk.finished.then(()=>{if(!gone)fall();});
    img.addEventListener('pointerenter',()=>{
      if(gone || walk.playState!=='running')return;
      walk.pause();img.src=sprite(slug,'hit');
      setTimeout(()=>{if(!gone){img.src=sprite(slug,'move');walk.play();}},500);
    });
    img.addEventListener('click',()=>{
      if(gone)return;
      const hit=node('span','mob-hit',String(7+Math.floor(Math.random()*40)));
      hit.style.left=`${mob.getBoundingClientRect().left-lane.getBoundingClientRect().left}px`;hit.style.bottom=`${img.height+4}px`;lane.append(hit);setTimeout(()=>hit.remove(),1000);
      pick(reactions)();
    });
  },()=>{});  // A sprite that fails to load is simply skipped.
}
// Every 10–45 s, whether or not others are still walking: occasionally a boss (one at a time), otherwise a mob, at most 3 at once.
function wander(lane) {
  if(!document.hidden && sceneryOn) {
    if(Math.random()<1/12 && !document.querySelector('.boss'))spawnBoss();
    else if(lane.querySelectorAll('.mob').length<3)spawnMob(lane);
  }
  setTimeout(()=>wander(lane),10000+Math.random()*35000);
}
const sceneryTabs=view==='overlay'?[]:[el('scenery-toggle'),el('scenery-toggle-about')].filter(Boolean);
function setScenery(on) {
  sceneryOn=on;
  try {if(on)localStorage.removeItem('scenery');else localStorage.setItem('scenery','off');} catch {}
  NumberTween.enabled=on;
  for(const tab of sceneryTabs){tab.setAttribute('aria-pressed',String(on));tab.title=on?'Hide town background, mobs and animations':'Show town background, mobs and animations';}
  TownBackground.set(on);
  syncOverlayMotion?.(on);
  if(on)return;
  document.querySelectorAll('.mob-lane .mob, .boss').forEach(mob=>mob.remove());
}
for(const tab of sceneryTabs){tab.setAttribute('aria-pressed',String(sceneryOn));tab.title=sceneryOn?'Hide town background, mobs and animations':'Show town background, mobs and animations';tab.addEventListener('click',()=>setScenery(!sceneryOn));}
// No matchMedia (the Node tests) or reduced motion: no mobs. Never on the OBS overlay.
if(view!=='overlay' && globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches===false) {
  const board=document.querySelector('.board'),lane=node('div','mob-lane');lane.setAttribute('aria-hidden','true');
  if(board){
    board.before(lane);setTimeout(()=>wander(lane),3000);
    let frozen=[];
    document.addEventListener('visibilitychange',()=>{
      if(document.hidden) {
        const animations=[...lane.getAnimations({subtree:true}),...(document.querySelector('.boss')?.getAnimations() ?? [])];
        frozen=animations.filter(a=>a.playState==='running' || a.playState==='paused').map(a=>[a,a.playbackRate]);
        // Zero speed also keeps a hover timeout's play() from restarting movement while hidden.
        frozen.forEach(([a])=>{a.playbackRate=0;});
      } else {
        frozen.forEach(([a,rate])=>{a.playbackRate=rate;});frozen=[];
      }
    });
  }
}
