import React from 'react';
import {createRoot} from 'react-dom/client';
import {AbsoluteFill,Sequence,useCurrentFrame,interpolate,Easing} from 'remotion';
import {Player} from '@remotion/player';
import geo from '../../../../data/mock/harita.geojson';
import {mahalleler} from '../../../../data/mock/mahalleler.json';
import {merkezler} from '../../../../data/mock/merkezler.json';
import {atamalar} from '../../../../data/mock/atamalar.json';

const xy=([lon,lat])=>[(lon-39.49)*31500,(39.748-lat)*41000];
const yer=m=>xy([m.lon,m.lat]);
const yollar=[false,true].map(ana=>geo.features
  .filter(f=>f.properties.tur==='yol' && Boolean(f.properties.ana)===ana)
  .map(f=>'M'+f.geometry.coordinates.map(xy).join('L')).join(''));
const hatlar=atamalar.flatMap(a=>{
  const m=mahalleler.find(m=>m.mahalle===a.mahalle);
  const c=merkezler.find(c=>c.merkez_id===a.merkez_id);
  if(!m||!c)return [];
  const [x,y]=yer(m),[u,v]=yer(c);
  return ['M'+x+','+y+' Q'+(x+u)/2+','+((y+v)/2-110)+' '+u+','+v];
});
const ease={easing:Easing.inOut(Easing.cubic),extrapolateLeft:'clamp',extrapolateRight:'clamp'};
function Kent(){
  const f=useCurrentFrame();
  const zoom=interpolate(f,[0,240,540],[.57,1.32,.93],ease);
  const rot=interpolate(f,[0,540],[-26,9],ease);
  const t=interpolate(f,[355,500],[0,1],ease);
  return <svg width="1600" height="900">
    <g transform={`translate(1110 450) scale(${zoom} ${zoom*.78}) rotate(${rot})`}>
      {yollar.map((d,i)=><path key={i} d={d} fill="none" stroke={i?'#5087b1':'#254867'} strokeWidth={i?4:1.6}/>)}
      {mahalleler.map(m=>{
        const [x,y]=yer(m);
        return <circle key={m.mahalle} cx={x} cy={y} r={130} fill="#9b8afb" fillOpacity=".09" stroke="#9b8afb" strokeDasharray="6 6"/>;
      })}
      {[0,35,70].map(n=>{
        const p=interpolate(f,[n,n+165],[0,1],ease);
        return <circle key={n} r={800*p} stroke="#e8f1f8" strokeWidth={2} fill="none" opacity={1-p}/>;
      })}
      {hatlar.map((d,i)=><path d={d} key={i} pathLength="1" fill="none" stroke="#f2a541" strokeWidth="4" strokeDasharray="1" strokeDashoffset={1-t}/>)}
      {merkezler.map(m=>{
        const [x,y]=yer(m);
        return <g key={m.merkez_id} opacity={t} transform={`translate(${x} ${y})`}>
          <circle r="14" fill="#f2a541"/><circle r="25" stroke="#f2a541" fill="none"/>
          <text y="-38" fontSize="24" textAnchor="middle" fill="#fff">{m.merkez_id}</text>
        </g>;
      })}
    </g>
  </svg>;
}
function Baslik({baslik,alt,sure}){
  const f=useCurrentFrame();
  const a=interpolate(f,[0,22,sure-22,sure],[0,1,1,0],ease);
  return <div style={{position:'absolute',top:350,left:85,width:580,opacity:a,transform:`translateY(${24*(1-a)}px)`}}>
    <div style={{fontSize:72,fontWeight:300,lineHeight:1.08}}>{baslik}</div>
    <p style={{color:'#a9c7de',fontSize:26}}>{alt}</p>
  </div>;
}
export function Sunum(){
  return <AbsoluteFill style={{background:'#05101b',color:'#e8f1f8',fontFamily:'Segoe UI, sans-serif'}}>
    <Kent/>
    <AbsoluteFill style={{background:'linear-gradient(90deg,#05101b 24%,transparent 65%)',padding:85,font:'22px monospace',letterSpacing:3,color:'#a9c7de'}}>AYAZ　 /　 ERZİNCAN　 ·　 SENARYO</AbsoluteFill>
    <Sequence durationInFrames={180}><Baslik baslik="Gece üçte, −15 °C" alt="Kış depremi senaryosu · Dalga temsili" sure={180}/></Sequence>
    <Sequence from={180} durationInFrames={180}><Baslik baslik="Kim nerede?" alt="Acil durum kilidi kapalıyken bina tahminleri gizli kalır." sure={180}/></Sequence>
    <Sequence from={360} durationInFrames={240}><Baslik baslik="Isınma merkezleri" alt="Örnek mahalle atamaları · Çizgiler yol tarifi vermez." sure={240}/></Sequence>
    <div style={{position:'absolute',bottom:70,left:85,fontSize:18}}>© OpenStreetMap katkıcıları (ODbL)　 ·　 Sentetik senaryo</div>
  </AbsoluteFill>;
}
createRoot(document.querySelector('main')).render(<Player component={Sunum} durationInFrames={600}
  fps={30} compositionWidth={1600} compositionHeight={900} controls style={{width:'100%'}}/>);
