"""Read-only authentication of frozen Rabi16 receipts after a project move."""
from pathlib import Path, PureWindowsPath

from adapters.arclight_rabi16_runtime import execute_worker as native, policy
from .common import APIError
from .evidence_paths import evidence_path


def verify(root, folder, plan, completion, registered):
    def require(value, reason):
        if not value:
            raise APIError('EXECUTION_VERSION_EVIDENCE', reason, 409)

    folders = completion.get('folders')
    require(isinstance(folders, list) and len(folders) == 1, '分块回执缺少唯一采集目录')
    job = evidence_path(root, folders[0], parent=folder / 'results')
    if Path(folders[0]) == job:
        return native.validate_sampling_receipt(folder, plan, completion, registered_artifacts=registered)

    # The frozen validator uses absolute file names both for opening files and
    # for hashing its final evidence inventory. Preserve the originally signed
    # names for identity, and relocate only the actual reads.
    frozen = completion.get('files')
    require(isinstance(frozen, list) and 0 < len(frozen) <= policy.MAX_REGISTERED_ARTIFACTS,
            '原始分块回执文件数量无效')
    declared = {}
    for original in frozen:
        local = evidence_path(root, original, parent=folder)
        name = str(PureWindowsPath(original))
        require(local not in declared or declared[local] == name, '回执含有位置冲突的同名文件')
        declared[local] = name
    recorded = {}
    for artifact in registered:
        name, sha = artifact['name'], artifact['sha256']
        require(name not in recorded or recorded[name] == sha, '登记的分块证据重名且摘要不同')
        recorded[name] = sha

    receipt = evidence_path(root, folder / 'sampling_receipt.json', parent=folder)
    completed = evidence_path(root, folder / 'completion.json', parent=folder)
    require(policy.digest(native.read(completed)) == policy.digest(completion), '原始完成回执内容发生变化')
    # The frozen implementation constructs the expected per-row names itself.
    # Ensure those names cannot escape this operation through filesystem links.
    evidence_path(root, folder / 'plan.json', parent=folder)
    for count, child in enumerate(job.iterdir(), 1):
        require(count <= policy.MAX_REGISTERED_ARTIFACTS, '原始分块目录超过核验上限')
        require(evidence_path(root, child, parent=job) == child, '原始分块文件含有重定向')
    expected, files = native._sampling_evidence(folder, plan, {**completion, 'folders': [str(job)]})
    require(policy.digest(native.read(receipt)) == policy.digest(expected), '回执与实际 ADC 分块证据不符')
    summary = {'schema': expected['schema'], 'sha256': native.sha(receipt),
               **{k: expected[k] for k in ('totalRows','blocksPerPoint','shotsPerBlock','totalShots')}}
    require(completion.get('samplingReceipt') == summary, '回执与已冻结的分块采样汇总不符')
    checked = {}
    for path in (*map(Path, files), receipt, completed):
        require(path in declared, '已冻结文件清单缺少分块证据')
        actual = native.sha(path)
        require(recorded.get(path.name) == actual, '原始采集文件与登记摘要不符')
        checked[declared[path]] = actual
    return {'status': 'valid', 'policy': policy.POLICY, 'receiptSha256': summary['sha256'],
            'totalShots': expected['totalShots'], 'checkedFiles': checked, 'evidenceSha256': policy.digest(checked)}
