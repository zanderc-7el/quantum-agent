import test from 'node:test';
import assert from 'node:assert/strict';
import {envelopeAt,carrierAt,carrierWindow,overviewCarrier,wavePoints} from '../src/lib/pulseWaveform.ts';

const example={label:'XY 1',durationNs:20,shape:'gaussian',sigmaNs:3,frequencyHz:5e9,amplitude:.42,phaseRad:0};
const close=(a:number|undefined,b:number)=>assert.ok(a!==undefined&&Math.abs(a-b)<1e-8,`${a} vs ${b}`);

test('shape and phase are relative to the selected envelope; changing phase preserves its edges',()=>{
  for(const shape of ['gaussian','cosine']){
    const pulse={...example,shape};
    close(envelopeAt(pulse,0),0); close(envelopeAt(pulse,20),0); close(envelopeAt(pulse,10),.42);
    close(carrierAt(pulse,10),.42);close(carrierAt({...pulse,phaseRad:Math.PI/2},10),0);
    assert.equal(carrierAt({...pulse,phaseRad:null},10),undefined);
  }
  const dc={...example,shape:'DC',phaseRad:Math.PI/2,frequencyHz:-1e9};
  close(carrierAt(dc,.25),.42);close(carrierAt({...dc,amplitude:0},0),0);
  assert.equal(envelopeAt({...dc,shape:undefined},0),undefined);
});
test('the numerical sampler avoids aliasing over long GHz readouts and resolves four cycles in the inset',()=>{
  const pulse={...example,frequencyHz:7e9,durationNs:2000,shape:'square'};
  assert.ok(wavePoints(pulse,0,2000,500).every(p=>p.carrier===undefined&&p.envelope===.42));
  for(const position of [0,.5,1]){
    const {start,end}=carrierWindow(pulse,position);close((end-start)*7,4);
    const values=wavePoints(pulse,start,end,500).map(p=>p.carrier);
    assert.ok(values.every(x=>x!==undefined));assert.ok(values.some(x=>x!<-.4));assert.ok(values.some(x=>x!>.4));
  }
});

test('the illustration fits within the pulse envelope and preserves phase, signed frequency and physical duration',()=>{
  const original={...example,frequencyHz:-5e9,phaseRad:Math.PI/2};
  const display=overviewCarrier(original,500);
  assert.equal(display.mode,'illustrative');
  assert.equal(display.pulse.frequencyHz,-700e6);
  assert.equal(display.pulse.durationNs,original.durationNs);
  const pts=wavePoints(display.pulse,0,20,500);
  assert.ok(pts.every(p=>p.carrier!==undefined&&Math.abs(p.carrier)<=Math.abs(p.envelope!)+1e-12));
  assert.ok(pts.some(p=>p.carrier! > .3)&&pts.some(p=>p.carrier! < -.3));
  close(carrierAt(display.pulse,10),0);
  close(carrierAt({...display.pulse,phaseRad:0},10),.42);
  assert.equal(original.frequencyHz,-5e9);
});

test('illustration density fits narrow XY glyphs and the longer rectangular readout in the reference',()=>{
  const periods=(pulse:typeof example,width:number,readout:boolean)=>{
    const display=overviewCarrier({...pulse,readout},width);
    return Math.abs(display.pulse.frequencyHz!)*pulse.durationNs*1e-9;
  };
  close(periods(example,50,false),10);
  close(periods(example,587,false),14);
  close(periods({...example,durationNs:2000,shape:'square'},587,true),22);
});

test('resolved slow and DC carriers remain numerical; illustrative defaults do not enter pulse parameters',()=>{
  for(const hz of [0,100e6]){
    const original={...example,frequencyHz:hz};
    assert.deepEqual(overviewCarrier(original,500),{pulse:original,mode:'numerical'});
  }
  const missing={...example,frequencyHz:null,phaseRad:null};
  const shown=overviewCarrier(missing,80);
  assert.equal(shown.mode,'illustrative');
  assert.equal(shown.pulse.phaseRad,0);
  assert.ok(shown.pulse.frequencyHz!>0);
  assert.equal(carrierAt(missing,10),undefined);
});
