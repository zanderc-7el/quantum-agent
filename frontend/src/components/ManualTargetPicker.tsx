import { useEffect, useId, useRef, useState } from 'react';
import { Network, X } from 'lucide-react';
import type { Configuration } from '../lib/workspaceGateway';
import type { Coupler, Layer, publishedMap } from '../lib/topologyTesting';
import CouplingMap from './CouplingMap';
import './topology-testing.css';

export type ManualMap = ReturnType<typeof publishedMap> & {
  chip: Configuration;
  devices: Map<string, Coupler>;
};

interface Props {
  map: ManualMap;
  coupler?: boolean;
  value: string;
  disabled?: boolean;
  initialOpen?: boolean;
  onClose?(): void;
  onPick(id: string): void;
}

// This only edits the calling field. The host form owns add, save and run.
export default function ManualTargetPicker({ map, coupler, value, disabled, initialOpen, onClose, onPick }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [open, setOpen] = useState(!!initialOpen);
  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal();
  }, [open]);
  const [layer, setLayer] = useState<Layer>('t1_us');
  const { chip, nodes, edges, devices } = map;
  const device = coupler && [...devices.values()].find(item => item.id === value);
  const ids = device ? [device.edge.from, device.edge.to] : !coupler && value ? [value] : [];
  const pick = (id: string) => {
    if (disabled) return;
    onPick(id);
    dialog.current?.close();
  };
  return <>
    <button type="button" className="mw-pick-target" aria-haspopup="dialog"
      disabled={disabled || !(coupler ? devices.size : nodes.length)}
      onClick={() => setOpen(true)}>
      <Network size={14}/>从拓扑图选择
    </button>
    <dialog ref={dialog} className="mw-picker-map qt-workspace" aria-labelledby={title}
      onClose={() => { setOpen(false); onClose?.(); }}>
      <header>
        <h3 id={title}>{coupler ? '选择耦合器' : '选择比特'}</h3>
        <button type="button" className="icon-button" aria-label="关闭拓扑图" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </header>
      {open && <CouplingMap chip={chip} nodes={nodes} edges={edges} compact
        mode={coupler ? 'two' : 'single'} devices={coupler ? devices : undefined} field={coupler ? 'coupler' : 'qubit'}
        ids={ids} busy={new Set()} locked={!!disabled} layer={layer} onLayer={setLayer} xeb={new Map()}
        onSite={pick} onLink={edge => { const item = devices.get(edge.id); if (item) pick(item.id); }}/>}
    </dialog>
  </>;
}
