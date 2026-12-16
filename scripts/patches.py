"""Reviewed, immutable overlays for pinned community scripts (MIT).

The dependency lock and source cache remain original upstream bytes. A changed
upstream or overlay fails closed instead of silently applying a fuzzy patch.
"""
from pathlib import Path
import hashlib
import json

PATCH_ROOT = Path(__file__).resolve().parents[1] / 'patches'

def _digest(data):
    return hashlib.sha256(data).hexdigest()

def _entry(source_path):
    manifest = json.loads((PATCH_ROOT / 'manifest.json').read_text(encoding='utf-8'))
    found = [p for p in manifest['patches'] if p['path'] == source_path]
    if len(found) > 1:
        raise ValueError('Duplicate patch for source path')
    return found[0] if found else None

def patch_provenance(source_path):
    entry = _entry(source_path)
    if entry is None:
        return None
    return {k: entry[k] for k in ('id', 'input_sha256', 'output_sha256', 'scenarios')}

def apply_patch(source_path, data):
    entry = _entry(source_path)
    if entry is None:
        return data
    file = entry['file']
    if Path(file).name != file or not file.endswith('.json'):
        raise ValueError('Unsafe patch file name')
    raw = (PATCH_ROOT / file).read_bytes()
    if _digest(raw) != entry['patch_sha256']:
        raise ValueError(f'Overlay integrity failure: {source_path}')
    patch = json.loads(raw)
    if patch['path'] != source_path or patch['input_sha256'] != entry['input_sha256'] or patch['output_sha256'] != entry['output_sha256']:
        raise ValueError('Patch metadata disagrees with manifest')
    if _digest(data) != patch['input_sha256']:
        raise ValueError(f'Patch preimage mismatch: {source_path}; reviewed upstream revision required')
    text = data.decode('utf-8')
    for edit in patch['edits']:
        if text.count(edit['before']) != 1:
            raise ValueError(f'Patch context mismatch: {source_path}')
        text = text.replace(edit['before'], edit['after'])
    result = text.encode('utf-8')
    if _digest(result) != patch['output_sha256']:
        raise ValueError(f'Patch postimage mismatch: {source_path}')
    if source_path.endswith('.py'):
        compile(result, source_path, 'exec')
    return result
