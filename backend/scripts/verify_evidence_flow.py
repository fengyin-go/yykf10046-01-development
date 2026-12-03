#!/usr/bin/env python3
"""S11 复核证据联验收场景端到端脚本（仅用标准库）。

按题目验收序列驱动真实 HTTP 接口：
1. 原分81回放 → 命中售后原句 + 模型版本；
2. 原句前增补一段 → 老预测仍定位老句；
3. 片段先到/分数迟到 + 离线期换版停用旧词表（含中断）→ 重连可核对81与片段/缺件；
4. 改稿新预测 → 新分73；人工复核退回错配证据 → 原联仍可查。
"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASS = 0
FAIL = 0


def call(method: str, path: str, body=None, expect_ok: bool = True):
    url = BASE + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return resp.status, payload
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if expect_ok:
            raise AssertionError(f"{method} {path} 失败 {exc.code}: {detail}")
        return exc.code, json.loads(detail)


def check(name: str, condition: bool, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def main():
    print(f"== 目标服务 {BASE} ==")
    call("POST", "/api/evidence-chain/scenario/reset")
    boot = call("GET", "/api/evidence-chain/bootstrap")[1]
    sup = boot["scenario"]["supplement_paragraph"]
    canonical = boot["scenario"]["canonical_sentence"]

    print("\n[步骤1] 原分81打开回放：命中售后原句与模型版本")
    _, rep = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay")
    check("原分=81", rep["link"]["original_score"] == 81, rep["link"])
    check("类别=售后", rep["link"]["category"] == "售后")
    check("模型版本为 v2.1", "v2.1" in rep["link"]["model_version"], rep["link"]["model_version"])
    check("出具词表=旧版 V1", rep["link"]["vocab_version"] == "WL-AFTER-V1")
    cit = rep["citations"][0]
    check("回放命中售后原句逐字一致", cit["quoted_text"] == canonical, cit["quoted_text"])
    for phrase in ("质量问题", "退货退款", "客服", "拖延不处理", "拒绝售后"):
        check(f"原句包含关键片段「{phrase}」", phrase in cit["quoted_text"])
    terms = {h["term"]: h for h in cit["hits"]}
    check("命中词包含旧表误收词条「不处理」(权重8)",
          terms.get("不处理", {}).get("weight") == 8, terms)
    check("词表快照含7条旧词条", len(rep["vocab_snapshot"]["entries"]) == 7)
    check("计分回放 18+63=81", rep["score_replay"]["score"] == 81
          and rep["score_replay"]["contribution"] == 63, rep["score_replay"])
    check("对照重算（更正词表）=73", rep["recomputation"]["score_on_quoted_text"] == 73)
    check("缺失证明项为分数回包",
          [m["key"] for m in rep["missing_proofs"]] == ["score"], rep["missing_proofs"])
    check("已有领取记录（周砚/offline-review-07，片段已缓存）",
          rep["delivery"]["claim"] is not None
          and rep["delivery"]["claim"]["analyst"] == "周砚"
          and rep["delivery"]["claim"]["received_parts"] == ["fragments"])

    print("\n[步骤2] 原句前增补一段，再开老预测仍定位老句")
    _, rev = call("POST", "/api/evidence-chain/cases/CASE-AFTER-01/revise",
                   {"paragraph": sup, "reason": "验收：在原句前增补补充段"})
    check("改稿成功", rev["ok"] and rev["changed"] is True, rev.get("message"))
    reloc = rev["relocations"][0]["citations"][0]
    check("改稿响应即定位到老句（锚点）",
          reloc["located_in_current"] and reloc["match_by"] == "sentence_anchor", reloc)
    _, rep2 = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay")
    cit2 = rep2["citations"][0]
    loc2 = cit2["location"]
    check("重开回放：老句仍被定位", cit2["located_in_current"] is True, cit2)
    check("老句段落下标从0变为1（前面新增一段）", loc2["paragraph_index"] == 1, loc2)
    check("定位到的当前文本仍是原句", loc2["current_text"] == canonical, loc2.get("current_text"))
    check("冻结引用文本不变（旧结果引用的段落可回放）", cit2["quoted_text"] == canonical)
    check("增补段不含命中词，更正词表下当前文本重算仍=73",
          rep2["recomputation"]["score_on_current_text"] == 73, rep2["recomputation"])

    print("\n[步骤3] 片段先到/分数迟到；离线期换版停用旧词表（含中断）；重连核对")
    _, comp = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/completeness")
    check("重连后可继续核对：证据联材料完整", comp["link_materials_complete"] is True)
    check("重连后查到缺少分数回包证明",
          any(m["key"] == "score" for m in comp["missing_proofs"]), comp["missing_proofs"])
    _, sw = call("POST", "/api/evidence-chain/vocabularies/switch",
                 {"to_version": "WL-AFTER-V2", "batch_size": 2, "interrupt": True,
                  "reason": "验收：离线期间换版并分批退回旧词条，演练中断"})
    check("换版返回 interrupted=True", sw["interrupted"] is True)
    vmap = {v["version"]: v for v in sw["vocabularies"]}
    check("新词表 V2 已启用", vmap["WL-AFTER-V2"]["status"] == "启用中" and vmap["WL-AFTER-V2"]["active"])
    check("旧词表 V1 已停用且处于换版中断",
          vmap["WL-AFTER-V1"]["status"] == "已停用"
          and vmap["WL-AFTER-V1"]["switch_state"] == "换版中断", vmap["WL-AFTER-V1"])
    v1_returned = [e for e in vmap["WL-AFTER-V1"]["entries"] if e["return_status"] == "已退回"]
    check("旧词条分批退回：首批2条已退回、仍有5条在词表",
          len(v1_returned) == 2 and sum(1 for e in vmap["WL-AFTER-V1"]["entries"]
                                        if e["return_status"] == "在词表") == 5,
          [(e["term"], e["return_status"], e.get("batch_no")) for e in vmap["WL-AFTER-V1"]["entries"]])
    _, rep3 = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay")
    check("换版中断期间旧联仍回放原分81", rep3["link"]["original_score"] == 81)
    check("旧联仍绑定 V1 冻结快照（不随换版改变）",
          rep3["link"]["vocab_version"] == "WL-AFTER-V1"
          and rep3["vocab_snapshot"]["version"] == "WL-AFTER-V1")
    check("已领取证据未受换版影响（领取记录仍在、片段仍缓存）",
          rep3["delivery"]["claim"] is not None
          and rep3["delivery"]["claim"]["received_parts"] == ["fragments"])
    _, resume = call("POST", "/api/evidence-chain/vocabularies/switch/resume")
    vmap2 = {v["version"]: v for v in resume["vocabularies"]}
    check("续跑后 V1 全部7条旧词条已退回",
          all(e["return_status"] == "已退回" for e in vmap2["WL-AFTER-V1"]["entries"])
          and vmap2["WL-AFTER-V1"]["switch_state"] == "已完成")
    _, pkt = call("POST", "/api/evidence-chain/links/EVL-AFTER-81/packets/receive",
                  {"part": "score"})
    check("迟到的分数回包送达", "score" in pkt["claim"]["received_parts"])
    check("证据包完整", pkt["delivery"]["complete"] is True and pkt["delivery"]["missing_proofs"] == [])
    _, rep4 = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay")
    check("重连补齐后：原分81与命中字句同时回放",
          rep4["link"]["original_score"] == 81 and rep4["citations"][0]["hits"]
          and rep4["delivery"]["complete"] is True)

    print("\n[步骤4] 发一次改稿的新预测，核对新分73")
    _, pred = call("POST", "/api/evidence-chain/predictions",
                   {"case_key": "CASE-AFTER-01", "analyst": "周砚"})
    p = pred["prediction"]
    check("新预测类别=售后", p["category"] == "售后", p)
    check("新预测分数=73", p["score"] == 73, p)
    check("新预测使用更正词表 V2", p["vocab_version"] == "WL-AFTER-V2", p)
    check("新证据联已建立", pred["link_code"] == "EVL-AFTER-073", pred["link_code"])
    _, rep_new = call("GET", f"/api/evidence-chain/links/{pred['link_code']}/replay")
    check("新联回放分数=73 且命中售后原句",
          rep_new["link"]["original_score"] == 73 and rep_new["citations"][0]["quoted_text"] == canonical)
    _, rep_old = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay")
    check("旧联原分仍为81（73不能当成旧结果81）", rep_old["link"]["original_score"] == 81)
    _, plist = call("GET", "/api/prediction?size=200")
    rows = plist["items"]
    old_row = next((r for r in rows if r.get("登记编号") == "PRED-AFTER-081"), None)
    new_row = next((r for r in rows if r.get("登记编号") == "PRED-AFTER-073"), None)
    check("预测结果页含原分81售后记录", old_row is not None and old_row["置信度"] == "81"
          and old_row["预测类别"] == "售后", old_row)
    check("预测结果页含改稿新预测73记录", new_row is not None and str(new_row["置信度"]) == "73", new_row)

    print("\n[步骤5] 人工复核确认错配证据可退回，原联仍可查")
    _, rd = call("GET", "/api/evidence-chain/reviews/REVI-AFTER-081/detail")
    check("复核详情展示已领案例片段", len(rd["claimed_fragments"]) >= 1
          and "质量问题" in rd["claimed_fragments"][0]["text"])
    codes_scores = {(a["link_code"], a["original_score"]) for a in rd["associated_links"]}
    check("列出与所选原件关联的证据和原分：EVL-81=81、EVL-073=73",
          ("EVL-AFTER-81", 81) in codes_scores and ("EVL-AFTER-073", 73) in codes_scores,
          codes_scores)
    ret_body = {"reason": "旧联81按更正词表重算仅73，命中词表含已退回的「不处理」，证据错配，退回补齐",
                "kind": "错配退回"}
    _, ret = call("POST", "/api/evidence-chain/reviews/REVI-AFTER-081/return", ret_body)
    check("退回接口 ok 且回执含退回单号", ret["ok"] and ret["return_record"]["return_code"])
    check("回执声明原联仍可查", ret["link_still_queryable"] is True)
    _, rep_after = call("GET", "/api/evidence-chain/links/EVL-AFTER-81/replay", expect_ok=True)
    check("退回后原联仍可回放且原分=81", rep_after["link"]["original_score"] == 81
          and rep_after["link"]["status"] == "已退回", rep_after["link"]["status"])
    _, rd2 = call("GET", "/api/evidence-chain/reviews/REVI-AFTER-081/detail")
    check("复核单状态=已退回且留有退回记录",
          rd2["review"]["status"] == "已退回" and len(rd2["returns"]) == 1, rd2["review"])
    _, grev = call("GET", "/api/review/4")
    check("既有「人工复核」模块 id=4 同步为已撤回/异常",
          grev["status"] == "已撤回" and grev["abnormal"] is True, grev)

    print(f"\n== 结果：{PASS} 通过 / {FAIL} 失败 ==")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
