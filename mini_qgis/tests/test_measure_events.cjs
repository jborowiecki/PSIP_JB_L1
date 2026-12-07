// Exercise the actual map.js tool handlers and DOM capture routing without a GUI.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const elements = new Map(), commands = [], messages = [], panes = {};
const handlers = {}, domHandlers = {};
function element(id) {
  if (!elements.has(id)) elements.set(id,{textContent:'',style:{},classList:{toggle(){}},
    addEventListener(name,fn,capture){domHandlers[name]={fn,capture};},appendChild(){}});
  return elements.get(id);
}
function makeLayer() { return {on(){return this;},addTo(){return this;},setStyle(){},bindPopup(){return this;},
    bindTooltip(){return this;},closePopup(){},closeTooltip(){},getBounds(){return [[52,20],[53,21]];},
    eachLayer(fn){for(const path of this.paths||[])fn(path);}}; }
const container=element('map');
const map={attributionControl:{setPrefix(){}},dragging:{moved:()=>false},boxZoom:{moved:()=>false},
  doubleClickZoom:{disable(){},enable(){}},
  setView(){return this;},getContainer:()=>container,on(name,fn){handlers[name]=fn;return this;},
  createPane(name){return panes[name]={style:{}};},getPane:name=>panes[name],
  removeLayer(){},hasLayer(){return true;},closePopup(){},fitBounds(){},invalidateSize(){},
  getSize:()=>({x:800,y:600}),getCenter:()=>({lat:52.25,lng:20.25}),getZoom:()=>10,
  getBounds:()=>({getWest:()=>20,getSouth:()=>52,getEast:()=>21,getNorth:()=>53}),
  containerPointToLatLng:p=>({lat:p[1]/100,lng:p[0]/100}),
  mouseEventToLatLng:e=>({lat:e.clientY/100,lng:e.clientX/100}),
  distance:(a,b)=>Math.hypot(a.lat-b.lat,a.lng-b.lng)*100000};
const bridge={command:{connect:fn=>commands.push(fn)},ready(){},viewport(){},cursor(){},snapshot(){},
  event:value=>messages.push(JSON.parse(value))};
const L={map:()=>map,control:{zoom:()=>({addTo(){}}),scale:()=>({addTo(){}})},
  tileLayer:()=>makeLayer(),circleMarker:()=>makeLayer(),polyline:()=>makeLayer(),
  geoJSON(data,options){const group=makeLayer();group.paths=[];group.renderedStyles=data.features.map(options.style);
    for(const feature of data.features){const path=makeLayer();group.paths.push(path);options.onEachFeature(feature,path);}
    return group;
  },popup(options){assert.equal(options.autoPan,false);const popup=makeLayer();
    popup.setLatLng=()=>popup;popup.setContent=()=>popup;popup.openOn=()=>popup;return popup;},CRS:{EPSG3857:{project:()=>({x:0,y:0})}}};
const context={window:{addEventListener(){}},document:{getElementById:element,createElement:()=>element('created'),addEventListener(){}},
  L,console,setInterval(){},ResizeObserver:class{observe(){}},qt:{webChannelTransport:{}},
  QWebChannel:class{constructor(_,callback){callback({objects:{bridge}});}}};
vm.createContext(context);vm.runInContext(fs.readFileSync('mini_qgis/map/map.js','utf8'),context);
const send=(operation,args={})=>commands[0](JSON.stringify({operation,arguments:args}));
send('initialize',{offline:true,project:{threshold:.0001,bounds:[[52,20],[53,21]],layers:[],has_boundary:false}});
send('add_layer',{id:'ipt_results',kind:'ipt',title:'Wyniki IPT',visible:true,
  geojson:{type:'FeatureCollection',features:[-1,0,1,null].map(ipt=>({type:'Feature',geometry:{type:'Point',coordinates:[20.25,52.25]},properties:{ipt}}))}});
const fills=context.window.miniMap.registry.get('ipt_results').leaflet.renderedStyles.map(style=>style.fillColor);
assert.equal(fills[0],'rgb(255,0,0)');assert.equal(fills[1],'rgb(255,255,255)');
assert.equal(fills[2],'rgb(0,255,0)');assert.equal(fills[3],'#999999');
assert.equal(domHandlers.click.capture,true,'Tool clicks must capture before Leaflet vector listeners');
function click(kind,x,y,control=false){
  let stopped=false,prevented=false;
  const event={button:0,clientX:x,clientY:y,target:{kind,closest:()=>control?{}:null},
    preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}};
  domHandlers.click.fn(event);
  // If not stopped, a normal Leaflet path/map event would run afterwards.
  if(!stopped && !control)handlers.click({latlng:map.mouseEventToLatLng(event)});
  return {stopped,prevented};
}
send('mode',{mode:'measure'});
for(const [kind,x] of [['polygon',2020],['line',2021],['marker',2022],['background',2023]]){
  const before=messages.length;assert.equal(click(kind,x,5225).stopped,true);
  assert.equal(messages.length,before+1,`Exactly one measurement event on ${kind}`);
  assert.equal(messages.at(-1).type,'measurement');
}
assert.ok(messages.at(-1).meters>0);
const before=messages.length;assert.equal(click('control',0,0,true).stopped,false);assert.equal(messages.length,before);
map.dragging.moved=()=>true;click('polygon',2030,5225); // Leaflet suppresses its own post-drag click.
map.dragging.moved=()=>false;
send('mode',{mode:'point'});const count=messages.length;click('marker',2020,5225);
assert.equal(messages.length,count+1);assert.equal(messages.at(-1).type,'point');
send('mode',{mode:''});assert.equal(click('polygon',2020,5225).stopped,false,'Normal identification must remain enabled');
send('mode',{mode:'measure'});
let stopped=false;domHandlers.dblclick.fn({preventDefault(){},stopImmediatePropagation(){stopped=true;}});
assert.ok(stopped);assert.equal(click('polygon',2020,5225).stopped,false,'Double click ends measurement');
console.log('OK: capture on polygons, lines, markers and background; no duplicate vertices; controls; point tool; normal clicks; finish.');
