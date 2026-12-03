<template>
  <section class="page ev-page" data-testid="evidence-view">
    <header class="page-head">
      <div>
        <h2>复核证据联</h2>
        <p class="page-desc">
          一笔预测的原分必须与当时命中的售后原句、命中词和启用词表同时回放；
          换版、改稿与重算只产生新对照，不改写已出具的分数。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="evidence-refresh" type="button" :disabled="loading" @click="reloadAll">
          {{ loading ? '加载中…' : '刷新回放' }}
        </button>
        <button class="btn ghost" data-testid="evidence-reset" type="button" :disabled="busy === 'reset'" @click="resetScenario">
          重置演练数据
        </button>
      </div>
    </header>

    <p v-if="error" class="ev-banner error" role="alert" data-testid="evidence-error">{{ error }}</p>
    <p v-if="notice" class="ev-banner" :class="notice.type" data-testid="evidence-notice">{{ notice.text }}</p>

    <div class="stat-row ev-hero">
      <article class="stat-card ev-score-card frozen">
        <span class="stat-label">旧预测已出具原分（冻结）</span>
        <strong class="stat-value ev-score-81" data-testid="hero-original-score">81</strong>
        <span class="ev-card-note">EVL-AFTER-81 · 售后 · 模型 v2.1 · 词表 v1</span>
      </article>
      <article class="stat-card ev-score-card recompute">
        <span class="stat-label">更正词表后同句重算（仅对照）</span>
        <strong class="stat-value ev-score-73" data-testid="hero-recompute-score">73</strong>
        <span class="ev-card-note">退回误收词条「不处理」(-8)；重算 73 不能当成旧结果 81</span>
      </article>
      <article class="stat-card ev-score-card rule">
        <span class="stat-label">回放与履约规则</span>
        <strong class="ev-rule-text">分数与字句同封，锚点随稿定位</strong>
        <span class="ev-card-note">在原句前增补段落后仍定位老句；换版中断时已领取证据可继续复核；缺件可退回补齐</span>
      </article>
    </div>

    <div class="ev-card">
      <div class="ev-card-head">
        <h3>复核证据联清单</h3>
        <span class="ev-muted">选择一联，回放它的原分、命中字句与当时词表</span>
      </div>
      <div class="table-scroll">
        <table class="data-table ev-link-table">
          <thead>
            <tr>
              <th>证据联</th><th>预测编号</th><th>类别</th><th>原分</th><th>模型版本</th>
              <th>出具词表</th><th>联状态</th><th>领取 / 送达</th><th></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="link in boot?.links ?? []"
              :key="link.link_code"
              :class="{ selected: link.link_code === selectedCode }"
              :data-testid="`evidence-link-row-${link.link_code}`"
              @click="selectLink(link.link_code)"
            >
              <td>
                <button class="link ev-link-code" :data-testid="`evidence-link-${link.link_code}`" type="button">
                  {{ link.link_code }}
                </button>
              </td>
              <td>{{ link.pred_code }}</td>
              <td><span class="ev-tag cat">{{ link.category }}</span></td>
              <td>
                <strong :class="link.original_score === 81 ? 'ev-score-81' : 'ev-score-73'" data-testid="link-score">
                  {{ link.original_score }}
                </strong>
              </td>
              <td>{{ link.model_version }}</td>
              <td>{{ link.vocab_name }}<br /><span class="ev-muted">{{ link.vocab_version }} · 现态 {{ link.vocab_status_now }}</span></td>
              <td><span class="ev-tag" :class="link.status === '已退回' ? 'warn' : 'ok'">{{ link.status }}</span></td>
              <td>
                <template v-if="link.analyst">
                  {{ link.analyst }} · {{ link.claim_status }}<br />
                  <span class="ev-muted">
                    片段包 {{ link.received_parts?.includes('fragments') ? '已到 ✓' : '未到' }}；
                    分数包 {{ link.received_parts?.includes('score') ? '已到 ✓' : '未到' }}
                  </span>
                </template>
                <span v-else class="ev-muted">未领取</span>
              </td>
              <td>
                <button class="btn small primary" type="button" @click.stop="selectLink(link.link_code)">回放</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <template v-if="replay">
      <div class="ev-card" data-testid="evidence-replay">
        <div class="ev-card-head">
          <h3>证据回放：{{ replay.link.link_code }}</h3>
          <div class="ev-badges">
            <span class="ev-tag cat">{{ replay.link.category }}</span>
            <span class="ev-tag" :class="replay.link.status === '已退回' ? 'warn' : 'ok'">{{ replay.link.status }}</span>
            <span class="ev-tag muted">出具于 {{ replay.link.issued_at }}</span>
          </div>
        </div>

        <div class="ev-replay-top">
          <div class="ev-score-block">
            <span class="ev-score-label">已出具原分（与当时命中字句同时回放）</span>
            <div>
              <strong
                class="ev-big-score"
                :class="replay.link.original_score === 81 ? 'ev-score-81' : 'ev-score-73'"
                data-testid="replay-original-score"
              >{{ replay.link.original_score }}</strong>
              <span class="ev-score-unit">分</span>
            </div>
          </div>
          <dl class="ev-meta-grid">
            <div><dt>预测编号</dt><dd data-testid="replay-pred-code">{{ replay.link.pred_code }}</dd></div>
            <div><dt>模型版本</dt><dd data-testid="replay-model-version">{{ replay.link.model_version }}</dd></div>
            <div>
              <dt>出具时启用词表</dt>
              <dd data-testid="replay-vocab-version">{{ replay.link.vocab_name }}（{{ replay.link.vocab_version }}）</dd>
            </div>
            <div><dt>案例编号</dt><dd>{{ replay.link.case_key }}</dd></div>
          </dl>
        </div>

        <div v-if="replay.recomputation?.note" class="ev-recompute" data-testid="replay-recompute">
          <span class="ev-recompute-score" data-testid="replay-recompute-score">
            更正词表重算 {{ replay.recomputation.score_on_quoted_text }} 分
          </span>
          <span>{{ replay.recomputation.note }}</span>
        </div>

        <div class="ev-grid-2">
          <div>
            <h4 class="ev-subhead">案例原句与命中字句</h4>
            <div
              v-for="cit in replay.citations"
              :key="cit.citation_id"
              class="ev-citation"
              :data-testid="`citation-${cit.citation_id}`"
            >
              <div class="ev-citation-head">
                <span class="ev-tag cat">{{ cit.role }}</span>
                <span class="ev-tag" :class="cit.located_in_current ? 'ok' : 'warn'" data-testid="citation-locate">
                  {{ cit.located_in_current ? `已定位当前文本 · 第 ${cit.location.paragraph_index + 1} 段` : '当前文本未定位，展示冻结原句' }}
                </span>
                <span v-if="cit.location?.match_by" class="ev-muted">{{ locateLabel(cit.location.match_by) }}</span>
              </div>
              <p
                class="ev-sentence"
                data-testid="replay-hit-sentence"
                v-html="highlight(cit.quoted_text, termList(cit.hits))"
              ></p>
              <div class="table-scroll">
                <table class="data-table ev-hit-table">
                  <thead>
                    <tr><th>命中原词</th><th>词表词条</th><th>权重</th><th>该句贡献</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="h in cit.hits" :key="`${h.entry_id}-${h.term}`" :data-testid="`hit-${h.entry_id}`">
                      <td><mark class="ev-hit">{{ h.term }}</mark></td>
                      <td>{{ h.entry_id }}（{{ replay.vocab_snapshot.version }}）</td>
                      <td>{{ h.weight }}</td>
                      <td>{{ h.weight }}</td>
                    </tr>
                  </tbody>
                  <tfoot>
                    <tr>
                      <td colspan="3">命中权重合计 + 计分基数（{{ replay.score_replay.base }}）</td>
                      <td><strong>{{ cit.contribution_total }} + {{ replay.score_replay.base }} = {{ replay.link.original_score }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
            <p v-if="!replay.citations.length" class="empty-state">该证据联没有命中句引用</p>
          </div>

          <div>
            <h4 class="ev-subhead">当时启用词表快照（{{ replay.vocab_snapshot.version }}）</h4>
            <div class="table-scroll ev-vocab-scroll">
              <table class="data-table">
                <thead><tr><th>词条</th><th>类别</th><th>权重</th><th>快照退回状态</th></tr></thead>
                <tbody>
                  <tr v-for="e in replay.vocab_snapshot.entries" :key="e.entry_id">
                    <td>{{ e.term }}</td>
                    <td>{{ e.category }}</td>
                    <td>{{ e.weight }}</td>
                    <td>
                      <span class="ev-tag" :class="e.return_status === '已退回' ? 'warn' : 'muted'">
                        {{ e.return_status || '在词表' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <h4 class="ev-subhead">证据送达与证明完整性</h4>
            <div class="ev-proof" data-testid="replay-completeness">
              <div v-for="m in replay.proof_materials" :key="m.key" class="ev-proof-row">
                <span class="ev-dot ok">●</span>
                <span class="ev-proof-label">{{ m.label }}</span>
                <span class="ev-muted">{{ m.detail }}</span>
              </div>
              <div class="ev-packets">
                <div
                  v-for="p in replay.delivery.packets"
                  :key="p.key"
                  class="ev-packet"
                  :class="{ received: p.received }"
                  data-testid="packet-state"
                >
                  <span class="ev-packet-icon">{{ p.received ? '✓' : '○' }}</span>
                  {{ p.label }}
                  <em>{{ p.received ? '已送达复核端缓存' : '未送达' }}</em>
                </div>
              </div>
              <div v-if="replay.missing_proofs?.length" class="ev-missing" data-testid="replay-missing">
                <span>缺少证明项：</span>
                <strong v-for="(m, i) in replay.missing_proofs" :key="m.key">
                  {{ i > 0 ? '、' : '' }}{{ m.label }}
                </strong>
                <span class="ev-muted">——重连后可继续核对服务器冻结的原分与片段，或登记迟到回包补齐。</span>
              </div>
              <div v-else class="ev-complete" data-testid="replay-complete">
                ✓ 证据包完整：原分与片段、命中字句、词表、模型可同时回放
              </div>
              <p v-if="replay.delivery.claim" class="ev-muted ev-claim-line">
                领取记录：{{ replay.delivery.claim.analyst }} · 终端 {{ replay.delivery.claim.terminal }}
                · {{ replay.delivery.claim.status }} · {{ replay.delivery.claim.claimed_at }}
              </p>
              <div class="ev-action-row">
                <button class="btn primary small" data-testid="evidence-claim" type="button" :disabled="busy === 'claim'" @click="doClaim">
                  {{ replay.delivery.claim ? '重新登记领取' : '领取证据联' }}
                </button>
                <button class="btn small" data-testid="packet-fragments" type="button" :disabled="Boolean(busy) || packetReceived('fragments')" @click="receivePacket('fragments')">
                  登记片段包送达
                </button>
                <button class="btn small" data-testid="packet-score" type="button" :disabled="Boolean(busy) || packetReceived('score')" @click="receivePacket('score')">
                  登记分数回包送达
                </button>
                <button class="btn ghost small" data-testid="evidence-recheck" type="button" @click="loadReplay">重新核对</button>
              </div>
            </div>
          </div>
        </div>

        <h4 class="ev-subhead">证据联流转时间线</h4>
        <ol class="ev-timeline" data-testid="evidence-timeline">
          <li v-for="(ev, idx) in replay.events" :key="ev.id ?? `${ev.ts}-${ev.kind}-${idx}`">
            <time>{{ ev.ts }}</time>
            <span class="ev-tag muted">{{ eventLabel(ev.kind) }}</span>
            <span>{{ ev.detail }}</span>
          </li>
          <li v-if="!replay.events?.length" class="ev-muted">暂无流转记录</li>
        </ol>
      </div>

      <div class="ev-grid-2 ev-workflow">
        <div class="ev-card" data-testid="case-revise-card">
          <div class="ev-card-head">
            <h3>案例改稿与锚点回放</h3>
            <span class="ev-muted">当前版本修订 {{ replay.case.revision_count }} 次</span>
          </div>
          <p class="ev-muted">在原句前增补一段后再打开老预测，仍按句子内容锚点定位老句；也可直接编辑全文后保存。</p>
          <textarea v-model="reviseText" class="ev-textarea" rows="6" data-testid="case-text-editor"></textarea>
          <div class="ev-action-row">
            <button class="btn primary small" data-testid="case-prepend-standard" type="button" :disabled="busy === 'revise'" @click="prependStandard">
              在原句前增补标准补充段
            </button>
            <button class="btn small" data-testid="case-revise-submit" type="button" :disabled="busy === 'revise'" @click="saveRevise">
              保存文本改稿
            </button>
          </div>
          <p v-if="reviseMessage" class="ev-inline-msg" data-testid="case-revise-message">{{ reviseMessage }}</p>
        </div>

        <div class="ev-card" data-testid="vocab-switch-card">
          <div class="ev-card-head"><h3>词表版本换版与旧词条分批退回</h3></div>
          <div v-for="v in boot?.vocabularies ?? []" :key="v.version" class="ev-vocab-row" :data-testid="`vocab-${v.version}`">
            <div class="ev-vocab-head">
              <strong>{{ v.name }}</strong>
              <span class="ev-tag" :class="v.status === '启用中' ? 'ok' : v.status === '换版中断' ? 'warn' : 'muted'" data-testid="vocab-status">
                {{ v.status }}
              </span>
            </div>
            <p class="ev-muted">{{ v.correction_note }}</p>
            <p class="ev-vocab-progress">
              旧词条退回进度：{{ vocabReturned(v) }}/{{ v.entries.length }}
              <span v-if="v.switch_state"> · 换版状态：{{ v.switch_state }}</span>
            </p>
            <div class="ev-action-row">
              <button class="btn small" :data-testid="`vocab-return-batch-${v.version}`" type="button" :disabled="busy === 'batch'" @click="returnBatch(v.version)">
                退回下一批（每批 {{ v.batch_size }} 条）
              </button>
            </div>
          </div>
          <div class="ev-action-row">
            <button class="btn primary small" data-testid="vocab-switch-v2" type="button" :disabled="busy === 'switch'" @click="switchVocab(false)">
              换版到更正词表 V2
            </button>
            <button class="btn small" data-testid="vocab-switch-interrupt" type="button" :disabled="busy === 'switch'" @click="switchVocab(true)">
              换版并模拟中断（每批 2 条）
            </button>
            <button class="btn ghost small" data-testid="vocab-resume" type="button" :disabled="busy === 'resume'" @click="resumeSwitch">
              继续完成退回
            </button>
          </div>
          <p v-if="switchMessage" class="ev-inline-msg" data-testid="vocab-switch-message">{{ switchMessage }}</p>
        </div>
      </div>

      <div class="ev-grid-2 ev-workflow">
        <div class="ev-card" data-testid="new-prediction-card">
          <div class="ev-card-head">
            <h3>发一次改稿的新预测</h3>
            <span class="ev-muted">按所选词表计分并出具新证据联</span>
          </div>
          <label class="ev-field">
            <span>案例</span>
            <select v-model="predictCaseKey" class="ev-select" data-testid="predict-case-select">
              <option v-for="c in boot?.cases ?? []" :key="c.case_key" :value="c.case_key">
                {{ c.case_key }} · {{ c.title }}
              </option>
            </select>
          </label>
          <label class="ev-field">
            <span>计分使用词表（换版后默认为启用中的更正词表）</span>
            <select v-model="predictVocab" class="ev-select" data-testid="predict-vocab-select">
              <option v-for="v in boot?.vocabularies ?? []" :key="v.version" :value="v.version">
                {{ v.name }}（{{ v.status }}）
              </option>
            </select>
          </label>
          <label class="ev-field">
            <span>输入文本（默认取案例当前改稿文本）</span>
            <textarea v-model="predictText" class="ev-textarea" rows="5" data-testid="predict-text"></textarea>
          </label>
          <div class="ev-action-row">
            <button class="btn primary" data-testid="new-prediction-submit" type="button" :disabled="busy === 'predict'" @click="submitPrediction">
              {{ busy === 'predict' ? '计分中…' : '发起改稿新预测' }}
            </button>
            <button class="btn ghost small" type="button" @click="syncPredictText">取案例当前文本</button>
          </div>
          <div v-if="predictResult" class="ev-predict-result" data-testid="new-prediction-result">
            <p>
              新预测编号 <strong data-testid="new-prediction-code">{{ predictResult.prediction.pred_code }}</strong>
              · 类别 <strong>{{ predictResult.prediction.category }}</strong>
            </p>
            <p class="ev-predict-score-line">
              新分
              <strong class="ev-big-score ev-score-73" data-testid="new-prediction-score">{{ predictResult.prediction.score }}</strong>
              分
              <span class="ev-muted">（{{ predictResult.prediction.vocab_name }} / {{ predictResult.prediction.model_version }}）</span>
            </p>
            <p class="ev-muted">这是改稿后的新结果；旧联 {{ replay.link.link_code }} 的原分 {{ replay.link.original_score }} 保持不变，73 不覆盖 81。</p>
            <button class="link" data-testid="goto-new-link" type="button" @click="selectLink(predictResult.link_code)">
              查看新证据联 {{ predictResult.link_code }} →
            </button>
          </div>
        </div>

        <div class="ev-card" data-testid="review-detail">
          <div class="ev-card-head">
            <h3>人工复核详情</h3>
            <span class="ev-tag" :class="reviewDetail?.review?.status === '已退回' ? 'warn' : 'ok'" data-testid="review-status">
              {{ reviewDetail?.review?.status ?? '加载中' }}
            </span>
          </div>
          <template v-if="reviewDetail">
            <dl class="ev-meta-grid compact">
              <div><dt>复核单</dt><dd data-testid="review-code">{{ reviewDetail.review.review_code }}</dd></div>
              <div><dt>复核人员</dt><dd>{{ reviewDetail.review.reviewer }}</dd></div>
              <div><dt>最终类别</dt><dd>{{ reviewDetail.review.final_category }}</dd></div>
            </dl>
            <p class="ev-opinion">{{ reviewDetail.review.opinion }}</p>

            <h4 class="ev-subhead">已领取的案例片段</h4>
            <ul class="ev-fragments" data-testid="claimed-fragments">
              <li v-for="f in reviewDetail.claimed_fragments" :key="f.fragment_id" :data-testid="`claimed-fragment-${f.fragment_id}`">
                <span class="ev-tag cat">{{ f.kind }}</span>
                <span class="ev-sentence-inline" v-html="highlight(f.text, f.hit_terms)"></span>
                <span class="ev-muted">{{ f.located_in_current ? '当前文本可定位' : '仅冻结快照' }}</span>
              </li>
            </ul>

            <h4 class="ev-subhead">与所选原件相关联的证据和原分</h4>
            <div class="table-scroll">
              <table class="data-table" data-testid="associated-links">
                <thead>
                  <tr><th>证据联</th><th>预测</th><th>原分</th><th>模型</th><th>词表</th><th>状态</th></tr>
                </thead>
                <tbody>
                  <tr v-for="a in reviewDetail.associated_links" :key="a.link_code" :class="{ selected: a.link_code === selectedCode }">
                    <td><button class="link" type="button" @click="selectLink(a.link_code)">{{ a.link_code }}</button></td>
                    <td>{{ a.pred_code }}</td>
                    <td>
                      <strong :class="a.original_score === 81 ? 'ev-score-81' : 'ev-score-73'" data-testid="associated-score">
                        {{ a.original_score }}
                      </strong>
                    </td>
                    <td>{{ a.model_version }}</td>
                    <td>{{ a.vocab_name }}</td>
                    <td>{{ a.status }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <h4 class="ev-subhead">错配证据退回 / 材料补齐</h4>
            <textarea
              v-model="returnReason"
              class="ev-textarea"
              rows="3"
              data-testid="return-reason"
              placeholder="填写错配或缺失证明说明，例如：旧联 81 按更正词表重算仅 73，命中词含已退回词条「不处理」，证据错配"
            ></textarea>
            <div class="ev-action-row">
              <select v-model="returnKind" class="ev-select" data-testid="return-kind">
                <option value="错配退回">错配退回</option>
                <option value="退回补齐">退回补齐</option>
              </select>
              <button class="btn primary" data-testid="review-return" type="button" :disabled="busy === 'return'" @click="submitReturn">
                {{ busy === 'return' ? '提交中…' : '确认退回错配证据' }}
              </button>
            </div>
            <div v-if="returnResult" class="ev-return-ok" data-testid="return-result">
              <p>✓ {{ returnResult.message }}</p>
              <p class="ev-muted">
                退回单号 {{ returnResult.return_record.return_code }}；原联 {{ returnResult.return_record.link_code }}
                仍保留并可在上方清单回放查询。
              </p>
              <button class="link" data-testid="replay-returned-link" type="button" @click="selectLink(returnResult.return_record.link_code)">
                重新回放原联 →
              </button>
            </div>
          </template>
          <p v-else class="ev-muted">正在加载复核详情…</p>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { evidenceApi } from '@/api/evidence'

const route = useRoute()

const boot = ref<Record<string, any> | null>(null)
const replay = ref<Record<string, any> | null>(null)
const reviewDetail = ref<Record<string, any> | null>(null)
const selectedCode = ref<string>(String(route.query.link || 'EVL-AFTER-81'))

const loading = ref(false)
const busy = ref('')
const error = ref('')
const notice = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const reviseText = ref('')
const reviseMessage = ref('')
const switchMessage = ref('')

const predictText = ref('')
const predictCaseKey = ref('CASE-AFTER-01')
const predictVocab = ref('WL-AFTER-V1')
const predictResult = ref<Record<string, any> | null>(null)

const returnReason = ref('')
const returnKind = ref('错配退回')
const returnResult = ref<Record<string, any> | null>(null)

function showNotice(type: 'ok' | 'err', text: string) {
  notice.value = { type, text }
}

function termList(hits: any[] | undefined): string[] {
  return (hits ?? []).map((h) => String(h.term || ''))
}

function escapeHtml(text: unknown): string {
  return String(text ?? '').replace(/[&<>"']/g, (ch) => {
    const map: Record<string, string> = {
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }
    return map[ch] ?? ch
  })
}

function highlight(text: string, terms: string[]): string {
  let html = escapeHtml(text)
  const list = [...new Set(terms.filter(Boolean))].sort((a, b) => b.length - a.length)
  for (const term of list) {
    const escaped = escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    html = html.replace(new RegExp(`(${escaped})`, 'g'), '<mark class="ev-hit">$1</mark>')
  }
  return html
}

function locateLabel(matchBy: string): string {
  const labels: Record<string, string> = {
    sentence_anchor: '句子内容锚点定位',
    paragraph_anchor: '段落内容锚点定位',
    text_fallback: '归一化原文匹配定位',
    paragraph_text_fallback: '段落原文匹配定位',
  }
  return labels[matchBy] ?? matchBy
}

function eventLabel(kind: string): string {
  const labels: Record<string, string> = {
    prediction_issued: '预测出具',
    link_created: '证据联建立',
    evidence_claimed: '证据领取',
    packet_received: '证据件送达',
    score_packet_late: '分数回包迟到',
    case_revised: '案例改稿',
    vocab_switch: '词表换版',
    switch_interrupted: '换版中断',
    switch_completed: '换版完成',
    old_entries_returned: '旧词条分批退回',
    switch_resumed: '换版续跑完成',
    evidence_returned: '证据退回',
  }
  return labels[kind] ?? kind
}

function vocabReturned(v: Record<string, any>): number {
  return (v.entries ?? []).filter((e: Record<string, any>) => e.return_status === '已退回').length
}

function packetReceived(key: string): boolean {
  return Boolean(replay.value?.delivery?.packets?.find((p: Record<string, any>) => p.key === key)?.received)
}

function syncPredictText() {
  predictText.value = replay.value?.case?.current_text ?? ''
}

async function loadBoot() {
  boot.value = await evidenceApi.bootstrap()
  const active = (boot.value.vocabularies ?? []).find((v: Record<string, any>) => v.active)
  if (active) predictVocab.value = active.version
  if (!predictCaseKey.value && boot.value.cases?.length) {
    predictCaseKey.value = boot.value.cases[0].case_key
  }
}

async function loadReview() {
  try {
    reviewDetail.value = await evidenceApi.reviewByLink(selectedCode.value)
  } catch {
    reviewDetail.value = null
  }
}

async function loadReplay() {
  loading.value = true
  error.value = ''
  try {
    replay.value = await evidenceApi.replay(selectedCode.value)
    reviseText.value = replay.value.case.current_text
    predictText.value = replay.value.case.current_text
    await loadReview()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '证据回放读取失败'
  } finally {
    loading.value = false
  }
}

async function reloadAll() {
  try {
    await loadBoot()
    await loadReplay()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '证据联数据加载失败'
  }
}

function selectLink(code: string) {
  if (!code || code === selectedCode.value) {
    void loadReplay()
    return
  }
  selectedCode.value = code
  predictResult.value = null
  returnResult.value = null
  reviseMessage.value = ''
  void loadReplay()
}

async function doClaim() {
  busy.value = 'claim'
  try {
    const result = await evidenceApi.claim(selectedCode.value)
    showNotice('ok', `证据联 ${selectedCode.value} 已由 ${result.claim.analyst} 领取（终端 ${result.claim.terminal}）`)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '领取失败')
  } finally {
    busy.value = ''
  }
}

async function receivePacket(part: 'fragments' | 'score') {
  busy.value = part
  try {
    const result = await evidenceApi.receivePacket(selectedCode.value, part)
    showNotice('ok', result.delivery.complete ? '证据包已完整，原分可与字句同时回放' : '证据件已登记送达，证据包仍不完整')
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '证据件送达登记失败')
  } finally {
    busy.value = ''
  }
}

async function prependStandard() {
  busy.value = 'revise'
  try {
    const paragraph = boot.value?.scenario?.supplement_paragraph ?? ''
    const result = await evidenceApi.reviseCase('CASE-AFTER-01', {
      paragraph,
      reason: '页面操作：在原句前增补标准补充段',
    })
    const relocation = result.relocations?.[0]?.citations?.[0]
    reviseMessage.value =
      `${result.message}；老句定位：${relocation?.located_in_current ? `成功（${locateLabel(relocation.match_by)}，第 ${(relocation.location?.paragraph_index ?? 0) + 1} 段）` : '未在当前文本定位'}`
    showNotice('ok', reviseMessage.value)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '改稿失败')
  } finally {
    busy.value = ''
  }
}

async function saveRevise() {
  busy.value = 'revise'
  try {
    const result = await evidenceApi.reviseCase('CASE-AFTER-01', {
      text: reviseText.value,
      reason: '页面保存文本改稿',
    })
    reviseMessage.value = result.message
    showNotice('ok', result.message)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '保存改稿失败')
  } finally {
    busy.value = ''
  }
}

async function switchVocab(interrupt: boolean) {
  busy.value = 'switch'
  try {
    const result = await evidenceApi.switchVocab({
      to_version: 'WL-AFTER-V2',
      batch_size: interrupt ? 2 : 3,
      interrupt,
      reason: interrupt ? '页面演练：复核端离线期间换版并中断分批退回' : '页面操作：更正词表换版',
    })
    switchMessage.value = `${result.message}${result.pending_switch ? '；存在中断任务，可点击「继续完成退回」' : ''}`
    showNotice('ok', switchMessage.value)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '词表换版失败')
  } finally {
    busy.value = ''
  }
}

async function resumeSwitch() {
  busy.value = 'resume'
  try {
    const result = await evidenceApi.resumeSwitch()
    switchMessage.value = result.message
    showNotice('ok', result.message)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '续跑换版失败')
  } finally {
    busy.value = ''
  }
}

async function returnBatch(version: string) {
  busy.value = 'batch'
  try {
    const result = await evidenceApi.returnBatch(version, 3)
    const terms = result.return.returned?.length ? result.return.returned.join('、') : '无待退词条'
    switchMessage.value = `${version} 第 ${result.return.batch_no ?? '-'} 批退回：${terms}；剩余 ${result.progress.pending_entries} 条`
    showNotice('ok', switchMessage.value)
    await loadBoot()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '批次退回失败')
  } finally {
    busy.value = ''
  }
}

async function submitPrediction() {
  busy.value = 'predict'
  try {
    const result = await evidenceApi.createPrediction({
      case_key: predictCaseKey.value,
      text: predictText.value?.trim() ? predictText.value : undefined,
      vocab_version: predictVocab.value,
      analyst: '周砚',
    })
    predictResult.value = result
    showNotice('ok', result.message)
    await loadBoot()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '新预测发起失败')
  } finally {
    busy.value = ''
  }
}

async function submitReturn() {
  busy.value = 'return'
  try {
    const reviewCode = reviewDetail.value?.review?.review_code || 'REVI-AFTER-081'
    const result = await evidenceApi.returnReview(reviewCode, returnReason.value, returnKind.value)
    returnResult.value = result
    showNotice('ok', result.message)
    await reloadAll()
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '退回失败')
  } finally {
    busy.value = ''
  }
}

async function resetScenario() {
  busy.value = 'reset'
  try {
    await evidenceApi.resetScenario()
    selectedCode.value = 'EVL-AFTER-81'
    predictResult.value = null
    returnResult.value = null
    returnReason.value = ''
    reviseMessage.value = ''
    switchMessage.value = ''
    await reloadAll()
    showNotice('ok', '演练数据已重置：原分 81 完整冻结、片段包已到而分数回包未到、旧词表启用')
  } catch (e) {
    showNotice('err', e instanceof Error ? e.message : '重置失败')
  } finally {
    busy.value = ''
  }
}

onMounted(reloadAll)
</script>

<style scoped>
.ev-page { padding-bottom: 40px; }
.ev-banner {
  border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px;
  background: #fff; font-size: 13px; margin: 10px 0;
}
.ev-banner.ok { border-color: #86c9a5; background: #eefaf3; color: #14532d; }
.ev-banner.error { border-color: #f0a8a0; background: #fdf3f2; color: #b42318; }
.ev-hero .stat-card { display: flex; flex-direction: column; gap: 6px; }
.ev-card-note { font-size: 12px; color: var(--muted); line-height: 1.5; }
.ev-rule-text { font-size: 15px; line-height: 1.5; color: #173c32; }
.ev-score-81 { color: #1f6feb; }
.ev-score-73 { color: #b45309; }
.ev-card {
  background: #fff; border: 1px solid var(--border); border-radius: 10px;
  padding: 16px; margin: 14px 0;
}
.ev-card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.ev-card-head h3 { margin: 0; font-size: 16px; }
.ev-badges { display: flex; gap: 6px; flex-wrap: wrap; }
.ev-muted { color: var(--muted); font-size: 12px; }
.ev-tag {
  display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px;
  border: 1px solid var(--border); background: #f1f5f9; color: #334155; white-space: nowrap;
}
.ev-tag.cat { background: #e8f0fe; border-color: #c3d7fb; color: #1f4fb0; font-weight: 600; }
.ev-tag.ok { background: #e9f7ef; border-color: #b7e0c6; color: #166534; }
.ev-tag.warn { background: #fef3e2; border-color: #f3d3a3; color: #92400e; }
.ev-tag.muted { background: #f1f5f9; color: #64748b; }
.ev-link-table tr.selected, .data-table tr.selected { background: #eef4ff; }
.ev-link-code { font-weight: 700; font-size: 13px; }
.btn.small { padding: 4px 10px; font-size: 12px; }
.ev-replay-top { display: flex; gap: 24px; align-items: stretch; flex-wrap: wrap; margin-bottom: 12px; }
.ev-score-block {
  min-width: 220px; border: 1px solid #c3d7fb; background: #f5f9ff; border-radius: 10px;
  padding: 14px 18px; display: flex; flex-direction: column; justify-content: center;
}
.ev-score-label { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
.ev-big-score { font-size: 44px; line-height: 1; font-weight: 800; }
.ev-score-unit { font-size: 14px; color: var(--muted); margin-left: 6px; }
.ev-meta-grid {
  flex: 1; min-width: 280px; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 18px; margin: 0;
}
.ev-meta-grid.compact { margin-bottom: 8px; }
.ev-meta-grid dt { font-size: 12px; color: var(--muted); }
.ev-meta-grid dd { margin: 2px 0 0; font-size: 13px; font-weight: 600; word-break: break-all; }
.ev-recompute {
  display: flex; gap: 12px; align-items: flex-start; background: #fff8ec; border: 1px solid #f0d9ad;
  border-radius: 8px; padding: 10px 12px; font-size: 13px; color: #7c4a12; margin-bottom: 14px; line-height: 1.6;
}
.ev-recompute-score { font-weight: 800; white-space: nowrap; color: #b45309; }
.ev-grid-2 { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.ev-workflow { margin-top: 4px; }
.ev-subhead { font-size: 14px; margin: 14px 0 8px; padding-left: 8px; border-left: 3px solid var(--brand); }
.ev-citation { border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 12px; background: #fcfdff; }
.ev-citation-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.ev-sentence {
  font-size: 15px; line-height: 2; margin: 0 0 10px; padding: 10px 12px;
  background: #f8fafc; border-radius: 8px; border: 1px dashed var(--border);
}
.ev-sentence :deep(mark.ev-hit), .ev-sentence-inline :deep(mark.ev-hit) {
  background: #ffe08a; color: #7c2d12; padding: 0 3px; border-radius: 3px; font-weight: 700;
}
.ev-sentence-inline { font-size: 13px; line-height: 1.8; }
.ev-hit-table tfoot td { background: #f1f5f9; font-size: 12px; }
.ev-vocab-scroll { max-height: 320px; overflow: auto; }
.ev-proof { border: 1px solid var(--border); border-radius: 8px; padding: 12px; background: #fbfcfe; }
.ev-proof-row { display: flex; gap: 8px; align-items: baseline; font-size: 13px; padding: 3px 0; flex-wrap: wrap; }
.ev-dot { font-size: 10px; }
.ev-dot.ok { color: #16a34a; }
.ev-proof-label { font-weight: 600; min-width: 130px; }
.ev-packets { display: flex; gap: 10px; flex-wrap: wrap; margin: 10px 0; }
.ev-packet {
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; font-size: 13px;
  background: #f8fafc; display: flex; flex-direction: column; gap: 2px; min-width: 180px;
}
.ev-packet.received { border-color: #b7e0c6; background: #eefaf3; }
.ev-packet em { font-style: normal; font-size: 12px; color: var(--muted); }
.ev-packet-icon { font-size: 15px; font-weight: 800; color: #94a3b8; }
.ev-packet.received .ev-packet-icon { color: #16a34a; }
.ev-missing {
  background: #fdf3f2; border: 1px solid #f0a8a0; color: #b42318; border-radius: 8px;
  padding: 10px 12px; font-size: 13px; line-height: 1.7; margin: 8px 0;
}
.ev-complete {
  background: #eefaf3; border: 1px solid #b7e0c6; color: #166534; border-radius: 8px;
  padding: 10px 12px; font-size: 13px; margin: 8px 0;
}
.ev-claim-line { margin: 8px 0; }
.ev-action-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px; }
.ev-timeline { list-style: none; margin: 0; padding: 0; max-height: 260px; overflow: auto; }
.ev-timeline li {
  display: grid; grid-template-columns: 170px 96px 1fr; gap: 10px; align-items: baseline;
  padding: 7px 4px; border-bottom: 1px solid #f0f2f5; font-size: 12.5px; line-height: 1.6;
}
.ev-timeline time { color: var(--muted); font-variant-numeric: tabular-nums; }
.ev-textarea, .ev-select {
  width: 100%; border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px;
  font-size: 13px; font-family: inherit; background: #fff; color: #1f2937; margin-top: 4px;
}
.ev-textarea { resize: vertical; line-height: 1.7; }
.ev-field { display: block; margin-bottom: 10px; font-size: 12px; color: var(--muted); }
.ev-field .ev-select { margin-top: 4px; }
.ev-inline-msg { font-size: 12.5px; color: #166534; background: #eefaf3; border-radius: 6px; padding: 8px 10px; margin: 10px 0 0; line-height: 1.6; }
.ev-vocab-row { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; background: #fcfdff; }
.ev-vocab-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.ev-vocab-progress { font-size: 12.5px; margin: 6px 0 0; }
.ev-predict-result, .ev-return-ok {
  margin-top: 12px; border-radius: 8px; padding: 12px; background: #f5f9ff; border: 1px solid #c3d7fb;
  font-size: 13px; line-height: 1.8;
}
.ev-return-ok { background: #eefaf3; border-color: #b7e0c6; }
.ev-predict-score-line { display: flex; align-items: baseline; gap: 6px; }
.ev-predict-score-line .ev-big-score { font-size: 34px; }
.ev-opinion { font-size: 13px; line-height: 1.7; background: #f8fafc; border-radius: 8px; padding: 10px; }
.ev-fragments { list-style: none; margin: 0 0 8px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.ev-fragments li { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; display: flex; flex-direction: column; gap: 4px; background: #fcfdff; }
@media (max-width: 1100px) {
  .ev-grid-2 { grid-template-columns: 1fr; }
  .ev-timeline li { grid-template-columns: 1fr; gap: 2px; }
}
</style>
