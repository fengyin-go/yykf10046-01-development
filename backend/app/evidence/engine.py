"""复核证据联的文本锚点与确定性计分引擎。

设计目标：
- 案例改稿（在原句前增补段落）后，旧预测引用的原句仍能通过内容锚点定位；
- 分数完全由「当时命中的字句 + 当时启用的词表词条权重」回放计算，
  已出具的分数在证据联中冻结，词表换版或重算都不会改写旧结果。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

# 计分基数：score = clamp(BASE + Σ(词条权重 × 命中句数), 0, 100)
SCORE_BASE = 18

_SENTENCE_TERMINATORS = "。！？；!?;"
_SENTENCE_RE = re.compile(rf"[^^{_SENTENCE_TERMINATORS}]+[{_SENTENCE_TERMINATORS}]?")
_WS_RE = re.compile(r"\s+")


def normalized(text: str | None) -> str:
    """去掉全部空白后的归一化文本，用于内容锚点哈希。"""
    return _WS_RE.sub("", text or "")


def anchor_id(prefix: str, text: str) -> str:
    digest = hashlib.sha1(normalized(text).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


@dataclass
class Sentence:
    index: int
    text: str
    anchor: str
    start: int
    end: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "text": self.text,
            "sentence_anchor": self.anchor,
            "start": self.start,
            "end": self.end,
        }


@dataclass
class Paragraph:
    index: int
    text: str
    anchor: str
    start: int
    end: int
    sentences: list[Sentence] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "text": self.text,
            "para_anchor": self.anchor,
            "start": self.start,
            "end": self.end,
            "sentences": [s.to_dict() for s in self.sentences],
        }


@dataclass
class SegmentedText:
    text: str
    paragraphs: list[Paragraph]

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "paragraphs": [p.to_dict() for p in self.paragraphs]}


def segment_text(text: str) -> SegmentedText:
    """按行切段落、按中文句末标点切句子，并记录在全文中的字符偏移。"""
    text = text or ""
    paragraphs: list[Paragraph] = []
    offset = 0
    para_index = 0
    for line in text.split("\n"):
        line_start = offset
        line_end = offset + len(line)
        if line.strip():
            sentences: list[Sentence] = []
            sent_index = 0
            for match in _SENTENCE_RE.finditer(line):
                sent_text = match.group(0)
                if not sent_text.strip():
                    continue
                sentences.append(
                    Sentence(
                        index=sent_index,
                        text=sent_text,
                        anchor=anchor_id("sen", sent_text),
                        start=line_start + match.start(),
                        end=line_start + match.end(),
                    )
                )
                sent_index += 1
            paragraphs.append(
                Paragraph(
                    index=para_index,
                    text=line,
                    anchor=anchor_id("para", line),
                    start=line_start,
                    end=line_end,
                    sentences=sentences,
                )
            )
            para_index += 1
        offset = line_end + 1  # 换行符
    return SegmentedText(text=text, paragraphs=paragraphs)


def locate(
    segmented: SegmentedText,
    *,
    sentence_anchor: str | None = None,
    paragraph_anchor: str | None = None,
    quoted_text: str | None = None,
) -> dict[str, Any] | None:
    """在（可能已改稿的）当前文本中定位旧引用。

    优先用稳定内容锚点；锚点失配时退化为归一化原文匹配；都失败则返回 None，
    由调用方保留冻结快照并标记「当前文本中未定位」。
    """
    target_norm = normalized(quoted_text) if quoted_text else None
    for para in segmented.paragraphs:
        # 句级引用优先用句子锚点精确定位（命中发生在句子上）
        for sent in para.sentences:
            if sentence_anchor and sent.anchor == sentence_anchor:
                return {
                    "located": True,
                    "match_by": "sentence_anchor",
                    "paragraph_index": para.index,
                    "sentence_index": sent.index,
                    "sentence_anchor": sent.anchor,
                    "para_anchor": para.anchor,
                    "char_start": sent.start,
                    "char_end": sent.end,
                    "current_text": sent.text,
                }
            if target_norm and normalized(sent.text) == target_norm:
                return {
                    "located": True,
                    "match_by": "text_fallback",
                    "paragraph_index": para.index,
                    "sentence_index": sent.index,
                    "sentence_anchor": sent.anchor,
                    "para_anchor": para.anchor,
                    "char_start": sent.start,
                    "char_end": sent.end,
                    "current_text": sent.text,
                }
        # 句锚失配时再退到段落锚点（旧结果引用的是整段）
        if paragraph_anchor and para.anchor == paragraph_anchor:
            return {
                "located": True,
                "match_by": "paragraph_anchor",
                "paragraph_index": para.index,
                "para_anchor": para.anchor,
                "char_start": para.start,
                "char_end": para.end,
                "current_text": para.text,
            }
    if target_norm:
        for para in segmented.paragraphs:
            if normalized(para.text) == target_norm or target_norm in normalized(para.text):
                return {
                    "located": True,
                    "match_by": "paragraph_text_fallback",
                    "paragraph_index": para.index,
                    "para_anchor": para.anchor,
                    "char_start": para.start,
                    "char_end": para.end,
                    "current_text": para.text,
                }
    return None


def score_text(text: str, vocab: dict[str, Any]) -> dict[str, Any]:
    """用指定词表对文本做确定性加权打分，返回分数、命中明细与计分过程。"""
    entries = [
        e for e in vocab.get("entries", [])
        if e.get("enabled", True) and str(e.get("term", "")).strip()
    ]
    segmented = segment_text(text)
    hits: list[dict[str, Any]] = []
    category_totals: dict[str, int] = {}
    contribution = 0

    for para in segmented.paragraphs:
        for sent in para.sentences:
            for entry in entries:
                term = str(entry["term"])
                if term in sent.text:
                    weight = int(entry.get("weight", 0))
                    # 每个词条在每个命中句中计一次权重；同一词在句中多次出现只记一次命中句。
                    contribution += weight
                    category = str(entry.get("category", vocab.get("category", "未分类")))
                    category_totals[category] = category_totals.get(category, 0) + weight
                    hits.append(
                        {
                            "entry_id": entry.get("entry_id"),
                            "term": term,
                            "category": category,
                            "weight": weight,
                            "matched_text": term,
                            "count_in_sentence": sent.text.count(term),
                            "sentence_anchor": sent.anchor,
                            "paragraph_anchor": para.anchor,
                            "sentence_text": sent.text,
                        }
                    )

    if category_totals:
        category = max(category_totals.items(), key=lambda kv: (kv[1], kv[0]))[0]
    else:
        category = str(vocab.get("category", "未分类"))
    raw = SCORE_BASE + contribution
    score = max(0, min(100, round(raw)))
    return {
        "category": category,
        "score": score,
        "base": SCORE_BASE,
        "contribution": contribution,
        "raw": raw,
        "formula": f"score = clamp({SCORE_BASE} + Σ(词条权重 × 命中句数), 0, 100)",
        "category_totals": category_totals,
        "hits": hits,
        "segmented": segmented.to_dict(),
    }


def terms_for_highlight(hits: list[dict[str, Any]]) -> list[str]:
    """返回需要在回放句中高亮的词条（长词优先，避免短词截断长词）。"""
    terms = {str(h.get("term", "")) for h in hits if h.get("term")}
    return sorted(terms, key=len, reverse=True)
