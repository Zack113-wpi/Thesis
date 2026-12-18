# Retrieval API (`capture/retrieval.py`)

The tutor reads capture data **only** through this module. It never imports another `capture/` module and never opens `capture.db` itself. `tests/test_retrieval.py` checks every file under `tutor/` for both. Everything here is read-only:
- The file is opened with SQLite's `mode=ro` and `PRAGMA query_only = ON`.
- Any write through the connection raises `sqlite3.OperationalError`, even with `query_only` switched off.
- A test checks that a full sweep of the API leaves `capture.db` byte-for-byte unchanged.

```python
from capture.retrieval import CaptureReader, ItemType, Status

with CaptureReader("data/db/capture.db", embedder=tutor_embedder) as capture:
    for case in capture.list_cases():
        ...
    timeline = capture.get_timeline("pump-p101", statuses=[Status.active, Status.disputed])
```

The functions the spec names are methods of `CaptureReader`, with the spec's arguments:

| Method | Returns |
| --- | --- |
| `list_cases()` | `list[CaseInfo]`, by `case_id` |
| `get_case_summary(case_id)` | `CaseSummaryView`, or `None` if no summary has been written yet |
| `get_timeline(case_id, item_types=None, sources=None, statuses=None)` | `list[RecordView]` in sequence order |
| `get_turning_points(case_id=None, filters=None)` | `list[RecordView]`, by case, then sequence |
| `get_linked_cases(case_id, relation=None)` | `list[CaseLink]` |
| `search_records(query, filters=None, k=10)` | `list[SearchHit]`, best first |
| `get_records(record_ids)` | `list[RecordView]` in the order asked (added for the disclosure gate) |

All results are frozen Pydantic models, so the tutor cannot change them. The vocabulary is re-exported from this module, so the tutor never imports `capture.schema`:
- `ItemType`, `Source`, `Confidence`, `Status`, `RelationType`, `TargetKind`, `InputKind`
- `UNKNOWN`, `NONE`, `NA`

## Records: `RecordView`

`RecordView` has every field of the spec's record schema except the embedding, plus the kind of the record's input:

| Field | Meaning |
| --- | --- |
| `record_id`, `case_id`, `input_id` | IDs. Record IDs are global (`R1`, `R2`, …), not per case. |
| `input_kind` | The kind of the record's input: `document`, `transcript`, `answer` (to one follow-up question) or `agent_proposal`. Added at P2 for the review flag on stage-start context. (A `novice_requests` input, added at P4, makes no records, so no record has that kind.) |
| `item_type` | One of the 17 item types. |
| `content` | The expert's terms. |
| `raw_value` | For an observation: the reading with no interpretation, or `"none"` if the input gave none. `"n/a"` for other types. |
| `event_time` | Free text or ISO; `"unknown"` if not stated. |
| `recorded_time` | When Merge stored the record. |
| `sequence` | Timeline position (a float; only the order means anything). |
| `source` | `expert_testimony`, `documented`, `verified_evidence` or `agent_inferred`. |
| `confidence` | `low`, `medium`, `high` or `unstated`. |
| `status` | The **current** status: `active`, `disputed`, `revised`, `open` or `needs_confirmation`. |
| `status_reason` | Why the record has that status (below). |
| `confirmed_by_expert` | `True` for an agent-inferred record the expert confirmed (Q3). Its `source` stays `agent_inferred`; show it as "agent_inferred · confirmed by expert". |
| `context_tags` | Tuple of strings, possibly empty. |
| `frame_before`, `trigger`, `frame_after`, `behavior_change` | For turning points; `"n/a"` for other types. `trigger` is a cue's record ID, or `"unknown"`. |
| `relations` | Relations stored on this record (it is the source). |
| `referenced_by` | Relations from other records that point at this one. |

Each relation is a `RelationView`:
- `relation_id`, `type`, `source_record_id`, `target_id`, `note`
- `target_kind`: `record`, or for `answers` the `question` or `gap` the record answers. Those IDs are capture's own; the tutor can ignore `answers` relations.

### Statuses the tutor will see

The timeline returns **every** status unless `statuses` is given. The spec's rule is that disputed records are shown as disputed, not hidden.

| Status | When | `status_reason`, for example |
| --- | --- | --- |
| `active` | The default. Also an agent-inferred record the expert confirmed. | `initial`; `confirmed by expert in I7: yes` |
| `disputed` | Merge's near-duplicate check (≥ 0.92 similarity) | `near-duplicate of R23` |
| | The pair checker (Q16): the record restates an earlier one | `restates R19 (pair checker: Both concern raising the minimum-flow setpoint …)` |
| | The expert rejected an inferred record | `rejected by expert in I9: …` |
| `revised` | A later record `revises` it. The reviser is in `referenced_by`. | `revised by R40` |
| `needs_confirmation` | An agent-inferred record (a proposed turning point) the expert has not confirmed | `initial` |

A disputed restatement can still add a detail the earlier record lacks, such as a time or a reason. Its note usually says so ("the new record adds …"). See Q20 in PLAN.md.

`core.render.render_record(n, view, confirmed=view.confirmed_by_expert)` prints a `RecordView` the way the capture agents see records: source, confidence and status are always shown.

```
1. [R30 · observation · expert_testimony · confidence: unstated · disputed] Raising the minimum-flow setpoint … {led_to R19}
```

## Filters

`get_timeline` takes the three spec filters as lists. `get_turning_points` and `search_records` take `filters`, either a `RecordFilter` or a dict with the same keys:

| Key | Matches a record whose … |
| --- | --- |
| `case_ids` | case is one of these |
| `item_types` | type is one of these (not allowed in `get_turning_points`) |
| `sources` | source is one of these |
| `statuses` | current status is one of these |
| `confidences` | confidence is one of these |
| `context_tags` | tags include **any** of these |

Rules:
- `None` (or a missing key) does not filter.
- Values are checked against the vocabulary. A misspelt type, status or key raises `pydantic.ValidationError` instead of quietly matching nothing.
- An empty list raises.
- A bare string where a list is expected raises `TypeError`.

## Cases: `CaseInfo` and `CaseSummaryView`

`list_cases()` gives the spec's "basic completeness info" for each case:

| Field | Meaning |
| --- | --- |
| `record_count`, `input_count` | Counts. Inputs include answers and the agents' proposal inputs. |
| `open_gaps` | Gaps a rule found that no question has asked yet. |
| `asked_gaps` | Asked, waiting for an answer. |
| `answered_gaps` | Answered. |
| `has_turning_points` | At least one **active** turning point: told by the expert, or inferred and then confirmed. A turning point still `needs_confirmation` does not count. |
| `turning_point_count` | All turning points, any status. |
| `needs_confirmation_count`, `disputed_count` | Records with those statuses. |
| `summary_version` | Latest summary version; `0` if there is none yet. |
| `last_input_time` | Time of the case's latest input. |

`get_case_summary(case_id)` returns the latest version:
- `version`, `text` (under about 250 words)
- `cited_record_ids`: the records the summarizer cited
- `created_time`

## Linked cases: `CaseLink`

`get_linked_cases(case_id, relation=None)` returns the case linker's `similar_to` and `differs_from` links in both directions:

| Field | Meaning |
| --- | --- |
| `relation` | `similar_to` or `differs_from`. |
| `direction` | `outgoing` if the link is stored on this case's turning point; `incoming` if it is stored on the other case's. |
| `record_id` | This case's turning point. |
| `other_case_id`, `other_record_id` | The other case and its turning point. |
| `reason` | The linker's stated reason. For `differs_from`: what looked the same, and how the reasoning differed. |

Any other `relation` value raises `ValueError`.

## Search

`search_records(query, filters=None, k=10)` embeds the query and ranks records by cosine similarity. It returns `SearchHit(record, score)`, best first. It needs:
- **An embedder.** `CaptureReader(path, embedder=...)`. Without one, the call raises `SearchUnavailableError`. Give it the tutor's own call log, so the query's embedding call is logged in `tutor.db`; nothing is ever written to `capture.db`.
- **The same embedding model as the records.** Similarities across models mean nothing, so a mismatch raises `SearchUnavailableError` and names both models.

Filters are applied before ranking, so `k` hits all match them.

## Errors

| Error | When |
| --- | --- |
| `UnknownCaseError` (a `LookupError`) | No record or input has that `case_id`. Raised by every method that takes a case, including `filters.case_ids`. |
| `UnknownRecordError` | `get_records` was given IDs that do not exist. `.record_ids` lists them. |
| `SearchUnavailableError` | No embedder, or a different embedding model. |
| `FileNotFoundError` / `ValueError` | `CaptureReader` was given a missing file, or a SQLite file that is not a capture database. The reader never creates a file. |

## Not needed: the `raw_value` migration

The spec's C7 asks for a migration if `raw_value` is being added to an existing store. The store has had `raw_value` (NOT NULL, never blank) since C1, so there is nothing to migrate and no empty migration was written.
