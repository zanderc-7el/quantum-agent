import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
const script=fileURLToPath(new URL('./validate_comparison_pptx.py',import.meta.url));
const python=process.env.QCAL_REPORT_PYTHON||process.env.RUNTIME_PYTHON||'python';
const result=spawnSync(python,['-B','-X','utf8',path.resolve(script),...process.argv.slice(2)],{
  stdio:'inherit',windowsHide:true,
});
if(result.error)throw result.error;
process.exitCode=result.status??1;
