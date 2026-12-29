"""Where each request stands, as one of six stages that every screen names and colours the same way: the list in the
terminal, "status", the status page, the send page and the forms page. The words of "where it stands" stay as they
were; the stage says at a glance whether the next step is yours, theirs, or nobody's."""

from __future__ import annotations

import os
import sys

from . import records, regions
from .shapes import Request, State

# In the order a person acts on them. Each: the label, the page's colours (text, background) and the terminal's colour.
STAGES = {
    'needs_you': ('Needs you', '#7c2d12', '#fde68a', '33'),       # a form to fill, an ID wall, an answer held for you to read
    'to_send': ('Ready to send', '#1e3a8a', '#dbeafe', '34'),     # a letter or follow-up is written and waits to go
    'waiting': ('Waiting on them', '#1f2937', '#e5e7eb', '0'),    # sent, received, answered: the clock is theirs
    'escalated': ('Escalated', '#7f1d1d', '#fecaca', '31'),       # refused twice: final notice, then a complaint
    'closed': ('Closed', '#14532d', '#bbf7d0', '32'),             # they say deleted, or they hold nothing
    'dead_end': ('Dead end', '#4b5563', '#f3f4f6', '90'),         # their address is dead, or the broker is off your list
}
ENDED = ('done', 'no_record', 'suppressed', 'bounced')


def stage(state: State, request: Request, held: set[str] | frozenset[str] = frozenset(), queued: set[str] | frozenset[str] = frozenset()) -> str:
    """The stage of one request. `held` and `queued` are the references with a follow-up held for review and with any
    follow-up waiting to go; for_all() works them out once for every request."""
    key, ref = request['state'], request['ref']
    if key in ('done', 'no_record'):
        return 'closed'
    if key == 'bounced' or (key not in ENDED and (not regions.allowed(state, request) or (state['brokers'].get(request['broker']) or {}).get('left_out'))):
        return 'dead_end'
    if ref in held or key in ('form', 'id_wall', 'form_blocked') or (key == 'draft' and records.form_waiting(request)):
        return 'needs_you'
    if key == 'refused':
        return 'escalated'
    if key in ('draft', 'form_followup') or ref in queued:
        return 'to_send'
    return 'waiting'  # sent, acknowledged, answered, and an opt-out that still waits for the deletion


def for_all(state: State) -> dict[str, str]:
    """{reference: stage} for every request."""
    held = {name.partition(':')[0] for name in records.for_review(state)}
    queued = {item['ref'] for item in state.get('mail', [])}
    return {ref: stage(state, request, held, queued) for ref, request in state['requests'].items()}


def counts(state: State) -> dict[str, int]:
    """How many requests are at each stage, in the order of STAGES, leaving out stages with none."""
    found = list(for_all(state).values())
    return {STAGES[key][0]: found.count(key) for key in STAGES if key in found}


def label(key: str) -> str:
    return STAGES[key][0]


def badge(key: str) -> str:
    """The stage as a coloured label on a page. The words are always there: the colour only helps the eye."""
    text, colour, background, _ = STAGES[key]
    return '<span class="stage" style="color:' + colour + ';background:' + background + '">' + text + '</span>'


def coloured(key: str, text: str, stream: object = None) -> str:
    """The text in the stage's colour in a terminal that shows colour, and as it is everywhere else (a file, a pipe, NO_COLOR)."""
    stream = stream or sys.stdout
    code = STAGES[key][3]
    if code == '0' or os.environ.get('NO_COLOR') or not getattr(stream, 'isatty', lambda: False)():
        return text
    return '\033[' + code + 'm' + text + '\033[0m'
