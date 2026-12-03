from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.common import APIError, ROOT
from backend import qutip_sources as archives


class SourcePairRules(unittest.TestCase):
    def test_distinct_operations_of_the_same_attempt_may_be_used_for_calibration_and_prediction(self):
        measure = dict(stage='measure', operationId='attempt-x/measure', attemptId='attempt-x',
                       procedureId='sq_rabi_amplitude', orderedQubits=['Q11'],
                       chipId='chip', chipVersionId='version')
        verify = dict(measure, stage='verify', operationId='attempt-x/verify')
        archives.validate_pair(measure, verify)
        for wrong in (measure, dict(verify, orderedQubits=['Q18']), dict(verify, chipVersionId='next'),
                      dict(verify, operationId=measure['operationId'])):
            with self.assertRaisesRegex(APIError, '校准须使用首测'):
                archives.validate_pair(measure, wrong)

    def test_unknown_id_cannot_access_a_path(self):
        with self.assertRaisesRegex(APIError, '没有找到该采集来源'):
            archives.plan(ROOT, 'q11-rabi-amplitude-../plan.json')


@unittest.skipUnless(archives._archive(ROOT).is_dir(), 'Q11 采集交付包未安装')
class OfficialQ11Archive(unittest.TestCase):
    def test_control_plan_never_opens_target_observation_files(self):
        with patch.object(archives, '_read', wraps=archives._read) as read:
            measure, verify = (archives.plan(ROOT, archives.PREFIX + stage) for stage in ('measure', 'verify'))
        archives.validate_pair(measure, verify)
        self.assertEqual({call.args[2] for call in read.call_args_list}, {'plan.json', 'compiled_plan.json'})
        self.assertEqual(measure['attemptId'], verify['attemptId'])
        self.assertNotEqual(measure['operationId'], verify['operationId'])
        self.assertNotEqual(measure['planHash'], verify['planHash'])
        self.assertEqual(measure['controls'], verify['controls'])
        self.assertEqual(verify['axes'][0]['name'], 'drive_amplitude')
        self.assertEqual(verify['axes'][0]['unit'], 'a.u.')
        axis = verify['axes'][0]['values']
        self.assertEqual((len(axis), axis[0], axis[-1]), (41, .02, .98))
        controls = verify['controls']
        self.assertAlmostEqual(controls['durationS'] * 1e9, 330.5)
        self.assertEqual((controls['repeats'], controls['captures'],
                          controls['blocksPerCapture'], controls['shotsPerBlock']), (5, 2, 8, 2000))
        self.assertEqual(controls['readoutHz'], 7009610000.0)
        self.assertEqual(controls['controlReadoutGapS'], 3e-7)

    def test_observation_rebuilds_iq_by_scan_point_and_preserves_native_capture_order(self):
        for source in (archives.plan(ROOT, archives.PREFIX + stage) for stage in ('measure', 'verify')):
            with self.subTest(stage=source['stage']):
                raw = archives.observations(ROOT, source['id'], source)
                points = raw['points']
                self.assertEqual([point['x'] for point in points], source['axes'][0]['values'])
                self.assertEqual(raw['rawSha256'], archives.ASSETS[source['stage']]['raw_scan.npz'])
                total = 0
                for i, point in enumerate(points):
                    self.assertEqual([capture['capture'] for capture in point['captures']], [0, 1])
                    blocks = []
                    for capture in point['captures']:
                        self.assertEqual(capture['baseIndex'], i)
                        self.assertEqual([block['block'] for block in capture['blocks']], list(range(8)))
                        self.assertEqual({block['shots'] for block in capture['blocks']}, {2000})
                        blocks.extend(capture['blocks'])
                    total += sum(block['shots'] for block in blocks)
                    self.assertAlmostEqual(point['i'], sum(b['i'] for b in blocks) / 16)
                    self.assertAlmostEqual(point['q'], sum(b['q'] for b in blocks) / 16)
                self.assertEqual(total, 1312000)
                # Native rows use a randomized order. A sorted positional zip would be wrong.
                self.assertNotEqual(points[0]['captures'][0]['archiveRow'], 0)

    def test_alteration_of_a_copy_of_raw_is_detected_after_the_plan_read(self):
        source_dir = archives._archive(ROOT) / 'verify'
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'measure').mkdir()
            stage = root / 'verify'
            stage.mkdir()
            for name in ('plan.json', 'compiled_plan.json', 'axes.json', 'status.json'):
                copyfile(source_dir / name, stage / name)
            source_id = archives.PREFIX + 'verify'
            before = archives.plan(root, source_id)
            (stage / 'raw_scan.npz').write_bytes(b'proof copy with invalid hash')
            self.assertEqual(archives.plan(root, source_id), before)
            with self.assertRaises(APIError) as caught:
                archives.observations(root, source_id, before)
            self.assertEqual(caught.exception.code, 'QUTIP_EVIDENCE_CHANGED')
