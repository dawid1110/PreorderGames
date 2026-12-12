"""Print installed runtime package inventory to Render logs (no secrets/config values)."""
import hashlib
from pathlib import Path
import importlib.metadata
import json
import os
import platform
import re


def inventory():
    sha = os.environ.get('RENDER_GIT_COMMIT', '')
    packages = sorted(
        ({'name': d.metadata['Name'], 'version': d.version}
         for d in importlib.metadata.distributions() if d.metadata['Name']),
        key=lambda d: d['name'].lower(),
    )
    root = Path(__file__).resolve().parent
    if not (root / 'api_v2.py').is_file():
        root = root.parent
    files = ('api_v2.py', 'gaming36.py', 'public_launch.py', 'requirements.txt')
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
              for name in files}
    return {'release': '3.6.0-rc.2', 'source_sha256': hashes,
            'render_git_commit': sha if re.fullmatch(r'[0-9a-f]{40}', sha) else None,
            'python': platform.python_version(), 'packages': packages}


if __name__ == '__main__':
    print('PH36_RELEASE_INVENTORY ' + json.dumps(inventory(), separators=(',', ':')), flush=True)
