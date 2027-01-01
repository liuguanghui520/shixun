"""Verify the extracted baseline. Read files in chunks without changing the project."""
import hashlib
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
seen = set()
bad = []
for line in (root / 'SHA256SUMS.txt').read_text('utf8').splitlines():
    digest, name = line.split('  ', 1)
    path = root / name
    if (not re.fullmatch('[0-9a-f]{64}', digest) or name.casefold() in seen or
            not path.resolve().is_relative_to(root) or path.resolve() != path or
            '..' in Path(name).parts or ':' in name):
        raise SystemExit('Invalid entry: ' + name)
    seen.add(name.casefold())
    try:
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                bad.append(name)
    except OSError:
        bad.append(name)
if bad or not seen:
    raise SystemExit('Missing or changed files: ' + str(len(bad)) + '\n' + '\n'.join(bad[:20]))
print(len(seen), 'files matched SHA-256.')
