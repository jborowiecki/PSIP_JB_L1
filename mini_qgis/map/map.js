// Uruchamiam moduł w trybie ścisłym i we własnym zakresie zmiennych.
'use strict';
(() => {
  window.addEventListener('error',event=>{if(event.error)console.error(event.error.stack);});
  let bridge, project, tileLayer, tileLoading = false, loadingSince = 0;
  let initialized = false, moving = false, viewRevision = 0, offline = false;
  let successfulTiles = 0, failedTiles = 0, lastCursor = 0;
  const registry = new Map();
  // Tworzę mapę Leaflet ze środkiem w okolicach Sochaczewa, przyciskami zoomu i metryczną podziałką.
  const map = L.map('map', {preferCanvas: true, maxZoom:22, minZoom:2, zoomControl: false, zoomAnimation: false, zoomSnap:.25, zoomDelta:.5,
    fadeAnimation: false, markerZoomAnimation: false, attributionControl: true}).setView([52.25,20.3],10);
  L.control.zoom({zoomInTitle:'Przybliż',zoomOutTitle:'Oddal',zoomInText:'+',zoomOutText:'−'}).addTo(map);
  L.control.scale({imperial:false, metric:true, position:'bottomleft', maxWidth:140}).addTo(map);
  map.attributionControl.setPrefix('Leaflet');
  const notice = document.getElementById('notice');
  // Funkcja message pokazuje zwykły tekst komunikatu.
  function message(text) { notice.textContent=text; notice.classList.toggle('hidden',!text); }
  function color(value) {
    const v=Math.max(-1,Math.min(1,value)), k=project.threshold;
    const t=Math.sign(v)*Math.log1p(Math.abs(v)/k)/Math.log1p(1/k);
    return t<=0 ? `rgb(255,${Math.round(255*(1+t))},${Math.round(255*(1+t))})`
                : `rgb(${Math.round(255*(1-t))},255,${Math.round(255*(1-t))})`;
  }
  // Wybieram warstwy faktycznie widoczne na mapie.
  function visibleLayers() { return [...registry.values()].filter(r=>map.hasLayer(r.leaflet)); }
  function state() {
    const size=map.getSize(), center=map.getCenter(), bounds=map.getBounds();
    const a=map.containerPointToLatLng([size.x/2-50,size.y/2]);
    const b=map.containerPointToLatLng([size.x/2+50,size.y/2]);
    const resolution=map.distance(a,b)/100;
    const tilesVisible=!!tileLayer&&map.hasLayer(tileLayer);
    const incomplete=tilesVisible&&(offline||failedTiles>0||successfulTiles===0||tileLoading);
    return {ready:initialized, moving, revision:viewRevision, zoom:map.getZoom(), width:size.x, height:size.y,
      center:[center.lng,center.lat],bounds:[bounds.getWest(),bounds.getSouth(),bounds.getEast(),bounds.getNorth()],
      meters_per_css_pixel:resolution, approximate_scale:resolution*96/0.0254,
      tile_loading:tilesVisible&&tileLoading, offline, basemap_visible:tilesVisible,
      basemap_incomplete:incomplete, successful_tiles:successfulTiles,
      visible_layers:visibleLayers().map(r=>({id:r.definition.id,title:r.definition.title,kind:r.definition.kind,style:r.definition.style||null})),
      source:project?project.source_label:'',threshold:project?project.threshold:.0001, map_crs:'EPSG:3857'};
  }
  // Publikuję stan jako JSON przez most do Pythona.
  function publish() { if(bridge&&initialized) bridge.viewport(JSON.stringify(state())); }
  function networkMessage() {
    if(offline) message('Podkład internetowy wyłączony · dane lokalne pozostają dostępne');
    else if(failedTiles>0 || (tileLoading&&Date.now()-loadingSince>8000)) message('Podkład OSM niedostępny lub niekompletny · możesz korzystać z danych lokalnych');
    else message('');
  }
  // Przy inicjalizacji pobieram nowy projekt, usuwam poprzednie warstwy i podkład oraz zeruję liczniki ładowania.
  function init(args) {
    project=args.project; offline=!!args.offline;
    for(const r of registry.values()) map.removeLayer(r.leaflet);
    registry.clear();
    if(tileLayer) map.removeLayer(tileLayer);
    successfulTiles=0;failedTiles=0;tileLoading=false;
    // Konfiguruję kafle OpenStreetMap i podpis źródła.
    tileLayer=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      crossOrigin:'anonymous',maxZoom:19,keepBuffer:1,updateWhenIdle:true});
    tileLayer.on('loading',()=>{tileLoading=true;loadingSince=Date.now();publish();});
    tileLayer.on('tileload',()=>{successfulTiles++;});
    tileLayer.on('tileerror',()=>{failedTiles++;networkMessage();publish();});
    tileLayer.on('load',()=>{tileLoading=false;networkMessage();publish();});
    if(!offline) tileLayer.addTo(map);
    for(const definition of project.layers) addLayer(definition);
    orderLayers(project.layers.map(l=>l.id));
    document.getElementById('source').textContent=project.has_boundary?'Powiat sochaczewski · istniejące dane projektu':'Okolice Sochaczewa · widok orientacyjny';
    initialized=true;map.fitBounds(project.bounds,{padding:[24,24],animate:false});
    networkMessage();publish();
  }
  // Pomocnicza funkcja zamienia Polygon lub MultiPolygon na wspólną reprezentację listy poligonów.
  function polygonsOf(geometry) {
    return geometry.type==='Polygon'?[geometry.coordinates]:geometry.type==='MultiPolygon'?geometry.coordinates:[];
  }
  // Rozpoczynam eksport obrazu.
  function capture(args) {
    try {
      if(!initialized) throw new Error('Mapa jeszcze się ładuje. Spróbuj za chwilę.');
      if(moving) throw new Error('Poczekaj na zakończenie przesuwania lub przybliżania mapy.');
      if(tileLoading&&Date.now()-loadingSince<8000) throw new Error('Podkład mapy jest jeszcze wczytywany. Spróbuj za chwilę.');
      const snapshot=state(), factor=args.factor===2?2:1;
      const canvas=document.createElement('canvas');canvas.width=snapshot.width*factor;canvas.height=snapshot.height*factor;
      const ctx=canvas.getContext('2d');ctx.scale(factor,factor);ctx.fillStyle='#eaf0ed';ctx.fillRect(0,0,snapshot.width,snapshot.height);
      // Rysuję na canvas poprawnie pobrane kafle i wszystkie widoczne geometrie w kolejności warstw.
      const origin=map.getContainer().getBoundingClientRect();
      if(tileLayer&&map.hasLayer(tileLayer)) for(const img of tileLayer.getContainer().querySelectorAll('img.leaflet-tile')) {
        if(img.complete&&img.naturalWidth>0) { const r=img.getBoundingClientRect();ctx.drawImage(img,r.left-origin.left,r.top-origin.top,r.width,r.height); }
      }
      for(const entry of visibleLayers()) {
        for(const feature of entry.definition.geojson.features) drawGeometry(ctx, feature.geometry, featureStyle(entry.definition, feature));
      }
      if(measurePoints.length) drawGeometry(ctx,{type:'LineString',coordinates:measurePoints.map(p=>[p.lng,p.lat])},{color:'#df7100',weight:3,opacity:1,fillOpacity:0});
      // Koduję obraz jako PNG w data URL i wysyłam do Pythona wraz ze stanem i tokenem żądania.
      bridge.snapshot(JSON.stringify({token:args.token,image:canvas.toDataURL('image/png'),state:snapshot,factor}));
    } catch(error) { bridge.snapshot(JSON.stringify({token:args.token,error:'Nie udało się przygotować eksportu: '+error.message})); }
  }
  function command(text) {
    const data=JSON.parse(text), args=data.arguments||{};
    switch(data.operation) {
      case 'initialize':init(args);break;
      case 'zoom_in':map.zoomIn();break;
      case 'zoom_out':map.zoomOut();break;
      case 'fit':if(project)map.fitBounds(args.id&&registry.has(args.id)?registry.get(args.id).definition.bounds:project.bounds,{padding:[24,24],maxZoom:18,animate:false});break;
      case 'resize':map.invalidateSize({pan:false});publish();break;
      // Zmieniam widoczność podkładu lub wektorów.
      case 'visibility':{
        if(args.id==='osm') {if(!offline){if(args.visible)tileLayer.addTo(map);else map.removeLayer(tileLayer);}}
        else if(registry.has(args.id)){const layer=registry.get(args.id).leaflet;if(args.visible)layer.addTo(map);else map.removeLayer(layer);}
        // Zachowaj tę samą kolejność na ekranie i w eksportowanym obrazie.
        for(const entry of visibleLayers())entry.leaflet.bringToFront();viewRevision++;publish();break;
      }
      // Obsługuję dodanie, usunięcie, zmianę kolejności oraz stylu warstwy.
      case 'add_layer':addLayer(args);orderLayers([...registry.keys()]);viewRevision++;publish();break;
      case 'remove_layer':if(registry.has(args.id)){map.removeLayer(registry.get(args.id).leaflet);registry.delete(args.id);}viewRevision++;publish();break;
      case 'order':orderLayers(args.ids);viewRevision++;publish();break;
      case 'style':{const entry=registry.get(args.id);if(entry){entry.definition.style=args.style;entry.leaflet.setStyle(f=>featureStyle(entry.definition,f));}viewRevision++;publish();break;}
      // Aktualizuję IPT oraz wkłady wagowe obiektów i usuwam stare pola wrażliwości.
      case 'scores':{const entry=registry.get(args.id);if(entry){entry.definition.geojson.features.forEach((f,i)=>{f.properties.ipt=args.scores[i];for(const key of Object.keys(f.properties)){if(key.startsWith('n_ot_')){const raw=key.slice(2),criterion=raw.slice(0,raw.lastIndexOf('_'));if(args.weights&&criterion in args.weights)f.properties['wk_'+raw]=f.properties[key]*args.weights[criterion];}}for(const key of ['ipt_min_wrazliwosc','ipt_max_wrazliwosc','znak_stabilny'])delete f.properties[key];});entry.leaflet.setStyle(f=>featureStyle(entry.definition,f));}viewRevision++;publish();break;}
      case 'feature':{const entry=registry.get(args.id);if(entry){const f=entry.definition.geojson.features[args.index];if(f){if(highlight)map.removeLayer(highlight);highlight=L.geoJSON(f,{style:{color:'#ff9800',weight:4,fillOpacity:.15},pointToLayer:(f,p)=>L.circleMarker(p,{radius:10,color:'#ff9800'})}).addTo(map);map.fitBounds(highlight.getBounds(),{padding:[40,40],maxZoom:17,animate:false});}}break;}
      // Pozostałe polecenia zmieniają tryb narzędzia, motyw tła albo uruchamiają przechwytywanie obrazu.
      case 'mode':setMode(args.mode);break;
      case 'theme':document.getElementById('map').style.background=args.dark?'#25352c':'#eaf0ed';break;
      case 'capture':capture(args);break;
    }
  }
  let mode='', measurePoints=[], measureLine=null, measurePopup=null, highlight=null;
  map.createPane('measurementPane');map.getPane('measurementPane').style.zIndex=950;map.getPane('measurementPane').style.pointerEvents='none';
  function featureStyle(definition, feature) {
    const style=definition.style;
    if(style) {
      let fill=style.color;
      if(style.field) {
        const value=feature.properties[style.field];
        let t=typeof value==='number'?Math.max(0,Math.min(1,(value-style.minimum)/(style.maximum-style.minimum))):null;
        if(t!==null && style.classes>1)t=Math.min(style.classes-1,Math.floor(t*style.classes))/(style.classes-1);
        if(t===null)fill='#999999';
        else {const a=style.low.match(/\w\w/g).map(x=>parseInt(x,16)),b=style.high.match(/\w\w/g).map(x=>parseInt(x,16));fill=`rgb(${a.map((v,i)=>Math.round(v+(b[i]-v)*t)).join(',')})`;}
      }
      // Zwracam gotowy styl Leaflet.
      return {color:style.field&&/LineString/.test(feature.geometry.type)?fill:style.color,fillColor:fill,weight:style.weight,opacity:style.opacity,fillOpacity:style.opacity,radius:5};
    }
    if(definition.kind==='boundary')return {color:'#263f36',weight:1.8,opacity:1,fillOpacity:0,fill:false};
    if(definition.kind==='ipt')return {color:'#ffffff',weight:.5,opacity:.35,fillColor:typeof feature.properties.ipt==='number'&&Number.isFinite(feature.properties.ipt)?color(feature.properties.ipt):'#999999',fillOpacity:.86};
    return {color:'#247ba0',weight:1.8,opacity:.9,fillColor:'#247ba0',fillOpacity:.35,radius:5};
  }
  // Dodaję lub zastępuję warstwę.
  function addLayer(definition) {
    if(registry.has(definition.id))map.removeLayer(registry.get(definition.id).leaflet);
    const paneName='layer_'+definition.id;
    if(!map.getPane(paneName))map.createPane(paneName);
    const layer=L.geoJSON(definition.geojson,{pane:paneName,style:f=>featureStyle(definition,f),
      pointToLayer:(f,p)=>L.circleMarker(p,{...featureStyle(definition,f),pane:paneName}),
      // Dla obiektów buduję dymki atrybutów przez textContent, który nie interpretuje HTML z danych.
      onEachFeature:(f,path)=>{
        path.bindPopup(()=>{const div=document.createElement('div');div.style.maxHeight='260px';div.style.overflow='auto';
          for(const [key,value] of Object.entries(f.properties||{})){const row=document.createElement('div');row.textContent=`${key}: ${value===null?'—':value}`;div.appendChild(row);}return div;});
        path.on('click',()=>{if(mode)path.closePopup();});
        if(definition.kind==='ipt')path.bindTooltip(()=>{const div=document.createElement('div');div.textContent=`${f.properties.h3_id||definition.title} · IPT ${f.properties.ipt==null?'brak danych':Number(f.properties.ipt).toFixed(6)}`;return div;},{sticky:true});
      }});
    registry.set(definition.id,{definition,leaflet:layer});if(definition.visible)layer.addTo(map);
  }
  // Przepisuję rejestr według zadanej kolejności i ustawiam rosnący z-index płaszczyzn.
  function orderLayers(ids) {
    const ordered=new Map();for(const id of ids)if(registry.has(id))ordered.set(id,registry.get(id));
    for(const [id,entry] of registry)if(!ordered.has(id))ordered.set(id,entry);
    registry.clear();let index=0;for(const [id,entry] of ordered){registry.set(id,entry);map.getPane('layer_'+id).style.zIndex=410+index++;}
  }
  function drawGeometry(ctx, geometry, style) {
    if(!geometry)return;
    if(geometry.type==='GeometryCollection'){for(const g of geometry.geometries)drawGeometry(ctx,g,style);return;}
    if(geometry.type==='MultiPolygon'){for(const p of geometry.coordinates)drawGeometry(ctx,{type:'Polygon',coordinates:p},style);return;}
    if(geometry.type==='MultiLineString'){for(const p of geometry.coordinates)drawGeometry(ctx,{type:'LineString',coordinates:p},style);return;}
    if(geometry.type==='MultiPoint'){for(const p of geometry.coordinates)drawGeometry(ctx,{type:'Point',coordinates:p},style);return;}
    // Przeliczam współrzędne GeoJSON na piksele mapy i buduję ścieżkę canvas.
    const point=c=>map.latLngToContainerPoint([c[1],c[0]]);
    ctx.beginPath();
    if(geometry.type==='Point'){const p=point(geometry.coordinates);ctx.arc(p.x,p.y,5,0,2*Math.PI);}
    else {
      const rings=geometry.type==='Polygon'?geometry.coordinates:[geometry.coordinates];
      for(const ring of rings){ring.forEach((c,i)=>{const p=point(c);if(i===0)ctx.moveTo(p.x,p.y);else ctx.lineTo(p.x,p.y);});if(geometry.type==='Polygon')ctx.closePath();}
    }
    if(geometry.type==='Polygon'||geometry.type==='Point'){ctx.globalAlpha=style.fillOpacity;ctx.fillStyle=style.fillColor||style.color;ctx.fill('evenodd');}
    ctx.globalAlpha=style.opacity;ctx.strokeStyle=style.color;ctx.lineWidth=style.weight;if(style.weight>0)ctx.stroke();ctx.globalAlpha=1;
  }
  // Zmiana trybu zamyka dymki, zmienia kursor i działanie dwukliku.
  function setMode(value){mode=value;if(mode){map.closePopup();for(const entry of registry.values())entry.leaflet.eachLayer(layer=>{if(layer.closeTooltip)layer.closeTooltip();});}map.getContainer().style.cursor=mode?'crosshair':'';if(mode)map.doubleClickZoom.disable();else map.doubleClickZoom.enable();if(mode==='measure'){measurePoints=[];if(measureLine)map.removeLayer(measureLine);if(measurePopup)map.closePopup(measurePopup);} }
  function handleToolClick(event) {
    if(mode==='point')bridge.event(JSON.stringify({type:'point',lon:event.latlng.lng,lat:event.latlng.lat}));
    // W trybie pomiaru dopisuję wierzchołki, przebudowuję linię i sumuję odległości kolejnych odcinków.
    if(mode==='measure') {
      if(!measurePoints.length||map.distance(measurePoints[measurePoints.length-1],event.latlng)>.01)measurePoints.push(event.latlng);
      if(measureLine)map.removeLayer(measureLine);measureLine=L.polyline(measurePoints,{color:'#df7100',weight:3,interactive:false,pane:'measurementPane'}).addTo(map);
      let meters=0;for(let i=1;i<measurePoints.length;i++)meters+=map.distance(measurePoints[i-1],measurePoints[i]);
      if(measurePopup)map.closePopup(measurePopup);measurePopup=L.popup({autoPan:false,closeButton:false,closeOnClick:false,interactive:false,pane:'measurementPane'}).setLatLng(event.latlng).setContent(`${meters.toFixed(2)} m`).openOn(map);
      bridge.event(JSON.stringify({type:'measurement',meters}));
    }
  }
  // Capture the native click before Leaflet dispatches it to polygons, lines,
  // point markers or their popups. A tool click is handled exactly once.
  // Przechwytuję kliknięcie przed warstwami Leaflet, aby poligony i ich dymki nie blokowały narzędzia.
  map.getContainer().addEventListener('click',event=>{
    if(!mode || event.button!==0)return;
    if(event.target.closest && event.target.closest('.leaflet-control'))return;
    if(map.dragging.moved() || (map.boxZoom && map.boxZoom.moved()))return;
    event.preventDefault();event.stopImmediatePropagation();
    handleToolClick({latlng:map.mouseEventToLatLng(event)});
  },true);
  // Dwuklik kończy aktywne narzędzie, a Escape dodatkowo usuwa pomiar oraz zaznaczenie.
  map.getContainer().addEventListener('dblclick',event=>{
    if(!mode)return;
    event.preventDefault();event.stopImmediatePropagation();setMode('');
  },true);
  map.on('click',handleToolClick);
  map.on('dblclick',()=>{if(mode==='measure')setMode('');});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'){setMode('');measurePoints=[];if(measureLine)map.removeLayer(measureLine);if(measurePopup)map.closePopup(measurePopup);if(highlight)map.removeLayer(highlight);}});
  // Śledzę rozpoczęcie i koniec ruchu mapy oraz zwiększam rewizję widoku.
  map.on('movestart zoomstart',()=>{moving=true;publish();});
  map.on('moveend zoomend',()=>{moving=false;viewRevision++;publish();});
  map.on('mousemove',event=>{
    if(!bridge||Date.now()-lastCursor<45)return;lastCursor=Date.now();
    const p=L.CRS.EPSG3857.project(event.latlng);bridge.cursor(event.latlng.lng,event.latlng.lat,p.x,p.y);
  });
  // Timer wykrywa zbyt długie ładowanie, a ResizeObserver pilnuje rozmiaru mapy.
  setInterval(()=>{if(initialized&&tileLoading&&Date.now()-loadingSince>8000){networkMessage();publish();}},2500);
  new ResizeObserver(()=>{map.invalidateSize({pan:false});publish();}).observe(document.getElementById('map'));
  new QWebChannel(qt.webChannelTransport,channel=>{bridge=channel.objects.bridge;bridge.command.connect(command);bridge.ready();});
  // Publiczny stan mapy przydaje się do testów integracyjnych i przyszłych narzędzi.
  window.miniMap={map,state,registry,color};
})();
