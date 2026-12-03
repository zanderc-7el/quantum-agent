"""Expose archived ADC I readings at their acquired scan coordinates."""

from . import qutip_sources
from .common import APIError


EXPERIMENTS = {
    'sq_rabi_amplitude': 'rabi_amplitude',
    'sq_rabi_time': 'rabi_time',
    'sq_t1': 't1',
    'sq_ramsey': 'ramsey',
    'sq_echo': 'echo',
    'sq_spectroscopy': 'spectroscopy',
    'ro_resonator_survey': 'resonator_spectroscopy',
}


def _supported(plan):
    return (plan['procedureId'] in EXPERIMENTS and plan['quantity'] == 'iq_mean'
            and len(plan['axes']) == 1)


def _summary(plan):
    axis, = plan['axes']
    return {
        'id': plan['id'], 'label': plan['label'], 'experiment': EXPERIMENTS[plan['procedureId']],
        'x_label': axis['label'], 'x_unit': axis['unit'], 'axisKey': axis['name'],
        'y_label': 'ADC I 分量均值', 'y_unit': plan['unit'], 'observableKey': 'adc_i',
        'points': len(axis['values']), 'source': plan['source'], 'stage': plan['stage'],
        'procedureId': plan['procedureId'], 'operationId': plan['operationId'],
        'planHash': plan['planHash'], 'acquiredAt': plan['acquiredAt'],
        'chipId': plan['chipId'], 'orderedQubits': plan['orderedQubits'],
    }


def catalog(root):
    return {'items': [_summary(plan) for plan in qutip_sources.sources(root) if _supported(plan)]}


def detail(root, source_id):
    plan = qutip_sources.plan(root, source_id)
    if not _supported(plan):
        raise APIError('QUTIP_OVERLAY_UNSUPPORTED', '该归档缺少一维 ADC 读出曲线', 422)
    observed = qutip_sources.observations(root, source_id, plan)
    # observations() checks the raw archive hash and associates shots with their
    # compiled coordinates. Retain None for positions with no valid shots.
    return {
        **_summary(plan), 'rawSha256': observed['rawSha256'],
        'x': [point['x'] for point in observed['points']],
        'y': [point['i'] for point in observed['points']],
    }
