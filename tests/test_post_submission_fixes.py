"""Fixes found after the submission (30 Nov - 1 Dec 2026) by monitoring and scoring the 29 Nov pilot run:

  * the read-back the driver answers YES to was English for every driver (service.py hard-coded it);
  * the `agent.tool` log line did not say WHY a call failed (BOOKING_KILLED had to be rebuilt from the turn's path);
  * a driver who asked for a slot while a request was already with the warehouse was told "no slot".
"""
import json
import logging

import psycopg
import pytest

from setuhaul.agent import replies
from setuhaul.agent.models import FakeModel
from setuhaul.agent.orchestrator import Orchestrator, _tool_code
from test_api import Driver, add_driver, app, client, dsn, keys  # noqa: F401
from test_orchestrator import converse_to_yes, exd, echo_template, in_90, options_of


# ---------------------------------------------------------------- the log line says why
@pytest.mark.parametrize("value,kept", [("BOOKING_KILLED", True), ("NOT_ALLOWED_IN_SUBMITTED", True),
                                         ("NO_SLOT_ON_REQUESTED_DAY", True), ("no feasible slot", False),
                                         ("Driver said: call me on 9876543210", False), (None, False), (7, False),
                                         ("X" * 80, False)])
def test_only_codes_reach_the_tool_log_line_never_sentences(value, kept):
    assert (_tool_code(value) == value) if kept else (_tool_code(value) is None)


def _tool_events(caplog) -> list[dict]:
    out = []
    for r in caplog.records:
        if r.name == "setuhaul.telemetry":
            e = json.loads(r.getMessage())
            if e.get("event") == "agent.tool":
                out.append(e)
    return out


# ---------------------------------------------------------------- the read-back follows the driver's language
def _to_read_back(app_, client_, dsn, lang: str, pick_text: str):
    _, phone, _ = add_driver(dsn)
    d = Driver(client_, phone)
    model = FakeModel(extractions=[exd(delay_kind="ARRIVAL_TIME", declared_eta_local=in_90(), exception_type="TRAFFIC",
                                       language=lang)], replies=[echo_template])
    orch = Orchestrator(app_.state.service, app_.state.sessions, model)
    r1 = orch.handle(d.say("Traffic. Reaching in about 90 minutes, any slot?"))
    assert "options" in r1.path
    second = options_of(app_, d)[1]
    model.extractions.append(exd(intent="BOOK", selected_option_id=second["option_id"], language=lang))
    return d, orch, model, orch.handle(d.say(pick_text)), second


@pytest.mark.parametrize("lang,pick_text,marker", [("en", "2", "You selected dock"),
                                                    ("hi-Latn", "2 wala de do bhai", "Aapne dock"),
                                                    ("hi", "दूसरा वाला दे दो", "आपने डॉक")])
def test_the_read_back_is_in_the_drivers_language_and_is_what_the_database_recorded(app, client, dsn, lang, pick_text,
                                                                                    marker):
    d, _, _, r2, second = _to_read_back(app, client, dsn, lang, pick_text)
    assert r2.path == ["select"]
    assert r2.reply == replies.t("read_back", lang, dock_code=second["dock_code"], start=second["start"])
    assert r2.reply.startswith(marker) and "YES" in r2.reply          # the keyword the driver sends stays YES
    with psycopg.connect(dsn) as c:                                   # the consent record is the text the driver saw
        body = c.execute("""SELECT body_masked FROM setuhaul.chat_messages WHERE thread_id=%s AND sender_type='AGENT'
                            ORDER BY message_id DESC LIMIT 5""", (d.thread,)).fetchall()
    assert any(marker in (b[0] or "") for b in body)


def test_an_unknown_language_is_refused_by_the_tool_not_guessed():
    from pydantic import ValidationError
    from setuhaul.api.service import SelectArgs
    oid = "00000000-0000-0000-0000-000000000000"
    assert SelectArgs(option_id=oid).language == "en"                 # callers that do not say get English, as before
    for bad in ("fr", "HI", "hinglish", ""):
        with pytest.raises(ValidationError):
            SelectArgs(option_id=oid, language=bad)


# ---------------------------------------------------------------- a second ask while a request is pending
def test_asking_for_a_slot_while_a_request_is_pending_says_so_and_logs_the_code(app, client, dsn, caplog):
    d, orch, r3, second = converse_to_yes(app, client, dsn)
    assert r3.path == ["confirmation", "book"]                        # the request is with the warehouse
    orch.model.extractions.append(exd(intent="ASK_OPTIONS", language="en"))
    with caplog.at_level(logging.INFO, logger="setuhaul.telemetry"):
        r4 = orch.handle(d.say("Any other slot?"))
    refused = [e for e in _tool_events(caplog) if e["tool"] == "find_feasible_options" and e["status"] == "ERROR"]
    assert refused and refused[0].get("code") == "NOT_ALLOWED_IN_SUBMITTED"       # the log now says why
    assert "already-pending" in r4.path
    assert r4.reply == replies.t("pending", "en", dock_code=second["dock_code"], start=second["start"])
    assert "could not find a slot" not in r4.reply                    # it was never a capacity answer
