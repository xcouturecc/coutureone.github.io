import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('builder', ROOT / 'scripts/build.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def issue(number=1, title='中文与 English', **overrides):
    result = {'number': number, 'title': title, 'body_html': '<p>正文已在 HTML 中。</p>',
              'user': {'login': 'xcouturecc', 'avatar_url': 'https://example.com/avatar.png'},
              'created_at': '2026-10-05T00:00:00Z', 'updated_at': '2026-10-05T00:00:00Z',
              'labels': [], 'comments': 0, 'html_url': f'https://github.com/xcouturecc/gitblog/issues/{number}'}
    result.update(overrides)
    return result


class StaticTests(unittest.TestCase):
    def test_missing_screenshot_only_affects_known_post_and_url(self):
        url = 'https://s3.qjqq.cn/50/6791a43944855.webp!color'
        source = f'<a href="{url}"><img src="{url}"/></a>'
        assets = builder.Assets(None, False)
        rendered = builder.render_content(source, assets, 9)
        self.assertNotIn(url, rendered)
        self.assertIn('无线 ping', rendered)
        self.assertIn(url, builder.render_content(source, assets, 10))
        self.assertIn('<img', builder.render_content(source.replace(url, '/replacement.png'), assets, 9))

    def test_attachment_does_not_keep_temporary_signature(self):
        ident = 'fa4ae24e-bc1e-4882-9bf9-98d25ec25daf'
        url = f'https://private-user-images.githubusercontent.com/123/456-{ident}.png?jwt=temporary'
        stable = 'https://github.com/user-attachments/assets/' + ident
        self.assertEqual(builder.canonical_image(url), stable)
        result = builder.render_content(f'<a href="{url}"><img src="{url}"></a>', builder.Assets(None, False), 11)
        self.assertEqual(result.count(stable), 2)
        self.assertNotIn('?jwt=', result)

    def test_expired_signed_attachment_uses_public_url_and_stable_cache(self):
        ident = 'fa4ae24e-bc1e-4882-9bf9-98d25ec25daf'
        signed = f'https://private-user-images.githubusercontent.com/123/456-{ident}.png?jwt=temporary'
        stable = 'https://github.com/user-attachments/assets/' + ident
        data = io.BytesIO()
        Image.new('RGB', (12, 12), '#123456').save(data, 'PNG')
        def fetch(url):
            if url == signed:
                raise OSError('expired')
            self.assertEqual(url, stable)
            return data.getvalue()
        with tempfile.TemporaryDirectory() as tmp, patch.object(builder, 'CACHE', Path(tmp)/'cache'), patch.object(builder, 'request', side_effect=fetch) as request:
            for number in [1,2]:
                body = f'<a href="{signed}"><img src="{signed}"></a>'
                output = Path(tmp) / str(number)
                builder.build(output, [issue(body_html=body)], True)
                html = (output / 'posts/1/index.html').read_text()
                self.assertNotIn('?jwt=', html)
                self.assertIn('src="/assets/images/', html)
                self.assertNotIn('?jwt=', (output / 'feed.xml').read_text())
            self.assertEqual(request.call_count, 2)

    def test_static_diagram_and_syntax_fallback(self):
        source = '<pre>sequenceDiagram\nAlice-&gt;&gt;Bob: Hi</pre>'
        variants = {mode: dict(svg=f'<svg id="{mode}"/>', width=160, height=80) for mode in ('light','dark')}
        with tempfile.TemporaryDirectory() as output, patch.object(builder.subprocess, 'run') as render:
            render.return_value.returncode = 0
            render.return_value.stdout = json.dumps(variants)
            html = builder.prerender_diagrams(source, Path(output))
            soup = BeautifulSoup(html, 'html.parser')
            self.assertEqual(soup.select_one('pre[hidden][data-diagram-source]').text, 'sequenceDiagram\nAlice->>Bob: Hi')
            for mode, url in [('light',soup.img['src']), ('dark',soup.source['srcset'])]:
                self.assertEqual((Path(output) / url.lstrip('/')).read_text(), variants[mode]['svg'])
            self.assertIn('diagram-controls.', builder.page('title', html, article=issue()))
            self.assertNotIn('diagram-controls.', builder.page('title', '<pre>plain text</pre>', article=issue()))
            render.return_value.returncode = 2
            self.assertEqual(builder.prerender_diagrams(source, Path(output)), source)

    def test_article_back_is_ready_before_deferred_runtime(self):
        head, _ = builder.page_assets(True)
        handler = builder.asset_bytes('article-back.js').decode()
        self.assertIn('history.back()', handler)
        self.assertLess(head.index('<script>' + handler + '</script>'), head.index('<script src='))
        self.assertNotIn('history.back()', builder.asset_bytes('runtime.js').decode())
        self.assertNotIn(handler, builder.page_assets(False)[0])


    def test_pages_have_content_without_javascript_and_safe_titles(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(builder, 'request', return_value=b'<feed/>'):
            output = Path(directory)
            builder.build(output, [issue(n, '<script>bad</script>') for n in [1,2,3,4,5,6,44]], False)
            post = (output / 'posts/1/index.html').read_text()
            soup = BeautifulSoup(post, 'html.parser')
            self.assertIn('正文已在 HTML 中。', soup.select_one('.markdown-body').get_text())
            self.assertIn('&lt;script&gt;bad&lt;/script&gt;', post)
            self.assertNotIn('api.github.com/graphql', post)
            self.assertNotIn('ghp_', post)
            self.assertTrue((output / 'page/2/index.html').exists())
            for path in output.rglob('*.html'):
                for anchor in BeautifulSoup(path.read_text(), 'html.parser').select('a[href^="/"]'):
                    href = anchor['href']
                    if href.endswith('/'):
                        self.assertTrue((output / href.strip('/') / 'index.html').exists(), href)

    def test_enrichment_mermaid_and_internal_links(self):
        body = '<section data-type="mermaid"><div data-plain="graph TD\nA--&gt;B"><pre hidden>fallback</pre></div></section><a href="https://github.com/coutureone/gitblog/issues/3">文章</a>'
        with tempfile.TemporaryDirectory() as directory:
            rendered = builder.render_content(body, builder.Assets(Path(directory), False), 1)
            soup = BeautifulSoup(rendered, 'html.parser')
            self.assertEqual(soup.select_one('pre[data-lang="mermaid"]').get_text(), 'graph TD\nA-->B')
            self.assertEqual(soup.a['href'], '/posts/3/')
            self.assertNotIn('hidden', rendered)

    def test_images_keep_ratio_and_supply_responsive_sizes(self):
        data = io.BytesIO()
        Image.new('RGB', (2400, 1200), '#99aabb').save(data, 'JPEG')
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as cache, patch.object(builder, 'CACHE', Path(cache)), patch.object(builder, 'request', return_value=data.getvalue()):
            asset = builder.Assets(Path(directory)).image('https://raw.githubusercontent.com/xcouturecc/gitblog/master/img/test.jpg')
            self.assertEqual((asset['width'], asset['height']), (2400, 1200))
            links = [part.split() for part in asset['srcset'].split(', ')]
            self.assertEqual([size for _, size in links], ['800w', '1080w', '1600w'])
            self.assertEqual(asset['src'], links[-1][0])
            for url, descriptor in links:
                width = int(descriptor[:-1])
                with Image.open(Path(directory) / url.lstrip('/')) as picture:
                    self.assertEqual(picture.size, (width, width // 2))

    def test_responsive_images_never_enlarge_or_repeat_the_source(self):
        for width in (640, 800, 960, 1080, 1536):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                data = io.BytesIO()
                Image.new('RGB', (width, 720), '#99aabb').save(data, 'JPEG')
                url = 'https://raw.githubusercontent.com/xcouturecc/gitblog/master/img/photo.jpg'
                with patch.object(builder, 'CACHE', root / 'cache'), patch.object(builder, 'request', return_value=data.getvalue()):
                    rendered = builder.render_content(f'<a href="{url}"><img src="{url}"></a>', builder.Assets(root), 1)
                soup = BeautifulSoup(rendered, 'html.parser')
                sizes = [int(part.split()[1][:-1]) for part in soup.img['srcset'].split(', ')]
                self.assertEqual(sizes, [w for w in (800, 1080) if w < width] + [width])
                self.assertEqual(soup.a['href'], soup.img['src'])
                self.assertTrue(soup.a['href'].endswith(f'-{width}.webp'))

    def test_png_screenshots_keep_original_resolution_choices(self):
        data = io.BytesIO()
        Image.new('RGB', (2400, 1200), '#99aabb').save(data, 'PNG')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(builder, 'CACHE', root / 'cache'), patch.object(builder, 'request', return_value=data.getvalue()):
                asset = builder.Assets(root).image('https://raw.githubusercontent.com/xcouturecc/gitblog/master/img/test.png')
            self.assertEqual([part.split()[1] for part in asset['srcset'].split(', ')], ['800w', '1600w'])
            self.assertTrue(asset['src'].endswith('-1600.webp'))

    def test_api_failure_keeps_existing_site(self):
        with patch.object(builder, 'load_issues', side_effect=RuntimeError('API unavailable')), patch('sys.argv', ['build.py']):
            before = (ROOT / 'docs/index.html').read_bytes()
            with self.assertRaises(RuntimeError):
                builder.main()
            self.assertEqual((ROOT / 'docs/index.html').read_bytes(), before)

    def test_publish_failure_restores_old_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs').mkdir()
            (root / 'docs/index.html').write_text('old site')
            with patch.object(builder, 'ROOT', root), patch.object(builder, 'load_issues', return_value=[issue()]), patch.object(builder, 'build', return_value={}), patch.object(builder.shutil, 'move', side_effect=OSError('disk failure')), patch('sys.argv', ['build.py']):
                with self.assertRaises(OSError):
                    builder.main()
            self.assertEqual((root / 'docs/index.html').read_text(), 'old site')

    def test_non_owner_and_pull_requests_are_not_posts(self):
        values = [issue(), issue(2, user={'login': 'someone'}), issue(3, pull_request={"url": "https://example.com"})]
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json') as fixture:
            json.dump(values, fixture)
            fixture.flush()
            self.assertEqual([i['number'] for i in builder.load_issues(fixture.name)], [1])


if __name__ == '__main__':
    unittest.main()
