import type { ReferenceExperiment } from './manualReferenceCatalog';
import type { ReferenceDraft } from './manualReferenceDraft';
import { expandSelection, pairLabel } from './manualTargetSession.ts';
import type { ManualTargets } from './manualTargetSession';

const targetLabels = {
  qubit: '量子比特',
  pair: '相连比特对',
  coupler: '耦合器',
  jpa: 'JPA（手填）',
  manual: '手填对象',
};

// CZ templates either store parameters under a coupler or have shared fields only.
const jointGateCategories = new Set(['ttg_acz_cal', 'CZ_parameters_optimizer', 'dynamic_phase', 'two_qubit_gate_benchmark']);

export function referenceTargetKind(template: ReferenceExperiment): keyof typeof targetLabels {
  const scopes = template.groups.map(group => group.scope);
  if (scopes.includes(2)) return 'jpa';
  if (scopes.includes(4)) return 'qubit';
  if (jointGateCategories.has(template.subcategory)) return 'pair';
  if (scopes.includes(5)) return 'coupler';
  if (scopes.every(scope => scope === 1) && ['qubit', 'readout'].includes(template.category)) return 'qubit';
  return 'manual';
}

export function referenceTargetLabel(template: ReferenceExperiment): string {
  return targetLabels[referenceTargetKind(template)];
}

export interface ReferenceTargetMatch {
  scope: number;
  names: string[];
  warning?: string;
}

export function matchReferenceTargets(
  template: ReferenceExperiment, targets?: ManualTargets,
): ReferenceTargetMatch | undefined {
  if (!targets || !(targets.qubits.length || targets.pairs.length)) return;
  const kind = referenceTargetKind(template);
  if (kind === 'jpa' || kind === 'manual') return;

  // Scope 0 is the legacy draft object list for templates with only global fields.
  const scope = template.groups.find(group => group.scope !== 1)?.scope ?? 0;
  const { pairs } = targets;
  if (kind === 'qubit') {
    return { scope, names: expandSelection(targets).qubits };
  }

  // In an example draft only the endpoint label identifies a row. Neither the
  // design edge ID nor the C glyph is a physical coupler ID.
  const missing = pairs.filter(pair => !pair.coupler && !pair.previewCoupler);
  const names = scope === 5
    ? pairs.flatMap(pair => pair.previewCoupler ? [pairLabel(pair)] : pair.coupler ? [pair.coupler] : [])
    : pairs.map(pairLabel);
  let warning: string | undefined;
  if (!pairs.length) {
    warning = kind === 'pair' ? '请在拓扑上选择相连的比特对。' : '请在拓扑上选择耦合器。';
  } else if (missing.length) {
    warning = missing.map(pairLabel).join('、') + ' 未指定耦合器，请选择或核实物理编号。';
  }
  if (pairs.some(pair => pair.previewCoupler)) {
    warning = '示例中的 C 未映射到物理耦合器，按两端比特区分。' + (warning ?? '');
  }
  return { scope, names: [...new Set(names)], warning };
}

/** Only the visible target list changes. Keep inactive parameter rows for later reuse. */
export function projectReferenceDraft(
  template: ReferenceExperiment, input: ReferenceDraft, targets?: ManualTargets,
): { draft: ReferenceDraft; match?: ReferenceTargetMatch } {
  const match = matchReferenceTargets(template, targets);
  if (!match) {
    // An explicit clear must not reselect a previous topology snapshot from disk.
    if (targets && input.sessionTargets) return { draft: { ...input, targets: {}, sessionTargets: undefined } };
    return { draft: input };
  }
  // Missing a mapping? Manual names stay draft-only and belong to this selection alone.
  const manual = !match.names.length && JSON.stringify(input.sessionTargets) === JSON.stringify(targets);
  const names = manual ? input.targets[match.scope] ?? [] : match.names;
  return { match, draft: { ...input, targets: { [match.scope]: names }, sessionTargets: targets } };
}
