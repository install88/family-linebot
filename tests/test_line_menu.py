import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests


class LineMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(requests, 'get', return_value=Mock(status_code=200, json=lambda: [])), contextlib.redirect_stdout(io.StringIO()):
            spec = importlib.util.spec_from_file_location('menu_bot', Path(__file__).parents[1] / 'bot.py')
            cls.bot = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.bot)

    def test_group_menu_contains_six_safe_command_actions(self):
        message = self.bot.build_menu_message().as_json_dict()
        actions = [item['action'] for item in message['quickReply']['items']]
        self.assertEqual(len(actions), 6)
        self.assertEqual([a['text'] for a in actions], [command for _, command in self.bot.MENU_ACTIONS])
        self.assertTrue(all(a['type'] == 'message' for a in actions))
        self.assertIn('/行程 停課說明', [a['text'] for a in actions])

    def test_group_menu_command_replies_without_changing_settings(self):
        event = SimpleNamespace(message=SimpleNamespace(text='/選單'), reply_token='offline-token',
                                source=SimpleNamespace(type='group', group_id='offline-group'))
        with patch.object(self.bot, 'GROUP_ID', 'existing-group'), patch.object(self.bot, 'line_bot_api') as api, \
                patch.object(self.bot, '_set_config') as save:
            self.bot.handle_message(event)
        api.reply_message.assert_called_once()
        self.assertIsNotNone(api.reply_message.call_args.args[1].quick_reply)
        save.assert_not_called()

    def test_rich_menu_matches_command_buttons_and_dimensions(self):
        menu = json.loads((Path(__file__).parents[1] / 'assets/line-rich-menu.json').read_text(encoding='utf-8'))
        self.assertEqual(menu['size'], dict(width=2500, height=1686))
        self.assertTrue(menu['selected'])
        self.assertEqual([a['action']['text'] for a in menu['areas']], [c for _, c in self.bot.MENU_ACTIONS])
        for area in menu['areas']:
            b = area['bounds']
            self.assertGreater(b['width'], 0)
            self.assertGreater(b['height'], 0)
            self.assertLessEqual(b['x'] + b['width'], 2500)
            self.assertLessEqual(b['y'] + b['height'], 1686)


if __name__ == '__main__':
    unittest.main()
