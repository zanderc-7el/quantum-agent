import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { buildSync } from "esbuild";
import * as React from "react";

const bundle = buildSync({
  entryPoints: [fileURLToPath(new URL("../src/components/PublicationCalculation.tsx", import.meta.url))],
  bundle: true, write: false, platform: "node", format: "cjs", packages: "external", loader: { ".css": "empty" },
}).outputFiles[0].text;
const curve = { id: "test-ramsey", x: [0,1], calculation: { available: true } };
const catalog = { sources: [] };

function renderer() {
  const slots: any[] = [];
  const effects: (() => void)[] = [];
  let cursor = 0;
  const hooks = {
    ...React,
    useState(initial: unknown) {
      const i = cursor++;
      slots[i] ??= { value: initial };
      return [slots[i].value, (v: unknown) => { slots[i].value = typeof v === "function" ? v(slots[i].value) : v; }];
    },
    useRef(value: unknown) { return slots[cursor++] ??= { current: value }; },
    useCallback(fn: unknown, deps: unknown[]) {
      const i = cursor++;
      if (!slots[i] || deps.some((d, n) => d !== slots[i].deps[n])) slots[i] = { fn, deps };
      return slots[i].fn;
    },
    useEffect(fn: () => unknown, deps: unknown[]) {
      const i = cursor++;
      if (!slots[i] || deps.some((d, n) => d !== slots[i].deps[n])) {
        slots[i]?.cleanup?.();
        slots[i] = { deps };
        effects.push(() => { slots[i].cleanup = fn(); });
      }
    },
  };
  const module = { exports: {} as any }, require = createRequire(import.meta.url);
  new Function("require", "module", "exports", bundle)((id: string) => id === "react" ? hooks : require(id), module, module.exports);
  return {
    render(props: any) {
      cursor = 0;
      const node = module.exports.default(props);
      while (effects.length) effects.shift()!();
      return node;
    },
    close() { slots.forEach(slot => slot.cleanup?.()); },
  };
}
function buttons(node: any): any[] {
  if (!node || typeof node !== "object" || !node.props) return [];
  if (node.type === "button") return [node.props];
  return [node.props.children].flat(Infinity).flatMap(buttons);
}
const wait = () => new Promise(resolve => setImmediate(resolve));

test("a paper simulation is explicit; the second submission immediately clears the previous fit and ignores duplicate clicks", async () => {
  const view = renderer(), results: any[] = [], requests: any[] = [], reads: string[] = [];
  let reply!: (r: any) => void;
  const props = { curve, catalog, onResult: (v: any) => results.push(v), gateway: {
    write: (url: string, body: any) => {
      requests.push([url, body.operationId]);
      return new Promise(resolve => { reply = resolve; });
    },
    get: async (url: string) => { reads.push(url); return { curveId: curve.id, id: "run-1", status: "completed", steps: [], result: curve }; },
  } };
  const open = view.render(props);
  assert.deepEqual([requests.length, reads.length, results.length], [0,0,0]);
  const button = buttons(open)[0];
  assert.equal(button.children, "模拟");
  const first = button.onClick();
  await button.onClick();
  assert.equal(requests.length, 1);
  reply({curveId: curve.id, id:"run-1", status:"queued", steps:[]});
  await first;
  view.render(props);
  await wait();
  const complete = view.render(props);
  assert.deepEqual(reads, ["/science/qutip/publications/calculations/run-1"]);
  assert.deepEqual(results, [undefined, curve]);
  assert.equal(buttons(complete)[0].children,"重新模拟");
  const second = buttons(complete)[0].onClick();
  assert.equal(results.at(-1), undefined);
  assert.equal(view.render(props).props["data-run-status"], "submitting");
  assert.notEqual(requests[0][1],requests[1][1]);
  reply({curveId:curve.id, id:"run-2", status:"failed", steps:[], error:"求解失败"});
  await second;
  assert.equal(view.render(props).props["data-run-status"], "failed");
  assert.equal(results.at(-1), undefined);
  view.close();
});

test("changing curves discards a late simulation and re-opening does not restore its prediction", async () => {
  const oldView=renderer(), results:any[]=[];
  let finish!: (r:any) => void;
  const props={curve,catalog,onResult:(r:any)=>results.push(r),gateway:{
    get:async()=>assert.fail("no automatic lookup or solver call"),
    write:()=>new Promise(resolve=>{finish=resolve;}),
  }};
  const pending = buttons(oldView.render(props))[0].onClick();
  oldView.close();
  finish({curveId:curve.id,id:"late",status:"completed",result:curve,steps:[]});
  await pending;
  const fresh=renderer(), idle=fresh.render(props);
  assert.equal(idle.props["data-run-status"],"idle");
  assert.deepEqual(results,[undefined]);
  fresh.close();
});

test("device fallback requires matching registered calibration and verification sources", () => {
  const view=renderer(), method="sq_spectroscopy";
  const sources=[{stage:"measure",procedureId:method}];
  const reference={...curve, calculation:{available:false,device:{scope:"reference_only",procedureId:method,sources}}};
  let clicked=0;
  const props={curve:reference,catalog,gateway:{},nativeSimulation:{target:"八号机 Q11",procedureId:method,run:()=>clicked++,busy:false,error:""}};
  assert.equal(buttons(view.render(props)).length,0);
  sources.push({stage:"verify",procedureId:method});
  const action=buttons(view.render(props))[0];
  assert.equal(action.children,"用八号机 Q11 模拟");
  action.onClick();
  assert.equal(clicked,1);
  assert.equal(buttons(view.render({...props,nativeSimulation:{...props.nativeSimulation,procedureId:"sq_t1"}})).length,0);
  view.close();
});
