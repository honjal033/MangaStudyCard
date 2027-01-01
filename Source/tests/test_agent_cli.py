"""Offline CLI contracts. Never invoke a signed-in client in tests."""
import json
import unittest
from unittest.mock import patch
from support import SOURCE
from features.translation.providers import agent_cli as cli
from features.ocr import ai


class AgentCliTest(unittest.TestCase):
    def test_image_and_response(self):
        from PIL import Image
        cards = dict(cards=[dict(text='test')])
        for name, envelope in [
            ('antigravity',dict(event='result',result=dict(status='SUCCESS',response=json.dumps(cards)))),
            ('gemini',dict(response=json.dumps(cards))),
            ('claude',dict(result=json.dumps(cards))),
        ]:
            config = dict(transport=name, name=name, executable='offline')
            with self.subTest(name=name), patch.object(cli.subprocess,'Popen') as popen, patch.object(cli,'process_lifetime'):
                process = popen.return_value.__enter__.return_value
                process.returncode = 0
                process.communicate.return_value = json.dumps(envelope),''
                with ai.session(config,True) as send:
                    self.assertEqual(send(Image.new('RGB',(10,10))),cards)
                data = process.communicate.call_args.args[0]
                self.assertIn('image/png' if name=='claude' else 'ocr.png', data)
                self.assertEqual(process.communicate.call_count,1)
                with self.assertRaises(cli.RemoteError):
                    cli.decode(config,'{}')

    def test_missing_executable(self):
        with patch.object(cli.shutil,'which',return_value=None):
            for name in ['antigravity','gemini','claude']:
                with self.assertRaises(ValueError):
                    cli.runtime(name)


if __name__ == '__main__':
    unittest.main()
