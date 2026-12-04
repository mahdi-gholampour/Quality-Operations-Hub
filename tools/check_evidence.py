"""Check local Markdown targets and fixed historical evidence; no network access."""
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SKIP = {'.git', '.venv', 'outputs', '__pycache__', '.ruff_cache', '.pytest_cache'}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    links = 0
    broken = []
    for path in sorted(ROOT.rglob('*.md')):
        if SKIP.intersection(path.relative_to(ROOT).parts):
            continue
        document = re.sub(r'(?ms)^ *\x60{3,}.*?^ *\x60{3,}[^\n]*', '', path.read_text(encoding='utf-8'))
        for link in re.findall(r'\]\(([^)\s]+)\)', document):
            if re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:|#|//', link):
                continue
            target = (path.parent / unquote(link.split('#', 1)[0])).resolve()
            if not target.is_relative_to(ROOT) or not target.exists():
                broken.append([str(path.relative_to(ROOT)), link])
            links += 1
    if broken:
        raise ValueError(f'Broken local paths: {broken}')
    images = json.loads((ROOT / 'evidence/verification.json').read_text())['screenshots']
    for item in images:
        if sha256(ROOT / 'evidence' / item['file']) != item['sha256']:
            raise ValueError('Historical screenshot digest mismatch')
    process = json.loads((ROOT / 'evidence/process-provenance.json').read_text())['images']
    for item in process:
        if sha256(ROOT / item['path']) != item['sha256']:
            raise ValueError('Historical process screenshot digest mismatch')
    source = json.loads((ROOT / 'evidence/source-snapshot.json').read_text())
    if sha256(ROOT / 'examples/inspection.json') != source['inspection_fixture_sha256']:
        raise ValueError('Historical inspection fixture digest mismatch')
    print(json.dumps({'local_paths_checked': links, 'broken_local_paths': 0,
                      'historical_image_hashes_verified': len(images) + len(process),
                      'inspection_fixture_digest_verified': True,
                      'scope': 'local paths and fixed evidence; no external URL or heading-anchor validation'}, sort_keys=True))


if __name__ == '__main__':
    main()
