"""Launch -> Studio container contract, no Qt or real Qiita API required."""
import json
from pathlib import Path
import sys
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

LAUNCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAUNCH/'src'))
from logos_launch import open_host, find_container


class LogosLaunchTest(unittest.TestCase):
    def setUp(self):
        self.host = open_host(LAUNCH, LAUNCH/'not-used-by-sample')
        self.addCleanup(self.host.close)

    def get(self, path):
        with urlopen(self.host.url+path, timeout=3) as response:
            return response.read()

    def post(self, command, headers=None):
        with urlopen(Request(self.host.url+'api/run', data=json.dumps({'command':command}).encode(),
                             headers={'Content-Type':'application/json', **(headers or {})}), timeout=3) as response:
            return json.load(response)

    def test_container_and_assets(self):
        self.assertEqual(find_container(LAUNCH), LAUNCH.parent/'FRB_Studio/container/logos')
        self.assertIn(b'FRB Logos Console', self.get(''))
        self.assertIn(b'FRBWagamamaListSet', self.get('components/data_explorer/data_explorer.js'))
        config = json.loads(self.get('api/config'))
        result = self.post(config['example'])
        self.assertEqual(result['columns'], ['タイトル','タグ'])
        self.assertEqual(len(result['rows']), 4)
        self.assertEqual(result['rows'][0], ['FRB',['FRB','ESP32']])
        self.assertEqual(self.post('ブログ.Qiita.全記事.一覧表示(タグ,タイトル)')['rows'][0], [['FRB','ESP32'],'FRB'])

    def test_reject_update_and_foreign_origin(self):
        for command, headers, expected in [('ブログ.Qiita.全記事.記事更新()',{},400),
                                          ('ブログ.Qiita.全記事.一覧表示(タイトル)',{'Origin':'https://example.invalid'},403)]:
            with self.assertRaises(HTTPError) as cm: self.post(command, headers)
            self.assertEqual(cm.exception.code, expected)
        with self.assertRaises(HTTPError) as cm: self.get('runtime.py')
        self.assertEqual(cm.exception.code, 404)
        with self.assertRaises(HTTPError) as cm: urlopen('http://'+self.host.url.split('/')[2]+'/api/config', timeout=3)
        self.assertEqual(cm.exception.code,404)

    def test_close_and_reopen(self):
        self.host.close()
        with self.assertRaises(URLError): self.get('api/config')
        replacement = open_host(LAUNCH, LAUNCH/'not-used-by-sample')
        self.addCleanup(replacement.close)
        self.assertNotEqual(self.host.url,replacement.url)
        with urlopen(replacement.url+'api/config',timeout=3) as response: self.assertEqual(response.status,200)


if __name__ == '__main__': unittest.main()
