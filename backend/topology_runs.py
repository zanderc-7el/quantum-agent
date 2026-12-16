"""Resolve a simulation test against the published chip and wiring, never client geometry."""

from .common import APIError, number

# mode, label, optional individual procedure
PROTOCOLS = {
    'cz_full': ('two', 'CZ 全流程', None),
    'tq_cz_chevron': ('two', 'CZ Chevron', 'tq_cz_chevron'),
    'tq_xeb': ('two', '双比特 XEB', 'tq_xeb'),
    'tq_exchange_off': ('two', '耦合器闲置点扫描', 'tq_exchange_off'),
    'single_full': ('single', '单比特标定', None),
    'sq_t1': ('single', '弛豫时间 T₁', 'sq_t1'),
    'sq_rabi_amplitude': ('single', 'Rabi 定幅', 'sq_rabi_amplitude'),
    'batch_full': ('batch', '批量单比特标定', None),
}

# A synthetic device inventory for SIM-20 only. A logical link does not imply
# an addressable coupler. Keep this separate from immutable chip snapshots.
SIM_SOURCE = 'SIM-20 合成示例'
SIM_COUPLERS = {
    'C00': 'Q00-Q01',
    'C01': 'Q01-Q02',
    'C02': 'Q02-Q03',
    'C03': 'Q03-Q04',
    'C04': 'Q04-Q09',
    'C05': 'Q05-Q06',
    'C06': 'Q06-Q07',
    'C07': 'Q07-Q08',
    'C08': 'Q08-Q09',
    'C09': 'Q05-Q10',
    'C10': 'Q10-Q11',
    'C11': 'Q11-Q12',
    'C12': 'Q12-Q13',
    'C13': 'Q13-Q14',
    'C14': 'Q14-Q19',
    'C15': 'Q15-Q16',
    'C16': 'Q16-Q17',
    'C17': 'Q17-Q18',
    'C18': 'Q18-Q19',
    'C19': 'Q00-Q05',
}


def confirmed_pair(layout, ids, edge_id=None):
    matches = [
        e
        for e in layout['edges']
        if (e['id'] == edge_id if edge_id is not None else {e['from'], e['to']} == set(ids))
    ]
    return (
        len(matches) == 1
        and bool(matches[0].get('id'))
        and matches[0].get('kind') == 'coupling'
        and matches[0].get('confirmation') == 'confirmed'
        and bool((matches[0].get('source') or '').strip())
        and {matches[0]['from'], matches[0]['to']} == set(ids)
    )


def simulation_couplers(chip, wiring):
    if not chip.get('simulation') or not wiring.get('simulation') or chip.get('source') != SIM_SOURCE:
        return []
    return [
        {'id': cid, 'edgeId': edge, 'controlLine': 'SIM-Z-' + cid}
        for cid, edge in SIM_COUPLERS.items()
        if confirmed_pair(chip['topology'], edge.split('-'), edge)
        and all(wiring['routes'].get(q) for q in edge.split('-'))
    ]


def resolve_run(body, chip, wiring):
    if body.keys() - {
        'operationId',
        'resourceIds',
        'protocol',
        'chipVersionId',
        'deploymentVersionId',
        'edgeId',
        'couplerId',
        'name',
        'start',
        'manual',
    }:
        raise APIError('TOPOLOGY_INPUT', '仅接受拓扑选测参数。')
    if (
        not chip.get('simulation')
        or not wiring.get('simulation')
        or body.get('chipVersionId') != chip['id']
        or body.get('deploymentVersionId') != wiring['id']
    ):
        raise APIError('TOPOLOGY_VERSION', '模拟芯片或接线版本已变化，请刷新后重新选择。', 409)
    key = body.get('protocol')
    if not isinstance(key, str) or key not in PROTOCOLS:
        raise APIError('TOPOLOGY_PROTOCOL', '请选择支持的模拟测试项目。')
    mode, label, procedure = PROTOCOLS[key]
    if 'manual' in body and (
        body['manual'] is not True or body.get('start') is not False or mode != 'two' or not procedure
    ):
        raise APIError('TOPOLOGY_INPUT', '手动双比特实验只能先创建单项测试草稿。')
    if 'name' in body or 'start' in body:
        if mode != 'two' or not isinstance(body.get('start'), bool):
            raise APIError('TOPOLOGY_INPUT', '双比特工作流需要明确选择创建草稿或创建并运行。')
        if not isinstance(body.get('name', ''), str) or len(body.get('name', '')) > 120:
            raise APIError('TOPOLOGY_INPUT', '请填写 120 个字符以内的任务名称。')
    ids = body.get('resourceIds')
    if (
        not isinstance(ids, list)
        or not all(isinstance(q, str) and q for q in ids)
        or len(set(ids)) != len(ids)
        or (mode == 'two' and len(ids) != 2)
        or (mode == 'single' and len(ids) != 1)
        or (mode == 'batch' and not 2 <= len(ids) <= len(chip['qubits']))
    ):
        raise APIError('TOPOLOGY_SELECTION', '所选比特数量与测试项目不符，或含重复编号。')
    layout = chip['topology']
    for q in ids:
        matches = [v for v in chip['qubits'] if v['id'] == q]
        points = [p for p in layout['nodes'] if p['resourceId'] == q]
        if (
            len(matches) != 1
            or matches[0].get('identityStatus') != 'confirmed'
            or not (matches[0].get('physicalId') or '').strip()
            or len(points) != 1
            or not all(number(points[0].get(k)) for k in ('x', 'y'))
            or not wiring['routes'].get(q)
        ):
            raise APIError('TOPOLOGY_TARGET', '比特缺少已确认的身份、坐标或虚拟接线。', 409)
    edge_id = body.get('edgeId')
    if mode == 'two':
        if not edge_id or not confirmed_pair(layout, ids, edge_id):
            raise APIError('TOPOLOGY_COUPLING', '双比特测试须选择有已确认直连耦合的两个比特。', 409)
    elif edge_id is not None:
        raise APIError('TOPOLOGY_SELECTION', '单比特测试无需耦合线。')
    coupler = None
    if key == 'tq_exchange_off' or 'couplerId' in body:
        matches = [
            c
            for c in simulation_couplers(chip, wiring)
            if c['id'] == body.get('couplerId') and c['edgeId'] == edge_id
        ]
        if len(matches) != 1:
            raise APIError('TOPOLOGY_COUPLER', '请核对虚拟耦合器编号与两端比特，刷新后重新选择。', 409)
        coupler = matches[0]
    return mode, label, procedure, coupler


def validate_pair_start(rt, wf, chip, wiring):
    """Recheck the draft under the same transaction that queues it."""
    target = dict(wf['topologyRun'], resourceIds=wf['resourceIds'])
    line = target.pop('couplerLine', None)
    mode, _, _, coupler = resolve_run(target, chip, wiring)
    if mode != 'two' or line != (coupler and coupler['controlLine']):
        raise APIError('TOPOLOGY_COUPLER', '草稿的耦合器映射已变化，请重新选择比特对。', 409)
    check_idle(rt, target['resourceIds'])


def check_idle(rt, ids):
    active = rt.db.execute("""
        SELECT DISTINCT q.value FROM platform_workflows AS w, json_each(w.payload, '$.resourceIds') AS q
        WHERE json_extract(w.payload, '$.status') IN ('queued','running')
    """)
    busy = set(ids).intersection(row[0] for row in active)
    if busy:
        raise APIError('TOPOLOGY_BUSY', '、'.join(sorted(busy)) + ' 正在执行或等待测试，请稍后重试。', 409)
