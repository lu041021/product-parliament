import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AgentParliamentPanel, type AgentParliamentPanelProps } from './AgentParliamentPanel'

function buildProps(overrides: Partial<AgentParliamentPanelProps> = {}): AgentParliamentPanelProps {
  return {
    apInputText: '',
    apInputKind: 'idea',
    apMode: 'standard',
    apModels: '',
    apContextualMemory: '',
    onApInputTextChange: vi.fn(),
    onApInputKindChange: vi.fn(),
    onApModeChange: vi.fn(),
    onApModelsChange: vi.fn(),
    onApContextualMemoryChange: vi.fn(),
    apStreamProgress: [],
    apCurrentStageLabel: '',
    apData: null,
    apLoading: false,
    apError: '',
    apCopyMessage: '',
    apRelayMessage: '',
    apHistoryMessage: '',
    onRegenerate: vi.fn(),
    onCancel: vi.fn(),
    onCopyFinalAnswer: vi.fn(),
    onSaveHistory: vi.fn(),
    onSaveToMemory: vi.fn(),
    onContinueWithAssumptions: vi.fn(),
    ...overrides,
  }
}

const result: AgentParliamentPanelProps['apData'] = {
  input_kind: 'idea',
  input_summary: '做一个需求整理工具',
  final_answer: '先验证核心用户流程。',
  final_score: { constraint_fit: 0, logic_consistency: 0, user_goal_fit: 0, risk_awareness: 0, executability: 0, total: 0 },
  positions: [
    { role: 'solver_conservative', model: 'model', summary: '先做最小流程', proposal: '复用现有 API', risks: [], confidence: 0.8 },
    { role: 'solver_ambitious', model: 'model', summary: '保留后续扩展空间', proposal: '复用现有 API 并预留扩展点', risks: [], confidence: 0.7 },
  ],
  conflicts: [],
  judge_reasoning: '需要明确目标用户。',
  rejected_alternatives: [],
  next_steps: ['输入想法', '复制提示词'],
  needs_more_information: ['谁是目标用户？'],
  verification: { passed: true, issues: [], missing_constraints: [], format_warnings: [], citation_gaps: [] },
  trace: { execution_mode: 'parliament', role_order: [], models: [], role_models: {}, role_providers: {}, per_role_latency: {}, prompt_versions: {}, debate_rounds: 1, latency_ms: 10, generated_at: '2026-07-17T00:00:00Z' },
  parliament_markdown: '# Codex Brief',
  next_action: '补充目标用户',
  history_record_id: 'history-1',
  codex_brief: '# Codex Brief\n\n## 四、核心需求\n- 先做最小流程',
  codex_prompt: '请在当前代码库中实现最小流程。',
  clarifying_questions: ['谁是目标用户？'],
  decision_status: 'needs_clarification',
  debate_trace: {
    planner: { problem_statement: '明确需求问题', suggested_approach: '先验证核心流程' },
    critic: { shared_blind_spots: ['尚未说明目标用户'], substantive_disagreement: true },
  },
  requirements: ['先做最小流程'],
  non_goals: ['暂不做复杂工作流'],
  user_scenarios: ['用户输入一句模糊想法'],
  acceptance_criteria: ['可以复制完整提示词'],
  constraints: ['复用现有 API'],
  tradeoffs: ['暂不引入新依赖'],
  open_questions: ['谁是目标用户？'],
}

describe('AgentParliamentPanel Codex Brief UI', () => {
  afterEach(cleanup)

  it('shows only the idea input and makes the four debate roles visible', () => {
    render(<AgentParliamentPanel {...buildProps()} />)

    expect(screen.getByPlaceholderText('输入要评估的产品、技术或任务问题……')).toBeInTheDocument()
    expect(screen.getByText('背景和约束')).toBeInTheDocument()
    expect(screen.getByTestId('ap-role-roster')).toBeInTheDocument()
    expect(screen.getByText('产品负责人')).toBeInTheDocument()
    expect(screen.getByText('用户代表')).toBeInTheDocument()
    expect(screen.getByText('技术负责人')).toBeInTheDocument()
    expect(screen.getByText('质疑者')).toBeInTheDocument()
    expect(screen.getByLabelText('需求类型')).toHaveValue('idea')
  })

  it('shows clarification questions and continues the same debate with an answer', () => {
    const onRegenerate = vi.fn()
    render(<AgentParliamentPanel {...buildProps({ onRegenerate, apData: result })} />)

    expect(screen.getByText('需要补充信息')).toBeInTheDocument()
    expect(screen.getByText('谁是目标用户？')).toBeInTheDocument()
    expect(screen.getByTestId('ap-role-viewpoints')).toBeInTheDocument()
    expect(screen.getByText('产品负责人')).toBeInTheDocument()
    expect(screen.getByText('用户代表')).toBeInTheDocument()
    expect(screen.getByText('技术负责人')).toBeInTheDocument()
    expect(screen.getByText('质疑者')).toBeInTheDocument()
    fireEvent.change(screen.getByPlaceholderText('回答待补充问题……'), { target: { value: '面向第一次做产品的个人开发者。' } })
    fireEvent.click(screen.getByRole('button', { name: '补充信息并继续辩论' }))
    expect(onRegenerate).toHaveBeenCalledWith('面向第一次做产品的个人开发者。')
  })

  it('shows only the four user-facing roles during streamed debate progress', () => {
    render(<AgentParliamentPanel {...buildProps({
      apCurrentStageLabel: '质疑者正在审查',
      apStreamProgress: [
        { role: 'planner', roundNumber: 1, payload: { problem_statement: '明确核心问题' } },
        { role: 'solver_conservative', roundNumber: 1, payload: { summary: '从用户场景出发' } },
        { role: 'solver_ambitious', roundNumber: 1, payload: { summary: '评估实现边界' } },
        { role: 'critic', roundNumber: 1, payload: { shared_blind_spots: ['缺少验收标准'] } },
        { role: 'judge', roundNumber: 1, payload: { final_answer: '综合结论' } },
      ],
    })} />)

    expect(screen.getByTestId('ap-progress-planner-r1')).toBeInTheDocument()
    expect(screen.getByTestId('ap-progress-solver_conservative-r1')).toBeInTheDocument()
    expect(screen.getByTestId('ap-progress-solver_ambitious-r1')).toBeInTheDocument()
    expect(screen.getByTestId('ap-progress-critic-r1')).toBeInTheDocument()
    expect(screen.queryByTestId('ap-progress-judge-r1')).not.toBeInTheDocument()
  })

  it('renders the brief and copies the final Codex prompt when ready', () => {
    const onCopyFinalAnswer = vi.fn()
    render(<AgentParliamentPanel {...buildProps({ onCopyFinalAnswer, apData: { ...result, decision_status: 'ready_for_codex', clarifying_questions: [] } })} />)

    expect(screen.getByTestId('ap-codex-brief')).toBeInTheDocument()
    expect(screen.queryByText('给 Codex 的最终提示词')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '确认并生成 Codex 提示词' }))
    expect(screen.getByText('给 Codex 的最终提示词')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '复制 Codex 提示词' }))
    expect(onCopyFinalAnswer).toHaveBeenCalledTimes(1)
  })
})
