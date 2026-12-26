import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
process.env.TZ='America/Toronto';  // The expected local times below, also on GitHub's UTC machines.
const source=readFileSync(new URL('../src/exp_tracker/web/product.js',import.meta.url),'utf8');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.dataset={};this.attributes={};this.style={setProperty(k,v){this[k]=v;},removeProperty(k){delete this[k];}};this.value='';Object.defineProperty(this,'parentElement',{value:null,writable:true});}
  append(...c){for(const child of c)if(typeof child==='object')child.parentElement=this;this.children.push(...c);}replaceChildren(...c){this.children=[];this.append(...c);}
  get lastElementChild(){return this.children.at(-1);}
  querySelector(){return null;}querySelectorAll(){return [];}contains(){return false;}focus(){}scrollIntoView(){}
  setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,v,options){(this.listeners??={})[k]=v;(this.listenerOptions??={})[k]=options;}
  insertAdjacentHTML(position,html){(this.insertions??=[]).push({position,html});}
  getBoundingClientRect(){return this.bounds??{left:100,top:200,bottom:220,width:100,height:20};}
}
function page(view='overlay',fetcher=()=>new Promise(()=>{}),search='',api=null,random=Math.random,decodeImage=()=>Promise.resolve(),storage=new Map(),clock=Date,historyState=null,navigationType=historyState?'back_forward':'navigate'){
  const elements={},timers=[],events={},visits=[],images=[],sky=new Element('div'),snowHeaders=[new Element('header')];
  snowHeaders[0].parentElement=new Element('section');
  const buttons=[5,10,15,30,60].map(minutes=>{const button=new Element();button.dataset.window=String(minutes);return button;});
  const bucketButtons=[60,300,1800].map(seconds=>Object.assign(new Element(),{dataset:{bucket:String(seconds)}}));
  const paceWindowButtons=[5,10,15,30,60].map(m=>Object.assign(new Element(),{dataset:{paceWindow:String(m)}}));
  const paceRangeButtons=[5,10,15,30,60,120].map(m=>Object.assign(new Element(),{dataset:{paceRange:String(m)}}));
  const chartButtons=[15,30,60,720,1440].map(minutes=>Object.assign(new Element(),{dataset:{chartWindow:String(minutes)}}));
  const colorInputs=['background','header','graph','bar','text','level','badge'].map(color=>Object.assign(new Element('input'),{dataset:{color}}));
  const themeButtons=['night','day','red','green','blue','purple'].map(value=>Object.assign(new Element('button'),{dataset:{value},closest:()=>({dataset:{option:'theme'}})}));
  const chartLayoutButton=Object.assign(new Element('button'),{dataset:{value:'chart'},closest:()=>({dataset:{option:'layout'}})});
  const overlayButtons=Object.entries({title:['site','tracker','none'],name:['both','character','twitch','none'],corners:['rounded','square'],updated:['on','off'],animation:['on','off'],showlevel:['on','off'],layout:['card','bar','rates']}).flatMap(([option,values])=>values.map(value=>Object.assign(new Element('button'),{dataset:{value},closest:()=>({dataset:{option}})})));
  const characterSortButtons=['name','level','recent'].map(value=>Object.assign(new Element(),{dataset:{characterSort:value}}));
  const pathname=view==='overlay'?'/live/overlay/alpha':view==='board'?'/':'/stream/alpha';
  const modes=['streamers','characters'].map(mode=>{const button=new Element();button.dataset.mode=mode;return button;});
  const context=vm.createContext({Intl,queueMicrotask,Date:clock,BigInt,AbortController,URL,URLSearchParams,ResizeObserver:class {observe(){}},Math:Object.assign(Object.create(Math),{random}),performance:{now:()=>0,getEntriesByType:()=>[{type:navigationType}]},
    location:{pathname,search,href:'http://127.0.0.1:8765'+pathname+search,origin:'http://127.0.0.1:8765'},innerWidth:390,innerHeight:700,
    history:{state:historyState,length:1,go:steps=>visits.push(['go',steps]),pushState:(s,t,u)=>{context.history.state=s;context.history.length++;visits.push(['push',String(u)]);},replaceState:(s,t,u)=>{context.history.state=s;visits.push(['replace',String(u)]);}},
    sessionStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value)},
    localStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
    navigator:{},addEventListener:(name,fn)=>{events[name]=fn;},document:{documentElement:{dataset:api==null?{}:{api}},body:Object.assign(new Element('body'),{dataset:view==='overlay'?{view}:{view,loading:''}}),hidden:false,addEventListener:(name,fn)=>{events[name]=fn;},getElementById:id=>elements[id]??=new Element(),
      querySelector:selector=>selector==='.sky'?sky:null,
      querySelectorAll:selector=>selector==='.board > .board-header'?snowHeaders:selector==='[data-color]'?colorInputs:selector==='[data-option] button'?[...themeButtons,chartLayoutButton,...overlayButtons]:selector==='[data-window]'?buttons:selector==='[data-mode]'?modes:selector==='[data-bucket]'?bucketButtons:selector==='[data-pace-window]'?paceWindowButtons:selector==='[data-pace-range]'?paceRangeButtons:selector==='[data-chart-window]'?chartButtons:selector==='[data-character-sort]'?characterSortButtons:[],createElement:tag=>Object.assign(new Element(tag),tag==='img'?{decode(){images.push(this);return decodeImage(this.src);}}:{}),createElementNS:(ns,tag)=>new Element(tag)},
    fetch:(url,options)=>url==='/static/local/community-exp.json'?Promise.resolve({ok:true,json:async()=>JSON.parse(readFileSync(new URL('../src/exp_tracker/data/community-exp-v2.json',import.meta.url),'utf8'))}):fetcher(url,options),setInterval:()=>{},setTimeout:(fn,delay)=>{timers.push(delay);return timers.length;},clearTimeout:()=>{}});
  vm.runInContext(readFileSync(new URL('../src/exp_tracker/web/number-tween.js',import.meta.url),'utf8'),context);
  vm.runInContext(readFileSync(new URL('../src/exp_tracker/web/overlay-style.js',import.meta.url),'utf8'),context);
  vm.runInContext(readFileSync(new URL('../src/exp_tracker/web/overlay-stats.js',import.meta.url),'utf8'),context);
  vm.runInContext(readFileSync(new URL('../src/exp_tracker/web/exp-bars.js',import.meta.url),'utf8'),context);
  if(view!=='overlay')vm.runInContext(readFileSync(new URL('../src/exp_tracker/web/town-background.js',import.meta.url),'utf8'),context);
  vm.runInContext(source,context);
  // Most cases below were written against the original 5 minute card and chart windows with 1 minute bars.
  if(view==='player' && !search.includes('defaults'))vm.runInContext('windowMinutes=5;lineWindow=5;chartWindow=5;bucketSeconds=60;bucketDecided=true',context);
  return {context,elements,timers,buttons,colorInputs,themeButtons,chartLayoutButton,overlayButtons,bucketButtons,paceWindowButtons,paceRangeButtons,chartButtons,characterSortButtons,modes,events,visits,images,sky,snowHeaders,run:expression=>vm.runInContext(expression,context),render:player=>{context.fixture={player};vm.runInContext('data=fixture;receivedAt=0;renderPlayer()',context);}};
}
function player(changes={}){return {channel:'alpha',character:{label:'Main'},source_kind:'twitch',reading:{exp:'71441',percentage:'5.90',bp:590,evidence:'strict_full',timestamp:'2026-01-01T00:00:00Z',level:{value:60,status:'agreement'}},
  age_seconds:1,stale:false,stale_after_seconds:45,activity:{state:'waiting'},segment:{readings:3,difference_percentage_points:'0.05',span_seconds:{approximate:30}},
  estimates:{exp_per_hour:{value:{approximate:2000},requirement:{version:'test'},hypotheses:{}},percentage_per_hour:{value:{approximate:12}},eta:{seconds:{approximate:900}}},...changes};}

test('leaderboard tweens take 1.75 seconds while player pages and public overlays keep 3.5 seconds',()=>{
  assert.equal(page('board').run('NumberTween.duration'),1750);
  assert.equal(page('player').run('NumberTween.duration'),3500);
  assert.equal(page('overlay').run('NumberTween.duration'),3500);
});

test('reused rows update name sizing through CSSOM under the public CSP',()=>{
  const p=page('board');
  const element=(attributes,cssText)=>({nodeName:'A',nodeType:1,childNodes:[],
    style:{get cssText(){return cssText;},set cssText(value){cssText=value;attributes.style=value;}},
    get attributes(){return Object.entries(attributes).map(([name,value])=>({name,value}));},
    getAttribute:name=>attributes[name]??null,hasAttribute:name=>name in attributes,
    setAttribute(name,value){assert.notEqual(name,'style','CSP blocks style attributes');attributes[name]=value;},
    removeAttribute(name){delete attributes[name];if(name==='style')this.style.cssText='';}});
  const fit='--fit: 0.1300;';
  // Font arrival adds a style; sorting replaces it. A blocked attribute can already equal the new value.
  for(const [attributes,cssText] of [[{},''],[{style:'--fit: 0.3793;'},'--fit: 0.3793;'],[{style:fit},'--fit: 0.3793;']]){
    p.context.live=element({...attributes,title:'CharA','data-old':'remove'},cssText);
    p.context.fresh=element({style:fit,title:'CharB'},fit);
    p.run('patch(live,fresh)');assert.equal(p.context.live.style.cssText,fit);
    assert.equal(p.context.live.getAttribute('title'),'CharB');assert.equal(p.context.live.hasAttribute('data-old'),false);
    p.context.fresh=element({title:'CharC'},'');p.run('patch(live,fresh)');assert.equal(p.context.live.style.cssText,'');
  }
});

test('profile chart opens on 1 min bars while EXP is being read, else on 24h, and a pressed interval stays',async()=>{
  // perMinute: EXP gained each minute of the last hour, read every 20 s.
  const opened=async(minutesAgo,served='2026-01-01T12:00:00Z',changes={},trackedHours=0,perMinute=0)=>{
    const reading={...player().reading,timestamp:new Date(Date.parse(served)-minutesAgo*60000).toISOString(),...changes};
    const at=s=>new Date(Date.parse(served)-s*1000).toISOString();
    const tracked_history={as_of:served,buckets:Array.from({length:48},(_,i)=>({chart_value:i<trackedHours*2?{approximate:5000}:null})),
      chart_intervals:perMinute?Array.from({length:180},(_,i)=>({start:at(3600-i*20),end:at(3580-i*20),value:{approximate:perMinute/3}})):[]};
    const p=page('player',async()=>({ok:true,json:async()=>({player:player({reading}),served_at:served,tracked_history})}),'?defaults');
    await new Promise(setImmediate);return p;
  };
  assert.equal((await opened(2)).run('bucketSeconds'),60);
  // The overlay builder follows the opening choice: the overlay's own default (1 min, 60 min) needs no parameters.
  assert.doesNotMatch((await opened(2)).elements['overlay-url'].value,/interval=/);
  assert.match((await opened(30)).elements['overlay-url'].value,/interval=1800&range=1440/);
  assert.equal((await opened(10)).run('bucketSeconds'),60);
  assert.equal((await opened(11)).run('bucketSeconds'),1800);  // The last hour would be mostly empty.
  // Only the % read: it depends on how many 0.01% steps a minute's bar holds. Lv. 92 (a 5,265 EXP step) gaining one a
  // minute is a picket fence in 1 min bars: 5 min bars, or 24h. The chart stays on bars (the small view shows Pace); the
  // overlay builder stays on General (a URL without options), with Pace preselected for the EXP chart layout.
  const pct=to_next=>({exp:null,evidence:'strict_percentage_only',estimated_exp:{value:{approximate:1000000},requirement:{to_next}}});
  const high=await opened(2,undefined,pct(52650000),0,5265);
  assert.equal(high.run('chartMode'),'exp');assert.equal(high.run('bucketSeconds'),300);
  assert.doesNotMatch(high.elements['overlay-url'].value,/layout=|plot=|pace/);  // General, with its bars' interval only.
  high.chartLayoutButton.listeners.click();assert.match(high.elements['overlay-url'].value,/\?layout=chart&plot=pace&/);
  assert.equal((await opened(2,undefined,pct(52650000),3.5,5265)).run('bucketSeconds'),300);
  assert.equal((await opened(2,undefined,pct(52650000),4,5265)).run('bucketSeconds'),1800);  // A day worth showing.
  // Lv. 79 (a 333 EXP step) gaining 3,000 a minute holds 9 steps per bar: 1 min bars, as with exact EXP.
  const mid=await opened(2,undefined,pct(3330000),0,3000);
  assert.equal(mid.run('chartMode'),'exp');assert.equal(mid.run('bucketSeconds'),60);
  // A new stream with under 5 filled bars is judged by the cards' recent pace.
  const fresh=changes=>opened(2,undefined,changes,0,0);
  const early=await page('player',async()=>({ok:true,json:async()=>({player:player({reading:{...player().reading,timestamp:'2026-01-01T11:58:00Z',...pct(52650000)},
    responsive_pace:{estimates:{exp_per_hour:{value:{approximate:300000}}}}}),served_at:'2026-01-01T12:00:00Z',tracked_history:{as_of:'2026-01-01T12:00:00Z',buckets:[],chart_intervals:[]}})}),'?defaults');
  await new Promise(setImmediate);assert.equal(early.run('bucketSeconds'),300);  // 5K a minute: about 1 step.
  assert.equal((await fresh(pct(null))).run('chartMode'),'exp');  // Unknown requirement: bars.
  assert.equal((await opened(30,undefined,pct(52650000),0,5265)).run('chartMode'),'exp');  // Offline: the day.
  assert.equal((await opened(2)).run('chartMode'),'exp');
  assert.equal((await opened(2,undefined,{},8)).run('bucketSeconds'),60);  // Exact EXP: minutes stay meaningful.
  assert.equal((await opened(30,undefined,pct(52650000))).run('bucketSeconds'),1800);
  const p=await opened(2);
  p.bucketButtons[1].listeners.click();assert.equal(p.run('bucketSeconds'),300);
  p.render(player({reading:{...player().reading,timestamp:'2025-12-30T00:00:00Z'}}));assert.equal(p.run('bucketSeconds'),300);
});

test('Streamers polls name the list version held, keep rows left out with their ages advanced, and take the new order',async()=>{
  const row=(channel,age,changes={})=>player({channel,age_seconds:age,responsive_pace:{age_seconds:age,active:false},...changes});
  const urls=[],replies=[
    {players:[row('alpha',10),row('beta',20)],served_at:'2026-01-01T00:00:00Z',players_revision:'aaaaaaaaaaaaaaaa'},
    {players:[row('beta',1,{stale:true})],since:'aaaaaaaaaaaaaaaa',channels:['beta','alpha'],served_at:'2026-01-01T00:00:04Z',players_revision:'bbbbbbbbbbbbbbbb'},
    {players:[],since:'0000000000000000',served_at:'2026-01-01T00:00:08Z',players_revision:'cccccccccccccccc'},
  ];
  const b=page('board',async url=>{urls.push(String(url));return {ok:true,status:200,json:async()=>replies.shift()};});
  await new Promise(setImmediate);
  assert.ok(!urls[0].includes('since='));
  b.context.performance.now=()=>4000;await b.run('poll()');
  assert.match(urls[1],/since=aaaaaaaaaaaaaaaa/);
  const players=b.run('data.players');
  assert.deepEqual(players.map(p=>p.channel),['beta','alpha']);
  assert.equal(players[0].stale,true);assert.equal(players[0].age_seconds,1);  // Sent: taken as is.
  assert.equal(players[1].age_seconds,14);assert.equal(players[1].responsive_pace.age_seconds,14);  // Kept: 4 s older.
  // A reply for a version this page doesn't hold is never merged; the next poll asks for the full list.
  b.context.performance.now=()=>8000;await b.run('poll()');
  assert.equal(b.run('data.players_revision'),null);assert.equal(b.run('data.players.length'),2);
});

test('profile broadcast uptime ticks through status refresh expiry until the stream is offline',()=>{
  const p=page('player'),now='2026-01-01T12:00:00Z';
  const live={status:'live',started_at:'2026-01-01T09:47:00Z',valid_until:'2026-01-01T12:02:00Z'};
  const show=status=>{
    p.context.fixture={served_at:now,player:player({twitch:status})};
    p.run('data=fixture;receivedAt=0;renderPlayer()');
  };
  show(live);
  assert.equal(p.elements['stream-uptime'].hidden,false);
  assert.equal(p.elements['stream-uptime-text'].textContent,'2h 13m 0s');
  assert.equal(p.elements['stream-uptime'].attributes['aria-label'],'Live for 2h 13m 0s');
  p.context.performance.now=()=>47000;p.run('renderPlayer()');
  assert.equal(p.elements['stream-uptime-text'].textContent,'2h 13m 47s');
  p.context.performance.now=()=>59999;p.run('renderPlayer()');
  assert.equal(p.elements['stream-uptime-text'].textContent,'2h 13m 59s');
  p.context.performance.now=()=>60000;p.run('renderPlayer()');
  assert.equal(p.elements['stream-uptime-text'].textContent,'2h 14m 0s');
  p.context.performance.now=()=>120000;p.run('renderPlayer()');
  assert.equal(p.elements['stream-uptime'].hidden,false);
  assert.equal(p.elements['stream-uptime-text'].textContent,'2h 15m 0s');
  p.context.performance.now=()=>0;
  for(const status of [undefined,{...live,status:'offline'},{...live,status:'unknown'},
    {...live,started_at:null},{...live,started_at:'bad'},{...live,started_at:'2026-01-01T12:01:00Z'}]) {
    show(status);
    assert.equal(p.elements['stream-uptime'].hidden,true);
    assert.equal(p.elements['stream-uptime-text'].textContent,'');
    assert.equal(p.elements['stream-uptime'].attributes['aria-label'],'');
  }
  show({...live,started_at:'2026-01-01T11:59:40Z',source:'synthetic_demo'});
  assert.equal(p.elements['stream-uptime-text'].textContent,'20s');
  assert.match(p.elements['stream-uptime'].title,/Simulated broadcast/);
  show({...live,started_at:'2026-01-01T11:59:00Z'});
  assert.equal(p.elements['stream-uptime-text'].textContent,'1m 0s');
  show({...live,started_at:'2026-01-01T11:00:00Z'});
  assert.equal(p.elements['stream-uptime-text'].textContent,'1h 0m 0s');
  for(const view of ['board','overlay'])assert.equal(page(view).elements['stream-uptime'],undefined);
});

test('background reveals only after both chosen layers decode, independent of data; broken images keep the navy fallback',async()=>{
  const layers={sleepywood:['sleepywood.webp','sleepywood-forest.webp'],kerning:['kerning.webp','kerning-sky.webp'],'forgotten-hollow':['forgotten-hollow.webp'],happyville:['happyville.webp','happyville-lights.svg','happyville-sleigh.webp','happyville-sky-mask.webp']};
  for(const [town,files] of Object.entries(layers)) {
    const pending=[];
    const p=page('board',undefined,`?background=${town}`,null,Math.random,()=>new Promise(resolve=>pending.push(resolve)));
    assert.deepEqual(p.images.map(image=>image.src),files.map(file=>`/static/${file}`));
    assert.equal(p.run('document.body.dataset.backgroundState'),'loading');
    for(const resolve of pending.slice(1))resolve();
    await settle();assert.equal(p.run('document.body.dataset.backgroundState'),'loading');
    pending[0]();await settle();assert.equal(p.run('document.body.dataset.backgroundState'),'ready');
    assert.equal(p.run("'loading' in document.body.dataset"),true);
  }
  const broken=page('board',undefined,'',null,Math.random,()=>Promise.reject(new Error('Image unavailable')));
  await settle();assert.equal(broken.run('document.body.dataset.backgroundState'),'failed');
  const overlay=page('overlay');assert.equal(overlay.images.length,0);assert.equal(overlay.run('document.body.dataset.backgroundState'),undefined);
});

test('header introduction happens once per tab; original panel loading finishes on first response or error',async()=>{
  const storage=new Map(),p=page('board',server([{players:[]}]).fetch,'',null,Math.random,undefined,storage);
  assert.equal(p.run('document.body.dataset.intro'),'true');
  await settle();assert.equal(p.run('document.body.dataset.loading'),undefined);
  assert.equal(p.elements.entries.attributes['aria-busy'],'false');
  const next=page('player',undefined,'',null,Math.random,undefined,storage);
  assert.equal(next.run('document.body.dataset.intro'),undefined);
  p.run('poll()');await settle();assert.equal(p.run('document.body.dataset.loading'),undefined);
  const failed=page('board',()=>Promise.reject(new Error('Offline')));await settle();
  assert.equal(failed.run('document.body.dataset.loading'),undefined);assert.equal(failed.elements.entries.attributes['aria-busy'],'false');
  assert.equal(failed.elements.connection.textContent,'Reconnecting');  // CSS adds the animated dots.
});

test('Happyville is the December default; overrides win year-round and overlays stay transparent',()=>{
  const towns=['sleepywood','kerning','forgotten-hollow'];
  for(const view of ['board','player']) {
    for(const town of [...towns,'happyville']) {
      const p=page(view,undefined,`?background=${town}`,null,()=>{throw new Error('Backgrounds must not roll randomly');});
      assert.equal(p.run('document.body.dataset.background'),town);
      assert.equal(p.run('document.body.dataset.festive'),String(town==='happyville'));
    }
    for(const month of [0,10,11])for(const day of [1,2,3,4,28,29,30,31]) {
      class LocalDate extends Date {getDate(){return day;}getMonth(){return month;}}
      for(const query of ['', '?background=unknown', '?background=constructor']) {
        const p=page(view,undefined,query,null,()=>{throw new Error('No random town selection');},undefined,undefined,LocalDate);
        assert.equal(p.run('document.body.dataset.background'),month===11?'happyville':towns[(day-1)%towns.length]);
        assert.equal(p.run('document.body.dataset.festive'),String(month===11));
      }
    }
  }
  assert.equal(page('overlay',undefined,'?background=kerning').run('document.body.dataset.background'),undefined);
  assert.equal(page('overlay').run('document.body.dataset.festive'),undefined);
});

test('a disabled town cannot reappear after its image finishes or fails',async()=>{
  for(const failed of [false,true]) {
    const finish=[];
    const p=page('board',undefined,'?background=happyville',null,Math.random,()=>new Promise((resolve,reject)=>{finish.push(failed?reject:resolve);}));
    p.run('setScenery(false)');finish.splice(0).forEach(f=>f());await settle();
    assert.equal(p.run('document.body.dataset.background'),undefined);
    assert.equal(p.run('document.body.dataset.backgroundState'),undefined);
    p.run('setScenery(true)');assert.equal(p.run('document.body.dataset.backgroundState'),'loading');
    finish.splice(0).forEach(f=>f());await settle();assert.equal(p.run('document.body.dataset.backgroundState'),failed?'failed':'ready');
  }
});

test('a previous town load cannot hide a newer successful load after toggling scenery',async()=>{
  const pending=[];
  const p=page('board',undefined,'?background=happyville',null,Math.random,()=>new Promise((resolve,reject)=>pending.push({resolve,reject})));
  p.run('setScenery(false);setScenery(true)');
  pending.slice(4).forEach(p=>p.resolve());await settle();
  assert.equal(p.run('document.body.dataset.backgroundState'),'ready');
  pending.slice(0,4).forEach(p=>p.reject());await settle();
  assert.equal(p.run('document.body.dataset.backgroundState'),'ready');
});

test('Happyville reuses its sleigh, adds one tiled crystal layer and removes both when scenery is off',async()=>{
  const p=page('board',undefined,'?background=happyville');await settle();
  assert.equal(p.sky.children.length,2);
  const lane=p.sky.children[0],sleigh=lane.children[0];
  assert.equal(lane.className,'holiday-sleigh-lane');
  assert.equal(sleigh.src,'/static/happyville-sleigh.webp');
  assert.equal(sleigh.className,'holiday-sleigh');
  assert.equal(sleigh.alt,'');
  const snow=p.sky.children[1];
  assert.equal(snow.className,'holiday-snow');
  assert.equal(snow.attributes['aria-hidden'],'true');
  assert.match(snow.insertions[0].html,/patternUnits="userSpaceOnUse"/);
  p.run('setScenery(false)');assert.equal(p.sky.children.length,0);
  p.run('setScenery(true)');await settle();assert.equal(p.sky.children.length,2);
  const other=page('board',undefined,'?background=kerning');await settle();
  assert.equal(other.sky.children.length,0);
});

test('snow caps and frost follow Happyville year-round and turn off with scenery',()=>{
  for(const month of [0,11])for(const query of ['', '?background=happyville', '?background=kerning']) {
    class Calendar extends Date {getMonth(){return month;}}
    const p=page('board',undefined,query,null,Math.random,undefined,undefined,Calendar);
    const enabled=query?query==='?background=happyville':month===11;
    assert.equal(p.snowHeaders[0].insertions?.length??0,enabled?1:0);
    assert.equal(p.snowHeaders[0].parentElement.insertions?.length??0,enabled?1:0);
    assert.equal(p.run('document.body.dataset.festive'),String(enabled));
    if(enabled) {
      assert.match(p.snowHeaders[0].insertions[0].html,/class="header-snow".*aria-hidden="true"/);
      assert.match(p.snowHeaders[0].parentElement.insertions[0].html,/class="panel-frost".*aria-hidden="true"/);
      assert.match(p.run('document.body.insertions[0].html'),/id="winter-snow-shade"/);
      p.run('TownBackground.set(false)');assert.equal(p.run('document.body.dataset.festive'),'false');
      p.run('TownBackground.set(true)');assert.equal(p.run('document.body.dataset.festive'),'true');
    }
  }
});

test('the list refreshes every 4 s, every 30 s while hidden; profiles keep 2 s',async()=>{
  const fetcher=async()=>({ok:true,json:async()=>({players:[]})});
  const board=page('board',fetcher);await new Promise(setImmediate);assert.equal(board.timers.at(-1),4000);
  board.context.document.hidden=true;await board.run('poll()');assert.equal(board.timers.at(-1),30000);
  const profile=page('player',async()=>({ok:true,json:async()=>({player:player()})}));await new Promise(setImmediate);
  profile.context.document.hidden=true;await profile.run('poll()');assert.equal(profile.timers.at(-1),2000);
});

test('background tabs freeze mob and boss motion, including a hovered mob that resumes, then restore speeds',()=>{
  const p=page('board'),walk={playState:'running',playbackRate:3},hover={playState:'paused',playbackRate:1},
    finished={playState:'finished',playbackRate:1},boss={playState:'running',playbackRate:1};
  let lane;
  p.context.matchMedia=()=>({matches:false});
  p.context.document.querySelector=selector=>selector==='.board'?{before:element=>{lane=element;}}:{getAnimations:()=>[boss]};
  p.run(source.slice(source.indexOf('// No matchMedia')));
  lane.getAnimations=options=>{assert.equal(options.subtree,true);return [walk,hover,finished];};
  const timers=p.timers.length;
  for(let i=0;i<20;i++){
    hover.playState='paused';p.context.document.hidden=true;p.events.visibilitychange();
    assert.deepEqual([walk.playbackRate,hover.playbackRate,boss.playbackRate,finished.playbackRate],[0,0,0,1]);
    hover.playState='running';  // The existing hover timeout may call play() while hidden.
    assert.equal(hover.playbackRate,0);
    p.context.document.hidden=false;p.events.visibilitychange();
    assert.deepEqual([walk.playbackRate,hover.playbackRate,boss.playbackRate],[3,1,1]);
  }
  assert.equal(p.timers.length,timers);
});

test('hidden mob spawn ticks do no work and keep only the next scheduled tick',()=>{
  const p=page('board');p.context.document.hidden=true;
  p.context.lane={querySelectorAll:()=>{throw new Error('Hidden tab should not spawn');}};
  p.context.document.querySelector=()=>{throw new Error('Hidden tab should not spawn a boss');};
  const timers=p.timers.length;p.run('wander(lane)');
  assert.equal(p.timers.length,timers+1);
  assert.ok(p.timers.at(-1)>=10000 && p.timers.at(-1)<=45000);
});

test('a delayed sprite decode cannot spawn in a hidden tab or exceed the three-mob cap',async()=>{
  const p=page('board'),pending=[],added=[];let count=0;
  p.context.document.createElement=tag=>Object.assign(new Element(tag),tag==='img'?{decode:()=>new Promise(resolve=>pending.push(resolve))}:{});
  p.context.lane={append:mob=>{added.push(mob);},querySelectorAll:()=>Array(count)};
  p.run('spawnMob(lane)');p.context.document.hidden=true;pending.shift()();await Promise.resolve();
  assert.equal(added.length,0);
  p.context.document.hidden=false;p.run('spawnMob(lane)');count=3;pending.shift()();await Promise.resolve();
  assert.equal(added.length,0);
});

test('every accepted mob click shows one damage number for every reaction, including repeated nonlethal hits',async()=>{
  for(const reaction of [0,.25,.5,.75]) {
    const p=page('board');
    p.context.document.createElement=tag=>Object.assign(new Element(tag),{
      naturalWidth:40,height:24,decode:()=>Promise.resolve(),remove(){this.removed=true;},
      animate:()=>({finished:new Promise(()=>{}),playState:'running',pause(){this.playState='paused';},updatePlaybackRate(){}}),
    });
    const lane=Object.assign(new Element(),{clientWidth:300});p.context.lane=lane;
    p.run('spawnMob(lane)');await Promise.resolve();
    const img=lane.children[0].children[0];assert.equal(img.draggable,false);
    const before=p.timers.filter(delay=>delay===1000).length;
    for(let i=0;i<3;i++) {
      const rolls=[.2,reaction];p.context.Math.random=()=>rolls.shift();
      img.listeners.click();
      const hits=lane.children.filter(child=>child.className==='mob-hit');
      assert.equal(hits.length,reaction<.5?i+1:1,'A retiring mob ignores later clicks; other reactions allow repeated hits');
      for(const hit of hits) {
        assert.match(hit.textContent,/^\d+$/);
        assert.equal(hit.style.left,'0px');assert.equal(hit.style.bottom,'28px');
      }
    }
    assert.equal(p.timers.filter(delay=>delay===1000).length-before,reaction<.5?3:1,'Every damage number gets its cleanup timer');
  }
});

for(const view of ['player','overlay'])test(`${view} starts a newer level at 0 instead of beside the old level's %`,()=>{
  const p=page(view),reading={...player().reading,exp:'266109',percentage:'99.79',bp:9979,level:{value:39,status:'agreement'}};
  const newer=(value,timestamp)=>({value,evidence:{value,status:'agreement'},timestamp,age_seconds:1});
  p.render(player({reading,display_level:newer(40,'2026-01-01T00:14:00Z')}));
  assert.match(p.elements.exp.textContent,/^0( EXP)?$/);assert.equal(p.elements.percentage.textContent,'0.00%');
  assert.equal(p.elements.progress.value,0);assert.match(p.elements.exp.title,/new level/);
  for(const level of [newer(39,'2026-01-01T00:14:00Z'),newer(40,'2025-12-31T23:59:00Z')]) {
    p.render(player({reading,display_level:level}));
    assert.equal(p.elements.percentage.textContent,'99.79%');
  }
});

test('overlay shows the job text; its visibility is the job option',()=>{
  const p=page('overlay');p.render(player({character:{label:'Main',job:'Hunter'}}));
  assert.equal(p.elements['overlay-job'].textContent,'Hunter');
  p.run('applyOverlay(overlayOptions("?job=on"))');assert.equal(p.run('document.body.dataset.job'),'on');
});

test('profile header shows the job icon and name between the name and the Twitch link, only when known',()=>{
  const p=page('player');
  p.render(player({character:{label:'Main',job:'Wizard (Ice,Lightning)'}}));
  assert.equal(p.elements['player-job-name'].textContent,'Wizard (Ice,Lightning)');assert.equal(p.elements['player-job'].title,'Wizard (Ice,Lightning)');
  assert.equal(p.elements['player-job-icon'].src,'/static/jobs/wizard-ice-lightning.png');assert.equal(p.elements['player-job'].hidden,false);
  p.render(player({character:{label:'Main'}}));
  assert.equal(p.elements['player-job'].hidden,true);
});

test('offline last-seen EXP fills the bar and ages its original timestamp',()=>{
  const p=page('player'),reading=player().reading;
  p.render(player({reading:null,stale:true,age_seconds:null,twitch:{status:'offline'},
    last_seen:{reading,age_seconds:7200}}));
  assert.equal(p.elements.progress.hidden,false);assert.equal(p.elements.progress.value,5.9);
  assert.equal(p.elements.exp.textContent,'71,441 EXP');assert.equal(p.elements.percentage.textContent,'5.90%');
  assert.equal(p.elements.age.textContent,'Updated 2h ago');
  p.context.performance.now=()=>3600000;p.run('renderPlayer()');
  assert.equal(p.elements.age.textContent,'Updated 3h ago');
  // Newer percentage-only evidence must not be replaced with an older exact pair.
  p.render(player({stale:true,reading:{...reading,exp:null,bp:600,percentage:'6.00'},
    last_seen:{full_exp:reading,age_seconds:7200}}));
  assert.equal(p.elements.progress.value,6);assert.equal(p.elements.percentage.textContent,'6.00%');
  assert.equal(p.elements.exp.textContent,'—');
});

for(const view of ['player','overlay'])test(`${view} shows manual partial values with provenance and no invented percentage`,()=>{
  const p=page(view),level={value:64,status:'manual_admin',correction_id:7};
  const reading={exp:'0',percentage:null,bp:null,evidence:'manual_admin',timestamp:'2026-01-01T00:00:00Z',level,
    provenance:{level:64,current_exp:0,percentage_bp:null,reason:'<script>literal operator text</script>'}};
  p.render(player({reading,display_level:{value:64,evidence:level,timestamp:reading.timestamp,age_seconds:1}}));
  assert.equal(p.elements.level.textContent,'Lv. 64');
  assert.match(p.elements.exp.textContent,/0/);
  assert.equal(p.elements.percentage.textContent,'—');assert.equal(p.elements.progress.hidden,true);
  assert.doesNotMatch(p.elements.exp.title,/manually/);assert.doesNotMatch(p.elements.level.title,/manually/);
  p.render(player({reading:{...reading,exp:null,bp:0,percentage:'0.00'}}));
  assert.equal(p.elements.percentage.textContent,'0.00%');assert.equal(p.elements.progress.hidden,false);
  assert.equal(p.elements.progress.value,0);
});

test('homepage Twitch labels link to the channel in a new tab; video labels stay plain text',()=>{
  const p=page('board');
  for(const kind of ['twitch','file']){
    p.context.fixture=player({source_kind:kind});
    const source=p.run('entry({player:fixture,rank:1,value:60})').children[2].children[1];
    assert.equal(source.tag,kind==='twitch'?'a':'span');
    assert.equal(source.textContent,kind==='twitch'?'ttv/alpha':'Video · alpha');
    assert.equal(source.href,kind==='twitch'?'https://www.twitch.tv/alpha':undefined);
    if(kind==='twitch'){
      assert.equal(source.target,'_blank');assert.equal(source.rel,'noopener noreferrer');
      assert.equal(source.children[0].tag,'svg');assert.equal(source.children[0].attributes['aria-hidden'],'true');
    }else assert.equal(source.children.length,0);
  }
});

test('on a phone each streamer row is one native profile link without nested links or click handlers',()=>{
  const p=page('board');p.context.matchMedia=query=>({matches:query==='(max-width:650px)'});
  for(const kind of ['twitch','file']){
    p.context.fixture=player({source_kind:kind});
    const row=p.run('entry({player:fixture,rank:1,value:60})'),link=row.children[0];
    assert.equal(row.children.length,1);assert.equal(link.tag,'a');assert.equal(link.href,'/stream/alpha');
    assert.equal(link.target,undefined);assert.equal(link.listeners,undefined);assert.equal(link.children.length,5);
    const [name,source]=link.children[2].children;
    assert.equal(name.tag,'span');assert.equal(source.tag,'span');
    assert.equal(source.textContent,kind==='twitch'?'ttv/alpha':'Video · alpha');
  }
});

test('mobile character rows retain current and saved profile URLs as native full-row links',()=>{
  const p=page('board');p.context.matchMedia=query=>({matches:query==='(max-width:650px)'});
  p.context.characters=[{id:1,label:'Main',channel:'alpha',current:true},{id:2,label:'Alt',channel:'alpha',current:false}];
  p.run("data={characters};renderCharacters()");
  const links=p.elements.entries.children.map(row=>row.children[0]);
  assert.deepEqual(links.map(link=>link.href).sort(),['/stream/alpha','/stream/alpha?character=2']);
  for(const link of links){
    assert.equal(link.tag,'a');assert.equal(link.children.length,5);assert.equal(link.listeners,undefined);
    assert.ok(link.children[1].children.every(label=>label.tag==='span'));
  }
});

test('homepage renders an operator correction with ordinary numeric labels',()=>{
  const p=page('board'),level={value:64,status:'manual_admin',correction_id:8};
  p.context.fixture=player({reading:{exp:'123456',percentage:'50.00',bp:5000,evidence:'manual_admin',
    timestamp:'2026-01-01T00:00:00Z',level,provenance:{level:64,current_exp:123456,percentage_bp:5000}}});
  const entry=p.run('entry({player:fixture,rank:1,value:64})');
  assert.ok(entry);assert.equal(p.run('levelText(fixture)'),'64');
  assert.doesNotMatch(p.run('expTitle(fixture.reading)'),/manually/);
});

for(const view of ['player','overlay'])test(`${view} marks estimated percentage and preserves inconsistent manual coordinates`,()=>{
  const p=page(view),level={value:64,status:'manual_admin',correction_id:9};
  const reading={exp:'749000',percentage:'50.00',bp:5000,evidence:'manual_admin',timestamp:'2026-01-01T00:00:00Z',level,
    estimated_percentage:{source:'manual_exp_and_community_requirement'},provenance:{kind:'baseline',level:64,current_exp:749000,percentage_bp:null}};
  p.render(player({reading}));assert.equal(p.elements.percentage.textContent,'~50.00%');
  assert.doesNotMatch(p.elements.exp.title,/entered/);
  p.render(player({reading:{...reading,exp:'1',estimated_percentage:null,exp_validity:{status:'invalid'},
    provenance:{kind:'point',level:64,current_exp:1,percentage_bp:5000}}}));
  assert.equal(p.elements.percentage.textContent,'50.00%');assert.match(p.elements.exp.textContent,/1/);
  assert.doesNotMatch(p.elements.exp.title,/entered/);
});

test('character page tab names the channel before any reading; overlay keeps its own title',()=>{
  assert.equal(page('player').context.document.title,'alpha · MapleStory Classic EXP Tracker');
  assert.equal(page().context.document.title,undefined);
});

test('a warming server is described as preparing history, not as unavailable',async()=>{
  const p=page('player',()=>Promise.resolve({ok:false,status:503,json:()=>Promise.resolve({error:'warming_up'})}));
  await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));
  assert.equal(p.elements.status.textContent,'Preparing saved history…');
  // A chosen saved character keeps its roster identity while its own history warms.
  p.run(`roster=[{id:7,label:'Saved alt',level:42,last_seen_at:new Date(Date.now()-7200000).toISOString(),current:false}];viewCharacter='7';warming=true;data=null;renderPlayer()`);
  assert.equal(p.elements['player-name'].textContent,'Saved alt');assert.equal(p.elements.level.textContent,'Lv. 42');
  assert.equal(p.elements.age.textContent,'Updated 2h ago');assert.equal(p.elements.exp.textContent,'—');
  const board=page('board',()=>new Promise(()=>{}));board.context.fixture={players:[],warming:['beta']};
  board.run("el('entries').querySelectorAll=()=>[];data=fixture;renderBoard()");assert.match(board.elements['board-count'].textContent,/1 more loading/);
});

test('a direct inactive profile shows its dated summary while history warms, without borrowing another character',async()=>{
  const reading={...player().reading,timestamp:new Date(Date.now()-7200000).toISOString()},roster=[
    {id:1,label:'Current',level:70,current:true,last_seen_at:new Date().toISOString()},
    {id:7,label:'Saved alt',level:60,current:false,last_seen_at:new Date().toISOString()}];
  let body={error:'warming_up',roster,summary:{character_id:7,reading,day:30,as_of:'2026-01-01T00:00:00Z',day_buckets:[...Array(46).fill(null),10,20]}};
  const p=page('player',async()=>({ok:false,status:503,json:async()=>body}),'?character=7');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(p.elements['player-name'].textContent,'Saved alt');
  assert.equal(p.elements.exp.textContent,'71,441 EXP');assert.equal(p.elements.percentage.textContent,'5.90%');
  assert.equal(p.elements.progress.hidden,false);assert.equal(p.elements.progress.value,5.9);
  assert.equal(p.elements.age.textContent,'Updated 2h ago');
  assert.equal(p.elements.status.textContent,'Preparing saved history…');
  for(const id of ['rate','movement','eta'])assert.equal(p.elements[id].textContent,'—');
  assert.equal(p.elements['tracked-exp'].textContent,'30');
  p.run('bucketSeconds=1800;drawHistory()');
  const svg=p.elements['history-chart'];
  assert.equal(svg.dataset.end,body.summary.as_of.replace('Z','.000Z'));
  assert.equal(svg.children.filter(n=>n.attributes.class==='exp-column' && n.attributes.height>0).length,2);
  p.run('renderPlayer()');assert.ok(svg.children.length);  // The one-second age refresh must not clear the preview chart.
  p.run('currentLevelOnly=true;drawHistory()');
  assert.equal(svg.children.filter(n=>n.attributes.class==='exp-column' && n.attributes.height>0).length,0);
  body={...body,summary:{character_id:1,reading}};await p.run('poll()');
  assert.equal(p.elements.progress.hidden,true);assert.equal(p.elements.exp.textContent,'—');
  // A correction removes the summary on the next response; it must clear the old bar.
  body={error:'warming_up',roster};await p.run('poll()');
  assert.equal(p.elements.progress.hidden,true);assert.equal(p.elements.exp.textContent,'—');
});

for(const view of ['player','overlay'])test(`${view} clears previous identity while replacement publication warms and recovers`,async()=>{
  let respond;
  const p=page(view,()=>new Promise(resolve=>{respond=resolve;}));
  p.render(player({character:{id:1,label:'Old character'}}));
  p.run("el('history-chart').append(node('text',null,'Old history'))");
  respond({ok:false,status:503,json:async()=>({error:'warming_up'})});
  await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));
  assert.equal(p.elements.status.textContent,'Preparing saved history…');
  assert.equal(p.elements[view==='player'?'player-name':'character'].textContent,'alpha');
  for(const id of ['exp','percentage','rate','eta'])assert.equal(p.elements[id].textContent,'—');
  assert.equal(p.elements.progress.hidden,true);
  assert.equal(p.elements['history-chart'].children.length,0);
  assert.equal(p.run('data'),null);
  p.context.fetch=async()=>({ok:true,status:200,json:async()=>({player:player({character:{id:2,label:'New character'}})})});
  await p.run('poll()');
  assert.equal(p.elements[view==='player'?'player-name':'character'].textContent,'New character');
  assert.equal(p.elements.percentage.textContent,'5.90%');
});

test('ETA rounds once to the nearest minute and retains day, hour and minute detail',()=>{
  const p=page('player');
  for(const [seconds,expected] of [[24*60+31,'25m'],[3600+22*60+12,'1h 22m'],[7*3600+43*60+28,'7h 43m'],
    [2*86400+14*3600+7*60,'2d 14h 7m'],[0,'0m'],[12,'<1m'],[30,'1m'],[3599,'1h'],[86399,'1d']]){
    p.context.duration={seconds:{approximate:seconds}};
    assert.equal(p.run('etaText(duration)'),expected);
  }
  p.context.duration={seconds:{approximate:-1}};assert.equal(p.run('etaText(duration)'),'—');
  assert.equal(p.run('etaText(null)'),'—');
  const overlay=page(),base=player();base.estimates.eta={seconds:{approximate:2*86400+14*3600+7*60}};
  overlay.render(base);assert.equal(overlay.elements.eta.textContent,'2d 14h 7m');
  overlay.elements.eta.clientWidth=60;overlay.elements.eta.scrollWidth=120;overlay.render(base);
  assert.equal(overlay.elements.eta.textContent,'2d 14h');assert.match(overlay.elements.eta.title,/2d 14h 7m/);
});

test('public tracked gains prefer their coherent all-window packet while pace stays separate',()=>{
  const p=page('player'),base=player({tracked_status:'ready',tracked_windows:{'5':{observed:{available:true,
    estimated_exp:{value:{approximate:41228}},readings:97,span_seconds:{approximate:2100},age_seconds:0}}},
    tracked_current_level_windows:{'5':{observed:{available:true,estimated_exp:{value:{approximate:5000}},readings:4,span_seconds:{approximate:60},age_seconds:0}}}});
  p.render(base);assert.equal(p.elements.movement.dataset.fullNumber,'+41,228');
  p.elements['current-level-only'].listeners.change({target:{checked:true}});
  assert.equal(p.elements.movement.dataset.fullNumber,'+5,000');
  base.tracked_status='history_limit';base.tracked_windows={};base.tracked_current_level_windows={};
  p.render(base);assert.equal(p.elements.movement.textContent,'—');assert.equal(p.elements['segment-note'].textContent,'History unavailable');
});
test('overlay keeps full EXP numbers and marks percentage-derived and recovered values',async()=>{
  const p=page();await new Promise(setImmediate);p.render(player());assert.equal(p.elements.exp.textContent,'71,441');assert.match(p.elements.exp.title,/71,441/);assert.equal(p.elements.progress.value,5.9);
  p.render(player({reading:{exp:null,percentage:'6.00',bp:600,evidence:'strict_percentage_only',level:{value:60,status:'single_reader'}}}));
  assert.match(p.elements.exp.textContent,/^~[\d,]+$/);assert.equal(p.elements.progress.value,6);assert.equal(p.elements.level.textContent,'Lv. 60');
  p.render(player({reading:{exp:'71441',percentage:'5.90',bp:590,evidence:'grammar_recovered',level:{value:null,status:'conflict',visual:54,neural:64}}}));
  assert.match(p.elements.exp.textContent,/^~/);assert.equal(p.elements.level.textContent,'Lv. —');assert.equal(p.elements.level.title,'Level unclear');
});
test('cached failures and advancing ages preserve values but suppress rates and ETA',()=>{
  const p=page();p.render(player());assert.equal(p.elements.rate.textContent,'2K');assert.equal(p.elements.eta.textContent,'15m');
  p.context.performance.now=()=>50000;p.run('renderPlayer()');assert.equal(p.elements.rate.textContent,'—');assert.equal(p.elements.exp.textContent,'71,441');assert.equal(p.elements.status.textContent,'Online');
  p.context.performance.now=()=>0;p.run('failed=true;renderPlayer()');assert.equal(p.elements.eta.textContent,'—');assert.equal(p.elements.card.dataset.stale,'true');
});

test('overlay uses the same five-minute gain and dated ETA as the player through OCR gaps',()=>{
  const observed={available:true,estimated_exp:{value:{approximate:17500}},difference_percentage_points:'1.00',
    span_seconds:{approximate:270},coverage_seconds:{approximate:250},paused:true,age_seconds:65};
  const base=player({segment:null,stale:true,age_seconds:65,latest_attempt_status:'capture_failed',
    tracked_status:'ready',tracked_windows:{5:{observed}},
    recent_windows:{5:{status:'ready',observed,pace:{active:false,age_seconds:65,level:60,
      estimates:{exp_per_hour:{value:{approximate:210000}},percentage_per_hour:{value:{approximate:12}},eta:null}},
      eta:{estimate:{seconds:{approximate:7200}},window_minutes:5,estimated_at:'2026-01-01T00:00:00Z',
        age_seconds:65,historical:true}}}});
  const overlay=page(),detail=page('player');
  for(const p of [overlay,detail]) {
    p.render(base);
    assert.equal(p.elements.movement.dataset.fullNumber,'+17,500');
    assert.equal(p.elements.movement.textContent,p===overlay?'+17.5K':'+17,500');
    assert.equal(p.elements.eta.textContent,'2h');
    assert.match(p.elements.eta.title,/5 min pace.*estimated/);
    p.run('failed=true;renderPlayer()');
    assert.equal(p.elements.movement.dataset.fullNumber,'+17,500');
    assert.equal(p.elements.eta.textContent,'2h');
  }
  // Explicitly unavailable windows must not fall back to an unrelated continuous segment.
  overlay.render({...base,segment:player().segment,tracked_status:'history_limit',tracked_windows:{},
    recent_windows:{5:{status:'history_limit',observed:{available:false},eta:null}}});
  assert.equal(overlay.elements.movement.textContent,'—');assert.equal(overlay.elements.eta.textContent,'—');
});

test('unreadable HUD retains dated rate without assuming zero gain, expires, and ranks it only while recent',()=>{
  const p=page(),base=player();
  base.latest_attempt_status='malformed_or_unavailable';
  base.responsive_pace={active:false,tentative:false,age_seconds:60,end:'2026-01-01T00:00:00Z',readings:11,
    span_seconds:{approximate:200},coverage_seconds:{approximate:200},estimates:base.estimates,
    presentation:{can_age:false,state:'historical',history_after_seconds:300,expire_after_seconds:1800,running:true}};
  p.render(base);assert.equal(p.elements.rate.textContent,'2K');assert.equal(p.elements.eta.textContent,'—');
  assert.match(p.run('earlyText(data.player)'),/As of 1m ago/);
  p.run('failed=true;renderPlayer()');assert.equal(p.elements.rate.textContent,'2K');
  p.run('failed=false');
  const board=page('board');board.context.sample=base;
  assert.equal(board.run('metricValue(sample,"exp_hour")'),2000);  // 60s old: within the selected 5 min.
  p.context.performance.now=()=>240000;p.run('renderPlayer()');
  assert.equal(p.elements.rate.textContent,'2K');assert.match(p.run('earlyText(data.player)'),/As of 5m ago/);
  assert.equal(p.elements.eta.textContent,'—');
  p.context.performance.now=()=>1740000;p.run('renderPlayer()');
  assert.equal(p.elements.rate.textContent,'—');assert.match(p.run('earlyText(data.player)'),/^Paused$/);
  p.context.performance.now=()=>0;base.responsive_pace.presentation={state:'historical',can_age:false};
  base.activity={state:'capture_finished'};p.render(base);
  assert.equal(p.elements.rate.textContent,'2K');assert.equal(p.elements.status.textContent,'Online');
});

test('public status is Offline only when Twitch says offline; capture problems still read Online',()=>{
  const p=page();
  p.render(player({reading:null,latest_attempt_status:'capture_failed',twitch:{status:'live'}}));
  assert.equal(p.elements.status.textContent,'Online');
  p.render(player({reading:null,latest_attempt_status:'capture_failed',twitch:{status:'offline'}}));
  assert.equal(p.elements.status.textContent,'Offline');
  p.render(player({reading:null,latest_attempt_status:'capture_failed',twitch:{status:'unknown'}}));
  assert.equal(p.elements.status.textContent,'Online');
  p.render(player({twitch:{status:'offline',capture_disagreement:true}}));
  assert.equal(p.elements.status.textContent,'Offline');
  p.render(player({twitch:{status:'live'},stale:true,age_seconds:60,latest_attempt_status:'malformed_or_unavailable',
    latest_attempt_at:'2026-01-01T00:01:00Z',latest_attempt_age_seconds:1}));
  assert.equal(p.elements.status.textContent,'Online');
});
const livePace=rate=>({pace:{active:true,age_seconds:0,estimates:{exp_per_hour:{value:{approximate:rate}},percentage_per_hour:null,eta:null}}});
test('unavailable rates are not ranked as zero and equal live paces share rank',()=>{
  const p=page('board');
  p.context.fixtures=[player({channel:'b',recent_windows:{5:livePace(2000)}}),player({channel:'a',recent_windows:{5:livePace(2000)}}),player({channel:'c',recent_windows:{5:{}}})];
  const rows=JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>({channel:r.player.channel,value:r.value,rank:r.rank})))'));
  assert.deepEqual(rows.map(r=>r.rank),[1,1,null]);assert.deepEqual(rows.map(r=>r.channel),['a','b','c']);
  p.render(player({activity:{state:'coordinator_stopped'}}));assert.equal(p.elements.status.textContent,'Online');
  assert.ok(!source.includes('innerHTML'));
});

test('window buttons use only eligible window metrics; overlay keeps its existing segment estimates',()=>{
  const p=page('player'),base=player();
  base.windows={5:{eligible:true,estimates:base.estimates,difference_percentage_points:'0.20',readings:21,coverage_seconds:{approximate:300}},
    10:{eligible:false,state:'building_history',estimates:{}}};
  p.render(base);assert.equal(p.elements.movement.textContent,'+0.20%');assert.equal(p.elements.rate.textContent,'2,000');
  p.buttons[1].listeners.click();assert.equal(p.elements.movement.textContent,'—');assert.equal(p.elements.rate.textContent,'—');
  assert.match(p.elements['segment-note'].textContent,/Calculating…/);
  assert.equal(p.buttons[1].attributes['aria-pressed'],'true');
  const overlay=page();overlay.render({...base,windows:{}});assert.equal(overlay.elements.rate.textContent,'2K');
  p.context.fixtures=[base,{...base,channel:'b',windows:{}}];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"movement").map(r=>r.rank))')),[null,null]);
});

test('recent graph has a fixed selected time axis, all supported levels and retained gaps',()=>{
  const p=page('player');p.render(player());
  const point=(timestamp,bp=100)=>({event_id:timestamp,timestamp,interval_seconds:15,level:{value:64},reading:{bp,percentage:(bp/100).toFixed(2),evidence:'strict_percentage_only'}});
  p.context.points=[point('2026-01-01T00:00:00Z'),point('2026-01-01T00:06:00Z'),point('2026-01-01T00:06:15Z',101)];
  p.run('chartMode="percentage";data.history=points;drawHistory()');
  assert.equal(p.elements['history-chart'].dataset.start,'2026-01-01T00:01:15.000Z');
  assert.match(p.elements['history-note'].textContent,/^Last 5 min · times in \S+/);
  // The stat-card window no longer moves the chart; the chart's own window does.
  p.buttons[1].listeners.click();assert.equal(p.elements['history-chart'].dataset.start,'2026-01-01T00:01:15.000Z');
  p.run('lineWindow=10;drawHistory()');assert.equal(p.elements['history-chart'].dataset.start,'2025-12-31T23:56:15.000Z');
  assert.ok(!p.elements['history-chart'].children.some(n=>n.attributes.class==='gap'));
  assert.ok(!p.elements['history-chart'].children.some(n=>n.tag==='polyline'));
  p.elements['history-chart'].clientWidth=340;p.run('drawHistory()');
  assert.equal(p.elements['history-chart'].attributes.viewBox,'0 0 340 230');
  assert.equal(p.elements['history-chart'].children.filter(n=>n.tag==='text' && n.attributes.y==='218').length,3);
});

test('line chart hover strips cover the plot height and split at capture-time midpoints',()=>{
  const p=page('player');p.render(player());
  p.context.points=[
    {event_id:'a',timestamp:'2026-01-01T00:00:00Z',level:{value:60},reading:{bp:590,percentage:'5.90'}},
    {event_id:'b',timestamp:'2026-01-01T00:00:30Z',level:{value:null},reading:null},
    {event_id:'c',timestamp:'2026-01-01T00:01:30Z',level:{value:60},reading:{bp:592,percentage:'5.92'}}];
  p.run('el("history-chart")');
  for(const width of [960,340]){
    p.elements['history-chart'].clientWidth=width;p.run('chartMode="percentage";data.history=points;drawHistory()');
    const shapes=p.elements['history-chart'].children,hits=shapes.filter(n=>n.attributes.class==='point-hit');
    const guides=shapes.filter(n=>n.attributes.class==='point-guide');
    assert.equal(guides.length,3);
    assert.equal(guides[0].attributes.x1,shapes.find(n=>n.tag==='circle').attributes.cx);
    for(let i=0;i<hits.length;i++){
      assert.equal(shapes[shapes.indexOf(hits[i])+1],guides[i]);
      assert.equal(guides[i].attributes.x1,guides[i].attributes.x2);
      assert.equal(guides[i].attributes['aria-hidden'],'true');
    }
    const dots=shapes.filter(n=>n.tag==='circle'),x=n=>Number(n.attributes.x),right=n=>x(n)+Number(n.attributes.width);
    assert.equal(hits.length,3);assert.equal(x(hits[0]),60);assert.equal(right(hits[2]),width-40);
    assert.equal(right(hits[0]),x(hits[1]));assert.equal(right(hits[1]),x(hits[2]));
    assert.equal(x(hits[1]),Number(dots[0].attributes.cx)+(width-100)*15/300);
    for(const hit of hits){assert.equal(hit.attributes.y,'20');assert.equal(hit.attributes.height,'182');assert.equal(hit.attributes.tabindex,'0');}
    hits[0].listeners.pointerenter({pointerType:'mouse',clientX:100,clientY:25});
    assert.match(p.run('tip.textContent'),/5\.90%/);assert.equal(p.run('tip.hidden'),false);
    hits[1].listeners.pointerenter({pointerType:'mouse',clientX:120,clientY:180});
    assert.match(p.run('tip.textContent'),/Couldn't read EXP/);
    hits[2].listeners.focus();assert.match(p.run('tip.textContent'),/5\.92%/);
    assert.equal(dots.filter(n=>n.attributes.tabindex==='0').length,0);
  }
});

test('pooled pace discloses sampled seconds and separate sequences, not the whole extent',()=>{
  const p=page('player'),base=player();
  base.responsive_pace={active:true,tentative:false,age_seconds:1,start:'2026-01-01T00:00:00Z',end:'2026-01-01T00:04:00Z',
    readings:11,span_seconds:{approximate:240},coverage_seconds:{approximate:179.75},interruptions:1,estimates:base.estimates};
  p.render(base);
  assert.equal(p.elements['early-value'].textContent,'');assert.equal(p.elements['pp-stat'].hidden,false);  // % / hour replaces the label.
  assert.doesNotMatch(p.elements.rate.title,/readings|sampled/);
  assert.doesNotMatch(p.elements['early-value'].textContent,/240s/);
  base.responsive_pace.tentative=true;base.responsive_pace.readings=2;base.responsive_pace.interruptions=0;
  base.responsive_pace.coverage_seconds.approximate=15;
  p.render(base);assert.match(p.elements['early-value'].textContent,/^Early estimate$/);
});

test('percentage chart counts numerical points separately from missing and unknown-level attempts',()=>{
  const p=page('player');p.render(player());
  p.context.points=[
    {event_id:'a',timestamp:'2026-01-01T00:00:00Z',level:{value:60},reading:{bp:590,percentage:'5.90',evidence:'strict_full'}},
    {event_id:'b',timestamp:'2026-01-01T00:00:15Z',level:{value:null},reading:null},
    {event_id:'c',timestamp:'2026-01-01T00:00:30Z',level:{value:null},reading:{bp:591,percentage:'5.91',evidence:'strict_full'}},
    {event_id:'d',timestamp:'2026-01-01T00:00:45Z',level:{value:60},reading:{bp:592,percentage:'5.92',evidence:'strict_full'}}];
  p.run('chartMode="percentage";data.history=points;drawHistory()');
  assert.match(p.elements['history-note'].textContent,/Last 5 min.*couldn't read EXP/);
  const shapes=p.elements['history-chart'].children;
  assert.equal(shapes.filter(n=>n.tag==='circle').length,2);
  assert.equal(shapes.filter(n=>n.tag==='path').length,2);
  assert.equal(shapes.filter(n=>n.attributes.class==='trend').length,1);  // a joins d; b and c stay off the line
  assert.equal(shapes.filter(n=>n.attributes.class==='line-grid' && n.attributes.y1===n.attributes.y2).length,4);
});

test('endpoint pace discloses elapsed gaps and conditional recovery is never strict OCR',()=>{
  const p=page('player'),base=player();
  base.responsive_pace={active:true,tentative:false,age_seconds:1,start:'2026-01-01T00:00:00Z',end:'2026-01-01T00:02:20Z',
    readings:6,span_seconds:{approximate:140},coverage_seconds:{approximate:140},interruptions:0,missing_attempts:2,
    interval_counts:{direct:3,endpoint_supported:2},estimates:base.estimates};
  base.reading={...base.reading,evidence:'conditional_symbol',grammar_policy:'conditional_percent_v1'};
  p.render(base);
  assert.equal(p.elements['early-value'].textContent,'');assert.equal(p.elements['pp-stat'].hidden,false);  // % / hour replaces the label.
  assert.ok(!p.elements['early-value'].title);
  assert.match(p.elements.rate.title,/Estimated from recent stream updates/);
    assert.ok(!p.elements['segment-note'].title);
  assert.match(p.elements.exp.textContent,/^~/);
  assert.match(p.elements.exp.title,/partly unclear on stream/);
  // A live pace is ranked as shown, even with gaps; only the displayed estimate is used.
  assert.equal(p.run('metricValue(data.player,"exp_hour")'),2000);
});

test('pace ranking changes with the selected window and never substitutes a short segment rate',()=>{
  const p=page('board');
  p.context.fixtures=[player({channel:'a',recent_windows:{5:livePace(100),30:livePace(300)}}),player({channel:'b',recent_windows:{5:livePace(200),30:{}}})];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>r.player.channel))')),['b','a']);
  p.run('windowMinutes=30');
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>[r.player.channel,r.rank]))')),[['a',1],['b',null]]);
});

test('homepage pace ranking allows saved estimates only within the selected freshness window',()=>{
  const p=page('board');
  p.context.sample=player({stale:true,recent_windows:Object.fromEntries([5,10,15,30].map(minutes=>[minutes,{
    last_observed_pace:{...livePace(2000).pace,active:false,age_seconds:minutes*60-1,
      presentation:{state:'historical',running:true,expire_after_seconds:1800}}
  }]))});
  for(const button of p.buttons.slice(0,4)){
    p.context.performance.now=()=>0;button.listeners.click();
    assert.equal(p.run('metricValue(sample,"exp_hour")'),2000);
    p.context.performance.now=()=>2000;
    p.context.fixtures=[p.context.sample,player({channel:'fresh',recent_windows:{[button.dataset.window]:livePace(0)}})];
    assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>[r.player.channel,r.rank]))')),[['fresh',1],['alpha',null]]);
  }
});

test('% / hour sits beside the pace note; a saved ETA alone shows its own EXP / hour as last seen',()=>{
  const p=page('player');
  const pace={active:true,age_seconds:0,estimates:{exp_per_hour:{value:{approximate:2000}},percentage_per_hour:{value:{approximate:1.23}},eta:null}};
  p.render(player({recent_windows:{5:{status:'ready',pace}}}));
  assert.equal(p.elements['pp-stat'].hidden,false);assert.equal(p.elements['pp-rate'].textContent,'1.23');
  // Offline with no current pace, but an ETA kept from 6 days ago with the rate it was estimated at.
  p.render(player({stale:true,estimates:null,recent_windows:{5:{status:'ready',eta:{estimate:{seconds:7200},age_seconds:518400,
    historical:true,window_minutes:5,rate:{approximate:243540},rate_age_seconds:518400}}}}));
  assert.equal(p.elements['rate-label'].textContent,'Last EXP / hour');
  assert.equal(p.elements.rate.dataset.fullNumber,'243,540');
  assert.equal(p.elements['early-value'].textContent,'Last seen 6d ago');
  assert.equal(p.elements.rate.dataset.paused,'true');  // Not the live green.
  assert.equal(p.elements['pp-stat'].hidden,true);
  assert.equal(p.run('plannerState.rate'),243540);  // The level planner starts from it.
});

test('observed windows show real partial endpoints without ranking them or relabeling recent pace',()=>{
  const p=page('player'),base=player();
  const observed={available:true,difference_percentage_points:'0.55',span_seconds:{approximate:208},
    readings:15,interruptions:1,unavailable_attempts:1,missing_attempts:0,age_seconds:1,paused:false};
  base.windows=Object.fromEntries([5,10,15,30].map((m,i)=>[m,{eligible:false,observed:{...observed,difference_percentage_points:`${i}.55`}}]));
  base.responsive_pace={active:true,tentative:false,readings:6,span_seconds:{approximate:75},age_seconds:1,estimates:base.estimates};
  p.render(base);
  for(let i=0;i<4;i++){
    p.buttons[i].listeners.click();
    assert.equal(p.elements.movement.textContent,`+${i}.55%`);
    assert.match(p.elements['segment-note'].textContent,/^Based on 3m 28s tracked$/);
    assert.equal(p.elements['window-rate'].textContent,`Needs a full ${p.buttons[i].dataset.window} min`);
    assert.equal(p.elements.rate.textContent,'2,000');
  }
  p.context.fixtures=[base];assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"day").map(r=>r.rank))')),[null]);
  p.render({...base,stale:true});assert.equal(p.elements.movement.dataset.paused,'false');
  p.render({...base,stale:true,age_seconds:301});
  assert.equal(p.elements.movement.textContent,'+3.55%');assert.equal(p.elements.movement.dataset.paused,'true');
  assert.equal(p.elements['segment-note'].textContent,'Based on 3m 28s tracked');  // The age is beside the status, not repeated here.
  assert.equal(p.elements['window-rate'].textContent,'Paused');
  p.run('failed=true;renderPlayer()');assert.equal(p.elements['segment-note'].textContent,'Based on 3m 28s tracked');
});

test('withheld full EXP retains percentage and provisional level across product views',()=>{
  const p=page();p.render(player({reading:{exp:null,percentage:'45.09',bp:4509,evidence:'strict_full',
    exp_validity:{status:'invalid'},level:{value:65,status:'provisional_neural',visual:63,neural:65}}}));
  assert.equal(p.elements.exp.textContent,'—');assert.equal(p.elements.progress.value,45.09);
  assert.match(p.elements.exp.title,/EXP hidden/);assert.equal(p.elements.level.textContent,'Lv. 65');
});

test('percentage-derived EXP is explicitly approximate and leaves direct OCR integer display intact',()=>{
  const p=page(),r={exp:null,percentage:'67.72',bp:6772,evidence:'strict_percentage_only',level:{value:65,status:'provisional_neural'},
    estimated_exp:{value:{approximate:1069917.0836},level_evidence:{value:65},requirement:{version:'synthetic'},
      hypotheses:{nearest_half_up:{min:1069839,max:1069996,count:158},truncate:{min:1069918,max:1070075,count:158}}}};
  p.render(player({reading:r}));assert.equal(p.elements.exp.textContent,'~1,069,917');assert.match(p.elements.exp.title,/Estimated from the level %/);
  p.render(player({reading:{...r,exp:'1069917',estimated_exp:null,evidence:'strict_full'}}));
  assert.equal(p.elements.exp.textContent,'1,069,917');assert.match(p.elements.exp.title,/^1,070,000 EXP$|^[\d,]+ EXP$/);
  p.render(player({reading:{...r,estimated_exp:null,level:{value:null,status:'conflict'}}}));assert.equal(p.elements.exp.textContent,'—');
});

test('display-only EXP uses a dated accepted level when its badge is covered, without changing the packet',()=>{
  const p=page();p.run('levelNeeds={60:1000000}');
  const timestamp='2026-01-01T00:00:10Z',r={exp:null,estimated_exp:null,percentage:'25.00',bp:2500,timestamp,level:{value:null,status:'unavailable'}};
  const level={value:60,timestamp:'2026-01-01T00:00:00Z',evidence:{value:60,status:'retained_level'}};
  p.render(player({reading:r,display_level:level}));assert.equal(p.elements.exp.textContent,'~250,000');assert.equal(r.estimated_exp,null);
  p.render(player({reading:{...r,level:{value:null,status:'conflict'}},display_level:level}));assert.equal(p.elements.exp.textContent,'—');
  p.render(player({reading:r,display_level:{...level,timestamp:'2026-01-01T00:00:20Z'}}));assert.equal(p.elements.exp.textContent,'—');
  p.render(player({reading:r,display_level:{...level,value:100}}));assert.equal(p.elements.exp.textContent,'—');
});

test('polling continues in background, refreshes on return, and never overlaps an active request',async()=>{
  let calls=0,hang=false,release;
  const p=page('player',async()=>{calls++;return hang?new Promise(ok=>{release=ok;}):{ok:true,json:async()=>({player:player()})};});
  await new Promise(setImmediate);assert.equal(calls,1);
  p.context.document.hidden=true;await p.run('poll()');assert.equal(calls,2);
  hang=true;const pending=p.run('poll()');assert.equal(calls,3);
  p.context.document.hidden=false;p.events.visibilitychange();p.events.pageshow();assert.equal(calls,3);
  release({ok:false});await pending;assert.equal(p.elements.status.textContent,'Online');
  hang=false;p.events.pageshow();await new Promise(setImmediate);assert.equal(calls,4);
  assert.equal(p.elements.status.textContent,'Online');assert.equal(p.timers.at(-1),2000);
});

test('capture activity, completion and staleness all present as Online',()=>{
  const p=page();
  for(const activity of [{state:'running'},{state:'waiting'},{state:'stopped',completion:'completed'},{state:'stopped',completion:'interrupted'}]){
    p.render(player({activity}));assert.equal(p.elements.status.textContent,'Online');
  }
  p.render(player({activity:{state:'running'},stale:true}));assert.equal(p.elements.status.textContent,'Online');
});

test('pending percentage holds prior values, removes pace, and expires despite a slow configured cadence',()=>{
  const p=page(),base=player({stale_after_seconds:900,estimates:{},segment:null,
    percentage_state:{status:'pending_exp_decrease',public_eligible:false,pending_since:'2026-01-01T00:00:30Z',confirmation_deadline:'2026-01-01T00:01:30Z'}});
  p.render(base);assert.equal(p.elements.percentage.textContent,'5.90%');assert.equal(p.elements.status.textContent,'Online');
  assert.equal(p.elements.rate.textContent,'—');p.context.performance.now=()=>91000;p.run('renderPlayer()');
  assert.equal(p.elements.status.textContent,'Online');assert.equal(p.elements.percentage.textContent,'5.90%');
});

test('last-known level is labeled separately and never supplies missing EXP or pace',()=>{
  for(const view of ['player','overlay']) {
    const p=page(view),saved={value:65,timestamp:'2026-01-01T00:00:00Z',age_seconds:40,last_known:true,
      evidence:{value:65,status:'provisional_neural',reason:'repeated_neural_with_strict_arithmetic'}};
    p.render(player({display_level:saved,estimates:{},reading:{exp:null,percentage:'90.78',bp:9078,level:{value:null,status:'conflict'}}}));
    assert.equal(p.elements.level.textContent,'Lv. 65');assert.match(p.elements.level.title,/Last known level · read 40s ago/);
    assert.equal(p.elements.exp.textContent,'—');assert.equal(p.elements.rate.textContent,'—');
    if(view==='player')assert.equal(p.elements['level-note'],undefined);
  }
});

test('early segment pace is visible before a complete window and becomes paused on stale or failed API',()=>{
  const p=page('player'),base=player();
  base.early_pace={active:true,segment:{...base.segment,start:'start',end:'end'},estimates:base.estimates};
  p.render(base);assert.match(p.elements['early-value'].textContent,/^2K EXP\/hour · Early estimate$/);
  assert.equal(p.elements.rate.textContent,'—');assert.match(p.elements['segment-note'].textContent,/^Calculating…$/);
  p.context.performance.now=()=>50000;p.run('renderPlayer()');assert.equal(p.elements['early-value'].textContent,'Paused');
  assert.equal(p.elements['early-value'].textContent,'Paused');
  p.context.performance.now=()=>0;p.run('failed=true;renderPlayer()');assert.equal(p.elements['early-value'].textContent,'Paused');
});

test('responsive pace has one current rate and retains an explicitly aged rate after gaps',()=>{
  const p=page('player'),base=player();
  base.responsive_pace={active:true,tentative:true,age_seconds:0,readings:2,span_seconds:{approximate:15},estimates:{...base.estimates,eta:null}};
  p.render(base);assert.equal(p.elements.rate.textContent,'2,000');assert.match(p.elements['early-value'].textContent,/^Early estimate$/);
  assert.equal(p.elements['window-rate'].textContent,'Calculating…');
  p.render({...base,responsive_pace:{...base.responsive_pace,active:false,age_seconds:35}});
  assert.equal(p.elements.rate.textContent,'2,000');assert.match(p.elements['early-value'].textContent,/As of 35s ago/);
  assert.equal(p.elements.rate.dataset.paused,'false');assert.equal(p.elements['eta-stat'].hidden,false);
  p.render({...base,responsive_pace:{...base.responsive_pace,active:false,age_seconds:301}});assert.equal(p.elements.rate.dataset.paused,'true');
  // Ranking retains the saved pace within the selected 5 min, then drops it.
  p.context.fixtures=[{...base,responsive_pace:{...base.responsive_pace,active:false,age_seconds:35}}];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>r.rank))')),[1]);
  p.context.fixtures=[{...base,responsive_pace:{...base.responsive_pace,active:false,age_seconds:200}}];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>r.rank))')),[1]);
  p.context.fixtures=[{...base,responsive_pace:{...base.responsive_pace,active:false,age_seconds:301}}];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"exp_hour").map(r=>r.rank))')),[null]);
});

test('selected SQLite window controls gain, rate and tentative ETA while four cards stay present',()=>{
  const p=page('player'),base=player();
  base.responsive_pace={active:true,age_seconds:0,readings:2,span_seconds:{approximate:20},estimates:base.estimates};
  base.recent_windows=Object.fromEntries([5,10,15,30,60].map((minutes,i)=>[minutes,{status:'ready',available:true,
    eta:{estimate:base.estimates.eta,window_minutes:minutes,estimated_at:base.reading.timestamp,age_seconds:0,readings:2,tentative:i===0,historical:false},
    pace:{...base.responsive_pace,tentative:i===0,estimates:{...base.estimates,exp_per_hour:{...base.estimates.exp_per_hour,value:{approximate:(i+1)*1000}}}},
    observed:{available:true,difference_percentage_points:'0.10',span_seconds:{approximate:20},coverage_seconds:{approximate:20},
      readings:2,age_seconds:0,interruptions:0,unavailable_attempts:0,missing_attempts:0,estimated_exp:{value:{approximate:(i+1)*100},requirement:{version:'test'}}}}]));
  p.render(base);
  for(let i=0;i<5;i++){
    p.buttons[i].listeners.click();
    assert.equal(p.elements.rate.textContent,''+((i+1)*1000).toLocaleString('en-US'));
    assert.equal(p.elements.movement.textContent,`+${(i+1)*100}`);
    assert.equal(p.elements['eta-stat'].hidden,false);
    assert.equal(p.elements.eta.textContent,'15m');
    assert.equal(p.elements['window-rate'].textContent,`Needs a full ${p.buttons[i].dataset.window} min`);
  }
  p.buttons[0].listeners.click();assert.match(p.elements['eta-note'].textContent,/^Early estimate$/);
  base.recent_windows[5].pace.active=false;p.render(base);
  assert.equal(p.elements.eta.textContent,'15m');assert.equal(p.elements['eta-stat'].hidden,false);
  assert.match(p.elements['eta-note'].textContent,/^Estimated .* ago/);
  assert.equal(p.elements['level-note'],undefined);
  base.recent_windows[5]={status:'history_limit',available:false,observed:{available:false}};
  base.windows={5:{eligible:true,estimates:base.estimates,coverage_seconds:{approximate:300},readings:21}};
  p.render(base);assert.equal(p.elements.rate.textContent,'—');assert.equal(p.elements.movement.textContent,'—');
  assert.equal(p.elements['segment-note'].textContent,'History unavailable');
});

test('selected historical rate is dated, has no current gain or ETA, and never falls back to a different window',()=>{
  const p=page('player'),base=player();
  base.responsive_pace={active:true,age_seconds:0,level:60,readings:2,span_seconds:{approximate:20},estimates:base.estimates};
  base.recent_windows={60:{status:'ready',available:false,observed:{available:false},last_observed_pace:{
    ...base.responsive_pace,active:false,age_seconds:400,estimates:{...base.estimates,exp_per_hour:{...base.estimates.exp_per_hour,value:{approximate:6000}}}}}};
  p.render(base);p.buttons[4].listeners.click();
  assert.equal(p.elements.rate.textContent,'6,000');assert.equal(p.elements.movement.textContent,'—');
  assert.match(p.elements['early-value'].textContent,/As of 6m ago/);
  assert.equal(p.elements.eta.textContent,'—');assert.equal(p.elements['eta-stat'].hidden,false);
  delete base.recent_windows[60].last_observed_pace;p.render(base);
  assert.equal(p.elements.rate.textContent,'—');
});

test('homepage row ETAs retain dated durations through the selected window, then disappear',()=>{
  const p=page('board');
  p.context.fixture=player({stale:true,recent_windows:Object.fromEntries([5,10,15,30].map(minutes=>[minutes,{
    eta:{estimate:{seconds:{approximate:minutes*600}},window_minutes:minutes,age_seconds:minutes*60-1,historical:true}
  }]))});
  const shownETA=()=>p.run('entry({player:fixture,rank:1,value:60})').children[3].children[1].children.find(n=>n.textContent?.startsWith('Next level in'));
  for(const button of p.buttons.slice(0,4)){
    p.context.performance.now=()=>0;button.listeners.click();
    const minutes=Number(button.dataset.window),eta=shownETA();
    assert.doesNotMatch(eta.textContent,/est\.|ago/);
    assert.match(eta.title,new RegExp(`At the ${minutes} min pace, estimated .* ago. Not a live countdown.`));
    p.context.performance.now=()=>1000;assert.ok(shownETA());
    p.run('failed=true');assert.ok(shownETA());p.run('failed=false');
    assert.equal(shownETA().textContent,eta.textContent);
    p.context.performance.now=()=>2000;assert.equal(shownETA(),undefined);
  }
});

test('rows carry phone twins: a short ETA under the bar and the reading age beside the score',()=>{
  const p=page('board');
  p.context.fixture=player({recent_windows:{5:{pace:{active:true},eta:{estimate:{seconds:{approximate:22800}},
    window_minutes:5,age_seconds:1,historical:false}}}});
  const row=p.run('entry({player:fixture,rank:1,value:60})'),meta=row.children[3].children[1].children,score=row.children[4];
  assert.deepEqual(meta.filter(n=>/eta/.test(n.className)).map(n=>[n.className,n.textContent]),[['fact eta','Next level in 6h 20m'],['fact eta-short','ETA 6h 20m']]);
  assert.equal(meta.at(-1).textContent.replace(/\d+/,'N'),'Updated Ns ago');
  assert.deepEqual(score.children.map(n=>n.className),['score-value','score-label','score-age']);  // Appended last; CSS orders it first.
  assert.equal(score.children[2].textContent,meta.at(-1).textContent.replace('Updated ',''));  // CSS draws the ◎ mark.
  p.context.fixture=player({reading:null});
  assert.equal(p.run('entry({player:fixture,rank:1,value:60})').children[4].children.length,2);  // No reading, no age.
  assert.deepEqual([45,600,7200,3*86400,9*86400,400*86400].map(s=>p.run(`ageText(${s})`)),['45s ago','10m ago','2h ago','3d ago','1w ago','1y ago']);
});

test('homepage uses only the selected server ETA and retains the fresh label',()=>{
  const p=page('board');
  p.context.fixture=player({recent_windows:{5:{pace:{active:true},eta:{estimate:{seconds:{approximate:900}},
    window_minutes:5,age_seconds:1,historical:false}},10:{eta:null}}});
  const shownETA=()=>p.run('entry({player:fixture,rank:1,value:60})').children[3].children[1].children.find(n=>n.textContent?.startsWith('Next level in'));
  assert.equal(shownETA().textContent,'Next level in 15m');
  p.buttons[1].listeners.click();assert.equal(shownETA(),undefined);
  p.buttons[0].listeners.click();p.context.fixture.recent_windows[5].eta.estimate.seconds.approximate=-1;
  assert.equal(shownETA(),undefined);
  delete p.context.fixture.recent_windows[5].eta;assert.equal(shownETA(),undefined);
});

test('character ETA is a dated static duration through failed polls, missing OCR and expired windows',()=>{
  const p=page('player'),base=player();
  base.recent_windows=Object.fromEntries([5,10,15,30,60].map(minutes=>[minutes,{status:'ready',available:false,observed:{available:false},
    eta:{estimate:{seconds:{approximate:minutes*600}},window_minutes:minutes,estimated_at:base.reading.timestamp,
      age_seconds:4000,readings:4,tentative:false,historical:true,static_duration:true}}]));
  base.stale=true;base.activity={state:'capture_finished'};base.latest_attempt_status='capture_failed';
  for(let i=0;i<p.buttons.length;i++){
    p.render(base);p.buttons[i].listeners.click();
    const text=p.elements.eta.textContent;
    assert.notEqual(text,'—');assert.equal(p.elements['eta-stat'].hidden,false);
    assert.match(p.elements['eta-note'].textContent,new RegExp(`^Estimated .* ago · ${p.buttons[i].dataset.window} min pace$`));
    p.run('failed=true;renderPlayer()');assert.equal(p.elements.eta.textContent,text);
    p.context.performance.now=()=>3600000;p.run('renderPlayer()');assert.equal(p.elements.eta.textContent,text);
    assert.equal(p.elements.movement.textContent,'—');
    p.run('failed=false');
  }
  // A new valid server estimate replaces the historical duration without reload.
  base.stale=false;base.recent_windows[60].eta.historical=false;base.recent_windows[60].eta.age_seconds=0;
  base.recent_windows[60].eta.estimate.seconds.approximate=900;p.context.performance.now=()=>0;p.render(base);
  assert.equal(p.elements.eta.textContent,'15m');
  delete base.recent_windows[60].eta;p.render(base);assert.equal(p.elements.eta.textContent,'—');
});

test('all-level chart marks resets and current-only filtering retains the fixed time axis',()=>{
  const p=page('player'),base=player({display_level:{evidence:{value:66},value:66,age_seconds:0},level_events:[{level:66,timestamp:'2026-01-01T00:00:15Z',first_observed_at:'2026-01-01T00:00:15Z'}]});
  p.render(base);
  const point=(seconds,level,bp,connect_previous=false)=>({timestamp:new Date(Date.UTC(2026,0,1,0,0,seconds)).toISOString(),level:{value:level},interval_seconds:15,connect_previous,reading:bp==null?null:{bp,percentage:(bp/100).toFixed(2),evidence:'strict_full'}});
  p.context.points=[point(0,65,9997),point(15,66,1),point(30,66,3,true),point(45,66,null),point(60,66,8),point(75,66,12,true)];
  p.run('chartMode="percentage";data.history=points;drawHistory()');
  const shapes=p.elements['history-chart'].children;
  assert.equal(shapes.filter(n=>n.attributes.class==='trend').length,4);
  assert.ok(!shapes.some(n=>n.tag==='text' && n.textContent==='99.97%'));
  assert.equal(p.elements['level-event'].textContent,'Level 66 reached!');
  assert.equal(p.elements['history-chart'].dataset.start,'2025-12-31T23:56:15.000Z');
  assert.equal(shapes.filter(n=>n.tag==='circle').length,5);
  assert.equal(shapes.filter(n=>n.attributes.class==='level-transition').length,1);
  p.elements['current-level-only'].listeners.change({target:{checked:true}});
  assert.equal(p.elements['history-chart'].dataset.start,'2025-12-31T23:56:15.000Z');
  assert.equal(p.elements['history-chart'].children.filter(n=>n.tag==='circle').length,4);
  assert.match(p.elements['history-note'].textContent,/Lv. 66/);
});

test('mixed-level EXP-only summaries remain visible and the filter selects its own cards',()=>{
  const p=page('player'),base=player();
  const metric=gain=>({status:'ready',observed:{available:true,start:'2026-01-01T00:00:00Z',end:'2026-01-01T00:01:00Z',
    difference_percentage_points:null,estimated_exp:{value:{approximate:gain}},coverage_seconds:{approximate:40},
    span_seconds:{approximate:60},readings:4,age_seconds:0},eta:{estimate:{seconds:{approximate:600}},age_seconds:0,window_minutes:5}});
  base.recent_windows={'5':metric(763)};base.current_level_windows={'5':metric(575)};
  base.recent_windows['5'].pace={active:true,level:61,readings:4,age_seconds:0,span_seconds:{approximate:60},
    estimates:{exp_per_hour:{value:{approximate:763*3600/60},requirement:{version:'test'},hypotheses:null},percentage_per_hour:null}};
  p.render(base);
  assert.equal(p.elements.movement.textContent,'+763');assert.doesNotMatch(p.elements.movement.title,/null/);
  assert.equal(p.elements.rate.textContent,'45,780');
  assert.equal(p.elements.eta.textContent,'10m');
  p.elements['current-level-only'].listeners.change({target:{checked:true}});
  assert.equal(p.elements.movement.textContent,'+575');
  p.elements['current-level-only'].listeners.change({target:{checked:false}});
  assert.equal(p.elements.movement.textContent,'+763');
  assert.equal(p.elements['eta-stat'].hidden,false);
});

test('EXP bars split only valid captured intervals, conserve amounts, and preserve missing versus zero',()=>{
  const p=page('player'),base=Date.parse('2026-01-01T00:00:00Z');
  const interval=(a,b,value)=>({connect_previous:true,gain:{start:new Date(base+a*1000).toISOString(),end:new Date(base+b*1000).toISOString(),value:{approximate:value}}});
  p.context.rows=[interval(50,70,100),interval(120,150,0),{connect_previous:false,gain:{start:new Date(base+70e3).toISOString(),end:new Date(base+120e3).toISOString(),value:{approximate:999}}}];
  p.context.anchor=base+180e3;
  const chart=JSON.parse(p.run('JSON.stringify(bucketHistory(rows,anchor,60))'));
  assert.equal(chart.end-chart.start,1800000);assert.equal(chart.bins.length,30);
  const populated=chart.bins.filter(b=>b.value!==null);
  assert.deepEqual(populated.map(b=>b.value),[50,50,0]);assert.equal(populated.reduce((s,b)=>s+b.covered,0),50);
  assert.ok(chart.bins.some(b=>b.state==='missing' && b.value===null));
  assert.ok(populated.every(b=>b.state==='partial'));
  p.context.rows=[interval(0,30,0),interval(30,60,0)];
  const zero=JSON.parse(p.run('JSON.stringify(bucketHistory(rows,anchor,60))')).bins.find(b=>b.value===0);
  assert.equal(zero.state,'covered');assert.equal(zero.covered,60);
  assert.equal(p.run('bucketHistory(rows,anchor,5)'),null);
});

test('bar lookbacks exclude a whole boundary-crossing interval just like tracked cards',()=>{
  const p=page('player'),anchor=Date.parse('2026-01-01T00:10:00Z');p.context.anchor=anchor;
  p.context.rows=[{connect_previous:true,gain:{start:new Date(anchor-310000).toISOString(),end:new Date(anchor-290000).toISOString(),value:{approximate:100}}},
    {connect_previous:true,gain:{start:new Date(anchor-290000).toISOString(),end:new Date(anchor-260000).toISOString(),value:{approximate:20},kind:'endpoint_supported'}}];
  assert.equal(p.run('bucketHistory(rows,anchor,60,300).bins.reduce((s,b)=>s+(b.value??0),0)'),20);
  assert.equal(p.run('bucketHistory(rows,anchor,60,600).bins.reduce((s,b)=>s+(b.value??0),0)'),120);
  assert.ok(p.run('bucketHistory(rows,anchor,60,300).bins.filter(b=>b.value!=null).every(b=>b.state==="partial")'));
});

test('public endpoint bars record net changes at receipt and leave capture gaps blank',()=>{
  const p=page('player'),base=Date.parse('2026-01-01T00:00:00Z');p.context.anchor=base+300e3;
  const interval=(a,b,value)=>({connect_previous:true,gain:{policy:'public_endpoint_window_v1',
    start:new Date(base+a*1000).toISOString(),end:new Date(base+b*1000).toISOString(),value:{approximate:value}}});
  p.context.rows=[interval(140,180,5000),interval(200,240,-1000)];
  const chart=JSON.parse(p.run('JSON.stringify(bucketHistory(rows,anchor,60,300))'));
  assert.deepEqual(chart.bins.map(b=>b.value),[null,null,null,5000,-1000]);
  assert.equal(chart.bins.reduce((sum,b)=>sum+(b.value??0),0),4000);
  // A restart-sized gap (3 min) is left out, not piled into the bar where it ends.
  p.context.rows=[interval(0,180,5000)];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(bucketHistory(rows,anchor,60,300))')).bins.map(b=>b.value),[null,null,null,null,null]);
});

test('rolling interval bars include qualifying boundary crossings only at real later endpoints',()=>{
  const p=page('player'),anchor=Date.parse('2026-01-01T00:10:00Z');p.context.anchor=anchor;
  const interval=(a,b,value)=>({connect_previous:true,gain:{policy:'public_endpoint_window_v2',
    start:new Date(anchor+a*1000).toISOString(),end:new Date(anchor+b*1000).toISOString(),value:{approximate:value}}});
  p.context.rows=[interval(-310,-290,100),interval(-30,0,20)];
  const bins=JSON.parse(p.run('JSON.stringify(bucketHistory(rows,anchor,60,300).bins)'));
  assert.deepEqual(bins.map(b=>b.value),[100,null,null,null,20]);
  p.context.rows=[interval(-301,0,100),interval(-60,0,-5)];
  assert.equal(p.run('bucketHistory(rows,anchor,60,300).bins.reduce((s,b)=>s+(b.value??0),0)'),0);
});

test('missing level requirement is an explicit public window limitation',()=>{
  const p=page('player'),base=player({recent_windows:{5:{available:false,gain:null,
    reason:'level_transition_requirement_unavailable'}}});
  p.render(base);assert.match(p.elements['segment-note'].textContent,/^Can't total EXP across the level-up$/);
  assert.match(p.elements.movement.title,/^Can't total EXP across the level-up$/);
});

test('EXP history has fixed axes and the 24h view waits for aggregated history',()=>{
  const p=page('player');p.render(player());
  p.context.rows=[{connect_previous:true,gain:{start:'2026-01-01T00:00:00Z',end:'2026-01-01T00:00:15Z',value:{approximate:100}}}];
  p.run('data.history=rows;data.player.latest_attempt_at="2026-01-01T00:00:15Z";drawHistory()');
  assert.equal(p.elements['history-chart'].children.filter(n=>n.attributes.class==='exp-column missing').length,4);
  assert.equal(p.elements['history-chart'].children.filter(n=>n.attributes.class==='exp-column').length,1);
  p.run('data.served_at="2026-01-01T00:00:15Z"');
  for(const [bucket,seconds] of [[60,300],[300,300],[1800,86400]]){
    p.run(`bucketSeconds=${bucket};drawHistory()`);
    assert.equal(Date.parse(p.elements['history-chart'].dataset.end)-Date.parse(p.elements['history-chart'].dataset.start),seconds*1000);
  }
  p.elements['history-chart'].clientWidth=340;p.run('drawHistory()');
  assert.equal(p.elements['history-chart'].attributes.viewBox,'0 20 340 230');
});

test('24h summary and bars use the server total, retain zero, and age cached failures',()=>{
  const p=page('player');p.render(player());
  p.context.rolling={start:'2025-12-31T00:01:00+00:00',end:'2026-01-01T00:01:00+00:00',as_of:'2026-01-01T00:01:00+00:00',
    tracked_exp:{approximate:12345},coverage_seconds:{approximate:120},intervals:8,status:'ready',
    buckets:Array.from({length:48},(_,i)=>({start:new Date(Date.UTC(2025,11,31,0,1)+i*1800e3).toISOString(),end:new Date(Date.UTC(2025,11,31,0,1)+(i+1)*1800e3).toISOString(),
      value:i===47?{approximate:12345}:null,covered:{approximate:i===47?120:0},state:i===47?'partial':'missing'}))};
  p.run('rollingData=rolling;bucketSeconds=1800;renderPlayer();drawHistory()');
  assert.equal(p.elements['tracked-exp'].textContent,'12,345');assert.match(p.elements['tracked-note'].textContent,/2m 0s tracked/);
  assert.equal(p.elements['history-chart'].children.filter(n=>n.attributes.class==='exp-column missing').length,47);
  p.context.performance.now=()=>35000;p.run('rollingFailed=true;renderPlayer()');
  assert.equal(p.elements['tracked-exp'].textContent,'12,345');assert.match(p.elements['tracked-note'].textContent,/Saved.*35s ago/);
  p.run('rollingData.tracked_exp={approximate:0};renderPlayer()');assert.equal(p.elements['tracked-exp'].textContent,'0');
  p.run('data.player.character.id=2;renderPlayer();drawHistory()');
  assert.equal(p.elements['tracked-exp'].textContent,'—');assert.equal(p.elements['tracked-exp'].title,'');
  assert.ok(!p.elements['history-chart'].children.some(n=>n.attributes.class==='exp-column'));
});

test('public progress uses EXP with percentage fallback and exact provenance in the tooltip',()=>{
  const p=page('player'),base=player({windows:{5:{eligible:false,observed:{available:true,
    difference_percentage_points:'0.14',estimated_exp:{value:{approximate:2329.7904},requirement:{version:'synthetic'}},
    span_seconds:{approximate:45},readings:4,interruptions:0,age_seconds:1}}}});
  p.render(base);assert.equal(p.elements.movement.textContent,'+2,330');assert.match(p.elements.movement.title,/^\+2,330 EXP \(\+0\.14% of level\) gained between the first and last update/);
  delete base.windows[5].observed.estimated_exp;p.render(base);assert.equal(p.elements.movement.textContent,'+0.14%');
  assert.equal(p.run('expText(1234567890)'),'1.23B');assert.equal(p.run('expText(45)'),'45');
});

test('history polling is separate, bounded to one request, and invalidated by new attempts',async()=>{
  const calls=[];let resolveHistory;
  const p=page('player',url=>{calls.push(url);return new Promise(ok=>{if(url.endsWith('/history'))resolveHistory=ok;});});
  p.render(player({latest_attempt_at:'first'}));
  const pending=p.run('pollRolling()');await p.run('pollRolling(true)');
  assert.equal(calls.filter(u=>u.endsWith('/history')).length,1);
  resolveHistory({ok:false});await pending;
  assert.equal(p.elements['tracked-exp'].textContent,'—');assert.equal(p.elements['tracked-note'].textContent,'History unavailable');
  const success=p.run('pollRolling()');
  resolveHistory({ok:true,json:async()=>({status:'ready',buckets:Array.from({length:48},()=>({value:null,covered:{approximate:0}})),tracked_exp:null,coverage_seconds:{approximate:0},intervals:0})});
  await success;const count=calls.length;await p.run('pollRolling()');assert.equal(calls.length,count);
  p.run('data.player.latest_attempt_at="next";pollRolling()');assert.equal(calls.length,count+1);
  assert.ok(p.timers.includes(30000));
});

test('EXP stays whole on narrow cards; other stat amounts can use compact text',()=>{
  const p=page('player');p.render(player({windows:{5:{eligible:true,estimates:player().estimates,coverage_seconds:{approximate:300},readings:21}}}));
  assert.equal(p.elements.exp.textContent,'71,441 EXP');assert.equal(p.elements.rate.textContent,'2,000');
  p.elements.exp.clientWidth=80;p.elements.exp.scrollWidth=130;p.run('renderPlayer()');
  assert.equal(p.elements.exp.textContent,'71,441 EXP');assert.match(p.elements.exp.title,/71,441/);
  p.elements.exp.clientWidth=300;p.run('renderPlayer()');assert.equal(p.elements.exp.textContent,'71,441 EXP');
  assert.equal(p.run('expText(12345.678,true)'),'12,346');
});

test('completed/stopped capture and API failures still present as Online',()=>{
  const p=page('player');
  p.render(player({stale:true,activity:{state:'capture_finished'}}));assert.equal(p.elements.status.textContent,'Online');
  p.render(player({stale:true,age_seconds:480,activity:{state:'coordinator_stopped'}}));assert.equal(p.elements.status.textContent,'Online');
  p.run('failed=true;renderPlayer()');assert.equal(p.elements.status.textContent,'Online');
});

test('chart inspection supports focus, touch, Escape and viewport bounds without HTML injection',()=>{
  const p=page('player');p.context.mark=new Element('circle');
  p.run('inspect(mark,"sample","No reading\\n<not HTML>")');
  p.context.mark.listeners.focus();
  assert.equal(p.run('tip.textContent'),'No reading\n<not HTML>');assert.equal(p.run('tip.hidden'),false);
  assert.equal(p.context.mark.attributes['aria-label'],'No reading\n<not HTML>');
  assert.ok(parseFloat(p.run('tip.style.left'))>=8);
  p.events.keydown({key:'Escape'});assert.equal(p.run('tip.hidden'),true);
  p.context.mark.listeners.pointerdown({pointerType:'touch'});assert.equal(p.run('tip.hidden'),false);
  p.context.mark.listeners.pointerdown({pointerType:'touch'});assert.equal(p.run('tip.hidden'),true);
});

test('public inferred levels omit question marks and preserve hover provenance',()=>{
  const p=page('player'),level=(status,value)=>({display_level:{evidence:{value,status,reason:status},value,timestamp:'2026-01-01T00:00:00Z',age_seconds:0},
    level_context:{last_supported_level:42,source:'exp_derived',supported_at:'2026-01-01T00:00:00Z'}});
  p.render(player(level('exp_derived',42)));
  assert.equal(p.elements.level.textContent,'Lv. 42');assert.equal(p.elements.level.dataset.inferred,'true');
  assert.match(p.elements.level.title,/Level worked out from EXP/);
  p.render(player(level('retained_level',42)));
  assert.equal(p.elements.level.title,'Last confirmed level.');
  const possible=level('retained_level',42);possible.level_context.transition={phase:'possible',from_level:42,to_level:43,before_bp:9992,after_bp:18,detected_at:'2026-01-01T00:01:30Z'};
  p.render(player(possible));
  assert.equal(p.elements.level.textContent,'Lv. 42');assert.match(p.elements.level.title,/^Possible level-up to Lv\. 43; waiting for confirmation\.$/);
  p.render(player(level('provisional_level_up',43)));
  assert.equal(p.elements.level.textContent,'Lv. 43');assert.match(p.elements.level.title,/Likely level-up/);
  p.render(player(level('agreement',42)));
  assert.equal(p.elements.level.textContent,'Lv. 42');assert.equal(p.elements.level.dataset.inferred,'false');
});

test('homepage, character and overlay show supported levels through every transition phase',()=>{
  for(const phase of ['possible','provisional','corroborated'])for(const view of ['board','player','overlay']){
    const fixture=player({display_level:{value:phase==='possible'?42:43,age_seconds:0,
      evidence:{value:phase==='possible'?42:43,status:phase==='possible'?'retained_level':phase==='provisional'?'provisional_level_up':'exp_derived'}},
      level_context:{transition:phase==='corroborated'?null:{phase,from_level:42,to_level:43,before_bp:9992,after_bp:18,detected_at:'2026-01-01T00:01:30Z'}}});
    const p=page(view);p.context.sample=fixture;
    const expected=phase==='possible'?42:43;
    if(view==='board'){
      assert.equal(p.run('metricValue(sample,"level")'),expected);
      assert.equal(p.run('entry({player:sample,value:metricValue(sample,"level"),rank:1}).children[1].children[1].textContent'),String(expected));
    }else{
      p.render(fixture);assert.equal(p.elements.level.textContent,`Lv. ${expected}`);
      assert.match(p.elements.level.title,phase==='possible'?/Possible level-up/:phase==='provisional'?/Likely level-up/:/Level worked out from EXP/);
    }
    assert.equal(fixture.display_level.value,phase==='possible'?42:43);
  }
});

test('suspected wrap and unreadable HUD keep level 43 with its 99.97 percent bar until accepted evidence',()=>{
  const stamp='2026-01-01T00:00:00Z',old={exp:'391048',percentage:'99.97',bp:9997,evidence:'strict_full',timestamp:stamp,level:{value:43,status:'exp_derived'}},
    saved={value:43,age_seconds:45,timestamp:stamp,last_known:true,evidence:old.level},
    transition={phase:'possible',from_level:43,to_level:44,before_bp:9997,after_bp:3,detected_at:'2026-01-01T00:00:15Z'};
  for(const view of ['board','player','overlay']){
    const p=page(view),pending=player({reading:old,display_level:saved,stale:true,level_events:[],
      latest_attempt_status:'unavailable',latest_attempt_at:'2026-01-01T00:00:45Z',latest_attempt_age_seconds:0,
      level_context:{last_supported_level:43,transition}}),original=JSON.stringify(pending);
    p.context.sample=pending;
    if(view==='board'){
      assert.equal(p.run('metricValue(sample,"level")'),43);
      assert.equal(p.run('entry({player:sample,value:43,rank:1}).children[1].children[1].textContent'),'43');
      assert.equal(p.run('statusText(sample)'),'Online');
    }else{
      p.render(pending);assert.equal(p.elements.level.textContent,'Lv. 43');
      assert.equal(p.elements.progress.value,99.97);assert.equal(p.elements.percentage.textContent,'99.97%');
      assert.equal(p.elements.status.textContent,'Online');
      assert.match(p.elements.level.title,/^Possible level-up to Lv\. 44; waiting for confirmation\.$/);
      if(view==='player'){
        p.context.points=[{event_id:'old',timestamp:stamp,level:old.level,reading:old,interval_seconds:15},
          {event_id:'wrap',timestamp:transition.detected_at,level:{value:null,status:'possible_level_up'},reading:null,interval_seconds:15}];
        p.run('data.history=points;chartMode="percentage";currentLevelOnly=true;drawHistory()');
        assert.match(p.elements['history-note'].textContent,/Lv. 43/);
        assert.equal(p.elements['level-event'].hidden,true);
        assert.ok(!p.elements['history-chart'].children.some(n=>/44/.test(n.textContent ?? '')));
      }
      for(const accepted of [true,false]){
        const level=accepted?44:43,reading={...old,exp:accepted?'5000':'391100',percentage:accepted?'1.17':'99.98',bp:accepted?117:9998,level:{value:level,status:'exp_derived'}};
        p.render(player({reading,display_level:{...saved,value:level,evidence:reading.level},
          level_context:{last_supported_level:level,transition:null,last_transition:{...transition,phase:accepted?'corroborated':'abandoned'}}}));
        assert.equal(p.elements.level.textContent,`Lv. ${level}`);assert.equal(p.elements.progress.value,reading.bp/100);
        assert.doesNotMatch(p.elements.status.textContent,/Possible level-up/);
      }
    }
    assert.equal(JSON.stringify(pending),original); // Rendering preserves the pending evidence.
  }
});

test('a possible transition without a supported level keeps the unknown display',()=>{
  const p=page('player');p.render(player({reading:null,display_level:null,
    level_context:{transition:{phase:'possible',from_level:43,to_level:44}}}));
  assert.equal(p.elements.level.textContent,'Lv. —');assert.equal(p.elements.progress.hidden,true);
  assert.equal(p.run('metricValue(data.player,"level")'),null);
});

test('inferred level-up banner and chart marker stay provisional until corroborated',()=>{
  const event=status=>({kind:'inferred_level_up',inferred:true,status,level:43,previous_level:42,evidence:status==='corroborated'?'unique_exp_pair':'percentage_wrap_and_forward_progress',
    timestamp:'2026-01-01T00:00:15Z',first_observed_at:'2026-01-01T00:00:15Z'});
  const point=(seconds,level,bp)=>({timestamp:new Date(Date.UTC(2026,0,1,0,0,seconds)).toISOString(),level:{value:level},interval_seconds:15,connect_previous:false,reading:{bp,percentage:(bp/100).toFixed(2),evidence:'strict_percentage_only'}});
  for(const [status,banner,marker] of [['provisional','Level 43 reached','Lv. 43'],['corroborated','Level 43 reached','Level 43!']]){
    const p=page('player');p.render(player({display_level:{evidence:{value:43,status:'provisional_level_up'},value:43,age_seconds:0},level_events:[event(status)]}));
    p.context.points=[point(0,42,9992),point(15,43,116)];
    p.run('chartMode="percentage";data.history=points;drawHistory()');
    assert.equal(p.elements['level-event'].textContent,banner);
    assert.match(p.elements['level-event'].title,/^Up from Lv\. 42, spotted when EXP reset/);
    assert.ok(p.elements['history-chart'].children.some(n=>n.tag==='text' && n.textContent===marker));
  }
});

// Same-origin (Python server) and a configured API origin (Pages export) poll identically.
for(const view of ['player','overlay'])for(const api of [null,'https://api.example.org'])test(`${view} ${api?'with an API origin ':''}polls name held history revisions, reuse unchanged sections and refetch in full after warming`,async()=>{
  const base=api ?? '';
  const requests=[],settle=async()=>{for(let i=0;i<4;i++)await new Promise(resolve=>setImmediate(resolve));};
  const rows=label=>[{event_id:label,timestamp:'2026-01-01T00:00:00Z'}],tracked=label=>({as_of:'2026-01-01T00:00:00Z',label});
  const body=(changes={})=>({player:player(),history_revision:'a'.repeat(16),tracked_revision:'b'.repeat(16),...changes});
  let reply=body({history:rows('first'),tracked_history:tracked('first')});
  const p=page(view,url=>{requests.push(url);return reply instanceof Error?Promise.reject(reply):Promise.resolve({ok:reply.status!==503,status:reply.status??200,json:async()=>reply});},'',api);
  await settle();
  assert.equal(requests[0],`${base}/api/players/alpha`);  // First load: nothing held, full body.
  const first=p.run('data.history');
  reply=body({player:player({reading:{...player().reading,percentage:'6.00',bp:600}})});  // Both sections unchanged and omitted.
  await p.run('poll()');
  assert.equal(requests.at(-1),`${base}/api/players/alpha?history=${'a'.repeat(16)}&tracked=${'b'.repeat(16)}`);
  assert.equal(p.run('data.history'),first);assert.equal(p.run('data.tracked_history.label'),'first');
  assert.equal(p.elements.percentage.textContent,'6.00%');  // Live values still update.
  reply=body({history_revision:'c'.repeat(16),history:rows('second')});  // History changed, tracked unchanged.
  await p.run('poll()');
  assert.equal(p.run('data.history[0].event_id'),'second');assert.equal(p.run('data.tracked_history.label'),'first');
  reply=new Error('offline');await p.run('poll()');assert.equal(p.run('failed'),true);
  reply=body({history_revision:'c'.repeat(16)});await p.run('poll()');  // Reconnect keeps the held revisions.
  assert.equal(requests.at(-1),`${base}/api/players/alpha?history=${'c'.repeat(16)}&tracked=${'b'.repeat(16)}`);
  assert.equal(p.run('failed'),false);assert.equal(p.run('data.history[0].event_id'),'second');
  reply={status:503,error:'warming_up'};await p.run('poll()');assert.equal(p.run('data'),null);  // Character change.
  reply=body({player:player({character:{id:2,label:'New character'}}),history_revision:'d'.repeat(16),tracked_revision:'e'.repeat(16),history:rows('new'),tracked_history:tracked('new')});
  await p.run('poll()');
  assert.equal(requests.at(-1),`${base}/api/players/alpha`);assert.equal(p.run('data.history[0].event_id'),'new');assert.equal(p.run('data.tracked_history.label'),'new');
  reply=body({history_revision:'f'.repeat(16),tracked_revision:'e'.repeat(16)});await p.run('poll()');  // Omitted but not the held revision: never reused.
  assert.equal(p.run('data.history'),undefined);
  reply=body({history_revision:'f'.repeat(16),tracked_revision:'e'.repeat(16),history:rows('healed'),tracked_history:tracked('new')});await p.run('poll()');
  assert.equal(requests.at(-1),`${base}/api/players/alpha`);assert.equal(p.run('data.history[0].event_id'),'healed');
});

test('homepage polls never name history revisions',async()=>{
  const requests=[];let open;const gate=new Promise(resolve=>{open=resolve;});
  const p=page('board',url=>{requests.push(url);return gate.then(()=>({ok:true,status:200,json:async()=>({players:[player()]})}));});
  p.run("el('entries').querySelectorAll=()=>[]");open();
  for(let i=0;i<4;i++)await new Promise(resolve=>setImmediate(resolve));
  await p.run('poll()');
  assert.deepEqual(requests,['/api/players','/api/players']);assert.equal(p.run('data.players.length'),1);assert.equal(p.run('failed'),false);
});

test('homepage ranks and renders the same without character-only current-level windows',()=>{
  const window=(gain,eligible)=>({available:true,gain:{approximate:gain},eligible,estimates:player().estimates,difference_percentage_points:'0.20',
    readings:10,coverage_seconds:{approximate:300},span_seconds:{approximate:300}});
  // Current-level values differ deliberately: any homepage read of them would change the output.
  const observed=gain=>({available:true,age_seconds:1,readings:10,coverage_seconds:{approximate:300},span_seconds:{approximate:300},estimated_exp:{value:{approximate:gain}}});
  const full=[['a',900,64],['b',300,65],['c',600,64]].map(([channel,gain,level])=>player({channel,reading:{...player().reading,level:{value:level,status:'agreement'}},
    tracked_status:'ready',windows:{5:window(gain,true),60:window(gain*2,true)},recent_windows:{5:window(gain,true),60:window(gain*2,true)},
    tracked_windows:{5:{observed:observed(gain)},60:{observed:observed(gain*2)}},
    current_level_windows:{5:{...window(10000-gain,true),reason:'observed_exp_decrease'},60:window(1,false)},
    tracked_current_level_windows:{5:{observed:observed(7)},60:{observed:observed(8)}}}));
  const shown=full.map(({current_level_windows,tracked_current_level_windows,...rest})=>rest);
  const board=fixtures=>{
    const p=page('board');p.run("el('entries').querySelectorAll=()=>[]");p.context.fixtures=fixtures;const results=[];
    for(const minutes of [5,60])for(const sort of ['exp_hour','level','movement']){
      p.run(`windowMinutes=${minutes};sort='${sort}';data={players:fixtures};renderBoard()`);
      results.push(p.run(`JSON.stringify([ranked(fixtures,'${sort}').map(r=>[r.player.channel,r.value,r.rank]),el('entries').children])`));
    }
    return results;
  };
  assert.deepEqual(board(shown),board(full));
});

// Saved-character roster (view-only selection).
const ALPHA={id:2,label:'Alpha',level:67,last_seen_at:'2026-01-01T00:00:00Z',current:true};
const BETA={id:3,label:'Beta',level:43,last_seen_at:'2025-12-31T22:00:00Z',current:false};
function body(roster,changes={}){return {player:player({character:{id:2,label:'Alpha'}}),roster,view:{character_id:2,current:true},served_at:'2026-01-01T00:00:00Z',...changes};}
function server(responses){
  const urls=[];
  return {urls,fetch:async url=>{urls.push(url);const next=responses.length>1?responses.shift():responses[0];return {ok:next.status==null,status:next.status ?? 200,json:async()=>next.body ?? next};}};
}
const settle=async()=>{for(let i=0;i<4;i++)await new Promise(resolve=>setImmediate(resolve));};

test('one saved character shows exactly the existing profile: no roster at all',async()=>{
  const api=server([body([ALPHA])]),p=page('player',api.fetch);await settle();
  assert.equal(p.elements.roster.hidden,true);assert.equal(p.elements['roster-all'].hidden,true);
  assert.equal(p.elements['player-name'].textContent,'Alpha');assert.equal(api.urls[0],'/api/players/alpha');
});

test('overlay character selector defaults to automatic, locks preview and URL, and preserves an unavailable lock',async()=>{
  const api=server([body([ALPHA,BETA])]),p=page('player',api.fetch);await settle();
  const select=p.elements['overlay-character'],frame=p.elements['overlay-preview'];
  assert.deepEqual(select.children.map(n=>[n.value,n.textContent]),[['','Automatic (most recent character)'],['2','Alpha'],['3','Beta']]);
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('character'),false);
  frame.dataset.loaded='true';select.value='3';select.listeners.change();
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('character'),'3');
  assert.equal(new URL(frame.src).searchParams.get('character'),'3');assert.equal(frame.dataset.loaded,'');
  assert.deepEqual(p.visits,[]);assert.equal(p.run('viewCharacter'),null);
  p.context.fixture=[ALPHA];p.run('roster=fixture;renderOverlayCharacters()');
  assert.equal(select.value,'3');assert.equal(select.children.at(-1).textContent,'Locked character unavailable');
  select.value='';select.listeners.change();
  assert.equal(new URL(frame.src).searchParams.has('character'),false);
});

for(const layout of ['card','bar','rates','chart'])test(`${layout} overlay stays locked across tracking changes and never falls back when the character disappears`,async()=>{
  const saved=body([ALPHA,BETA],{player:player({character:{id:3,label:'Beta'}}),view:{character_id:3,current:false},
    tracked_history:{as_of:'2026-01-01T01:00:00Z',chart_intervals:[]}});
  const api=server([saved,{...saved,roster:[{...ALPHA,current:false},{...BETA,current:true}]},{status:404,body:{error:'unknown_character'}}]);
  const p=page('overlay',api.fetch,`?layout=${layout}&character=3`);await settle();
  assert.equal(p.elements.character.textContent,'Beta');assert.match(p.elements.age.textContent,/^Updated/);
  assert.equal(p.run('viewCharacter'),'3');assert.equal(p.run('publicPace(data.player)?.active ?? false'),false);
  await p.run('poll()');assert.equal(p.elements.character.textContent,'Beta');
  await p.run('poll()');assert.equal(p.run('viewCharacter'),'3');assert.equal(p.run('data'),null);
  assert.equal(p.elements.exp.textContent,'—');assert.equal(p.elements.level.textContent,'Lv. —');
  assert.equal(p.elements['general-chart'].children.length,0);assert.equal(p.elements['overlay-chart'].children.length,0);
  assert.ok(api.urls.every(url=>new URL(url,'http://localhost').searchParams.get('character')==='3'));assert.deepEqual(p.visits,[]);
});

test('automatic overlays follow tracking; locked overlays reject malformed or mismatched character responses',async()=>{
  const api=server([body([ALPHA,BETA]),body([ALPHA,BETA],{player:player({character:{id:3,label:'Beta'}})})]),auto=page('overlay',api.fetch);
  await settle();assert.equal(auto.elements.character.textContent,'Alpha');await auto.run('poll()');assert.equal(auto.elements.character.textContent,'Beta');
  assert.ok(api.urls.every(url=>!url.includes('character=')));
  const wrong=server([body([ALPHA,BETA])]),locked=page('overlay',wrong.fetch,'?character=3');await settle();
  assert.equal(locked.run('data'),null);assert.notEqual(locked.elements.character.textContent,'Alpha');
  const invalid=server([{status:400,body:{error:'invalid_character'}}]),bad=page('overlay',invalid.fetch,'?character=bad');await settle();
  assert.equal(bad.run('viewCharacter'),'bad');assert.match(invalid.urls[0],/character=bad/);assert.equal(bad.run('data'),null);
});

test('a second saved character reveals the roster on the next poll; tracked character first and marked',async()=>{
  const api=server([body([ALPHA]),body([ALPHA,BETA])]),p=page('player',api.fetch);await settle();
  assert.equal(p.elements.roster.hidden,true);
  await p.run('poll()');
  assert.equal(p.elements.roster.hidden,false);
  const [alpha,beta]=p.elements['roster-track'].children;
  assert.equal(alpha.attributes['aria-current'],'page');assert.equal(beta.attributes['aria-current'],undefined);
  assert.equal(alpha.children[0].textContent,'Alpha');assert.equal(alpha.children[1].children[0].textContent,'Current');
  assert.equal(beta.href,'/stream/alpha?character=3');assert.equal(alpha.href,'/stream/alpha');
  assert.equal(p.elements['roster-all'].hidden,true);
});

test('choosing an inactive character is view-only, clears old numbers and discards a late response',async()=>{
  let release;const api=server([body([ALPHA,BETA])]),p=page('player',api.fetch);await settle();
  p.context.fetch=url=>{api.urls.push(url);return new Promise(resolve=>{release=resolve;});};
  p.run('poll()');  // An Alpha poll is in flight when the visitor clicks Beta.
  p.elements['roster-track'].children[1].listeners.click({button:0,preventDefault(){}});
  assert.deepEqual(p.visits.at(-1),['push','http://127.0.0.1:8765/stream/alpha?character=3']);
  assert.equal(p.run('data'),null);assert.equal(p.elements.exp.textContent,'—');
  assert.equal(p.elements['roster-track'].children[1].attributes['aria-current'],'page');
  release({ok:true,status:200,json:async()=>body([ALPHA,BETA])});await settle();
  assert.equal(p.run('data'),null,'Late Alpha body must not render under the Beta selection');
  assert.equal(p.timers.at(-1),0);
  const inactive=body([ALPHA,BETA],{player:player({character:{id:3,label:'Beta'},age_seconds:7200,stale:true,activity:{state:'historical_session'}}),view:{character_id:3,current:false}});
  p.context.fetch=async url=>{api.urls.push(url);return {ok:true,status:200,json:async()=>inactive};};
  await p.run('poll()');
  assert.match(api.urls.at(-1),/character=3/);
  assert.equal(p.elements['player-name'].textContent,'Beta');
  assert.match(p.elements.status.textContent,/^Not currently tracked · updated 2h ago/);
  assert.equal(p.elements.age.textContent,'');  // The age is in the status already; never twice.
  assert.equal(p.elements['segment-note'].textContent,'Saved history');
  assert.equal(p.elements['roster-track'].children[1].attributes['aria-current'],'page');
  assert.equal(p.elements['roster-track'].children[0].attributes['aria-current'],undefined);
});

test('a direct character URL is requested; an invalid one is ignored; an unknown one falls back to live',async()=>{
  const direct=server([body([ALPHA,BETA],{view:{character_id:3,current:false}})]);
  page('player',direct.fetch,'?character=3');await settle();assert.equal(direct.urls[0],'/api/players/alpha?character=3');
  const invalid=server([body([ALPHA,BETA])]);page('player',invalid.fetch,'?character=3%20OR%201');await settle();
  assert.equal(invalid.urls[0],'/api/players/alpha');
  const unknown=server([{status:404,body:{error:'unknown_character'}},body([ALPHA,BETA])]),p=page('player',unknown.fetch,'?character=99');await settle();
  assert.deepEqual(p.visits.at(-1),['replace','http://127.0.0.1:8765/stream/alpha']);
  assert.equal(p.run('viewCharacter'),null);assert.equal(p.timers.at(-1),0);
});

test('large rosters stay one row and add a searchable list of every character',async()=>{
  const many=Array.from({length:12},(_,i)=>({id:i+2,label:i?`Hero${i}`:'Alpha',level:30+i,last_seen_at:'2026-01-01T00:00:00Z',current:!i}));
  const p=page('player',server([body(many)]).fetch);await settle();
  assert.equal(p.elements['roster-track'].children.length,12);
  assert.equal(p.elements['roster-all'].hidden,false);assert.equal(p.elements['roster-count'].textContent,'All 12');
  p.elements['roster-search'].value='hero1';p.elements['roster-search'].listeners.input();
  assert.deepEqual(p.elements['roster-list'].children.filter(item=>!item.hidden).map(item=>item.dataset.name),['hero1','hero10','hero11']);
  const six=page('player',server([body(many.slice(0,6))]).fetch);await settle();assert.equal(six.elements['roster-all'].hidden,true);
});

test('reviewed I/l aliases search Characters and the profile roster without changing canonical labels',async()=>{
  const pair=[{...ALPHA,label:'CharAl',search_aliases:['CharAI'],channel:'a',online:true},
    {...BETA,label:'CharAI',search_aliases:['CharAl'],channel:'a',online:false}];
  const list=page('board',server([{characters:[...pair,{id:9,label:'CharAl',channel:'b'}]}]).fetch,'?mode=characters');await settle();
  for(const [search,expected] of [['charai',2],['charal',3],['unrelated',0]]){
    list.elements['character-filter'].value=search;list.run('renderCharacters()');
    assert.equal(list.elements.entries.children.length,expected);
  }
  const many=[...pair,...Array.from({length:6},(_,i)=>({id:10+i,label:`Other${i}`,current:false}))];
  const profile=page('player',server([body(many)]).fetch);await settle();
  for(const search of ['charai','charal']){
    profile.elements['roster-search'].value=search;profile.elements['roster-search'].listeners.input();
    assert.equal(profile.elements['roster-list'].children.filter(item=>!item.hidden).length,2);
  }
  assert.deepEqual(Array.from(profile.run('roster.slice(0,2).map(r=>r.label)')),['CharAl','CharAI']);
});

for(const view of ['player','overlay'])test(`${view} renders a validated level floor as the display level`,()=>{
  const p=page(view),evidence={value:67,status:'validated_level_floor',reason:'validated_level_floor',trusted:false};
  p.render(player({display_level:{value:67,status:'validated_level_floor',evidence,timestamp:'2026-01-01T00:00:00Z',age_seconds:1}}));
  assert.equal(p.elements.level.textContent,'Lv. 67');assert.match(p.elements.level.title,/^Last confirmed level for this character\.$/);
});

test('character Twitch links work with the existing API without source_kind, while explicit video sources remain plain text',async()=>{
  const characters=['twitch','file',undefined].map((source_kind,index)=>({id:index+1,label:`Hero${index}`,channel:'alpha',...(source_kind?{source_kind}:{})}));
  const p=page('board',server([{characters}]).fetch,'?mode=characters');await settle();
  const sources=p.elements.entries.children.map(row=>row.children[1].children[1]);
  assert.deepEqual(sources.map(s=>s.tag),['a','span','a']);
  assert.deepEqual(sources.map(s=>s.textContent),['ttv/alpha','Video · alpha','ttv/alpha']);
  assert.equal(sources[0].href,'https://www.twitch.tv/alpha');
  assert.equal(sources[0].target,'_blank');assert.equal(sources[0].rel,'noopener noreferrer');
  assert.equal(sources[0].title,'Watch alpha on Twitch');
  assert.equal(sources[2].href,'https://www.twitch.tv/alpha');
  assert.equal(sources[2].target,'_blank');assert.equal(sources[2].rel,'noopener noreferrer');
});

test('homepage Characters uses compact records, scoped links and no stale pace rankings',async()=>{
  const characters=[{...ALPHA,channel:'alpha',online:true},{...BETA,channel:'alpha',online:false},
    {...BETA,id:9,channel:'other',label:'Alpha',level:99,last_seen_at:null}];
  const api=server([{characters,served_at:'2026-01-01T00:00:00Z'}]);
  const p=page('board',api.fetch,'?mode=characters');await settle();
  assert.deepEqual(api.urls,['/api/players?mode=characters']);
  assert.equal(p.elements['entries'].children.length,3);
  assert.equal(p.elements['streamer-metrics'].hidden,true);assert.equal(p.elements['streamer-windows'].hidden,true);
  assert.equal(p.elements['character-sort-control'].hidden,false);
  // Live first, then highest level by default; the rank stays the level rank.
  const [alpha,other,beta]=p.elements.entries.children;assert.equal(other.dataset.character,9);assert.equal(other.dataset.rank,1);
  assert.equal(alpha.children[1].children[0].children[0].href,'/stream/alpha');  // Current character: the plain profile.
  assert.equal(beta.children[1].children[0].children[0].href,'/stream/alpha?character=3');
  assert.equal(other.children[1].children[0].children[0].href,'/stream/other?character=9');
  assert.deepEqual([alpha,beta].map(r=>[r.children[0].children[2].dataset.on,r.children[0].children[2].title,r.children[1].children.length]),
    [['true','Online',2],['false','Not currently tracked',2]]);
  assert.equal(other.children[2].children[1].children.at(-1).textContent,'Not seen yet');  // Under its EXP bar.
  assert.equal(p.elements['ranking-note'].textContent,'');
  p.characterSortButtons[2].listeners.click();
  assert.equal(p.elements.entries.children[0].dataset.character,2);
  p.elements['character-filter'].value='OTHER';p.elements['character-filter'].listeners.input();
  assert.equal(p.elements.entries.children.length,1);assert.equal(p.elements.entries.children[0].dataset.channel,'other');
  p.elements['character-filter'].value='missing';p.elements['character-filter'].listeners.input();assert.equal(p.elements.empty.hidden,false);
});

test('character sort pills default to Level and sort by Name, Level and Last seen independently of streamer sorting',async()=>{
  const characters=[{...ALPHA,channel:'alpha',reading:{timestamp:ALPHA.last_seen_at}},{...BETA,channel:'beta',reading:{timestamp:BETA.last_seen_at}},
    {id:9,label:'Aster',level:99,last_seen_at:null,channel:'aster'}];
  const p=page('board',server([{characters,served_at:'2026-01-01T00:00:00Z'}]).fetch,'?mode=characters');await settle();
  assert.deepEqual(p.characterSortButtons.map(b=>b.attributes['aria-pressed']),['false','true','false']);
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.character),[9,2,3]);
  for(const [index,order] of [[0,[2,9,3]],[1,[9,2,3]],[2,[2,3,9]]]){
    p.characterSortButtons[index].listeners.click();p.run('renderBoard()');
    assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.character),order);
    assert.equal(p.characterSortButtons[index].attributes['aria-pressed'],'true');
    assert.equal(p.characterSortButtons.filter(b=>b.attributes['aria-pressed']==='true').length,1);
    assert.equal(p.run('sort'),'level');
  }
});

test('Characters by Level break ties on EXP %, like Streamers; no reading ranks as 0% and unknown levels stay last',async()=>{
  const at='2026-01-01T00:00:00Z',row=(channel,level,bp,extra={})=>({id:channel,channel,label:channel,level,last_seen_at:at,
    reading:bp==null?null:{level:{value:level},bp,percentage:(bp/100).toFixed(2),timestamp:at},...extra});
  // 'e' was read at 99% of Lv. 90, then its badge showed 91: it stands at the start of 91.
  const characters=[row('a',91,5000),row('b',91,7500),row('c',92,100),row('d',91,null),row('f',null,null),
    row('e',91,9900,{reading:{level:{value:90},bp:9900,percentage:'99.00',timestamp:at},display_level:{value:91,timestamp:'2026-01-01T00:01:00Z'}})];
  const p=page('board',server([{characters,served_at:at}]).fetch,'?mode=characters');await settle();
  assert.deepEqual(p.elements.entries.children.map(r=>r.dataset.character),['c','b','a','d','e','f']);
  assert.deepEqual(p.elements.entries.children.map(r=>r.dataset.rank),[1,2,3,4,5,6]);
});

test('Last seen orders characters by saved EXP readings, ignoring newer character sightings',async()=>{
  const characters=[
    {...ALPHA,channel:'alpha',last_seen_at:'2026-01-01T00:00:00Z',reading:{timestamp:'2025-12-31T09:00:00Z'}},
    {...BETA,channel:'beta',last_seen_at:'2025-12-31T23:00:00Z',reading:{timestamp:'2025-12-31T23:59:03Z'}},
    {...ALPHA,id:9,channel:'missing',last_seen_at:'2026-01-01T00:00:00Z'},
    {...ALPHA,id:10,channel:'null',last_seen_at:'2026-01-01T00:00:00Z',reading:null}];
  const p=page('board',server([{characters,served_at:'2026-01-01T00:00:00Z'}]).fetch,'?mode=characters');await settle();
  p.characterSortButtons[2].listeners.click();
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.character),[3,2,9,10]);
});

test('character rows show the saved five-minute ETA in every sort, without a countdown or extra age label',async()=>{
  const eta={estimate:{seconds:{approximate:900}},window_minutes:5,age_seconds:299,historical:true};
  const characters=[{...ALPHA,channel:'alpha',recent_windows:{'5':{eta}}}];
  const p=page('board',server([{characters}]).fetch,'?mode=characters');await settle();
  const shown=()=>p.elements.entries.children[0].children[2].children[1].children.find(n=>n.textContent?.startsWith('Next level in'));
  p.run('windowMinutes=30');
  for(const button of p.characterSortButtons){button.listeners.click();assert.equal(shown().textContent,'Next level in 15m');}
  assert.match(shown().title,/5 min pace.*Not a live countdown/);
  p.context.performance.now=()=>1000;p.run('renderBoard()');assert.equal(shown().textContent,'Next level in 15m');
  p.context.performance.now=()=>2000;p.run('renderBoard()');assert.equal(shown(),undefined);
  p.context.performance.now=()=>0;eta.estimate.seconds.approximate=-1;p.run('renderBoard()');assert.equal(shown(),undefined);
});

test('character rows number every sort and reserve medals for Level, with Updated ages and missing rates dashed',async()=>{
  const characters=[{...ALPHA,channel:'alpha',reading:{timestamp:ALPHA.last_seen_at}},{...BETA,channel:'beta',reading:null}];
  const p=page('board',server([{characters,served_at:'2026-01-01T00:00:00Z'}]).fetch,'?mode=characters');await settle();
  for(const index of [0,1,2]){
    p.characterSortButtons[index].listeners.click();
    const rows=p.elements.entries.children;
    assert.deepEqual(rows.map(r=>r.children[3].textContent),[1,2]);
    assert.deepEqual(rows.map(r=>r.children[3].dataset.medal),index===1?[1,2]:['','']);
    assert.deepEqual(rows.map(r=>r.dataset.rank),index===1?[1,2]:['','']);
    assert.ok(rows.every(r=>r.children[4].children[0].textContent==='—'));
    assert.equal(rows[0].children[2].children[1].children.at(-1).textContent,'Updated 0s ago');
  }
});

test('time window buttons appear only while EXP / hour sorts the streamers',()=>{
  const p=page('board');p.context.fixture=player();
  for(const [sort,hidden] of [['level',true],['day',true],['exp_hour',false]]){
    p.run(`sort=${JSON.stringify(sort)};data={players:[fixture]};renderBoard()`);
    assert.equal(p.elements['streamer-windows'].hidden,hidden,sort);
    assert.ok(p.buttons.every(b=>!b.disabled));
  }
});

test('Level rows show only five-minute EXP/hour even when a longer window is selected',()=>{
  const p=page('board'),pace=(age,rate)=>({active:false,age_seconds:age,estimates:{exp_per_hour:{value:{approximate:rate}}}});
  p.context.fixture=player({recent_windows:{'5':{last_observed_pace:pace(300,2000)},'30':{last_observed_pace:pace(1,9000)}}});
  p.run('windowMinutes=30;data={players:[fixture]};renderBoard()');
  assert.equal(p.elements.entries.children[0].children[4].children[0].textContent,'2K');
  p.context.performance.now=()=>1000;p.run('renderBoard()');
  assert.equal(p.elements.entries.children[0].children[4].children[0].textContent,'—');
});

test('homepage search filters both lists, preserves text when switching, and only shows character sorting for Characters',async()=>{
  const streams={players:[player({channel:'lumi_stream',character:{label:'Lumi'}}),player({channel:'other',character:{label:'Beta'}})]};
  const characters={characters:[{...ALPHA,label:'Lumi',channel:'lumi_stream'},{...BETA,channel:'other'}]};
  const api=server([streams,characters,streams]),p=page('board',api.fetch);await settle();
  assert.equal(p.elements['character-sort-control'].hidden,true);
  p.elements['character-filter'].value=' LUMI ';p.elements['character-filter'].listeners.input();
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.channel),['lumi_stream']);
  assert.equal(p.elements['board-count'].textContent,'1 of 2 players');
  p.modes[1].listeners.click();await settle();
  assert.equal(p.elements['character-filter'].value,' LUMI ');assert.equal(p.elements['character-sort-control'].hidden,false);
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.channel),['lumi_stream']);
  p.modes[0].listeners.click();await settle();
  assert.equal(p.elements['character-filter'].value,' LUMI ');assert.equal(p.elements['character-sort-control'].hidden,true);
  p.elements['character-filter'].value='OTHER';p.elements['character-filter'].listeners.input();
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.channel),['other']);
  p.elements['character-filter'].value='missing';p.elements['character-filter'].listeners.input();
  assert.equal(p.elements.entries.children.length,0);assert.equal(p.elements.empty.textContent,'No streamers match your search.');
  p.elements['character-filter'].value='';p.elements['character-filter'].listeners.input();assert.equal(p.elements.entries.children.length,2);
});

test('homepage toggle is view-only, preserves default cards and handles Back/Forward without reload',async()=>{
  const streamers={players:[player()]},characters={characters:[{...ALPHA,channel:'alpha'}]};
  const api=server([streamers,characters,streamers,characters]),p=page('board',api.fetch);await settle();
  assert.equal(p.run('boardMode'),'streamers');assert.equal(p.elements.entries.children.length,1);
  p.modes[1].listeners.click();await settle();
  assert.equal(p.run('boardMode'),'characters');assert.match(p.visits[0][1],/\?mode=characters$/);
  assert.equal(p.modes[1].attributes['aria-pressed'],'true');
  p.context.location.search='';p.events.popstate();await settle();
  assert.equal(p.run('boardMode'),'streamers');assert.equal(p.elements['streamer-metrics'].hidden,false);
  p.context.location.search='?mode=characters';p.events.popstate();await settle();
  assert.equal(p.run('boardMode'),'characters');assert.equal(p.visits.length,1);
  assert.deepEqual(api.urls,['/api/players','/api/players?mode=characters','/api/players','/api/players?mode=characters']);
});

function dailyFixture(id=2) {
  return {character_id:id,available:true,start:'2026-01-01',end:'2026-01-30',served_at:'2026-01-31T12:00:00Z',points:[
    {utc_date:'2026-01-01',observed_at:'2026-01-01T23:00:00Z',level:40,current_exp:'100',percentage_bp:1000},
    {utc_date:'2026-01-02',observed_at:'2026-01-02T22:00:00Z',level:40,current_exp:'9223372036854775807',percentage_bp:9000},
    {utc_date:'2026-01-03',observed_at:'2026-01-03T21:00:00Z',level:null,current_exp:null,percentage_bp:9500},
    {utc_date:'2026-01-04',observed_at:'2026-01-04T20:00:00Z',level:41,current_exp:'0',percentage_bp:0}]};
}

test('History pill loads once per character, with local ranges, no live refresh and connected observations',async()=>{
  const requests=[],p=page('player',(url,options)=>{
    if(!url.includes('/daily-history'))return new Promise(()=>{});
    requests.push({url,options});return Promise.resolve({ok:true,json:async()=>dailyFixture()});
  });
  const render=()=>p.render(player({character:{id:2,label:'Alpha'}}));
  render();render();assert.equal(requests.length,0);
  p.run("chartMode='daily';syncDailyHistory();drawHistory()");await settle();
  assert.equal(requests.length,1);assert.equal(requests[0].url,'/api/players/alpha/daily-history?character=2&days=365');
  assert.equal(requests[0].options.cache,'no-store');assert.equal(p.elements['history-note'].hidden,false);
  assert.equal(p.elements['history-note'].style.visibility,'hidden');assert.equal(p.elements['history-note'].textContent,'\u00a0');
  assert.equal(p.elements['history-chart'].attributes.viewBox,'0 0 960 230');
  const shapes=p.elements['history-chart'].children;
  for(let i=0;i<20;i++)p.run('render()');assert.equal(requests.length,1);assert.equal(p.elements['history-chart'].children,shapes);
  p.run("chartMode='exp';drawHistory();chartMode='daily';syncDailyHistory();drawHistory();dailyDays=90;drawHistory()");await settle();
  assert.equal(requests.length,1);
  assert.equal(shapes.filter(n=>n.tag==='circle' && n.attributes.class==='sample').length,3);
  // The day that reached Lv. 41 is marked: a gold dot and its level above.
  assert.equal(shapes.filter(n=>n.attributes.class==='sample level-up').length,1);
  assert.equal(shapes.find(n=>n.attributes.class==='level-mark').textContent,'Lv. 41');
  assert.equal(shapes.filter(n=>n.attributes.class==='trend').length,2);
  assert.equal(shapes.filter(n=>n.attributes.class==='line-grid' && n.attributes.y1===n.attributes.y2).length,4);
  assert.equal(shapes.filter(n=>n.attributes.class==='chart-axis').length,2);
  assert.ok(shapes.some(n=>n.attributes.class==='chart-axis' && n.attributes.x1==='60' && n.attributes.x2==='60' && n.attributes.y1==='20' && n.attributes.y2==='190'));
  assert.ok(shapes.filter(n=>n.tag==='text').every(n=>!String(n.textContent).includes('+')));
  assert.match(shapes.find(n=>n.attributes.class==='point-hit' && n.dataset.tipText.includes('9,223')).dataset.tipText,/9,223,372,036,854,775,807 EXP/);
  p.run("setTimeZone('Pacific/Honolulu');drawHistory()");
  const localTip=p.elements['history-chart'].children.find(n=>n.attributes.class==='point-hit').dataset.tipText;
  assert.match(localTip,/Jan 1/);assert.doesNotMatch(localTip,/\(UTC\)/);
  p.run("setTimeZone('Asia/Tokyo');drawHistory()");
  assert.match(p.elements['history-chart'].children.find(n=>n.attributes.class==='point-hit').dataset.tipText,/Jan 2/);
  assert.equal(requests.length,1);
});

test('History hover strips cover the plot, split at observation midpoints and show vertical guides',()=>{
  const p=page('player');p.render(player());p.context.dailyFixture=dailyFixture();p.run('el("history-chart")');
  for(const count of [4,1])for(const width of [960,340]) {
    p.elements['history-chart'].clientWidth=width;
    p.run(`dailyData={...dailyFixture,points:dailyFixture.points.slice(0,${count})};chartMode='daily';dailyDrawKey='';drawHistory()`);
    const shapes=p.elements['history-chart'].children,hits=shapes.filter(n=>n.attributes.class==='point-hit');
    const guides=shapes.filter(n=>n.attributes.class==='point-guide'),dots=shapes.filter(n=>n.tag==='circle');
    assert.equal(hits.length,count===1?1:3);assert.equal(guides.length,hits.length);
    const x=n=>Number(n.attributes.x),right=n=>x(n)+Number(n.attributes.width);
    assert.equal(x(hits[0]),60);assert.equal(right(hits.at(-1)),width-40);
    hits.forEach((hit,i)=>{
      assert.equal(hit.attributes.y,'20');assert.equal(hit.attributes.height,'182');assert.equal(hit.attributes.tabindex,'0');
      assert.equal(shapes[shapes.indexOf(hit)+1],guides[i]);
      assert.equal(guides[i].attributes.x1,dots[i].attributes.cx);assert.equal(guides[i].attributes.x2,dots[i].attributes.cx);
      assert.equal(guides[i].attributes['aria-hidden'],'true');
      if(i) {
        assert.equal(x(hit),right(hits[i-1]));
        assert.equal(x(hit),(Number(dots[i-1].attributes.cx)+Number(dots[i].attributes.cx))/2);
      }
    });
    hits[0].listeners.pointerenter({pointerType:'mouse',clientX:100,clientY:25});
    assert.equal(p.run('tip.hidden'),false);assert.match(p.run('tip.textContent'),/Lv\. 40 · 10\.00%/);
    hits.at(-1).listeners.focus();assert.equal(p.run('tip.textContent'),hits.at(-1).dataset.tipText);
    assert.ok(dots.every(dot=>dot.attributes.tabindex===undefined));
  }
});

test('line charts have minor vertical grids and ticks for every axis label; History dates adapt to width and span',()=>{
  const p=page('player');p.render(player());p.context.dailyFixture=dailyFixture();
  p.run("dailyData={...dailyFixture,points:dailyFixture.points.filter(r=>r.level!=null).map((r,i)=>({...r,observed_at:['2026-01-01T23:00:00Z','2026-01-15T23:00:00Z','2026-01-30T23:00:00Z'][i]}))};el('history-chart')");
  for(const mode of ['percentage','daily'])for(const width of [960,340]) {
    p.elements['history-chart'].clientWidth=width;p.run(`chartMode='${mode}';drawHistory()`);
    const shapes=p.elements['history-chart'].children,grid=shapes.filter(n=>n.attributes.class==='line-grid');
    const dates=shapes.filter(n=>n.tag==='text' && n.attributes.y==='218');
    assert.equal(dates.length,width===340?3:mode==='daily'?7:5);
    const horizontal=grid.filter(n=>n.attributes.y1===n.attributes.y2),vertical=grid.filter(n=>n.attributes.x1===n.attributes.x2);
    assert.equal(horizontal.length,4);assert.equal(vertical.length,(dates.length-1)*2-1);
    assert.ok(vertical.every(n=>n.attributes.y1==='20' && n.attributes.y2==='190'));
    const ticks=shapes.filter(n=>n.attributes.class==='chart-tick');
    const xTicks=ticks.filter(n=>n.attributes.x1===n.attributes.x2),yTicks=ticks.filter(n=>n.attributes.y1===n.attributes.y2);
    assert.deepEqual(xTicks.map(n=>n.attributes.x1),dates.map(n=>n.attributes.x));
    assert.ok(xTicks.every(n=>n.attributes.y1==='190' && n.attributes.y2==='195'));
    assert.equal(yTicks.length,mode==='daily'?3:5);
    assert.ok(yTicks.every(n=>n.attributes.x1==='56' && n.attributes.x2==='60'));
  }
  p.run("dailyData={...dailyFixture,points:dailyFixture.points.slice(0,2).map((r,i)=>({...r,observed_at:`2026-01-01T2${i}:00:00Z`}))};dailyDrawKey='';drawHistory()");
  const dates=p.elements['history-chart'].children.filter(n=>n.tag==='text' && n.attributes.y==='218');
  assert.equal(dates.length,1,'A short history does not repeat the same date across the axis');
});

test('history errors stay quiet until a browser reload rather than retrying with live updates',async()=>{
  let attempts=0;const p=page('player',url=>{
    if(!url.includes('/daily-history'))return new Promise(()=>{});
    attempts++;return Promise.reject(new Error('Offline'));
  });
  p.render(player({character:{id:2,label:'Alpha'}}));p.run("chartMode='daily';syncDailyHistory()");await settle();
  p.run('render();render();dailyDays=90;drawHistory()');
  assert.equal(attempts,1);assert.match(p.elements['history-chart'].children[0].textContent,/couldn’t load/);
});

test('history discards late responses for the previous character and reuses already loaded character snapshots',async()=>{
  const pending=[],p=page('player',(url,options)=>{
    if(!url.includes('/daily-history'))return new Promise(()=>{});
    return new Promise(resolve=>pending.push({url,options,resolve}));
  });
  p.render(player({character:{id:2,label:'Alpha'}}));p.run("chartMode='daily';syncDailyHistory()");
  p.run("selectCharacter('3')");assert.equal(pending.length,2);assert.equal(pending[0].options.signal.aborted,true);
  assert.equal(p.elements['history-chart'].children.filter(n=>n.tag==='circle').length,0);
  pending[1].resolve({ok:true,json:async()=>dailyFixture(3)});await settle();
  pending[0].resolve({ok:true,json:async()=>dailyFixture(2)});await settle();
  assert.equal(p.run('dailyData.character_id'),3);
  p.run('dailyDays=90;syncDailyHistory()');assert.equal(pending.length,2);
  p.run("selectCharacter('2')");assert.equal(pending.length,3);
  pending[2].resolve({ok:true,json:async()=>dailyFixture(2)});await settle();
  p.run("selectCharacter('3')");assert.equal(pending.length,3);assert.equal(p.run('dailyData.character_id'),3);
});

test('profile title stays a native homepage link through roster changes, reloads and browser Back',()=>{
  const html=readFileSync(new URL('../src/exp_tracker/web/player.html',import.meta.url),'utf8');
  assert.match(html,/<a\b[^>]*id="back-to-list"[^>]*href="\/"/);
  for(const state of [null,{playerListBack:3}]) {
    const p=page('player',undefined,'',null,Math.random,undefined,new Map(),Date,state);
    p.context.document.referrer='http://127.0.0.1:8765/?mode=characters';p.context.history.length=4;
    p.run("selectCharacter('2');selectCharacter('3');selectCharacter(null,'replace')");
    p.context.location.search='?character=2';p.events.popstate();
    assert.equal(p.run('viewCharacter'),'2');
    assert.equal(p.elements['back-to-list'].href,'/');
    assert.equal(p.elements['back-to-list']?.listeners?.click,undefined);
    assert.equal(p.visits.some(v=>v[0]==='go'),false);
  }
});

test('the native profile title returns to the saved list mode, sorting, search, presence, window and jobs',()=>{
  for(const mode of ['streamers','characters']) {
    const storage=new Map(),query=mode==='characters'?'?mode=characters':'';
    const board=page('board',undefined,query,null,Math.random,undefined,storage);
    board.run("sort='exp_hour';characterSort='recent';presence='online';windowMinutes=30;el('character-filter').value='CharA';setJobs(['job:Cleric'])");
    board.events.pagehide();
    const profile=page('player',undefined,'',null,Math.random,undefined,storage);
    profile.run("selectCharacter('2');selectCharacter('3')");
    profile.context.location.search='?character=2';profile.events.popstate();
    const returnQuery=query?`${query}&restore=list`:'?restore=list';
    assert.equal(profile.elements['back-to-list'].href,'/'+returnQuery);
    assert.equal(profile.elements['back-to-list'].listeners?.click,undefined);
    const restored=page('board',undefined,returnQuery,null,Math.random,undefined,storage);
    assert.equal(restored.run('boardMode'),mode);assert.equal(restored.run('sort'),'exp_hour');
    assert.equal(restored.run('characterSort'),'recent');assert.equal(restored.run('presence'),'online');
    assert.equal(restored.run('windowMinutes'),30);assert.equal(restored.elements['character-filter'].value,'CharA');
    assert.equal(restored.run('jobFilter.join()'),'job:Cleric');
    assert.equal(new URL(restored.visits[0][1]).search,query);
    const historical=page('board',undefined,query,null,Math.random,undefined,storage,Date,{board:{sort:'day',presence:'offline'}});
    assert.equal(historical.run('sort'),'day');assert.equal(historical.run('presence'),'offline');
  }
});

test('direct homepage visits and its own title start fresh even when the tab or history holds list settings',()=>{
  const html=readFileSync(new URL('../src/exp_tracker/web/tracker.html',import.meta.url),'utf8');
  assert.match(html,/<a\b[^>]*class="brand"[^>]*href="\/"/);
  const storage=new Map(),previous=page('board',undefined,'?mode=characters',null,Math.random,undefined,storage);
  previous.run("sort='day';characterSort='recent';presence='offline';windowMinutes=30;el('character-filter').value='CharA';setJobs(['job:Cleric'])");
  previous.events.pagehide();
  for(const navigation of ['navigate','reload']) {
    const fresh=page('board',undefined,'',null,Math.random,undefined,storage,Date,previous.context.history.state,navigation);
    assert.equal(fresh.run('boardMode'),'streamers');assert.equal(fresh.run('sort'),'level');
    assert.equal(fresh.run('characterSort'),'level');assert.equal(fresh.run('presence'),'all');
    assert.equal(fresh.run('windowMinutes'),5);assert.equal(fresh.elements['character-filter'].value,'');
    assert.equal(fresh.run('jobFilter.length'),0);
  }
});

test('the list draws its last rows on every return, even after a failed poll, a long absence or a plain link',async()=>{
  const settle=()=>new Promise(setImmediate),offline=async()=>{throw new Error('offline');},storage=new Map();let online=true;
  const list=page('board',async()=>online?{ok:true,json:async()=>({players:[player()]})}:offline(),'',null,Math.random,undefined,storage);
  await settle();assert.equal(list.elements.entries.children.length,1);
  online=false;await list.run('poll()');assert.equal(list.elements.connection.textContent,'Reconnecting');
  list.events.pagehide();
  const saved=JSON.parse(storage.get('player-list-rows'));
  for(const [query,minutes] of [['?restore=list',0],['?restore=list',11],['',0],['',600]]) {
    storage.set('player-list-rows',JSON.stringify({...saved,at:saved.at-minutes*60000}));
    const back=page('board',offline,query,null,Math.random,undefined,storage);await settle();
    assert.equal(back.elements.entries.children.length,1,`${query} after ${minutes} min`);
    assert.equal(back.timers.at(-1),4000);
  }
  // Rows of the other list are not shown, and an empty list asks again sooner.
  const other=page('board',offline,'?mode=characters',null,Math.random,undefined,storage);await settle();
  assert.equal(other.elements.entries.children.length,0);assert.equal(other.timers.at(-1),1000);
});

test('unavailable or malformed saved list settings keep the homepage link usable',()=>{
  for(const stored of ['{broken','null']) {
    const storage=new Map([['player-list',stored]]);
    assert.equal(page('player',undefined,'',null,Math.random,undefined,storage).elements['back-to-list'].href,'/');
    assert.doesNotThrow(()=>page('board',undefined,'',null,Math.random,undefined,storage));
  }
  const p=page('board');
  p.context.sessionStorage.getItem=()=>{throw new Error('Storage unavailable');};
  p.context.sessionStorage.setItem=()=>{throw new Error('Storage unavailable');};
  assert.doesNotThrow(()=>p.events.pagehide());assert.equal(p.run('savedBoardSettings()'),null);
});

test('list filters survive a new document loaded from the same browser-history entry',()=>{
  const p=page('board');p.context.history.state={other:'retained'};
  p.run("sort='exp_hour';characterSort='recent';presence='offline';windowMinutes=30;el('character-filter').value='Quiet'");
  p.events.pagehide();
  const state=JSON.parse(JSON.stringify(p.context.history.state));
  assert.equal(state.other,'retained');
  const restored=page('board',undefined,'?mode=characters',null,Math.random,undefined,new Map(),Date,state);
  assert.equal(restored.run('boardMode'),'characters');
  assert.equal(restored.run('sort'),'exp_hour');assert.equal(restored.run('characterSort'),'recent');
  assert.equal(restored.run('presence'),'offline');assert.equal(restored.run('windowMinutes'),30);
  assert.equal(restored.elements['character-filter'].value,'Quiet');
  p.context.history.replaceState=()=>{throw new Error('History unavailable');};
  assert.doesNotThrow(()=>p.events.pagehide());
});

test('restored list settings validate sort, presence, time window and search length',()=>{
  const p=page('board',undefined,'',null,Math.random,undefined,new Map(),Date,
    {board:{sort:'unknown',characterSort:'unknown',presence:'__proto__',windowMinutes:999,search:'x'.repeat(300)}});
  assert.equal(p.run('sort'),'level');assert.equal(p.run('characterSort'),'level');
  assert.equal(p.run('presence'),'all');assert.equal(p.run('windowMinutes'),5);
  assert.equal(p.elements['character-filter'].value.length,100);
});

test('switching lists keeps the current one until the other arrives, then swaps everything at once',async()=>{
  let release;const characters={characters:[{...ALPHA,channel:'alpha',online:true}]};
  const p=page('board',url=>url.includes('mode=characters')?new Promise(resolve=>{release=()=>resolve({ok:true,status:200,json:async()=>characters});})
    :Promise.resolve({ok:true,status:200,json:async()=>({players:[player(),player({channel:'b'})]})}));await settle();
  p.modes[1].listeners.click();p.run('renderBoard()');  // Also through the 1 s refresh.
  assert.equal(p.modes[1].attributes['aria-pressed'],'true');assert.equal(p.elements.entries.attributes['aria-busy'],'true');
  assert.equal(p.elements.entries.children.length,2);assert.equal(p.elements['streamer-metrics'].hidden,false);
  release();await settle();
  assert.equal(p.elements.entries.children.length,1);assert.equal(p.elements['character-sort-control'].hidden,false);
  assert.equal(p.elements['streamer-metrics'].hidden,true);assert.equal(p.elements.entries.attributes['aria-busy'],'false');
});

test('homepage loading spinner follows initial load and warming channels in both lists, and stops on completion or failure',()=>{
  const p=page('board');p.run('renderBoard()');
  assert.equal(p.elements['board-count'].dataset.loading,'true');
  for(const mode of ['streamers','characters']){
    p.run(`shownMode=boardMode='${mode}';data={players:[],characters:[],warming:['alpha']};renderBoard()`);
    assert.equal(p.elements['board-count'].dataset.loading,'true');
    p.run('data.warming=[];renderBoard()');assert.equal(p.elements['board-count'].dataset.loading,'false');
    p.run("data.warming=['alpha'];failed=true;renderBoard()");assert.equal(p.elements['board-count'].dataset.loading,'false');
    p.run('failed=false');
  }
});

test('homepage discards a late Streamers response after changing to Characters',async()=>{
  let finish;const p=page('board',()=>new Promise(resolve=>{finish=resolve;}));
  p.modes[1].listeners.click();
  finish({ok:true,json:async()=>({players:[player()]})});await settle();
  assert.equal(p.run('boardMode'),'characters');assert.equal(p.run('data'),null);assert.equal(p.run('failed'),false);
  assert.equal(p.timers.at(-1),0);
});

test('viewed roster chip is positioned after last-seen labels fill its final width',async()=>{
  const p=page('player',server([body([ALPHA,BETA])]).fetch);await settle();
  const query=p.context.document.querySelectorAll;
  p.context.document.querySelectorAll=selector=>selector==='#roster [data-seen]'?
    p.elements['roster-track'].children.map(link=>link.children[1].children[0]).filter(n=>n.dataset.seen):query(selector);
  let positioned=false;
  p.elements['roster-track'].querySelector=()=>({scrollIntoView(){
    const beta=p.elements['roster-track'].children[1];
    assert.equal(beta.children[1].children[0].textContent,'2h ago');positioned=true;
  }});
  p.run("viewCharacter='3';renderRoster()");assert(positioned);
});

test('roster Current requires a confirmed EXP reading within five minutes and older readings show compact ages',()=>{
  const p=page('player');p.context.person={...ALPHA,last_seen_at:'2026-01-01T00:00:00Z'};
  p.render(player({character:{id:2,label:'Alpha'}}));p.run("data.served_at='2026-01-01T00:00:00Z'");
  assert.equal(p.run('rosterSeenText(person)'),'Current');
  p.context.performance.now=()=>300000;assert.equal(p.run('rosterSeenText(person)'),'Current');
  for(const [seconds,label] of [[600,'10m ago'],[36000,'10h ago'],[3*86400,'3d ago'],[70*86400,'10w ago'],[3650*86400,'10y ago'],[200*365*86400,'99y ago']]){
    p.context.performance.now=()=>seconds*1000;assert.equal(p.run('rosterSeenText(person)'),label);
  }
  p.context.performance.now=()=>0;p.context.person.last_seen_at='2026-01-01T00:00:00Z';
  p.run("data.player.reading.timestamp='2025-12-31T23:50:00Z'");
  assert.equal(p.run('rosterSeenText(person)'),'10m ago');  // A newer HUD sighting cannot refresh an old EXP reading.
  p.run("data.player.character.id=3");assert.equal(p.run('rosterSeenText(person)'),'0s ago');
  p.context.person.last_seen_at=null;assert.equal(p.run('rosterSeenText(person)'),'Pending');
});

test('viewed inactive roster character uses its saved EXP age and tooltip rather than its newer sighting',()=>{
  const p=page('player');p.context.person={...BETA,last_seen_at:'2025-12-31T23:59:00Z'};
  p.render(player({character:{id:3,label:'Beta'},reading:{timestamp:'2025-12-31T22:00:00Z'}}));
  p.run("data.served_at='2026-01-01T00:00:00Z'");
  assert.equal(p.run('rosterSeenText(person)'),'2h ago');
  assert.equal(p.run("rosterLink(person,'3','roster-chip').title"),p.run("'Beta · updated '+localTime(data.player.reading.timestamp)"));
  p.run("data.player.reading.timestamp='2025-12-31T23:59:00Z'");
  assert.equal(p.run('rosterSeenText(person)'),'1m ago');
});

test('unviewed roster characters use published EXP timestamps and never fall back to newer sightings when EXP is absent',()=>{
  const p=page('player');p.context.person={...BETA,last_seen_at:'2026-01-01T00:00:00Z',last_exp_at:'2025-12-31T22:00:00Z'};
  p.render(player({character:{id:2,label:'Alpha'}}));p.run("data.served_at='2026-01-01T00:00:00Z'");
  assert.equal(p.run('rosterSeenText(person)'),'2h ago');
  p.context.person.last_exp_at=null;assert.equal(p.run('rosterSeenText(person)'),'Pending');
  p.context.person={...ALPHA,last_exp_at:'2025-12-31T23:59:00Z'};
  p.run('data.player.character.id=3');assert.equal(p.run('rosterSeenText(person)'),'Current');
});

test('all character sorts show the published five-minute rate and expire it after five minutes',async()=>{
  const pace={active:false,age_seconds:299,estimates:{exp_per_hour:{value:{approximate:2000}}}};
  const characters=[{...ALPHA,channel:'alpha',recent_windows:{'5':{last_observed_pace:pace}}}];
  const p=page('board',server([{characters}]).fetch,'?mode=characters');await settle();
  for(const button of p.characterSortButtons){button.listeners.click();assert.equal(p.elements.entries.children[0].children[4].children[0].textContent,'2K');}
  p.context.performance.now=()=>2000;p.run('renderBoard()');
  assert.equal(p.elements.entries.children[0].children[4].children[0].textContent,'—');
});

test('overlay header text follows relative luminance and resets with the theme',()=>{
  const p=page('overlay');
  for(const [color,ink] of [['ffffff','dark'],['ffff00','dark'],['00ff00','dark'],['ff0000','dark'],['808080','dark'],['000000','light'],['0000ff','light']]){
    p.run(`applyOverlay(overlayOptions('?header=${color}'))`);assert.equal(p.context.document.body.dataset.headerInk,ink);
  }
  p.run("applyOverlay(overlayOptions('?theme=day'))");assert.equal(p.context.document.body.dataset.headerInk,'light');
  p.run("applyOverlay(overlayOptions('?header=invalid'))");assert.equal(p.context.document.body.dataset.headerInk,'light');
});

function rosterMouse(p=page('player')){
  const track=p.elements['roster-track'];track.clientWidth=200;track.scrollWidth=1000;
  let left=200,captured=null;
  Object.defineProperty(track,'scrollLeft',{get:()=>left,set:value=>{left=Math.max(0,Math.min(track.scrollWidth-track.clientWidth,value));}});
  track.setPointerCapture=id=>{captured=id;};track.hasPointerCapture=id=>captured===id;
  track.releasePointerCapture=()=>{captured=null;};
  const fire=(type,changes={})=>{
    const e={pointerType:'mouse',pointerId:1,isPrimary:true,button:0,buttons:1,clientX:150,
      deltaX:0,deltaY:0,deltaMode:0,detail:1,prevented:false,stopped:false,
      preventDefault(){this.prevented=true;},stopImmediatePropagation(){this.stopped=true;},...changes};
    track.listeners[type](e);return e;
  };
  return {p,track,fire,captured:()=>captured};
}

test('roster converts only vertical unmodified wheel input, including line and page units',()=>{
  const {track,fire}=rosterMouse();
  assert.equal(track.listenerOptions.wheel.passive,false);
  assert(fire('wheel',{deltaY:24}).prevented);assert.equal(track.scrollLeft,224);
  assert(fire('wheel',{deltaY:-2,deltaMode:1}).prevented);assert.equal(track.scrollLeft,192);
  assert(fire('wheel',{deltaY:1,deltaMode:2}).prevented);assert.equal(track.scrollLeft,392);
  for(const changes of [{deltaX:10},{deltaX:10,deltaY:40},...['ctrlKey','metaKey','shiftKey','altKey'].map(k=>({[k]:true,deltaY:50}))]){
    assert.equal(fire('wheel',changes).prevented,false);assert.equal(track.scrollLeft,392);
  }
});

test('roster gives the page its vertical wheel back at either boundary or without overflow',()=>{
  const {track,fire}=rosterMouse();track.scrollLeft=0;
  assert.equal(fire('wheel',{deltaY:-40}).prevented,false);
  assert(fire('wheel',{deltaY:2}).prevented);assert.equal(track.scrollLeft,2);
  track.scrollLeft=790;assert(fire('wheel',{deltaY:40}).prevented);assert.equal(track.scrollLeft,800);
  assert.equal(fire('wheel',{deltaY:40}).prevented,false);
  assert(fire('wheel',{deltaY:-40}).prevented);assert.equal(track.scrollLeft,760);
  track.scrollWidth=200;track.scrollLeft=0;
  assert.equal(fire('wheel',{deltaY:40}).prevented,false);
});

test('mouse drag captures after a small threshold, moves the strip, and suppresses only its pointer click',()=>{
  const {track,fire,captured}=rosterMouse();
  assert.equal(track.listenerOptions.click,true);
  assert.equal(fire('pointerdown').prevented,false);
  assert.equal(fire('pointermove',{clientX:147}).prevented,false);assert.equal(captured(),null);
  assert(fire('dragstart').prevented);
  assert(fire('pointermove',{clientX:100}).prevented);assert.equal(track.scrollLeft,250);
  assert.equal(captured(),1);assert.equal(track.dataset.dragging,'true');
  fire('pointerleave');assert.equal(captured(),1); // Captured release outside still finishes the drag.
  fire('pointerup',{buttons:0});assert.equal(captured(),null);assert.equal(track.dataset.dragging,undefined);
  assert.equal(fire('click',{detail:0}).prevented,false); // Keyboard activation is never swallowed.
  for(const changes of [{button:1},...['ctrlKey','shiftKey','metaKey','altKey'].map(k=>({[k]:true}))])assert.equal(fire('click',changes).prevented,false);
  const click=fire('click');assert(click.prevented && click.stopped);
  assert.equal(fire('click').prevented,false);
});

test('pointer cancellation, capture loss, early leave and released buttons clean up safely',()=>{
  for(const ending of ['pointercancel','lostpointercapture','released_buttons','modified_move']){
    const {track,fire,captured}=rosterMouse();fire('pointerdown');fire('pointermove',{clientX:100});
    if(ending==='released_buttons')fire('pointermove',{buttons:0});
    else if(ending==='modified_move')fire('pointermove',{ctrlKey:true});
    else fire(ending);
    assert.equal(track.dataset.dragging,undefined);assert.equal(captured(),null);
    fire('pointermove',{clientX:50});assert.equal(track.scrollLeft,250);
    fire('pointerdown');fire('pointerup',{buttons:0});assert.equal(fire('click').prevented,false);
  }
  const {track,fire}=rosterMouse();fire('pointerdown');fire('pointerleave');
  assert.equal(fire('pointermove',{clientX:50}).prevented,false);assert.equal(track.scrollLeft,200);
});

test('touch, pen, modified, secondary and nonoverflow gestures retain native behavior',()=>{
  for(const changes of [{pointerType:'touch'},{pointerType:'pen'},{button:1},{button:2},{isPrimary:false},
    ...['ctrlKey','metaKey','shiftKey','altKey'].map(k=>({[k]:true}))]){
    const {track,fire,captured}=rosterMouse();assert.equal(fire('pointerdown',changes).prevented,false);
    assert.equal(fire('pointermove',{...changes,clientX:80}).prevented,false);
    assert.equal(captured(),null);assert.equal(track.scrollLeft,200);
  }
  const {track,fire}=rosterMouse();track.scrollWidth=200;track.scrollLeft=0;
  fire('pointerdown');assert.equal(fire('pointermove',{clientX:80}).prevented,false);
});

test('a plain roster click navigates, a drag does not, and the next normal click still navigates',async()=>{
  const p=page('player',server([body([ALPHA,BETA])]).fetch);await settle();
  const {track,fire}=rosterMouse(p),beta=track.children[1];
  fire('pointerdown');fire('pointermove',{clientX:80});fire('pointerup',{buttons:0});
  const dragged=fire('click');if(!dragged.stopped)beta.listeners.click(dragged);
  assert.equal(p.visits.length,0);assert.equal(p.run('viewCharacter'),null);
  fire('pointerdown');fire('pointermove',{clientX:148});fire('pointerup',{buttons:0});
  const clicked=fire('click');if(!clicked.stopped)beta.listeners.click(clicked);
  assert.equal(p.run('viewCharacter'),'3');assert.match(p.visits.at(-1)[1],/\?character=3$/);
  assert.equal(p.elements['roster-list'].listeners?.wheel,undefined);
  assert.equal(p.elements['roster-search'].listeners?.pointerdown,undefined);
});

test('character page defaults: 15 min cards, 24h bar chart and a 15 min line chart',()=>{
  const p=page('player',undefined,'?defaults');
  assert.deepEqual(JSON.parse(p.run('JSON.stringify([windowMinutes,bucketSeconds,chartWindow,lineWindow])')),[15,1800,60,15]);
});

test('overlay URL options fall back on unknown values and accept only six-digit hex colours',()=>{
  const p=page('overlay');
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(overlayOptions("?layout=rates&name=nope&title=tracker&bar=ABCDEF&accent=red&header=%23123456"))')),
    {layout:'rates',plot:'bars',pacerange:'120',pacewindow:'10',title:'tracker',icon:'off',job:'off',showlevel:'on',name:'both',corners:'rounded',updated:'on',animation:'on',theme:'night',interval:'60',range:'60',bar:'abcdef'});
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(overlayOptions(""))')),{layout:'card',plot:'bars',pacerange:'120',pacewindow:'10',title:'site',icon:'off',job:'off',showlevel:'on',name:'both',corners:'rounded',updated:'on',animation:'on',theme:'night',interval:'60',range:'60'});
  assert.equal(p.run('overlayOptions("?icon=on").icon'),'on');
  assert.equal(p.run('overlayOptions("?job=on").job'),'on');assert.equal(p.run('overlayOptions("?job=yes").job'),'off');
  assert.equal(p.run('overlayOptions("?layout=bar").layout'),'bar');
  assert.equal(p.run('overlayOptions("?layout=unknown").layout'),'card');
  assert.equal(p.run('overlayOptions("?interval=1800&range=15").range'),'1440');
  assert.equal(p.run('overlayOptions("?interval=60&range=1440").range'),'60');
  assert.equal(p.run('overlayOptions("?interval=1800&range=720").range'),'720');
  assert.equal(p.run('overlayOptions("?interval=300&range=720").range'),'60');
  assert.equal(p.run('overlayOptions("?interval=bad&range=bad").interval'),'60');
});

test('overlay number animation follows the builder preview and copied URL without changing the player page',()=>{
  const p=page('player'),overlay=page('overlay'),updates=[];
  const choose=value=>p.overlayButtons.find(b=>b.closest().dataset.option==='animation' && b.dataset.value===value).listeners.click();
  p.elements['overlay-preview'].dataset.loaded='true';
  p.elements['overlay-preview'].contentWindow={applyOverlay:o=>updates.push({...o})};
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('animation'),false);
  assert.equal(overlay.run('overlayOptions("?animation=invalid").animation'),'on');
  choose('off');
  assert.equal(updates.at(-1).animation,'off');
  assert.equal(p.run('NumberTween.enabled'),true);
  const search=new URL(p.elements['overlay-url'].value).search;
  assert.equal(new URLSearchParams(search).get('animation'),'off');
  overlay.run(`applyOverlay(overlayOptions(${JSON.stringify(search)}))`);
  assert.equal(overlay.run('NumberTween.enabled'),false);
  assert.equal(overlay.run('NumberTween.duration'),3500);
  const off=p.overlayButtons.find(b=>b.closest().dataset.option==='animation' && b.dataset.value==='off');
  assert.equal(off.attributes['aria-pressed'],'true');
  choose('on');
  assert.equal(updates.at(-1).animation,'on');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('animation'),false);
  overlay.run('applyOverlay(overlayOptions(""))');assert.equal(overlay.run('NumberTween.enabled'),true);
});

test('page motion follows both scenery buttons while explicit overlay choices and URLs stay independent',()=>{
  const storage=new Map([['scenery','off']]);
  const p=page('player',undefined,'',null,Math.random,undefined,storage);
  const choose=value=>p.overlayButtons.find(b=>b.closest().dataset.option==='animation' && b.dataset.value===value).listeners.click();
  assert.equal(p.run('NumberTween.enabled'),false);
  assert.equal(p.run('document.body.dataset.motion'),'off');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('animation'),'off');
  p.elements['scenery-toggle-about'].listeners.click();
  assert.equal(p.run('NumberTween.enabled'),true);
  assert.equal(p.elements['scenery-toggle'].attributes['aria-pressed'],'true');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('animation'),false);
  choose('on');p.elements['scenery-toggle'].listeners.click();
  assert.equal(p.run('NumberTween.enabled'),false);
  assert.equal(p.elements['scenery-toggle-about'].attributes['aria-pressed'],'false');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('animation'),false);
  assert.equal(storage.get('scenery'),'off');
  assert.equal(page('overlay',undefined,'?animation=on',null,Math.random,undefined,storage).run('NumberTween.enabled'),true);
  assert.equal(page('overlay',undefined,'',null,Math.random,undefined,storage).run('NumberTween.enabled'),true);
  assert.equal(page('overlay',undefined,'?animation=off').run('NumberTween.enabled'),false);
  assert.equal(page('overlay').run('NumberTween.fps'),30);
  choose('off');p.elements['scenery-toggle-about'].listeners.click();
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('animation'),'off');
});

test('Twitch overlay corners default to rounded and empty headers reduce every suggested size by 14px',()=>{
  const p=page('player'),overlay=page('overlay');
  const choose=(key,value)=>[...p.overlayButtons,p.chartLayoutButton].find(b=>b.closest().dataset.option===key && b.dataset.value===value).listeners.click();
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('corners'),false);
  assert.equal(overlay.run('overlayOptions("?corners=invalid").corners'),'rounded');
  choose('corners','square');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('corners'),'square');
  for(const [layout,height] of [['card',160],['bar',160],['rates',110],['chart',180]]) {
    choose('layout',layout);
    for(const [title,name] of [['site','none'],['none','character'],['none','none']]) {
      choose('title',title);choose('name',name);
      const compact=title==='none' && name==='none',expected=height-(compact?14:0);
      assert.equal(p.elements['overlay-preview'].height,expected);
      assert.equal(p.elements['overlay-size'].textContent,`OBS size · 500 × ${expected}`);
      const search=new URL(p.elements['overlay-url'].value).search;
      overlay.run(`applyOverlay(overlayOptions(${JSON.stringify(search)}))`);
      assert.equal(overlay.context.document.body.dataset.compact,String(compact));
      assert.equal(overlay.context.document.body.dataset.corners,'square');
    }
  }
  choose('corners','rounded');
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('corners'),false);
});

test('Last updated defaults to shown and hiding its footer reduces every Twitch layout by 21px',()=>{
  const p=page('player'),overlay=page('overlay');
  const choose=(key,value)=>[...p.overlayButtons,p.chartLayoutButton].find(b=>b.closest().dataset.option===key && b.dataset.value===value).listeners.click();
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('updated'),false);
  assert.equal(overlay.run('overlayOptions("?updated=invalid").updated'),'on');
  choose('updated','off');
  for(const [layout,height] of [['card',160],['bar',160],['rates',110],['chart',180]]) {
    choose('layout',layout);
    for(const compact of [false,true]) {
      choose('title',compact?'none':'site');choose('name',compact?'none':'both');
      const expected=height-21-(compact?14:0);
      assert.equal(p.elements['overlay-preview'].height,expected);
      assert.equal(p.elements['overlay-size'].textContent,`OBS size · 500 × ${expected}`);
      const search=new URL(p.elements['overlay-url'].value).search;
      assert.equal(new URLSearchParams(search).get('updated'),'off');
      overlay.run(`applyOverlay(overlayOptions(${JSON.stringify(search)}))`);
      assert.equal(overlay.context.document.body.dataset.updated,'off');
    }
  }
  choose('updated','on');assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('updated'),false);
});

test('independent colours reach the live preview and copied URL; presets and reset clear overrides',()=>{
  const p=page('player'),updates=[],colors=['ffffff','123456','112233','445566','778899','aabbcc','334455'];
  const frame=p.elements['overlay-preview'];frame.dataset.loaded='true';frame.contentWindow={applyOverlay:o=>updates.push({...o})};
  p.colorInputs.forEach((input,i)=>{input.value='#'+colors[i];input.listeners.input();});
  const url=new URL(p.elements['overlay-url'].value);
  p.colorInputs.forEach((input,i)=>{
    const key=input.dataset.color;
    assert.equal(url.searchParams.get(key),colors[i]);assert.equal(updates.at(-1)[key],colors[i]);
  });
  const overlay=page('overlay',undefined,url.search);
  assert.equal(overlay.context.document.body.dataset.panelInk,'dark');
  p.colorInputs.forEach((input,i)=>assert.equal(overlay.context.document.body.style['--'+input.dataset.color],'#'+colors[i]));
  overlay.run('applyOverlay(overlayOptions("?background=000000&graph=invalid&text=red&level=%23112233"))');
  assert.equal(overlay.context.document.body.dataset.panelInk,'light');
  for(const key of ['graph','text','level','bar','header'])assert.equal(overlay.context.document.body.style['--'+key],undefined);
  overlay.run('applyOverlay(overlayOptions("?accent=abcdef"))');
  assert.equal(overlay.context.document.body.style['--accent'],'#abcdef');
  p.themeButtons[1].listeners.click();
  assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('theme'),'day');
  for(const input of p.colorInputs)assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has(input.dataset.color),false);
  assert.equal(p.colorInputs[0].value,'#fff9e9');
  p.colorInputs[0].value='#010203';p.colorInputs[0].listeners.input();p.elements['overlay-reset'].listeners.click();
  assert.equal(p.colorInputs[0].value,'#fff9e9');assert.equal(updates.at(-1).background,undefined);
});

test('all colour presets fill every picker, round-trip in URLs and reset custom badge colours',()=>{
  const p=page('player');
  for(const button of p.themeButtons) {
    button.listeners.click();
    const url=new URL(p.elements['overlay-url'].value);
    assert.equal(p.run(`overlayOptions(${JSON.stringify(url.search)}).theme`),button.dataset.value);
    p.colorInputs.forEach(input=>assert.match(input.value,/^#[0-9a-f]{6}$/));
    const badge=p.colorInputs.find(input=>input.dataset.color==='badge'),original=badge.value;
    badge.value='#abcdef';badge.listeners.input();
    assert.equal(new URL(p.elements['overlay-url'].value).searchParams.get('badge'),'abcdef');
    p.elements['overlay-reset'].listeners.click();assert.equal(badge.value,original);
    assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has('badge'),false);
  }
});

test('random palettes keep readable values across the hue wheel and copy custom colours without a preset',()=>{
  const p=page('player'),updates=[];
  const palettes=p.run(`Array.from({length:4320},(_,i)=>{
    const draws=[Math.floor(i/12)/360,Math.floor(i/2)%2*.75,(Math.floor(i/4)%3+.1)/3,i%2*.999];
    let call=0;Math.random=()=>draws[call++];
    return randomOverlayColors();
  })`);
  const luminance=hex=>hex.match(/../g).map(c=>{const v=parseInt(c,16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
  const contrast=(a,b)=>{const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);};
  for(const palette of palettes) {
    for(const hex of Object.values(palette))assert.match(hex,/^[0-9a-f]{6}$/);
    assert.ok(contrast(palette.text,palette.background)>=4.5);
    assert.ok(contrast(palette.level,palette.badge)>=4.5);
    assert.ok(contrast(palette.graph,palette.background)>=3,JSON.stringify(palette));
  }
  assert.ok(new Set(palettes.map(o=>o.background)).size>=90);
  assert.ok(luminance(palettes[0].background)<.1);
  assert.ok(luminance(palettes[4].background)>.8);
  assert.ok(luminance(palettes[8].background)<.1);
  const spread=hex=>{const rgb=hex.match(/../g).map(c=>parseInt(c,16));return Math.max(...rgb)-Math.min(...rgb);};
  assert.ok(spread(palettes[8].header)>spread(palettes[0].header));
  const frame=p.elements['overlay-preview'];frame.dataset.loaded='true';frame.contentWindow={applyOverlay:o=>updates.push({...o})};
  p.elements['overlay-character'].value='12';frame.dataset.character='12';p.themeButtons[3].listeners.click();
  p.elements['overlay-randomize'].listeners.click();
  const first=p.elements['overlay-url'].value,url=new URL(first);
  assert.equal(url.searchParams.has('theme'),false);assert.equal(url.searchParams.get('character'),'12');
  for(const input of p.colorInputs) {
    assert.equal(input.value,'#'+url.searchParams.get(input.dataset.color));
    assert.equal(updates.at(-1)[input.dataset.color],url.searchParams.get(input.dataset.color));
  }
  assert.ok(p.themeButtons.every(b=>b.attributes['aria-pressed']==='false'));
  p.context.Math.random=()=>.25;p.elements['overlay-randomize'].listeners.click();
  assert.notEqual(p.elements['overlay-url'].value,first);
  p.elements['overlay-reset'].listeners.click();
  assert.equal(p.themeButtons[0].attributes['aria-pressed'],'true');
  for(const input of p.colorInputs)assert.equal(new URL(p.elements['overlay-url'].value).searchParams.has(input.dataset.color),false);
});

test('EXP history controls update the General preview and copied URL with the selected interval and range',()=>{
  const p=page('player',undefined,'?defaults'),updates=[];p.render(player());
  const frame=p.elements['overlay-preview'];frame.dataset.loaded='true';frame.contentWindow={applyOverlay:options=>updates.push({...options})};
  const options=()=>p.run(`overlayOptions(new URL(el('overlay-url').value).search)`);
  assert.equal(options().interval,'1800');assert.equal(options().range,'1440');
  p.bucketButtons[0].listeners.click();p.chartButtons[0].listeners.click();
  assert.equal(options().interval,'60');assert.equal(options().range,'15');
  p.bucketButtons[1].listeners.click();p.chartButtons[1].listeners.click();
  assert.equal(options().interval,'300');assert.equal(options().range,'30');
  assert.equal(updates.at(-1).interval,'300');assert.equal(updates.at(-1).range,'30');
  p.bucketButtons[2].listeners.click();
  assert.equal(options().interval,'1800');assert.equal(options().range,'1440');
  assert.equal(updates.at(-1).range,'1440');
  assert.deepEqual(p.chartButtons.map(b=>b.disabled),[true,true,true,false,false]);
  p.chartButtons[3].listeners.click();
  assert.equal(options().range,'720');assert.equal(updates.at(-1).range,'720');
  assert.equal(p.chartButtons[3].attributes['aria-pressed'],'true');
  p.chartButtons[0].listeners.click();assert.equal(options().range,'720'); // Disabled short window cannot change the long view.
  p.bucketButtons[0].listeners.click();
  assert.deepEqual(p.chartButtons.map(b=>b.disabled),[false,false,false,true,true]);
  assert.equal(options().range,'30'); // Keep the previous short-window selection.
  p.chartButtons[4].listeners.click();assert.equal(options().range,'30');
  p.bucketButtons[2].listeners.click();assert.equal(options().range,'720');
  p.chartButtons[4].listeners.click();assert.equal(options().range,'1440');
});

test('12h profile bars select the latest 24 half-hour buckets from live, saved or unavailable history',()=>{
  for(const source of ['live','saved','unavailable']) {
    const p=page('player',undefined,'?defaults'),end=Date.parse('2026-01-02T00:00:00Z');
    const values=Array.from({length:48},(_,i)=>i<24?99999:i===24?0:i===25?null:i);
    p.context.packet={served_at:new Date(end).toISOString(),player:player({character:{id:1,label:'Main'},level_events:[{timestamp:'2026-01-01T06:00:00Z',level:60}]})};
    p.context.rolling={character_id:1,start:new Date(end-86400000).toISOString(),end:new Date(end).toISOString(),as_of:new Date(end).toISOString(),
      buckets:values.map((v,i)=>({start:new Date(end-(48-i)*1800000).toISOString(),end:new Date(end-(47-i)*1800000).toISOString(),value:v==null?null:{approximate:v},state:v==null?'missing':'covered',covered:{approximate:1800}}))};
    p.context.summary={character_id:1,as_of:new Date(end).toISOString(),day_buckets:values};
    p.run(`data=packet;rollingData=${source==='live'?'rolling':'null'};if(rollingData)data.tracked_history=rollingData;${source==='saved'?"data={summary};viewCharacter='1';":''}drawHistory()`);
    assert.equal(p.elements['history-chart'].children.filter(n=>n.attributes.class?.startsWith('exp-column')).length,48);
    p.chartButtons[3].listeners.click();
    const svg=p.elements['history-chart'];
    assert.equal(svg.dataset.start,'2026-01-01T12:00:00.000Z');assert.equal(svg.dataset.end,'2026-01-02T00:00:00.000Z');
    assert.equal(svg.children.filter(n=>n.attributes.class?.startsWith('exp-column')).length,24);
    assert.equal(svg.children.filter(n=>n.attributes.class==='exp-column missing').length,source==='unavailable'?24:1);
    assert.match(p.elements['history-note'].textContent,/last 12 hours/);
    assert.equal(p.elements['level-event'].hidden,true);
    p.chartButtons[4].listeners.click();assert.equal(svg.children.filter(n=>n.attributes.class?.startsWith('exp-column')).length,48);
    if(source==='live')assert.equal(p.elements['level-event'].hidden,false);
  }
});

test('General overlay shows minute history, preserves missing and zero bins, and switches to the EXP bar layout',()=>{
  const p=page('overlay');p.render(player());
  p.context.tracked={as_of:'2026-01-01T01:00:00Z',chart_intervals:[
    {start:'2026-01-01T00:48:30Z',end:'2026-01-01T00:49:00Z',value:{approximate:0},policy:'public_endpoint_window_v2'},
    {start:'2026-01-01T00:51:30Z',end:'2026-01-01T00:52:00Z',value:{approximate:400},policy:'public_endpoint_window_v2'}]};
  p.run('data.tracked_history=tracked;renderPlayer()');
  const bars=p.elements['general-chart'].children;
  assert.equal(bars.length,60);assert.equal(bars.filter(b=>b.attributes.class==='bar').length,2);
  assert.equal(bars.filter(b=>b.attributes.class==='none').length,58);
  assert.ok(bars.every(b=>b.attributes.width>0));
  assert.equal(p.elements.progress.value,5.9);assert.equal(p.elements.rate.textContent,'2K');
  p.run('applyOverlay(overlayOptions("?layout=bar"))');
  assert.equal(p.context.document.body.dataset.layout,'bar');
  assert.equal(p.elements.progress.value,5.9);assert.equal(p.elements.rate.textContent,'2K');
  // The EXP chart layout follows the chosen interval and window, as the General card does.
  p.run('applyOverlay(overlayOptions("?layout=chart"))');assert.equal(p.elements['overlay-chart'].children.filter(n=>n.tag==='rect').length,60);
  assert.equal(p.elements['hour-caption'].textContent,'EXP per 1 min · last hour');
  p.run('applyOverlay(overlayOptions("?layout=chart&interval=300&range=60"))');assert.equal(p.elements['overlay-chart'].children.filter(n=>n.tag==='rect').length,12);
  assert.equal(p.elements['hour-caption'].textContent,'EXP per 5 min · last hour');
  p.run('delete data.tracked_history;applyOverlay(overlayOptions(""))');
  assert.equal(p.elements['general-chart'].children.length,0);
});

test('General history respects saved chart intervals and uses the same 24h aggregate bins as EXP history',()=>{
  const p=page('overlay');p.render(player());
  p.context.tracked={as_of:'2026-01-01T01:00:00Z',chart_intervals:[],buckets:Array.from({length:48},(_,i)=>({value:i===47?{approximate:700}:null}))};
  p.run('data.tracked_history=tracked');
  for(const [interval,range,bins,label] of [['60','15',15,'1 min · last 15 min'],['300','60',12,'5 min · last hour'],['1800','720',24,'30 min · 12h'],['1800','1440',48,'30 min · 24h']]){
    p.run(`applyOverlay(overlayOptions('?interval=${interval}&range=${range}'))`);
    assert.equal(p.elements['general-chart'].children.length,bins);
    assert.equal(p.elements['general-history-caption'].textContent,label);
  }
  assert.equal(p.elements['general-chart'].children.filter(b=>b.attributes.class==='bar').length,1);
  assert.equal(p.elements['hour-total'].textContent,'700 EXP');
  p.run('tracked.buckets[0].value={approximate:100};applyOverlay(overlayOptions("?interval=1800&range=720"))');
  assert.equal(p.elements['general-chart'].children.length,24);assert.equal(p.elements['hour-total'].textContent,'700 EXP');
  p.run('applyOverlay(overlayOptions("?interval=1800&range=1440"))');
  assert.equal(p.elements['general-chart'].children.length,48);assert.equal(p.elements['hour-total'].textContent,'800 EXP');
});

test('profile and linked overlay use chart-only bucket values while preserving the tracked total',()=>{
  const p=page('player');p.render(player());
  p.context.tracked={character_id:2,as_of:'2026-01-01T03:00:00Z',start:'2025-12-31T03:00:00Z',end:'2026-01-01T03:00:00Z',
    buckets:Array.from({length:48},(_,i)=>({start:new Date(Date.parse('2025-12-31T03:00:00Z')+i*1800000).toISOString(),
      end:new Date(Date.parse('2025-12-31T03:00:00Z')+(i+1)*1800000).toISOString(),value:i>=46?{approximate:100000}:null,
      chart_value:i===47?{approximate:150}:null,covered:{approximate:15},state:i>=46?'partial':'missing'})),tracked_exp:{approximate:200000}};
  p.run('data.player.character.id=2;data.tracked_history=rollingData=tracked;bucketSeconds=1800;drawExpHistory()');
  const bars=p.elements['history-chart'].children.filter(b=>b.tag==='rect' && b.attributes.class?.startsWith('exp-column'));
  assert.equal(bars.filter(b=>b.attributes.class==='exp-column').length,1);
  assert.equal(bars.filter(b=>b.attributes.class==='exp-column missing').length,47);
  p.run("drawHourChart(el('general-chart'),1800,86400)");
  assert.equal(p.elements['general-chart'].children.filter(b=>b.attributes.class==='bar').length,1);
  assert.equal(p.elements['hour-total'].textContent,'150 EXP');
  assert.equal(p.run('data.tracked_history.tracked_exp.approximate'),200000);
});

test('minute bucket rendering rejects observation gaps over an hour without removing the next short interval',()=>{
  const p=page('player');p.context.rows=[
    {connect_previous:true,gain:{start:'2026-01-01T00:00:00Z',end:'2026-01-01T02:00:00Z',value:{approximate:100000},policy:'public_endpoint_window_v2'}},
    {connect_previous:true,gain:{start:'2026-01-01T02:00:30Z',end:'2026-01-01T02:01:00Z',value:{approximate:150},policy:'public_endpoint_window_v2'}}];
  assert.equal(p.run("bucketHistory(rows,Date.parse('2026-01-01T02:01:00Z'),300,86400).bins.reduce((sum,b)=>sum+(b.value??0),0)"),150);
});

test('EXP bars just over 10K fill the plot and their overlay label stays inside the right edge',()=>{
  const p=page('player');
  p.context.tracked={character_id:1,as_of:'2026-01-01T01:00:00Z',chart_intervals:[
    {start:'2026-01-01T00:59:30Z',end:'2026-01-01T01:00:00Z',value:{approximate:10600},policy:'public_endpoint_window_v2'}
  ]};
  p.run("data={player:{character:{id:1}},tracked_history:tracked};rollingData=tracked;bucketSeconds=60;chartWindow=60;drawExpHistory();drawHourChart(el('overlay-chart'),60,3600)");
  const profile=p.elements['history-chart'].children;
  assert.deepEqual(profile.filter(n=>n.tag==='text' && n.attributes.x==='50').map(n=>n.textContent),['0','2.5K','5.0K','7.5K','10.0K']);
  const column=profile.find(n=>n.attributes.class==='exp-column');
  assert.ok(Number(column.attributes.height)>150);
  const overlay=p.elements['overlay-chart'].children;
  const peak=overlay.find(n=>n.attributes.class==='peak'),bar=overlay.find(n=>n.attributes.class==='bar');
  assert.deepEqual(overlay.filter(n=>n.attributes.class==='axis').map(n=>n.textContent),['10.0K','5.0K']);
  assert.equal(peak.textContent,'10.6K');
  assert.ok(Number(bar.attributes.height)>65);
  assert.ok(Number(peak.attributes.y)>=9 && Number(peak.attributes.y)<Number(bar.attributes.y));
  assert.ok(Number(peak.attributes.x)+17<=462);
});

test('custom OBS rate and ETA cells expire at their own cutoff between API polls',()=>{
  const p=page('overlay',undefined,'?layout=rates&rates1=rate:5&rates2=percent:5&rates3=eta:5&rates4=rate:15');
  const cells=Array.from({length:4},()=>{
    const cell=new Element('strong'), label=new Element('span');
    cell.parentElement={querySelector:()=>label};return cell;
  });
  p.context.document.querySelectorAll=selector=>selector==='.rate-stats strong'?cells:[];
  const base=player({age_seconds:299,stale:true});
  const pace={active:false,age_seconds:299,estimates:base.estimates};
  base.recent_windows={5:{last_observed_pace:pace,eta:{estimate:base.estimates.eta,age_seconds:299,window_minutes:5,historical:true}},15:{last_observed_pace:pace}};
  const values=()=>cells.map(cell=>cell.textContent);
  p.render(base);
  assert.deepEqual(values(),['2K','12.00%','15m','2K']);
  p.context.performance.now=()=>1000;p.run('renderPlayer()');
  assert.deepEqual(values(),['—','—','—','2K']);
  p.context.performance.now=()=>121000;p.run('renderPlayer()');
  assert.deepEqual(values(),['—','—','—','2K']);
  assert.equal(p.elements.rate.textContent,'2K');
  p.context.performance.now=()=>0;
  p.render(player({recent_windows:{5:livePace(0)}}));
  assert.equal(cells[0].textContent,'0');
});

test('overlay rates read each lookback window; the last-hour chart keeps untracked bins unknown',()=>{
  const p=page('overlay');
  const pace=rate=>({active:true,age_seconds:0,estimates:{exp_per_hour:{value:{approximate:rate}},percentage_per_hour:null,eta:null}});
  const base=player({recent_windows:{'15':{pace:pace(1500)},'60':{pace:pace(6000)}}});p.render(base);
  assert.equal(p.run('publicPace(data.player,15).estimates.exp_per_hour.value.approximate'),1500);
  assert.equal(p.run('publicPace(data.player,60).estimates.exp_per_hour.value.approximate'),6000);
  assert.equal(p.run('publicPace(data.player,30)'),null);
  p.context.tracked={as_of:'2026-01-01T01:00:00Z',chart_intervals:[{start:'2026-01-01T00:51:30Z',end:'2026-01-01T00:52:00Z',value:{approximate:400},policy:'public_endpoint_window_v2'}]};
  p.run('data.tracked_history=tracked;drawHourChart()');
  const shapes=p.elements['overlay-chart'].children,bars=shapes.filter(n=>n.tag==='rect');
  assert.equal(bars.length,12);assert.equal(bars.filter(b=>b.attributes.class==='bar').length,1);
  assert.equal(p.elements['hour-total'].textContent,'400 EXP');
  // Round grid values and the peak bar's value.
  assert.deepEqual(shapes.filter(n=>n.tag==='text').map(n=>[n.attributes.class,n.textContent]),[['axis','400'],['axis','200'],['peak','400']]);
});

test('the online filter cycles all, online, offline, ranks what it shows and carries over to Characters',()=>{
  const p=page('board');p.context.fixtures=[player({channel:'a'}),player({channel:'b',twitch:{status:'offline'}}),player({channel:'c'})];
  p.run('data={players:fixtures};renderBoard()');
  const shown=()=>[p.elements.entries.children.map(r=>[r.dataset.channel,r.dataset.rank]),p.elements['board-count'].textContent,p.elements.presence.textContent];
  assert.deepEqual(shown(),[[['a',1],['c',1],['b',1]],'3 players','All']);  // Live first.
  p.elements.presence.listeners.click();assert.deepEqual(shown(),[[['a',1],['c',1]],'2 of 3 players','Online']);
  p.elements.presence.listeners.click();assert.deepEqual(shown(),[[['b',1]],'1 of 3 players','Offline']);
  p.elements.presence.listeners.click();p.elements.presence.listeners.click();  // All, then Online again.
  p.run(`boardMode=shownMode='characters';data={characters:[{id:1,label:'A',level:5,last_seen_at:null,current:true,channel:'a',online:true},
    {id:2,label:'B',level:4,last_seen_at:null,current:false,channel:'a',online:false}]};renderBoard()`);
  assert.deepEqual([p.elements.entries.children.map(r=>r.dataset.character),p.elements['board-count'].textContent],[[1],'1 of 2 characters']);
});

test('a stream live in another category reads Not in MapleStory; blank or unknown categories stay Online',()=>{
  const p=page('board');
  const status=game_name=>{p.context.sample=player({twitch:{status:'live',game_name}});return p.run('statusText(sample)');};
  assert.deepEqual(['MapleStory','Just Chatting','',undefined].map(status),['Online','Not in MapleStory','Online','Online']);
});

test('level ranking breaks ties on EXP % within the level and still shows the level',()=>{
  const p=page('board'),at=(channel,level,bp)=>player({channel,reading:{...player().reading,bp,level:{value:level,status:'agreement'}}});
  p.context.fixtures=[at('a',65,5000),at('b',65,7500),at('c',66,100),at('d',65,7500)];
  const rows=JSON.parse(p.run('JSON.stringify(ranked(fixtures,"level").map(r=>[r.player.channel,r.value,r.rank]))'));
  assert.deepEqual(rows,[['c',66,1],['b',65,2],['d',65,2],['a',65,4]]);
});

test('24 hour ranking uses the saved total, including streams that are not live',()=>{
  const p=page('board'),day=gain=>({tracked_status:'ready',tracked_windows:{1440:{available:true,gain:{approximate:gain}}}});
  p.context.fixtures=[player({channel:'a',...day(500)}),player({channel:'b',stale:true,...day(9000)}),player({channel:'c'})];
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(ranked(fixtures,"day").map(r=>[r.player.channel,r.rank]))')),[['b',1],['a',2],['c',null]]);
});

test('the Pages export calls its configured API origin; backend-served pages stay same-origin',async()=>{
  const api=server([body([ALPHA],{history:[]})]),p=page('player',api.fetch,'?character=2','https://api.example.org');await settle();
  assert.equal(api.urls[0],'https://api.example.org/api/players/alpha?character=2');
  assert.ok(api.urls.includes('https://api.example.org/api/players/alpha/history'));
  // Overlay links and character links stay on the page's own origin, never the API's.
  assert.equal(p.elements['overlay-url'].value,'http://127.0.0.1:8765/live/overlay/alpha?interval=1800&range=1440');
  const board=server([{players:[]}]);page('board',board.fetch,'','https://api.example.org');await settle();
  assert.equal(board.urls[0],'https://api.example.org/api/players');
  const local=server([body([ALPHA],{history:[]})]);page('player',local.fetch);await settle();
  assert.equal(local.urls[0],'/api/players/alpha');assert.ok(local.urls.includes('/api/players/alpha/history'));
  assert.equal(page('overlay',undefined,'','http://127.0.0.1:8890').run('endpoint'),'http://127.0.0.1:8890/api/players/alpha');
  for(const bad of ['http://api.example.org','https://api.example.org/','https://api.example.org/api','javascript:alert(1)','//evil.example','https://API.example.org'])
    assert.throws(()=>page('board',undefined,'',bad),/Invalid data-api origin/);
});

test('both homepage lists show the job icon after the name, only when the job is known',()=>{
  const p=page('board'),icons=()=>p.elements.entries.children.map(row=>{
    const line=row.children.find(c=>c.className==='identity').children[0],button=line.children[1],icon=button?.children[0];  // Desktop: a button around the image.
    return [line.children[0].textContent,icon?.src ?? null,icon?.alt ?? null];
  });
  p.run(`data=${JSON.stringify({players:[player({channel:'a',character:{label:'Alpha',job:'Wizard (Ice,Lightning)'}}),player({channel:'b',character:{label:'Beta'}})]})};renderBoard()`);
  assert.deepEqual(icons().sort(),[['Alpha','/static/jobs/wizard-ice-lightning.png','Wizard (Ice,Lightning)'],['Beta',null,null]]);
  p.run(`boardMode=shownMode='characters';data=${JSON.stringify({characters:[{...ALPHA,channel:'a',online:true,job:'Bandit'},{...BETA,channel:'a',online:true,job:null}]})};renderBoard()`);
  assert.deepEqual(icons().sort(),[['Alpha','/static/jobs/bandit.png','Bandit'],['Beta',null,null]]);
});

test('a finger on a list row shows its job icon through refreshes, then lets it go after lifting',()=>{
  const p=page('board'),list={players:[player({channel:'a',character:{label:'Alpha',job:'Cleric'}}),player({channel:'b',character:{label:'Beta',job:'Page'}})]};
  const touched=()=>p.elements.entries.children.filter(r=>'touched' in r.dataset).map(r=>r.dataset.channel);
  p.run(`data=${JSON.stringify(list)};renderBoard()`);
  const rows=()=>p.elements.entries.children,on=row=>p.elements.entries.listeners.touchstart({target:{closest:()=>row}});
  const first=rows()[0].dataset.channel;on(rows()[0]);assert.deepEqual(touched(),[first]);
  p.run('renderBoard()');assert.deepEqual(touched(),[first]);  // The 1 s refresh keeps it (the stand-in DOM rebuilds rows).
  on(rows()[1]);assert.deepEqual(touched(),[rows()[1].dataset.channel]);
  p.elements.entries.listeners.touchend();assert.equal(p.timers.at(-1),1200);
  assert.equal(p.elements.entries.listenerOptions.touchstart.passive,true);  // Never delays scrolling.
});

test('job counts follow the displayed list, search, presence and fresh data, independently of job selections',()=>{
  const p=page('board'),label=pick=>(pick?p.run('jobBoxes').find(b=>b.value===pick):p.run('jobAllBox')).parentElement.lastElementChild.textContent;
  const players=[['a','Cleric',true],['b','Cleric',false],['c','Assassin',true],['d',null,true],['e','Beginner',true]].map(([channel,job,online])=>
    player({channel,character:{label:channel,job},twitch:{status:online?'live':'offline'}}));
  p.run(`data=${JSON.stringify({players})};renderBoard()`);
  assert.equal(label(''),'All jobs (5)');assert.equal(label('job:Cleric'),'Cleric (2)');
  assert.equal(label('class:Magician'),'All Magicians (2)');assert.equal(label('job:Hunter'),'Hunter (0)');
  assert.equal(label('job:Beginner'),'Beginner (1)');
  p.run("setJobs(['job:Cleric'])");
  assert.equal(p.elements.entries.children.length,2);assert.equal(label('job:Assassin'),'Assassin (1)');assert.equal(label(''),'All jobs (5)');
  p.run("presence='online';renderBoard()");assert.equal(label('job:Cleric'),'Cleric (1)');assert.equal(label(''),'All jobs (4)');
  p.run("presence='offline';renderBoard()");assert.equal(label('job:Cleric'),'Cleric (1)');assert.equal(label('job:Assassin'),'Assassin (0)');
  p.elements['character-filter'].value='c';p.run("presence='all';renderBoard()");
  assert.equal(label('job:Cleric'),'Cleric (0)');assert.equal(label('job:Assassin'),'Assassin (1)');
  p.elements['character-filter'].value='';
  const characters=[{...ALPHA,channel:'a',online:true,job:'Cleric'},{...BETA,channel:'a',online:false,job:'Assassin'},
    {...BETA,id:3,channel:'a',label:'Third',online:true,job:'Assassin'}];
  p.run(`boardMode=shownMode='characters';data=${JSON.stringify({characters})};renderBoard()`);
  assert.equal(label(''),'All jobs (3)');assert.equal(label('job:Assassin'),'Assassin (2)');assert.equal(label('class:Thief'),'All Thieves (2)');
  p.run("presence='online';renderBoard()");assert.equal(label('job:Assassin'),'Assassin (1)');
  p.elements['character-filter'].value='Third';p.run('renderBoard()');assert.equal(label(''),'All jobs (1)');assert.equal(label('job:Cleric'),'Cleric (0)');
  p.elements['character-filter'].value='';p.run("data.characters[2].job='Hunter';renderBoard()");
  assert.equal(label('job:Assassin'),'Assassin (0)');assert.equal(label('job:Hunter'),'Hunter (1)');
});

test('job filter menu: ticking several adds them, unticking or an icon removes one, a desktop row icon adds its job, All jobs clears',()=>{
  const p=page('board'),panel=p.elements['job-panel'],box=value=>p.run('jobBoxes').find(b=>b.value===value);
  const tick=(value,on=true)=>{const b=box(value);b.checked=on;panel.listeners.change({target:b});};
  const names=()=>p.elements.entries.children.map(r=>r.dataset.channel).sort(),chips=()=>p.elements['job-filter-icons'].children;
  const label=()=>p.elements['job-summary'].textContent;
  const players=[['t','Rogue'],['a','Assassin'],['b','Bandit'],['c','Cleric'],['s','Beginner'],['u',undefined]].map(([channel,job])=>player({channel,character:{label:channel,job}}));
  p.run(`data=${JSON.stringify({players})};renderBoard()`);
  assert.equal(p.run('jobBoxes').length,19);  // Beginner, then each class's "All ..." and its jobs (5+5+4+4).
  assert.deepEqual(names(),['a','b','c','s','t','u']);assert.equal(chips().length,0);assert.equal(label(),'All jobs');
  const all=p.run('jobAllBox');assert.equal(all.checked,true);  // "All jobs" starts ticked...
  tick('class:Thief');assert.deepEqual(names(),['a','b','t']);assert.equal(label(),'All Thieves');assert.equal(all.checked,false);  // ...and unticks on a pick.
  assert.equal(chips()[0].children[0].src,'/static/classes/thief.gif');assert.equal(p.elements['job-filter-control'].dataset.active,'true');
  tick('job:Cleric');assert.deepEqual(names(),['a','b','c','t']);assert.equal(label(),'Multiple jobs');
  tick('job:Beginner');assert.deepEqual(chips().map(c=>[c.title,c.children[0].src]),
    [['Remove All Thieves','/static/classes/thief.gif'],['Remove Cleric','/static/jobs/cleric.png'],['Remove Beginner','/static/classes/beginner.gif']]);
  tick('job:Cleric',false);assert.deepEqual(names(),['a','b','s','t']);  // Unticking removes it.
  chips()[0].listeners.click();assert.deepEqual(names(),['s']);assert.equal(label(),'Beginner');assert.equal(box('class:Thief').checked,false);  // So does its icon.
  panel.listeners.change({target:{value:'nonsense',checked:true}});assert.deepEqual(names(),['s']);  // Unknown values change nothing.
  // Desktop rows: the job icon is a button carrying its job; clicking it adds that job, once.
  const rowIcon=p.elements.entries.children[0].children.find(c=>c.className==='identity').children[0].children[1];
  assert.equal(rowIcon.tag,'button');assert.equal(rowIcon.dataset.job,'Beginner');
  const click=job=>{let prevented=false;p.elements.entries.listeners.click({target:{closest:()=>({dataset:{job}})},preventDefault:()=>{prevented=true;}});return prevented;};
  assert.equal(click('Bandit'),true);assert.deepEqual(names(),['b','s']);click('Bandit');assert.equal(chips().length,2);assert.equal(box('job:Bandit').checked,true);
  p.run(`boardMode=shownMode='characters';data=${JSON.stringify({characters:[{...ALPHA,channel:'a',online:true,job:'Bandit'},{...BETA,channel:'a',online:true}]})};renderBoard()`);
  assert.deepEqual(p.elements.entries.children.map(r=>String(r.dataset.character)),['2']);  // The same picks apply to Characters.
  all.checked=true;panel.listeners.change({target:all});  // Ticking "All jobs" clears the picks.
  assert.equal(chips().length,0);assert.equal(p.elements.entries.children.length,2);assert.equal(p.elements['job-filter-control'].dataset.active,'false');
  assert.equal(all.checked,true);assert.equal(box('job:Bandit').checked,false);
  all.checked=false;panel.listeners.change({target:all});assert.equal(all.checked,true);  // With nothing picked it cannot be unticked.
});

test('tracked spans read as hours and minutes from an hour up',()=>{
  const p=page('player');
  assert.equal(p.run('spanText(45)'),'45s');
  assert.equal(p.run('spanText(208)'),'3m 28s');
  assert.equal(p.run('spanText(70140)'),'19h 29m');
});

test('custom public stats select trusted totals and restore the default caption', () => {
  const p=page('overlay'),cell=new Element('strong'),caption=new Element('span'),parent=new Element();
  caption.textContent='Last 5 min';parent.querySelector=()=>caption;parent.append(cell);
  p.context.document.querySelectorAll=selector=>selector==='.general-stats strong'?[cell]:[];
  p.run("applyOverlay(overlayOptions('?card1=gain:1440'))");
  p.render(player({tracked_windows:{1440:{available:true,gain:{approximate:1234}}}}));
  assert.equal(cell.textContent,'1.23K');assert.equal(caption.textContent,'Last 24 h');
  p.render(player({tracked_windows:{1440:{available:false,gain:{approximate:1234}}}}));
  assert.equal(cell.textContent,'—');
  p.run("applyOverlay(overlayOptions(''))");
  assert.equal(caption.textContent,'Last 5 min');
});

test('General, EXP bar and rates hiding round trips and always leaves at least one slot', () => {
  const p=page('overlay');
  for(const layout of ['card','bar','rates']) {
    const options=JSON.parse(p.run(`JSON.stringify(OverlayStats.read('?${layout}hide=4,2,2&${layout}2=rate:15'))`));
    assert.deepEqual(options,{[layout+'2']:'rate:15',[layout+'hide']:'2,4'});
    assert.equal(p.run(`OverlayStats.statCount(overlayOptions('?layout=${layout}&${layout}hide=1,2,3,4'))`),1);
    assert.equal(p.run(`OverlayStats.statCount(overlayOptions('?layout=${layout}&${layout}hide=invalid'))`),4);
    for(const [hidden,width] of [['',500],['4',375],['3,4',250],['2,3,4',170]]) {
      assert.equal(p.run(`OverlayStats.statWidth(overlayOptions('?layout=${layout}&${layout}hide=${hidden}'))`),width);
    }
  }
  assert.equal(p.run(`(()=>{const q=new URLSearchParams();OverlayStats.query(q,{cardhide:'4,2',barhide:'3',rateshide:'4',card2:'rate:15'});return q.get('cardhide')+':'+q.get('barhide')+':'+q.get('rateshide')+':'+q.get('card2');})()`),'2,4:3:4:rate:15');
});

test('General, EXP bar and rates Hide/Show preserves selections and Reset restores four', () => {
  const p=page('player'),root=p.elements['overlay-stat-controls'];
  root.querySelectorAll=selector=>selector==='.stat-edit-row'?(root.children[1]?.children??[]).filter(r=>r.className==='stat-edit-row'):[];
  root.querySelector=selector=>selector==='.stat-reset'?root.children[0]?.children[0]:selector==='.stat-overlap'?root.children[1]?.children.at(-1):null;
  for(const layout of ['card','bar','rates']) {
    delete root.dataset.layout;
    p.run(`globalThis.statOptions={layout:'${layout}',${layout}2:'percent:15'};globalThis.editStats=()=>OverlayStats.editor(el('overlay-stat-controls'),statOptions,false,editStats);editStats();`);
    const rows=()=>root.querySelectorAll('.stat-edit-row'),toggle=i=>rows()[i].children[3];
    for(const i of [1,2,3])toggle(i).listeners.click();
    assert.equal(p.run(`statOptions.${layout}hide`),'2,3,4');
    assert.equal(toggle(0).disabled,true);
    toggle(0).listeners.click();assert.equal(p.run(`statOptions.${layout}hide`),'2,3,4');
    assert.equal(rows()[1].children[1].disabled,true);assert.equal(toggle(1).textContent,'Show');
    toggle(1).listeners.click();
    assert.equal(p.run(`statOptions.${layout}2`),'percent:15');
    assert.equal(rows()[1].children[1].disabled,false);assert.equal(toggle(0).disabled,false);
    root.querySelector('.stat-reset').listeners.click();
    assert.equal(p.run('OverlayStats.statCount(statOptions)'),4);assert.equal(p.run(`statOptions.${layout}2`),undefined);
  }
});

test('one stat forces the level off despite the URL and restoring stats restores the saved level choice', () => {
  const p=page('overlay');
  for(const layout of ['card','bar']) {
    p.run(`applyOverlay(overlayOptions('?layout=${layout}&${layout}hide=2,3,4&showlevel=on'))`);
    assert.equal(p.context.document.body.dataset.showlevel,'off');
    p.run(`applyOverlay(overlayOptions('?layout=${layout}&${layout}hide=3,4&showlevel=on'))`);
    assert.equal(p.context.document.body.dataset.showlevel,'on');
    p.run(`applyOverlay(overlayOptions('?layout=${layout}&${layout}hide=3,4&showlevel=off'))`);
    assert.equal(p.context.document.body.dataset.showlevel,'off');
    const builder=page('player');
    const choose=(key,value)=>[...builder.overlayButtons,builder.chartLayoutButton].find(b=>b.closest().dataset.option===key && b.dataset.value===value).listeners.click();
    choose('layout',layout);
    const rows=builder.elements['overlay-stat-controls'].children[1].children;
    for(const i of [1,2,3])rows[i].children[3].listeners.click();
    const levelButtons=builder.overlayButtons.filter(b=>b.closest().dataset.option==='showlevel');
    assert.ok(levelButtons.every(b=>b.disabled));
    assert.equal(levelButtons.find(b=>b.dataset.value==='off').attributes['aria-pressed'],'true');
    rows[1].children[3].listeners.click();
    assert.ok(levelButtons.every(b=>!b.disabled));
    assert.equal(levelButtons.find(b=>b.dataset.value==='on').attributes['aria-pressed'],'true');
  }
});

test('stat editor starts with Default selected and its time control disabled', () => {
  const p=page('player');
  p.run("OverlayStats.editor(el('stat-editor-test'), {layout:'bar'}, false, () => {})");
  const row=p.elements['stat-editor-test'].children[1].children[0];
  assert.equal(row.children[1].value,'default');
  assert.equal(row.children[2].disabled,true);
});


test('stat reset clears only the selected layout and preserves other overlay settings', () => {
  const p=page('player');
  p.run("globalThis.resetOptions={layout:'live',live1:'rate:5',live5:'gain:session',card1:'gain:10',theme:'blue'};globalThis.resetCalls=0;OverlayStats.editor(el('reset-editor'),resetOptions,true,()=>resetCalls++)");
  const reset=p.elements['reset-editor'].children[0].children[0];
  assert.equal(reset.disabled,false);reset.listeners.click();
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(resetOptions)')),{layout:'live',card1:'gain:10',theme:'blue'});
  assert.equal(p.run('resetCalls'),1);
});


test('stat rows highlight only their preview position on hover or focus and clear on reset/layout change', () => {
  const p=page('player'), areas=[new Element(),new Element(),new Element(),new Element()],cells=areas.map(area=>{const cell=new Element('strong');area.append(cell);return cell;});
  const doc={querySelectorAll:selector=>selector==='[data-stat-highlight]'?areas.filter(a=>a.dataset.statHighlight):cells,getElementById:()=>null};
  p.elements['overlay-preview'].contentDocument=doc;
  p.run("OverlayStats.editor(el('hover-editor'),{layout:'bar'},false,()=>{})");
  const row=p.elements['hover-editor'].children[1].children[1];
  assert.equal(row.children[2].disabled,true);assert.equal(row.children[2].children[0].textContent,'Auto');assert.ok(row.children[2].title.includes('layout default'));
  row.listeners.mouseenter();assert.equal(areas[1].dataset.statHighlight,'true');
  row.listeners.focusin();row.listeners.mouseleave();assert.equal(areas[1].dataset.statHighlight,'true');
  row.listeners.focusout({relatedTarget:null});assert.equal(areas[1].dataset.statHighlight,undefined);
  row.listeners.mouseenter();p.run("OverlayStats.editor(el('hover-editor'),{layout:'rates'},false,()=>{})");
  assert.ok(areas.every(a=>!a.dataset.statHighlight));
  assert.ok(!p.run("JSON.stringify(overlayOptions(''))").includes('highlight'));
});


test('General and EXP bar level visibility defaults to shown and reaches the preview independently of its color', () => {
  const p=page('overlay');
  assert.equal(p.run("overlayOptions('?showlevel=bad').showlevel"),'on');
  for(const layout of ['card','bar']) {
    p.run(`applyOverlay(overlayOptions('?layout=${layout}&showlevel=off&level=abcdef'))`);
    assert.equal(p.context.document.body.dataset.showlevel,'off');
    assert.equal(p.context.document.body.style['--level'],'#abcdef');
  }
});


test('the 60m rate and gained EXP are both selectable and show a note when paired', () => {
  const p=page('player');
  const root=p.run("globalThis.statsRoot=el('overlap-editor'); globalThis.statsOptions={layout:'card',card1:'rate:60',card2:'gain:30'}; globalThis.updateStats=()=>OverlayStats.editor(statsRoot,statsOptions,false,updateStats);updateStats();statsRoot");
  const rows=root.children[1].children, rate=rows[0].children[2], gain=rows[1].children[2], note=rows.at(-1);
  root.querySelector=selector=>selector==='.stat-overlap'?note:null;
  assert.equal(note.textContent,'');
  gain.value='60';gain.listeners.change();
  assert.equal(p.run('statsOptions.card1'),'rate:60');
  assert.equal(p.run('statsOptions.card2'),'gain:60');
  assert.match(note.textContent,/can show the same number/);
  rate.value='30';rate.listeners.change();
  assert.equal(note.textContent,'');
});

test('compact durations show a lookback hint for hourly stats', () => {
  const p=page('player');
  const root=p.run("globalThis.statsRoot=el('rate-window-editor'); OverlayStats.editor(statsRoot,{layout:'live',live1:'rate:60',live2:'percent:10',live3:'mesoRate:5',live4:'gain:30',live5:'mesos:15'},true,()=>{});statsRoot");
  const durations=['5m','10m','15m','30m','60m'];
  const [rate, percent, mesoRate, gain, mesos]=root.children[1].children.slice(0,5).map(row=>row.children[2]);
  for (const window of [rate,percent,mesoRate]) {
    assert.match(window.title,/Lookback window/);
    assert.deepEqual(window.children.map(option=>option.textContent),durations);
  }
  assert.equal(gain.title,'');
  assert.equal(mesos.title,'');
  assert.deepEqual(gain.children.map(option=>option.textContent),[...durations,'24h','Session']);
  assert.deepEqual(mesos.children.map(option=>option.textContent),[...durations,'24h']);
});

test('selecting ETA starts at five minutes while saved and explicitly chosen windows stay intact', () => {
  for (const local of [false,true]) {
    const p=page('player');
    p.run(`globalThis.etaOptions={layout:'bar',bar1:'rate:60'};OverlayStats.editor(el('eta-editor'),etaOptions,${local},()=>{})`);
    const row=p.elements['eta-editor'].children[1].children[0],metric=row.children[1],window=row.children[2];
    metric.value='eta';metric.listeners.change();
    assert.equal(window.value,'5');assert.equal(p.run('etaOptions.bar1'),'eta:5');
    assert.equal(row.dataset.metric,'eta');assert.equal(window.children[0].textContent,'5m pace');
    assert.equal(window.children.at(-1).textContent,'60m pace');assert.equal(row.children.length,4);
    window.value='30';window.listeners.change();
    assert.equal(p.run('etaOptions.bar1'),'eta:30');
    assert.equal(p.run("OverlayStats.label('eta','30')"),'NEXT LEVEL');
    p.run(`OverlayStats.editor(el('saved-eta-editor'),etaOptions,${local},()=>{})`);
    assert.equal(p.elements['saved-eta-editor'].children[1].children[0].children[2].value,'30');
    metric.value='rate';metric.listeners.change();assert.equal(row.dataset.metric,'rate');assert.equal(window.children[0].textContent,'5m');
  }
});

test('public and local overlays share palette and URL validation while keeping their own defaults', async () => {
  const local = await import('../src/exp_tracker/web/local/view.js');
  const p = page();
  for (const search of ['', '?theme=blue&background=ABCDEF&interval=1800&range=60', '?theme=unknown&text=not-a-color&interval=60&range=1440']) {
    const publicOptions = JSON.parse(p.run(`JSON.stringify(overlayOptions(${JSON.stringify(search)}))`));
    const localOptions = local.overlayOptions(search);
    for (const key of ['theme', 'interval', 'range', ...local.OVERLAY_COLORS]) assert.equal(publicOptions[key], localOptions[key]);
    assert.equal(publicOptions.name, 'both');
    assert.equal(localOptions.name, 'none');
  }
  assert.deepEqual(JSON.parse(p.run('JSON.stringify(THEME_COLORS)')), local.THEME_COLORS);
  assert.equal(local.randomOverlayColors, globalThis.OverlayStyle.randomOverlayColors);
});

test('a pace across a level-up still shows % / hour, from the EXP rate and this level requirement',()=>{
  const p=page('player'),base=player();
  base.estimates={...base.estimates,percentage_per_hour:null,exp_per_hour:{...base.estimates.exp_per_hour,requirement:{to_next:8000}}};
  base.responsive_pace={active:true,tentative:false,age_seconds:1,estimates:base.estimates};
  p.render(base);
  assert.equal(p.elements['pp-rate'].textContent,'25.00');
  assert.equal(p.elements['pp-stat'].hidden,false);
  assert.equal(p.elements['early-value'].textContent,'');
});

test('long lists show live rows first under section labels, then grow a page at a time; changing the list starts over',()=>{
  const p=page('board'),at=(channel,level,offline)=>player({channel,...(offline?{twitch:{status:'offline'}}:{}),reading:{...player().reading,level:{value:level,status:'agreement'}}});
  p.context.fixtures=[...Array.from({length:120},(_,i)=>at(`off${i}`,90-i%80,true)),at('live1',10),at('live2',3)];
  p.run('data={players:fixtures};renderBoard()');
  const rows=()=>p.elements.entries.children,more=()=>[p.elements['more-row'].hidden,p.elements['more-count'].textContent];
  assert.deepEqual(rows().slice(0,2).map(r=>[r.dataset.channel,r.dataset.divider]),[['live1','Online · 2'],['live2',undefined]]);
  assert.equal(rows()[2].dataset.divider,'Offline · 120');assert.equal(rows()[2].dataset.rank,1);  // Global rank.
  assert.equal(rows().length,50);assert.deepEqual(more(),[false,'50 of 122']);
  assert.equal(p.elements['board-count'].textContent,'122 players');
  p.elements.more.listeners.click();assert.equal(rows().length,100);assert.deepEqual(more(),[false,'100 of 122']);
  p.run('renderBoard()');assert.equal(rows().length,100);  // The refresh keeps the page size.
  p.elements.more.listeners.click();assert.equal(rows().length,122);assert.equal(more()[0],true);
  p.elements['character-filter'].value='off1';p.run('renderBoard()');assert.equal(rows().length,31);  // off1, off10-19, off100-119.
  p.elements['character-filter'].value='';p.run('renderBoard()');assert.equal(rows().length,50);
  p.run("presence='online';renderBoard()");assert.deepEqual(rows().map(r=>r.dataset.divider),['Online · 2',undefined]);
  p.run("presence='offline';renderBoard()");assert.equal(rows()[0].dataset.divider,'Offline · 120');
});

test('Online sort switches off to one ranking under an unlabeled rule; a presence filter still labels its group, and the choice is saved',()=>{
  const p=page('board');p.context.fixtures=[player({channel:'a',twitch:{status:'offline'}}),player({channel:'b'})];
  p.run('data={players:fixtures};renderBoard()');
  const shown=()=>p.elements.entries.children.map(r=>[r.dataset.channel,r.dataset.divider ?? null]);
  assert.deepEqual(shown(),[['b','Online · 1'],['a','Offline · 1']]);assert.equal(p.elements['online-first'].attributes['aria-pressed'],'true');
  p.elements['online-first'].listeners.click();
  assert.deepEqual(shown(),[['a',''],['b',null]]);assert.equal(p.elements['online-first'].attributes['aria-pressed'],'false');
  p.run("presence='offline';renderBoard()");assert.deepEqual(shown(),[['a','Offline · 1']]);
  p.events.pagehide();assert.equal(JSON.parse(p.context.history.state.board.onlineFirst),false);
  p.run(`boardMode=shownMode='characters';characterSort='name';data={characters:[]};renderBoard()`);assert.equal(p.elements['online-first'].hidden,true);
});

test('streamer search finds a channel by its other characters and names the one it found in the channel line',()=>{
  const p=page('board');
  p.context.fixtures=[player({channel:'a',alts:[{id:7,label:'SideKick',level:31}]}),player({channel:'b'})];
  p.run('data={players:fixtures};renderBoard()');
  const line=()=>p.elements.entries.children[0].children[2].children;  // Name line, then the channel or the alt found.
  assert.equal(line().length,2);assert.equal(line()[1].className,'channel');  // No alt note by default.
  p.elements['character-filter'].value='kick';p.run('renderBoard()');
  assert.deepEqual(p.elements.entries.children.map(r=>r.dataset.channel),['a']);
  assert.equal(line().length,2);assert.equal(line()[1].textContent,'also SideKick · Lv. 31');assert.equal(line()[1].title,'ttv/a also plays SideKick (Lv. 31)');
  p.elements['character-filter'].value='a';p.run('renderBoard()');assert.equal(line()[1].className,'channel');  // Its own channel matched.
});

test('reviewed search aliases match only their streamer and show the canonical alt name',()=>{
  const p=page('board');
  p.context.fixtures=[player({channel:'a',character:{id:2,label:'CharAl',search_aliases:['CharAI']}}),
    player({channel:'b',character:{id:3,label:'CharAl'}})];
  p.elements['character-filter'].value='charai';p.run('data={players:fixtures};renderBoard()');
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.channel),['a']);
  p.context.fixtures=[player({channel:'a',alts:[{id:7,label:'CharAI',level:14,search_aliases:['CharAl']}]}),player({channel:'b'})];
  p.elements['character-filter'].value='charal';p.run('data={players:fixtures};renderBoard()');
  assert.deepEqual(p.elements.entries.children.map(row=>row.dataset.channel),['a']);
  assert.equal(p.elements.entries.children[0].children[2].children[1].textContent,'also CharAI · Lv. 14');
});

test('Esc leaves the search box and keeps the search',()=>{
  const p=page('board'),box=p.elements['character-filter'];let blurred=0,prevented=0;box.blur=()=>blurred++;box.value='fox';
  box.listeners.keydown({key:'Escape',preventDefault:()=>prevented++});box.listeners.keydown({key:'x',preventDefault:()=>prevented++});
  assert.deepEqual([blurred,prevented,box.value],[1,1,'fox']);
});

test('/ focuses the list search unless typing somewhere, as on Google and YouTube',()=>{
  const p=page('board');let focused=0,prevented=0;p.elements['character-filter'].focus=()=>focused++;
  const press=(key,target={},extra={})=>p.events.keydown({key,target,preventDefault:()=>prevented++,...extra});
  press('/');assert.deepEqual([focused,prevented],[1,1]);
  press('/',{closest:()=>({})});press('/',{isContentEditable:true});press('/',{},{ctrlKey:true});press('a');
  assert.deepEqual([focused,prevented],[1,1]);
});

test('Pace counts EXP read across a missed capture evenly over it, lets unjoined time dip gradually, and never breaks the line',()=>{
  const p=page('player');
  const t0=Date.parse('2026-01-01T00:00:00Z'),span=(from,to,amount,connect=true)=>({connect_previous:connect,
    gain:{start:new Date(t0+from*1000).toISOString(),end:new Date(t0+to*1000).toISOString(),value:{approximate:amount}}});
  const every=(from,to,connect=true)=>Array.from({length:(to-from)/20},(_,i)=>span(from+i*20,from+i*20+20,5000,connect || i>0));
  // 900K/h for 30 min; a 5 min missed capture whose 75,000 EXP the next reading shows; 15 more min; then readings that
  // don't join the previous ones (a reset) after another 5 min.
  p.context.fixture=[...every(0,1800),span(1800,2100,75000),...every(2100,3000),...every(3300,3900,false)];
  const series=p.run(`paceSeries(fixture,${t0+3900000})`);
  const at=minutes=>Math.round(series.points.find(q=>q.time===t0+minutes*60000).value);
  assert.equal(series.points[0].time,t0);assert.equal(at(5),450000);  // Starts at the first reading and grows in, as the cards do.
  assert.ok(series.points.every(q=>Number.isFinite(q.value)));  // No gaps, ever.
  assert.equal(at(10),900000);assert.equal(at(33),900000);assert.equal(at(40),900000);  // Through the missed capture.
  assert.equal(at(55),450000);  // 5 of the last 10 min unjoined: a gradual dip, not a break.
  assert.equal(at(65),870000);  // The first reading after the reset joins nothing: its 20 s count as none.
});

test('the EXP chart overlay can draw Pace over the last 1 or 2 hours, with its axis and the current pace',()=>{
  const p=page('overlay',undefined,'?layout=chart&plot=pace&pacerange=120');
  assert.equal(p.context.document.body.dataset.plot,'pace');assert.equal(p.elements['hour-caption'].textContent,'EXP / hour · last 2 hours');
  const t0=Date.parse('2026-01-01T00:00:00Z'),history=Array.from({length:180},(_,i)=>({connect_previous:true,
    gain:{start:new Date(t0+i*20000).toISOString(),end:new Date(t0+i*20000+20000).toISOString(),value:{approximate:5000}}}));
  p.context.fixture={history,player:player({latest_attempt_at:new Date(t0+3600000).toISOString()})};
  p.run('data=fixture;drawOverlayPace(el("overlay-chart"),7200)');
  const kids=p.elements['overlay-chart'].children,line=kids.find(n=>n.attributes?.class==='pace-line');
  assert.equal(line.attributes.d.split('C').length,61);  // Minutes 0-60: the 2 hours start before the first reading.
  assert.ok(kids.some(n=>n.attributes?.class==='pace-area') && kids.some(n=>n.attributes?.class==='pace-now'));
  assert.ok(kids.some(n=>n.attributes?.class==='pace-pulse'));  // A new reading pulses.
  assert.equal(p.elements['hour-total'].textContent,'900K / h');
  p.run('drawOverlayPace(el("overlay-chart"),7200)');
  assert.equal(p.elements['overlay-chart'].children,kids);  // Nothing new: the every-second render keeps the drawing.
  p.run('performance.now=()=>1e9;data={...data,player:{...data.player,latest_attempt_at:new Date(Date.parse(data.player.latest_attempt_at)+60000).toISOString()}};drawOverlayPace(el("overlay-chart"),7200)');
  assert.notEqual(p.elements['overlay-chart'].children,kids);  // The next minute's point redraws...
  assert.ok(!p.elements['overlay-chart'].children.some(n=>n.attributes?.class==='pace-pulse'));  // ...without a new reading, so no second pulse.
  assert.ok(kids.some(n=>n.tag==='text' && n.attributes.class==='axis'));
});

test('Pace reads the intervals the cards use, so a level-up the readings do not join still counts',()=>{
  const t0=Date.parse('2026-01-01T00:00:00Z'),iso=s=>new Date(t0+s*1000).toISOString();
  const gain=(a,b)=>({start:iso(a),end:iso(b),value:{approximate:(b-a)*250}});  // 900K/h
  // The readings miss the level-up from 280 to 320 s; the cards' intervals bridge it.
  const history=Array.from({length:30},(_,i)=>i*20).filter(s=>s!==280 && s!==300).map(s=>({connect_previous:s!==320,timestamp:iso(s+20),gain:gain(s,s+20)}));
  const chart_intervals=[...Array.from({length:14},(_,i)=>gain(i*20,i*20+20)),gain(280,320),...Array.from({length:14},(_,i)=>gain(320+i*20,340+i*20))];
  const p=page('player');
  p.context.fixture={history,player:{latest_attempt_at:iso(600),character:{id:7}}},p.context.rolling={character_id:7,as_of:iso(600),chart_intervals};
  p.run('data=fixture');
  assert.ok(Math.round(p.run('paceSeries(paceSource(null).rows,paceSource(null).anchor).points.at(-1).value'))<900000);
  assert.equal(Math.round(p.run('paceSeries(paceSource(rolling).rows,paceSource(rolling).anchor).points.at(-1).value')),900000);
});

test('Pace never draws a point whose average reaches past the data it was sent, unless the stream began inside it',()=>{
  const p=page('player'),t0=Date.parse('2026-01-01T00:00:00Z');
  const rows=from=>Array.from({length:(10800-from)/20},(_,i)=>({connect_previous:true,gain:{start:new Date(t0+(from+i*20)*1000).toISOString(),
    end:new Date(t0+(from+i*20+20)*1000).toISOString(),value:{approximate:5000}}}));  // 900K/h up to 3 h
  const series=(from,horizon)=>{p.context.fixture=rows(from);return p.run(`paceSeries(fixture,${t0+10800000},3600,7200,${t0+horizon*1000})`);};
  // 3 h sent, 2 h shown, 60 min average: every point has its hour, so the line is flat at the true pace.
  const full=series(0,0);assert.equal(full.points[0].time,t0+3600000);assert.ok(full.points.every(q=>Math.round(q.value)===900000));
  // Only the last 90 min sent (an older server): points before 30 min ago would miss EXP and sag, so they're left out.
  const short=series(5400,5400);assert.equal(short.points[0].time,t0+9000000);assert.ok(short.points.every(q=>Math.round(q.value)===900000));
  assert.equal(short.start,t0+9000000);  // The axis spans what is drawn, so the profile's "last 30m" is true.
  // A stream that began 90 min ago, inside the 3 h sent: the time before it is real zero, so the line grows in.
  const fresh=series(5400,0);assert.equal(fresh.points[0].time,t0+5400000);assert.equal(Math.round(fresh.points[0].value),0);
  assert.equal(Math.round(fresh.points.at(-1).value),900000);
});

test("Pace adds the older readings to the cards' last hour, draws no sagging start, and 2 h needs a 5-15 min average",()=>{
  const t0=Date.parse('2026-01-01T00:00:00Z'),iso=s=>new Date(t0+s*1000).toISOString();
  const gain=a=>({start:iso(a),end:iso(a+20),value:{approximate:5000}});  // 900K/h
  // The profile's 125 min of readings; the cards' intervals cover its last hour.
  const history=Array.from({length:375},(_,i)=>({connect_previous:i>0,timestamp:iso(i*20+20),gain:i?gain(i*20):null}));
  const p=page('player');
  p.context.fixture={history,player:{latest_attempt_at:iso(7500)}};
  p.context.rolling={as_of:iso(7500),chart_intervals:Array.from({length:180},(_,i)=>gain(3900+i*20))};
  p.run('data=fixture');
  const source=p.run('paceSource(rolling)');
  assert.equal(source.rows.length,194+180);  // Readings up to the first interval, then the intervals.
  // 2 h with a 10 min average: the readings begin 125 min back, so the first 11 min, whose averages would reach
  // before them, are left out rather than drawn low.
  const series=p.run('paceSeries(paceSource(rolling).rows,paceSource(rolling).anchor,600,7200,paceSource(rolling).horizon)');
  assert.equal(series.points[0].time,t0+660000);assert.equal(series.start,t0+660000);
  assert.ok(series.points.every(q=>Math.round(q.value)===900000));
  // A 30 or 60 min average needs 150-180 min for 2 h: 2 h is disabled and a chosen 2 h becomes 1 h.
  p.render(player());
  p.paceWindowButtons[3].listeners.click();
  assert.equal(p.run('paceRange'),60);assert.ok(p.paceRangeButtons[5].disabled && !p.paceRangeButtons[4].disabled);
  p.paceWindowButtons[2].listeners.click();assert.ok(!p.paceRangeButtons[5].disabled);
  p.paceRangeButtons[5].listeners.click();assert.equal(p.run('paceRange'),120);
  const o=page('overlay',undefined,'?layout=chart&plot=pace&pacerange=120&pacewindow=60');
  assert.equal(o.context.document.body.dataset.pacerange,'60');assert.equal(o.elements['hour-caption'].textContent,'EXP / hour · last hour');
});

test('a small view of the other chart sits at the end of the pill row, swaps the charts and folds into a chip',()=>{
  const t0=Date.parse('2026-01-01T00:00:00Z'),iso=s=>new Date(t0+s*1000).toISOString();
  const history=Array.from({length:180},(_,i)=>({connect_previous:i>0,timestamp:iso(i*20+20),gain:i?{start:iso(i*20),end:iso(i*20+20),value:{approximate:5000}}:null}));
  const p=page('player');
  p.context.fixture={history,player:player({latest_attempt_at:iso(3600)})};
  p.run('data=fixture;chartMode="exp";drawHistory()');
  const parts=()=>p.run('pipParts'),controls=p.elements['history-controls'];
  assert.equal(parts().box.parentElement,controls);assert.equal(parts().box.className,'pip');
  assert.equal(parts().label.textContent,'Pace · last 1h');assert.equal(parts().value.textContent,'900K / h');  // An hour of readings.
  parts().swap.listeners.click();  // Bars beside Pace, and back.
  assert.equal(p.run('chartMode'),'pace');assert.equal(parts().label.textContent,'EXP · last hour');assert.equal(parts().box.className,'pip pip-bars');
  parts().swap.listeners.click();assert.equal(p.run('chartMode'),'exp');
  parts().fold.listeners.click();  // A chip in the same row, with a short label.
  assert.equal(parts().box.className,'pip pip-chip');assert.equal(parts().label.textContent,'Pace');assert.equal(parts().fold.attributes['aria-expanded'],'false');
  assert.equal(controls.children.filter(c=>c===parts().box).length,1);  // Redraws never add it twice.
  p.run('data={...data,history:[]};delete pipParts.svg.dataset.key;drawHistory()');
  assert.ok(parts().box.hidden);  // No Pace to show (an offline streamer): no small view.
});

test('Pace average and range reach the profile chart and the overlay URL; Bars then Pace redraws Pace',()=>{
  const t0=Date.parse('2026-01-01T00:00:00Z'),history=Array.from({length:180},(_,i)=>({connect_previous:true,timestamp:new Date(t0+i*20000+20000).toISOString(),
    gain:{start:new Date(t0+i*20000).toISOString(),end:new Date(t0+i*20000+20000).toISOString(),value:{approximate:5000}}}));
  // Short ranges get a point per reading (20 s); a 5 min average is still 900K/h at a steady pace.
  const p=page('player');p.context.fixture=history;
  const short=p.run(`paceSeries(fixture,${t0+3600000},300,300)`);
  assert.equal(short.points[1].time-short.points[0].time,20000);assert.equal(short.points.length,16);
  assert.equal(Math.round(short.points.at(-1).value),900000);
  p.render(player());
  p.run('paceWindow=5;paceRange=30;syncBuilder(true)');
  assert.doesNotMatch(p.elements['overlay-url'].value,/pace/);  // General doesn't read the Pace options.
  p.chartLayoutButton.listeners.click();
  assert.match(p.elements['overlay-url'].value,/layout=chart&plot=pace&pacerange=30&pacewindow=5/);
  const o=page('overlay',undefined,'?layout=chart&plot=pace');
  o.context.fixture={history,player:player({latest_attempt_at:new Date(t0+3600000).toISOString()})};
  o.run('data=fixture;drawOverlayPace(el("overlay-chart"))');
  o.run('drawHourChart(el("overlay-chart"),300,3600)');
  assert.ok(!o.elements['overlay-chart'].children.some(n=>n.attributes?.class==='pace-line'));
  o.run('drawOverlayPace(el("overlay-chart"))');  // The same data as before the bars: it must still redraw.
  assert.ok(o.elements['overlay-chart'].children.some(n=>n.attributes?.class==='pace-line'));
});

test('a restarted character shows a restart chip with its count and a tap/hover tooltip, and History marks each restart',()=>{
  const p=page('player'),events=[{from_level:61,to_level:1,received_at:'2026-01-02T04:00:00Z'},{from_level:9,to_level:1,received_at:'2026-01-03T05:00:00Z'}];
  p.render(player({character:{label:'CharA',resets:{count:2,events}}}));
  const mark=p.elements['player-resets'];
  assert.equal(mark.hidden,false);assert.equal(mark.children.at(-1).textContent,'2');assert.equal(mark.attributes.title,undefined);
  assert.match(mark.dataset.tipText,/^Restarted 2 times\nLast: .*Jan 3.*, from Lv\. 9$/);assert.equal(mark.attributes.tabindex,'0');
  const wired=Object.keys(mark.listeners).length;
  p.render(player({character:{label:'CharA',resets:{count:2,events}}}));assert.equal(Object.keys(mark.listeners).length,wired);
  p.render(player({character:{label:'CharA'}}));assert.equal(p.elements['player-resets'].hidden,true);
  p.render(player({character:{label:'CharA',resets:{count:2,events}}}));
  p.context.dailyFixture={...dailyFixture(),points:[
    {utc_date:'2026-01-01',observed_at:'2026-01-01T23:00:00Z',level:61,current_exp:'100',percentage_bp:1000,job:'Cleric'},
    {utc_date:'2026-01-02',observed_at:'2026-01-02T22:00:00Z',level:9,current_exp:'10',percentage_bp:500,job:'Beginner'},
    {utc_date:'2026-01-03',observed_at:'2026-01-03T22:00:00Z',level:4,current_exp:'10',percentage_bp:500,job:'Beginner'},
    {utc_date:'2026-01-04',observed_at:'2026-01-04T22:00:00Z',level:12,current_exp:'10',percentage_bp:500,job:'Rogue'}]};
  p.run("el('history-chart');dailyData=dailyFixture;chartMode='daily';dailyDrawKey='';drawHistory()");
  const shapes=p.elements['history-chart'].children;
  assert.equal(shapes.filter(n=>n.attributes.class==='trend').length,1);  // 4 to 12 only: never across a restart.
  assert.equal(shapes.filter(n=>n.attributes.class==='reset-mark').length,2);
  const marks=shapes.filter(n=>n.attributes.class==='reset-hit').map(n=>n.dataset.tipText);
  assert.match(marks[0],/^1st restart\n.*Jan 1.*11:00:00 PM.*\nFrom Lv\. 61$/s);assert.match(marks[1],/^2nd restart\n.*\nFrom Lv\. 9$/s);
  const tips=shapes.filter(n=>n.attributes.class==='point-hit').map(n=>n.dataset.tipText);
  assert.match(tips[0],/Cleric · Lv\. 61/);assert.match(tips[1],/Beginner · Lv\. 9 .*Restarted$/s);assert.doesNotMatch(tips[3],/Restarted/);
  assert.equal(p.run('[1,2,3,4,11,12,13,21,22,101,111].map(ordinal).join()'),'1st,2nd,3rd,4th,11th,12th,13th,21st,22nd,101st,111th');
});

test("a new stream's small Pace view spans its few minutes, growing to 2h",()=>{
  const t0=Date.parse('2026-01-01T00:00:00Z'),iso=s=>new Date(t0+s*1000).toISOString();
  const label=minutes=>{
    const history=Array.from({length:minutes*3},(_,i)=>({connect_previous:i>0,timestamp:iso(i*20+20),gain:i?{start:iso(i*20),end:iso(i*20+20),value:{approximate:5000}}:null}));
    const p=page('player');p.context.fixture={history,player:player({latest_attempt_at:iso(minutes*60)})};
    p.run('data=fixture;chartMode="exp";drawHistory()');return p.run('pipParts').label.textContent;
  };
  // What the profile's Pace chart draws: from the first whole minute (so 4 min of readings span 3).
  assert.equal(label(4),'Pace · last 3 min');assert.equal(label(8),'Pace · last 10 min');assert.equal(label(32),'Pace · last 35 min');
  assert.equal(label(62),'Pace · last 1h 5m');assert.equal(label(140),'Pace · last 2h');
  // The overlay's Pace graph spans the same, not a fixed 2h.
  const history=Array.from({length:96},(_,i)=>({connect_previous:i>0,timestamp:iso(i*20+20),gain:i?{start:iso(i*20),end:iso(i*20+20),value:{approximate:5000}}:null}));
  const o=page('overlay');o.context.fixture={history,player:player({latest_attempt_at:iso(32*60)})};
  o.run('data=fixture;drawOverlayPace(el("overlay-chart"),7200)');
  assert.equal(o.elements['overlay-chart'].children.filter(n=>/pace-time/.test(n.attributes.class)).map(n=>n.textContent).join(),'35 min ago,now');
});

test('an offline Pace chart says so and links to History; an empty bar view hides',()=>{
  const p=page('player');
  p.context.fixture={history:[],player:player({latest_attempt_at:new Date(Date.now()-3*86400000).toISOString()})};
  p.run('data=fixture;chartMode="pace";drawHistory()');
  const texts=p.elements['history-chart'].children.map(n=>[n.attributes.class,n.textContent]);
  assert.deepEqual(texts.map(t=>t[1]),['No EXP in the last 2 hours','Last seen 3d ago','See past days in History']);
  assert.equal(p.run('pipParts').box.hidden,true);
});
