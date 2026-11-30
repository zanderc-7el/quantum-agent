"""Queue ordering, shared-device leasing and attention checkpoints.

No method here starts an acquisition; they only read the ledger and, for
_attention, persist why the run now needs a human.
"""
from contextlib import nullcontext
from copy import deepcopy

from .workspace import device_fault_blocks, device_key

TERMINAL = {'completed', 'failed', 'aborted'}


class WorkflowQueue:
    def _queued_workflows(self, rt=None):
        """FIFO authorized turns; reads only and never grants a missing permit."""
        workflows = self.store.workflows(rt)
        eligible = [wf for wf in workflows if wf['status'] == 'queued']
        def key(wf):
            permit = wf.get('manualStep') or wf.get('rbDiagnostic') or {}
            at = wf.get('queueEnteredAt') or (permit.get('createdAt') if permit.get('state') == 'queued' else None)
            return (at or wf.get('updatedAt') or wf['createdAt'], wf['createdAt'], wf['id'])
        return sorted(eligible, key=key)

    def _shared_blocker(self, workflow, workflows):
        group = device_key(workflow.get('configurationBinding', {}).get('profile', self.profile))
        return next((w for w in workflows if w['id'] != workflow['id'] and w.get('mode') == 'real'
                     and device_fault_blocks(w)
                     and device_key(w.get('configurationBinding', {}).get('profile', self.profile)) == group), None)

    def _pause_shared_queue(self, *, _rt=None):
        with (nullcontext(_rt) if _rt is not None else self.store.transaction()) as rt:
            workflows = self.store.workflows(rt)
            for wf in workflows:
                if wf['mode'] != 'real' or wf['status'] != 'queued':
                    continue
                blocker = self._shared_blocker(wf, workflows)
                if blocker:
                    wf.update(status='paused', engineState='device_queue_paused', deviceBlockerId=blocker['id'])
                    self.store.save(rt, wf, 'device_queue_paused', {'message': '共用设备有待核查事项，队列已暂停', 'blockingWorkflowId':blocker['id']})

    def _device_lease(self, rt):
        group = device_key(self.profile)
        for row in rt.db.execute('SELECT * FROM platform_leases'):
            owner = self.store.get(rt, row['workflow_id'])
            profile = (owner or {}).get('configurationBinding', {}).get('profile', self.profile)
            if row['resource'] == group or device_key(profile) == group:
                return row
        return None

    def _attention(self, workflow_id, state, message, *, node_id=None, preserve_diagnostic_stop=False, shared_device_fault=False, ownership_check=None, decision_revision=None):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            if decision_revision is not None and (wf['revision'] != decision_revision or wf.get('cancelRequested')
                    or wf['status'] in TERMINAL or wf['status'] == 'paused' or wf['engineState'] == 'deciding'):
                return False
            if (preserve_diagnostic_stop and wf.get('rbDiagnostic')
                    and (wf['status'] in ('paused', 'aborted') or wf.get('cancelRequested')
                         or wf.get('engineState') == 'needs_reconciliation')):
                if ownership_check is not None:
                    rt._event(workflow_id,'hardware_ownership_rejected',{'message':message,'nodeId':wf.get('currentNodeId'),
                        'attemptId':next((n.get('latestAttemptId') for n in wf['nodes'] if n['id']==wf.get('currentNodeId')),None),
                        'ownershipCheck':ownership_check})
                return
            if wf['status'] in TERMINAL:
                return
            if node_id is not None:
                self._node(wf, node_id)
                wf['currentNodeId'] = node_id
            wf['status'], wf['engineState'] = 'attention', state
            if shared_device_fault:
                wf['sharedDeviceFault'] = True
            if ownership_check is not None and not wf.get('currentNodeId'):
                wf['ownershipCheck']=deepcopy(ownership_check)
            if wf.get('currentNodeId'):
                node = self._node(wf)
                node['status'], node['engineState'], node['detail'] = 'attention', state, message
                if ownership_check is not None:
                    node['ownershipCheck'] = deepcopy(ownership_check)
            self.store.save(rt, wf, 'attention', {'message': message, **({'ownershipCheck':ownership_check} if ownership_check is not None else {})})
            if device_fault_blocks(wf):
                self._pause_shared_queue(_rt=rt)

    def _cancel_requested(self, workflow_id):
        wf = self.get(workflow_id)
        if wf.get('smartParent'):
            from .smart_science import cancelled
            if cancelled(self, wf):
                return True
        return self.stop_event.is_set() or bool(wf.get('cancelRequested'))
