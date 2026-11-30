// Observation helpers: bounded previews for model context and id lookup.
import {record} from '../validation.mjs';
function modelObservation(result){
  if(JSON.stringify(result).length<=16000)return result;
  let budget=10000;
  while(true){
    let remaining=budget;
    const visit=(value,depth=0)=>{
      if(remaining<40||depth>12)return '[truncated]';
      if(typeof value==='string'){const output=value.slice(0,Math.min(remaining,4000));remaining-=output.length+4;return output;}
      if(Array.isArray(value)){const out=[];for(const row of value){if(remaining<80)break;remaining-=12;out.push(visit(row,depth+1));}return out;}
      if(record(value)){const out={};for(const [key,item] of Object.entries(value)){if(remaining<80)break;remaining-=key.length+8;out[key]=visit(item,depth+1);}return out;}
      remaining-=20;return value;
    };
    const bounded={...visit(result),truncated:true};
    if(JSON.stringify(bounded).length<=16000)return bounded;
    budget=Math.floor(budget/2);
  }
}
// Depth-first lookup of an observation by any of its identifiers.
function findObservation(value, id) {
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findObservation(item, id);
      if (found) return found;
    }
  } else if (record(value)) {
    if ([value.id, value.artifactId, value.evidenceId, value.attemptId].includes(id)) return value;
    for (const item of Object.values(value)) {
      const found = findObservation(item, id);
      if (found) return found;
    }
  }
  return null;
}

export {modelObservation, findObservation};
