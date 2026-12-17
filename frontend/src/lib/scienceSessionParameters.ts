import type {ScienceExecutionMethod} from '../types.ts';
import type {WorkspaceGateway} from './workspaceGateway.ts';
import {scienceMethodForValues, scienceParameterValues} from './scienceExecutionDraft.ts';

export interface ScienceManualSession {
  key: string;
  qubits: string[];
  chipVersionId: string;
  deploymentVersionId: string;
}

export interface ScienceSessionParameters {
  procedureId: string;
  edits: Map<string, Record<string, string>>;
}

// Keep explicit edits only for the lifetime of the workspace gateway. Evidence,
// inherited gate values and hardware permissions must be reloaded.
const sessions = new WeakMap<WorkspaceGateway, Map<string, ScienceSessionParameters>>();

export function scienceSessionParameters(api: WorkspaceGateway, sessionKey: string, catalogPath: string, adapterHash?: string) {
  let settings = sessions.get(api);
  if (!settings) {
    settings = new Map();
    sessions.set(api, settings);
  }
  // The catalog path binds the exact profile, published versions and single resource.
  const key = JSON.stringify([sessionKey, catalogPath, adapterHash]);
  let entry = settings.get(key);
  if (!entry) {
    entry = {procedureId: '', edits: new Map()};
    settings.set(key, entry);
  }
  return entry;
}

export function scienceSessionValues(method: ScienceExecutionMethod, settings?: ScienceSessionParameters) {
  const edits = settings?.edits.get(method.procedureId);
  if (!edits) return scienceParameterValues(method);
  const active = scienceMethodForValues(method, edits);
  const defaults = scienceParameterValues(edits.drag_mode
    ? {...active, parameterDefaults: {...active.parameterDefaults, drag_mode: edits.drag_mode}}
    : active);
  // Only restore fields offered by this freshly loaded method and DRAG mode.
  return Object.fromEntries(Object.entries(defaults).map(([key, value]) => [key, edits[key] ?? value]));
}
