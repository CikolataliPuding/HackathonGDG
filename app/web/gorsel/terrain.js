/* Preview-only terrain. No requests are made until the terrain view is selected. */
window.araziKur = (map, stopFlight, geo, unlocked) => {
  const el = id => document.getElementById(id);
  const center = [39.4895,39.7478];
  // Round projected footprint centres to the nearest pointy-top hexagon.
  const metres = [111320*Math.cos(center[1]*Math.PI/180),111320];
  const side=75, root=Math.sqrt(3);
  function density(){
    const cells=new Map();
    for(const f of geo.features){
      if(f.properties.tur!=='bina'||f.geometry.type!=='Polygon')continue;
      const ring=f.geometry.coordinates[0].slice(0,-1);
      if(!ring.length)continue;
      const [x,y]=metres.map((m,d)=>m*(ring.reduce((sum,p)=>sum+p[d],0)/ring.length-center[d]));
      const a=(x/root-y/3)/side, b=2*y/(3*side), c=-a-b;
      let q=Math.round(a),r=Math.round(b);
      const k=Math.round(c),dq=Math.abs(q-a),dr=Math.abs(r-b),dk=Math.abs(k-c);
      if(dq>dr && dq>dk)q=-r-k;
      else if(dr>dk)r=-q-k;
      const key=q+','+r;
      if(!cells.has(key))cells.set(key,{q,r,count:0});
      cells.get(key).count++;
    }
    return {type:'FeatureCollection',features:Array.from(cells.values(),({q,r,count})=>{
      const points=Array.from({length:6},(_,i)=>{
        const t=(i+.5)*Math.PI/3;
        return [center[0]+side*(root*(q+r/2)+.96*Math.cos(t))/metres[0],
                center[1]+side*(1.5*r+.96*Math.sin(t))/metres[1]];
      });
      points.push(points[0]);
      return {type:'Feature',properties:{count},geometry:{type:'Polygon',coordinates:[points]}};
    })};
  }
  const target=document.createElement('div');
  target.className='aim';
  const marker=new maplibregl.Marker({element:target}).setLngLat(center);
  const roads=['yol-golge','bulvar-isik','yol','yol-aks'];
  function overlay(){
    const show=active && unlocked() && el('hex').checked;
    el('density').style.display=show && map.getZoom()>=10?'flex':'none';
    if(!map.getSource('cells'))return;
    for(const id of ['hexes','edges'])map.setLayoutProperty(id,'visibility',show?'visible':'none');
  }
  function addCells(){
    if(map.getSource('cells'))return;
    map.addSource('cells',{type:'geojson',data:density()});
    const fade=['interpolate',['linear'],['zoom'],9,0,10.5,.74,13,.84,16,.33];
    map.addLayer({id:'hexes',type:'fill',source:'cells',minzoom:9,paint:{
      'fill-color':['interpolate',['linear'],['get','count'],1,'#e0d9b1',3,'#a7d2bd',7,'#52afa3',14,'#126c69'],
      'fill-opacity':fade}});
    map.addLayer({id:'edges',type:'line',source:'cells',minzoom:9,paint:{
      'line-width':.7,'line-color':'#ddfbef','line-opacity':fade}});
    map.on('click','hexes',e=>{
      if(active && unlocked())el('readout').textContent=e.features[0].properties.count+' bina izi · OSM';
    });
  }
  el('hex').onchange=overlay;
  map.on('zoomend',()=>{if(active)overlay()});
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const urls = {
    dem: 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png',
    sat: 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'
  };
  const label = {dem:'Yükseklik',sat:'Uydu'};
  const state = {};
  let active = false, installed = false, generation = 0;
  const cache = window.isSecureContext && window.caches
    ? caches.open('ayaz-erzincan-v1').catch(()=>null) : null;

  function display(kind, message) {
    if(state[kind]===message)return;
    state[kind] = message;
    el(kind).textContent = label[kind]+' · '+message;
  }
  // Only accept tile coordinates. Never forward any application data to the providers.
  maplibregl.addProtocol('ayaz',async ({url},controller)=>{
    const match = /^ayaz:\/\/(dem|sat)\/(\d+)\/(\d+)\/(\d+)$/.exec(url);
    if(!match) throw Error('Geçersiz karo adresi');
    const [,kind,z,x,y] = match;
    const link = urls[kind].replace('{z}',z).replace('{x}',x).replace('{y}',y);
    const store = await cache;
    let response = await store?.match(link).catch(()=>null);
    if(!response){
      const timer = setTimeout(()=>controller.abort(),12000);
      try {
        response = await fetch(link,{signal:controller.signal,credentials:'omit',referrerPolicy:'no-referrer'});
        if(!response.ok || !response.headers.get('content-type')?.startsWith('image/'))
          throw Error('Karo alınamadı');
        const data = await response.arrayBuffer();
        if(store) store.put(link,new Response(data,{headers:{'Content-Type':response.headers.get('content-type')}})).catch(()=>{});
        return {data};
      } finally {clearTimeout(timer)}
    }
    return {data:await response.arrayBuffer()};
  });

  const factor = ()=>Number(el('factor').value);
  const setSurface = ()=>map.setTerrain({source:'relief',exaggeration:factor()});
  function enable() {
    if(installed) return;
    installed=true;
    const opts = {tileSize:256,minzoom:1};
    const dem = {...opts,type:'raster-dem',encoding:'terrarium',maxzoom:12,tiles:['ayaz://dem/{z}/{x}/{y}']};
    map.addSource('relief',dem);
    map.addSource('shade',{...dem});
    map.addSource('sentinel',{...opts,type:'raster',maxzoom:14,tiles:['ayaz://sat/{z}/{x}/{y}']});
    map.addLayer({id:'satellite',type:'raster',source:'sentinel',
      paint:{'raster-saturation':-.10,'raster-brightness-max':.98,'raster-contrast':.04}},'yol-golge');
    map.addLayer({id:'slopes',type:'hillshade',source:'shade',paint:{
      'hillshade-exaggeration':.35,'hillshade-illumination-anchor':'map',
      'hillshade-illumination-direction':315,'hillshade-shadow-color':'#222c29',
      'hillshade-highlight-color':'#fff4d9','hillshade-accent-color':'#426382'}},'yol-golge');
    setSurface();
    for(const id of roads)map.setLayoutProperty(id,'visibility','none');
  }
  function disable(){
    if(!installed)return;
    installed=false;
    for(const id of roads)map.setLayoutProperty(id,'visibility','visible');
    map.setTerrain(null);
    for(const id of ['slopes','satellite'])map.removeLayer(id);
    for(const id of ['shade','sentinel','relief'])map.removeSource(id);
  }
  map.on('sourcedata',e=>{
    if(!active || !e.tile || e.tile.state!=='loaded')return;
    if(e.sourceId==='sentinel' && el('photo').checked && state.sat!=='Kısmi')display('sat','2016–17');
    if(e.sourceId==='relief' && state.dem!=='Kısmi')display('dem','3B etkin');
  });
  map.on('error',e=>{
    if(!active)return;
    const kind = e.sourceId==='sentinel'?'sat':['relief','shade'].includes(e.sourceId)?'dem':null;
    if(kind)display(kind,['3B etkin','2016–17','Kısmi'].includes(state[kind])?'Kısmi':'Bağlantı yok');
  });
  const shots={
    region:{center:[36.1,42.8],zoom:4.95,pitch:42,bearing:0},
    valley:{center,zoom:10.65,pitch:54,bearing:-13},
    city:{center,zoom:12.85,pitch:49,bearing:-9},
    north:{center,zoom:13.4,pitch:0,bearing:0}
  };
  let tourTimer;
  function stop(){
    clearTimeout(tourTimer);
    el('tour').textContent='▷ Uçuş';
    el('tour').setAttribute('aria-pressed','false');
    stopFlight();
    map.stop();
  }
  function shot(id,duration=2200){
    stop();
    for(const button of document.querySelectorAll('#shots button'))
      button.setAttribute('aria-pressed',button.id===id);
    const pose={...shots[id],padding:{left:0,top:0,right:0,bottom:0}};
    if(id==='region')pose.zoom+=Math.log2(Math.min(innerWidth/1450,innerHeight/850));
    if(id==='city')pose.zoom+=Math.log2(Math.max(.42,Math.min(innerWidth/1080,innerHeight/620)));
    if(reduced.matches||!duration)map.jumpTo(pose);
    else map.flyTo({...pose,duration,curve:1.22});
  }
  for(const id of Object.keys(shots))el(id).onclick=()=>shot(id);
  el('tour').onclick=()=>{
    if(el('tour').getAttribute('aria-pressed')==='true'){
      stop();el('tour').setAttribute('aria-pressed','false');return;
    }
    if(reduced.matches)return shot('city');
    shot('region',0);
    el('tour').textContent='Ⅱ Durdur';
    el('tour').setAttribute('aria-pressed','true');
    tourTimer=setTimeout(()=>{
      shot('city',7000);
      el('tour').textContent='Ⅱ Durdur';
      el('tour').setAttribute('aria-pressed','true');
      map.once('moveend',()=>{
        el('tour').textContent='▷ Uçuş';
        el('tour').setAttribute('aria-pressed','false');
      });
    },1700);
  };
  map.on('movestart',e=>{if(active && e.originalEvent){clearTimeout(tourTimer);el('tour').textContent='▷ Uçuş';el('tour').setAttribute('aria-pressed','false')}});
  function activate(){
    if(installed)disable();
    active=true;
    el('hex').disabled=!unlocked();
    el('readout').textContent='İmleci haritada gezdir';
    const run=++generation;
    document.body.classList.add('relief');
    map.scrollZoom.enable();
    display('dem','Yükleniyor');
    display('sat','Yükleniyor');
    el('photo').checked=true;
    addCells();
    overlay();
    marker.addTo(map);
    shot('city',0);
    enable();
    setTimeout(()=>{
      if(run!==generation)return;
      for(const kind of ['dem','sat'])if(state[kind]==='Yükleniyor')display(kind,'Veri alınamadı');
      if(!['3B etkin','Kısmi'].includes(state.dem) && !['2016–17','Kısmi'].includes(state.sat)){
        disable();
        shot('city');
        el('readout').textContent='Arazi alınamadı · Düz OSM altlığı';
      }
    },13500);
  }
  el('pitch').oninput=e=>{stopFlight();map.stop();map.setPitch(+e.target.value)};
  el('bearing').oninput=e=>{stopFlight();map.stop();map.setBearing(+e.target.value)};
  el('factor').oninput=()=>{
    el('mult').textContent=factor().toFixed(1)+'×';
    if(installed)setSurface();
  };
  el('photo').onchange=e=>{
    if(!installed)return;
    map.setLayoutProperty('satellite','visibility',e.target.checked?'visible':'none');
    display('sat',e.target.checked?'2016–17 katmanı':'Kapalı');
  };
  el('retry').onclick=activate;
  map.on('move',()=>{
    if(!active)return;
    const p=Math.round(map.getPitch()), b=Math.round(map.getBearing());
    el('pitch').value=p; el('bearing').value=b;
    el('degrees').textContent=p+'°'; el('angle').textContent=b+'°';
  });
  map.on('mousemove',e=>{
    if(!active||!installed)return;
    const h=map.queryTerrainElevation(e.lngLat);
    const {lng,lat}=e.lngLat;
    el('readout').textContent=lat.toFixed(4)+'° K　'+lng.toFixed(4)+'° D'+
      (h>0 && state.dem==='3B etkin' && factor()===1?'　≈ '+Math.round(h)+' m':'');
  });
  return {
    start:activate,
    leave(){
      if(!active)return;
      stop();
      active=false; generation++;
      overlay();
      marker.remove();
      document.body.classList.remove('relief');
      disable();
      map.scrollZoom.disable();
    }
  };
};
