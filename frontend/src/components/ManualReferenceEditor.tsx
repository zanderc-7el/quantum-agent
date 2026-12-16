import { useEffect, useState } from 'react';
import { FolderOpen, Save } from 'lucide-react';
import { findReferenceExperiment } from '../lib/manualReferenceCatalog';
import type { ReferenceExperiment, ReferenceField } from '../lib/manualReferenceCatalog';
import {
  newReferenceDraft, parseReferenceDraft, referenceDraftIssue, referenceValue, removeReferenceTarget, setReferenceValue,
} from '../lib/manualReferenceDraft';
import type { ReferenceDraft } from '../lib/manualReferenceDraft';
import ManualTargetPicker, { type ManualMap } from './ManualTargetPicker';
import './manual-reference-editor.css';

const scopeNames: Record<number, string> = { 0: '实验对象', 2: 'JPA', 3: '比特组', 4: '量子比特', 5: '耦合器' };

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

function TargetEditor({ scope, map, coupler, targets, selected, onSelect, onAdd, onRemove }: {
  map?: ManualMap; coupler: boolean; scope: number; targets: string[]; selected: string;
  onSelect(name: string): void; onAdd(name: string): void; onRemove(name: string): void;
}) {
  const [name, setName] = useState('');
  const label = scopeNames[scope] ?? '对象';
  const presets = scope === 3 ? ['QGroup1','QGroup2','QGroup3','QGroup4']
    : scope === 2 ? ['JPA1','JPA2','JPA3','JPA4'] : undefined;
  const example = coupler ? (map ? 'C10' : 'C39_38') : scope === 3 ? 'QGroup1' : scope === 2 ? '输入 JPA 名称' : 'Q11';
  return <div className="mre-targets">
    {map && presets && <label className="mre-field"><span>从模拟芯片添加{label}</span>
      <select aria-label={'模拟'+label} value="" onChange={event=>{if(event.target.value)onAdd(event.target.value)}}>
        <option value="">选择{label}</option>
        {presets.map(id => <option key={id}>{id}</option>)}
      </select></label>}
    <form onSubmit={e => { e.preventDefault(); if (name.trim()) { onAdd(name.trim()); setName(''); } }}>
      <label><span>{label}名称</span><input maxLength={80} value={name} placeholder={example} onChange={e => setName(e.target.value)}/></label>
      {map && (scope === 0 || scope === 4 || scope === 5) &&
        <ManualTargetPicker map={map} coupler={coupler} value={name.trim() || selected} onPick={setName}/>}
      <button type="submit" className="secondary" disabled={!name.trim()}>添加对象</button>
    </form>
    {targets.length > 0 && <div className="mre-target-list" role="group" aria-label={`${label}列表`}>
      {targets.map(target => <button key={target} type="button" aria-pressed={selected === target} onClick={() => onSelect(target)}>{target}</button>)}
      <button type="button" className="mre-remove" onClick={() => onRemove(selected)} aria-label={`移除对象 ${selected}`}>移除当前对象</button>
    </div>}
  </div>;
}

export interface ManualReferenceEditorProps {
  map?: ManualMap;
  template: ReferenceExperiment;
  projectId?: string;
  onDirtyChange(dirty: boolean): void;
  onOpenReplay?(experimentType: 'ReadoutFreqDip' | 'ReadoutFreqMulti'): void;
}

export function ManualReferenceDraftForm({ templateName, ...props }: Omit<ManualReferenceEditorProps, 'template'> & { templateName: string }) {
  const template = findReferenceExperiment(templateName);
  if (!template?.enabled) return <p role="status">当前目录中没有可用的 {templateName} 模板。</p>;
  return <ManualReferenceEditor key={templateName} template={template} {...props}/>;
}

export default function ManualReferenceEditor({ template, map, projectId, onOpenReplay, onDirtyChange }: ManualReferenceEditorProps) {
  const storageKey = `qcal.manualReference.v1:${encodeURIComponent(projectId ?? '')}:${template.id}`;
  const [saved, setSaved] = useState(() => {
    try { return parseReferenceDraft(localStorage.getItem(storageKey), template); }
    catch { return undefined; }
  });
  const [draft, setDraft] = useState(() => saved ?? newReferenceDraft(template));
  const [dirty, setDirty] = useState(false);
  const [notice, setNotice] = useState('');
  const [issue, setIssue] = useState('');
  const [selectedTargets, setSelectedTargets] = useState<Record<number, string>>({});
  const replayType = template.name === 'ReadoutFreqMulti' || template.name === 'ReadoutFreqDip' ? template.name : undefined;
  useEffect(() => { onDirtyChange(dirty); }, [dirty, onDirtyChange]);

  function change(next: ReferenceDraft) {
    setDraft(next); setDirty(true); setNotice(''); setIssue('');
  }
  function save() {
    const problem = referenceDraftIssue(template, draft);
    if (problem) { setIssue(problem); setNotice(''); return; }
    try {
      localStorage.setItem(storageKey, JSON.stringify(draft));
      setSaved(draft); setDirty(false); setIssue(''); setNotice('已保存到当前浏览器。');
    } catch {
      setIssue('浏览器未能保存草稿。当前填写的内容仍可编辑。');
    }
  }
  function objects(scope: number) {
    const targets = draft.targets[scope] ?? [];
    const selected = selectedTargets[scope] ?? targets[0] ?? '';
    const select = (name: string) => setSelectedTargets(prev => ({ ...prev, [scope]: name }));
    const coupler = scope === 5 || (!!map && scope === 0 && template.category === 'coupler');
    return <TargetEditor map={map} coupler={coupler} scope={scope} targets={targets} selected={selected} onSelect={select} onAdd={name => {
      if (!targets.includes(name)) change({ ...draft, targets: { ...draft.targets, [scope]: [...targets, name] } });
      select(name);
    }} onRemove={name => {
      change(removeReferenceTarget(draft, scope, name)); select(targets.find(other => other !== name) ?? '');
    }}/>;
  }

  return <section className="mre-editor" aria-label="本地草稿参数">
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
    <footer><div><small>{dirty ? '有未保存的修改' : saved ? '已保存的本地草稿' : '参数来自参考包模板'}</small>
      <button type="button" className="primary" onClick={save}><Save size={14}/>保存本地草稿</button></div>
      {replayType && onOpenReplay && <button className="secondary" type="button" onClick={() => onOpenReplay(replayType)}><FolderOpen size={14}/>查看历史样例</button>}
    </footer>
    {issue && <p className="mre-message" role="alert">{issue}</p>}{notice && <p className="mre-message" role="status">{notice}</p>}
  </section>;
}
