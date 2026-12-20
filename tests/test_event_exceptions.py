import contextlib
import importlib.util
import io
import json
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import requests


DATES = ['2027-01-01', '2027-01-08', '2027-02-05']


class EventExceptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(requests, 'get', return_value=Mock(status_code=200, json=lambda: [])), contextlib.redirect_stdout(io.StringIO()):
            spec = importlib.util.spec_from_file_location('calendar_bot', Path(__file__).parents[1] / 'bot.py')
            cls.bot = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.bot)

    def setUp(self):
        self.events = [dict(id=5, title='運動', time='14:00', recurring='weekly',
                            weekday=4, remind_hours=6, last_notified=None)]
        self.rows = [dict(key='event_skip_dates:5', value=json.dumps(DATES))]
        self.response = Mock(status_code=200, json=lambda: self.rows)
        self.api = Mock()
        self.mark = Mock()
        self.save = Mock(return_value=True)
        for item in [patch.object(self.bot, '_load_group_id'),
                     patch.object(self.bot, 'GROUP_ID', 'offline-test-group'),
                     patch.object(self.bot, 'db_get_events', side_effect=lambda: self.events),
                     patch.object(self.bot, 'db_mark_event_notified', self.mark),
                     patch.object(self.bot, 'db_delete_event'),
                     patch.object(self.bot, '_set_config', self.save),
                     patch.object(self.bot, 'line_bot_api', self.api),
                     patch.object(self.bot.http_requests, 'get', return_value=self.response)]:
            item.start()
            self.addCleanup(item.stop)

    def check(self, date, hour=8):
        moment = datetime.fromisoformat(f'{date}T{hour:02d}:00:00+08:00')
        clock = Mock()
        clock.now.return_value = moment
        # Keep date parsing real while freezing only now().
        clock.strptime = datetime.strptime
        with patch.object(self.bot, 'datetime', clock):
            return self.bot.app.test_client().get('/check-reminders')

    def test_three_cancelled_fridays_are_not_sent_or_marked(self):
        for date in DATES:
            with self.subTest(date=date):
                self.assertEqual(datetime.fromisoformat(date).weekday(), 4)
                self.assertEqual(self.check(date).json['sent'], 0)
        self.api.push_message.assert_not_called()
        self.mark.assert_not_called()

    def test_other_fridays_still_send(self):
        for date in ['2026-12-25', '2027-01-15', '2027-02-12']:
            with self.subTest(date=date):
                self.assertEqual(self.check(date).json['sent'], 1)
        self.assertEqual(self.api.push_message.call_count, 3)

    def test_cancellation_notice_is_preserved_at_six(self):
        self.events.append(dict(id=12, title='樂齡肌力停課', time='14:00',
                                date=DATES[0], recurring=None, remind_hours=8))
        self.assertEqual(self.check(DATES[0], 6).json['sent'], 1)
        self.mark.assert_called_once_with(12, DATES[0])
        self.assertIn('樂齡肌力停課', self.api.push_message.call_args.args[1].text)

    def test_exception_does_not_cancel_other_weekly_events(self):
        self.events.append(dict(self.events[0], id=6, title='其他課程'))
        self.assertEqual(self.check(DATES[0]).json['sent'], 1)
        self.mark.assert_called_once_with(6, DATES[0])

    def test_no_config_keeps_existing_weekly_behavior(self):
        self.rows.clear()
        self.assertEqual(self.check(DATES[0]).json['sent'], 1)

    def test_config_failure_does_not_send_cancelled_weekly_event(self):
        self.response.status_code = 503
        self.assertEqual(self.check(DATES[0]).json['sent'], 0)
        self.mark.assert_not_called()

    def test_config_failure_does_not_block_one_time_notice(self):
        self.response.status_code = 503
        self.events.append(dict(id=12, title='樂齡肌力停課', time='14:00',
                                date=DATES[0], recurring=None, remind_hours=8))
        self.assertEqual(self.check(DATES[0], 6).json['sent'], 1)
        self.mark.assert_called_once_with(12, DATES[0])

    def test_network_failure_defers_weekly_reminder(self):
        with patch.object(self.bot.http_requests, 'get', side_effect=requests.Timeout):
            self.assertEqual(self.check(DATES[0]).json['sent'], 0)
        self.mark.assert_not_called()

    def test_invalid_config_is_not_treated_as_no_exceptions(self):
        for value in ['invalid-json', '{}', '["2027-02-30"]', '["20270101"]']:
            with self.subTest(value=value):
                self.rows[0]['value'] = value
                self.assertEqual(self.check(DATES[0]).json['sent'], 0)

    def test_list_shows_exceptions_and_one_time_notices(self):
        self.events.append(dict(id=12, title='樂齡肌力停課', time='14:00',
                                date=DATES[0], recurring=None, remind_hours=8))
        message = self.bot.build_event_list()
        for date in DATES:
            self.assertIn(date, message)
        self.assertIn('不提醒', message)
        self.assertIn('#12', message)

    def test_list_warns_when_exceptions_unavailable(self):
        self.response.status_code = 503
        self.assertIn('排除日期讀取失敗', self.bot.build_event_list())

    def test_skip_command_merges_dates_and_preserves_existing_exceptions(self):
        message = self.bot.handle_event_command('略過 5 2027-01-15 20270122')
        self.assertIn('已設定', message)
        key, value = self.save.call_args.args
        self.assertEqual(key, 'event_skip_dates:5')
        self.assertEqual(json.loads(value), sorted(DATES + ['2027-01-15', '2027-01-22']))
        self.assertIn('停課', message)

    def test_restore_command_only_removes_requested_date(self):
        message = self.bot.handle_event_command('恢復 5 2027-01-08')
        self.assertIn('已恢復', message)
        self.assertEqual(json.loads(self.save.call_args.args[1]), [DATES[0], DATES[2]])

    def test_invalid_skip_commands_never_write(self):
        for command in ['略過', '略過 five 2027-01-01', '略過 99 2027-01-01',
                        '略過 5 2027-02-30', '略過 5 2027-01-02',
                        '略過 5 2027-01-15 2027-01-02', '恢復 5 錯誤日期']:
            with self.subTest(command=command):
                self.assertNotIn('✅', self.bot.handle_event_command(command))
        self.save.assert_not_called()

    def test_one_time_event_cannot_have_weekly_exception(self):
        self.events[0]['recurring'] = None
        self.assertNotIn('✅', self.bot.handle_event_command('略過 5 2027-01-01'))
        self.save.assert_not_called()

    def test_config_read_failure_prevents_exception_write(self):
        self.response.status_code = 503
        self.assertNotIn('✅', self.bot.handle_event_command('略過 5 2027-01-15'))
        self.save.assert_not_called()

    def test_config_write_failure_does_not_claim_success(self):
        self.save.return_value = False
        self.assertNotIn('✅', self.bot.handle_event_command('略過 5 2027-01-15'))
        self.save.assert_called_once()

    def test_help_explains_skip_and_restore_commands(self):
        for message in [self.bot.event_help(), self.bot.build_help(), self.bot.handle_event_command('說明')]:
            self.assertIn('/行程 略過', message)
            self.assertIn('/行程 恢復', message)


if __name__ == '__main__':
    unittest.main()
