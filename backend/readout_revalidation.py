"""Fixed readout working point: pin, retry admission and candidate revalidation.

A pin is invalidated by any committed readout change, never by an
uncommitted override, so the fixed point cannot be silently bypassed.
"""
from copy import deepcopy

from .common import APIError, ident, number
from .patch_points import now
from .parameter_policy import ParameterPolicy


class ReadoutRevalidation:
    def _readout_revalidation(self, rt, wf, node, parameters=None, versions=None):
        marker = wf.get('readoutRevalidations', {}).get(node['resourceId'])
        if not marker or marker['state'] not in ('active', 'fixed_failed'):
            return None
        # An uncommitted override is not a new accepted working point and must
        # never release the fixed-point requirement.
        parameters, versions = self._parameters(rt, wf, {**node, 'parameterOverrides': {}})
        mismatches = [k for k, value in marker['values'].items()
                      if not self._same_parameter(value, parameters.get(k)) or marker['parameterVersions'][k] != versions.get(k, 0)]
        if mismatches:
            marker.update(state='invalidated', endedAt=now(), reason='读出工作点或版本已改变：' + ', '.join(mismatches))
            self._record_decision(rt, wf, node['id'], {'action': 'invalidate', 'reason': marker['reason'],
                'evidenceIds': [], 'revalidationId': marker['id'], 'ruleId': 'readout-revalidation/1'}, 'rule')
            return None
        return marker

    def _readout_revalidation_parameters(self, node, parameters, marker):
        if not marker:
            return parameters
        if node['id'] in marker.get('lockedNodeIds', [marker['optimizerNodeId']]):
            mismatches = [k for k, v in marker['values'].items() if not self._same_parameter(parameters.get(k), v)]
            if mismatches:
                raise APIError('READOUT_FIXED_WORKING_POINT', '当前读出重建不允许覆盖已提交工作点：' + ', '.join(mismatches))
        if node['id'] != marker['optimizerNodeId']:
            return parameters
        hook = getattr(self.adapter, 'build_verification_parameters', None)
        if not callable(hook):
            raise APIError('READOUT_REVALIDATION_UNSUPPORTED', '执行器尚未支持固定读出候选验证')
        return hook(node['procedureId'], deepcopy(parameters), deepcopy(marker['values']))

    def _readout_retry_parameters(self, rt, wf, node, parameters, versions, changes):
        marker = self._readout_revalidation(rt, wf, node, parameters, versions)
        trial = {**parameters, **changes}
        if not marker or node['id'] not in marker.get('lockedNodeIds', [marker['optimizerNodeId']]):
            return trial, None
        if any(k in changes and not self._same_parameter(changes[k], v) for k, v in marker['values'].items()):
            raise APIError('READOUT_FIXED_WORKING_POINT', '当前重建固定已提交读出工作点；需通过固定点验证失败后的范围重扫选择新候选')
        scan_keys = {'amp_start', 'amp_stop'}
        if node['id'] == marker['optimizerNodeId'] and scan_keys.intersection(changes):
            if not scan_keys.issubset(changes):
                raise APIError('READOUT_RESCAN_RANGE_REQUIRED', '读出重扫必须同时明确 amp_start 和 amp_stop')
            if (marker['state'] != 'fixed_failed' or marker.get('lastFixedAttemptId') != node.get('latestAttemptId')
                    or node.get('result', {}).get('quality', {}).get('status') != 'failed' or node.get('result', {}).get('stale')):
                raise APIError('READOUT_FIXED_VALIDATION_REQUIRED', '必须先完成当前候选的固定点验证并确认未通过，才能选择重新全扫')
            if changes['amp_stop'] <= changes['amp_start'] or not callable(getattr(self.adapter, 'build_plan', None)):
                raise APIError('READOUT_RESCAN_INVALID', '读出重扫需要递增范围及执行器网格校验')
            trial.pop('amplitudes', None)
            return trial, marker
        return self._readout_revalidation_parameters(node, trial, marker), None

    @staticmethod
    def _readout_revalidation_quality(request, result):
        marker = request.get('readoutRevalidation')
        if not marker or request['nodeId'] != marker['optimizerNodeId']:
            return
        reasons = []
        actual = result.get('parameters') or {}
        for key, value in marker['values'].items():
            if not ParameterPolicy._same_parameter(actual.get(key), value):
                reasons.append('固定读出重建回执工作点不符：' + key)
        amplitudes = actual.get('amplitudes')
        if not isinstance(amplitudes, list) or len(amplitudes) != 1 or not ParameterPolicy._same_parameter(amplitudes[0], marker['values']['readout_amp']):
            reasons.append('读出重建必须只验证已选幅度，不能重新全扫选优')
        candidate = result.get('candidateParameters')
        if not isinstance(candidate, dict) or not ParameterPolicy._same_parameter(candidate.get('readout_amp'), marker['values']['readout_amp']):
            reasons.append('固定读出候选未被本轮采集确认')
        if isinstance(candidate, dict) and 'readout_hz' in candidate and not ParameterPolicy._same_parameter(candidate['readout_hz'], marker['values']['readout_hz']):
            reasons.append('固定读出频率候选不符')
        if reasons:
            result['quality']['status'] = 'failed'
            result['quality']['reasons'].extend(reasons)

    def _start_readout_revalidation(self, rt, wf, optimizer):
        nodes = {n['procedureId']: n for n in wf['nodes'] if n['resourceId'] == optimizer['resourceId']}
        rabi, time_rabi, iq = (nodes.get(k) for k in ('sq_rabi_amplitude', 'sq_rabi_time', 'ro_iq01'))
        if (not all((rabi, time_rabi, iq)) or rabi['id'] not in time_rabi['dependsOn']
                or time_rabi['id'] not in iq['dependsOn'] or iq['id'] not in optimizer['dependsOn']):
            raise APIError('READOUT_REVALIDATION_UNSUPPORTED', '当前蓝图缺少完整 Rabi→时间 Rabi→IQ→读出优化依赖链，不能宣称完成新读出工作点重建')
        values, versions = self._parameters(rt, wf, {**optimizer, 'parameterOverrides': {}})
        required = ('readout_hz', 'readout_amp')
        if any(not number(values.get(k)) for k in required):
            raise APIError('READOUT_REVALIDATION_UNSUPPORTED', '读出重建缺少完整的频率和幅度工作点')
        markers = wf.setdefault('readoutRevalidations', {})
        if optimizer['resourceId'] in markers:
            wf.setdefault('readoutRevalidationHistory', []).append(deepcopy(markers[optimizer['resourceId']]))
        marker = {'id': ident('readout-revalidation'), 'ruleVersion': 'readout-revalidation/1',
                  'resourceId': optimizer['resourceId'], 'optimizerNodeId': optimizer['id'],
                  'rabiNodeId': rabi['id'], 'sourceAttemptId': optimizer.get('latestAttemptId'),
                  'values': {k: values[k] for k in required},
                  'parameterVersions': {k: versions.get(k, 0) for k in required},
                  'state': 'active', 'createdAt': now()}
        markers[optimizer['resourceId']] = marker
        affected = self._invalidate(wf, rabi['id'], include_target=True)
        marker['lockedNodeIds'] = list(affected)
        removed_overrides = {}
        for node in wf['nodes']:
            if node['id'] in affected:
                old = node.get('parameterOverrides', {})
                removed = {k: old.pop(k) for k in required if k in old}
                if removed:
                    removed_overrides[node['id']] = removed
        wf.update(currentNodeId=rabi['id'], status='paused' if wf['policy'] == 'strict' else 'queued',
                  engineState='readout_revalidation_pending' if wf['policy'] == 'strict' else 'backtrack_queued')
        wf['progress'] = round(100 * sum(n['engineState'] == 'verified' for n in wf['nodes']) / len(wf['nodes']))
        rabi['detail'] = '读出工作点已更新；从 Rabi 开始重建当前校准，随后固定候选复验读出'
        self._record_decision(rt, wf, optimizer['id'], {'action': 'backtrack', 'reason': rabi['detail'],
            'targetNodeId': rabi['id'], 'invalidatedNodes': affected, 'evidenceIds': [],
            'revalidationId': marker['id'], 'ruleId': marker['ruleVersion'],
            'removedReadoutOverrides': removed_overrides}, 'rule')
        return rabi['id']
