"""复核证据联子系统：冻结回放、片段/分数分包送达、词表换版与退回补齐。"""
from app.evidence.repository import EvidenceError, evidence_store

__all__ = ["EvidenceError", "evidence_store"]
