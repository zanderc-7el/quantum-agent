"""JSON stdin/stdout entry point; only this process imports the native simulator."""
from contextlib import redirect_stdout
from pathlib import Path
import json
import sys
import traceback


def dispatch(operation, data):
    if operation == 'simulate':
        from simulation import simulate
        return simulate(data)
    if operation == 'layout':
        from layout_view import layout_view
        return layout_view(data['config'])
    if operation == 'circuit':
        from circuit_view import circuit_view
        return circuit_view(data)
    if operation == 'replay':
        from fault_replay import replay
        return replay(data['config'], data['example'])
    if operation == 'noise-positions':
        from local_study import noise_positions
        return noise_positions(data['config'])
    if operation == 'sites':
        from local_study import list_sites
        return list_sites(data['config'])
    if operation == 'local-study':
        from local_study import local_study
        return local_study(data)
    if operation == 'round-scan':
        from round_scan import scan_rounds
        return scan_rounds(data)
    raise ValueError('未知表面码计算')


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    sys.path[:0] = [str(root), str(root / 'vendor')]
    try:
        with redirect_stdout(sys.stderr):
            result = dispatch(sys.argv[1], json.load(sys.stdin))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')))
    except ImportError:
        traceback.print_exc()
        sys.exit(3)
    except (ValueError, KeyError, TypeError) as error:
        print(json.dumps({'message': str(error)}, ensure_ascii=False))
        sys.exit(2)
