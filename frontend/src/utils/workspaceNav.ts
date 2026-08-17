import { loadTextValue } from '../storage'
import type { CouncilFlowData, GeneratedCardState, HistoryRecordDetail, IdeaToSpecData, ReleaseReviewData, ReviewCodeChangeData, SpecToTasksData, TaskToCodingPromptData, TechPlanData, TestChecklistData } from '../types'

export function buildCouncilTaskPlannerInput(data: CouncilFlowData): string {
  return [
    '# 议会裁决',
    data.judge.conclusion,
    '## 任务拆分建议',
    ...data.task_planner.mvp_tasks.map((task, index) => `${index + 1}. ${task}`),
    '## 推荐开发顺序',
    ...data.judge.recommended_order.map((step, index) => `${index + 1}. ${step}`),
  ]
    .filter(Boolean)
    .join('\n\n')
}





export function workflowGuideText(
  activeIdea: HistoryRecordDetail | null,
  ideaCard: GeneratedCardState<IdeaToSpecData>,
  councilCard: GeneratedCardState<CouncilFlowData>,
  techCard: GeneratedCardState<TechPlanData>,
  specCard: GeneratedCardState<SpecToTasksData>,
  taskCard: GeneratedCardState<TaskToCodingPromptData>,
  reviewCard: GeneratedCardState<ReviewCodeChangeData>,
  qaCard: GeneratedCardState<TestChecklistData>,
  releaseCard: GeneratedCardState<ReleaseReviewData>,
): string {
  if (!activeIdea) {
    return '先记录一个想法，再从想法工作台选定今天要推进的对象。'
  }
  if (!ideaCard.markdown.trim()) {
    return '从当前想法生成 PRD，或先发起一轮多人决策，听完角色意见再决定范围。'
  }
  if (!councilCard.markdown.trim()) {
    return '先发起一轮多人决策，把多角色判断收敛成最终裁决和下一步。'
  }
  if (!techCard.markdown.trim()) {
    return '基于当前 PRD 生成技术方案，先把页面、接口和状态变化整理清楚。'
  }
  if (!specCard.markdown.trim()) {
    return '从技术方案继续拆任务，把开发顺序切成可执行的小块。'
  }
  if (!taskCard.markdown.trim()) {
    return '选定一个任务生成编码提示词，进入本次编码会话。'
  }
  if (!reviewCard.markdown.trim()) {
    return '代码完成后先做审查，确认没有偏离任务范围。'
  }
  if (!qaCard.markdown.trim()) {
    return '补一份测试验收清单，确保这次交付可验证。'
  }
  if (!releaseCard.markdown.trim()) {
    return '做一次版本复盘，把下一步和关键结论整理出来。'
  }
  return '把复盘结论和关键决策沉淀到 Product Memory，形成下一次开发上下文。'
}



export type DeliveryPrimaryAction = { label: string; target: 'prompt' | 'review' | 'qa' | 'release' | 'done' }

export function deliveryPrimaryAction(
  taskCard: GeneratedCardState<TaskToCodingPromptData>,
  reviewCard: GeneratedCardState<ReviewCodeChangeData>,
  qaCard: GeneratedCardState<TestChecklistData>,
  releaseCard: GeneratedCardState<ReleaseReviewData>,
): DeliveryPrimaryAction {
  if (!taskCard.markdown.trim()) {
    return { label: '生成编码提示', target: 'prompt' }
  }
  if (!reviewCard.markdown.trim()) {
    return { label: '进入代码审查', target: 'review' }
  }
  if (!qaCard.markdown.trim()) {
    return { label: '生成测试清单', target: 'qa' }
  }
  if (!releaseCard.markdown.trim()) {
    return { label: '生成版本复盘', target: 'release' }
  }
  return { label: '查看执行与交付', target: 'done' }
}



export type WorkspaceView = 'ideas' | 'build' | 'execute' | 'finish' | 'history' | 'memory' | 'parliament' | 'settings' | 'delivery' | 'archive'
export type ArchiveTab = 'memory' | 'history' | 'delivery' | 'workflow'
export type LegacyWorkspaceView = 'ideas' | 'build' | 'execute' | 'finish'
export type IdeasStage = 'assets' | 'prd'
export type BuildStage = 'tech' | 'tasks'
export type ExecuteStage = 'prompt' | 'review'
export type FinishStage = 'qa' | 'release'

// Phase 4.1B 前端自动流程（想法 → PRD → 技术方案 → 任务拆解）。
// 用判别联合表示，避免 running/paused/failed 用多个 boolean 组合出矛盾态。
export type AutoPipelineStage = 'idea' | 'tech' | 'tasks'
export type AutoPipelineState =
  | { status: 'idle' }
  | { status: 'running'; stage: AutoPipelineStage; pauseRequested: boolean }
  | { status: 'paused'; nextStage: AutoPipelineStage }
  | { status: 'failed'; stage: AutoPipelineStage }
  | { status: 'completed' }

// 运行期协调信息：await 期间 React state 闭包会过期，故 pauseRequested / runId / interlocked 以 ref 为准。
// interlocked 是「手动路径互斥」的唯一真实来源：running/paused/failed 为 true，idle/completed 为 false。
// 用 ref 而非 React state，保证 start/pause/failed/exit 在同一 tick 内被手动 wrapper 立刻读到，杜绝绕过。
export type AutoPipelineRunRef = { runId: number; pauseRequested: boolean; interlocked: boolean }

// 阶段 → 运行中文案，供 UI 与状态机共用，保证文案单一来源。
export const AUTO_STAGE_RUNNING_LABEL: Record<AutoPipelineStage, string> = {
  idea: '正在生成 PRD',
  tech: '正在生成技术方案',
  tasks: '正在生成任务拆解',
}
export const AUTO_STAGE_FAILED_LABEL: Record<AutoPipelineStage, string> = {
  idea: 'PRD 生成失败',
  tech: '技术方案生成失败',
  tasks: '任务拆解生成失败',
}

export function isLegacyWorkspaceView(view: WorkspaceView): view is LegacyWorkspaceView {
  return view === 'ideas' || view === 'build' || view === 'execute' || view === 'finish'
}

function loadLegacyWorkspaceView(): LegacyWorkspaceView {
  const value = loadTextValue('ui.legacy_workspace_view', 'ideas')
  return value === 'ideas' || value === 'build' || value === 'execute' || value === 'finish' ? value : 'ideas'
}

export function loadArchiveTab(): ArchiveTab {
  const view = loadTextValue('ui.workspace_view', 'parliament')
  if (isLegacyWorkspaceView(view as WorkspaceView)) return 'workflow'
  if (view === 'history') return 'history'
  if (view === 'memory') return 'memory'
  if (view === 'delivery') return 'delivery'
  if (view === 'archive') {
    const tab = loadTextValue('ui.archive_tab', '')
    if (tab === 'memory' || tab === 'history' || tab === 'delivery' || tab === 'workflow') return tab
    return 'memory'
  }
  return 'history'
}

export function loadWorkspaceView(): WorkspaceView {
  const value = loadTextValue('ui.workspace_view', 'parliament')
  if (value === 'ideas' || value === 'build' || value === 'execute' || value === 'finish') return value
  if (value === 'archive' && loadArchiveTab() === 'workflow') return loadLegacyWorkspaceView()
  if (value === 'history' || value === 'memory' || value === 'delivery' || value === 'archive') return 'archive'
  if (value === 'parliament' || value === 'settings') return value
  return 'parliament'
}

export function loadBooleanFlag(key: string): boolean {
  return loadTextValue(key, 'false') === 'true'
}

export function workspaceViewLabel(view: WorkspaceView): string {
  switch (view) {
    case 'ideas':
      return '想法'
    case 'build':
      return '构建'
    case 'execute':
      return '执行'
    case 'finish':
      return '执行与交付'
    case 'history':
      return '历史'
    case 'memory':
      return '知识库'
    case 'parliament':
      return '圆桌'
    case 'settings':
      return '设置'
    case 'delivery':
      return '交付包'
    case 'archive':
      return '知识库'
  }
}

export type NextAction = {
  title: string
  description: string
  buttonLabel: string
  targetView: WorkspaceView
  targetStage?: string
}

export function getNextAction(
  activeIdea: HistoryRecordDetail | null,
  ideaCard: GeneratedCardState<IdeaToSpecData>,
  specCard: GeneratedCardState<SpecToTasksData>,
  taskCard: GeneratedCardState<TaskToCodingPromptData>,
  reviewCard: GeneratedCardState<ReviewCodeChangeData>,
  releaseCard: GeneratedCardState<ReleaseReviewData>,
  memoryItemCount: number,
): NextAction {
  if (!activeIdea && !ideaCard.markdown.trim()) {
    return { title: '先写下产品想法', description: '从一句模糊想法开始，生成第一版 PRD。', buttonLabel: '开始写想法', targetView: 'ideas', targetStage: 'assets' }
  }
  if (!ideaCard.markdown.trim()) {
    return { title: '把想法转成 PRD', description: '把当前想法收敛成可执行 PRD。', buttonLabel: '生成 PRD', targetView: 'ideas', targetStage: 'prd' }
  }
  if (!specCard.markdown.trim()) {
    return { title: '把 PRD 拆成可执行任务', description: '把产品说明切成有顺序的开发小块。', buttonLabel: '拆解任务', targetView: 'build', targetStage: 'tasks' }
  }
  if (!taskCard.markdown.trim()) {
    return { title: '生成编码提示词', description: '把任务转换成可以交给 AI 编码助手的上下文。', buttonLabel: '生成提示词', targetView: 'execute', targetStage: 'prompt' }
  }
  if (!reviewCard.markdown.trim()) {
    return { title: '做一次代码审查', description: '确认实现没有偏离任务范围。', buttonLabel: '进入审查', targetView: 'execute', targetStage: 'review' }
  }
  if (!releaseCard.markdown.trim()) {
    return { title: '做一次收尾复盘', description: '形成可沉淀的决策记录和下一步建议。', buttonLabel: '进入收尾', targetView: 'finish', targetStage: 'release' }
  }
  if (memoryItemCount === 0) {
    return { title: '沉淀到 Memory', description: '把本次有效决策变成长期上下文资产。', buttonLabel: '沉淀 Memory', targetView: 'memory' }
  }
  return { title: '继续当前阶段', description: '链路已有进展，继续推进或开始新想法。', buttonLabel: '查看主流程', targetView: 'ideas', targetStage: 'assets' }
}



export function stageLabel(
  view: WorkspaceView,
  ideasStage: IdeasStage,
  buildStage: BuildStage,
  executeStage: ExecuteStage,
  finishStage: FinishStage,
): string {
  if (view === 'ideas') {
    return ideasStage === 'assets' ? '想法工作台' : '想法转 PRD'
  }
  if (view === 'build') {
    return buildStage === 'tech' ? '技术方案' : '任务拆解'
  }
  if (view === 'execute') {
    return executeStage === 'prompt' ? '编码提示词' : '代码审查'
  }
  if (view === 'finish') {
    return finishStage === 'qa' ? '测试验收' : '版本复盘'
  }
  return view === 'history' ? '历史回填' : view === 'settings' ? '模型设置' : view === 'delivery' ? '交付包' : view === 'archive' ? '知识库' : '长期记忆'
}
