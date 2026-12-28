import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
from scripts import build


PAGE = """<head></head><div class="markdown-body"><p>intro</p><h2 dir="auto">已收录</h2>
<markdown-accessiblity-table><table role="table"><tbody><tr><td>old entry</td></tr></tbody>
</table></markdown-accessiblity-table><p>after</p></div>"""
ROW = dict(name='Test', link='https://example.org/', desc='<example>', avatar=None)


class FriendTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.photo = b'gitblog image bytes'
        self.filename = 'friend.' + hashlib.sha256(self.photo).hexdigest()[:20] + '.webp'
        self.rows = [dict(ROW, avatar=self.filename)]
        ctx = patch.object(build, 'request', side_effect=self.source)
        self.fetch = ctx.start()
        self.addCleanup(ctx.stop)

    def source(self, url):
        if url == build.FRIEND_SOURCE + 'index.json':
            return json.dumps(dict(version=1, friends=self.rows)).encode()
        self.assertEqual(url, build.FRIEND_SOURCE + self.filename)
        return self.photo

    def test_only_published_rows_and_unmodified_local_files(self):
        self.rows.append(dict(ROW, name='Another'))
        document = build.friend_page(PAGE, self.output, True)
        self.assertNotIn('old entry', document)
        self.assertIn('&lt;example&gt;', document)
        soup = BeautifulSoup(document, 'html.parser')
        self.assertEqual(len(soup.select('.friend')), 2)
        self.assertEqual(soup.select_one('.friend')['href'], ROW['link'])
        self.assertEqual(soup.img['src'], '/assets/versioned/' + self.filename)
        self.assertEqual((self.output / soup.img['src'][1:]).read_bytes(), self.photo)
        self.assertEqual(soup.select('.friend span')[1].text, 'A')
        self.assertIn('intro', document)
        self.assertIn('after', document)
        self.assertEqual(self.fetch.call_count, 2)

    def test_empty_directory_and_first_entry(self):
        self.rows = []
        empty = build.friend_page(PAGE, self.output, True)
        self.assertIn('暂无已审核友链。', empty)
        self.rows = [ROW]
        self.assertIn('class="friend"', build.friend_page(empty, self.output, True))

    def test_immutable_file_reused_across_builds(self):
        with patch.object(build, 'ROOT', self.output):
            (self.output / 'site').mkdir()
            (self.output / 'site/friends.css').write_text('')
            first = build.friend_page(PAGE, self.output / 'docs', True)
            self.fetch.reset_mock()
            self.assertEqual(first, build.friend_page(PAGE, self.output / 'next', True))
            self.fetch.assert_called_once_with(build.FRIEND_SOURCE + 'index.json')

    def test_reject_unknown_schema_external_assets_and_unsafe_links(self):
        for row in [dict(ROW, link='javascript:void(0)'), dict(ROW, avatar='../file.webp'),
                    dict(ROW, avatar='https://example.org/file.webp')]:
            self.rows = [row]
            with self.assertRaises(ValueError):
                build.friend_page(PAGE, self.output, True)
        self.fetch.side_effect = None
        self.fetch.return_value = b'{"version":2,"friends":[]}'
        with self.assertRaises(ValueError):
            build.friend_page(PAGE, self.output, True)

    def test_skip_images_and_reject_wrong_hash(self):
        self.photo = b'wrong image'
        self.assertNotIn('<img ', build.friend_page(PAGE, self.output, False))
        with self.assertRaisesRegex(ValueError, 'does not match'):
            build.friend_page(PAGE, self.output, True)
