"""Stim 电路构造与可选 notebook 显示；Stim/IPython 按需导入。"""
import re
import numpy as np
from .models import parameter_vector, as_binary


def show_circuit_ids(source, **options):
    """显示带操作/噪声位置 ID 的编辑草稿或 Experiment。"""
    from .circuit_ids import show_circuit_ids as render
    return render(source, **options)


def circuit_svg(circuit, kind='timeline-svg', **options):
    '返回 SVG 字符串。circuit 为 Stim Circuit；kind 为 Stim 图类型，options 原样传给 diagram（例如 tick）。'
    svg = str(circuit.diagram(kind, **options))
    # 白色背景让深色主题下的导线和文字也清楚可见。
    return svg.replace('>', '><rect width="100%" height="100%" fill="white"/>', 1)


def show_circuit(circuit, kind='timeline-svg', **options):
    '在 notebook 显示 SVG；参数同 circuit_svg。此函数才导入 IPython；统计代码不依赖它。'
    from IPython.display import HTML, display
    svg = circuit_svg(circuit, kind, **options)
    width, height = map(float, re.search(r'viewBox="([^"]+)"', svg).group(1).split()[2:])
    svg = svg.replace('<svg ', f'<svg width="{width*0.75}" height="{height*0.75}" '
                      'style="max-width:none;flex-shrink:0" ', 1)
    display(HTML('<div style="overflow-x:auto;background:white">' + svg + '</div>'))


def measure_check(circuit, data_qubits, ancilla, pauli, readout_error=0.0):
    """用一个理想辅助比特测量一项 Z 或 X 稳定子。"""
    circuit.append('R' if pauli == 'Z' else 'RX', [ancilla])
    circuit.append('TICK')
    for q in data_qubits:
        # Z 检查：data -> ancilla；X 检查：ancilla -> data。
        pair = [int(q), ancilla] if pauli == 'Z' else [ancilla, int(q)]
        circuit.append('CX', pair)
    # M(p)/MX(p) 中的 p 只翻转记录的读数，对应模型的经典读出错误。
    circuit.append('M' if pauli == 'Z' else 'MX', [ancilla], readout_error)
    circuit.append('TICK')


def make_bell_circuit(parameter_names, p, rounds):
    '返回 Stim Bell 电路；名称为序列，p 支持向量/dict/Series，rounds 为正整数；不执行采样。'
    import stim
    params = dict(zip(parameter_names, parameter_vector(p, parameter_names)))
    circuit = stim.Circuit()
    for q, xy in enumerate([(0, 0), (2, 0), (1, -1), (1, 1)]):
        circuit.append('QUBIT_COORDS', [q], xy)
    circuit.append('R', [0, 1])
    circuit.append('H', [0])
    circuit.append('CX', [0, 1])                 # |00> -> |Phi+>
    circuit.append('TICK')
    for r in range(rounds):
        circuit.append('X_ERROR', [0, 1], params['p_X'])
        circuit.append('Z_ERROR', [0, 1], params['p_Z'])
        circuit.append('TICK')
        for a, (pauli, name) in enumerate([('Z', 'p_mZZ'), ('X', 'p_mXX')]):
            measure_check(circuit, [0, 1], 2+a, pauli, params[name])
            circuit.append('DETECTOR', [stim.target_rec(-1)], [r, a])
    circuit.append('MPP', [stim.target_z(0), stim.target_combiner(), stim.target_z(1)])
    circuit.append('OBSERVABLE_INCLUDE', [stim.target_rec(-1)], 0)
    circuit.append('MPP', [stim.target_x(0), stim.target_combiner(), stim.target_x(1)])
    circuit.append('OBSERVABLE_INCLUDE', [stim.target_rec(-1)], 1)
    return circuit


def make_d3_circuit(parameter_names, p, hx, hz, lx, lz, basis='Z'):
    '返回 Stim d=3 电路；矩阵支持列表/数组，p 支持向量/dict/Series；basis 为 Z 或 X；不执行采样。'
    if basis not in ('Z', 'X'):
        raise ValueError('basis 必须为 Z 或 X')
    import stim
    params = dict(zip(parameter_names, parameter_vector(p, parameter_names)))
    hx, hz = as_binary(hx, 'hx'), as_binary(hz, 'hz')
    lx, lz = np.asarray(lx), np.asarray(lz)
    n = hx.shape[1]
    logical = lz if basis == 'Z' else lx
    def pauli_string(row, pauli):
        return stim.PauliString(''.join(pauli if bit else '_' for bit in row))

    # 8 个稳定子 + 1 个逻辑本征值，唯一确定一个 9 比特纯态。
    stabilizers = [pauli_string(row, 'Z') for row in hz]
    stabilizers += [pauli_string(row, 'X') for row in hx]
    stabilizers.append(pauli_string(logical, basis))
    preparation = stim.Tableau.from_stabilizers(stabilizers).to_circuit('elimination')

    circuit = stim.Circuit()
    for q in range(n):
        circuit.append('QUBIT_COORDS', [q], [2*(q % 3), 2*(q // 3)])
    circuit.append('R', list(range(n)))
    circuit += preparation
    circuit.append('TICK')                      # tick 1：理想编码完成
    circuit.append('X_ERROR', list(range(n)), params['p_X'])
    circuit.append('Z_ERROR', list(range(n)), params['p_Z'])
    circuit.append('TICK')

    checks = [('Z', row) for row in hz] + [('X', row) for row in hx]
    for j, (pauli, row) in enumerate(checks):
        support = np.flatnonzero(row)
        xy = np.array([[2*(q % 3), 2*(q // 3)] for q in support]).mean(axis=0)
        circuit.append('QUBIT_COORDS', [n+j], xy)
        measure_check(circuit, support, n+j, pauli)
        circuit.append('DETECTOR', [stim.target_rec(-1)], [*xy, 0])

    circuit.append('M' if basis == 'Z' else 'MX', list(range(n)))
    record = [stim.target_rec(int(q)-n) for q in np.flatnonzero(logical)]
    circuit.append('OBSERVABLE_INCLUDE', record, 0)
    return circuit
