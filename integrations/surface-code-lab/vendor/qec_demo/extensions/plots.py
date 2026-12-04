"""Actual-duration plots, separate from the existing non-time-scaled ID diagram."""


def plot_schedule(prepared, *, ticks=range(5), show_ids=False):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    prepared.assert_current()
    selected = set(ticks)
    ops = prepared.schedule.operations
    ops = ops[ops.tick.isin(selected)]
    waits = prepared.schedule.waits
    waits = waits[waits.tick.isin(selected)]
    if ops.empty:
        raise ValueError('所选 tick 没有物理操作')
    qubits = sorted({int(q) for qs in ops.qubits for q in qs.split(',')} | set(waits.qubit))
    y = {q:i for i,q in enumerate(qubits)}
    fig, ax = plt.subplots(figsize=(12,max(3,len(qubits)*.35)),layout='constrained')
    colors = {'H':'#4c78a8','CZ':'#8064a2','R':'#59a14f','MR':'#e15759','M':'#e15759'}
    for row in ops.itertuples():
        for q in map(int,row.qubits.split(',')):
            ax.broken_barh([(row.start_ns,row.duration_ns)],(y[q]-.32,.64),facecolors=colors.get(row.name,'#777777'))
            label = row.name + ('\n'+row.operation_id if show_ids else '')
            ax.text(row.start_ns+row.duration_ns/2,y[q],label,ha='center',va='center',fontsize=7,color='white',clip_on=True)
    for row in waits.itertuples():
        ax.broken_barh([(row.start_ns,row.duration_ns)],(y[row.qubit]-.22,.44),facecolors='#f2cf5b',alpha=.8)
    for row in prepared.schedule.layers[prepared.schedule.layers.tick.isin(selected)].itertuples():
        ax.axvline(row.start_ns,color='#aaaaaa',lw=.6)
        ax.text(row.start_ns,len(qubits)-.25,f't{row.tick}',fontsize=8,ha='left')
    ax.set_yticks(range(len(qubits)),[f'q{q}' for q in qubits])
    ax.set_xlabel('Time (ns)'); ax.set_ylim(-.6,len(qubits)+.2)
    mode = prepared.config['device']['mode']
    ax.set_title('Device timing' if mode=='timed' else 'Timing preview only (legacy noise is unchanged)')
    ax.legend(handles=[Patch(facecolor='#4c78a8',label='Physical operation'),Patch(facecolor='#f2cf5b',label='Waiting interval')],
              loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    return fig
