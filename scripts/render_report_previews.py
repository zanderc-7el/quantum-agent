"""Render optional slide previews using a locally installed presentation application."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def _run(args, timeout):
    subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   timeout=timeout, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def render_previews(deck, count):
    deck = Path(deck).resolve()
    output = deck.parent / 'renders'
    timeout = max(60, min(1200, count * 5 + 30))
    failures = []
    with tempfile.TemporaryDirectory(dir=deck.parent, prefix='.slide-preview-') as folder:
        temp = Path(folder)
        office = os.environ.get('QCAL_SOFFICE') or shutil.which('soffice')
        if not office and os.name == 'nt':
            candidate = Path(os.environ.get('ProgramFiles', '')) / 'LibreOffice/program/soffice.exe'
            if candidate.is_file():
                office = str(candidate)
        if office:
            try:
                import pymupdf
                _run([office, '-env:UserInstallation=' + (temp/'profile').as_uri(), '--headless',
                      '--convert-to', 'pdf', '--outdir', str(temp), str(deck)], timeout)
                with pymupdf.open(temp / (deck.stem + '.pdf')) as pdf:
                    if len(pdf) != count:
                        raise ValueError('Slide count differs')
                    for index, page in enumerate(pdf, 1):
                        scale = 1280 / page.rect.width
                        page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).save(
                            str(temp / f'slide-{index:02d}.png'))
                return publish(temp, output, count, 'LibreOffice')
            except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
                failures.append(f'LibreOffice: {type(exc).__name__}')
        if os.name == 'nt':
            shell_root = Path(os.environ['SystemRoot'])
            for arch in ('System32', 'SysWOW64'):
                shell = shell_root / arch / 'WindowsPowerShell/v1.0/powershell.exe'
                if not shell.is_file():
                    continue
                try:
                    _run([str(shell), '-NoProfile', '-NonInteractive', '-STA', '-ExecutionPolicy', 'Bypass',
                          '-File', str(Path(__file__).with_suffix('.ps1')), '-Deck', str(deck),
                          '-OutputDir', str(temp)], timeout)
                    return publish(temp, output, count, 'PowerPoint-compatible COM')
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    failures.append(f'Office COM ({arch}): {type(exc).__name__}')
    return {'status':'unavailable', 'pages':0,
            'reason':', '.join(failures) or 'Install LibreOffice to render slide previews'}


def publish(temp, output, count, renderer):
    from PIL import Image
    images = [temp / f'slide-{i:02d}.png' for i in range(1,count+1)]
    for image in images:
        with Image.open(image) as preview:
            if preview.width != 1280 or abs(preview.height - 720) > 1:
                raise ValueError('Unexpected preview dimensions')
            preview.verify()
    output.mkdir(exist_ok=True)
    for image in images:
        image.replace(output / image.name)
    return {'status':'rendered', 'pages':count, 'renderer':renderer}
