/** 复核证据联专用接口封装：回放、领取、分包送达、改稿、换版、新预测与退回。 */
import { request } from './client'

// 证据联返回结构较宽，页面按场景字段直接取用，这里统一用宽松类型。
export type EvPayload = Record<string, any>

async function parseError(response: Response): Promise<Error> {
  let detail = `接口返回 ${response.status}`
  try {
    const body = await response.json()
    detail = body.detail || body.message || detail
  } catch {
    // 非 JSON 错误体时保留状态码说明
  }
  return new Error(detail)
}

async function getJson<T = EvPayload>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

async function postJson<T = EvPayload>(path: string, body?: unknown): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body ?? {}),
  })
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

const chain = '/api/evidence-chain'

export const evidenceApi = {
  bootstrap: () => getJson(`${chain}/bootstrap`),
  resetScenario: () => postJson(`${chain}/scenario/reset`),
  replay: (linkCode: string, claimCode?: string) => {
    const query = claimCode ? `?claim_code=${encodeURIComponent(claimCode)}` : ''
    return getJson(`${chain}/links/${encodeURIComponent(linkCode)}/replay${query}`)
  },
  completeness: (linkCode: string) =>
    getJson(`${chain}/links/${encodeURIComponent(linkCode)}/completeness`),
  claim: (linkCode: string, analyst?: string, terminal?: string) =>
    postJson(`${chain}/links/${encodeURIComponent(linkCode)}/claim`, { analyst, terminal }),
  receivePacket: (linkCode: string, part: 'fragments' | 'score') =>
    postJson(`${chain}/links/${encodeURIComponent(linkCode)}/packets/receive`, { part }),
  reviseCase: (caseKey: string, body: Record<string, unknown>) =>
    postJson(`${chain}/cases/${encodeURIComponent(caseKey)}/revise`, body),
  switchVocab: (body: { to_version: string; batch_size?: number; interrupt?: boolean; reason?: string }) =>
    postJson(`${chain}/vocabularies/switch`, body),
  resumeSwitch: () => postJson(`${chain}/vocabularies/switch/resume`),
  returnBatch: (version: string, batchSize = 3) =>
    postJson(`${chain}/vocabularies/return-batch`, { version, batch_size: batchSize }),
  createPrediction: (body: Record<string, unknown>) => postJson(`${chain}/predictions`, body),
  reviewByLink: (linkCode: string) =>
    getJson(`${chain}/reviews/by-link/${encodeURIComponent(linkCode)}/detail`),
  returnReview: (reviewCode: string, reason: string, kind: string) =>
    postJson(`${chain}/reviews/${encodeURIComponent(reviewCode)}/return`, { reason, kind }),
}
