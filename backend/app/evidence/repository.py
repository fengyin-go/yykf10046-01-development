"""复核证据联持久化与领域流转。

证据联（link）是一张不可变的回放凭据：预测出具时把「原分 + 命中字句 +
词表快照 + 模型版本 + 案例段落锚点」冻结进 bundled snapshot。之后的改稿、
换版、退回、重算都只产生新记录或新对照，绝不改写旧联的原分 81。
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from app.evidence import engine
from app.evidence import scenario as S


class EvidenceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _db_path() -> Path:
    raw = os.environ.get("WORKBENCH_EVIDENCE_DB")
    if raw:
        return Path(raw)
    # backend/runtime/evidence.sqlite3（相对于本文件定位，不依赖启动目录）
    return Path(__file__).resolve().parents[2] / "runtime" / "evidence.sqlite3"


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
  case_key TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  original_text TEXT NOT NULL,
  current_text TEXT NOT NULL,
  revision_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vocab_versions (
  version TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '售后',
  status TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 0,
  correction_note TEXT,
  switch_state TEXT,
  batch_size INTEGER NOT NULL DEFAULT 3,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vocab_entries (
  entry_id TEXT PRIMARY KEY,
  version TEXT NOT NULL,
  term TEXT NOT NULL,
  category TEXT NOT NULL,
  weight INTEGER NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  return_status TEXT NOT NULL DEFAULT '在词表',
  batch_no INTEGER
);
CREATE TABLE IF NOT EXISTS models (
  model_id TEXT PRIMARY KEY,
  version_label TEXT NOT NULL,
  name TEXT NOT NULL,
  trained_at TEXT,
  note TEXT
);
CREATE TABLE IF NOT EXISTS predictions (
  pred_code TEXT PRIMARY KEY,
  case_key TEXT NOT NULL,
  category TEXT NOT NULL,
  score INTEGER NOT NULL,
  model_id TEXT NOT NULL,
  vocab_version TEXT NOT NULL,
  text_snapshot TEXT NOT NULL,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
  link_code TEXT PRIMARY KEY,
  pred_code TEXT NOT NULL,
  case_key TEXT NOT NULL,
  category TEXT NOT NULL,
  original_score INTEGER NOT NULL,
  model_id TEXT NOT NULL,
  vocab_version TEXT NOT NULL,
  status TEXT NOT NULL,
  frozen_bundle TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
  claim_code TEXT PRIMARY KEY,
  link_code TEXT NOT NULL,
  analyst TEXT NOT NULL,
  terminal TEXT,
  status TEXT NOT NULL,
  received_parts TEXT NOT NULL,
  claimed_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
  review_code TEXT PRIMARY KEY,
  link_code TEXT NOT NULL,
  pred_code TEXT NOT NULL,
  reviewer TEXT NOT NULL,
  status TEXT NOT NULL,
  opinion TEXT,
  final_category TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS returns (
  return_code TEXT PRIMARY KEY,
  review_code TEXT,
  link_code TEXT NOT NULL,
  kind TEXT NOT NULL,
  reason TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT,
  detail TEXT
);
"""

PROOF_PACKETS = [
    {"key": "fragments", "label": "案例片段与命中原句"},
    {"key": "score", "label": "分数回包（已出具原分）"},
]

LINK_MATERIALS = [
    {"key": "case_fragment", "label": "案例原句片段"},
    {"key": "hit_words", "label": "命中字句与词条权重"},
    {"key": "vocab_snapshot", "label": "当时启用词表快照"},
    {"key": "model_version", "label": "模型版本"},
    {"key": "issued_score", "label": "已出具分数（原分）"},
]


class EvidenceChainStore:
    def __init__(self) -> None:
        self.path = _db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._seed_if_needed()

    # ---------- 基础连接 ----------
    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _init_db(self, drop: bool = False) -> None:
        with closing(self._connect()) as db:
            if drop:
                for table in (
                    "events", "returns", "reviews", "claims", "links",
                    "predictions", "vocab_entries", "vocab_versions",
                    "models", "cases", "meta",
                ):
                    db.execute(f"DROP TABLE IF EXISTS {table}")
            db.executescript(SCHEMA)
            db.commit()

    def _meta_get(self, db: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
        row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def _meta_set(self, db: sqlite3.Connection, key: str, value: str) -> None:
        db.execute(
            "INSERT INTO meta(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def _event(self, db: sqlite3.Connection, kind: str, ref: str | None, detail: str) -> None:
        db.execute(
            "INSERT INTO events(ts, kind, ref, detail) VALUES(?,?,?,?)",
            (now_iso(), kind, ref, detail),
        )

    def _seed_if_needed(self) -> None:
        with closing(self._connect()) as db, db:
            if self._meta_get(db, "seed_version") == "s11-evidence-v1":
                return
            self._seed_scenario(db)
            self._meta_set(db, "seed_version", "s11-evidence-v1")

    def reset(self) -> dict[str, Any]:
        """清空证据联库并重新播种标准场景（供演练与验收重复执行）。"""
        self._init_db(drop=True)
        with closing(self._connect()) as db, db:
            self._seed_scenario(db)
            self._meta_set(db, "seed_version", "s11-evidence-v1")
        return self.bootstrap()

    # ---------- 场景播种 ----------
    def _seed_scenario(self, db: sqlite3.Connection) -> None:
        ts = "2026-12-01T09:20:00+08:00"
        db.execute(
            "INSERT OR IGNORE INTO models(model_id, version_label, name, trained_at, note) "
            "VALUES(?,?,?,?,?)",
            (S.MODEL_ID, S.MODEL_LABEL, "售后文本分类模型", "2026-11-20",
             "词表命中加权分类；证据联绑定预测出具时的模型版本。"),
        )
        db.execute(
            "INSERT OR IGNORE INTO cases(case_key, title, original_text, current_text, "
            "revision_count, created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            (S.CASE_KEY, S.CASE_TITLE, S.CANONICAL_SENTENCE, S.CANONICAL_SENTENCE,
             0, ts, ts),
        )
        db.execute(
            "INSERT OR IGNORE INTO vocab_versions(version, name, category, status, active, "
            "correction_note, switch_state, batch_size, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (S.ORIGINAL_VOCAB, S.ORIGINAL_VOCAB_NAME, "售后", "启用中", 1,
             "旧版词表：「不处理」被误收为独立词条，与「拖延」重复计分。", None, 3, ts),
        )
        db.execute(
            "INSERT OR IGNORE INTO vocab_versions(version, name, category, status, active, "
            "correction_note, switch_state, batch_size, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (S.CORRECTED_VOCAB, S.CORRECTED_VOCAB_NAME, "售后", "待启用", 0,
             "更正版：分批退回误收词条「不处理」(权重8)，新增规范词条「履行售后承诺」。",
             None, 3, ts),
        )
        for entry in S.V1_ENTRIES:
            db.execute(
                "INSERT OR IGNORE INTO vocab_entries(entry_id, version, term, category, weight, "
                "enabled, return_status, batch_no) VALUES(?,?,?,?,?,1,'在词表',NULL)",
                (entry["entry_id"], S.ORIGINAL_VOCAB, entry["term"], entry["category"], entry["weight"]),
            )
        for entry in S.V2_ENTRIES:
            db.execute(
                "INSERT OR IGNORE INTO vocab_entries(entry_id, version, term, category, weight, "
                "enabled, return_status, batch_no) VALUES(?,?,?,?,?,1,'在词表',NULL)",
                (entry["entry_id"], S.CORRECTED_VOCAB, entry["term"], entry["category"], entry["weight"]),
            )

        v1_vocab = self._vocab_from_rows(
            db.execute("SELECT * FROM vocab_versions WHERE version=?", (S.ORIGINAL_VOCAB,)).fetchone(),
            db.execute("SELECT * FROM vocab_entries WHERE version=? ORDER BY entry_id",
                       (S.ORIGINAL_VOCAB,)).fetchall(),
        )
        bundle = self._build_bundle(S.CANONICAL_SENTENCE, v1_vocab)
        db.execute(
            "INSERT OR IGNORE INTO predictions(pred_code, case_key, category, score, model_id, "
            "vocab_version, text_snapshot, source, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (S.PRED_CODE_81, S.CASE_KEY, "售后", S.ORIGINAL_SCORE, S.MODEL_ID,
             S.ORIGINAL_VOCAB, S.CANONICAL_SENTENCE, "历史出具", "2026-12-01T09:24:00+08:00"),
        )
        db.execute(
            "INSERT OR IGNORE INTO links(link_code, pred_code, case_key, category, original_score, "
            "model_id, vocab_version, status, frozen_bundle, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (S.LINK_CODE_81, S.PRED_CODE_81, S.CASE_KEY, "售后", S.ORIGINAL_SCORE,
             S.MODEL_ID, S.ORIGINAL_VOCAB, "复核中",
             json.dumps(bundle, ensure_ascii=False), "2026-12-01T09:24:00+08:00",
             "2026-12-01T09:24:00+08:00"),
        )
        db.execute(
            "INSERT OR IGNORE INTO claims(claim_code, link_code, analyst, terminal, status, "
            "received_parts, claimed_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (S.CLAIM_CODE_81, S.LINK_CODE_81, S.ANALYST, S.TERMINAL, "离线复核中",
             json.dumps(["fragments"], ensure_ascii=False),
             "2026-12-01T10:05:00+08:00", "2026-12-01T10:07:00+08:00"),
        )
        db.execute(
            "INSERT OR IGNORE INTO reviews(review_code, link_code, pred_code, reviewer, status, "
            "opinion, final_category, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (S.REVIEW_CODE_81, S.LINK_CODE_81, S.PRED_CODE_81, S.ANALYST, "待确认",
             "核对原分 81 对应的售后原句、命中词条与当时启用的词表版本；分数须与字句同时回放。",
             "售后", "2026-12-01T10:06:00+08:00"),
        )
        for ts_event, kind, ref, detail in S.SEED_EVENTS:
            db.execute(
                "INSERT INTO events(ts, kind, ref, detail) VALUES(?,?,?,?)",
                (ts_event, kind, ref, detail),
            )

    # ---------- 行 → 字典 ----------
    @staticmethod
    def _vocab_from_rows(vrow: sqlite3.Row | None, erows: list[sqlite3.Row]) -> dict[str, Any]:
        if vrow is None:
            raise EvidenceError("词表版本不存在", 404)
        return {
            "version": vrow["version"],
            "name": vrow["name"],
            "category": vrow["category"],
            "status": vrow["status"],
            "active": bool(vrow["active"]),
            "correction_note": vrow["correction_note"],
            "switch_state": vrow["switch_state"],
            "batch_size": vrow["batch_size"],
            "created_at": vrow["created_at"],
            "entries": [
                {
                    "entry_id": e["entry_id"],
                    "term": e["term"],
                    "category": e["category"],
                    "weight": e["weight"],
                    "enabled": bool(e["enabled"]),
                    "return_status": e["return_status"],
                    "batch_no": e["batch_no"],
                }
                for e in erows
            ],
        }

    def _vocab(self, db: sqlite3.Connection, version: str) -> dict[str, Any]:
        vrow = db.execute("SELECT * FROM vocab_versions WHERE version=?", (version,)).fetchone()
        erows = db.execute(
            "SELECT * FROM vocab_entries WHERE version=? ORDER BY entry_id", (version,)
        ).fetchall()
        return self._vocab_from_rows(vrow, erows)

    def _model(self, db: sqlite3.Connection, model_id: str) -> dict[str, Any]:
        row = db.execute("SELECT * FROM models WHERE model_id=?", (model_id,)).fetchone()
        if row is None:
            raise EvidenceError(f"模型版本不存在：{model_id}", 404)
        return dict(row)

    def _case(self, db: sqlite3.Connection, case_key: str, *, segments: bool = True) -> dict[str, Any]:
        row = db.execute("SELECT * FROM cases WHERE case_key=?", (case_key,)).fetchone()
        if row is None:
            raise EvidenceError(f"案例不存在：{case_key}", 404)
        data = dict(row)
        if segments:
            data["segmented"] = engine.segment_text(row["current_text"]).to_dict()
        return data

    def _link_row(self, db: sqlite3.Connection, link_code: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM links WHERE link_code=?", (link_code,)).fetchone()
        if row is None:
            raise EvidenceError(f"复核证据联不存在：{link_code}", 404)
        return row

    def _claim_for_link(self, db: sqlite3.Connection, link_code: str,
                        claim_code: str | None = None) -> dict[str, Any] | None:
        if claim_code:
            row = db.execute("SELECT * FROM claims WHERE claim_code=?", (claim_code,)).fetchone()
        else:
            row = db.execute(
                "SELECT * FROM claims WHERE link_code=? ORDER BY claimed_at DESC, rowid DESC LIMIT 1",
                (link_code,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["received_parts"] = json.loads(row["received_parts"] or "[]")
        return data

    def _review_for_link(self, db: sqlite3.Connection, link_code: str) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT * FROM reviews WHERE link_code=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (link_code,),
        ).fetchone()
        return dict(row) if row else None

    def _returns_for_link(self, db: sqlite3.Connection, link_code: str) -> list[dict[str, Any]]:
        rows = db.execute(
            "SELECT * FROM returns WHERE link_code=? ORDER BY rowid DESC", (link_code,)
        ).fetchall()
        return [dict(r) for r in rows]

    def _events(self, db: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
        rows = db.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    # ---------- 冻结证据包 ----------
    @staticmethod
    def _build_bundle(text: str, vocab: dict[str, Any]) -> dict[str, Any]:
        score_result = engine.score_text(text, vocab)
        citations: list[dict[str, Any]] = []
        seg = score_result["segmented"]
        hits_by_sentence: dict[str, list[dict[str, Any]]] = {}
        for hit in score_result["hits"]:
            hits_by_sentence.setdefault(hit["sentence_anchor"], []).append(hit)
        for para in seg["paragraphs"]:
            for sent in para["sentences"]:
                hits = hits_by_sentence.get(sent["sentence_anchor"], [])
                if not hits:
                    continue
                citations.append({
                    "citation_id": f"CIT-{sent['sentence_anchor'][-6:]}",
                    "role": "命中售后原句",
                    "paragraph_anchor": para["para_anchor"],
                    "sentence_anchor": sent["sentence_anchor"],
                    "quoted_text": sent["text"],
                    "location_at_issue": {
                        "paragraph_index": para["index"],
                        "sentence_index": sent["index"],
                        "char_start": sent["start"],
                        "char_end": sent["end"],
                    },
                    "hits": hits,
                    "contribution_total": sum(int(h["weight"]) for h in hits),
                })
        return {
            "score_result": {
                k: v for k, v in score_result.items() if k != "segmented"
            },
            "vocab_snapshot": vocab,
            "citations": citations,
        }

    # ---------- 对外：总览 ----------
    def bootstrap(self) -> dict[str, Any]:
        with closing(self._connect()) as db:
            models = [dict(r) for r in db.execute("SELECT * FROM models ORDER BY model_id")]
            cases = [self._case(db, r["case_key"]) for r in
                     db.execute("SELECT case_key FROM cases ORDER BY rowid")]
            vocabs = [
                self._vocab(db, r["version"])
                for r in db.execute("SELECT version FROM vocab_versions ORDER BY created_at, version")
            ]
            links = self._list_links(db)
            claims = [dict(r) | {"received_parts": json.loads(r["received_parts"] or "[]")}
                      for r in db.execute("SELECT * FROM claims ORDER BY rowid")]
            reviews = [dict(r) for r in db.execute("SELECT * FROM reviews ORDER BY rowid")]
            returns = [dict(r) for r in db.execute("SELECT * FROM returns ORDER BY rowid")]
            events = self._events(db, 50)
        return {
            "ok": True,
            "server_time": now_iso(),
            "scenario": {
                "title": "售后预测复核证据联",
                "case_key": S.CASE_KEY,
                "canonical_sentence": S.CANONICAL_SENTENCE,
                "supplement_paragraph": S.SUPPLEMENT_PARAGRAPH,
                "original_score": S.ORIGINAL_SCORE,
                "corrected_score": S.CORRECTED_SCORE,
                "original_vocab": S.ORIGINAL_VOCAB,
                "corrected_vocab": S.CORRECTED_VOCAB,
                "model_label": S.MODEL_LABEL,
                "analyst": S.ANALYST,
            },
            "models": models,
            "cases": cases,
            "vocabularies": vocabs,
            "links": links,
            "claims": claims,
            "reviews": reviews,
            "returns": returns,
            "events": events,
        }

    def _list_links(self, db: sqlite3.Connection) -> list[dict[str, Any]]:
        result = []
        for row in db.execute("SELECT rowid AS _rowid, * FROM links ORDER BY rowid"):
            bundle = json.loads(row["frozen_bundle"])
            claim = self._claim_for_link(db, row["link_code"])
            review = self._review_for_link(db, row["link_code"])
            returns = self._returns_for_link(db, row["link_code"])
            model = db.execute("SELECT version_label FROM models WHERE model_id=?",
                               (row["model_id"],)).fetchone()
            vocab = db.execute("SELECT name, status FROM vocab_versions WHERE version=?",
                               (row["vocab_version"],)).fetchone()
            result.append({
                "id": row["_rowid"],
                "link_code": row["link_code"],
                "pred_code": row["pred_code"],
                "case_key": row["case_key"],
                "category": row["category"],
                "original_score": row["original_score"],
                "status": row["status"],
                "model_id": row["model_id"],
                "model_version": model["version_label"] if model else row["model_id"],
                "vocab_version": row["vocab_version"],
                "vocab_name": vocab["name"] if vocab else row["vocab_version"],
                "vocab_status_now": vocab["status"] if vocab else None,
                "citation_count": len(bundle.get("citations", [])),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "claim_code": claim["claim_code"] if claim else None,
                "analyst": claim["analyst"] if claim else None,
                "claim_status": claim["status"] if claim else None,
                "received_parts": claim["received_parts"] if claim else [],
                "review_code": review["review_code"] if review else None,
                "review_status": review["status"] if review else None,
                "return_count": len(returns),
            })
        return result

    def list_links(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return self._list_links(db)

    def get_link(self, link_code: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            row = self._link_row(db, link_code)
            bundle = json.loads(row["frozen_bundle"])
            return {
                "link": dict(row) | {"frozen_bundle": bundle},
                "claim": self._claim_for_link(db, link_code),
                "review": self._review_for_link(db, link_code),
                "returns": self._returns_for_link(db, link_code),
            }

    # ---------- 回放（核心） ----------
    def replay(self, link_code: str, claim_code: str | None = None) -> dict[str, Any]:
        with closing(self._connect()) as db:
            link_row = self._link_row(db, link_code)
            link = dict(link_row)
            bundle = json.loads(link["frozen_bundle"])
            link["frozen_bundle"] = bundle
            prediction = db.execute(
                "SELECT * FROM predictions WHERE pred_code=?", (link["pred_code"],)
            ).fetchone()
            model = self._model(db, link["model_id"])
            vocab_snapshot = bundle.get("vocab_snapshot") or self._vocab(db, link["vocab_version"])
            case = self._case(db, link["case_key"])
            segmented = engine.segment_text(case["current_text"])

            citations = []
            for cit in bundle.get("citations", []):
                location = engine.locate(
                    segmented,
                    sentence_anchor=cit.get("sentence_anchor"),
                    paragraph_anchor=cit.get("paragraph_anchor"),
                    quoted_text=cit.get("quoted_text"),
                )
                citations.append({
                    **cit,
                    "location": location,
                    "located_in_current": bool(location and location.get("located")),
                })

            # 对照重算：用更正词表回放同一句与当前改稿文本（仅对照，不覆盖原联）
            recomputation: dict[str, Any] = {}
            corrected = db.execute(
                "SELECT * FROM vocab_versions WHERE version=?", (S.CORRECTED_VOCAB,)
            ).fetchone()
            if corrected is not None:
                corrected_vocab = self._vocab(db, S.CORRECTED_VOCAB)
                quoted = citations[0]["quoted_text"] if citations else case["current_text"]
                recomputation = {
                    "vocab_version": S.CORRECTED_VOCAB,
                    "vocab_name": corrected_vocab["name"],
                    "score_on_quoted_text": engine.score_text(quoted, corrected_vocab)["score"],
                    "score_on_current_text": engine.score_text(case["current_text"], corrected_vocab)["score"],
                    "note": (
                        "更正词表退回误收词条「不处理」后，同一句原文重算为 73；"
                        "重算结果仅作对照，已出具的原分 "
                        f"{link['original_score']} 仍以本证据联冻结快照为准，不得被 73 替换。"
                    ),
                }
            active_row = db.execute(
                "SELECT version FROM vocab_versions WHERE active=1 ORDER BY rowid LIMIT 1"
            ).fetchone()
            if active_row is not None:
                active_vocab = self._vocab(db, active_row["version"])
                recomputation["active_vocab_version"] = active_row["version"]
                recomputation["score_on_current_with_active"] = engine.score_text(
                    case["current_text"], active_vocab
                )["score"]

            claim = self._claim_for_link(db, link_code, claim_code)
            delivery = self._delivery(claim, link["original_score"])
            review = self._review_for_link(db, link_code)
            returns = self._returns_for_link(db, link_code)
            events = self._events(db, 30)

        return {
            "ok": True,
            "link_code": link_code,
            "link": {
                "link_code": link["link_code"],
                "pred_code": link["pred_code"],
                "case_key": link["case_key"],
                "category": link["category"],
                "original_score": link["original_score"],
                "status": link["status"],
                "model_id": link["model_id"],
                "model_version": model["version_label"],
                "vocab_version": link["vocab_version"],
                "vocab_name": vocab_snapshot.get("name"),
                "issued_at": link["created_at"],
                "updated_at": link["updated_at"],
            },
            "prediction": dict(prediction) if prediction else None,
            "model": model,
            "vocab_snapshot": vocab_snapshot,
            "score_replay": bundle.get("score_result"),
            "case": {
                "case_key": case["case_key"],
                "title": case["title"],
                "original_text": case["original_text"],
                "current_text": case["current_text"],
                "revision_count": case["revision_count"],
                "updated_at": case["updated_at"],
                "segmented": case["segmented"],
            },
            "citations": citations,
            "recomputation": recomputation,
            "proof_materials": [
                {"key": m["key"], "label": m["label"], "available": True,
                 "detail": self._material_detail(m["key"], link)}
                for m in LINK_MATERIALS
            ],
            "delivery": delivery,
            "missing_proofs": delivery["missing_proofs"],
            "review": review,
            "returns": returns,
            "events": [e for e in events if e["ref"] in (link_code, claim["claim_code"] if claim else None,
                                                          review["review_code"] if review else None,
                                                          link["pred_code"])],
        }

    @staticmethod
    def _material_detail(key: str, link: dict[str, Any]) -> str:
        return {
            "case_fragment": "案例段落与命中原句已冻结",
            "hit_words": f"{len(link['frozen_bundle'].get('citations', []))} 组引用、命中词条随句回放",
            "vocab_snapshot": f"词表 {link['vocab_version']} 完整词条快照",
            "model_version": "预测出具时绑定的模型版本",
            "issued_score": f"已出具原分 {link['original_score']}（冻结，不可被重算覆盖）",
        }.get(key, "")

    @staticmethod
    def _delivery(claim: dict[str, Any] | None, original_score: int) -> dict[str, Any]:
        received = set(claim["received_parts"]) if claim else set()
        packets = [
            {
                "key": p["key"],
                "label": p["label"].replace("{score}", str(original_score)),
                "received": p["key"] in received,
            }
            for p in PROOF_PACKETS
        ]
        missing = [
            {"key": p["key"], "label": p["label"].replace("{score}", str(original_score))}
            for p in PROOF_PACKETS if p["key"] not in received
        ]
        return {
            "claim": claim,
            "packets": packets,
            "missing_proofs": missing,
            "complete": not missing,
            "message": (
                "证据包完整：片段与分数回包均已送达，可将原分与命中字句同时回放核对。"
                if not missing else
                f"复核端缓存状态不完整：缺少{'、'.join(m['label'] for m in missing)}；"
                "重连后可继续核对服务器冻结的原分与片段，或登记迟到回包补齐。"
            ),
        }

    def completeness(self, link_code: str, claim_code: str | None = None) -> dict[str, Any]:
        replay = self.replay(link_code, claim_code)
        return {
            "ok": True,
            "link_code": link_code,
            "link_materials_complete": True,
            "delivery": replay["delivery"],
            "missing_proofs": replay["missing_proofs"],
            "can_continue_review": True,
            "note": "已领取的证据联在换版中断或离线期间仍可回放；缺失证明项可退回补齐。",
        }

    # ---------- 领取 / 分包送达 ----------
    def claim_link(self, link_code: str, analyst: str | None = None,
                   terminal: str | None = None) -> dict[str, Any]:
        with closing(self._connect()) as db, db:
            self._link_row(db, link_code)
            existing = self._claim_for_link(db, link_code)
            if existing is None:
                seq = db.execute("SELECT COUNT(*) c FROM claims").fetchone()["c"] + 1
                claim_code = f"CLM-EVL-{seq:03d}"
                ts = now_iso()
                db.execute(
                    "INSERT INTO claims(claim_code, link_code, analyst, terminal, status, "
                    "received_parts, claimed_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (claim_code, link_code, analyst or S.ANALYST, terminal or "review-web",
                     "已领取", json.dumps([], ensure_ascii=False), ts, ts),
                )
                self._event(db, "evidence_claimed", claim_code,
                            f"分析员 {analyst or S.ANALYST} 领取证据联 {link_code}")
                claim = self._claim_for_link(db, link_code, claim_code)
            else:
                claim = existing
                if analyst or terminal:
                    db.execute("UPDATE claims SET analyst=COALESCE(?, analyst), terminal=COALESCE(?, terminal), "
                               "updated_at=? WHERE claim_code=?",
                               (analyst, terminal, now_iso(), claim["claim_code"]))
                    claim = self._claim_for_link(db, link_code, claim["claim_code"])
            return {"ok": True, "claim": claim, "delivery": self._delivery(claim,
                    self._link_row(db, link_code)["original_score"])}

    def receive_packet(self, link_code: str, part: str,
                       claim_code: str | None = None) -> dict[str, Any]:
        aliases = {
            "fragments": "fragments", "fragment": "fragments", "case_fragment": "fragments",
            "片段": "fragments", "片段包": "fragments", "案例片段": "fragments",
            "score": "score", "score_packet": "score", "分数": "score",
            "分数回包": "score", "score_pack": "score",
        }
        key = aliases.get(str(part).strip())
        if key is None:
            raise EvidenceError(f"未知证据件类型：{part}（支持 fragments / score）")
        with closing(self._connect()) as db, db:
            link_row = self._link_row(db, link_code)
            claim = self._claim_for_link(db, link_code, claim_code)
            if claim is None:
                raise EvidenceError("尚未领取该证据联，请先执行领取证据", 409)
            parts = list(claim["received_parts"])
            if key not in parts:
                parts.append(key)
            complete = all(p["key"] in parts for p in PROOF_PACKETS)
            status = "已补齐" if complete else "离线复核中"
            db.execute("UPDATE claims SET received_parts=?, status=?, updated_at=? WHERE claim_code=?",
                       (json.dumps(parts, ensure_ascii=False), status, now_iso(), claim["claim_code"]))
            self._event(db, "packet_received", claim["claim_code"],
                        f"证据件「{key}」送达复核端（{link_code}）；当前状态：{status}")
            claim = self._claim_for_link(db, link_code, claim["claim_code"])
            return {"ok": True, "claim": claim,
                    "delivery": self._delivery(claim, link_row["original_score"])}

    # ---------- 案例改稿 ----------
    def list_cases(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [self._case(db, r["case_key"]) for r in
                    db.execute("SELECT case_key FROM cases ORDER BY rowid")]

    def get_case(self, case_key: str) -> dict[str, Any]:
        with closing(self._connect()) as db:
            return self._case(db, case_key)

    def revise_case(self, case_key: str, payload: dict[str, Any]) -> dict[str, Any]:
        with closing(self._connect()) as db, db:
            row = db.execute("SELECT * FROM cases WHERE case_key=?", (case_key,)).fetchone()
            if row is None:
                raise EvidenceError(f"案例不存在：{case_key}", 404)
            current = row["current_text"]
            mode = (payload.get("mode") or "").strip()
            new_text = str(payload.get("text") or "").strip()
            paragraph = str(payload.get("paragraph") or "").strip()
            anchor_id = str(payload.get("anchor_id") or "").strip()
            reason = str(payload.get("reason") or "分析员改稿").strip()

            if new_text:
                updated = new_text
                change = "整稿替换"
            elif paragraph:
                if mode == "append":
                    updated = current.rstrip("\n") + "\n" + paragraph
                    change = "末尾增补段落"
                elif mode == "insert_before_anchor" and anchor_id:
                    updated = self._insert_before_anchor(current, anchor_id, paragraph)
                    change = f"在锚点 {anchor_id} 所在原句前增补段落"
                else:
                    updated = paragraph + "\n" + current.lstrip("\n")
                    change = "在原句前增补段落"
            else:
                raise EvidenceError("改稿需要提供 text 或 paragraph")

            if updated == current:
                return {"ok": True, "changed": False, "case": self._case(db, case_key),
                        "message": "改稿内容与当前文本一致，未产生新版本"}
            db.execute(
                "UPDATE cases SET current_text=?, revision_count=revision_count+1, updated_at=? "
                "WHERE case_key=?",
                (updated, now_iso(), case_key),
            )
            self._event(db, "case_revised", case_key, f"{change}；原因：{reason}")
            link_codes = [r["link_code"] for r in
                          db.execute("SELECT link_code FROM links WHERE case_key=?", (case_key,))]
        case = self.get_case(case_key)
        relocations = []
        for link_code in link_codes:
            replay = self.replay(link_code)
            relocations.append({
                "link_code": link_code,
                "original_score": replay["link"]["original_score"],
                "citations": [
                    {"sentence_anchor": c.get("sentence_anchor"),
                     "located_in_current": c.get("located_in_current"),
                     "match_by": (c.get("location") or {}).get("match_by"),
                     "location": c.get("location")}
                    for c in replay["citations"]
                ],
            })
        return {"ok": True, "changed": True, "message": f"案例已改稿（{change}），旧证据锚点已重新定位",
                "case": case, "relocations": relocations}

    @staticmethod
    def _insert_before_anchor(text: str, anchor_id: str, paragraph: str) -> str:
        segmented = engine.segment_text(text)
        target = engine.locate(segmented, sentence_anchor=anchor_id, paragraph_anchor=anchor_id)
        if target is None:
            raise EvidenceError(f"在当前文本中找不到锚点 {anchor_id}，无法插入到指定原句前", 409)
        insert_at = target["char_start"]
        line_start = text.rfind("\n", 0, insert_at) + 1
        return text[:line_start] + paragraph + "\n" + text[line_start:]

    # ---------- 词表换版 / 分批退回 ----------
    def list_vocabularies(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [self._vocab(db, r["version"]) for r in
                    db.execute("SELECT version FROM vocab_versions ORDER BY created_at, version")]

    def _batch_progress(self, db: sqlite3.Connection, version: str) -> dict[str, Any]:
        total = db.execute("SELECT COUNT(*) c FROM vocab_entries WHERE version=?", (version,)).fetchone()["c"]
        returned = db.execute(
            "SELECT COUNT(*) c FROM vocab_entries WHERE version=? AND return_status='已退回'",
            (version,)).fetchone()["c"]
        pending = total - returned
        batches = db.execute(
            "SELECT batch_no, COUNT(*) c FROM vocab_entries WHERE version=? AND batch_no IS NOT NULL "
            "GROUP BY batch_no ORDER BY batch_no", (version,)).fetchall()
        return {
            "version": version, "total_entries": total, "returned_entries": returned,
            "pending_entries": pending,
            "batches": [{"batch_no": r["batch_no"], "count": r["c"]} for r in batches],
        }

    def switch_vocab(self, to_version: str, batch_size: int = 3,
                     interrupt: bool = False, reason: str | None = None) -> dict[str, Any]:
        batch_size = max(1, min(int(batch_size or 3), 50))
        with closing(self._connect()) as db, db:
            target = db.execute("SELECT * FROM vocab_versions WHERE version=?", (to_version,)).fetchone()
            if target is None:
                raise EvidenceError(f"目标词表版本不存在：{to_version}", 404)
            old_rows = db.execute("SELECT * FROM vocab_versions WHERE active=1 AND version<>?",
                                  (to_version,)).fetchall()
            for old in old_rows:
                db.execute("UPDATE vocab_versions SET active=0, status='已停用', switch_state=? WHERE version=?",
                           ("换版中断" if interrupt else "已完成", old["version"]))
            db.execute("UPDATE vocab_versions SET active=1, status='启用中', switch_state=NULL WHERE version=?",
                       (to_version,))
            self._event(db, "vocab_switch", to_version,
                        f"词表换版到 {target['name']}；旧版 {[o['version'] for o in old_rows]} 停用；"
                        f"分批退回旧词条，每批 {batch_size} 条"
                        + ("；按演练要求在首批后中断" if interrupt else ""))

            batch_result = self._return_next_batches(db, [o["version"] for o in old_rows],
                                                     batch_size, one_batch=interrupt)
            if interrupt:
                db.execute(
                    "INSERT INTO meta(key,value) VALUES('pending_switch',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (json.dumps({"to_version": to_version,
                                 "from_versions": [o["version"] for o in old_rows],
                                 "batch_size": batch_size}, ensure_ascii=False),),
                )
                for old in old_rows:
                    db.execute("UPDATE vocab_versions SET switch_state='换版中断' WHERE version=?",
                               (old["version"],))
                self._event(db, "switch_interrupted", to_version,
                            "换版中断：已领取证据联不受影响，可继续回放与复核；退回批次可续跑")
            else:
                db.execute("DELETE FROM meta WHERE key='pending_switch'")
                for old in old_rows:
                    db.execute("UPDATE vocab_versions SET switch_state='已完成' WHERE version=?",
                               (old["version"],))
                self._event(db, "switch_completed", to_version, "换版完成：旧词条已全部分批退回")

            vocabs = [self._vocab(db, r["version"]) for r in
                      db.execute("SELECT version FROM vocab_versions ORDER BY created_at, version")]
            progress = [self._batch_progress(db, o["version"]) for o in old_rows]
            pending = self._meta_get(db, "pending_switch")
        return {
            "ok": True,
            "interrupted": interrupt,
            "message": ("换版已在首批旧词条退回后中断；已领取的证据联仍可继续复核"
                        if interrupt else "词表换版完成，旧词表已停用并分批退回旧词条"),
            "target_version": to_version,
            "return_batches": batch_result,
            "batch_progress": progress,
            "pending_switch": json.loads(pending) if pending else None,
            "vocabularies": vocabs,
        }

    def _return_next_batches(self, db: sqlite3.Connection, versions: list[str],
                             batch_size: int, *, one_batch: bool) -> list[dict[str, Any]]:
        summaries = []
        for version in versions:
            next_batch = db.execute(
                "SELECT COALESCE(MAX(batch_no),0)+1 b FROM vocab_entries WHERE version=?",
                (version,)).fetchone()["b"]
            pending = db.execute(
                "SELECT * FROM vocab_entries WHERE version=? AND return_status='在词表' "
                "ORDER BY entry_id LIMIT ?", (version, batch_size),
            ).fetchall()
            for entry in pending:
                db.execute(
                    "UPDATE vocab_entries SET return_status='已退回', batch_no=? WHERE entry_id=?",
                    (next_batch, entry["entry_id"]),
                )
            if pending:
                self._event(db, "old_entries_returned", version,
                            f"第 {next_batch} 批退回旧词条 {len(pending)} 条："
                            + "、".join(e["term"] for e in pending))
            summaries.append({
                "version": version, "batch_no": next_batch if pending else None,
                "returned": [e["term"] for e in pending],
                "remaining": db.execute(
                    "SELECT COUNT(*) c FROM vocab_entries WHERE version=? AND return_status='在词表'",
                    (version,)).fetchone()["c"],
            })
            if one_batch:
                continue
            # 非中断：把剩余词条按批全部退回
            while True:
                more = db.execute(
                    "SELECT * FROM vocab_entries WHERE version=? AND return_status='在词表' "
                    "ORDER BY entry_id LIMIT ?", (version, batch_size),
                ).fetchall()
                if not more:
                    break
                bno = db.execute(
                    "SELECT COALESCE(MAX(batch_no),0)+1 b FROM vocab_entries WHERE version=?",
                    (version,)).fetchone()["b"]
                for entry in more:
                    db.execute(
                        "UPDATE vocab_entries SET return_status='已退回', batch_no=? WHERE entry_id=?",
                        (bno, entry["entry_id"]),
                    )
                self._event(db, "old_entries_returned", version,
                            f"第 {bno} 批退回旧词条 {len(more)} 条："
                            + "、".join(e["term"] for e in more))
        return summaries

    def resume_switch(self) -> dict[str, Any]:
        with closing(self._connect()) as db, db:
            pending_raw = self._meta_get(db, "pending_switch")
            if not pending_raw:
                raise EvidenceError("当前没有中断的换版任务", 409)
            pending = json.loads(pending_raw)
            result = self._return_next_batches(
                db, pending.get("from_versions", []), int(pending.get("batch_size", 3)),
                one_batch=False)
            for version in pending.get("from_versions", []):
                db.execute("UPDATE vocab_versions SET switch_state='已完成' WHERE version=?", (version,))
            db.execute("DELETE FROM meta WHERE key='pending_switch'")
            self._event(db, "switch_resumed", pending.get("to_version"),
                        "中断的换版已续跑完成，剩余旧词条全部退回")
            vocabs = [self._vocab(db, r["version"]) for r in
                      db.execute("SELECT version FROM vocab_versions ORDER BY created_at, version")]
        return {"ok": True, "interrupted": False, "message": "换版中断已恢复，旧词条退回完毕",
                "return_batches": result, "vocabularies": vocabs}

    def return_batch(self, version: str, batch_size: int = 3) -> dict[str, Any]:
        with closing(self._connect()) as db, db:
            self._vocab(db, version)
            result = self._return_next_batches(db, [version], max(1, batch_size), one_batch=True)
            progress = self._batch_progress(db, version)
        return {"ok": True, "return": result[0], "progress": progress}

    # ---------- 新预测（改稿） ----------
    def create_prediction(self, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload.get("text") or "").strip()
        case_key = str(payload.get("case_key") or "").strip()
        vocab_version = str(payload.get("vocab_version") or "").strip()
        category_hint = str(payload.get("category") or "").strip()
        analyst = str(payload.get("analyst") or S.ANALYST).strip()

        with closing(self._connect()) as db, db:
            if not text:
                if not case_key:
                    raise EvidenceError("发起预测需要提供案例编号或文本", 400)
                case_row = db.execute("SELECT * FROM cases WHERE case_key=?", (case_key,)).fetchone()
                if case_row is None:
                    raise EvidenceError(f"案例不存在：{case_key}", 404)
                text = case_row["current_text"]
            if not case_key:
                case_key = f"CASE-ADHOC-{now_iso().strftime('%H%M%S')}"
                db.execute(
                    "INSERT INTO cases(case_key, title, original_text, current_text, revision_count, "
                    "created_at, updated_at) VALUES(?,?,?,?,0,?,?)",
                    (case_key, "临时输入文本", text, text, now_iso(), now_iso()),
                )
            if not vocab_version:
                active = db.execute("SELECT version FROM vocab_versions WHERE active=1 ORDER BY rowid LIMIT 1").fetchone()
                if active is None:
                    raise EvidenceError("当前没有启用的词表版本，无法计分", 409)
                vocab_version = active["version"]
            vocab = self._vocab(db, vocab_version)
            model_row = db.execute("SELECT * FROM models WHERE model_id=?", (S.MODEL_ID,)).fetchone()
            if model_row is None:
                raise EvidenceError("模型版本缺失", 500)
            model = dict(model_row)

            scored = engine.score_text(text, vocab)
            category = category_hint or scored["category"]
            score = int(scored["score"])

            seq = db.execute("SELECT COUNT(*) c FROM predictions").fetchone()["c"] + 1
            pred_code = f"PRED-NEW-{seq:03d}"
            link_code = f"EVL-NEW-{seq:03d}"
            # 场景化编码：73 分的改稿预测使用可读编号（冲突时追加序号）
            if score == S.CORRECTED_SCORE and vocab_version == S.CORRECTED_VOCAB:
                pred_code = self._unique_code(db, "predictions", "pred_code", "PRED-AFTER-073")
                link_code = self._unique_code(db, "links", "link_code", "EVL-AFTER-073")

            bundle = self._build_bundle(text, vocab)
            bundle["score_result"] = {k: v for k, v in scored.items() if k != "segmented"}
            ts = now_iso()
            db.execute(
                "INSERT INTO predictions(pred_code, case_key, category, score, model_id, vocab_version, "
                "text_snapshot, source, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (pred_code, case_key, category, score, model["model_id"], vocab_version,
                 text, "改稿新预测", ts),
            )
            db.execute(
                "INSERT INTO links(link_code, pred_code, case_key, category, original_score, model_id, "
                "vocab_version, status, frozen_bundle, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (link_code, pred_code, case_key, category, score, model["model_id"], vocab_version,
                 "复核中", json.dumps(bundle, ensure_ascii=False), ts, ts),
            )
            self._event(db, "prediction_issued", pred_code,
                        f"改稿新预测出具：类别 {category}，新分 {score}；"
                        f"模型 {model['version_label']}，词表 {vocab['name']}")
            self._event(db, "link_created", link_code,
                        "新预测证据联建立并冻结命中字句与词表快照")

        self._mirror_prediction_to_workbench(
            pred_code=pred_code, case_key=case_key, category=category, score=score,
            model_label=model["version_label"], vocab_name=vocab["name"],
            link_code=link_code, analyst=analyst,
        )
        replay = self.replay(link_code)
        return {"ok": True, "message": f"新预测已出具：{category} / {score} 分",
                "prediction": {"pred_code": pred_code, "case_key": case_key, "category": category,
                               "score": score, "model_version": model["version_label"],
                               "vocab_version": vocab_version, "vocab_name": vocab["name"],
                               "created_at": ts},
                "link_code": link_code, "replay": replay}

    @staticmethod
    def _unique_code(db: sqlite3.Connection, table: str, column: str, base: str) -> str:
        candidate = base
        n = 2
        while db.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (candidate,)).fetchone():
            candidate = f"{base}-{n}"
            n += 1
        return candidate

    def _mirror_prediction_to_workbench(self, *, pred_code: str, case_key: str, category: str,
                                        score: int, model_label: str, vocab_name: str,
                                        link_code: str, analyst: str) -> None:
        """把新预测同步进既有「预测结果」模块列表，保持预测页可见。"""
        try:
            from app.store import store as main_store

            record = {
                "status": "待确认",
                "pending": True,
                "abnormal": False,
                "案例编号": case_key,
                "预测类别": category,
                "置信度": str(score),
                "模型版本": model_label,
                "登记编号": pred_code,
                "负责人": analyst,
                "附注": f"改稿新预测（{vocab_name}）；证据联 {link_code}；重算分不得覆盖旧联 81",
                "证据联": link_code,
                "词表版本": vocab_name,
                "原分": score,
            }
            active = main_store.active.get()
            if active is not None and active[1] == "prediction":
                rows = active[2]
                if any(r.get("登记编号") == pred_code for r in rows):
                    return
                record["id"] = max((int(r.get("id", 0)) for r in rows), default=0) + 1
                rows.append(record)
                return
            with main_store.edit("prediction"):
                rows = main_store.rows("prediction")
                if any(r.get("登记编号") == pred_code for r in rows):
                    return
                record["id"] = max((int(r.get("id", 0)) for r in rows), default=0) + 1
                rows.append(record)
        except Exception:
            # 主仓库存档失败不应回滚证据联本身（证据联库已提交）
            pass

    # ---------- 人工复核详情 / 退回 ----------
    def review_detail(self, *, review_code: str | None = None,
                      link_code: str | None = None) -> dict[str, Any]:
        with closing(self._connect()) as db:
            review = None
            if review_code:
                review = db.execute("SELECT * FROM reviews WHERE review_code=?",
                                    (review_code,)).fetchone()
                if review is None:
                    # 兼容传入主仓库 review 数字 id 或登记编号
                    review = db.execute(
                        "SELECT * FROM reviews WHERE review_code=? OR link_code=?",
                        (review_code, review_code)).fetchone()
            if review is None and link_code:
                review = self._review_for_link(db, link_code)
            if review is None:
                # 默认取场景复核单
                review = db.execute("SELECT * FROM reviews WHERE review_code=?",
                                    (S.REVIEW_CODE_81,)).fetchone()
            review_data = dict(review)
            link_code = review_data["link_code"]
            replay = self.replay(link_code)
            claim = self._claim_for_link(db, link_code)
            # 已领取的案例片段：来自证据联冻结引用 + 当前案例分段定位
            claimed_fragments = []
            for cit in replay["citations"]:
                claimed_fragments.append({
                    "fragment_id": f"FRG-{cit['citation_id']}",
                    "kind": cit.get("role", "案例片段"),
                    "paragraph_anchor": cit.get("paragraph_anchor"),
                    "sentence_anchor": cit.get("sentence_anchor"),
                    "text": cit.get("quoted_text"),
                    "location": cit.get("location"),
                    "located_in_current": cit.get("located_in_current"),
                    "hit_terms": [h["term"] for h in cit.get("hits", [])],
                })
            # 与所选原件（同一案例）相关联的全部证据联及原分
            associated = []
            for lrow in db.execute(
                "SELECT * FROM links WHERE case_key=? ORDER BY rowid",
                (replay["link"]["case_key"],),
            ):
                assoc_review = self._review_for_link(db, lrow["link_code"])
                assoc_returns = self._returns_for_link(db, lrow["link_code"])
                model = db.execute("SELECT version_label FROM models WHERE model_id=?",
                                   (lrow["model_id"],)).fetchone()
                vocab = db.execute("SELECT name FROM vocab_versions WHERE version=?",
                                   (lrow["vocab_version"],)).fetchone()
                associated.append({
                    "link_code": lrow["link_code"],
                    "pred_code": lrow["pred_code"],
                    "category": lrow["category"],
                    "original_score": lrow["original_score"],
                    "status": lrow["status"],
                    "model_version": model["version_label"] if model else lrow["model_id"],
                    "vocab_version": lrow["vocab_version"],
                    "vocab_name": vocab["name"] if vocab else lrow["vocab_version"],
                    "review_code": assoc_review["review_code"] if assoc_review else None,
                    "review_status": assoc_review["status"] if assoc_review else None,
                    "return_count": len(assoc_returns),
                    "created_at": lrow["created_at"],
                })
            returns = self._returns_for_link(db, link_code)
        return {
            "ok": True,
            "review": review_data,
            "claim": claim,
            "claimed_fragments": claimed_fragments,
            "selected_link": replay["link"],
            "replay": replay,
            "associated_links": associated,
            "returns": returns,
            "message": "人工复核详情：展示已领取案例片段，并列出与所选原件关联的证据和原分。",
        }

    def return_evidence(self, review_code: str, reason: str,
                        kind: str = "错配退回") -> dict[str, Any]:
        reason = (reason or "").strip()
        if not reason:
            raise EvidenceError("退回需要填写错配/缺件说明", 400)
        if kind not in ("错配退回", "退回补齐"):
            kind = "错配退回"
        with closing(self._connect()) as db, db:
            review = db.execute("SELECT * FROM reviews WHERE review_code=?", (review_code,)).fetchone()
            if review is None:
                review = db.execute("SELECT * FROM reviews WHERE link_code=?", (review_code,)).fetchone()
            if review is None:
                raise EvidenceError(f"人工复核记录不存在：{review_code}", 404)
            review_code = review["review_code"]
            link_code = review["link_code"]
            seq = db.execute("SELECT COUNT(*) c FROM returns").fetchone()["c"] + 1
            return_code = f"RET-{seq:03d}"
            ts = now_iso()
            db.execute(
                "INSERT INTO returns(return_code, review_code, link_code, kind, reason, status, created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (return_code, review_code, link_code, kind, reason, "已退回", ts),
            )
            db.execute("UPDATE reviews SET status='已退回' WHERE review_code=?", (review_code,))
            db.execute("UPDATE links SET status='已退回', updated_at=? WHERE link_code=?", (ts, link_code))
            db.execute(
                "UPDATE claims SET status='待补齐', updated_at=? WHERE link_code=? AND status<>'已补齐'",
                (ts, link_code),
            )
            self._event(db, "evidence_returned", return_code,
                        f"人工复核{kind}：{reason}；原证据联 {link_code} 保留可查")
        self._mirror_return_to_review(review_code=review_code, link_code=link_code,
                                      reason=reason, kind=kind)
        detail = self.review_detail(review_code=review_code)
        kind_label = "错配证据退回" if kind == "错配退回" else "材料退回补齐"
        return {
            "ok": True,
            "message": f"{kind_label}已登记（{return_code}）；原证据联 {link_code} 仍可回放查询",
            "return_record": {
                "return_code": return_code, "review_code": review_code,
                "link_code": link_code, "kind": kind, "reason": reason,
                "status": "已退回", "created_at": ts,
            },
            "link_still_queryable": True,
            "review_detail": detail,
        }

    def _mirror_return_to_review(self, *, review_code: str, link_code: str,
                                 reason: str, kind: str) -> None:
        try:
            from app.store import store as main_store

            def apply(rows: list[dict[str, Any]]) -> None:
                target = next((r for r in rows if r.get("证据联") == link_code
                               or r.get("登记编号") == review_code), None)
                if target is None:
                    return
                target["status"] = "已撤回"
                target["pending"] = False
                target["abnormal"] = True
                target["证据退回"] = f"{kind}：{reason}"
                target["证据联状态"] = "已退回但原联可查"

            active = main_store.active.get()
            if active is not None and active[1] == "review":
                apply(active[2])
                return
            with main_store.edit("review"):
                apply(main_store.rows("review"))
        except Exception:
            pass

    def list_reviews(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM reviews ORDER BY rowid")]

    def list_models(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM models ORDER BY model_id")]

    def list_returns(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM returns ORDER BY rowid")]

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return self._events(db, limit)


evidence_store = EvidenceChainStore()
