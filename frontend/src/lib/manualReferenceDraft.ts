import type { ReferenceExperiment, ReferenceField } from './manualReferenceCatalog';

export interface ReferenceDraft {
  experimentId: number;
  name: string;
  targets: Record<number, string[]>;
  values: Record<string, Record<number, string>>;
}

export function newReferenceDraft(template: ReferenceExperiment): ReferenceDraft {
  return { experimentId: template.id, name: template.name, targets: {}, values: {} };
}

const rowKey = (scope: number, target: string) => JSON.stringify([scope, target]);

export function referenceValue(draft: ReferenceDraft, scope: number, target: string, field: ReferenceField) {
  return draft.values[rowKey(scope, target)]?.[field.id] ?? field.defaultValue ?? '';
}

export function setReferenceValue(draft: ReferenceDraft, scope: number, target: string, id: number, value: string): ReferenceDraft {
  const key = rowKey(scope, target);
  return { ...draft, values: { ...draft.values, [key]: { ...draft.values[key], [id]: value } } };
}

export function removeReferenceTarget(draft: ReferenceDraft, scope: number, target: string): ReferenceDraft {
  const values = { ...draft.values };
  delete values[rowKey(scope, target)];
  return { ...draft, values, targets: { ...draft.targets, [scope]: (draft.targets[scope] ?? []).filter(name => name !== target) } };
}

export function referenceDraftIssue(template: ReferenceExperiment, draft: ReferenceDraft): string | undefined {
  if (!/^[A-Za-z0-9_]{1,50}$/.test(draft.name)) return '实验名称限 1–50 个英文字母、数字或下划线。';

  for (const group of template.groups) {
    const targets = group.scope === 1 ? [''] : draft.targets[group.scope];
    if (!targets?.length) return `请添加${group.name}对象。`;
    for (const target of targets) {
      function visit(fields: ReferenceField[]): string | undefined {
        for (const field of fields) {
          const value = referenceValue(draft, group.scope, target, field);
          if (field.kind !== 'group') {
            const label = [group.name, target, field.label].filter(Boolean).join(' / ');
            if (!value.trim() && field.defaultValue !== null) return `${label} 需要填写。`;
            if (value && field.kind === 'integer' && !Number.isSafeInteger(Number(value))) return `${label} 需要填写整数。`;
            if (value && field.kind === 'number' && !Number.isFinite(Number(value))) return `${label} 需要填写数值。`;
            if (value && field.kind === 'select' && !field.options?.includes(value)) return `${label} 需要选择模板提供的选项。`;
            if (value && field.kind === 'boolean' && !['true', 'false'].includes(value)) return `${label} 需要选择是或否。`;
          }
          if (field.children && (field.kind === 'group' || (field.conditional && value === 'true'))) {
            const issue = visit(field.children);
            if (issue) return issue;
          }
        }
      }
      const issue = visit(group.fields);
      if (issue) return issue;
    }
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

export function parseReferenceDraft(raw: string | null, template: ReferenceExperiment): ReferenceDraft | undefined {
  if (!raw) return;
  try {
    const data: unknown = JSON.parse(raw);
    if (!isRecord(data) || data.experimentId !== template.id || typeof data.name !== 'string' ||
        !isRecord(data.targets) || !isRecord(data.values)) return;
    if (!Object.values(data.targets).every(names => Array.isArray(names) && names.every(name => typeof name === 'string'))) return;
    if (!Object.values(data.values).every(row => isRecord(row) && Object.values(row).every(value => typeof value === 'string'))) return;
    return data as unknown as ReferenceDraft;
  } catch {
    return;
  }
}
