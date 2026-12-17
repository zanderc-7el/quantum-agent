import { useEffect, useState } from 'react';
import { FolderOpen, Save } from 'lucide-react';
import { findReferenceExperiment } from '../lib/manualReferenceCatalog';
import type { ReferenceExperiment, ReferenceField } from '../lib/manualReferenceCatalog';
import {
  newReferenceDraft, parseReferenceDraft, pendingReferenceDraft, referenceDraftIssue, referenceValue,
  rememberPendingReferenceDraft, removeReferenceTarget, setReferenceValue,
} from '../lib/manualReferenceDraft';
import type { ReferenceDraft } from '../lib/manualReferenceDraft';
import { projectReferenceDraft, referenceTargetKind, referenceTargetLabel } from '../lib/manualReferenceTargets';
import { pairLabel } from '../lib/manualTargetSession';
import type { ManualTargets } from '../lib/manualTargetSession';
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

function TargetEditor({ scope, targets, selected, linked, labelFor, onSelect, onAdd, onRemove }: {
  scope: number; targets: string[]; selected: string; linked: boolean; labelFor(name: string): string;
  onSelect(name: string): void; onAdd(name: string): void; onRemove(name: string): void;
}) {
  const [name, setName] = useState('');
  const label = scopeNames[scope] ?? '对象';
  const example = scope === 5 ? 'C39_38' : scope === 3 ? 'QGroup1' : scope === 2 ? '输入 JPA 名称' : 'Q11';
  return <div className="mre-targets">
    {!linked && <form onSubmit={e => { e.preventDefault(); if (name.trim()) { onAdd(name.trim()); setName(''); } }}>
      <label><span>{label}名称</span><input maxLength={80} value={name} placeholder={example} onChange={e => setName(e.target.value)}/></label>
      <button type="submit" className="secondary" disabled={!name.trim()}>添加对象</button>
    </form>}
    {targets.length > 0 && <div className="mre-target-list" role="group" aria-label={`${label}列表`}>
      {targets.map(target => <button key={target} type="button" aria-pressed={selected === target} onClick={() => onSelect(target)}>{labelFor(target)}</button>)}
      {!linked && <button type="button" className="mre-remove" onClick={() => onRemove(selected)} aria-label={`移除对象 ${selected}`}>移除当前对象</button>}
    </div>}
  </div>;
}

export interface ManualReferenceEditorProps {
  template: ReferenceExperiment;
  projectId?: string;
  sessionKey?: string;
  targets?: ManualTargets;
  onDirtyChange(dirty: boolean): void;
  onOpenReplay?(experimentType: 'ReadoutFreqDip' | 'ReadoutFreqMulti'): void;
}

export function ManualReferenceDraftForm({ templateName, ...props }: Omit<ManualReferenceEditorProps, 'template'> & { templateName: string }) {
  const template = findReferenceExperiment(templateName);
  if (!template?.enabled) return <p role="status">当前目录中没有可用的 {templateName} 模板。</p>;
  return <ManualReferenceEditor key={JSON.stringify([props.sessionKey, props.projectId, templateName])} template={template} {...props}/>;
}

export default function ManualReferenceEditor({ template, projectId, targets, sessionKey, onOpenReplay, onDirtyChange }: ManualReferenceEditorProps) {
  const storageKey = `qcal.manualReference.v1:${encodeURIComponent(projectId ?? '')}:${template.id}`;
  const [saved, setSaved] = useState(() => {
    try { return parseReferenceDraft(localStorage.getItem(storageKey), template); }
    catch { return undefined; }
  });
  const [pending] = useState(() => pendingReferenceDraft(template, sessionKey));
  const [input, setInput] = useState(() => pending ?? saved ?? newReferenceDraft(template));
  const [reviewSaved, setReviewSaved] = useState(false);
  const [dirty, setDirty] = useState(!!pending);
  const [notice, setNotice] = useState('');
  const [issue, setIssue] = useState('');
  const [selectedTargets, setSelectedTargets] = useState<Record<number, string>>({});
  const { match, draft } = projectReferenceDraft(template, input, reviewSaved ? saved?.sessionTargets : targets);
  const linked = !!match?.names.length;
  const kind = referenceTargetKind(template);
  const replayType = template.name === 'ReadoutFreqMulti' || template.name === 'ReadoutFreqDip' ? template.name : undefined;
  useEffect(() => { onDirtyChange(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => { setNotice(''); setIssue(''); setReviewSaved(false); }, [JSON.stringify(targets)]);

  function change(next: ReferenceDraft) {
    rememberPendingReferenceDraft(template, sessionKey, next);
    setInput(next); setDirty(true); setNotice(''); setIssue('');
  }
  function save() {
    const problem = referenceDraftIssue(template, draft);
    if (problem) { setIssue(problem); setNotice(''); return; }
    try {
      localStorage.setItem(storageKey, JSON.stringify(draft));
      rememberPendingReferenceDraft(template, sessionKey);
      setSaved(draft); setDirty(false); setIssue(''); setNotice('已保存到当前浏览器。');
    } catch {
      setIssue('浏览器未能保存草稿。当前填写的内容仍可编辑。');
    }
  }
  function selectedTarget(scope: number) {
    const names = draft.targets[scope] ?? [];
    return names.includes(selectedTargets[scope]) ? selectedTargets[scope] : names[0] ?? '';
  }
  function labelFor(name: string) {
    const pair = kind === 'pair' && draft.sessionTargets?.pairs.find(item => item.coupler === name);
    return pair ? pairLabel(pair) : name;
  }
  function objects(scope: number) {
    const targets = draft.targets[scope] ?? [];
    const selected = selectedTarget(scope);
    const select = (name: string) => setSelectedTargets(prev => ({ ...prev, [scope]: name }));
    return <TargetEditor scope={scope} targets={targets} linked={linked} labelFor={labelFor} selected={selected} onSelect={select} onAdd={name => {
      if (!targets.includes(name)) change({ ...draft, targets: { ...draft.targets, [scope]: [...targets, name] } });
      select(name);
    }} onRemove={name => {
      change(removeReferenceTarget(draft, scope, name)); select(targets.find(other => other !== name) ?? '');
    }}/>;
  }

  return <section className="mre-editor" aria-label="本地草稿参数">
    <div className="mre-section"><label className="mre-field mre-name"><span>实验名称</span>
      <input maxLength={50} value={draft.name} onChange={e => change({ ...input, name: e.target.value })} /></label>
      {match && match.names.length > 0 && <p className="mre-match">
        {referenceTargetLabel(template)} · <strong>{match.names.map(labelFor).join('、')}</strong>
        {match.scope !== 0 && match.names.length > 1 && ' · 可分别设置参数'}
      </p>}
      {match?.warning && <p className="mre-warning" role="status">{match.warning}{linked ? '可保存本地草稿。' : '可保存总体参数，手填对象仅用于草稿。'}</p>}
      {!match && kind === 'jpa' && <p>请单独填写 JPA 名称，工作台的比特选择会保留。</p>}
      {saved?.sessionTargets && (!match || reviewSaved) &&
        <button type="button" className="secondary mre-restore" onClick={() => setReviewSaved(!reviewSaved)}>
          {reviewSaved ? '返回手填对象' : '查看已保存的草稿对象'}
        </button>}
      {!linked && template.groups.every(group => group.scope === 1) && objects(0)}
    </div>
    {template.groups.map(group => {
      const target = selectedTarget(group.scope);
      const preview = group.scope !== 1 && !target;
      return <section className="mre-section" key={group.id} aria-label={group.name}><h3>{group.name}</h3>
        {group.scope !== 1 && objects(group.scope)}
        {preview && <p>添加{scopeNames[group.scope]}后可单独修改以下默认值。</p>}
        <fieldset className="mre-controls" disabled={preview} aria-label={`${group.name}${target ? ' · ' + target : ''}参数`}>
          <Fields fields={group.fields} draft={draft} scope={group.scope} target={target}
            update={(id, value) => change(setReferenceValue(input, group.scope, target, id, value))} />
        </fieldset>
      </section>;
    })}
    {!!(template.unboundFieldCount || template.orphanFieldCount) && <p className="mre-note">源数据中有缺失分组或父项的字段，此处仅显示可关联的参数。</p>}
    <footer><div><small>{dirty ? '有未保存的修改' : saved ? '参数来自本地草稿' : '参数来自参考包模板'}</small>
      <button type="button" className="primary" onClick={save}><Save size={14}/>保存本地草稿</button></div>
      {replayType && onOpenReplay && <button className="secondary" type="button" onClick={() => onOpenReplay(replayType)}><FolderOpen size={14}/>查看历史样例</button>}
    </footer>
    {issue && <p className="mre-message" role="alert">{issue}</p>}{notice && <p className="mre-message" role="status">{notice}</p>}
  </section>;
}
