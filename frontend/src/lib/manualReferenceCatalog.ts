import snapshot from '../assets/manualReferenceCatalog.json' with { type: 'json' };

export interface ReferenceField {
  id: number;
  key: string;
  label: string;
  kind: 'group' | 'text' | 'integer' | 'boolean' | 'number' | 'select' | 'list';
  defaultValue: string | null;
  unit?: string;
  options?: string[];
  children?: ReferenceField[];
  conditional?: boolean;
}

export interface ReferenceGroup {
  id: number;
  name: string;
  scope: number;
  fields: ReferenceField[];
}

export interface ReferenceExperiment {
  id: number;
  name: string;
  number: string;
  description: string;
  enabled: boolean;
  category: string;
  subcategory: string;
  subcategoryLabel: string;
  groups: ReferenceGroup[];
  unboundFieldCount: number;
  orphanFieldCount: number;
}

export const referenceCategories = snapshot.categories;
export const referenceSubcategories = snapshot.subcategories;
export const referenceExperiments = snapshot.experiments as ReferenceExperiment[];

export function findReferenceExperiment(name: string) {
  return referenceExperiments.find(experiment => experiment.name === name);
}

export function filterReferenceExperiments({
  category, subcategory, query = '', enabledOnly = false,
}: { category?: string; subcategory?: string; query?: string; enabledOnly?: boolean } = {}) {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return referenceExperiments.filter(experiment => {
    if (enabledOnly && !experiment.enabled) return false;
    if (category && experiment.category !== category) return false;
    if (subcategory && experiment.subcategory !== subcategory) return false;
    const categoryLabel = referenceCategories.find(item => item.id === experiment.category)?.label;
    const text = [experiment.name, experiment.number, experiment.description, experiment.category, categoryLabel,
      experiment.subcategory, experiment.subcategoryLabel].join(' ').toLowerCase();
    return words.every(word => text.includes(word));
  });
}
