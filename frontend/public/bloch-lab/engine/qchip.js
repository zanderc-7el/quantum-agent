/* Pure state-vector reference models. Duration in ns, drive rates in MHz.
   Ordering |q0 q1>, with q0 the control. All input states are prepared. */
(function(root, factory) {
  if (typeof module === "object" && module.exports) module.exports=factory(require("./qmath.js"));
  else root.QChip=factory(root.QMath);
})(globalThis,function(Q) {
  'use strict';
  const {c,cadd,csub,cmul,cscale,cconj,cabs2}=Q;
  const basis={'0':[1,0],'1':[0,1],'+':[Math.SQRT1_2,Math.SQRT1_2],'-':[Math.SQRT1_2,-Math.SQRT1_2]};
  const two=id=>['cx','cz','iswap'].includes(id);
  const scan=id=>['rabi','spec'].includes(id);
  function prepare(label) {
    let amplitudes=[1];
    for(const bit of label) amplitudes=amplitudes.flatMap(a=>basis[bit].map(b=>a*b));
    return amplitudes.map(a=>c(a,0));
  }
  function duration(id,settings) {
    if(id==='rabi') return settings.scan;
    if(id==='spec') return 500/settings.rate;
    if(two(id)) return 80;
    return id==='sx' ? 12 : 24;
  }
  function evolve(id,settings,time) {
    const v=prepare(settings.initial);
    const width=duration(id,settings);
    const t=Math.max(0,Math.min(width,time));
    const progress=width ? t/width : 0;
    if(id==='iswap') {
      const a=Math.PI*progress/2;
      return [v[0],cadd(cscale(v[1],Math.cos(a)),cmul(c(0,Math.sin(a)),v[2])),
        cadd(cscale(v[2],Math.cos(a)),cmul(c(0,Math.sin(a)),v[1])),v[3]];
    }
    if(two(id)) {
      const target=id==='cx' ? [v[0],v[1],v[3],v[2]] : [v[0],v[1],v[2],cscale(v[3],-1)];
      // Projector onto the -1 eigenspace of the final Hermitian gate.
      const factor=cscale(csub(c(Math.cos(Math.PI*progress),-Math.sin(Math.PI*progress)),Q.C1),0.5);
      return v.map((a,i)=>cadd(a,cmul(factor,csub(a,target[i]))));
    }
    let x=1,y=0,z=0, angle=Math.PI*progress;
    if(id==='y') { x=0;y=1; }
    if(id==='h') x=z=Math.SQRT1_2;
    if(id==='sx') angle/=2;
    if(scan(id)) {
      const delta=id==='spec' ? settings.scan-settings.center : settings.detune;
      const effective=Math.hypot(settings.rate,delta);
      x=settings.rate/effective; z=delta/effective;
      angle=2*Math.PI*effective*t/1000;
    }
    // exp(-i theta n.sigma / 2)
    const pauliV=[cadd(cscale(v[0],z),cmul(c(x,-y),v[1])),
      csub(cmul(c(x,y),v[0]),cscale(v[1],z))];
    return v.map((a,i)=>cadd(cscale(a,Math.cos(angle/2)),cmul(c(0,-Math.sin(angle/2)),pauliV[i])));
  }
  function reduced(v,stride) {
    let z=0,off=c(0,0);
    for(let i=0;i<v.length;i++) if((i & stride)===0) {
      z+=cabs2(v[i])-cabs2(v[i+stride]);
      off=cadd(off,cmul(cconj(v[i]),v[i+stride]));
    }
    return {x:2*off.re,y:2*off.im,z};
  }
  function observe(v) {
    const pair=v.length===4;
    return {probabilities:v.map(cabs2),local:pair ? [reduced(v,2),reduced(v,1)] : [reduced(v,1)],
      concurrence:pair ? 2*Q.cabs(csub(cmul(v[0],v[3]),cmul(v[1],v[2]))) : 0};
  }
  return {two,scan,prepare,duration,evolve,observe};
});
