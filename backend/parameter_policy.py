"""Parameter schema lookup, normalization and range validation.

These helpers answer one question: may this candidate parameter set be sent to
the adapter? They never read or write workflow state, so they moved out of the
controller body to keep the run loop reviewable.
"""
from copy import deepcopy

from .catalog import SCIENCE_IRB_METHODS
from .common import APIError, number


class ParameterPolicy:
    @staticmethod
    def _repeatability(selection, verification, parameters):
        reasons = []
        for key, selected in selection.items():
            repeated = verification.get(key)
            if not number(selected) or not number(repeated):
                reasons.append('独立复测缺少同一候选参数：' + key)
                continue
            if key in ('readout_hz', 'drive_hz'):
                span = parameters.get('span_hz', 4e6 if key == 'readout_hz' else 20e6)
                tolerance = max(5e4, 2 * span / max(1, parameters.get('points', 81) - 1))
            else:
                tolerance = max(abs(selected) * .15, 1e-12)
            if abs(repeated - selected) > tolerance:
                reasons.append(f'候选重复性不足：{key} 从 {selected:g} 变为 {repeated:g}，容差 {tolerance:g}')
        return reasons

    def _bounds(self):
        return {k: (deepcopy(v) if isinstance(v, dict) else {'min': v[0], 'max': v[1],
                    **({'integer': True} if k in ('shots', 'capture_repeats', 'points', 'pi_pulses') else {})})
                for k, v in self.profile.get('parameterBounds', {}).items()}

    def _parameter_schema(self, procedure):
        hook = getattr(self.adapter, 'parameter_schema', None)
        return deepcopy(hook(procedure)) if callable(hook) else self._bounds()

    def _normalize_candidate(self, procedure, candidate):
        hook = getattr(self.adapter, 'normalize_candidate', None)
        return deepcopy(hook(procedure, candidate)) if callable(hook) else deepcopy(candidate)

    def _validated_candidate(self, procedure, result, stage):
        """Reject unusable fit proposals without discarding their acquired evidence.

        Only expected proposal validation failures are scientific gate failures.
        Instrument, adapter, and normalization implementation exceptions still
        follow the execution/reconciliation error path.
        """
        raw = deepcopy(result.get('candidateParameters', {}))
        normalized = None
        schema = self._bounds()

        def validate(candidate):
            if not isinstance(candidate, dict) or any(not isinstance(k, str) for k in candidate):
                raise APIError('INVALID_CANDIDATE_PARAMETERS', '拟合候选参数必须是字符串键的对象')
            for key, value in candidate.items():
                try:
                    self._validate_parameter(key, value, schema)
                except APIError as exc:
                    if exc.code not in ('UNKNOWN_PARAMETER', 'PARAMETER_OUT_OF_RANGE'):
                        raise
                    raise APIError(exc.code, f'{exc.message}：{key}={value!r}；允许范围 {schema.get(key)}') from exc

        try:
            validate(raw)
            normalized = self._normalize_candidate(procedure, deepcopy(raw))
            validate(normalized)
            return normalized
        except APIError as exc:
            if exc.code not in ('INVALID_CANDIDATE_PARAMETERS', 'UNKNOWN_PARAMETER', 'PARAMETER_OUT_OF_RANGE'):
                raise
            result['quality']['status'] = 'failed'
            result['quality']['reasons'].append('拟合候选未通过参数校验：' + str(exc))
            result['candidateValidation'] = {'accepted': False, 'stage': stage,
                'raw': raw, 'normalized': normalized, 'code': exc.code, 'message': str(exc)}
            return None

    def _normalize_changes(self, procedure, changes, parameters):
        from .smart_q11_launch import SHORT_HALF_POLICY
        if (procedure == 'sq_spectroscopy' and parameters.get('pulse_compatibility') == SHORT_HALF_POLICY
                and 'drive_amp' in changes and 'half_pi_amp' in changes
                and not self._same_parameter(changes['drive_amp'], changes['half_pi_amp'])):
            raise APIError('PULSE_POLICY_MISMATCH', '当前短半脉冲策略要求 π/2 与 π 同幅度，π/2 使用半时长', 409)
        if procedure in SCIENCE_IRB_METHODS:
            mode_keys = getattr(self.adapter, 'parameter_keys_by_mode', None)
            if callable(mode_keys):
                from adapters.science_v3_irb.beta import mode_of
                try:allowed=set(mode_keys(procedure)[mode_of({**parameters,**changes})])
                except (ValueError,KeyError,TypeError) as exc:
                    raise APIError('SCIENCE_DRAG_MODE_INVALID',str(exc),409) from None
                if set(changes)-allowed:
                    raise APIError('SCIENCE_DRAG_MODE_PARAMETERS','参数不属于所选 DRAG 系数模式：'+', '.join(sorted(set(changes)-allowed)))
        hook = getattr(self.adapter, 'normalize_parameter_changes', None)
        result = hook(procedure, deepcopy(changes), deepcopy(parameters)) if callable(hook) else changes
        if not isinstance(result, dict):
            raise APIError('INVALID_PARAMETER_NORMALIZATION', '执行器参数规范化必须返回键值对象')
        return deepcopy(result)

    @staticmethod
    def _validate_parameter(key, value, schema):
        rule = schema.get(key)
        if not isinstance(rule, dict):
            raise APIError('UNKNOWN_PARAMETER', '当前方法不允许调整参数：' + key)
        if 'enum' in rule:
            if value not in rule['enum'] or isinstance(value, (dict, list)):
                raise APIError('PARAMETER_OUT_OF_RANGE', key + ' 不在允许选项内')
        elif rule.get('type')=='integerArray':
            if (not isinstance(value,list) or not rule['minItems']<=len(value)<=rule['maxItems']
                    or any(type(item) is not int or not rule['min']<=item<=rule['max'] for item in value)
                    or rule.get('strictlyIncreasing') and any(b<=a for a,b in zip(value,value[1:]))):
                raise APIError('PARAMETER_OUT_OF_RANGE',key+' 必须为范围内严格递增的整数数组')
        elif rule.get('type')=='numberArray':
            if (not isinstance(value,list) or not rule['minItems']<=len(value)<=rule['maxItems']
                    or any(not number(item) or not rule['min']<=item<=rule['max'] for item in value)
                    or rule.get('unique') and len(set(value))!=len(value)
                    or rule.get('strictlyIncreasing') and any(b<=a for a,b in zip(value,value[1:]))):
                raise APIError('PARAMETER_OUT_OF_RANGE',key+' 必须为明确、有限且符合线路范围的数值数组')
        elif not number(value) or not rule['min'] <= value <= rule['max'] or (rule.get('integer') and int(value) != value):
            raise APIError('PARAMETER_OUT_OF_RANGE', key + ' 超出允许范围或类型')

    @staticmethod
    def _same_parameter(left, right):
        if number(left) and number(right):
            return abs(left - right) <= max(abs(right) * 1e-12, 1e-12)
        return type(left) is type(right) and left == right
