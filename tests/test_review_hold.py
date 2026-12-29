"""Answers held for the person to read first: a reply that pushes back, a sentence that reads another way, or a final
notice for a reply that refuses nothing waits on the send page instead of going out on the next "send"."""

import io
import os
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from fuck_data_brokers import commands, pages, records, replies, tracker

from .support import FdbCase


class ReviewHoldTests(FdbCase):
    def read(self, request, text):
        return replies.read_reply(self.state, request['ref'], text)

    def sent(self, password='app-password-for-test'):
        seen, server, no_wait = self.mail_server()
        with server, no_wait, mock.patch.dict(os.environ, {'FDB_SMTP_HOST': 'mail.example.org'}):
            tracker.send_all(self.state, 20, password)
        return seen['messages']

    def test_a_denied_exemption_is_not_a_refusal(self):
        reply = ('As a B2B company, we only store business email addresses. To be clear, we do not claim that our use of B2B data '
                 'excludes private individuals, or that that data is otherwise exempt from deletion obligations. '
                 'Please let us know if you have a work email address.')
        self.assertNotEqual(replies.classify(reply), 'refused')
        self.assertEqual(replies.classify('Your data is exempt from deletion, so we cannot process this request.'), 'refused')

    def test_an_authorized_agent_paragraph_asks_nothing_of_you(self):
        reply = ('So we can act on your request, please submit it through our privacy request form. If you are an authorized agent acting '
                 'for someone else, choose the form\'s authorized agent option and upload the consumer\'s signed permission or power of '
                 'attorney. This reply is neither a denial of your request nor confirmation that we have begun processing it.')
        self.assertEqual(replies.classify(reply), 'use_form')

    def test_a_reply_that_says_the_last_answer_misread_it_is_held(self):
        request = self.sent_request()
        result = self.read(request, 'Our response did not ask for additional details. Please provide your date of birth and home address so we can locate you.')
        self.assertEqual(result['kind'], 'wants_details')
        self.assertIn('misread', result['held'])
        self.assertIn('approve ' + request['ref'], result['meaning'])
        self.assertEqual(list(records.for_review(self.state)), [request['ref'] + ':answer-wants_details'])
        self.assertEqual(self.sent(), [])  # nothing goes on its own, whoever sends
        page = Path(pages.write_send_page(self.state)).read_text(encoding='utf-8')
        self.assertIn('Held for you to read first', page)
        self.assertEqual(records.approve(self.state, [request['ref']]), [request['ref'] + ':answer-wants_details'])
        self.assertEqual(records.for_review(self.state), {})
        self.assertEqual(len(self.sent()), 1)

    def test_a_sentence_that_reads_another_way_holds_the_answer(self):
        request = self.sent_request()
        result = self.read(request, 'We were not able to find any data associated with the email address you provided. '
                                    'Please provide your date of birth and home address so we can search again.')
        self.assertEqual(result['kind'], 'wants_details')
        self.assertIn('no_record', result['held'])
        self.assertEqual(self.sent(), [])

    def test_a_plain_demand_is_answered_without_waiting(self):
        request = self.sent_request()
        result = self.read(request, 'Please provide your date of birth and home address so we can locate you.')
        self.assertEqual((result['kind'], result.get('held')), ('wants_details', None))
        self.assertEqual(len(self.sent()), 1)

    def test_a_final_notice_for_a_reply_that_refuses_nothing_waits(self):
        request = self.sent_request()
        self.read(request, 'Please send a copy of your driver\'s license.')
        self.sent()
        result = self.read(request, 'We still need a copy of your driver\'s license before we can act.')
        self.assertEqual(result['answer']['kind'], 'final_notice')
        self.assertIn('not a refusal', result['held'])
        self.assertEqual(self.sent(), [])

    def test_a_second_refusal_still_sends_the_final_notice(self):
        request = self.sent_request()
        self.read(request, 'We are unable to process your request.')
        self.sent()
        result = self.read(request, 'We are unable to process your request.')
        self.assertEqual((result['answer']['kind'], result.get('held')), ('final_notice', None))
        self.assertEqual(len(self.sent()), 1)

    def test_approve_names_what_it_let_go_and_skip_drops_a_held_answer(self):
        request = self.sent_request()
        self.read(request, 'We have not declined your request. Please provide your date of birth so we can locate you.')
        out = io.StringIO()
        with redirect_stdout(out):
            commands.do_approve(self.state, ['req-00000000'])
        self.assertIn('Nothing held', out.getvalue())
        self.assertIn(request['ref'] + ':answer-wants_details', out.getvalue())  # what still waits is named
        records.clear_mail(self.state, lambda item: item['ref'] == request['ref'], sent=False)
        self.assertEqual(records.for_review(self.state), {})
        self.assertEqual(self.sent(), [])
