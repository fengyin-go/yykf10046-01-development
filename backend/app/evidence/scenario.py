"""S11 复核证据联的固定场景数据。

场景主线：
- 售后案例 CASE-AFTER-01 的原始原句在旧词表 WL-AFTER-V1 + 模型 v2.1 下出具原分 81；
- 旧词表把「拖延不处理」中的「不处理」误收为独立售后词条，与「拖延」重复计分；
- 更正词表 WL-AFTER-V2 退回该误收词条后，同一句原文只能得 73；
- 在原句前增补中性补充段后，旧预测仍按内容锚点定位到老句，改稿新预测按更正词表得 73。
"""
from __future__ import annotations

# 命中的售后原句（证据联必须能逐字回放的句子）
CANONICAL_SENTENCE = (
    "收到的蓝牙耳机三天内出现质量问题，我申请退货退款，"
    "客服一直拖延不处理，还拒绝售后。"
)

# 验收步骤 2 使用的「在原句前增补的一段」（不含任何售后词表命中词，不改变 73 分）
SUPPLEMENT_PARAGRAPH = "【补充说明】2026年12月1日客户再次来电反馈，以下为首次受理时的原始描述。"

CASE_KEY = "CASE-AFTER-01"
CASE_TITLE = "售后案例：蓝牙耳机质量与退货纠纷"

MODEL_ID = "MODEL-AFTER-V21"
MODEL_LABEL = "售后文本分类模型 v2.1"

ORIGINAL_VOCAB = "WL-AFTER-V1"
ORIGINAL_VOCAB_NAME = "售后词表 v1（旧版）"
CORRECTED_VOCAB = "WL-AFTER-V2"
CORRECTED_VOCAB_NAME = "售后词表 v2（更正版）"

PRED_CODE_81 = "PRED-AFTER-081"
LINK_CODE_81 = "EVL-AFTER-81"
CLAIM_CODE_81 = "CLM-AFTER-81"
REVIEW_CODE_81 = "REVI-AFTER-081"

ANALYST = "周砚"
TERMINAL = "offline-review-07"

ORIGINAL_SCORE = 81
CORRECTED_SCORE = 73

# 旧词表：7 个命中词条，权重合计 63，基数 18 → 81
V1_ENTRIES = [
    {"entry_id": "WE-V1-01", "term": "质量问题", "category": "售后", "weight": 12},
    {"entry_id": "WE-V1-02", "term": "退货退款", "category": "售后", "weight": 14},
    {"entry_id": "WE-V1-03", "term": "客服", "category": "售后", "weight": 5},
    {"entry_id": "WE-V1-04", "term": "拖延", "category": "售后", "weight": 8},
    {"entry_id": "WE-V1-05", "term": "不处理", "category": "售后", "weight": 8},
    {"entry_id": "WE-V1-06", "term": "拒绝售后", "category": "售后", "weight": 12},
    {"entry_id": "WE-V1-07", "term": "售后", "category": "售后", "weight": 4},
]

# 更正词表：退回误收的「不处理」(-8)，新增更规范的「履行售后承诺」（本句不命中）→ 73
V2_ENTRIES = [
    {"entry_id": "WE-V2-01", "term": "质量问题", "category": "售后", "weight": 12},
    {"entry_id": "WE-V2-02", "term": "退货退款", "category": "售后", "weight": 14},
    {"entry_id": "WE-V2-03", "term": "客服", "category": "售后", "weight": 5},
    {"entry_id": "WE-V2-04", "term": "拖延", "category": "售后", "weight": 8},
    {"entry_id": "WE-V2-05", "term": "拒绝售后", "category": "售后", "weight": 12},
    {"entry_id": "WE-V2-06", "term": "售后", "category": "售后", "weight": 4},
    {"entry_id": "WE-V2-07", "term": "履行售后承诺", "category": "售后", "weight": 10},
]

SEED_EVENTS = [
    ("2026-12-01T09:24:00+08:00", "prediction_issued", PRED_CODE_81,
     "售后预测出具原分 81：模型 售后文本分类模型 v2.1，词表 售后词表 v1（旧版）"),
    ("2026-12-01T09:24:01+08:00", "link_created", LINK_CODE_81,
     "复核证据联建立：冻结命中原句、命中词条权重、词表版本与模型版本"),
    ("2026-12-01T10:05:00+08:00", "evidence_claimed", CLAIM_CODE_81,
     "分析员周砚在离线复核端 offline-review-07 领走证据联 EVL-AFTER-81"),
    ("2026-12-01T10:07:00+08:00", "packet_received", CLAIM_CODE_81,
     "片段包先到：案例段落与命中售后原句已缓存到离线复核端"),
    ("2026-12-01T10:09:00+08:00", "score_packet_late", LINK_CODE_81,
     "分数回包迟到：预测端恰逢换版与分批退回旧词条，离线端尚未收到原分回包"),
]
