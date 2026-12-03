"""复核证据联接口：回放、领取、分包送达、改稿定位、词表换版、新预测与退回。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.evidence.repository import EvidenceError, evidence_store

router = APIRouter(prefix="/api/evidence-chain", tags=["复核证据联"])


class ClaimPayload(BaseModel):
    analyst: str | None = None
    terminal: str | None = None


class PacketPayload(BaseModel):
    part: str = Field(..., description="证据件：fragments（片段包）或 score（分数回包）")
    claim_code: str | None = None


class RevisePayload(BaseModel):
    text: str | None = None
    mode: str | None = None
    paragraph: str | None = None
    anchor_id: str | None = None
    reason: str | None = None


class SwitchPayload(BaseModel):
    to_version: str
    batch_size: int = 3
    interrupt: bool = False
    reason: str | None = None


class ReturnBatchPayload(BaseModel):
    version: str
    batch_size: int = 3


class PredictPayload(BaseModel):
    case_key: str | None = None
    text: str | None = None
    category: str | None = None
    vocab_version: str | None = None
    analyst: str | None = None


class ReturnPayload(BaseModel):
    reason: str = ""
    kind: str = "错配退回"


def _run(fn):
    try:
        return fn()
    except EvidenceError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/bootstrap")
def bootstrap() -> dict[str, Any]:
    return evidence_store.bootstrap()


@router.post("/scenario/reset")
def reset_scenario() -> dict[str, Any]:
    return _run(evidence_store.reset)


@router.get("/links")
def list_links() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_links()}


@router.get("/links/{link_code}")
def get_link(link_code: str) -> dict[str, Any]:
    return _run(lambda: evidence_store.get_link(link_code))


@router.get("/links/{link_code}/replay")
def replay_link(link_code: str, claim_code: str | None = None) -> dict[str, Any]:
    return _run(lambda: evidence_store.replay(link_code, claim_code))


@router.get("/links/{link_code}/completeness")
def completeness(link_code: str, claim_code: str | None = None) -> dict[str, Any]:
    return _run(lambda: evidence_store.completeness(link_code, claim_code))


@router.post("/links/{link_code}/claim")
def claim_link(link_code: str, payload: ClaimPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.claim_link(link_code, payload.analyst, payload.terminal))


@router.post("/links/{link_code}/packets/receive")
def receive_packet(link_code: str, payload: PacketPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.receive_packet(link_code, payload.part, payload.claim_code))


@router.get("/cases")
def list_cases() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_cases()}


@router.get("/cases/{case_key}")
def get_case(case_key: str) -> dict[str, Any]:
    return _run(lambda: {"ok": True, "case": evidence_store.get_case(case_key)})


@router.post("/cases/{case_key}/revise")
def revise_case(case_key: str, payload: RevisePayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.revise_case(case_key, payload.model_dump()))


@router.get("/vocabularies")
def list_vocabularies() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_vocabularies()}


@router.post("/vocabularies/switch")
def switch_vocab(payload: SwitchPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.switch_vocab(
        payload.to_version, payload.batch_size, payload.interrupt, payload.reason))


@router.post("/vocabularies/switch/resume")
def resume_switch() -> dict[str, Any]:
    return _run(evidence_store.resume_switch)


@router.post("/vocabularies/return-batch")
def return_batch(payload: ReturnBatchPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.return_batch(payload.version, payload.batch_size))


@router.get("/models")
def list_models() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_models()}


@router.post("/predictions")
def create_prediction(payload: PredictPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.create_prediction(payload.model_dump()))


@router.get("/predictions/{pred_code}/replay")
def replay_prediction(pred_code: str) -> dict[str, Any]:
    def _find():
        links = evidence_store.list_links()
        match = next((item for item in links if item["pred_code"] == pred_code), None)
        if match is None:
            raise EvidenceError(f"预测 {pred_code} 没有关联证据联", 404)
        return evidence_store.replay(match["link_code"])

    return _run(_find)


@router.get("/reviews")
def list_reviews() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_reviews()}


@router.get("/reviews/by-link/{link_code}/detail")
def review_by_link(link_code: str) -> dict[str, Any]:
    return _run(lambda: evidence_store.review_detail(link_code=link_code))


@router.get("/reviews/{review_code}/detail")
def review_detail_with_code(review_code: str) -> dict[str, Any]:
    return _run(lambda: evidence_store.review_detail(review_code=review_code))


@router.get("/reviews/{review_code}")
def review_detail(review_code: str) -> dict[str, Any]:
    return _run(lambda: evidence_store.review_detail(review_code=review_code))


@router.post("/reviews/{review_code}/return")
def return_review(review_code: str, payload: ReturnPayload) -> dict[str, Any]:
    return _run(lambda: evidence_store.return_evidence(review_code, payload.reason, payload.kind))


@router.get("/returns")
def list_returns() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_returns()}


@router.get("/events")
def list_events() -> dict[str, Any]:
    return {"ok": True, "items": evidence_store.list_events()}
