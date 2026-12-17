import { useEffect, useId, useRef, useState } from 'react';
import { ChevronRight, Search, X } from 'lucide-react';
import type { Catalog } from '../types';
import { catalogManualMethods } from '../lib/manualExperimentDraft';
import { referenceCategories, referenceExperiments, referenceSubcategories } from '../lib/manualReferenceCatalog';
import { referenceTargetKind, referenceTargetLabel } from '../lib/manualReferenceTargets';
import type { ManualTargets } from '../lib/manualTargetSession';
import { parseReferenceDraft } from '../lib/manualReferenceDraft';
import './manual-reference-editor.css';

type ProfileId = 'science-v3' | 'science-v3-irb' | 'science-shape-repeat5' | 'science-flux';
export type ManualTypeChoice =
  | { kind: 'reference'; name: string }
  | { kind: 'method'; id: string; label: string; templateName?: string }
  | { kind: 'profile'; id: ProfileId; label: string };

const profiles: { id: ProfileId; label: string }[] = [
  { id: 'science-v3', label: '形状 / DRAG / SHELVE 实测' },
  { id: 'science-v3-irb', label: 'X/2 DRAG / 独立 IRB' },
  { id: 'science-shape-repeat5', label: '五脉冲形状标定与门验证' },
  { id: 'science-flux', label: '偏置扫描 / 工作点核查' },
];
const templates = referenceExperiments.filter(item => item.enabled);
const platformCategory = { id: 'platform', label: '平台方法' };

type Purpose = 'all' | 'local' | 'saved';

type Option = {
  key: string;
  methodId?: string;
  choice: ManualTypeChoice;
  category: string;
  subcategory: string;
  title: string;
  description: string;
  status: string;
  keywords: string;
  templateName?: string;
  disabled?: boolean;
  targetKind?: ReturnType<typeof referenceTargetKind>;
};

function typeOptions(catalog: Catalog | undefined, includeProfiles: boolean): Option[] {
  const methods = catalogManualMethods(catalog);
  const owners = catalog?.blueprint?.nodes ?? [];
  const options: Option[] = templates.map(item => {
    const owner = owners.find(node => 'source_function' in node && node.source_function === item.name);
    const targetKind = referenceTargetKind(item);
    // The platform graph accepts only single-qubit inputs, even for an exact name match.
    const method = targetKind === 'qubit' && owner && 'main_procedure_id' in owner ? methods.find(entry => entry.procedureId === owner.main_procedure_id) : undefined;
    const available = method?.capability === 'available';
    return {
      key: 'reference:' + item.name, methodId: method?.procedureId,
      category: item.category, subcategory: item.subcategory, title: item.name, templateName: item.name,
      description: item.description, targetKind,
      keywords: [item.number, item.subcategoryLabel, method?.label, method?.procedureId, referenceTargetLabel(item),
        item.name === 'ReadoutFreqCouplerBias' ? '耦合器偏置扫描' : '', targetKind === 'pair' ? '双比特门 CZ 标定' : ''].join(' '),
      status: available ? '平台实测 · ' + method.label : '本地草稿',
      choice: available ? { kind: 'method', id: method.procedureId, label: method.label, templateName: item.name }
        : { kind: 'reference', name: item.name },
    };
  });
  for (const method of methods) {
    const templateName = options.find(item => item.category !== 'platform' && item.methodId === method.procedureId)?.templateName;
    options.push({
      key: 'method:' + method.procedureId, methodId: method.procedureId, templateName,
      choice: { kind: 'method', id: method.procedureId, label: method.label, ...(templateName && { templateName }) },
      category: 'platform', subcategory: 'standard', title: method.label, description: method.procedureId,
      keywords: ['常规方法', templateName].join(' '), status: method.capability === 'available' ? '平台实测' : '当前执行器未接入',
      disabled: method.capability !== 'available',
    });
  }
  if (includeProfiles) {
    for (const profile of profiles) options.push({
      key: 'profile:' + profile.id, category: 'platform', subcategory: 'profiles', title: profile.label, description: '',
      keywords: profile.id, status: '专用配置', choice: { kind: 'profile', ...profile },
    });
  }
  return options;
}

function savedTemplates(): Set<string> {
  const saved = new Set<string>();
  try {
    for (const item of templates) {
      if (parseReferenceDraft(localStorage.getItem('qcal.manualReference.v1::' + item.id), item)) saved.add(item.name);
    }
  } catch { /* The picker remains usable without browser storage. */ }
  return saved;
}

function matchesSelection(option: Option, selection?: ManualTypeChoice) {
  if (selection?.kind === 'reference') return option.templateName === selection.name;
  return selection && option.choice.kind !== 'reference'
    && option.choice.kind === selection.kind && option.choice.id === selection.id;
}

function targetHint(item: Option, targets: ManualTargets) {
  switch (item.targetKind) {
    case 'jpa': return '手填 JPA';
    case 'manual': return '手填对象';
    case 'pair': return targets.pairs.length ? `${targets.pairs.length} 组相连比特对` : '需选相连比特对';
    case 'coupler': {
      const count = targets.pairs.filter(p => p.coupler).length;
      return count ? `${count} 个耦合器` : '需选已映射的耦合器';
    }
    default:
      if (item.choice.kind === 'profile') return '单次 1 个比特';
      return targets.qubits.length ? `${targets.qubits.length} 个比特` : '需选比特';
  }
}

export default function ManualTypePicker({ catalog, includeProfiles, selection, targets, onChoose, onClose }: {
  targets?: ManualTargets; catalog?: Catalog; includeProfiles: boolean; selection?: ManualTypeChoice;
  onChoose(choice: ManualTypeChoice): void; onClose(): void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const options = typeOptions(catalog, includeProfiles);
  const selected = options.find(item => matchesSelection(item, selection));
  const categories = [...referenceCategories];
  const subcategories = [...referenceSubcategories];
  if (options.some(item => item.category === 'platform')) {
    categories.unshift(platformCategory);
    if (options.some(item => item.subcategory === 'standard')) subcategories.push({ id: 'standard', category: 'platform', label: '常规方法' });
    if (includeProfiles) subcategories.push({ id: 'profiles', category: 'platform', label: '专用配置' });
  }
  const defaultCategory = options.some(item => item.subcategory === 'standard' && !item.disabled) ? 'platform' : referenceCategories[0].id;
  const [category, setCategory] = useState(selected?.category ?? defaultCategory);
  const subgroups = subcategories.filter(item => item.category === category);
  const [subcategory, setSubcategory] = useState<string | undefined>(selected?.subcategory ?? subgroups[0]?.id);
  const [query, setQuery] = useState('');
  const [purpose, setPurpose] = useState<Purpose>('all');
  const [saved] = useState(savedTemplates);
  const words = query.trim().normalize('NFKC').toLowerCase().split(/\s+/).filter(Boolean);
  const searching = words.length > 0 || purpose === 'saved';
  const seenMethods = new Set<string>();
  const visible = options.filter(item => {
    if (purpose !== 'all' && item.category === 'platform') return false;
    if (purpose === 'saved' && (!item.templateName || !saved.has(item.templateName))) return false;
    if (!searching) return item.category === category && item.subcategory === subcategory;
    const categoryName = categories.find(group => group.id === item.category)?.label;
    const text = [item.title, item.description, item.keywords, item.status, item.category, categoryName, item.subcategory].join(' ').normalize('NFKC').toLowerCase();
    if (!words.every(word => text.includes(word))) return false;
    if (purpose === 'all' && item.methodId) {
      if (seenMethods.has(item.methodId)) return false;
      seenMethods.add(item.methodId);
    }
    return true;
  });

  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className="mre-picker" aria-labelledby={title} onClose={onClose}
    onClick={event => {
      if (event.target !== event.currentTarget) return;
      const bounds = event.currentTarget.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.current?.close();
    }}>
    <header><h2 id={title}>选择实验类型</h2><button type="button" aria-label="关闭实验类型选择" onClick={() => dialog.current?.close()}><X size={18}/></button></header>
    <div className="mre-filters">
      <label className="mre-query"><Search size={16}/><input autoFocus aria-label="搜索实验类型" type="search" placeholder="搜索名称、编号或用途" value={query} onChange={e => setQuery(e.target.value)}/></label>
      <label>用途<select aria-label="实验类型用途" value={purpose} onChange={e => {
        const next = e.target.value as Purpose;
        setPurpose(next);
        if (next !== 'all' && category === 'platform') {
          const first = referenceCategories[0].id;
          setCategory(first); setSubcategory(referenceSubcategories.find(item => item.category === first)?.id);
        }
      }}>
        <option value="all">全部类型</option><option value="local">本地模板</option><option value="saved">已存草稿</option>
      </select></label>
    </div>
    <div className={searching ? 'mre-browser mre-results' : 'mre-browser'}>
      {!searching && <>
        <section aria-label="一级分类"><h3>一级分类</h3>{categories.filter(item => purpose === 'all' || item.id !== 'platform').map(item =>
          <button type="button" key={item.id} aria-pressed={category === item.id} onClick={() => {
            setCategory(item.id); setSubcategory(subcategories.find(child => child.category === item.id)?.id);
          }}><span><strong>{item.label}</strong>{item.id !== 'platform' && <small>{item.id}</small>}</span><ChevronRight size={14}/></button>)}</section>
        <section aria-label="二级分类"><h3>二级分类</h3>{subgroups.map(item =>
          <button type="button" key={item.id} aria-pressed={subcategory === item.id} onClick={() => setSubcategory(item.id)}>
            <span><strong>{item.label || item.id}</strong>{category !== 'platform' && item.label && <small>{item.id}</small>}</span><ChevronRight size={14}/></button>)}</section>
      </>}
      <section aria-label="可选实验"><h3>{searching ? '搜索结果' : '实验类型'} · {visible.length}</h3>
        {visible.map(item => <button type="button" key={item.key}
          disabled={item.disabled} title={item.title} aria-pressed={matchesSelection(item, selection) || false}
          onClick={() => onChoose(purpose !== 'all' && item.templateName ? { kind: 'reference', name: item.templateName } : item.choice)}>
          <span><strong>{item.title}</strong>{item.description && <small>{item.description}</small>}
            <small>{purpose === 'saved' ? '恢复本地草稿' : purpose === 'local' ? '本地草稿' : item.status}</small>
            {targets && <small>{targetHint(item, targets)}</small>}
            {purpose !== 'saved' && item.templateName && saved.has(item.templateName) && <small className="mre-saved">已存草稿</small>}
          </span></button>)}
        {!visible.length && <p>{purpose === 'saved' && !saved.size ? '尚无已保存的本地草稿。' : searching ? '没有匹配的实验。' : '此分类暂无启用的实验。'}</p>}
      </section>
    </div>
  </dialog>;
}
