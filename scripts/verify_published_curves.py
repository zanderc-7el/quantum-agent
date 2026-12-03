"""Verify numerical literature records and summarize scored comparisons by publication."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.qutip_publications import catalog, detail


def audit(root):
    overview = catalog(root)
    results = []
    for paper in overview['sources']:
        modes = Counter()
        points = 0
        for entry in paper['curves']:
            curve = detail(root, entry['id'])
            comp = curve['comparison']
            points += len(curve['x'])
            if len(curve['x']) != len(curve['y']) or not curve.get('provenance'):
                raise ValueError(f'Invalid coordinates or provenance: {entry["id"]}')
            err = curve.get('y_error')
            if err is not None and (len(err)!=len(curve['x']) or not all(math.isfinite(e) and e>=0 for e in err)):
                raise ValueError(f'Invalid uncertainty: {entry["id"]}')
            if not comp['available']:
                modes['measurementOnly'] += 1
                continue
            comparisons = [comp]
            if curve.get('authorComparison'):
                comparisons.append(curve['authorComparison'])
                modes['withAdditionalAuthorModel'] += 1
            for model in comparisons:
                scored = []
                for measured, simulated, residual, role in zip(curve['y'], model['simulation'],
                                                                model['residual'], model['role'], strict=True):
                    if simulated is None and residual is None:
                        continue
                    if not math.isclose(measured-simulated, residual, abs_tol=1e-12):
                        raise ValueError(f'Residual sign or units: {entry["id"]}')
                    if role != 'calibration':
                        scored.append(residual)
                if len(scored)!=model['metrics']['count'] or not math.isclose(
                        math.sqrt(sum(r*r for r in scored)/len(scored)),model['metrics']['rmse'],abs_tol=1e-12):
                    raise ValueError(f'Invalid score: {entry["id"]}')
            modes[entry['comparisonType']] += 1
        results.append({'source':paper['id'],'points':points,'curves':len(paper['curves']),**modes})
        print(results[-1],flush=True)
    return {**overview['counts'], 'bySource':results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    result = audit(ROOT)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
