"""Rebuild Guo et al. records from the CC BY 4.0 Zenodo v1 numerical files."""

import argparse
from hashlib import md5
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np


RECORD = 'https://zenodo.org/records/20190733'
FILES = {
    'minus_state_short':'939ad44d524d9158b710989976d41cba',
    'minus_state_mid':'03c6f308f20fbf0780fbe9e460a7d641',
    'minus_state_long':'4d1b4498050fd0784800f65c811d615c',
    'only_blue_state_mid':'99262f62af071aae1e6103d1809923e8',
    'only_blue_state_long':'a842ecf6f48732a53f3dd22fe30dde89',
    'plus_state_mid':'8bb45253e033646bb18107aa5a275274',
    'plus_state_long':'e9c06cb7b3d9404a7c019d2071571e77',
}


def read_npz(cache, name, checksum):
    path = cache / name
    if not path.exists():
        with urlopen(f'{RECORD}/files/{name}?download=1', timeout=90) as response:
            path.write_bytes(response.read())
    if md5(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(f'Zenodo checksum mismatch: {name}')
    return np.load(path, allow_pickle=False)


def build(cache):
    curves = []
    for tag, checksum in FILES.items():
        name = f'plot_data_{tag}.npz'
        if tag.startswith('only_blue'):
            figure, target = '2b', '单泵浦 · 反对称 Bell 态'
        elif tag.startswith('minus'):
            figure, target = '3b', '泵浦与损耗 · 反对称 Bell 态'
        else:
            figure, target = '6b', '泵浦与损耗 · 对称 Bell 态'
        window = {'short':'短时', 'mid':'中时', 'long':'长时'}[tag.split('_')[-1]]
        with read_npz(cache, name, checksum) as a:
            for row, y in enumerate(a['fidelity_list_mean']):
                initial = ['gg','eg','ge','ee'][row]
                curves.append({
                    'id':f'guo26-{tag.replace("_","-")}-{initial}', 'experiment':'bell_fidelity',
                    'label':f'{target} · 初态 |{initial}⟩ · {window}',
                    'x_label':'演化时间', 'x_unit':'μs', 'y_label':'目标态保真度', 'y_unit':'1',
                    'x':(a['times']/1000).tolist(), 'y':y.tolist(),
                    'author_simulation':{'x':a['tlist'].tolist(), 'y':a['fidelity_simulation'][row].tolist(),
                                         'model':'作者模拟 · 工程耗散双比特模型'},
                    'provenance':f'图 {figure}；{name}，fidelity_list_mean[{row}] 与 fidelity_simulation[{row}]。原文件全部采样点，实测时间 ns 换算为 μs。',
                    'raw_url':f'{RECORD}/files/{name}', 'file_md5':checksum,
                })
            if tag.startswith('only_blue'):
                for row, state in enumerate(['gg','−','+','ee']):
                    reps = a['obs_list_all'][0,row]
                    curves.append({
                        'id':f'guo26-pop-{tag.split("_")[-1]}-{row}', 'experiment':'population',
                        'label':f'单泵浦 · P({state}) · {window}', 'x_label':'演化时间', 'x_unit':'μs',
                        'y_label':f'态 {state} 布居', 'y_unit':'1', 'x':(a['times']/1000).tolist(),
                        'y':reps.mean(axis=0).tolist(), 'y_error':reps.std(axis=0,ddof=1).tolist(),
                        'error_definition':f'{len(reps)} 次重复的样本标准差',
                        'provenance':f'图 2c；{name}，obs_list_all[0,{row}] 在重复测量轴上取平均。',
                        'comparison_reason':'此处记录各态布居；对应文件中的模型输出为目标态保真度。',
                        'raw_url':f'{RECORD}/files/{name}', 'file_md5':checksum})
    return {'sources':[{
        'id':'guo2026-reservoirs', 'authors':'Qihao Guo, Botao Du, Ruichao Ma', 'year':2026,
        'title':'Entangling Superconducting Qubits via Energy-Selective Local Reservoirs',
        'paper_url':'https://doi.org/10.1103/mr1g-zqtq', 'data_url':RECORD,
        'license':'CC BY 4.0', 'license_url':'https://creativecommons.org/licenses/by/4.0/',
        'description':'双比特纠缠稳态制备。按初态、储备池条件和时间窗对齐作者发布的实测与模拟。另收录单泵浦的分态布居。多条曲线可来自同一次采集。',
        'curves':curves}]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('cache', type=Path, help='Local cache for original Zenodo .npz files')
    cache = parser.parse_args().cache
    cache.mkdir(parents=True, exist_ok=True)
    Path(__file__).with_name('manifest.json').write_text(
        json.dumps(build(cache), ensure_ascii=False, separators=(',',':'), allow_nan=False), encoding='utf-8')
