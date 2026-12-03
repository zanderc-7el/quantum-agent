"""Rebuild from Caune et al., Zenodo 13961130, CC BY 4.0."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


RECORD = 'https://zenodo.org/records/13961130'
FILES = {
    'figS4d_t1_time_fitting.csv': ('反馈实验参考比特 · T₁', 'adb06c6532ca2b3c48979bf25dea3be1'),
    'lep_fpga.txt': ('FPGA 实时解码', '0a27b8bf75f8fc2bc1aeb8803240ae83'),
    'lep_mwpm.txt': ('最小权完美匹配', '038321fc4fe983235dea6020cbc70ff3'),
    'lep_belief_matching.txt': ('Belief matching', '1022c52a26bacc13588887bb14b3eed9'),
    'lep_mwpm_soft_info_pairwise_correlation_graph.txt': ('软信息匹配 · 无重置', '7b25e188aa2b01ddb7b938a04cec0644'),
    'lep_mwpm_soft_info_pairwise_correlation_graph_with_resets.txt': ('软信息匹配 · 有重置', 'e2ab588f83c33336ad8190ceb053156b'),
}


def build(cache):
    curves = []
    for name, (label,checksum) in FILES.items():
        path = cache/name
        if not path.exists():
            with urlopen(f'{RECORD}/files/{name}?download=1', timeout=60) as r:
                path.write_bytes(r.read())
        if hashlib.md5(path.read_bytes()).hexdigest()!=checksum:
            raise ValueError(f'Zenodo checksum mismatch: {name}')
        if name.endswith('.csv'):
            rows = list(csv.DictReader(path.read_text().splitlines()))
            x = [float(r['delay_time']) for r in rows]
            y, error = zip(*(map(float,r['excited_state_population'].split('+/-')) for r in rows))
            metadata = {'experiment':'t1','model_kind':'decay','x_unit':'μs','x_label':'延迟时间','y_label':'激发态布居',
                        'provenance':f'{name}；附图 S4d，delay_time 和 excited_state_population（原表均值及 ± 不确定度）。'}
        else:
            x,y,error = zip(*(map(float,line.split()) for line in path.read_text().splitlines()[1:] if line.strip()))
            metadata = {'experiment':'logical_error','x_unit':'轮','x_label':'解码轮数','y_label':'逻辑错误概率',
                        'provenance':f'{name}；原表索引、lep 和 err 三列。各解码器可能使用同一组综合征测量。',
                        'comparison_reason':'这条曲线来自真实综合征的解码结果；缺少同设置的独立模拟。'}
        curves.append({'id':'caune24-'+path.stem.replace('_','-'), 'label':label, 'y_unit':'1',
            'x':list(x), 'y':list(y), 'y_error':list(error), 'error_definition':'作者原表提供的不确定度',
            'raw_url':f'{RECORD}/files/{name}', 'file_md5':checksum, **metadata})
    return {'sources':[{'id':'caune2024-feedback','title':'Demonstrating real-time and low-latency quantum error correction with superconducting qubits',
        'authors':'Laura Caune, Luka Skoric, Nick S. Blunt 等', 'year':2024, 'paper_url':'https://arxiv.org/abs/2410.05202',
        'data_url':RECORD, 'license':'CC BY 4.0', 'license_url':'https://creativecommons.org/licenses/by/4.0/',
        'description':'Ankaa-2 反馈实验的参考 T₁ 及八比特稳定性实验。可比较有效弛豫模型，或分别查看不同解码条件下的逻辑错误概率。', 'curves':curves}]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('cache', type=Path)
    cache = parser.parse_args().cache
    cache.mkdir(parents=True,exist_ok=True)
    Path(__file__).with_name('manifest.json').write_text(json.dumps(build(cache),ensure_ascii=False,
        separators=(',',':'),allow_nan=False),encoding='utf-8')
