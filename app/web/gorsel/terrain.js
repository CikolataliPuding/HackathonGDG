/* Preview-only terrain. No requests are made until the terrain view is selected. */
window.araziKur = (map, stopFlight) => {
  const el = id => document.getElementById(id);
  const center = [39.4895,39.7478];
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
    const opts = {tileSize:256,minzoom:7,bounds:[38.85,39.28,40.14,40.21]};
    const dem = {...opts,type:'raster-dem',encoding:'terrarium',maxzoom:12,tiles:['ayaz://dem/{z}/{x}/{y}']};
    map.addSource('relief',dem);
    map.addSource('shade',{...dem});
    map.addSource('sentinel',{...opts,type:'raster',maxzoom:14,tiles:['ayaz://sat/{z}/{x}/{y}']});
    map.addLayer({id:'satellite',type:'raster',source:'sentinel',
      paint:{'raster-saturation':-.22,'raster-brightness-max':.85,'raster-contrast':.1}},'yol-golge');
    map.addLayer({id:'slopes',type:'hillshade',source:'shade',paint:{
      'hillshade-exaggeration':.55,'hillshade-illumination-anchor':'map',
      'hillshade-illumination-direction':315,'hillshade-shadow-color':'#04172c',
      'hillshade-highlight-color':'#c7e1f5','hillshade-accent-color':'#426382'}},'yol-golge');
    setSurface();
  }
  function disable(){
    if(!installed)return;
    installed=false;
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
  function fly(zoom,pitch,bearing) {
    stopFlight();
    map.stop();
    map.flyTo({center,zoom,pitch,bearing,padding:{left:innerWidth>900?325:0},
      duration:reduced.matches?0:2400,curve:1.35});
  }
  function activate(){
    if(installed)disable();
    active=true;
    el('readout').textContent='İmleci haritada gezdir';
    const run=++generation;
    document.body.classList.add('relief');
    map.scrollZoom.enable();
    display('dem','Yükleniyor');
    display('sat','Yükleniyor');
    el('photo').checked=true;
    fly(10.75,61,-29);
    enable();
    setTimeout(()=>{
      if(run!==generation)return;
      for(const kind of ['dem','sat'])if(state[kind]==='Yükleniyor')display(kind,'Veri alınamadı');
      if(!['3B etkin','Kısmi'].includes(state.dem) && !['2016–17','Kısmi'].includes(state.sat)){
        disable();
        fly(13.9,52,-20);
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
  el('valley').onclick=()=>installed && state.dem==='3B etkin' && state.sat!=='Bağlantı yok'?fly(10.75,61,-29):activate();
  el('city').onclick=()=>fly(14.35,57,21);
  el('north').onclick=()=>fly(installed?11:14,0,0);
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
      active=false; generation++;
      document.body.classList.remove('relief');
      disable();
      map.scrollZoom.disable();
    }
  };
};
