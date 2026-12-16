import { useEffect, useId, useRef, useState } from 'react';
import { ChevronRight, Search, X } from 'lucide-react';
import type { Catalog } from '../types';
import { catalogManualMethods } from '../lib/manualExperimentDraft';
import { manualPairTests, type ManualPairTest } from '../lib/topologyTesting';
import { referenceCategories, referenceExperiments, referenceSubcategories } from '../lib/manualReferenceCatalog';
import { parseReferenceDraft } from '../lib/manualReferenceDraft';
import './manual-reference-editor.css';

type ProfileId = 'science-v3' | 'science-v3-irb' | 'science-shape-repeat5' | 'science-flux';
export type ManualTypeChoice =
  | { kind: 'reference'; name: string }
  | { kind: 'method'; id: string; label: string; templateName?: string }
  | { kind: 'pair'; id: ManualPairTest; label: string }
  | { kind: 'profile'; id: ProfileId; label: string };

const profiles: { id: ProfileId; label: string }[] = [
  { id: 'science-v3', label: '形状 / DRAG / SHELVE 实测' },
  { id: 'science-v3-irb', label: 'X/2 DRAG / 独立 IRB' },
  { id: 'science-shape-repeat5', label: '五脉冲形状标定与门验证' },
  { id: 'science-flux', label: '偏置扫描 / 工作点核查' },
];
const templates = referenceExperiments.filter(item => item.enabled);
const platformCategory = { id: 'platform', label: '平台方法' };

type Purpose = 'all' | 'local' | 'saved' | 'simulation';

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
};

function typeOptions(catalog: Catalog | undefined, includeProfiles: boolean): Option[] {
  const methods = catalogManualMethods(catalog);
  const methodLabel = catalog?.localSimulation ? '本机模拟' : '平台实测';
  const owners = catalog?.blueprint?.nodes ?? [];
  const options: Option[] = templates.map(item => {
    const owner = owners.find(node => 'source_function' in node && node.source_function === item.name);
    const method = owner && 'main_procedure_id' in owner ? methods.find(entry => entry.procedureId === owner.main_procedure_id) : undefined;
    const available = method?.capability === 'available';
    return {
      key: 'reference:' + item.name, methodId: method?.procedureId,
      category: item.category, subcategory: item.subcategory, title: item.name, templateName: item.name,
      description: item.description,
      keywords: [item.number, item.subcategoryLabel, method?.label, method?.procedureId].join(' '),
      status: available ? methodLabel + ' · ' + method.label : '本地草稿',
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
      keywords: ['常规方法', templateName].join(' '), status: method.capability === 'available' ? methodLabel : '当前执行器未接入',
      disabled: method.capability !== 'available',
    });
  }
  if (catalog?.localSimulation && catalog.simulationChip && catalog.simulationWiring) {
    for (const { id, label, description } of manualPairTests) {
      options.push({
        key: 'pair:' + id, category: 'platform', subcategory: 'pair', title: label,
        description, keywords: '双比特 耦合器 拓扑 ' + id, status: '本机模拟',
        choice: { kind: 'pair', id, label },
      });
    }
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

export default function ManualTypePicker({ catalog, includeProfiles, selection, onChoose, onClose }: {
  catalog?: Catalog; includeProfiles: boolean; selection?: ManualTypeChoice;
  onChoose(choice: ManualTypeChoice): void; onClose(): void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const options = typeOptions(catalog, includeProfiles);
  const sim = catalog?.localSimulation && includeProfiles;
  const [purpose, setPurpose] = useState<Purpose>(
    sim && (selection?.kind === 'method' || selection?.kind === 'pair') ? 'simulation' : 'all',
  );
  const simulations = purpose === 'simulation';
  const templatesOnly = purpose === 'local' || purpose === 'saved';
  const selected = options.find(item => (!simulations || item.category === 'platform') && matchesSelection(item, selection));
  const categories = [...referenceCategories];
  const subcategories = [...referenceSubcategories];
  if (options.some(item => item.category === 'platform')) {
    categories.unshift(platformCategory);
    if (!sim || simulations) {
      if (options.some(item => item.subcategory === 'standard')) subcategories.push({ id: 'standard', category: 'platform', label: '常规方法' });
      if (options.some(item => item.subcategory === 'pair')) subcategories.push({ id: 'pair', category: 'platform', label: '双比特与耦合器' });
    }
    if (includeProfiles && !simulations) subcategories.push({ id: 'profiles', category: 'platform', label: '专用配置' });
  }
  const defaultCategory = sim || options.some(item => item.subcategory === 'standard' && !item.disabled) ? 'platform' : referenceCategories[0].id;
  const [category, setCategory] = useState(selected?.category ?? defaultCategory);
  const subgroups = subcategories.filter(item => item.category === category);
  const [subcategory, setSubcategory] = useState<string | undefined>(selected?.subcategory ?? subgroups[0]?.id);
  const [query, setQuery] = useState('');
  const [saved] = useState(savedTemplates);
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const searching = words.length > 0 || purpose === 'saved';
  const seenMethods = new Set<string>();
  const visible = options.filter(item => {
    if (templatesOnly && item.category === 'platform') return false;
    if (simulations && (item.category !== 'platform' || item.choice.kind === 'profile')) return false;
    if (purpose === 'saved' && (!item.templateName || !saved.has(item.templateName))) return false;
    if (!searching) return item.category === category && item.subcategory === subcategory;
    const categoryName = categories.find(group => group.id === item.category)?.label;
    const text = [item.title, item.description, item.keywords, item.status, item.category, categoryName, item.subcategory].join(' ').toLowerCase();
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
        if (next === 'simulation' || (sim && next === 'all')) {
          setCategory('platform'); setSubcategory(next === 'simulation' ? 'standard' : 'profiles');
        } else if (next !== 'all' && category === 'platform') {
          const first = referenceCategories[0].id;
          setCategory(first); setSubcategory(referenceSubcategories.find(item => item.category === first)?.id);
        }
      }}>
        <option value="all">全部类型</option>{sim && <option value="simulation">本机模拟</option>}<option value="local">本地模板</option><option value="saved">已存草稿</option>
      </select></label>
    </div>
    <div className={searching ? 'mre-browser mre-results' : 'mre-browser'}>
      {!searching && <>
        <section aria-label="一级分类"><h3>一级分类</h3>{categories.filter(item => purpose === 'all' || (item.id === 'platform') === simulations).map(item =>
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
          onClick={() => onChoose(templatesOnly && item.templateName ? { kind: 'reference', name: item.templateName } : item.choice)}>
          <span><strong>{item.title}</strong>{item.description && <small>{item.description}</small>}
            <small>{purpose === 'saved' ? '恢复本地草稿' : purpose === 'local' ? '本地草稿' : item.status}</small>
            {purpose !== 'saved' && item.templateName && saved.has(item.templateName) && <small className="mre-saved">已存草稿</small>}
          </span></button>)}
        {!visible.length && <p>{purpose === 'saved' && !saved.size ? '尚无已保存的本地草稿。' : searching ? '没有匹配的实验。' : '此分类暂无启用的实验。'}</p>}
      </section>
    </div>
  </dialog>;
}
