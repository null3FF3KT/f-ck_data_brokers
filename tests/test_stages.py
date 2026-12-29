"""Every screen names each request's stage the same way: the list, status, the status page, the send and forms pages."""

import io
import os
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from fuck_data_brokers import commands, pages, records, replies, stages, tracker

from .support import FdbCase


class StageTests(FdbCase):
    def stage_of(self, request):
        return stages.for_all(self.state)[request['ref']]

    def test_each_step_of_a_request_has_its_own_stage(self):
        self.person()
        first, second, third, fourth, fifth = tracker.prepare(self.state, 5)
        self.assertEqual(self.stage_of(first), 'to_send')
        tracker.mark_sent(self.state, [first['ref'], second['ref'], third['ref'], fourth['ref'], fifth['ref']])
        self.assertEqual(self.stage_of(first), 'waiting')
        replies.read_reply(self.state, first['ref'], 'We have deleted your information.')
        self.assertEqual(self.stage_of(first), 'closed')
        replies.read_reply(self.state, second['ref'], 'Please provide your date of birth and home address so we can locate you.')
        self.assertEqual(self.stage_of(second), 'to_send')  # the answer is written and waits to go
        replies.read_reply(self.state, third['ref'], 'We have not declined your request. Please provide your date of birth so we can locate you.')
        self.assertEqual(self.stage_of(third), 'needs_you')  # held for you to read first
        for _ in range(2):
            replies.read_reply(self.state, fourth['ref'], 'We are unable to process your request.')
            records.clear_mail(self.state, lambda item: item['ref'] == fourth['ref'])  # as if it went
        self.assertEqual(self.stage_of(fourth), 'escalated')
        self.state['requests'][fifth['ref']]['state'] = 'bounced'
        self.assertEqual(self.stage_of(fifth), 'dead_end')
        self.assertEqual(stages.counts(self.state), {'Needs you': 1, 'Ready to send': 1, 'Escalated': 1, 'Closed': 1, 'Dead end': 1})
        self.assertEqual(tracker.status(self.state)['by_stage'], stages.counts(self.state))

    def test_the_list_and_the_pages_show_the_stage(self):
        request = self.sent_request()
        replies.read_reply(self.state, request['ref'], 'We have not declined your request. Please provide your date of birth so we can locate you.')
        out = io.StringIO()
        with redirect_stdout(out):
            commands.do_list(self.state)
        self.assertIn('Needs you', out.getvalue())
        self.assertIn('By stage: Needs you 1.', out.getvalue())
        self.assertNotIn('\033[', out.getvalue())  # no colour codes in a pipe or a file
        status = Path(pages.write_status_page(self.state)).read_text(encoding='utf-8')
        self.assertIn('class="stage"', status)
        self.assertIn('>Needs you</span>', status)
        send = Path(pages.write_send_page(self.state)).read_text(encoding='utf-8')
        self.assertIn('>Needs you</span>', send)

    def test_colour_only_in_a_terminal_that_wants_it(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True
        self.assertEqual(stages.coloured('closed', 'Closed', Terminal()), '\033[32mClosed\033[0m')
        with mock.patch.dict(os.environ, {'NO_COLOR': '1'}):
            self.assertEqual(stages.coloured('closed', 'Closed', Terminal()), 'Closed')
        self.assertEqual(stages.coloured('closed', 'Closed', io.StringIO()), 'Closed')
