"""Build the classroom source ZIP, or compare a published ZIP to this checkout."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'competition' / 'openeuler-competition-acceptance.zip'
INPUTS = ('Makefile', 'README.md', 'acceptance', 'benchmarks', 'docs', 'examples',
          'include', 'scripts', 'src', 'tests', 'tools', 'LICENSE', 'LICENSE-DOCS',
          'competition/*.md', 'competition/check_handoff.py', 'AI_USAGE.md')


def sources():
    listing = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', *INPUTS], cwd=ROOT)
    files = {}
    for raw in sorted(listing.rstrip(b'\0').split(b'\0')):
        name = raw.decode('utf-8')
        data = (ROOT / name).read_bytes()
        files[name] = data if name.endswith('.png') else data.replace(b'\r\n', b'\n')
    manifest = ''.join(hashlib.sha256(data).hexdigest() + '  ' + name + '\n'
                       for name, data in files.items()).encode('utf-8')
    files['source-version.txt'] = ('Source manifest SHA-256: ' + hashlib.sha256(manifest).hexdigest()
                                   + '\nHistorical results omitted. See acceptance/START.txt.\n').encode()
    files['source-manifest.sha256'] = manifest
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='check the stored ZIP against the checkout')
    args = parser.parse_args()
    files = sources()
    if args.check:
        with zipfile.ZipFile(TARGET) as archive:
            if sorted(archive.namelist()) != sorted(files):
                raise SystemExit('Packaged file list differs from checkout')
            for name, data in files.items():
                if archive.read(name) != data:
                    raise SystemExit('Stale packaged file: ' + name)
    else:
        TARGET.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TARGET.parent) as tmp:
            output = Path(tmp) / TARGET.name
            with zipfile.ZipFile(output, 'w') as archive:
                for name, data in sorted(files.items()):
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
            output.replace(TARGET)
    print(TARGET.name, hashlib.sha256(TARGET.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
