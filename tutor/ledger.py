"""Open-items ledger (code): tracks what the novice has left unresolved.

| Kind | Opens when | Closes when |
| --- | --- | --- |
| check_request | the novice asks for a check | the handler's reply is released: a result or "not recorded". A menu or "not available" (Q12) leaves it open until a result for one of its candidate checks is released |
| prediction | the novice predicts what data will show | a check result is linked to it; or its hypothesis is dropped |
| untested_hypothesis | a hypothesis is stated (new or revised) | a check request or cited evidence tests it; or it is revised or dropped |
| deflected_question | the policy answers a question with a probe (P16) | the stage's reveal (it answers what the stage held back) |
| contradiction | learner merge flags one | the novice revises the hypothesis it involves |

The spec's "answered or dropped" (deflected question) and "explains it" (contradiction) have no
signal in the classifier output, so the closing rules above are the code reading of them.
Learner merge calls these methods; the ledger decides what opens and closes.
"""

from __future__ import annotations

from tutor.schema import LedgerItem, LedgerKind, NoviceRecord
from tutor.store import TutorStore


class Ledger:
    def __init__(self, store: TutorStore, session_id: str):
        self.store = store
        self.session_id = session_id

    # -- reading -------------------------------------------------------------------

    def items(self) -> list[LedgerItem]:
        return self.store.ledger_items(self.session_id)

    def open_items(self) -> list[LedgerItem]:
        return [i for i in self.items() if not i.closed]

    def _open(self, kind: LedgerKind, record_id: str, related: list[str], description: str, stage_id: str,
              turn: int, reason: str) -> str:
        return self.store.add_ledger_item(self.session_id, kind, record_id, related, description, stage_id,
                                          turn, reason)

    def _close(self, items: list[LedgerItem], turn: int, reason: str) -> list[str]:
        for item in items:
            self.store.add_ledger_event(item.item_id, "closed", turn, reason)
        return [i.item_id for i in items]

    def _where(self, kind: LedgerKind | None = None, record_id: str | None = None,
               related: str | None = None, stage_id: str | None = None) -> list[LedgerItem]:
        return [i for i in self.open_items()
                if (kind is None or i.kind == kind)
                and (record_id is None or i.record_id == record_id)
                and (related is None or related in i.related_ids)
                and (stage_id is None or i.stage_id == stage_id)]

    # -- events from learner merge ----------------------------------------------------

    def hypothesis_stated(self, rec: NoviceRecord, turn: int, revised_target: str | None = None) -> None:
        if revised_target is not None:
            self._close(self._where(LedgerKind.untested_hypothesis, record_id=revised_target), turn,
                        f"revised by {rec.record_id}")
            self._close(self._where(LedgerKind.contradiction, related=revised_target), turn,
                        f"{revised_target} revised by {rec.record_id}")
        self._open(LedgerKind.untested_hypothesis, rec.record_id, [], rec.content, rec.stage_id, turn,
                   "hypothesis stated")

    def hypothesis_dropped(self, target_id: str, turn: int) -> None:
        reason = f"{target_id} dropped"
        self._close(self._where(LedgerKind.untested_hypothesis, record_id=target_id), turn, reason)
        self._close(self._where(LedgerKind.prediction, related=target_id), turn, reason)

    def hypothesis_tested(self, target_id: str, by_record_id: str, turn: int) -> None:
        self._close(self._where(LedgerKind.untested_hypothesis, record_id=target_id), turn,
                    f"tested by {by_record_id}")

    def check_requested(self, rec: NoviceRecord, candidate_check_ids: list[str], turn: int) -> None:
        self._open(LedgerKind.check_request, rec.record_id, candidate_check_ids, rec.content, rec.stage_id, turn,
                   "check requested")

    def prediction_made(self, rec: NoviceRecord, target_id: str | None, turn: int) -> None:
        self._open(LedgerKind.prediction, rec.record_id, [target_id] if target_id else [], rec.content,
                   rec.stage_id, turn, "prediction made")

    def contradiction(self, rec: NoviceRecord, target_id: str, target_status: str, turn: int) -> None:
        self._open(LedgerKind.contradiction, rec.record_id, [target_id],
                   f"{rec.record_id} ({rec.record_type}) relies on {target_id}, which the novice {target_status}",
                   rec.stage_id, turn, "flagged by learner merge")

    def reply_released(self, request_id: str, kind: str, turn: int) -> None:
        """A handler reply reached the novice: a result or 'not recorded' closes the request."""
        if kind in ("result", "not_recorded"):
            self._close(self._where(LedgerKind.check_request, record_id=request_id), turn,
                        "result returned" if kind == "result" else "not recorded in this case")

    def result_released(self, check_id: str, turn: int) -> None:
        """A check's result reached the novice: close any open request that had it as a candidate
        (a menu the novice chose from, or a check that was not yet available)."""
        self._close(self._where(LedgerKind.check_request, related=check_id), turn, f"result for {check_id} returned")

    def predictions_answered(self, prediction_ids: list[str], result_id: str, turn: int) -> None:
        for pid in prediction_ids:
            self._close(self._where(LedgerKind.prediction, record_id=pid), turn, f"checked by {result_id}")

    def question_deflected(self, question_id: str, description: str, stage_id: str, turn: int) -> None:
        self._open(LedgerKind.deflected_question, question_id, [], description, stage_id, turn,
                   "answered with a probe (P16)")

    def stage_revealed(self, stage_id: str, turn: int) -> None:
        self._close(self._where(LedgerKind.deflected_question, stage_id=stage_id), turn, "answered by the reveal")
