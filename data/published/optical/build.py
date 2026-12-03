"""Build Fig. 3 curves from the extracted Arnold & Werner archive, Zenodo 14033026."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np
from scipy.io import loadmat


CHANNELS = {'mw':'微波→微波', 'converted':'微波→光学', 'optical':'光学→光学'}


def build(directory):
    curves = []
    for method, label in [('t1','T₁'),('ramsey','Ramsey')]:
        measured = f'data_{method}_exp.npy'
        predicted = f'data_{method}_fits.npy'
        points = np.load(directory/measured,allow_pickle=False)
        fits = np.load(directory/predicted,allow_pickle=False)
        for idx, (channel,name) in enumerate(CHANNELS.items()):
            curves.append({'id':f'arnold-{channel}-{method}-mean', 'label':f'{label} · {name} · 五窗平均',
                'experiment':method, 'x_label':'延迟时间','x_unit':'μs','y_label':'激发态检出概率','y_unit':'1',
                'x':(points[idx,0]/1000).tolist(),'y':points[idx,1].tolist(),
                'author_simulation':{'x':(fits[idx,0]/1000).tolist(),'y':fits[idx,1].tolist(),
                                     'model':'作者同批拟合 · 五窗平均'},
                'provenance':f'Fig3_T1T2.ipynb；{measured}[{idx}] 和 {predicted}[{idx}]，时间 ns → μs。',
                'raw_sha256':sha256((directory/measured).read_bytes()).hexdigest()})
    groups = defaultdict(list)
    for path in (directory/'Fig_3').glob('*vsTime_400avg/*.mat'):
        channel = 'optical' if path.parent.name.startswith('AllOpt') else (
            'mw' if '_mw_dataset' in path.name else 'converted')
        method = 't1' if 'T1vsTime' in path.parent.name else 'ramsey'
        window = re.match(r'From_(\d+p\d+)_to_(\d+p\d+)ms_',path.name)
        if not window:
            raise ValueError(path.name)
        groups[channel,method].append((*(float(t.replace('p','.')) for t in window.groups()),path))
    if len(groups)!=6 or any(len(windows)!=5 for windows in groups.values()):
        raise ValueError('Expected 2 methods × 3 readout schemes × 5 acquired windows')
    for (channel,method), windows in sorted(groups.items()):
        condition = f'arnold-{channel}-{method}'
        prev_end = -1
        for idx,(start,end,path) in enumerate(sorted(windows),1):
            if start<prev_end or end<=start:
                raise ValueError(f'Acquisition windows overlap: {path.name}')
            prev_end=end
            data = loadmat(path,variable_names=['xdatafit','ydatafit'],squeeze_me=True)
            curves.append({'id':f'{condition}-w{idx}', 'label':f'{"T₁" if method=="t1" else "Ramsey"} · {CHANNELS[channel]} · 第 {idx} 窗',
                'experiment':method,'model_kind':'decay' if method=='t1' else 'damped_cosine','condition_id':condition,
                **({'calibration_curve_id':condition+'-w1'} if idx>1 else {}),
                'x_label':'延迟时间','x_unit':'μs','y_label':'读出投影','y_unit':'a.u.',
                'x':(data['xdatafit']/1000).tolist(),'y':data['ydatafit'].tolist(),
                'description':f'采集时段 {start/3600000:.2f}–{end/3600000:.2f} h。保留该读出路径的原始投影单位。',
                'provenance':f'{path.relative_to(directory).as_posix()}；xdatafit（ns → μs）及 ydatafit（供拟合的实测投影）。',
                'raw_sha256':sha256(path.read_bytes()).hexdigest()})
    return {'sources':[{'id':'arnold-optical-readout', 'title':'All-optical superconducting qubit readout',
        'authors':'Georg Arnold, Thomas Werner 等（数据发布者）', 'year':2025,
        'paper_url':'https://doi.org/10.1038/s41567-024-02741-4', 'data_url':'https://zenodo.org/records/14033026',
        'license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/',
        'description':'三种读出路径各有五个分时采集窗口。首窗冻结模型，后四窗逐次验证。各窗沿用作者的读出投影，跨窗残差也包含读出漂移。图 3 的五窗平均另与作者同批拟合比较。','curves':curves}]}


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory',type=Path,help='Extracted AllopticalSCQreadout_data directory')
    Path(__file__).with_name('manifest.json').write_text(json.dumps(build(parser.parse_args().directory),
        ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
