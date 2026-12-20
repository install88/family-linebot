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
        for item in [patch.object(self.bot, '_load_group_id'),
                     patch.object(self.bot, 'GROUP_ID', 'offline-test-group'),
                     patch.object(self.bot, 'db_get_events', side_effect=lambda: self.events),
                     patch.object(self.bot, 'db_mark_event_notified', self.mark),
                     patch.object(self.bot, 'db_delete_event'),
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


if __name__ == '__main__':
    unittest.main()
