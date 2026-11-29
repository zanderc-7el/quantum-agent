"""Verify the frozen comparative report package and publish its exact candidate bytes."""
import argparse
import hashlib
import io
import json
import os
import posixpath
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from write_report_slides import Presentation, TEMPLATE

NS = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}


def digest(data):
    return hashlib.sha256(data).hexdigest()

def allowed(path):
    path = Path(path)
    protected = Path('D:/qoskit-workspace')
    absolute = path.absolute()
    if absolute == protected or protected in absolute.parents:
        raise ValueError('Outside report scope')
    resolved = absolute.resolve()
    if resolved == protected or protected in resolved.parents:
        raise ValueError('Outside report scope')
    return resolved


def validate(build, output):
    candidate = build / 'candidate.pptx'
    audit = json.loads((build / 'source_coverage.json').read_bytes())
    template = Path(__file__).resolve().parent/'report_assets/quantum_red_six_plot_template.pptx'
    if audit['templateSha256'] != TEMPLATE or digest(template.read_bytes()) != TEMPLATE:
        raise ValueError('Reference template changed')
    if digest(allowed(audit['snapshot']).read_bytes()) != audit['snapshotSha256']:
        raise ValueError('Source snapshot changed')
    package = candidate.read_bytes()
    with ZipFile(candidate) as z:
        names = set(z.namelist())
        if len(names) != len(z.namelist()) or z.testzip():
            raise ValueError('Bad or duplicate package member')
        for name in sorted(names):
            if name.endswith(('.xml','.rels')):
                root = ET.fromstring(z.read(name))
                if not name.endswith('.rels'):
                    continue
                owner_folder = posixpath.dirname(posixpath.dirname(name))
                for rel in root:
                    target = rel.attrib['Target']
                    part = posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(owner_folder, target))
                    if rel.get('TargetMode') == 'External' or part not in names:
                        raise ValueError(f'Invalid relationship in {name}: {target}')
    prs = Presentation(io.BytesIO(package))
    if (prs.slide_width, prs.slide_height) != (12192000,6858000):
        raise ValueError('Unexpected slide size')
    if len(prs.slides) != len(audit['slideAudit']):
        raise ValueError('Slide count differs')
    tables, figures = [], 0
    for index,(slide,page) in enumerate(zip(prs.slides,audit['slideAudit']),1):
        notes = json.loads(slide.notes_slide.notes_text_frame.text)
        if notes.get('snapshotSha256') != audit['snapshotSha256']:
            raise ValueError(f'Snapshot binding differs on slide {index}')
        for key in ('workflowId','adapterProfileHash'):
            if key in page and notes.get(key) != page[key]:
                raise ValueError(f'{key} binding differs on slide {index}')
        if slide.shapes[0].text != page['title']:
            raise ValueError(f'Title differs on slide {index}')
        has_table = False
        images = []
        for shape in slide.shapes:
            if min(shape.left,shape.top) < 0 or min(shape.width,shape.height) <= 0 or (
                    shape.left + shape.width > prs.slide_width + 1 or shape.top + shape.height > prs.slide_height + 1):
                raise ValueError(f'Shape protrudes past slide {index}: {shape.name}')
            has_table |= shape.has_table
            if hasattr(shape, 'image'):
                images.append(digest(shape.image.blob))
            for run in shape._element.findall('.//a:r',NS):
                prop=run.find('a:rPr/a:latin',NS)
                if prop is None or prop.get('typeface') != '微软雅黑':
                    raise ValueError(f'Unexpected font on slide {index}')
        if any(tag in page['title'] for tag in ('测量进度','采集记录','多任务测量汇总')) and not has_table:
            raise ValueError(f'Missing native table on slide {index}')
        if has_table:
            tables.append(index)
        if Counter(images) != Counter(row['sha256'] for row in page['figures']):
            raise ValueError(f'Image bytes differ on slide {index}')
        if '附录' in page['title']:
            figures += len(images)
    if figures != audit['sourceFigureCount']:
        raise ValueError('Incomplete figure appendix')
    output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():
        raise FileExistsError(str(output))
    with NamedTemporaryFile(dir=output.parent, suffix='.pptx', delete=False) as tmp:
        name = Path(tmp.name)
        tmp.write(package)
    try:
        if os.name == 'nt':
            os.rename(name, output)  # Windows rename fails when the target exists.
        else:
            os.link(name, output)
    finally:
        name.unlink(missing_ok=True)
    receipt = {'passed':True,'finalPath':str(output),'sha256':digest(package),'totalSlides':len(prs.slides),
               'sourceSnapshotSha256':audit['snapshotSha256'],'templateSha256':TEMPLATE,'sourceFigures':figures,
               'nativeTableSlides':tables,'preview':audit.get('preview'),'humanAccepted':False}
    (build/'final_validation.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
    return receipt


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    for arg in ('workspace','build-dir','output'):
        parser.add_argument('--'+arg,type=Path,required=True)
    args=parser.parse_args()
    root,build,output=(allowed(p) for p in (args.workspace,args.build_dir,args.output))
    if not build.is_relative_to(root) or not output.is_relative_to(root):
        raise ValueError('Build and output must be inside workspace')
    print(json.dumps(validate(build,output),ensure_ascii=False))
