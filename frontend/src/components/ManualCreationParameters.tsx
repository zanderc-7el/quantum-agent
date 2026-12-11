import type { ParameterBounds } from '../types';
import { buildManualParameterFields, parseDisplayParameter, validateScanStep } from '../lib/manualParameters';
import type { ManualParameterField } from '../lib/manualParameters';
import { manualScanKeys, readoutSurveyKeys } from '../lib/manualExperimentDraft';

interface Props {
  procedureId: string;
  bounds?: ParameterBounds;
  values: Record<string, string>;
  onChange(values: Record<string, string>): void;
  disabled: boolean;
}

function DraftField({ field, value, optional, onChange }: {
  field: ManualParameterField; value?: string; optional: boolean; onChange(value: string): void;
}) {
  let error = '';
  if (value !== undefined && (!optional || value.trim())) {
    try { parseDisplayParameter(value, field); }
    catch (cause) { error = cause instanceof Error ? cause.message : String(cause); }
  }
  const hint = 'manual-create-' + field.key;
  return <label>
    <span>{field.label}{field.unit && ' (' + field.unit + ')'}</span>
    <input aria-label={'新建参数 ' + field.key} inputMode="decimal" value={value ?? ''}
      aria-invalid={!!error} aria-describedby={hint} onChange={event => onChange(event.target.value)}
      placeholder={optional ? '沿用执行器配置' : undefined}/>
    <small id={hint} className={error ? 'mw-scan-error' : ''}>{error || `范围 ${field.min} – ${field.max} ${field.unit}`}</small>
  </label>;
}

export default function ManualCreationParameters({procedureId, bounds = {}, values, onChange, disabled}: Props) {
  const readoutSurvey = procedureId === 'ro_resonator_survey';
  const keys = readoutSurvey ? readoutSurveyKeys : manualScanKeys(procedureId);
  const fields = buildManualParameterFields(bounds, keys);
  if (!keys.length || (readoutSurvey && !fields.length)) {
    return <p className="cd-note">创建后读取所选方法的生效配置；测量仍需核对前置实验。</p>;
  }
  const start = fields.find(field => field.key === keys[0]);
  let stepError = '', points: number | undefined;
  if (!readoutSurvey && values.scan_step !== undefined) {
    try {
      points = validateScanStep(values[keys[0]] ?? '', values[keys[1]] ?? '', values.scan_step,
        Math.min(bounds.points?.max ?? 10000, 10000)).points;
    } catch (cause) { stepError = cause instanceof Error ? cause.message : String(cause); }
  }
  return <fieldset className="mw-scan-draft" disabled={disabled}>
    <legend>{readoutSurvey ? '读出频率扫描' : '创建前核对扫描参数 · 不下发设备'}</legend>
    {!readoutSurvey && fields.length !== keys.length && <p className="mw-scan-error">当前目录缺少完整参数范围，不能提交此扫描。</p>}
    <div className="mw-object-fields">
      {keys.map(key => {
        const field = fields.find(item => item.key === key);
        return field && <DraftField key={key} field={field} value={values[key]} optional={readoutSurvey}
          onChange={value => onChange({...values, [key]: value})}/>;
      })}
      {!readoutSurvey && <label>
        <span>扫描步进 ({start?.unit ?? '未记录'})</span>
        <input aria-label="扫描步进" inputMode="decimal" aria-invalid={!!stepError} aria-describedby="manual-step-error"
          value={values.scan_step ?? ''} onChange={event => onChange({...values, scan_step: event.target.value})}/>
        <small id="manual-step-error" className={stepError ? 'mw-scan-error' : ''}>
          {stepError || (points ? `包含起止端点，共 ${points} 点` : '填写正数，扫描范围需被步进整除')}
        </small>
      </label>}
    </div>
  </fieldset>;
}
