"""Validate a Render startup inventory against a checked-out candidate; emit audit input.
No network calls. Deployment ID/status must separately be checked in Render Events.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

MARKER = 'PH36_RELEASE_INVENTORY '
FILES = ('api_v2.py', 'gaming36.py', 'public_launch.py', 'requirements.txt')
PINS = {'fastapi': '0.163.0', 'starlette': '1.10.0', 'python-multipart': '0.0.34', 'pyjwt': '2.15.1'}


def verify(log, expected_sha, root):
    if not re.fullmatch(r'[0-9a-f]{40}', expected_sha):
        raise ValueError('Invalid expected SHA')
    items = [json.JSONDecoder().raw_decode(line.split(MARKER, 1)[1])[0]
             for line in log.splitlines() if MARKER in line]
    if not items:
        raise ValueError('No runtime inventory marker found')
    for item in items:
        if item['render_git_commit'] != expected_sha or not item['python'].startswith('3.13.'):
            raise ValueError('Unexpected commit or Python version')
        if item['source_sha256'] != {n: hashlib.sha256((root / n).read_bytes()).hexdigest() for n in FILES}:
            raise ValueError('Runtime source fingerprints differ')
    def package_map(item):
        result = {}
        for p in item['packages']:
            name = p['name']; version = p['version']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.!+_-]*', version):
                raise ValueError('Unsafe inventory entry')
            key = re.sub(r'[-_.]+', '-', name).lower()
            if key in result:
                raise ValueError('Duplicate package')
            result[key] = version
        if any(result.get(name) != version for name, version in PINS.items()):
            raise ValueError('Runtime dependency pin mismatch')
        return result
    first = package_map(items[0])
    if any(package_map(i) != first for i in items[1:]):
        raise ValueError('Different inventories in selected deployment logs')
    return ''.join(f'{name}=={version}\n' for name, version in sorted(first.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    if subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=root, text=True).strip():
        raise SystemExit('Tracked worktree not clean; check out exact candidate first')
    try:
        output = verify(args.log.read_text(), sha, root)
        args.output.write_text(output)
    except (ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f'HOLD: inventory verification failed: {exc}') from None
    print('PASS: runtime inventory matches checkout. Audit the emitted requirements next.')


if __name__ == '__main__':
    main()
