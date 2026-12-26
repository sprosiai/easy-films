"""Convert trusted scene SVGs to PNG and a contact sheet with local Chromium and FFmpeg."""
import argparse
import base64
import os
import subprocess
import tempfile
from pathlib import Path


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('source', type=Path)
    cli.add_argument('out', type=Path)
    args = cli.parse_args()
    files = [args.source] if args.source.is_file() else sorted(args.source.glob('scene-*/preview.svg'))
    if not files or not os.getenv('REMOTION_BROWSER'):
        cli.error('Укажите REMOTION_BROWSER и SVG либо каталог с scene-*/preview.svg')
    args.out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        page = Path(temp) / 'index.html'
        for i, svg in enumerate(files):
            data = base64.b64encode(svg.read_bytes()).decode()
            page.write_text('<body style="margin:0"><img src="data:image/svg+xml;base64,' + data + '">')
            png = args.out.resolve() / f'{i:03}.png'
            subprocess.run([os.environ['REMOTION_BROWSER'], '--headless', '--disable-background-networking',
                            '--user-data-dir=' + temp, '--window-size=1920,1080', '--screenshot=' + str(png),
                            page.as_uri()], check=True)
        cols = min(len(files), 3)
        rows = (len(files) + cols - 1) // cols
        subprocess.run(['ffmpeg', '-v', 'error', '-i', args.out / '%03d.png', '-vf',
                        f'scale=640:360,tile={cols}x{rows}', '-frames:v', '1', args.out / 'sheet.png'], check=True)


if __name__ == '__main__':
    main()
