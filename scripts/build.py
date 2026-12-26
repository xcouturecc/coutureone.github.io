#!/usr/bin/env python3
"""Generate a static blog from public GitHub Issues; publish only after success."""
from __future__ import annotations
import argparse
import subprocess
import xml.etree.ElementTree as ET
from rcssmin import cssmin
from rjsmin import jsmin
import hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
import html
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, unquote
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
REPO = 'xcouturecc/gitblog'
AUTHOR = 'xcouturecc'
ORIGIN = 'https://blog.xcouture.cc'
PER_PAGE = 5
CACHE = ROOT / '.cache'
IMAGE_HOSTS = {'cdn.jsdelivr.net', 'raw.githubusercontent.com', 'github.com', 'user-images.githubusercontent.com', 'private-user-images.githubusercontent.com', 'avatars.githubusercontent.com'}


def request(url, accept=None, token=None):
    headers = {'User-Agent': 'CoutureBlog-static-builder'}
    if accept:
        headers['Accept'] = accept
    if token and url.startswith('https://api.github.com/'):
        headers['Authorization'] = f'Bearer {token}'
    with urlopen(Request(url, headers=headers), timeout=15) as response:
        data = response.read(25 * 1024 * 1024 + 1)
        if len(data) > 25 * 1024 * 1024:
            raise ValueError('Asset exceeds 25 MB')
        return data


def api(path):
    return json.loads(request('https://api.github.com/' + path,
                             'application/vnd.github.full+json', os.getenv('GITHUB_TOKEN')))


def load_issues(fixture=None):
    if fixture:
        values = json.loads(Path(fixture).read_text())
    else:
        values = []
        page = 1
        while True:
            batch = api(f'repos/{REPO}/issues?state=open&sort=created&direction=desc&per_page=100&page={page}')
            values.extend(batch)
            if len(batch) < 100:
                break
            page += 1
    issues = [i for i in values if not i.get('pull_request') and i['user']['login'] == AUTHOR]
    if not issues or any('body_html' not in i for i in issues):
        raise ValueError('Missing issues or rendered HTML; keep previous output')
    return sorted(issues, key=lambda i: i['created_at'], reverse=True)


def canonical_image(url):
    # GitHub renders attachments with short-lived signed query strings.
    # Use the stable public link from GitHub Markdown for caching and fallback.
    match = re.fullmatch(r'https://private-user-images\.githubusercontent\.com/\d+/\d+-([0-9a-fA-F-]{36})\.\w+(?:\?.*)?', url)
    if match:
        return 'https://github.com/user-attachments/assets/' + match[1]
    # Old username/branch URLs still appear in existing posts.
    url = url.replace('/coutureone/gitblog', '/xcouturecc/gitblog')
    return url.replace('/gitblog@main/', '/gitblog@master/').replace('/gitblog/main/', '/gitblog/master/')


class Assets:
    def __init__(self, output, enabled=True):
        self.output, self.enabled = output, enabled
        self.images = {}
        self.stats = {'original_bytes': 0, 'served_bytes': 0, 'optimized': 0, 'external': 0}

    def image(self, url):
        if url in self.images:
            return self.images[url]
        if not self.enabled or urlparse(url).hostname not in IMAGE_HOSTS:
            self.stats['external'] += 1
            return None
        key = hashlib.sha256(url.encode()).hexdigest()[:20]
        cache = CACHE / 'images' / key
        cache.parent.mkdir(parents=True, exist_ok=True)
        try:
            if not cache.exists():
                cache.write_bytes(request(url))
            original = cache.read_bytes()
            key = hashlib.sha256(original).hexdigest()[:20]
            image = Image.open(io.BytesIO(original))
            if getattr(image, 'is_animated', False):
                return None
            # Preserve the existing resolution choices for PNG screenshots with small text.
            sizes = (800, 1080, 1600) if image.format == 'JPEG' else (800, 1600)
            image = ImageOps.exif_transpose(image)
            width, height = image.size
            if image.mode not in ('RGB', 'RGBA'):
                image = image.convert('RGBA' if 'transparency' in image.info else 'RGB')
            variants = []
            for target in sorted({min(width, size) for size in sizes}):
                resized = image.copy()
                # Let Pillow compute the aspect ratio so rounding never narrows a candidate.
                resized.thumbnail((target, height), Image.Resampling.LANCZOS)
                data = io.BytesIO()
                resized.save(data, format='WEBP', quality=85, method=6)
                variants.append((resized.width, data.getvalue()))
            asset_dir = self.output / 'assets/images'
            asset_dir.mkdir(parents=True, exist_ok=True)
            if len(variants[-1][1]) < len(original):
                links = []
                for size, data in variants:
                    name = f'{key}-{size}.webp'
                    (asset_dir / name).write_bytes(data)
                    links.append((size, '/assets/images/' + name))
                result = {'src': links[-1][1], 'srcset': ', '.join(f'{link} {size}w' for size, link in links), 'width': width, 'height': height}
                self.stats['served_bytes'] += len(variants[-1][1])
                self.stats['optimized'] += 1
            else:
                suffix = '.' + Image.open(io.BytesIO(original)).format.lower().replace('jpeg', 'jpg')
                name = key + suffix
                (asset_dir / name).write_bytes(original)
                result = {'src': '/assets/images/' + name, 'width': width, 'height': height}
                self.stats['served_bytes'] += len(original)
            self.stats['original_bytes'] += len(original)
            self.images[url] = result
            return result
        except Exception as error:
            print(f'Image kept external ({type(error).__name__}): {urlparse(url).hostname}')
            self.stats['external'] += 1
            self.images[url] = None
            return None


# A lost external screenshot. Keep the issue unchanged and replace only its
# known broken URL. Updating the image in the issue automatically supersedes it.
MISSING_IMAGES = {
    (9, 'https://s3.qjqq.cn/50/6791a43944855.webp!color'): '无线 ping 测试截图暂时无法显示',
}


def render_content(content, assets, number):
    soup = BeautifulSoup(content or '', 'html.parser')
    for anchor in soup.select('a[href]'):
        url = anchor['href']
        match = re.match(r'https://github.com/(?:xcouturecc|coutureone)/gitblog/issues/(\d+)(.*)', url)
        if match and not match[2]:
            anchor['href'] = f'/posts/{match[1]}/'
        if anchor.get('target') == '_blank':
            anchor['rel'] = ['noopener', 'noreferrer']
    for n, image in enumerate(soup.select('img')):
        source = canonical_image(image.get('data-canonical-src') or image.get('src', ''))
        unavailable = MISSING_IMAGES.get((number, source))
        if unavailable:
            notice = soup.new_tag('em', attrs={'class': 'unavailable-image'})
            notice.string = unavailable
            parent = image.parent
            target = parent if parent.name == 'a' and len(parent.contents) == 1 else image
            target.replace_with(notice)
            assets.stats['missing'] = assets.stats.get('missing', 0) + 1
            continue
        image['src'] = source
        image.attrs.pop('data-canonical-src', None)
        if image.parent.name == 'a' and image.parent.has_attr('href'):
            image.parent['href'] = canonical_image(image.parent['href'])
        optimized = assets.image(source)
        if optimized:
            image.attrs.update(optimized)
            if optimized.get('srcset'):
                image['sizes'] = '(max-width: 600px) calc(100vw - 40px), 720px'
            parent = image.parent
            if parent.name == 'a' and parent.get('href'):
                parent['href'] = optimized['src']
        image['loading'] = 'eager' if n == 0 else 'lazy'
        image['decoding'] = 'async'
        image.attrs.pop('style', None)
    # Convert GitHub's enrichment wrapper to an ordinary visible code block.
    for section in soup.select('section[data-type="mermaid"]'):
        target = section.select_one('[data-plain]')
        source = target.get('data-plain') if target else None
        if not source:
            pre = section.find('pre')
            source = pre.get_text() if pre else None
        if source:
            pre = soup.new_tag('pre', attrs={'data-lang': 'mermaid'})
            code = soup.new_tag('code')
            code.string = source
            pre.append(code)
            section.replace_with(pre)
    # Normalize language labels before diagram rendering.
    for pre in soup.select('pre'):
        if pre.get('lang') == 'mermaid' or 'mermaid' in ' '.join(pre.get('class', [])):
            pre['data-lang'] = 'mermaid'
    for artifact in soup.select('.js-render-enrichment-loader, .octospinner'):
        artifact.decompose()
    return str(soup)


def prerender_diagrams(content, output):
    if '<pre' not in content.lower():
        return content
    soup = BeautifulSoup(content, 'html.parser')
    changed = False
    for block in soup.select('pre'):
        code = block.find('code')
        source = (code or block).get_text().strip()
        labels = ' '.join(str(elem.get(attr, '')) for elem in (block, code) if elem
                          for attr in ('lang', 'data-lang', 'class'))
        if not ('mermaid' in labels.lower() or
                re.match(r'^(?:graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gantt|pie|journey|mindmap|timeline|gitGraph)\b', source, re.I)):
            continue
        result = subprocess.run(['node', str(ROOT / 'scripts/diagrams.cjs')],
                                input=source, text=True, capture_output=True, timeout=65)
        if result.returncode == 2:
            print('Mermaid syntax error, retaining original code block')
            continue
        if result.returncode:
            raise RuntimeError('Diagram build failed: ' + result.stderr[:300])
        variants = json.loads(result.stdout)
        urls = {}
        for mode in ('light', 'dark'):
            svg = variants[mode]['svg']
            digest = hashlib.sha256(svg.encode()).hexdigest()[:12]
            urls[mode] = f'/assets/versioned/diagram.{digest}.svg'
            write(output, urls[mode].lstrip('/'), svg)
        light = variants['light']
        graph = soup.new_tag('div', attrs={'class':'mermaid-diagram'})
        picture = soup.new_tag('picture')
        picture.append(soup.new_tag('source', srcset=urls['dark'], media='(prefers-color-scheme: dark)'))
        picture.append(soup.new_tag('img', src=urls['light'], alt='Mermaid diagram',
                                    width=light['width'], height=light['height'], decoding='async'))
        graph.append(picture)
        block.insert_before(graph)
        block['hidden'] = ''
        block['data-diagram-source'] = ''
        changed = True
    return str(soup) if changed else content


def display_date(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%b %d, %Y').replace(' 0', ' ')


def esc(value):
    return html.escape(str(value), quote=True)


def asset_bytes(name):
    source = ROOT / 'site' / name
    if name == 'runtime.js':
        return b';'.join((asset_bytes('common.js'), jsmin(source.read_text()).encode(),
                          asset_bytes('reading.js')))
    transform = {'.css': cssmin, '.js': jsmin}.get(source.suffix)
    return transform(source.read_text()).encode() if transform else source.read_bytes()


def asset_url(name):
    source = ROOT / 'site' / name
    digest = hashlib.sha256(asset_bytes(name)).hexdigest()[:12]
    return f'/assets/versioned/{source.stem}.{digest}{source.suffix}'


def page_assets(article):
    init = asset_bytes('theme-init.js').decode()
    head = f'<script>{init}</script>'
    if article:
        head += f'<script>{asset_bytes("article-back.js").decode()}</script>'
        css = (asset_bytes('base.css') + asset_bytes('theme.css') + asset_bytes('reading.css')).decode()
        head += f'<style>{css}</style>'
        return head + f'<script src="{asset_url("runtime.js")}" defer></script>', ''
    # Skip the GitHub markdown stylesheet on pages without article bodies.
    base = (ROOT / 'site/base.css').read_text()
    layout = base[base.index('html,\nbody {'):]
    css = cssmin(layout) + asset_bytes('theme.css').decode()
    js = asset_bytes('common.js').decode() + ';' + asset_bytes('prefetch.js').decode()
    return head + f'<style>{css}</style>', f'<script>{js}</script>'


def page(title, body, path='/', description='用于记录一些琐碎', article=None, cover='/assets/share.png'):
    head, tail = page_assets(article)
    if article and 'class="mermaid-diagram"' in body:
        head += f'<script src="{asset_url("diagram-controls.js")}" defer></script>'
    footer = f'''<div id="footer">© {datetime.now(ZoneInfo('Asia/Shanghai')).year} Couture's Blog. Powered by <a href="https://github.com/LoeiFy/Mirror" target="_blank" rel="noopener noreferrer">Mirror</a> . <a href="https://github.com/{REPO}/issues" target="_blank" rel="noopener noreferrer">Source</a></div>'''
    body = body.replace('<!-- site-footer -->', footer)
    meta = ''
    if article:
        meta = f'<meta property="og:type" content="article"><meta property="article:published_time" content="{esc(article["created_at"])}">'
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(description[:160])}">
<link rel="canonical" href="{ORIGIN}{path}"><meta property="og:title" content="{esc(title)}"><meta property="og:url" content="{ORIGIN}{path}">{meta}
<meta property="og:description" content="{esc(description[:160])}"><meta property="og:image" content="{ORIGIN if cover.startswith('/') else ''}{cover}"><meta name="twitter:card" content="summary">
<link rel="icon" href="{asset_url('favicon.svg')}" type="image/svg+xml"><link rel="alternate" type="application/atom+xml" title="RSS" href="/feed.xml">
{head}</head><body>
<button class="theme-toggle" id="theme-toggle" aria-label="切换明暗主题"><span class="sun"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/></svg></span><span class="moon"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/></svg></span></button>
<main class="page {'single' if article else 'home'}"><div>{body}</div></main>
{tail}</body></html>'''


def write(output, path, text):
    target = output / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def friend_accounts():
    accounts = {}
    for page_num in range(1, 101):
        batch = api(f'repos/{REPO}/issues/44/comments?per_page=100&page={page_num}')
        for comment in batch:
            user = comment['user']
            if user['login'] == AUTHOR or not comment.get('reactions', {}).get('heart'):
                continue
            match = re.search(r'^\s*链接\s*[:：]\s*(https?://\S+)', comment.get('body') or '', re.M)
            if match:
                key = match[1].rstrip('/')
                accounts.setdefault(key, set()).add(user['id'])
        if len(batch) < 100:
            break
    return {url: ids.pop() for url, ids in accounts.items() if len(ids) == 1}


def friend_page(document, output, images):
    table = BeautifulSoup(document, 'html.parser').select_one('.markdown-body table')
    if not table or [th.get_text(strip=True) for th in table.select('th')] != ['名字','链接','描述']:
        return document
    rows = []
    for tr in table.select('tbody tr'):
        cells = tr.find_all('td')
        if len(cells) != 3 or not cells[1].a:
            return document
        url = cells[1].a.get('href', '')
        if not url.startswith(('https://','http://')):
            return document
        rows.append((url, cells[0].get_text(strip=True), cells[2].get_text(strip=True)))
    if not rows:
        return document
    known = {'https://blog.yihong0618.me':15976103, 'https://mrasong.com':1849527}
    if images and any(url.rstrip('/') not in known for url, _, _ in rows):
        try:
            known.update({k:v for k,v in friend_accounts().items() if k not in known})
        except (OSError, ValueError, KeyError):
            print('Friend lookup unavailable, using cached avatars')
    cards = []
    for url, name, desc in rows:
        key = url.rstrip('/')
        uid = known.get(key)
        filename = 'assets/friends/' + hashlib.sha256(key.encode()).hexdigest()[:20] + '.webp'
        previous = ROOT / 'docs' / filename
        icon = esc(name[:1].upper())
        data = previous.read_bytes() if images and previous.exists() else None
        if images and not data and isinstance(uid, int):
            try:
                raw = request(f'https://avatars.githubusercontent.com/u/{uid}?v=4&s=144')
                with Image.open(io.BytesIO(raw)) as picture:
                    buf = io.BytesIO()
                    ImageOps.fit(picture.convert('RGBA'), (144,144)).save(buf, 'WEBP', quality=84)
                    data = buf.getvalue()
            except (OSError, ValueError, Image.DecompressionBombError):
                print('Avatar unavailable for GitHub user', uid)
        if data:
            target = output / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            icon = f'<img width="44" height="44" alt="" loading="lazy" decoding="async" src="/{filename}">'
        cards.append(f'<a class="friend" href="{esc(url)}" rel="nofollow"><span aria-hidden="true">{icon}</span><div><strong>{esc(name)}</strong><small>{esc(desc)}</small></div></a>')
    grid = '<div class="friends">' + ''.join(cards) + '</div>'
    css = cssmin((ROOT / 'site/friends.css').read_text())
    return re.sub(r'<table\b[^>]*>.*?</table>', lambda _: grid, document, count=1, flags=re.S).replace('</head>', f'<style>{css}</style></head>')


def build(output, issues, images=True):
    assets = Assets(output, images)
    # Fetch independent images concurrently; a slow remote host never blocks all images.
    if images:
        urls = {issues[0]['user']['avatar_url'] + '&s=200'}
        temporary_sources = {}
        for issue in issues:
            soup = BeautifulSoup(issue['body_html'], 'html.parser')
            for image in soup.select('img'):
                raw_url = image.get('data-canonical-src') or image.get('src', '')
                url = canonical_image(raw_url)
                urls.add(url)
                if url != raw_url and url.startswith('https://github.com/user-attachments/assets/'):
                    temporary_sources[url] = raw_url
        unavailable = set()
        def cache_image(url):
            if urlparse(url).hostname not in IMAGE_HOSTS:
                return
            path = CACHE / 'images' / hashlib.sha256(url.encode()).hexdigest()[:20]
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and time.time() - path.stat().st_mtime < 6 * 3600:
                return
            # A fresh attachment URL may already be signed by GitHub. Keep
            # it out of generated files and use the stable URL for the cache.
            for source in dict.fromkeys((temporary_sources.get(url, url), url)):
                try:
                    data = request(source)
                except Exception:
                    continue
                path.write_bytes(data)
                return
            if not path.exists():
                unavailable.add(url)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(cache_image, urls))
        assets.images.update({url: None for url in unavailable})
        assets.stats['external'] = len(unavailable)
    (output / 'assets/versioned').mkdir(parents=True, exist_ok=True)
    for name in ['base.css', 'theme.css', 'search.js', 'runtime.js', 'diagram-controls.js', 'favicon.svg', 'theme-init.js', 'LICENSE-Mirror.txt', 'LICENSE-github-markdown-css.txt']:
        destination = asset_url(name)[len('/assets/'):] if name.endswith(('.css', '.js', '.svg')) else name
        (output / 'assets' / destination).write_bytes(asset_bytes(name))
    user = issues[0]['user']
    avatar = assets.image(user['avatar_url'] + '&s=200')
    avatar_src = avatar['src'] if avatar else user['avatar_url']
    if avatar:
        with Image.open(output / avatar_src.lstrip('/')) as picture:
            picture.convert('RGB').save(output / 'assets/share.png', optimize=True)
    cover = '/assets/share.png' if avatar else avatar_src
    social_links = [
        ('github', 'GitHub', f'https://github.com/{AUTHOR}'),
        ('email', 'Email', 'mailto:couturecome@gmail.com'),
        ('running', '跑步记录', 'https://run.xcouture.cc'),
        ('twitter', 'X', 'https://x.com/xcouturec'),
        ('telegram', 'Telegram', 'https://t.me/couturecc'),
        ('rss', 'RSS', '/feed.xml'),
        ('friends', '友链', '/posts/44/'),
    ]
    social = []
    for icon, label, url in social_links:
        target = ' target="_blank" rel="noopener noreferrer"' if icon != 'friends' else ''
        svg = (ROOT / 'site/icons' / (icon + '.svg')).read_text()
        social.append(f'<a href="{esc(url)}" aria-label="{label}" title="{label}"{target}>{svg}</a>')
    social = ''.join(social)
    profile = f'''<div id="user"><a href="/"><span class="portrait"><img src="{esc(avatar_src)}" width="100" height="100" alt="Couture" fetchpriority="high" decoding="async"></span></a><h1>Couture</h1><p>Persistence is the most valuable thing</p><div class="social" aria-label="社交链接">{social}</div></div>'''
    count = (len(issues) + PER_PAGE - 1) // PER_PAGE
    for n in range(1, count + 1):
        rows = []
        for issue in issues[(n-1)*PER_PAGE:n*PER_PAGE]:
            labels = ''.join(f'<span>#{esc(label["name"])}</span>' for label in issue['labels'][:3])
            rows.append(f'<a class="post" href="/posts/{issue["number"]}/"><h2>{esc(issue["title"])}</h2><div>{labels}</div><p>{display_date(issue["created_at"])}</p></a>')
        pagination = ''
        if n > 1:
            previous = '/' if n == 2 else f'/page/{n-1}/'
            pagination += f'<a class="button" href="{previous}">Previous</a>'
        if n < count:
            pagination += f'<a class="button" href="/page/{n+1}/">Next</a>'
        path = '/' if n == 1 else f'/page/{n}/'
        body = profile + '<div id="posts">' + ''.join(rows) + pagination + '<!-- site-footer --></div>'
        write(output, 'index.html' if n == 1 else f'page/{n}/index.html', page("Couture's Blog", body, path, cover=cover))
    feed_content = {}
    for issue in issues:
        number = issue['number']
        content = render_content(issue['body_html'], assets, number)
        fragment = BeautifulSoup(content, 'html.parser')
        plain = fragment.get_text(' ', strip=True)
        for node in fragment.select('[href], [src], [srcset]'):
            for attr in ('src','href'):
                value = node.get(attr, '')
                if value.startswith('/') and not value.startswith('//'):
                    node[attr] = ORIGIN + value
            if node.has_attr('srcset'):
                del node['srcset']
        feed_content[number] = str(fragment)
        content = prerender_diagrams(content, output)
        labels = ''.join(f'<a href="{esc(label["url"].replace("api.github.com/repos/", "github.com/"))}">#{esc(label["name"])}</a>' for label in issue['labels'])
        github = issue['html_url']
        comments_control = f'<button type="button" class="button load-comments" data-count="{issue["comments"]}">View Comments ({issue["comments"]})</button>' if issue['comments'] else f'<a class="button" href="{github}#new_comment_field" target="_blank" rel="noopener noreferrer">Add Comments</a>'
        body = f'''<article id="post"><a class="back" href="/" aria-label="返回">{(ROOT / "site/icons/back.svg").read_text()}</a><h1>{esc(issue['title'])}</h1><p>Updated at<span>{display_date(issue['updated_at'])}</span></p><div class="markdown-body">{content}</div><div class="labels">{labels}</div><section id="comments" data-issue="{number}" aria-label="评论"><div class="comments-actions">{comments_control}</div><div class="comments-list" aria-live="polite"></div><!-- site-footer --></section></article>'''
        document = page(issue['title'] + " - Couture's Blog", body, f'/posts/{number}/', plain, issue, cover)
        if number == 44:
            document = friend_page(document, output, images)
        write(output, f'posts/{number}/index.html', document)
    # Use the same issue snapshot for Atom and HTML, preserving existing entry IDs.
    feed = ET.Element('feed', xmlns='http://www.w3.org/2005/Atom')
    ET.SubElement(feed, 'id').text = ORIGIN
    ET.SubElement(feed, 'title').text = "Couture's Blog"
    ET.SubElement(feed, 'updated').text = max(i['updated_at'] for i in issues)
    ET.SubElement(ET.SubElement(feed, 'author'), 'name').text = 'Couture'
    ET.SubElement(feed, 'link', href=ORIGIN + '/')
    ET.SubElement(feed, 'link', href=ORIGIN + '/feed.xml', rel='self')
    for issue in issues:
        entry = ET.SubElement(feed, 'entry')
        url = f"{ORIGIN}/posts/{issue['number']}/"
        ET.SubElement(entry, 'id').text = url
        ET.SubElement(entry, 'link', href=url)
        for field, key in [('title','title'), ('updated','updated_at'), ('published','created_at')]:
            ET.SubElement(entry, field).text = issue[key]
        for label in issue['labels']:
            ET.SubElement(entry, 'category', term=label['name'])
        ET.SubElement(entry, 'content', type='html').text = feed_content[issue['number']]
    write(output, 'feed.xml', ET.tostring(feed, encoding='unicode'))
    if __package__ or __name__ != '__main__':
        from scripts.library import enhance
    else:
        from library import enhance
    extra = enhance(output, api, REPO, ORIGIN, asset_url('search.js'), issues)
    urls = extra + ['/'] + [f'/posts/{i["number"]}/' for i in issues]
    write(output, 'sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{ORIGIN}{p}</loc></url>' for p in urls) + '</urlset>')
    write(output, 'robots.txt', f'User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n')
    # Cursors in historical RSS/browser links retain a usable pagination destination.
    write(output, 'assets/legacy-pages.json', json.dumps({'__count': count, **{i['created_at']: n // PER_PAGE + 1 for n, i in enumerate(issues)}}))
    report = {'articles': len(issues), 'pages': count + len(extra), 'images': assets.stats}
    write(output, 'build-report.json', json.dumps(report, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture')
    parser.add_argument('--skip-images', action='store_true')
    args = parser.parse_args()
    issues = load_issues(args.fixture)
    # A failed API or build never deletes the last successful site.
    staging = Path(tempfile.mkdtemp(prefix='.build-', dir=ROOT))
    try:
        report = build(staging, issues, not args.skip_images)
        target = ROOT / 'docs'
        previous = ROOT / '.build-staging'
        if previous.exists():
            shutil.rmtree(previous)
        if target.exists():
            target.rename(previous)
        try:
            shutil.move(str(staging), target)
        except Exception:
            if target.exists():
                shutil.rmtree(target)
            if previous.exists():
                previous.rename(target)
            raise
        if previous.exists():
            shutil.rmtree(previous)
        print(json.dumps(report, indent=2))
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == '__main__':
    main()
