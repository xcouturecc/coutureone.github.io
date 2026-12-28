"""Validate every generated page and local asset after the real build."""
from pathlib import Path
import json
import subprocess
from urllib.parse import urlsplit, unquote
from bs4 import BeautifulSoup

root = Path(__file__).resolve().parents[1] / 'docs'
report = json.loads((root / 'build-report.json').read_text())
files = list(root.rglob('*.html'))
assert len(files) == report['articles'] + report['pages']
images = 0
for path in files:
    assert subprocess.run(['git', 'check-ignore', '--no-index', '-q', str(path)], cwd=root.parent).returncode == 1, f'Generated page is ignored: {path}'
    raw = path.read_text()
    soup = BeautifulSoup(raw, 'html.parser')
    assert soup.html['lang'] == ('en' if path.relative_to(root).parts[0] in {'stats','archive','search','tags'} else 'zh-CN')
    assert soup.title.get_text()
    assert not any(secret in raw for secret in ['ghp_', 'bearer ', 'api.github.com/graphql'])
    assert soup.find('link', rel='canonical')
    if '/posts/' in str(path):
        assert soup.select_one('.markdown-body') is not None
        assert soup.select_one('#post > h1')
    for node in soup.select('[href], [src]'):
        for name in ['href', 'src']:
            value = node.get(name, '')
            if not value.startswith('/') or value.startswith('//'):
                continue
            asset = root / unquote(urlsplit(value).path).lstrip('/')
            if value.endswith('/'):
                asset /= 'index.html'
            assert asset.is_file(), (path, value)
    for diagram in soup.select('.mermaid-diagram picture'):
        dark = diagram.select_one('source')['srcset']
        assert dark.startswith('/assets/versioned/diagram.') and (root / dark.lstrip('/')).is_file()
        assert diagram.select_one('img')['src'].startswith('/assets/versioned/diagram.')
        assert soup.select_one('script[src*="/diagram-controls."]')
        assert soup.select_one('pre[hidden][data-diagram-source]')
    for image in soup.select('.markdown-body img[src^="/assets/"]'):
        assert image.get('width') and image.get('height')
        assert image.get('decoding') == 'async'
        images += 1
print(f'PASS: {len(files)} pages, all internal links/assets, {images} article images, no client credentials')

import xml.etree.ElementTree as ET
import hashlib
feed = ET.parse(root / 'feed.xml')
entries = feed.findall('{*}entry')
ids = {item.findtext('{*}id') for item in entries}
assert len(entries) == len(ids) == report['articles']
assert ids == {'https://blog.xcouture.cc/posts/' + p.parent.name + '/' for p in root.glob('posts/*/index.html')}
for p in (root / 'assets/versioned').iterdir():
    if p.suffix in ('.css', '.js', '.svg'):
        assert hashlib.sha256(p.read_bytes()).hexdigest()[:12] == p.name.split('.')[1]
    if p.name.startswith('friend.'):
        assert p.name == 'friend.' + hashlib.sha256(p.read_bytes()).hexdigest()[:20] + '.webp'
    if p.suffix == '.js':
        subprocess.run(['node', '--check', p], check=True)
print('PASS: Atom entries, asset hashes and JavaScript syntax')
