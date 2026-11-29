import path from 'node:path';
import {fileURLToPath} from 'node:url';

const project=path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const archive='d:/豆包/量子/quantum-control-platform';
const trees=new Set(['runs','imports','report_exports','science_compiles']);

// Old frozen snapshots record the distributed laboratory project's absolute
// paths. Only named data subtrees may be rebound, prior to any filesystem call.
// Standalone fixtures may instead specify their own explicit absolute root.
export function reportEvidencePath(value,projectRoot=project) {
  if(typeof value!=='string'||!value.trim())throw new Error('Missing report evidence path');
  const normalized=value.replaceAll('\\','/');
  const folded=normalized.toLowerCase();
  if(normalized.split('/').includes('..'))throw new Error('Invalid report evidence traversal');
  if(path.isAbsolute(value)){
    const local=path.relative(projectRoot,value);
    if(local!=='..'&&!local.startsWith('..'+path.sep)&&!path.isAbsolute(local))return value;
  }
  const historical=folded===archive||folded.startsWith(archive+'/');
  if(!historical&&(path.isAbsolute(value)||path.win32.isAbsolute(value)))return value;
  const parts=(historical?normalized.slice(archive.length+1):normalized).split('/');
  if(parts[0]?.toLowerCase()!=='data'||(parts.length>1&&!trees.has(parts[1].toLowerCase()))||
     parts.some(p=>!p||p==='.'||p==='..'||p.includes(':')||/[. ]$/.test(p))) {
    throw new Error('Invalid project-relative report evidence path');
  }
  return path.join(projectRoot,...parts);
}
