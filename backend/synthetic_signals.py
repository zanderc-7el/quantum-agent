"""Deterministic, illustrative traces for the offline SIM-20 UI only."""

import math
import random

from .common import digest, now


def response(wf, node, reference=None):
    key, q, p = node['procedureId'], node['resourceId'], node['parameters']
    seed = digest([wf['id'], node['id'], p])
    rng = random.Random(seed)
    i = int(q[1:])
    mate = int(wf['resourceIds'][-1][1:])
    xy, ro = p['drive_hz'] / 1e9, p['readout_hz'] / 1e9
    amp, width = p['drive_amp'], p['drive_length_s'] * 1e9
    # Hold the virtual device fixed when changing the scan center or pulse area.
    nominal = reference or p
    pi_area = nominal['drive_amp'] * nominal['drive_length_s'] * 1e9
    t1, t2 = p['t1_us'], p['t2_us']
    shots, n = int(p['shots']), int(p['points'])
    pi, sin, cos, exp = math.pi, math.sin, math.cos, math.exp
    noise = 0.011 * math.sqrt(1024 / shots)
    series, metrics, units = [], {}, {}

    def metric(label, value, unit):
        metrics[label] = round(value, 6)
        units[label] = unit

    def scan(label, a, b, xunit, fn, yunit='P(1)', sigma=noise, count=n):
        xs = [a + (b - a) * j / (count - 1) for j in range(count)]
        ys = [fn(x) + rng.gauss(0, sigma) for x in xs]
        if yunit.startswith('P(') or yunit == '保真度':
            ys = [max(0, min(1, v)) for v in ys]
        series.append(
            {
                'name': label,
                'x': [round(x, 9) for x in xs],
                'y': [round(y, 7) for y in ys],
                'xUnit': xunit,
                'yUnit': yunit,
            }
        )

    if key == 'ro_resonator_survey':
        half = p.get('span_hz', 12e6) / 2e9
        f = nominal['readout_hz'] / 1e9 + (i % 5 - 2) * 0.00015
        scan(
            '读出腔传输谱',
            ro - half,
            ro + half,
            'GHz',
            lambda x: -0.5 - 15 / (1 + ((x - f) / 0.0009) ** 2),
            'S₂₁ (dB)',
            noise * 6,
        )
        metric('腔频率', series[0]['x'][series[0]['y'].index(min(series[0]['y']))], 'GHz')
        metric('最低传输', min(series[0]['y']), 'dB')
    elif key in ('sq_spectroscopy', 'sq_shelve_spectrum12', 'sq_flux_point_recheck'):
        f = xy - (0.23 if key == 'sq_shelve_spectrum12' else 0)
        scan(
            '跃迁谱',
            f - p.get('span_hz', 24e6) / 2e9,
            f + p.get('span_hz', 24e6) / 2e9,
            'GHz',
            lambda x: 0.055 + 0.86 / (1 + ((x - f) / 0.0013) ** 2),
        )
        metric('中心频率', f, 'GHz')
    elif key in (
        'sq_rabi_amplitude',
        'sq_shape_rabi_amplitude',
        'sq_shape_rabi_amplitude_repeat5',
        'sq_shelve_rabi12',
    ):
        a = pi_area / width * (0.78 if key == 'sq_shelve_rabi12' else 1)
        repeats = 5 if key.endswith('repeat5') else 1
        scan(
            '驱动幅度与激发概率',
            p.get('amp_start', 0),
            p.get('amp_stop', 0.98),
            '幅度 (a.u.)',
            lambda x: 0.027 + 0.933 * sin(repeats * pi * x / (2 * a)) ** 2,
        )
        metric('π 脉冲幅度', a, 'a.u.')
        metric('π 脉冲时长', width, 'ns')
    elif key == 'sq_rabi_time':
        width = pi_area / amp
        scan(
            '脉冲时长与激发概率',
            p.get('start_s', 0) * 1e9,
            p.get('stop_s', 2.4e-7) * 1e9,
            'ns',
            lambda x: 0.5 - 0.468 * exp(-x / 1400) * cos(pi * x / width),
        )
        metric('π 脉冲时长', width, 'ns')
    elif key in ('ro_iq01', 'sq_shelve_readout_compare'):
        for state in [0, 1]:
            mu = 0.48 * (2 * state - 1)
            scan(
                f'制备 |{state}⟩ · I 分量分布',
                -1.25,
                1.25,
                'I (mV)',
                lambda x, mu=mu: max(0, shots * 0.075 * exp(-0.5 * ((x - mu) / 0.23) ** 2)),
                '计数',
                0.2,
            )
            series[-1]['y'] = [max(0, round(y)) for y in series[-1]['y']]
        metric('读出保真度', p['assignment_pct'], '%')
    elif key == 'ro_optimize':
        scan(
            '读出幅度优化',
            0.1,
            0.96,
            '幅度 (a.u.)',
            lambda x: p['assignment_pct'] / 100 - 0.92 * (x - p['readout_amp']) ** 2,
            '保真度',
            noise / 3,
        )
        metric('推荐读出幅度', p['readout_amp'], 'a.u.')
        metric('读出保真度', p['assignment_pct'], '%')
    elif key == 'ro_power_shift':
        scan('读出功率频移', 0.04, 0.96, '幅度 (a.u.)', lambda x: ro * 1e3 - 2.1 * x * x, '频率 (MHz)')
        metric('最大频移', 2.1, 'MHz')
    elif key in ('sq_t1', 'sq_cpmg', 'sq_ramsey', 'sq_echo'):
        tau = {'sq_t1': t1, 'sq_cpmg': t2, 'sq_ramsey': t2 * 0.51, 'sq_echo': t2 * 0.84}[key]

        def decay(x):
            if key == 'sq_t1':
                return 0.023 + 0.947 * exp(-x / tau)
            return 0.5 + 0.46 * exp(-x / tau) * (cos(2 * pi * 0.145 * x) if key == 'sq_ramsey' else 1)

        scan('延迟扫描', p.get('start_s', 0) * 1e6, p.get('stop_s', 90e-6) * 1e6, '延迟 (μs)', decay)
        metric('T₁' if key == 'sq_t1' else 'T₂', tau, 'μs')
    elif key in ('sq_rb', 'sq_drag_irb', 'tq_xeb'):
        pair = key == 'tq_xeb'
        f = (0.968 if pair else 0.9965) - 0.0002 * ((i + mate) % 10)
        scan(
            '交叉熵基准' if pair else '随机基准',
            1,
            100 if pair else 400,
            '深度',
            lambda x: f**x if pair else 0.5 + 0.49 * f**x,
            '归一化对比度' if pair else 'P(0)',
            noise,
            21,
        )
        metric('衰减系数', f, '')
    elif key in ('sq_flux_map', 'ro_flux_scan'):
        f = ro if key == 'ro_flux_scan' else xy
        scan(
            '偏置扫描 · 共振频率切片',
            -0.5,
            0.5,
            '偏置 (Φ₀)',
            lambda x: f - 0.24 * sin(pi * x) ** 2,
            '频率 (GHz)',
            0.0007,
        )
        metric('参考频率', f, 'GHz')
    elif key == 'tq_exchange_off':
        line = (wf.get('topologyRun') or {}).get('couplerLine', '')
        # Keep the original replay model for workflows without an explicit device.
        offset = 0.015 * (i - mate)
        if line:
            # One virtual idle point per link, independent of A/B selection order.
            a, b = sorted((i, mate))
            offset = ((7 * a + 3 * b) % 19 - 9) / 60
        scan(
            '闲置点交换',
            -0.5,
            0.5,
            (line + ' 偏置 (Φ₀)').strip(),
            lambda x: abs(4.8 * (x - offset)),
            '交换强度 (MHz)',
        )
        if line:
            trace = series[-1]
            trace['y'] = [abs(v) for v in trace['y']]
            minimum = min(trace['y'])
            metric('闲置点', trace['x'][trace['y'].index(minimum)], 'Φ₀')
            metric('最小交换强度', minimum, 'MHz')
        else:
            metric('闲置点', offset, 'Φ₀')
    elif key == 'tq_cz_chevron':
        period = 66 + (i + mate) % 17
        scan(
            'CZ 粗扫 · 共振处切片',
            0,
            210,
            '时长 (ns)',
            lambda x: 0.49 + 0.47 * cos(2 * pi * x / period) * exp(-x / 400),
        )
        metric('首个返回周期', period, 'ns')
    elif key in ('tq_cz_amplitude_fine', 'tq_cz_detune_fine', 'tq_optimizer'):
        if key == 'tq_cz_detune_fine':
            scan('失谐与条件相位', -10, 10, '失谐 (MHz)', lambda x: pi + 0.13 * x, '相位 (rad)')
            metric('条件相位', pi, 'rad')
        elif key == 'tq_optimizer':
            scan('参数寻优', 1, 25, '迭代轮次', lambda x: 0.982 - 0.164 * exp(-x / 5), '保真度', 0.001, 25)
            metric('最优值', max(series[-1]['y']) * 100, '%')
        else:
            a = 0.29 + 0.004 * (i + mate)
            scan('幅度精调', 0.18, 0.55, '幅度 (a.u.)', lambda x: 0.014 + 3.1 * (x - a) ** 2, 'P(2)', 0.002)
            metric('参考幅度', a, 'a.u.')
    elif key in ('sq_drag_scan', 'sq_drag_half_scan'):
        scan(
            'DRAG 泄漏扫描',
            -1.8,
            0.4,
            'DRAG 系数',
            lambda x: 0.003 + 0.052 * (x + 0.61) ** 2,
            'P(2)',
            0.0009,
        )
        metric('最小泄漏系数', -0.61, '')
    elif key in ('sq_allxy', 'sq_shape_half_verify'):
        scan(
            '门序列检查',
            1,
            21,
            '序列编号',
            lambda x: 0.02 if x <= 5 else 0.5 if x <= 17 else 0.98,
            count=21,
        )
        metric('序列数', 21, '组')
    else:
        raise ValueError(f'未实现的模拟方法 {key}')
    return {
        'dataKind': 'simulated',
        'sourceRunId': 'sim-' + seed[:18],
        'acquiredAt': now(),
        'methodLabel': node['label'],
        'parameters': p,
        'series': series,
        'metrics': metrics,
        'units': units,
        'artifacts': [],
        'provenance': {'kind': 'synthetic', 'model': 'SIM-20/1', 'freshAcquisition': False},
        'quality': {
            'status': 'unverified',
            'reasons': ['合成示例曲线，仅供本机演示。未连接仪器，未进行实测验收。'],
        },
    }
