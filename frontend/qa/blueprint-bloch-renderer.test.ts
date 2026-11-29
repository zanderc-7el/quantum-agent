import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source=fs.readFileSync(new URL('../public/bloch-lab/ui/bloch.js',import.meta.url),'utf8');
function fixture() {
  const listeners=new Map<string,{fn:Function;signal:AbortSignal}>();
  const translated:number[][]=[];
  let drawCount=0;
  const context=new Proxy({
    translate(x:number,y:number){translated.push([x,y]);},
    clearRect(){drawCount++;},createRadialGradient(){return {addColorStop(){}};},
  },{get(object,key){return Reflect.get(object,key)??(()=>{});}});
  const canvas={width:300,height:220,style:{cursor:'grab'},dataset:{} as Record<string,string>,setPointerCapture(){},
    getContext:()=>context,getBoundingClientRect:()=>({width:300,height:220}),
    addEventListener:(name:string,fn:Function,o:{signal:AbortSignal})=>listeners.set(name,{fn,signal:o.signal}),
  };
  const window={devicePixelRatio:1,BlochView:undefined as any};
  vm.runInNewContext(source,{window,AbortController});
  const sphere=window.BlochView.create(canvas);
  return {sphere,canvas,translated,listeners,drawCount:()=>drawCount};
}
test('readout ring follows the complex readout angle, outside the Bloch radius, and never supplies a state vector',()=>{
  const f=fixture(),s=f.sphere;
  s.setState({readoutDial:true,readoutPhaseRad:0});s.draw();
  const [x0,y0]=f.translated.at(-1)!;
  assert.equal(y0,114);assert.ok(x0>150+220*.355);
  s.setState({readoutPhaseRad:Math.PI/2});s.draw();
  const [x1,y1]=f.translated.at(-1)!;
  assert.ok(Math.abs(x1-150)<1e-10);assert.ok(y1<114-220*.355);
  assert.equal(s.getState().current,null);assert.equal(s.getState().tomog,null);
  assert.equal(s.getState().measuredZ,null);
  const count=f.translated.length;
  s.setState({readoutPhaseRad:null});s.draw();
  assert.equal(f.translated.length,count);
  s.dispose();assert.ok([...f.listeners.values()].every(event=>event.signal.aborted));
});
test('external ring history is opt-in, bounded by supplied samples, independent of an ideal vector',()=>{
  const f=fixture(),s=f.sphere;
  s.setState({current:{x:1,y:0,z:0},showVector:true,readoutPhaseRad:0,readoutHistory:[0,Math.PI/2]});s.draw();
  assert.deepEqual(f.translated,[]); // standalone workbench drawing keeps its original layers
  s.setState({readoutDial:true});s.draw();
  assert.equal(f.translated.length,3);
  assert.equal(s.getState().current.x,1);
  const count=f.drawCount();s.dispose();assert.equal(f.drawCount(),count);
});
test('phase marker lies on the projected equator, follows camera drag, and clears for an undefined phase',()=>{
  const {sphere,canvas,translated,listeners}=fixture();
  const radius=220*.355;
  const phase=Math.atan2(-.0001474151689,.0009645047378);
  const close=(x:number,y:number)=>assert.ok(Math.abs(x-y)<1e-8);
  function position(yaw:number,pitch:number){
    const x=150+radius*Math.cos(phase+yaw),y=114-radius*Math.sin(phase+yaw)*Math.sin(pitch);
    const actual=translated.at(-1)!;
    close(actual[0],x);close(actual[1],y);
    close(Number(canvas.dataset.readoutX),x);close(Number(canvas.dataset.readoutY),y);
    assert.ok(Math.hypot(x-150,y-114)<=radius+1e-8);
  }
  sphere.setState({readoutOnEquator:true,readoutPhaseRad:phase,readoutHistory:[.1,.2]});sphere.draw();
  position(-.62,.36);
  listeners.get('pointerdown')!.fn({clientX:20,clientY:30,pointerId:1});
  listeners.get('pointermove')!.fn({clientX:60,clientY:50});
  position(-.62+40*.008,.36+20*.006);
  assert.equal(sphere.getState().current,null);assert.equal(sphere.getState().tomog,null);
  const count=translated.length;
  sphere.setState({readoutPhaseRad:null});sphere.draw();assert.equal(translated.length,count);
  assert.equal(canvas.dataset.readoutX,undefined);
  sphere.dispose();
});
