# After the submission: what monitoring and evaluation found (30 Nov – 1 Dec 2026)

The challenge submission was made on 29 Nov 2026 from `main` at `95f1cf3`. Nothing in this document was part of it.
It records what was done in the two days after: a health dashboard was set up, the reply judge was tried a second
way, the pilot's logs were read, and four defects were found and fixed on a branch.

**Status of the fixes: on the branch `post-submission/findings-and-fixes`, tested locally, not deployed.** The
synthetic pilot still runs the release recorded on 29 Nov 2026.

## 1. In one table

| Area | What was done | What it found |
|---|---|---|
| Operational metrics | A CloudWatch dashboard, `setuhaul-pilot-health`, made by hand: 5 infrastructure charts and 4 charts from the agent's log events | 17 tool calls that ended in `ERROR` in one week. 13 were the booking kill switch working. 4 were a real defect (§4.3) |
| Reply quality on the pilot | A LangSmith dashboard, `SetuHaul pilot quality`, charting the online judge's scores and how many turns it scored | The online judge scored 18 turns on 26 and 27 Nov and none after, including the recorded run on 29 Nov |
| A second judge | The judge's rubric copied into a LangSmith evaluator and run on 26 pilot replies and on the 30-reply test set | The copy is a weaker judge than the calibrated one (§3). It also flagged a real defect: the consent read-back was English for every driver (§4.1) |
| Guardrails in the logs | Every tool error traced to its cause | The kill switch refused 13 bookings and each one was handed to a person. The log line did not say why (§4.2) |

## 2. Operational metrics

Before this, monitoring was 14 CloudWatch alarms and per-message traces, with no screen showing trends
(`SUBMISSION.md`, *What does not work yet*). The dashboard is now in place in the pilot's AWS account. It was created in
the console and is **not** in the CDK stack, so it is not reproducible from this repository.

| Chart | Source |
|---|---|
| Oldest message in queue, with the 300-second alarm line | SQS metric |
| Dead-letter queue | SQS metric |
| Lambda errors, all functions | Lambda metric |
| API errors, 4xx and 5xx | API Gateway metric |
| Approval workflow failed or timed out | Step Functions metric |
| Agent turn time, typical and slowest 5% | `agent.turn` log event |
| Messages by reader: model or rules fallback | `agent.turn` log event |
| Tool calls by tool and status | `agent.tool` log event |
| Escalations | `agent.turn` log event |

What one week of data showed (24–30 Nov 2026, synthetic traffic only):

- the queue never came near its alarm, and the dead-letter queue stayed at zero;
- typical agent turn time about 8 seconds, slowest about 11;
- the rules fallback read 2 messages; the model read the rest;
- 4xx responses up to 7 in a period and a few 5xx, all under the alarm limits. Their causes were not investigated.

The log charts can look back seven days only, because that is the log retention.

## 3. Evaluation: the same rubric, judged two ways

The project's judge (`setuhaul/agent/judge_core.py`, prompt `judge-p2`) agrees with a human reviewer within one point
on 93.3% of scores (`docs/evaluation/LLM_JUDGE.md`). To see what that agreement depends on, its rubric was copied into
LangSmith and run with the same model at temperature 0, without the parts that surround the prompt in the project's own
judge.

**On the frozen 30-reply set** (`evals/results/langsmith_judge_copy_20261130.json`; human scores cover 20 replies, 60 scores):

| Judge | Within one point of the human | Mean absolute error |
|---|---|---|
| The project's judge (25 Nov 2026 run) | 93.3% | 0.30 |
| Always answering 5 | 88.3% | 0.52 |
| LangSmith copy, given the reply and its expected language | 81.7% | 0.57 |
| LangSmith copy, also given the driver's messages | 80.0% | 0.67 |

- The copy does worse than always answering 5.
- The first explanation tried, that the copy lacked the driver's messages, was tested and was wrong: adding them
  changed nothing material.
- What still differs and was not tested: the project's judge must quote the reply and give a reason for each score,
  and an answer that fails that check is discarded; it is also given the situation, and its inputs are fenced.
- Where the copy goes wrong: it scores clarity 2 or 3 on about eight replies the human scored 5, and it called correct
  Hinglish replies the wrong language (J13 in both runs, J06 in the second).

**On 26 pilot replies from 29 Nov 2026:** tone 5.00, language match 4.69, clarity 4.35 on average. Two replies were
scored 1 for language; both were checked by hand and are the real defect in §4.1. Three of the five low clarity scores
were short, correct replies to a safety report.

**Conclusion.** The LangSmith copy is switched off and is not used for anything. A rubric that reads well is not
evidence that a judge works; the measured agreement is. The human check behind the 93.3% is still one reviewer and
not blind.

Cost of this work on the evaluation key: two 30-reply runs at about $0.04 each, and 27 single calls on pilot replies.

## 4. Defects found, and their fixes on the branch

### 4.1 The consent read-back was English for every driver

- **Seen:** 29 Nov 2026, twice. A driver writing Hinglish picked a slot and was asked *"You selected dock D1 at
  10:00 PM on 29 Nov. Shall I request it? Reply YES to confirm."*
- **Cause:** the read-back was one English sentence written in `setuhaul/api/service.py`. Every other reply goes
  through the language templates in `setuhaul/agent/replies.py`; this one did not.
- **Why it matters:** it is the message the driver answers YES to.
- **Fix:** the read-back is now a template in English, Hindi and Hinglish. The `select_option` tool takes the driver's
  language (`en`, `hi` or `hi-Latn`; anything else is refused) and the database records the text in that language, so
  the consent record is still exactly what the driver saw. The English text is unchanged.
- **Open:** the Hindi and Hinglish wording awaits the owner's review, like the other templates added in November.

### 4.2 The tool log line did not say why a call failed

- **Seen:** the dashboard counted 13 `hold_option` errors. The log event carried the tool and the status but not the
  code, so the cause had to be rebuilt from each turn's path.
- **What they were:** all 13 follow one sequence: the driver confirms, the hold is refused with `BOOKING_KILLED`
  because the kill switch is engaged, and the agent opens an escalation and tells the driver a coordinator will help.
  13 of 13 were escalated. This is the guardrail working; booking was off on those days (24–27 Nov).
- **Fix:** the `agent.tool` event now carries `code` and `reason`, only when the value is a code from the fixed
  vocabularies (`BOOKING_KILLED`, `NOT_ALLOWED_IN_SUBMITTED`, `NO_SLOT_ON_REQUESTED_DAY`). A sentence never reaches the log.
- **Not changed:** the status of a refused call is still `ERROR`. Renaming it would touch every caller; the code now
  tells a refusal from a fault.

### 4.3 "No slot" when a request was already with the warehouse

- **Seen:** 4 times on 26 and 27 Nov 2026. A driver with a request pending asked for a slot again and was told *"I
  could not find a slot that works right now. Please call your dispatcher."*
- **Cause:** while a request is pending the booking flow refuses a new search (`NOT_ALLOWED_IN_SUBMITTED`). The
  agent treated that refusal like an empty search.
- **Fix:** the agent now makes one read-only status call and tells the driver what is pending: the dock, the time,
  and that it is not confirmed yet. Nothing is booked or changed. Reproduced locally before the fix, with the same
  three tool results as on the pilot.

### 4.4 A test that failed once in CI

- **Seen:** 29 Nov 2026, on PR #65: `tests/test_lifecycle_0048.py::test_rejected_cancellation_after_no_show_hands_it_back`
  failed and passed on a re-run.
- **Cause:** the test fixture built a dock code from 4 random hex digits, which can repeat across the many docks one
  test session creates.
- **Fix:** the fixture uses all 8 digits. Test code only.

## 5. Verification of the branch

Run locally on 1 Dec 2026 against a private PostgreSQL 18.6 cluster started by `scripts/start_local.py --db-only`.
No AWS call was made by any test. CI has not run on this branch, because no pull request is open.

| Check | Result |
|---|---|
| New tests, `tests/test_post_submission_fixes.py` | 13 passed |
| Full suite, `python -m pytest tests -q` | 2,247 tests: **2,245 passed, 2 skipped, 0 failed**, over two runs (see below) |

The full suite did not pass in one run on this machine, for reasons outside the code:

- The first full run was started as a detached process. In it, 2,093 tests passed, 147 stopped in set-up with
  `PermissionError` on pytest's temporary folder, and 5 in `tests/test_pipeline.py` failed because the process found
  the Windows `bash.exe` stub and not Git Bash.
- The 19 files those 152 tests belong to were then run again in the normal shell with a private temporary folder:
  **540 passed**, none failed.
- So every test has passed at least once on the branch, and no failure pointed at the code. A single clean run of
  the whole suite is what CI will give once a pull request is open.

The count is the 2,234 tests of the submission's CI run plus the 13 new ones. Two are skipped locally against one in CI.

## 6. Still open

- **Not deployed.** None of the four fixes is on the pilot.
- **The online judge has not scored since 27 Nov 2026.** Why was not investigated. Until it scores again, the quality
  dashboard shows 18 turns from two days.
- **The dashboard is not in code**, and it labels a guardrail refusal as an error until the pilot runs a release with §4.2.
- **The 4xx and 5xx responses** on the dashboard were not traced.
- **Hindi and Hinglish read-back wording** awaits review.
- **The judge's human check** is still one reviewer, not blind.
