import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AGENT_PARLIAMENT_TIMEOUT_MS, agentParliamentRun } from './api'
import type { AgentParliamentData, AgentParliamentRequest } from './types'

function sseResponse(body: string): Response {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(body))
      controller.close()
    },
  })
  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

const baseRequest: AgentParliamentRequest = {
  input_kind: 'idea',
  input_text: '测试输入',
  contextual_memory: '',
  models: ['gpt'],
  debate_rounds: 1,
}

const finalPayload = {
  input_kind: 'idea',
  input_summary: '摘要',
  final_answer: '答案',
} as unknown as AgentParliamentData

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('parseSse via agentParliamentRun', () => {
  it('AP 仅在 180 秒超时，且不会沿用普通请求的 120 秒', async () => {
    vi.useFakeTimers()
    let aborted = false
    vi.stubGlobal('fetch', vi.fn((_input: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => {
        aborted = true
        reject(new DOMException('Aborted', 'AbortError'))
      })
    })))

    const result = agentParliamentRun(baseRequest).catch((error) => error)

    await vi.advanceTimersByTimeAsync(120_001)
    expect(aborted).toBe(false)

    await vi.advanceTimersByTimeAsync(AGENT_PARLIAMENT_TIMEOUT_MS - 120_000)
    expect(aborted).toBe(true)
    await expect(result).resolves.toMatchObject({ message: 'request_timeout' })
  })

  it('passes the caller AbortSignal to the AP request', async () => {
    const controller = new AbortController()
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(`event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`)))

    await agentParliamentRun(baseRequest, { signal: controller.signal })

    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/agent-parliament/run'),
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    )
  })

  it('cleans the caller AbortSignal listener after a successful AP response', async () => {
    const controller = new AbortController()
    const removeListener = vi.spyOn(controller.signal, 'removeEventListener')
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(`event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`)))

    await agentParliamentRun(baseRequest, { signal: controller.signal })

    expect(removeListener).toHaveBeenCalledWith('abort', expect.any(Function))
  })

  it('非回归：delta + final 仍正确驱动 onDelta 并 resolve', async () => {
    const sse =
      `event: delta\ndata: ${JSON.stringify({ chunk: 'a', accumulated: 'a' })}\n\n` +
      `event: delta\ndata: ${JSON.stringify({ chunk: 'b', accumulated: 'ab' })}\n\n` +
      `event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(sse)))

    const onDelta = vi.fn()
    const result = await agentParliamentRun(baseRequest, { onDelta })

    expect(result).toEqual(finalPayload)
    expect(onDelta).toHaveBeenCalled()
    expect(onDelta.mock.calls.at(-1)).toEqual(['ab', 'ab'])
  })

  it('命名事件透传：onEvent 按顺序收到 planner_done / critic_done，final 正常 resolve', async () => {
    const plannerPayload = { role: 'planner' }
    const criticPayload = { role: 'critic' }
    const sse =
      `event: planner_done\ndata: ${JSON.stringify(plannerPayload)}\n\n` +
      `event: critic_done\ndata: ${JSON.stringify(criticPayload)}\n\n` +
      `event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(sse)))

    const onEvent = vi.fn()
    const result = await agentParliamentRun(baseRequest, { onEvent })

    expect(onEvent.mock.calls).toEqual([
      ['planner_done', plannerPayload],
      ['critic_done', criticPayload],
    ])
    expect(result).toEqual(finalPayload)
  })

  it('heartbeat 和 stage 作为命名事件透传，且不影响 final', async () => {
    const heartbeat = { timestamp: '2026-07-12T00:00:05Z', elapsed_ms: 5000 }
    const stage = { name: 'problem_framing', label: '拆题', status: 'started', sequence: 1, round_number: 1 }
    const sse =
      `event: heartbeat\ndata: ${JSON.stringify(heartbeat)}\n\n` +
      `event: stage\ndata: ${JSON.stringify(stage)}\n\n` +
      `event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(sse)))

    const onEvent = vi.fn()
    await expect(agentParliamentRun(baseRequest, { onEvent })).resolves.toEqual(finalPayload)
    expect(onEvent.mock.calls).toEqual([
      ['heartbeat', heartbeat],
      ['stage', stage],
    ])
  })

  it('命名事件与 delta 混合时互不干扰', async () => {
    const plannerPayload = { role: 'planner' }
    const sse =
      `event: delta\ndata: ${JSON.stringify({ chunk: 'x', accumulated: 'x' })}\n\n` +
      `event: planner_done\ndata: ${JSON.stringify(plannerPayload)}\n\n` +
      `event: final\ndata: ${JSON.stringify(finalPayload)}\n\n`
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(sse)))

    const onDelta = vi.fn()
    const onEvent = vi.fn()
    const result = await agentParliamentRun(baseRequest, { onDelta, onEvent })

    expect(onEvent).toHaveBeenCalledWith('planner_done', plannerPayload)
    expect(onDelta).toHaveBeenCalledWith('x', 'x')
    expect(result).toEqual(finalPayload)
  })

  it('非回归：error 事件仍抛出，且之前的 onEvent 调用不影响抛出行为', async () => {
    const plannerPayload = { role: 'planner' }
    const sse =
      `event: planner_done\ndata: ${JSON.stringify(plannerPayload)}\n\n` +
      `event: critic_done\ndata: ${JSON.stringify({ role: 'critic' })}\n\n` +
      `event: error\ndata: ${JSON.stringify({ error: '生成失败' })}\n\n`
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse(sse)))

    const onEvent = vi.fn()
    await expect(agentParliamentRun(baseRequest, { onEvent })).rejects.toThrow('生成失败')
    expect(onEvent).toHaveBeenCalledTimes(2)
  })
})
