import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from scripts import build

class FriendTest(unittest.TestCase):
    def test_new_friend(self):
        page = """<head></head><div class="markdown-body"><table><thead><tr>
        <th>名字</th><th>链接</th><th>描述</th></tr></thead><tbody>
        <tr><td>Test</td><td><a href="https://example.org/">site</a></td>
        <td>&lt;example&gt;</td></tr></tbody></table></div>"""
        comment = dict(user=dict(id=123, login='friend'), reactions=dict(heart=1),
                       body='名字：Test\n链接：https://example.org\n描述：hello')
        buf = io.BytesIO()
        build.Image.new('RGB',(32,32)).save(buf,'PNG')
        with tempfile.TemporaryDirectory() as d, patch.object(build,'ROOT',Path(d)), patch.object(build,'api',return_value=[comment]), patch.object(build,'request',return_value=buf.getvalue()) as fetch:
            root = Path(d)
            (root/'site').mkdir()
            (root/'site/friends.css').write_text('')
            new = build.friend_page(page,root/'docs',True)
            fetch.assert_called_once_with('https://avatars.githubusercontent.com/u/123?v=4&s=144')
            self.assertIn('&lt;example&gt;',new)
            self.assertIn('<img ',new)
            fetch.side_effect = OSError()
            self.assertEqual(build.friend_page(page,root/'cached',True),new)
            with patch.object(build,'ROOT',root/'cached'):
                (root/'cached/site').mkdir()
                (root/'cached/site/friends.css').write_text('')
                self.assertIn('>T</span>',build.friend_page(page,root/'offline',True))
