"""Install the three public RapidOCR 3.10.0 weights used by the offline document importer."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen


BASE_URL = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/'
# From the release's rapidocr/default_models.yaml.
WEIGHTS = {
    'PP-OCRv6/det/PP-OCRv6_det_small.onnx': '090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f',
    'PP-OCRv6/rec/PP-OCRv6_rec_small.onnx': '6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884',
    'PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx': 'e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c',
}


def matches(path, expected):
    if not path.is_file():
        return False
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest() == expected


def prepare(verify):
    major, minor = sys.version_info[:2]
    if (major, minor) < (3, 13):
        raise SystemExit('Python 3.12 uses models from its rapidocr-onnxruntime wheel.')
    target = Path(__file__).resolve().parents[1]/f'.document_deps_py{major}{minor}'/'rapidocr/models'
    if not verify:
        target.mkdir(parents=True, exist_ok=True)
    for source, expected in WEIGHTS.items():
        dest = target/Path(source).name
        if not matches(dest, expected):
            if verify:
                raise SystemExit(f'File absent or hash differs: {dest}')
            with NamedTemporaryFile(dir=target,delete=False) as stream:
                temporary = Path(stream.name)
            try:
                with urlopen(BASE_URL + source, timeout=120) as response, temporary.open('wb') as out:
                    shutil.copyfileobj(response,out)
                if not matches(temporary,expected):
                    raise ValueError(f'Unexpected model hash: {dest.name}')
                temporary.replace(dest)
            finally:
                temporary.unlink(missing_ok=True)
        print(f'{dest.name}  {expected}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true',help='Check existing files without network access.')
    prepare(parser.parse_args().verify)
