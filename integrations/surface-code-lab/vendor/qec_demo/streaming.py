"""有界批次采样、在线梯度协方差；不累积全部 shots。"""
import time
import warnings
import numpy as np
import pandas as pd


class OnlineMoments:
    def __init__(self, width):
        if 8*width*width > 64*1024**2:
            raise ValueError('完整协方差矩阵超过 64 MiB；请用 parameters 分组分析局部参数')
        self.n = 0
        self.mean = np.zeros(width)
        self.m2 = np.zeros((width,width))

    def update(self, values):
        count = len(values)
        if not count: return
        mean = values.mean(axis=0)
        centered = values-mean
        delta = mean-self.mean
        total = self.n+count
        self.m2 += centered.T@centered + np.outer(delta,delta)*(self.n*count/total)
        self.mean += delta*(count/total)
        self.n = total

    @property
    def covariance(self):
        return self.m2/(self.n-1)/self.n


def rate_from_counts(n,k):
    p,z = k/n,1.959963984540054
    denom = 1+z*z/n
    centre = (p+z*z/(2*n))/denom
    half = z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/denom
    # Wilson contains the observed proportion analytically. Floating-point
    # cancellation at k=0 or k=n can otherwise give negative plot error bars.
    return dict(shots=n,count=k,rate=p,ci95_low=min(p,max(0.,centre-half)),
                ci95_high=max(p,min(1.,centre+half)))


def sample_stream(exp, shots, seed, batch_size, parameters=(), *, diff=False, circuit=None, raw_dir=None):
    from .experiments import _decode
    sampler = (exp.score_model.dem.compile_sampler(seed=seed) if diff else
               (exp.circuit if circuit is None else circuit).compile_detector_sampler(seed=seed))
    moments = OnlineMoments(len(parameters)) if diff else None
    failures = 0
    # 分组一次编译，之后每个批次只做整数计数。
    groups = exp.score_model.score_groups(parameters) if diff else None
    for start in range(0,shots,batch_size):
        count = min(batch_size,shots-start)
        if diff:
            detectors, observables, faults = sampler.sample(shots=count, return_errors=True)
        else:
            detectors, observables = sampler.sample(shots=count, separate_observables=True)
        failed = _decode(exp,detectors,observables)
        failures += int(failed.sum())
        if diff:
            scores = exp.score_model.scores(faults,parameters,groups=groups)
            moments.update(failed[:,None]*scores)
            if raw_dir is not None:
                np.savez_compressed(raw_dir/f'batch_{start:012d}.npz', faults=faults,
                    detectors=detectors, observables=observables, failed=failed)
    return rate_from_counts(shots,failures),moments


def run_streaming(exp, shots, parameters, methods, step, seed, batch_size, save_raw_shots=False, *, fd_parameters=None):
    from .experiments import ExperimentResult, _seed
    from .noise import add_noise
    fd_parameters = parameters if fd_parameters is None else tuple(fd_parameters)
    start = time.perf_counter()
    raw_dir = None
    if save_raw_shots:
        from .run_store import ACTIVE_RUN, slug
        archive = ACTIVE_RUN.get()
        if archive is None or archive.manifest['status'] != 'running' or 'diff' not in methods:
            raise ValueError('save_raw_shots 需要正式归档并启用 diff')
        raw_dir = archive.path/'data'/'raw_shots'/slug(exp.name)
        raw_dir.mkdir(parents=True,exist_ok=False)
    streams = np.random.SeedSequence(seed).spawn(1+2*len(parameters))
    rate,moments = sample_stream(exp,shots,_seed(streams[0]),batch_size,parameters,diff='diff' in methods,raw_dir=raw_dir)
    rate['sampling'] = 'equivalent_event_dem' if moments is not None else 'stim_circuit'
    rows = []
    covariance = None
    if moments is not None:
        covariance = moments.covariance
        for i,name in enumerate(parameters):
            value,se = moments.mean[i],np.sqrt(max(0.,covariance[i,i]))
            rows.append(dict(method='Diff',parameter=name,estimate=value,se=se,
                ci95_low=value-1.96*se,ci95_high=value+1.96*se,shots=shots,failures=rate['count'],h=np.nan,
                low_counts=min(rate['count'],shots-rate['count'])<30))
    if 'fd' in methods:
        counts = np.full(2*len(fd_parameters),shots//(2*len(fd_parameters)),dtype=int)
        counts[:shots%len(counts)] += 1
        for j,name in enumerate(fd_parameters):
            h = step*exp.hardware.values[name]
            rates = []
            for sign,k in ((1,2*j),(-1,2*j+1)):
                hardware = exp.hardware.updated(**{name:exp.hardware.values[name]+sign*h})
                circuit = exp.rebuild_noisy(hardware).circuit
                r,_ = sample_stream(exp,int(counts[k]),_seed(streams[k+1]),batch_size,circuit=circuit)
                rates.append(r)
            plus,minus = rates
            value = (plus['rate']-minus['rate'])/(2*h)
            se = np.sqrt(sum(r['rate']*(1-r['rate'])/(r['shots']-1) for r in rates))/(2*h)
            rows.append(dict(method='FD',parameter=name,estimate=value,se=se,
                ci95_low=value-1.96*se,ci95_high=value+1.96*se,shots=int(sum(counts[2*j:2*j+2])),
                failures=plus['count']+minus['count'],h=h,shots_plus=plus['shots'],shots_minus=minus['shots'],
                rate_plus=plus['rate'],rate_minus=minus['rate'],failures_plus=plus['count'],failures_minus=minus['count'],
                low_counts=any(min(r['count'],r['shots']-r['count'])<30 for r in rates)))
    table = pd.DataFrame(rows)
    if len(table) and table.low_counts.any():
        warnings.warn('部分导数估计的成功或失败计数少于 30；建议增加 shots。')
    settings = dict(shots=shots,parameters=list(parameters),fd_parameters=list(fd_parameters),methods=list(methods),fd_relative_step=step,
        seed=int(seed),batch_size=batch_size,store_contributions=False,save_raw_shots=save_raw_shots,decoder=exp.decoder.kind,
        baseline_shots=shots,fd_total_shots=shots if 'fd' in methods else 0,
        total_simulated_shots=shots*(1+int('fd' in methods)))
    return ExperimentResult(exp,rate,table,None,settings,time.perf_counter()-start,covariance)
