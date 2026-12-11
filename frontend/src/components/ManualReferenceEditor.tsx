import { useEffect, useId, useRef, useState } from 'react';
import { BookOpen, ChevronRight, FolderOpen, Save, Search, X } from 'lucide-react';
import {
  filterReferenceExperiments, referenceCategories, referenceExperiments, referenceSubcategories,
} from '../lib/manualReferenceCatalog';
import type { ReferenceExperiment, ReferenceField } from '../lib/manualReferenceCatalog';
import {
  newReferenceDraft, parseReferenceDraft, referenceDraftIssue, referenceValue, removeReferenceTarget, setReferenceValue,
} from '../lib/manualReferenceDraft';
import type { ReferenceDraft } from '../lib/manualReferenceDraft';
import './manual-reference-editor.css';

const enabledTemplates = referenceExperiments.filter(item => item.enabled);
const scopeNames: Record<number, string> = { 0: '实验对象', 2: 'JPA', 3: '比特组', 4: '量子比特', 5: '耦合器' };

function ReferencePicker({ initialCategory, selected, saved, onChoose, onClose }: {
  initialCategory: string; selected?: ReferenceExperiment; saved: Set<number>;
  onChoose(item: ReferenceExperiment): boolean; onClose(): void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [category, setCategory] = useState(initialCategory);
  const [subcategory, setSubcategory] = useState(selected?.category === initialCategory ? selected.subcategory : referenceSubcategories.find(item => item.category === initialCategory)?.id);
  const [query, setQuery] = useState('');
  const [savedOnly, setSavedOnly] = useState(false);
  const searching = !!query.trim() || savedOnly;
  const subgroups = referenceSubcategories.filter(item => item.category === category);
  const leaves = filterReferenceExperiments({ enabledOnly: true, ...(searching ? { query } : { category, subcategory }) })
    .filter(item => !savedOnly || saved.has(item.id));
  useEffect(() => { dialog.current?.showModal(); }, []);

  return <dialog ref={dialog} className="mre-picker" aria-labelledby={title} onClose={onClose}
    onClick={event => {
      if (event.target !== event.currentTarget) return;
      const bounds = event.currentTarget.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.current?.close();
    }}>
    <header><h2 id={title}>选择实验类型</h2><button type="button" aria-label="关闭实验类型选择" onClick={() => dialog.current?.close()}><X size={18}/></button></header>
    <div className="mre-filters"><label className="mre-query"><Search size={16}/><input aria-label="搜索实验类型" type="search" placeholder="搜索实验名称、编号或用途" value={query} onChange={e => setQuery(e.target.value)} /></label>
      {saved.size > 0 && <label><input type="checkbox" checked={savedOnly} onChange={e => setSavedOnly(e.target.checked)} /> 已存草稿</label>}</div>
    <div className={searching ? 'mre-browser mre-results' : 'mre-browser'}>
      {!searching && <>
        <section aria-label="一级分类"><h3>一级分类</h3>{referenceCategories.map(item =>
          <button type="button" key={item.id} aria-pressed={category === item.id} onClick={() => {
            setCategory(item.id); setSubcategory(referenceSubcategories.find(child => child.category === item.id)?.id);
          }}><span><strong>{item.label}</strong><small>{item.id}</small></span><ChevronRight size={14}/></button>)}</section>
        <section aria-label="二级分类"><h3>二级分类</h3>{subgroups.map(item =>
          <button type="button" key={item.id} aria-pressed={subcategory === item.id} onClick={() => setSubcategory(item.id)}>
            <span><strong>{item.label || item.id}</strong>{item.label && <small>{item.id}</small>}</span><ChevronRight size={14}/></button>)}</section>
      </>}
      <section aria-label="可选实验"><h3>{searching ? '搜索结果' : '实验类型'} · {leaves.length}</h3>{leaves.map(item =>
        <button type="button" key={item.id} title={item.name} aria-pressed={selected?.id === item.id} onClick={() => { if (onChoose(item)) dialog.current?.close(); }}>
          <span><strong>{item.name}</strong><small>{item.description}</small>{saved.has(item.id) && <small className="mre-saved">已存草稿</small>}</span></button>)}
        {!leaves.length && <p>{searching ? '没有匹配的实验。' : '此分类暂无启用的实验。'}</p>}</section>
    </div>
  </dialog>;
}

function Fields({ fields, draft, scope, target, update }: {
  fields: ReferenceField[]; draft: ReferenceDraft; scope: number; target: string; update(id: number, value: string): void;
}) {
  return <div className="mre-fields">{fields.map(field => {
    const value = referenceValue(draft, scope, target, field);
    const children = field.children && (field.kind === 'group' || (field.conditional && value === 'true'))
      && <Fields fields={field.children} draft={draft} scope={scope} target={target} update={update}/>;
    if (field.kind === 'group') return <fieldset className="mre-subgroup" key={field.id}><legend>{field.label}</legend>{children}</fieldset>;
    const options = field.kind === 'boolean' ? ['true', 'false'] : field.options;
    const numeric = field.kind === 'integer' || field.kind === 'number';
    return <div key={field.id} className={children ? 'mre-dependent' : undefined}>
      <label className="mre-field"><span>{field.label}{field.unit && ' (' + field.unit + ')'}</span>
        {options ? <select value={value} onChange={e => update(field.id, e.target.value)}>
          {field.defaultValue === null && <option value="">请选择</option>}
          {options.map(option => <option key={option} value={option}>{field.kind === 'boolean' ? (option === 'true' ? '是' : '否') : option}</option>)}
        </select> : <input type={numeric ? 'number' : 'text'} step={numeric ? (field.kind === 'integer' ? 1 : 'any') : undefined}
          placeholder={field.kind === 'list' ? '多项用英文逗号分隔' : undefined} value={value} onChange={e => update(field.id, e.target.value)} />}
        {field.key && <small>{field.key}</small>}
      </label>{children}
    </div>;
  })}</div>;
}

function TargetEditor({ scope, targets, selected, onSelect, onAdd, onRemove }: {
  scope: number; targets: string[]; selected: string;
  onSelect(name: string): void; onAdd(name: string): void; onRemove(name: string): void;
}) {
  const [name, setName] = useState('');
  const label = scopeNames[scope] ?? '对象';
  const example = scope === 5 ? 'C39_38' : scope === 3 ? 'QGroup1' : scope === 2 ? '输入 JPA 名称' : 'Q11';
  return <div className="mre-targets">
    <form onSubmit={e => { e.preventDefault(); if (name.trim()) { onAdd(name.trim()); setName(''); } }}>
      <label><span>{label}名称</span><input maxLength={80} value={name} placeholder={example} onChange={e => setName(e.target.value)}/></label>
      <button type="submit" className="secondary" disabled={!name.trim()}>添加对象</button>
    </form>
    {targets.length > 0 && <div className="mre-target-list" role="group" aria-label={`${label}列表`}>
      {targets.map(target => <button key={target} type="button" aria-pressed={selected === target} onClick={() => onSelect(target)}>{target}</button>)}
      <button type="button" className="mre-remove" onClick={() => onRemove(selected)} aria-label={`移除对象 ${selected}`}>移除当前对象</button>
    </div>}
  </div>;
}

export interface ManualReferenceEditorProps {
  projectId?: string;
  onOpenReplay?(experimentType: 'ReadoutFreqDip' | 'ReadoutFreqMulti'): void;
  platformMethodFor?(templateName: string): { label: string; open(): void } | undefined;
}

export default function ManualReferenceEditor({ projectId, onOpenReplay, platformMethodFor }: ManualReferenceEditorProps) {
  const prefix = `qcal.manualReference.v1:${encodeURIComponent(projectId ?? '')}:`;
  const restore = (item: ReferenceExperiment) => {
    try { return parseReferenceDraft(localStorage.getItem(prefix + item.id), item); } catch { return undefined; }
  };
  const [draft, setDraft] = useState<ReferenceDraft | undefined>(() => {
    try {
      const lastId = Number(localStorage.getItem(prefix + 'last'));
      const last = enabledTemplates.find(item => item.id === lastId);
      return last && restore(last);
    } catch { return undefined; }
  });
  const [saved, setSaved] = useState(() => new Set(enabledTemplates.filter(item => !!restore(item)).map(item => item.id)));
  const [dirty, setDirty] = useState(false);
  const [notice, setNotice] = useState('');
  const [issue, setIssue] = useState('');
  const [pickerCategory, setPickerCategory] = useState<string>();
  const [selectedTargets, setSelectedTargets] = useState<Record<number, string>>({});
  const template = enabledTemplates.find(item => item.id === draft?.experimentId);
  const platformMethod = template && platformMethodFor?.(template.name);
  const replayType = template?.name === 'ReadoutFreqMulti' || template?.name === 'ReadoutFreqDip' ? template.name : undefined;

  function change(next: ReferenceDraft) {
    setDraft(next); setDirty(true); setNotice(''); setIssue('');
  }
  function choose(item: ReferenceExperiment) {
    if (item.id === template?.id) return true;
    if (dirty && !window.confirm('切换实验类型会放弃当前未保存的修改。确定切换？')) return false;
    const stored = restore(item);
    setDraft(stored ?? newReferenceDraft(item)); setDirty(false); setIssue('');
    setNotice(stored ? '已恢复本地草稿。' : ''); setSelectedTargets({});
    return true;
  }
  function save() {
    if (!draft || !template) return;
    const problem = referenceDraftIssue(template, draft);
    if (problem) { setIssue(problem); setNotice(''); return; }
    try {
      localStorage.setItem(prefix + template.id, JSON.stringify(draft));
      localStorage.setItem(prefix + 'last', String(template.id));
      setSaved(previous => new Set(previous).add(template.id)); setDirty(false); setIssue(''); setNotice('已保存到当前浏览器。');
    } catch {
      setIssue('浏览器未能保存草稿。当前填写的内容仍可编辑。');
    }
  }
  function objects(scope: number) {
    if (!draft) return null;
    const targets = draft.targets[scope] ?? [];
    const selected = selectedTargets[scope] ?? targets[0] ?? '';
    const select = (name: string) => setSelectedTargets(prev => ({ ...prev, [scope]: name }));
    return <TargetEditor scope={scope} targets={targets} selected={selected} onSelect={select} onAdd={name => {
      if (!targets.includes(name)) change({ ...draft, targets: { ...draft.targets, [scope]: [...targets, name] } });
      select(name);
    }} onRemove={name => {
      change(removeReferenceTarget(draft, scope, name)); select(targets.find(other => other !== name) ?? '');
    }}/>;
  }

  return <section className="mre-editor" aria-label="参考实验模板配置">
    <header className="mre-title"><div><h2>{template?.name ?? '参考实验模板'}</h2>
      <p>{template ? template.description : `${referenceCategories.length} 个一级分类 · ${enabledTemplates.length} 个可选实验`}</p></div>
      <button type="button" className={template ? 'secondary' : 'primary'} onClick={() => setPickerCategory(template?.category ?? referenceCategories[0].id)}><BookOpen size={15}/>{template ? '切换实验类型' : '选择实验类型'}</button>
    </header>
    {pickerCategory && <ReferencePicker initialCategory={pickerCategory} selected={template} saved={saved} onChoose={choose} onClose={() => setPickerCategory(undefined)}/>}
    {!template || !draft ? <nav className="mre-shortcuts" aria-label="按分类浏览参考实验">
      {referenceCategories.map(item => <button type="button" key={item.id} onClick={() => setPickerCategory(item.id)}>
        <span><strong>{item.label}</strong><small>{enabledTemplates.filter(template => template.category === item.id).length} 个启用实验</small></span>
        <ChevronRight size={15} aria-hidden="true"/>
      </button>)}
    </nav> : <>
      <div className="mre-meta"><span>{referenceCategories.find(item => item.id === template.category)?.label} / {template.subcategoryLabel}</span>
        {replayType && onOpenReplay && <button className="secondary" type="button" onClick={() => onOpenReplay(replayType)}><FolderOpen size={14}/>查看历史样例</button>}
      </div>
      <div className="mre-section"><label className="mre-field mre-name"><span>实验名称</span>
        <input maxLength={50} value={draft.name} onChange={e => change({ ...draft, name: e.target.value })} /></label>
        {template.groups.every(group => group.scope === 1) && objects(0)}
      </div>
      {template.groups.map(group => {
        const target = selectedTargets[group.scope] ?? draft.targets[group.scope]?.[0] ?? '';
        const preview = group.scope !== 1 && !target;
        return <section className="mre-section" key={group.id} aria-label={group.name}><h3>{group.name}</h3>
          {group.scope !== 1 && objects(group.scope)}
          {preview && <p>添加{scopeNames[group.scope]}后可单独修改以下默认值。</p>}
          <fieldset className="mre-controls" disabled={preview} aria-label={`${group.name}${target ? ' · ' + target : ''}参数`}>
            <Fields fields={group.fields} draft={draft} scope={group.scope} target={target}
              update={(id, value) => change(setReferenceValue(draft, group.scope, target, id, value))} />
          </fieldset>
        </section>;
      })}
      {!!(template.unboundFieldCount || template.orphanFieldCount) && <p className="mre-note">源数据中有缺失分组或父项的字段，此处仅显示可关联的参数。</p>}
      <footer><div><small>{dirty ? '有未保存的修改' : saved.has(template.id) ? '本地草稿' : '参数来自参考包模板'}</small>
        <button type="button" className="primary" onClick={save}><Save size={14}/>保存本地草稿</button></div>
        {platformMethod && <div><small>平台任务使用当前执行器参数。</small>
          <button type="button" className="secondary" onClick={platformMethod.open}>配置平台任务 · {platformMethod.label}</button></div>}
      </footer>
      {issue && <p className="mre-message" role="alert">{issue}</p>}{notice && <p className="mre-message" role="status">{notice}</p>}
    </>}
  </section>;
}
