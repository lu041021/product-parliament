import { useEffect, useMemo, useRef, useState } from 'react'
import { AgentParliamentPanel } from './components/AgentParliamentPanel'
import { renderArray } from './components/ArrayList'
import { CouncilFlowPanel } from './components/CouncilFlowPanel'
import { GeneratorCard } from './components/GeneratorCard'
import { HistoryPanel } from './components/HistoryPanel'
import { MarkdownOutput } from './components/MarkdownOutput'
import { ProductMemoryBox } from './components/ProductMemoryBox'
import { SidebarNav } from './components/SidebarNav'
import { TopStatusBar } from './components/TopStatusBar'
import { WorkflowSwitcher } from './components/WorkflowSwitcher'
import { WorkspaceShell } from './components/WorkspaceShell'
import { ContextRail, OverviewPayload } from './components/ContextRail'
import { SettingsPanel } from './components/SettingsPanel'
import { IdeaPanel } from './components/IdeaPanel'
import { TaskPanel } from './components/TaskPanel'
import {
  CurrentWorkPackage,
  NextStepPanel,
  ProjectHeader,
  StageRail,
  StreamOrMarkdown,
  WorkbenchChainSection,
  type StageItem,
} from './components/WorkbenchChrome'
import {
  buildDeliveryPackage,
  AGENT_PARLIAMENT_TIMEOUT_MS,
  agentParliamentRun,
  createIdeaAsset,
  generateFixPrompt,
  getApiBaseUrl,
  getHistoryRecord,

  ideaToSpec,
  prdToTechPlan,
  releaseReview,
  reviewCodeChange,
  specToTasks,
  taskToCodingPrompt,
  testChecklist,
  listProjects,
  createProject,
  readProjectRepository,
  updateProject,
  type IdeaToSpecRequest,
  type PrdToTechPlanRequest,
  type ReleaseReviewRequest,
  type ReviewCodeChangeRequest,
  type SpecToTasksRequest,
  type TaskToCodingPromptRequest,
  type TestChecklistRequest,
} from './api'
import type { Project, AgentParliamentData, AgentParliamentRequest } from './types'
import { loadTextValue, loadWorkPackage, saveTextValue, saveWorkPackage } from './storage'
import {
  type MemoryDraft,
} from './memoryHelpers'
import { useHistoryCollectionsState, type TaskStatusFilter } from './hooks/useHistoryCollectionsState'
import { useHistorySelectionState } from './hooks/useHistorySelectionState'
import { useHistoryRehydrationState } from './hooks/useHistoryRehydrationState'
import { useHistoryStatusActions } from './hooks/useHistoryStatusActions'
import { useHistoryMemoryActions } from './hooks/useHistoryMemoryActions'
import { useProductMemoryListState } from './hooks/useProductMemoryListState'
import { useProductMemoryEditorState } from './hooks/useProductMemoryEditorState'
import { useProductMemoryFeedbackState } from './hooks/useProductMemoryFeedbackState'
import { useProductMemoryWriteActions } from './hooks/useProductMemoryWriteActions'
import {
  historyRecordTypeLabel,
  extractHistoryEnvelope,
  historyMemoryStatusForRecord,
  historyMemoryRelationForRecord,
  productMemorySourceSummary,
  resolveReleaseReviewSourceRecordId,
} from './historyHelpers'
import { formatTimestamp, ideaAssetStatusLabel, normalizeTaskStatus } from './utils/workspaceDisplay'
import {
  copyText,
  joinNonEmptySections,
  messageFromError,
  normalizeText,
  toLines,
  uniqueStrings,
} from './utils/textFormatting'
import {
  createInitialCardState,
  createInputOnlyCardState,
  createRestoredCardState,
  formatSpecToTasksMarkdown,
  loadInitialMemory,
  persistDraft,
  runCardGeneration,
} from './utils/cardState'
import {
  buildAgentParliamentMemoryDraft,
  normalizeAgentParliamentDebateRounds,
  normalizeAgentParliamentInputKind,
  normalizeAgentParliamentResult,
  parseApModelsInput,
  type ApProgressEntry,
} from './utils/agentParliamentNormalize'
import {
  AUTO_STAGE_FAILED_LABEL,
  AUTO_STAGE_RUNNING_LABEL,
  buildCouncilTaskPlannerInput,
  deliveryPrimaryAction,
  getNextAction,
  isLegacyWorkspaceView,
  loadArchiveTab,
  loadBooleanFlag,
  loadWorkspaceView,
  stageLabel,
  type AutoPipelineRunRef,
  type AutoPipelineStage,
  type AutoPipelineState,
  type ArchiveTab,
  type BuildStage,
  type DeliveryPrimaryAction,
  type ExecuteStage,
  type FinishStage,
  type IdeasStage,
  type LegacyWorkspaceView,
  type WorkspaceView,
  workspaceViewLabel,
  workflowGuideText,
} from './utils/workspaceNav'
import type {
  CouncilFlowData,
  CouncilInputKind,
  DeliveryPackageData,
  FixPromptData,
  GeneratedCardState,
  IdeaAssetStatus,
  HistoryMemoryStatus,
  HistoryRecordDetail,
  IdeaToSpecData,
  ReleaseReviewData,
  ReviewCodeChangeData,
  SpecToTasksData,
  TaskToCodingPromptData,
  TechPlanData,
  TestChecklistData,
} from './types'

function App() {
  const fallbackMemory = loadInitialMemory()
  const healthUrl = `${getApiBaseUrl()}/health`

  const {
    memoryMessage,
    memoryWriteError,
    conflictWarning,
    conflictItems,
    setMemoryMessage,
    clearMemoryMessage,
    setMemoryWriteError,
    clearMemoryWriteError,
    showMemoryConflict,
    clearMemoryConflict,
  } = useProductMemoryFeedbackState()
  const [memoryCollapsed, setMemoryCollapsed] = useState(false)
  const {
    memoryEditorMode,
    memoryDraft,
    memoryAppendText,
    setMemoryDraft,
    setMemoryAppendText,
    resetMemoryEditor,
    enterCreateMode,
    enterEditModeFromItem,
  } = useProductMemoryEditorState()
  const [workspaceView, setWorkspaceView] = useState<WorkspaceView>(() => loadWorkspaceView())
  const [legacyWorkspaceView, setLegacyWorkspaceView] = useState<LegacyWorkspaceView>(() => {
    const restoredView = loadWorkspaceView()
    return isLegacyWorkspaceView(restoredView) ? restoredView : 'ideas'
  })
  const [ideasStage, setIdeasStage] = useState<IdeasStage>('assets')
  const [buildStage, setBuildStage] = useState<BuildStage>('tech')
  const [executeStage, setExecuteStage] = useState<ExecuteStage>('prompt')
  const [finishStage, setFinishStage] = useState<FinishStage>('qa')
  const [councilHistoryRestore, setCouncilHistoryRestore] = useState(false)
  const [archiveTab, setArchiveTab] = useState<ArchiveTab>(() => loadArchiveTab())
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => loadBooleanFlag('ui.sidebar_collapsed'))
  const [serviceStatus, setServiceStatus] = useState<'checking' | 'ok' | 'error'>('checking')
  const [shellMessage, setShellMessage] = useState('')
  const [selectedSpecTaskIndex, setSelectedSpecTaskIndex] = useState<number | null>(null)
  const [projects, setProjects] = useState<Project[]>([])
  const [currentProjectId, setCurrentProjectId] = useState<string | null>(() => loadTextValue('project.current_id', '') || null)
  const [creatingProject, setCreatingProject] = useState(false)

  const {
    memoryContext,
    memoryLoading,
    memoryError: memoryLoadError,
    memoryItems,
    memoryLookupItems,
    memoryLookupState,
    memoryFilters,
    selectedMemoryItemId,
    selectedMemoryItem,
    setMemoryContext,
    setMemoryFilter,
    clearSelectedMemoryItem,
    refreshMemory,
    selectMemoryItem,
    updateSelectedMemoryItem,
  } = useProductMemoryListState({
    currentProjectId,
    fallbackMemory,
    onSelectionInvalidated: resetMemoryEditor,
  })
  const memoryError = memoryLoadError || memoryWriteError
  const [newProjectName, setNewProjectName] = useState('')
  const [ideaMessage, setIdeaMessage] = useState('')
  const [ideaError, setIdeaError] = useState('')
  const [ideaSavePending, setIdeaSavePending] = useState(false)
  const [taskStatusFilter, setTaskStatusFilter] = useState<TaskStatusFilter>('')

  const {
    historyItems,
    historyStatus,
    historyError,
    historyTotal,
    historyHasMore,
    historyLoadingMore,
    ideaAssetItems,
    taskItems,
    setHistoryItems,
    setHistoryError,
    setIdeaAssetItems,
    setTaskItems,
    loadHistory,
    loadMoreHistory,
    loadIdeaAssets,
    loadTaskRecords,
  } = useHistoryCollectionsState({
    currentProjectId,
    taskStatusFilter,
    onIdeaLoadError: setIdeaError,
  })

  const ideaItems = useMemo(() => ideaAssetItems.filter((item) => item.status !== 'parked'), [ideaAssetItems])

  const {
    selectedHistoryId,
    setSelectedHistoryId,
    selectedIdeaId,
    setSelectedIdeaId,
    selectedIdeaDetail,
    setSelectedIdeaDetail,
    ideaDetailLoading,
    ideaDetailError,
    selectedTaskId,
    setSelectedTaskId,
    selectedTaskDetail,
    setSelectedTaskDetail,
    taskDetailLoading,
    taskDetailError,
    loadIdeaDetail,
    loadTaskDetail,
    selectIdea: handleIdeaSelect,
    selectTask: handleTaskSelect,
  } = useHistorySelectionState({ ideaItems, taskItems })

  const {
    statusPendingId,
    ideaStatusPendingId,
    updateTaskStatus,
    updateIdeaAssetStatus: handleIdeaStatusUpdate,
  } = useHistoryStatusActions({
    taskStatusFilter,
    selectedTaskId,
    selectedIdeaId,
    setHistoryError,
    setIdeaError,
    setIdeaMessage,
    setHistoryItems,
    setTaskItems,
    setIdeaAssetItems,
    setSelectedTaskDetail,
    setSelectedIdeaId,
    setSelectedIdeaDetail,
    loadHistory,
    loadIdeaAssets,
  })

  const [ideaCard, setIdeaCard] = useState<GeneratedCardState<IdeaToSpecData>>(() => createInitialCardState('idea'))
  const ideaAbortRef = useRef<AbortController | null>(null)
  const techAbortRef = useRef<AbortController | null>(null)
  // Phase 4.1B 自动流程状态 + 运行期协调 ref（不持久化，刷新即丢失）。
  const [autoPipeline, setAutoPipeline] = useState<AutoPipelineState>({ status: 'idle' })
  const autoRunRef = useRef<AutoPipelineRunRef>({ runId: 0, pauseRequested: false, interlocked: false })
  const [councilCard, setCouncilCard] = useState<GeneratedCardState<CouncilFlowData>>(() => createInitialCardState('council'))
  const [councilSourceKind, setCouncilSourceKind] = useState<CouncilInputKind>(() => {
    const value = loadTextValue('council.source_kind', 'idea')
    return value === 'prd' || value === 'tech_plan' || value === 'task' ? value : 'idea'
  })
  const [techCard, setTechCard] = useState<GeneratedCardState<TechPlanData>>(() => createInitialCardState('tech'))
  const [specCard, setSpecCard] = useState<GeneratedCardState<SpecToTasksData>>(() => createInitialCardState('spec'))
  const [taskCard, setTaskCard] = useState<GeneratedCardState<TaskToCodingPromptData>>(() => createInitialCardState('task'))
  const [reviewCard, setReviewCard] = useState<GeneratedCardState<ReviewCodeChangeData>>(() => createInitialCardState('review'))
  const [qaCard, setQaCard] = useState<GeneratedCardState<TestChecklistData>>(() => createInitialCardState('qa'))
  const [releaseCard, setReleaseCard] = useState<GeneratedCardState<ReleaseReviewData>>(() => createInitialCardState('release'))
  const [fixPromptData, setFixPromptData] = useState<FixPromptData | null>(null)
  const [fixPromptLoading, setFixPromptLoading] = useState(false)
  const [fixPromptError, setFixPromptError] = useState('')
  const [deliveryPackage, setDeliveryPackage] = useState<DeliveryPackageData | null>(null)
  const [deliveryPackageLoading, setDeliveryPackageLoading] = useState(false)

  const [apInputKind, setApInputKind] = useState<'idea' | 'prd' | 'tech_plan' | 'task'>('idea')
  const [apInputText, setApInputText] = useState('')
  const [apContextualMemory, setApContextualMemory] = useState('')
  const [apModels, setApModels] = useState('')
  const [apMode, setApMode] = useState<'fast' | 'standard' | 'risk'>('standard')
  const [apParentRecordId, setApParentRecordId] = useState<string | null>(null)
  const [apLoading, setApLoading] = useState(false)
  const apAbortRef = useRef<AbortController | null>(null)
  const apRunIdRef = useRef(0)
  const [apError, setApError] = useState('')
  const [apData, setApData] = useState<AgentParliamentData | null>(null)
  const [apCopyMessage, setApCopyMessage] = useState('')
  const [apHistoryMessage, setApHistoryMessage] = useState('')
  const [apRelayMessage, setApRelayMessage] = useState('')
  const [techRelayMessage, setTechRelayMessage] = useState('')
  const [tasksRelayMessage, setTasksRelayMessage] = useState('')
  const [releaseRelayMessage, setReleaseRelayMessage] = useState('')
  const [apStreamProgress, setApStreamProgress] = useState<ApProgressEntry[]>([])
  const [apCurrentStageLabel, setApCurrentStageLabel] = useState('')

  const [ideaDraftTitle, setIdeaDraftTitle] = useState(() => loadTextValue('idea.asset_title', ''))
  const [ideaDraftDescription, setIdeaDraftDescription] = useState(() => loadTextValue('idea.asset_description', ''))
  const [taskRelatedFiles, setTaskRelatedFiles] = useState(() => loadTextValue('task.related_files', ''))
  const [reviewOriginalTask, setReviewOriginalTask] = useState(() => loadTextValue('review.original_task', ''))
  const [reviewAcceptanceCriteria, setReviewAcceptanceCriteria] = useState(() => loadTextValue('review.acceptance_criteria', ''))
  const [reviewDiff, setReviewDiff] = useState(() => loadTextValue('review.diff_or_code', ''))
  const [reviewDiffSource, setReviewDiffSource] = useState<'manual_paste' | 'local_git'>('manual_paste')
  const [reviewDiffSourceRef, setReviewDiffSourceRef] = useState('')
  const [repositoryReadPending, setRepositoryReadPending] = useState(false)
  const [repositoryReadError, setRepositoryReadError] = useState('')

  const [qaFeatureName, setQaFeatureName] = useState(() => loadTextValue('qa.feature_name', ''))
  const [qaPrd, setQaPrd] = useState(() => loadTextValue('qa.prd', ''))
  const [qaTasks, setQaTasks] = useState(() => loadTextValue('qa.tasks', ''))
  const [qaChangeSummary, setQaChangeSummary] = useState(() => loadTextValue('qa.change_summary', ''))

  const [releaseFeatureName, setReleaseFeatureName] = useState(() => loadTextValue('release.feature_name', ''))
  const [releaseCompletedWork, setReleaseCompletedWork] = useState(() => loadTextValue('release.completed_work', ''))
  const [releasePendingWork, setReleasePendingWork] = useState(() => loadTextValue('release.pending_work', ''))
  const [releaseKnownIssues, setReleaseKnownIssues] = useState(() => loadTextValue('release.known_issues', ''))
  const [releaseNextSuggestions, setReleaseNextSuggestions] = useState(() => loadTextValue('release.next_suggestions', ''))
  const [releaseQaChecklist, setReleaseQaChecklist] = useState(() => loadTextValue('release.qa_checklist', ''))
  const [releaseReviewSummary, setReleaseReviewSummary] = useState(() => loadTextValue('release.review_summary', ''))

  const pendingRestoredApModelsRef = useRef<string | null>(null)
  const debouncedFieldsRef = useRef({
    ideaDraftTitle,
    ideaDraftDescription,
    taskRelatedFiles,
    reviewOriginalTask,
    reviewAcceptanceCriteria,
    reviewDiff,
    qaFeatureName,
    qaPrd,
    qaTasks,
    qaChangeSummary,
    releaseFeatureName,
    releaseCompletedWork,
    releasePendingWork,
    releaseKnownIssues,
    releaseNextSuggestions,
    releaseQaChecklist,
    releaseReviewSummary,
  })

  const historyTitleById = useMemo(
    () =>
      historyItems.reduce<Record<string, string>>((accumulator, item) => {
        accumulator[item.id] = item.title
        return accumulator
      }, {}),
    [historyItems],
  )

  const workflowGuide = workflowGuideText(
    selectedIdeaDetail,
    ideaCard,
    councilCard,
    techCard,
    specCard,
    taskCard,
    reviewCard,
    qaCard,
    releaseCard,
  )
  const currentPhaseLabel = workspaceViewLabel(workspaceView)
  const currentStageLabel = stageLabel(workspaceView, ideasStage, buildStage, executeStage, finishStage)
  const stageItems: StageItem[] = useMemo(() => [
    { label: '想法', done: !!selectedIdeaDetail, active: workspaceView === 'ideas' && ideasStage === 'assets' },
    { label: 'PRD', done: !!ideaCard.markdown.trim(), active: workspaceView === 'ideas' && ideasStage === 'prd' },
    { label: '技术方案', done: !!techCard.markdown.trim(), active: workspaceView === 'build' && buildStage === 'tech' },
    { label: '任务', done: !!specCard.markdown.trim(), active: workspaceView === 'build' && buildStage === 'tasks' },
    { label: '编码提示词', done: !!taskCard.markdown.trim(), active: workspaceView === 'execute' && executeStage === 'prompt' },
    { label: '审查', done: !!reviewCard.markdown.trim(), active: workspaceView === 'execute' && executeStage === 'review' },
    { label: '复盘', done: !!releaseCard.markdown.trim(), active: workspaceView === 'finish' },
    { label: '知识库', done: memoryItems.length > 0, active: workspaceView === 'memory' },
  ], [selectedIdeaDetail, ideaCard.markdown, techCard.markdown, specCard.markdown, taskCard.markdown, reviewCard.markdown, releaseCard.markdown, memoryItems.length, workspaceView, ideasStage, buildStage, executeStage])

  const nextStep = useMemo(
    () => getNextAction(selectedIdeaDetail, ideaCard, specCard, taskCard, reviewCard, releaseCard, memoryItems.length),
    [selectedIdeaDetail, ideaCard, specCard, taskCard, reviewCard, releaseCard, memoryItems.length],
  )

  const activeObjectLabel =
    workspaceView === 'ideas'
      ? selectedIdeaDetail
        ? '当前活跃想法'
        : ideaCard.markdown.trim()
          ? '当前活跃 PRD'
          : '当前活跃对象'
      : selectedTaskDetail
        ? '当前活跃任务'
        : selectedIdeaDetail
          ? '当前活跃想法'
          : ideaCard.markdown.trim()
            ? '当前活跃 PRD'
            : '当前活跃对象'
  const activeObjectTitle =
    (workspaceView === 'ideas' ? selectedIdeaDetail?.title : selectedTaskDetail?.title || selectedIdeaDetail?.title) ||
    ideaCard.data?.prd_markdown?.split('\n')[0]?.replace(/^#\s*/, '') ||
    '还没有选定对象'
  const activeObjectMeta =
    workspaceView === 'ideas'
      ? selectedIdeaDetail
        ? `${ideaAssetStatusLabel(selectedIdeaDetail.status as IdeaAssetStatus)} · ${formatTimestamp(selectedIdeaDetail.updated_at)}`
        : currentStageLabel
      : selectedTaskDetail
        ? `${normalizeTaskStatus(selectedTaskDetail.status)} · ${formatTimestamp(selectedTaskDetail.updated_at)}`
        : selectedIdeaDetail
          ? `${ideaAssetStatusLabel(selectedIdeaDetail.status as IdeaAssetStatus)} · ${formatTimestamp(selectedIdeaDetail.updated_at)}`
          : currentStageLabel
  const currentNextAction =
    (workspaceView === 'ideas' && ideasStage === 'prd' ? ideaCard.nextAction : '') ||
    (workspaceView === 'build' && buildStage === 'tech' ? techCard.nextAction : '') ||
    (workspaceView === 'build' && buildStage === 'tasks' ? specCard.nextAction : '') ||
    (workspaceView === 'execute' && executeStage === 'prompt' ? taskCard.nextAction : '') ||
    (workspaceView === 'execute' && executeStage === 'review' ? reviewCard.nextAction : '') ||
    (workspaceView === 'finish' && finishStage === 'qa' ? qaCard.nextAction : '') ||
    (workspaceView === 'finish' && finishStage === 'release' ? releaseCard.nextAction : '') ||
    workflowGuide

  const overviewPayload: OverviewPayload = (() => {
    if (workspaceView === 'parliament' && apData) {
      return {
        kind: 'parliament',
        finalAnswer: apData.final_answer,
        rounds: apData.trace.debate_rounds,
        disagreement: apData.debate_trace?.critic?.substantive_disagreement ?? undefined,
        sycophancy: apData.debate_trace?.critic?.sycophancy_flag ?? undefined,
        latencyMs: apData.trace.latency_ms,
      } satisfies OverviewPayload
    }
    if ((workspaceView === 'ideas' && ideasStage === 'prd') || workspaceView === 'ideas') {
      if (ideaCard.data) {
        const d = ideaCard.data
        return {
          kind: 'brief',
          title: d.prd_markdown.split('\n').find((l) => l.trim())?.replace(/^#+\s*/, '') ?? '',
          mvpCount: d.mvp_scope.length,
          acCount: d.acceptance_criteria.length,
          riskCount: d.risks.length,
          nextAction: d.next_action,
        } satisfies OverviewPayload
      }
    }
    if (workspaceView === 'build' && buildStage === 'tasks') {
      if (specCard.data) {
        const d = specCard.data
        const idx = selectedSpecTaskIndex ?? 0
        const selectedTask = d.tasks[idx]
        return {
          kind: 'task',
          taskCount: d.tasks.length,
          selectedTitle: selectedTask?.title,
          selectedGoal: selectedTask?.goal,
          acCount: selectedTask?.acceptance_criteria.length ?? 0,
          nextAction: d.next_action,
        } satisfies OverviewPayload
      }
    }
    if (workspaceView === 'execute' && executeStage === 'prompt') {
      if (taskCard.data) {
        const d = taskCard.data
        return {
          kind: 'delivery',
          hasPrompt: !!d.coding_prompt,
          checklistCount: d.checklist.length,
          nextAction: d.next_action,
        } satisfies OverviewPayload
      }
    }
    if (workspaceView === 'execute' && executeStage === 'review') {
      if (reviewCard.data) {
        const d = reviewCard.data
        return {
          kind: 'review',
          passed: d.passed,
          conclusion: d.conclusion,
          mustFixCount: d.must_fix.length,
          suggestionCount: d.suggestions.length,
          nextAction: d.next_action,
        } satisfies OverviewPayload
      }
    }
    return { kind: 'generic' }
  })()

  const historyMemoryStatusById = useMemo(
    () =>
      historyItems.reduce<Partial<Record<string, HistoryMemoryStatus>>>((accumulator, item) => {
        const status = historyMemoryStatusForRecord(item, memoryLookupItems, memoryLookupState)
        if (status) {
          accumulator[item.id] = status
        }
        return accumulator
      }, {}),
    [historyItems, memoryLookupItems, memoryLookupState],
  )

  const historyMemoryRelationById = useMemo(
    () =>
      historyItems.reduce<Record<string, string>>((accumulator, item) => {
        const relation = historyMemoryRelationForRecord(item, memoryLookupItems, memoryLookupState)
        if (relation) {
          accumulator[item.id] = relation
        }
        return accumulator
      }, {}),
    [historyItems, memoryLookupItems, memoryLookupState],
  )

  const historyMemoryStatusNotice =
    memoryLookupState === 'error'
      ? 'Product Memory 关联状态刷新失败，历史卡片的沉淀标记待刷新。'
      : ''

  const recentHistoryItems = useMemo(
    () =>
      historyItems.slice(0, 6).map((item) => ({
        id: item.id,
        title: item.title,
        typeLabel: historyRecordTypeLabel(item.type),
        summary: item.summary,
        status: item.status,
        updatedAt: formatTimestamp(item.updated_at),
        memoryStatus: historyMemoryStatusById[item.id],
        memoryRelation: historyMemoryRelationById[item.id],
      })),
    [historyItems, historyMemoryStatusById, historyMemoryRelationById],
  )
  const recentMemoryItems = useMemo(() => memoryItems.slice(0, 6), [memoryItems])

  const generationMemoryUsage = useMemo(() => {
    if (workspaceView === 'parliament' && apData?.history_record_id) {
      return {
        usedMemoryIds: apData.used_memory_ids ?? [],
        omissions: apData.memory_omissions ?? [],
      }
    }
    const card = workspaceView === 'ideas' && ideasStage === 'prd'
      ? ideaCard
      : workspaceView === 'build' && buildStage === 'tech'
        ? techCard
        : workspaceView === 'build' && buildStage === 'tasks'
          ? specCard
          : workspaceView === 'execute' && executeStage === 'prompt'
            ? taskCard
            : workspaceView === 'execute' && executeStage === 'review'
              ? reviewCard
              : workspaceView === 'finish' && finishStage === 'qa'
                ? qaCard
                : workspaceView === 'finish' && finishStage === 'release'
                  ? releaseCard
                  : null
    if (!card?.historyRecordId) return undefined
    return { usedMemoryIds: card.usedMemoryIds, omissions: card.memoryOmissions }
  }, [
    workspaceView,
    ideasStage,
    buildStage,
    executeStage,
    finishStage,
    ideaCard,
    techCard,
    specCard,
    taskCard,
    reviewCard,
    qaCard,
    releaseCard,
    apData,
  ])

  const selectedMemorySourceSummary = useMemo(
    () => (selectedMemoryItem ? productMemorySourceSummary(selectedMemoryItem, historyTitleById) : ''),
    [selectedMemoryItem, historyTitleById],
  )
  useEffect(() => () => {
    apRunIdRef.current += 1
    apAbortRef.current?.abort()
    apAbortRef.current = null
  }, [])

  useEffect(() => {
    const restoredModels = pendingRestoredApModelsRef.current
    if (restoredModels === null) return
    // The panel's visual role sync emits blank models on its first mount.
    pendingRestoredApModelsRef.current = null
    setApModels(restoredModels)
  }, [apData])

  useEffect(() => {
    if (isLegacyWorkspaceView(workspaceView)) {
      setLegacyWorkspaceView(workspaceView)
      saveTextValue('ui.workspace_view', 'archive')
      saveTextValue('ui.archive_tab', 'workflow')
      saveTextValue('ui.legacy_workspace_view', workspaceView)
      return
    }

    saveTextValue('ui.workspace_view', workspaceView)
    if (workspaceView === 'archive') {
      saveTextValue('ui.archive_tab', archiveTab)
    }
  }, [archiveTab, workspaceView])

  useEffect(() => {
    saveTextValue('ui.sidebar_collapsed', sidebarCollapsed ? 'true' : 'false')
  }, [sidebarCollapsed])

  useEffect(() => {
    saveTextValue('project.current_id', currentProjectId ?? '')
  }, [currentProjectId])

  useEffect(() => {
    persistDraft('idea', ideaCard)
  }, [ideaCard])

  useEffect(() => {
    persistDraft('council', councilCard)
  }, [councilCard])

  useEffect(() => {
    persistDraft('tech', techCard)
  }, [techCard])

  useEffect(() => {
    persistDraft('spec', specCard)
  }, [specCard])

  useEffect(() => {
    persistDraft('task', taskCard)
  }, [taskCard])

  useEffect(() => {
    persistDraft('review', reviewCard)
  }, [reviewCard])

  useEffect(() => {
    persistDraft('qa', qaCard)
  }, [qaCard])

  useEffect(() => {
    persistDraft('release', releaseCard)
  }, [releaseCard])

  useEffect(() => {
    const id = setTimeout(() => {
      saveTextValue('idea.asset_title', ideaDraftTitle)
      saveTextValue('idea.asset_description', ideaDraftDescription)
    }, 300)
    return () => clearTimeout(id)
  }, [ideaDraftDescription, ideaDraftTitle])

  useEffect(() => {
    saveTextValue('council.source_kind', councilSourceKind)
  }, [councilSourceKind])

  useEffect(() => {
    const id = setTimeout(() => saveTextValue('task.related_files', taskRelatedFiles), 300)
    return () => clearTimeout(id)
  }, [taskRelatedFiles])

  useEffect(() => {
    const id = setTimeout(() => saveTextValue('review.original_task', reviewOriginalTask), 300)
    return () => clearTimeout(id)
  }, [reviewOriginalTask])

  useEffect(() => {
    const id = setTimeout(() => saveTextValue('review.acceptance_criteria', reviewAcceptanceCriteria), 300)
    return () => clearTimeout(id)
  }, [reviewAcceptanceCriteria])

  useEffect(() => {
    const id = setTimeout(() => saveTextValue('review.diff_or_code', reviewDiff), 300)
    return () => clearTimeout(id)
  }, [reviewDiff])

  useEffect(() => {
    const id = setTimeout(() => {
      saveTextValue('qa.feature_name', qaFeatureName)
      saveTextValue('qa.prd', qaPrd)
      saveTextValue('qa.tasks', qaTasks)
      saveTextValue('qa.change_summary', qaChangeSummary)
    }, 300)
    return () => clearTimeout(id)
  }, [qaFeatureName, qaPrd, qaTasks, qaChangeSummary])

  useEffect(() => {
    const id = setTimeout(() => {
      saveTextValue('release.feature_name', releaseFeatureName)
      saveTextValue('release.completed_work', releaseCompletedWork)
      saveTextValue('release.pending_work', releasePendingWork)
      saveTextValue('release.known_issues', releaseKnownIssues)
      saveTextValue('release.next_suggestions', releaseNextSuggestions)
      saveTextValue('release.qa_checklist', releaseQaChecklist)
      saveTextValue('release.review_summary', releaseReviewSummary)
    }, 300)
    return () => clearTimeout(id)
  }, [
    releaseFeatureName,
    releaseCompletedWork,
    releasePendingWork,
    releaseKnownIssues,
    releaseNextSuggestions,
    releaseQaChecklist,
    releaseReviewSummary,
  ])

  useEffect(() => {
    debouncedFieldsRef.current = {
      ideaDraftTitle,
      ideaDraftDescription,
      taskRelatedFiles,
      reviewOriginalTask,
      reviewAcceptanceCriteria,
      reviewDiff,
      qaFeatureName,
      qaPrd,
      qaTasks,
      qaChangeSummary,
      releaseFeatureName,
      releaseCompletedWork,
      releasePendingWork,
      releaseKnownIssues,
      releaseNextSuggestions,
      releaseQaChecklist,
      releaseReviewSummary,
    }
  }, [ideaDraftTitle, ideaDraftDescription, taskRelatedFiles, reviewOriginalTask, reviewAcceptanceCriteria, reviewDiff, qaFeatureName, qaPrd, qaTasks, qaChangeSummary, releaseFeatureName, releaseCompletedWork, releasePendingWork, releaseKnownIssues, releaseNextSuggestions, releaseQaChecklist, releaseReviewSummary])

  useEffect(() => {
    function flushDebouncedFields() {
      const f = debouncedFieldsRef.current
      saveTextValue('idea.asset_title', f.ideaDraftTitle)
      saveTextValue('idea.asset_description', f.ideaDraftDescription)
      saveTextValue('task.related_files', f.taskRelatedFiles)
      saveTextValue('review.original_task', f.reviewOriginalTask)
      saveTextValue('review.acceptance_criteria', f.reviewAcceptanceCriteria)
      saveTextValue('review.diff_or_code', f.reviewDiff)
      saveTextValue('qa.feature_name', f.qaFeatureName)
      saveTextValue('qa.prd', f.qaPrd)
      saveTextValue('qa.tasks', f.qaTasks)
      saveTextValue('qa.change_summary', f.qaChangeSummary)
      saveTextValue('release.feature_name', f.releaseFeatureName)
      saveTextValue('release.completed_work', f.releaseCompletedWork)
      saveTextValue('release.pending_work', f.releasePendingWork)
      saveTextValue('release.known_issues', f.releaseKnownIssues)
      saveTextValue('release.next_suggestions', f.releaseNextSuggestions)
      saveTextValue('release.qa_checklist', f.releaseQaChecklist)
      saveTextValue('release.review_summary', f.releaseReviewSummary)
    }
    window.addEventListener('beforeunload', flushDebouncedFields)
    window.addEventListener('pagehide', flushDebouncedFields)
    const handleVisibility = () => { if (document.visibilityState === 'hidden') flushDebouncedFields() }
    document.addEventListener('visibilitychange', handleVisibility)
    return () => {
      window.removeEventListener('beforeunload', flushDebouncedFields)
      window.removeEventListener('pagehide', flushDebouncedFields)
      document.removeEventListener('visibilitychange', handleVisibility)
    }
  }, [])

  // 切换项目时从 WorkPackage 保守恢复当前主线（只补空，不覆盖已有内容）
  useEffect(() => {
    const wp = loadWorkPackage(currentProjectId)
    if (!wp.updatedAt) return
    if (!ideaCard.markdown.trim() && wp.prdMarkdown.trim()) {
      setIdeaCard((c) => ({ ...c, markdown: wp.prdMarkdown, status: 'success', input: c.input || wp.prdMarkdown }))
    }
    if (!techCard.markdown.trim() && wp.techPlanMarkdown.trim()) {
      setTechCard((c) => ({ ...c, markdown: wp.techPlanMarkdown, status: 'success', input: c.input || wp.techPlanMarkdown }))
    }
    if (!taskCard.input.trim() && wp.taskInput.trim()) {
      setTaskCard((c) => ({ ...c, input: wp.taskInput }))
    }
    if (!taskCard.markdown.trim() && wp.codingPrompt.trim()) {
      setTaskCard((c) => ({ ...c, markdown: wp.codingPrompt, status: 'success' }))
    }
    if (!reviewOriginalTask.trim() && wp.reviewOriginalTask.trim()) {
      setReviewOriginalTask(wp.reviewOriginalTask)
    }
    if (!reviewAcceptanceCriteria.trim() && wp.reviewAcceptanceCriteria.trim()) {
      setReviewAcceptanceCriteria(wp.reviewAcceptanceCriteria)
    }
    if (!reviewCard.markdown.trim() && wp.reviewConclusion.trim()) {
      setReviewCard((c) => ({ ...c, markdown: wp.reviewConclusion, status: 'success' }))
    }
    if (!releaseCard.markdown.trim() && wp.releaseMarkdown.trim()) {
      setReleaseCard((c) => ({ ...c, markdown: wp.releaseMarkdown, status: 'success' }))
    }
    if (!selectedTaskId && wp.taskId) {
      setSelectedTaskId(wp.taskId)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentProjectId])

  const handleTaskRefresh = () => {
    void loadHistory()
    void loadTaskRecords()
    if (selectedTaskId) {
      void loadTaskDetail(selectedTaskId)
    }
  }


  useEffect(() => {
    void loadProjects()
  }, [])

  useEffect(() => {
    let cancelled = false

    async function checkHealth() {
      try {
        const response = await fetch(healthUrl)
        if (!cancelled) {
          setServiceStatus(response.ok ? 'ok' : 'error')
        }
      } catch {
        if (!cancelled) {
          setServiceStatus('error')
        }
      }
    }

    void checkHealth()

    return () => {
      cancelled = true
    }
  }, [healthUrl])

  const selectMemoryItemAndSync = async (itemId: string) => {
    const item = await selectMemoryItem(itemId)
    if (item) {
      enterEditModeFromItem(item)
    }
    return item
  }

  const handleMemoryCreateNew = () => {
    clearSelectedMemoryItem()
    enterCreateMode()
    clearMemoryMessage()
  }

  const {
    memorySavePending,
    setMemorySavePending,
    mergeSelectedIds,
    mergeTitle,
    mergeCategory,
    toggleMergeSelection,
    setMergeTitle,
    setMergeCategory,
    handleMemorySave,
    handleMemoryAppend,
    handleMemoryArchive,
    handleMemoryMarkStale,
    handleMemoryDelete,
    handleMemoryMerge,
    handleReleaseReviewMemoryAppend: handleReleaseReviewMemoryAppendInner,
  } = useProductMemoryWriteActions({
    currentProjectId,
    selectedMemoryItemId,
    selectedMemoryItem,
    memoryLookupItems,
    memoryEditorMode,
    memoryDraft,
    memoryAppendText,
    setMemoryMessage,
    clearMemoryMessage,
    clearMemoryWriteError,
    setMemoryWriteError,
    showMemoryConflict,
    clearMemoryConflict,
    refreshMemory,
    selectMemoryItemAndSync,
    updateSelectedMemoryItem,
    setMemoryAppendText,
    setMemoryDraft,
    resetEditor: handleMemoryCreateNew,
    loadHistory: () => void loadHistory(),
  })

  const handleReleaseReviewMemoryAppend = (content: string) => {
    const sourceRecordId = resolveReleaseReviewSourceRecordId(releaseFeatureName, releaseCard.data?.history_record_id)
    return handleReleaseReviewMemoryAppendInner(content, sourceRecordId)
  }

  const bringIdeaToPrd = (record: HistoryRecordDetail) => {
    setSelectedIdeaId(record.id)
    setSelectedIdeaDetail(record)
    setIdeaCard(createInputOnlyCardState(record.source_input || record.title))
    setIdeaMessage(`已把“${record.title}”带入想法转 PRD`)
    focusIdeasWorkspace('prd')
  }

  const bringPrdToTechPlan = (prd: string) => {
    // 仅当目标为空时自动承接，避免静默覆盖用户已有输入
    if (!techCard.markdown.trim()) {
      setTechCard(createInputOnlyCardState(prd))
    }
    saveWorkPackage(currentProjectId, { prdMarkdown: prd })
    setTechRelayMessage('PRD 已自动带入 · 多人决策输入已同步准备')
    focusBuildWorkspace('tech')
  }

  const bringInputToCouncil = (kind: CouncilInputKind, value: string) => {
    setCouncilSourceKind(kind)
    setCouncilCard(createInputOnlyCardState(value))
  }

  // 统一「送上圆桌」入口：把某阶段内容作为 AP 输入带入圆桌页。
  // 空内容不跳转（静默失败会让用户以为坏了），返回是否成功以便调用方决定禁用/提示。
  const bringInputToRoundtable = (kind: 'idea' | 'prd' | 'tech_plan' | 'task', value: string): boolean => {
    if (!value.trim()) {
      showApRelayMessage('当前阶段还没有可送上圆桌的内容')
      return false
    }
    setApRelayMessage('')
    setApInputKind(kind)
    setApInputText(value)
    setCouncilHistoryRestore(false)
    setWorkspaceView('parliament')
    return true
  }

  const bringCouncilToTaskPlanner = (data: CouncilFlowData) => {
    setSpecCard(createInputOnlyCardState(buildCouncilTaskPlannerInput(data)))
    focusBuildWorkspace('tasks')
  }

  const bringTechPlanToTaskPlanner = (technicalPlan: string) => {
    // 仅当目标为空时自动承接，避免静默覆盖用户已有输入
    if (!specCard.markdown.trim()) {
      setSpecCard(createInputOnlyCardState(technicalPlan))
    }
    saveWorkPackage(currentProjectId, { techPlanMarkdown: technicalPlan })
    setTasksRelayMessage('技术方案已自动带入任务拆解')
    focusBuildWorkspace('tasks')
  }

  const showApRelayMessage = (message: string) => {
    setApRelayMessage(message)
    window.setTimeout(() => setApRelayMessage(''), 2500)
  }

  const loadProjects = async () => {
    try {
      const response = await listProjects()
      setProjects(response.items)
    } catch {
      // ignore
    }
  }

  const handleCreateProject = async () => {
    const name = newProjectName.trim()
    if (!name) return
    try {
      const project = await createProject({ name })
      setProjects((prev) => [project, ...prev])
      setCurrentProjectId(project.id)
      setApParentRecordId(null)
    } catch {
      // ignore
    } finally {
      setCreatingProject(false)
      setNewProjectName('')
    }
  }

  const handleRepositoryPathSave = async (repositoryPath: string) => {
    if (!currentProjectId) return
    try {
      const project = await updateProject(currentProjectId, { repository_path: repositoryPath })
      setProjects((prev) => prev.map((item) => item.id === project.id ? project : item))
      setRepositoryReadError('')
    } catch (error) {
      setRepositoryReadError(messageFromError(error))
    }
  }

  const handleReadProjectRepository = async () => {
    if (!currentProjectId) return
    setRepositoryReadPending(true)
    setRepositoryReadError('')
    try {
      const snapshot = await readProjectRepository(currentProjectId)
      setReviewDiff(snapshot.diff)
      setReviewDiffSource('local_git')
      setReviewDiffSourceRef(`${snapshot.repository_path} @ ${snapshot.fetched_at}`)
      setShellMessage(`已读取 ${snapshot.branch} 的只读 diff`)
      focusExecuteWorkspace('review')
    } catch (error) {
      setRepositoryReadError(messageFromError(error))
    } finally {
      setRepositoryReadPending(false)
    }
  }

  const formatTaskForPrompt = (task: { title: string; goal: string; affected_files: string[]; acceptance_criteria: string[] }): string => {
    const lines = [`任务：${task.title}`, `目标：${task.goal}`]
    if (task.affected_files.length) lines.push(`涉及文件：${task.affected_files.join(', ')}`)
    if (task.acceptance_criteria.length) {
      lines.push('验收标准：')
      task.acceptance_criteria.forEach((c) => lines.push(`- ${c}`))
    }
    return lines.join('\n')
  }

  const handleIdeaPromote = async (recordId: string) => {
    setIdeaError('')
    const record = selectedIdeaDetail?.id === recordId ? selectedIdeaDetail : await loadIdeaDetail(recordId)
    if (!record) {
      return
    }
    bringIdeaToPrd(record)
  }

  const appendCouncilDecisionToMemory = async () => {
    if (!councilCard.data?.history_record_id) {
      return
    }
    await appendHistoryToMemory(councilCard.data.history_record_id)
  }

  const handleIdeaCreate = async () => {
    if (!ideaDraftTitle.trim() && !ideaDraftDescription.trim()) {
      setIdeaError('请至少填写想法标题或想法描述')
      return
    }

    setIdeaSavePending(true)
    setIdeaError('')
    try {
      const created = await createIdeaAsset({
        title: ideaDraftTitle,
        description: ideaDraftDescription,
        status: 'inbox',
        project_id: currentProjectId || undefined,
      })
      setIdeaMessage(`已保存想法“${created.title}”`)
      setIdeaDraftTitle('')
      setIdeaDraftDescription('')
      await loadHistory()
      await loadIdeaAssets()
      setSelectedIdeaId(created.id)
      await loadIdeaDetail(created.id)
    } catch (error) {
      setIdeaError(messageFromError(error))
    } finally {
      setIdeaSavePending(false)
    }
  }

  const focusIdeasWorkspace = (stage: IdeasStage) => {
    setWorkspaceView('ideas')
    setIdeasStage(stage)
  }

  const focusBuildWorkspace = (stage: BuildStage) => {
    setWorkspaceView('build')
    setBuildStage(stage)
  }

  const focusExecuteWorkspace = (stage: ExecuteStage) => {
    setWorkspaceView('execute')
    setExecuteStage(stage)
  }

  const focusFinishWorkspace = (stage: FinishStage) => {
    setWorkspaceView('finish')
    setFinishStage(stage)
  }

  const continueLastWorkspace = () => {
    if (!selectedIdeaDetail) {
      focusIdeasWorkspace('assets')
      return
    }
    if (!ideaCard.markdown.trim()) {
      focusIdeasWorkspace('prd')
      return
    }
    if (!techCard.markdown.trim()) {
      focusBuildWorkspace('tech')
      return
    }
    if (!specCard.markdown.trim()) {
      focusBuildWorkspace('tasks')
      return
    }
    if (!taskCard.markdown.trim()) {
      focusExecuteWorkspace('prompt')
      return
    }
    if (!reviewCard.markdown.trim()) {
      focusExecuteWorkspace('review')
      return
    }
    if (!qaCard.markdown.trim()) {
      focusFinishWorkspace('qa')
      return
    }
    if (!releaseCard.markdown.trim()) {
      focusFinishWorkspace('release')
      return
    }
    openArchiveView('memory')
  }

  const handleVerifyLocalShortcut = async () => {
    await copyText('npm.cmd run verify:local')
    setShellMessage('已复制 `npm.cmd run verify:local`')
  }

  const openArchiveView = (tab: Exclude<ArchiveTab, 'workflow'>) => {
    setArchiveTab(tab)
    setWorkspaceView('archive')
  }

  const openLegacyWorkflow = () => {
    setArchiveTab('workflow')
    setWorkspaceView(legacyWorkspaceView)
  }

  const openMemoryDraft = (draft: MemoryDraft) => {
    enterCreateMode(draft)
    openArchiveView('memory')
  }

  const handleOpenMemoryView = () => {
    openArchiveView('memory')
  }

  const handleOpenHistoryView = () => {
    openArchiveView('history')
  }

  const openPrefilledMemoryDraft = (draft: MemoryDraft, message: string) => {
    clearSelectedMemoryItem()
    enterCreateMode(draft)
    clearMemoryConflict()
    clearMemoryWriteError()
    setMemoryMessage(message)
    openArchiveView('memory')
  }

  const getRecordProductMemory = (record: HistoryRecordDetail) =>
    record.product_memory.trim() ? record.product_memory : ''

  const buildAgentParliamentHistoryRestore = (record: HistoryRecordDetail) => {
    const payload = extractHistoryEnvelope<Partial<AgentParliamentRequest>, Record<string, unknown>>(record)
    const request = payload.request
    const restored = normalizeAgentParliamentResult(record, request, payload.response)
    return {
      inputKind: normalizeAgentParliamentInputKind(request?.input_kind ?? restored.input_kind),
      inputText: normalizeText(request?.input_text) || record.source_input || restored.input_summary,
      contextualMemory: [
        normalizeText(request?.contextual_memory),
        ...(Array.isArray(request?.user_clarifications) ? request.user_clarifications.map((item) => normalizeText(item)) : []),
      ].filter(Boolean).join('\n\n'),
      models: uniqueStrings(
        Array.isArray(request?.models) && request.models.length ? request.models : restored.trace.models,
      ).join('\n'),
      debateRounds: normalizeAgentParliamentDebateRounds(request?.debate_rounds ?? restored.trace.debate_rounds),
      data: restored,
    }
  }

  const continueAgentParliamentFromHistory = async (recordId: string) => {
    try {
      const record = await getHistoryRecord(recordId)
      if (record.history_kind !== 'agent_parliament') {
        throw new Error('selected record is not an Agent Parliament record')
      }
      const restored = buildAgentParliamentHistoryRestore(record)
      setApInputKind(restored.inputKind)
      setApInputText(restored.inputText)
      setApContextualMemory([restored.contextualMemory, record.generated_markdown].filter(Boolean).join('\n\n'))
      setApModels(restored.models)
      setApParentRecordId(record.id)
      setApData(restored.data)
      setApError('')
      setWorkspaceView('parliament')
    } catch (error) {
      setHistoryError(messageFromError(error))
    }
  }

  const buildCouncilHistoryRestore = (record: HistoryRecordDetail) => {
    const payload = extractHistoryEnvelope<any, CouncilFlowData>(record)
    const request = payload.request as Record<string, string> | undefined
    const response = payload.response ?? null
    const inputKind = response?.input_kind ?? 'idea'
    return {
      inputKind,
      card: createRestoredCardState(
        request?.[inputKind] || record.source_input || '',
        record.generated_markdown,
        response?.next_action ?? '',
        response,
      ),
    }
  }

  const buildBuildStageHistoryRestore = (record: HistoryRecordDetail) => {
    if (record.type === 'idea') {
      const payload = extractHistoryEnvelope<IdeaToSpecRequest, IdeaToSpecData>(record)
      const request = payload.request
      const response = payload.response ?? null
      return {
        type: 'idea' as const,
        card: createRestoredCardState(
          request?.idea ?? record.source_input,
          record.generated_markdown,
          response?.next_action ?? '',
          response,
        ),
        relayMarkdown: record.generated_markdown,
      }
    }

    if (record.type === 'tech_plan') {
      const payload = extractHistoryEnvelope<PrdToTechPlanRequest, TechPlanData>(record)
      const request = payload.request
      const response = payload.response ?? null
      return {
        type: 'tech_plan' as const,
        card: createRestoredCardState(
          request?.prd ?? record.source_input,
          record.generated_markdown,
          response?.next_action ?? '',
          response,
        ),
        relayMarkdown: record.generated_markdown,
      }
    }

    const payload = extractHistoryEnvelope<SpecToTasksRequest, SpecToTasksData>(record)
    const request = payload.request
    const response = payload.response ?? null
    return {
      type: 'task' as const,
      card: createRestoredCardState(
        request?.prd ?? record.source_input,
        record.generated_markdown,
        response?.next_action ?? '',
        response,
      ),
    }
  }

  const buildExecuteHistoryRestore = (record: HistoryRecordDetail) => {
    if (record.type === 'coding_prompt') {
      const payload = extractHistoryEnvelope<TaskToCodingPromptRequest, TaskToCodingPromptData>(record)
      const request = payload.request
      const response = payload.response ?? null
      return {
        type: 'coding_prompt' as const,
        relatedFiles: request?.related_files?.join('\n') ?? '',
        card: createRestoredCardState(
          request?.task ?? record.source_input,
          record.generated_markdown,
          response?.next_action ?? '',
          response,
        ),
      }
    }

    const payload = extractHistoryEnvelope<ReviewCodeChangeRequest, ReviewCodeChangeData>(record)
    const request = payload.request
    const response = payload.response ?? null
    const acceptanceCriteria = request?.acceptance_criteria?.join('\n') ?? ''
    const changeSource = (record.structured_data as { change_source?: { kind?: string; ref?: string } }).change_source
    return {
      type: 'review' as const,
      originalTask: request?.original_task ?? '',
      acceptanceCriteria,
      diff: request?.diff_or_code ?? '',
      diffSource: changeSource?.kind === 'local_git' ? 'local_git' as const : 'manual_paste' as const,
      diffSourceRef: changeSource?.ref ?? '',
      card: createRestoredCardState(
        [request?.original_task, acceptanceCriteria, request?.diff_or_code].filter(Boolean).join('\n\n'),
        record.generated_markdown,
        response?.next_action ?? '',
        response,
      ),
    }
  }

  const buildQaHistoryRestore = (record: HistoryRecordDetail) => {
    const payload = extractHistoryEnvelope<TestChecklistRequest, TestChecklistData>(record)
    const request = payload.request
    const response = payload.response ?? null
    return {
      featureName: request?.feature_name ?? '',
      prd: request?.prd ?? '',
      tasks: request?.tasks ?? '',
      changeSummary: request?.change_summary ?? '',
      card: createRestoredCardState(
        joinNonEmptySections([
          request?.feature_name ?? '',
          request?.prd ?? '',
          request?.tasks ?? '',
          request?.change_summary ?? '',
        ]),
        record.generated_markdown,
        response?.next_action ?? '',
        response,
      ),
    }
  }

  const buildReleaseHistoryRestore = (record: HistoryRecordDetail) => {
    const payload = extractHistoryEnvelope<ReleaseReviewRequest, ReleaseReviewData>(record)
    const request = payload.request
    const response = payload.response ?? null
    return {
      featureName: request?.feature_name ?? '',
      completedWork: request?.completed_work ?? '',
      pendingWork: request?.pending_work ?? '',
      knownIssues: request?.known_issues ?? '',
      nextSuggestions: request?.next_suggestions ?? '',
      qaChecklist: request?.qa_checklist ?? '',
      reviewSummary: request?.review_summary ?? '',
      card: createRestoredCardState(
        joinNonEmptySections([
          request?.feature_name ?? '',
          request?.completed_work ?? '',
          request?.pending_work ?? '',
          request?.known_issues ?? '',
          request?.next_suggestions ?? '',
          request?.qa_checklist ?? '',
          request?.review_summary ?? '',
        ]),
        record.generated_markdown,
        response?.next_action ?? '',
        response,
      ),
    }
  }

  const applyHistoryRecord = (record: HistoryRecordDetail) => {
    // History refill must not retain an inline decision surface from a prior workspace.

    if (record.type === 'product_memory') {
      setMemoryContext(record.generated_markdown || record.source_input)
      setMemoryMessage('已从历史记录回填记忆上下文预览')
      return
    }

    if (record.type === 'idea_asset') {
      bringIdeaToPrd(record)
      return
    }

    const productMemory = getRecordProductMemory(record)

    if (record.type === 'product_decision') {
      if ((record.structured_data as Record<string, unknown>)?.kind === 'agent_parliament') {
        const restored = buildAgentParliamentHistoryRestore(record)
        setApInputKind(restored.inputKind)
        setApInputText(restored.inputText)
        setApContextualMemory(restored.contextualMemory)
        setApModels(restored.models)
        setApParentRecordId(null)
        setApLoading(false)
        setApError('')
        setApCopyMessage('')
        pendingRestoredApModelsRef.current = restored.models
        setApData(restored.data)
        setCouncilHistoryRestore(false)
        setWorkspaceView('parliament')
        if (productMemory) {
          setMemoryContext(productMemory)
        }
        setMemoryMessage('已回填多人决策结果，可继续带入任务拆解或沉淀到 Memory')
        return
      }

      if ((record.structured_data as Record<string, unknown>)?.kind === 'council_flow') {
        const restored = buildCouncilHistoryRestore(record)
        setCouncilSourceKind(restored.inputKind)
        setCouncilCard(restored.card)
        setCouncilHistoryRestore(true)
        setWorkspaceView('build')
        setBuildStage('tech')
        if (productMemory) {
          setMemoryContext(productMemory)
        }
        setMemoryMessage('已回填议会裁决，可继续沉淀或带入任务拆解')
        return
      }

      const payload = extractHistoryEnvelope<IdeaToSpecRequest, IdeaToSpecData>(record)
      if (payload.request?.idea) {
        setIdeaCard((current) => ({ ...current, input: payload.request?.idea ?? current.input }))
      }
      if (productMemory) {
        setMemoryContext(productMemory)
      }
      setMemoryMessage('已回填产品决策上下文，可选择沉淀到结构化 Memory')
      return
    }

    if (productMemory) {
      setMemoryContext(productMemory)
      setMemoryMessage('已同步该记录使用的项目背景汇总')
    }

    if (record.type === 'idea' || record.type === 'tech_plan' || record.type === 'task') {
      const restored = buildBuildStageHistoryRestore(record)
      if (restored.type === 'idea') {
        setIdeaCard(restored.card)
        bringPrdToTechPlan(restored.relayMarkdown)
        return
      }
      if (restored.type === 'tech_plan') {
        setTechCard(restored.card)
        bringTechPlanToTaskPlanner(restored.relayMarkdown)
        return
      }
      setSpecCard(restored.card)
      return
    }

    if (record.type === 'coding_prompt' || record.type === 'review') {
      const restored = buildExecuteHistoryRestore(record)
      if (restored.type === 'coding_prompt') {
        setTaskRelatedFiles(restored.relatedFiles)
        setTaskCard(restored.card)
        return
      }
      setReviewOriginalTask(restored.originalTask)
      setReviewAcceptanceCriteria(restored.acceptanceCriteria)
      setReviewDiff(restored.diff)
      setReviewDiffSource(restored.diffSource)
      setReviewDiffSourceRef(restored.diffSourceRef)
      setReviewCard(restored.card)
      return
    }

    if (record.type === 'test_checklist') {
      const restored = buildQaHistoryRestore(record)
      setQaFeatureName(restored.featureName)
      setQaPrd(restored.prd)
      setQaTasks(restored.tasks)
      setQaChangeSummary(restored.changeSummary)
      setQaCard(restored.card)
      return
    }

    if (record.type === 'release_review') {
      const restored = buildReleaseHistoryRestore(record)
      setReleaseFeatureName(restored.featureName)
      setReleaseCompletedWork(restored.completedWork)
      setReleasePendingWork(restored.pendingWork)
      setReleaseKnownIssues(restored.knownIssues)
      setReleaseNextSuggestions(restored.nextSuggestions)
      setReleaseQaChecklist(restored.qaChecklist)
      setReleaseReviewSummary(restored.reviewSummary)
      setReleaseCard(restored.card)
    }
  }

  const { refillFromHistory } = useHistoryRehydrationState({
    setSelectedHistoryId,
    setHistoryError,
    onApplyRecord: applyHistoryRecord,
  })

  const { appendHistoryToMemory } = useHistoryMemoryActions({
    historyItems,
    setMemorySavePending,
    setMemoryMessage,
    clearMemoryMessage,
    setMemoryWriteError,
    clearMemoryWriteError,
    setHistoryError,
    refreshMemory,
    selectMemoryItemAndSync,
    loadHistory: () => void loadHistory(),
  })

  const handleMemorySelect = (itemId: string) => {
    void selectMemoryItemAndSync(itemId)
  }

  // 参数化阶段 runner：接受显式 input，不读闭包 ideaCard.input。
  // 保留原有 loading/streamText/markdown/data/nextAction/error 更新（由 runCardGeneration 产生）。
  // 成功返回 PRD markdown，失败返回 null（runCardGeneration 吞错并写 status:'error'，此处以捕获产物判定成败）。
  // 不负责导航、不负责写下一阶段 input、不负责推进。
  const runIdeaToSpecWithInput = async (
    input: string,
    sourceRecordId: string | null = selectedIdeaId,
  ): Promise<{ markdown: string; historyRecordId: string | null } | null> => {
    const ctrl = new AbortController()
    ideaAbortRef.current = ctrl
    let produced: { markdown: string; historyRecordId: string | null } | null = null
    await runCardGeneration(
      setIdeaCard,
      (onDelta) => ideaToSpec(
        {
          idea: input,
          product_memory: memoryContext,
          project_id: currentProjectId || undefined,
          source_record_id: sourceRecordId || undefined,
          parent_record_id: sourceRecordId || undefined,
        },
        { onDelta, signal: ctrl.signal },
      ),
      (r) => ({
        input,
        markdown: r.prd_markdown,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => {
          produced = { markdown: r.prd_markdown, historyRecordId: r.history_record_id ?? null }
        },
        onLoadHistory: loadHistory,
      },
    )
    ideaAbortRef.current = null
    return produced
  }

  const runIdeaToSpec = async () => {
    // 手动路径互斥：自动流程 running/paused/failed 期间禁止手动生成（含键盘 Ctrl+Enter 直接调用）。
    // 读 ref 而非 state，杜绝同 tick 绕过；命中即静默返回，不发请求、不写 card、不清错误、不 handoff。
    if (autoRunRef.current.interlocked) return
    if (!ideaCard.input.trim()) {
      setIdeaCard((current) => ({ ...current, status: 'empty', error: '请先输入想法描述' }))
      return
    }
    const prd = await runIdeaToSpecWithInput(ideaCard.input)
    if (prd !== null) {
      bringInputToCouncil('prd', prd.markdown)
      bringPrdToTechPlan(prd.markdown)
    }
  }

  const cancelIdeaToSpec = () => {
    ideaAbortRef.current?.abort()
    ideaAbortRef.current = null
  }

  const runAgentParliament = async (contextOverride?: string) => {
    if (apAbortRef.current) return
    if (!apInputText.trim()) {
      setApError('请先输入内容')
      return
    }
    const parsed = parseApModelsInput(apModels)
    if (parsed.error) {
      setApError(parsed.error)
      return
    }
    const ctrl = new AbortController()
    const runId = apRunIdRef.current + 1
    apRunIdRef.current = runId
    apAbortRef.current = ctrl
    setApLoading(true)
    setApError('')
    setApHistoryMessage('')
    setApData(null)
    setApStreamProgress([])
    setApCurrentStageLabel('')
    const explicitContext = typeof contextOverride === 'string' ? contextOverride : undefined
    const contextualMemory = explicitContext ?? (apContextualMemory || memoryContext)
    const userClarifications = explicitContext
      ? [explicitContext]
      : (apParentRecordId && apContextualMemory.trim() ? [apContextualMemory.trim()] : undefined)
    try {
      const result = await agentParliamentRun({
        input_kind: apInputKind,
        input_text: apInputText,
        contextual_memory: contextualMemory,
        models: parsed.models,
        role_models: Object.keys(parsed.role_models).length > 0 ? parsed.role_models : undefined,
        role_providers: Object.keys(parsed.role_providers).length > 0 ? parsed.role_providers : undefined,
        debate_rounds: 1,
        project_id: currentProjectId || undefined,
        parent_record_id: apParentRecordId || undefined,
        user_clarifications: userClarifications,
        mode: apMode,
        codex_brief_mode: true,
      }, {
        signal: ctrl.signal,
        timeoutMs: AGENT_PARLIAMENT_TIMEOUT_MS,
        onEvent: (eventName, payload) => {
          if (apRunIdRef.current !== runId || ctrl.signal.aborted) return
          if (eventName === 'start' || eventName === 'heartbeat') return
          const data = payload as Record<string, unknown>
          if (eventName === 'stage') {
            const label = data.label
            if (typeof label === 'string') setApCurrentStageLabel(label)
            return
          }
          if (!eventName.endsWith('_done')) return
          const role = String(data.role ?? '')
          const roundNumber = Number(data.round_number ?? 1)
          setApStreamProgress((current) => [
            ...current,
            { eventType: eventName, role, roundNumber, payload: data },
          ])
        },
      })
      if (apRunIdRef.current !== runId || ctrl.signal.aborted) return
      setApData(result)
      setApParentRecordId(result.history_record_id || apParentRecordId || null)
      void loadHistory()
    } catch (error) {
      if (apRunIdRef.current !== runId) return
      setApCurrentStageLabel('')
      setApError(messageFromError(error))
    } finally {
      if (apRunIdRef.current === runId) {
        apAbortRef.current = null
        setApLoading(false)
      }
    }
  }

  const cancelAgentParliament = () => {
    const ctrl = apAbortRef.current
    if (!ctrl) return
    apRunIdRef.current += 1
    apAbortRef.current = null
    ctrl.abort(new Error('user_abort'))
    setApLoading(false)
    setApCurrentStageLabel('')
    setApError('已取消')
  }

  // 参数化阶段 runner：接受显式 input，不读闭包 techCard.input。行为与失败语义同 runIdeaToSpecWithInput。
  const runPrdToTechPlanWithInput = async (
    input: string,
    sourceRecordId: string | null = ideaCard.historyRecordId,
  ): Promise<{ markdown: string; historyRecordId: string | null } | null> => {
    const ctrl = new AbortController()
    techAbortRef.current = ctrl
    let produced: { markdown: string; historyRecordId: string | null } | null = null
    await runCardGeneration(
      setTechCard,
      (onDelta) => prdToTechPlan(
        {
          prd: input,
          product_memory: memoryContext,
          project_id: currentProjectId || undefined,
          source_record_id: sourceRecordId || undefined,
          parent_record_id: sourceRecordId || undefined,
        },
        { onDelta, signal: ctrl.signal },
      ),
      (r) => ({
        input,
        markdown: r.technical_plan_markdown,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => {
          produced = { markdown: r.technical_plan_markdown, historyRecordId: r.history_record_id ?? null }
        },
        onLoadHistory: loadHistory,
      },
    )
    techAbortRef.current = null
    return produced
  }

  const runPrdToTechPlan = async () => {
    if (autoRunRef.current.interlocked) return
    if (!techCard.input.trim()) {
      setTechCard((current) => ({ ...current, status: 'empty', error: '请先输入或回填 PRD' }))
      return
    }
    setTechRelayMessage('')
    const techPlan = await runPrdToTechPlanWithInput(techCard.input)
    if (techPlan !== null) {
      bringTechPlanToTaskPlanner(techPlan.markdown)
    }
  }

  const cancelPrdToTechPlan = () => {
    techAbortRef.current?.abort()
    techAbortRef.current = null
  }

  // 参数化阶段 runner：接受显式 input，不读闭包 specCard.input。行为与失败语义同上；无 abort（沿用现状，不扩大取消覆盖）。
  // 成功返回任务 markdown（结构化 tasks 仍写入 specCard.data，保留现有能力）。
  const runSpecToTasksWithInput = async (
    input: string,
    sourceRecordId: string | null = techCard.historyRecordId,
  ): Promise<{ markdown: string; historyRecordId: string | null } | null> => {
    let produced: { markdown: string; historyRecordId: string | null } | null = null
    await runCardGeneration(
      setSpecCard,
      (onDelta) => specToTasks(
        {
          prd: input,
          product_memory: memoryContext,
          project_id: currentProjectId || undefined,
          source_record_id: sourceRecordId || undefined,
          parent_record_id: sourceRecordId || undefined,
        },
        { onDelta },
      ),
      (r) => ({
        input,
        markdown: formatSpecToTasksMarkdown(r.tasks),
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => {
          produced = { markdown: formatSpecToTasksMarkdown(r.tasks), historyRecordId: r.history_record_id ?? null }
          void loadTaskRecords()
        },
        onLoadHistory: loadHistory,
      },
    )
    return produced
  }

  const runSpecToTasks = async () => {
    if (autoRunRef.current.interlocked) return
    if (!specCard.input.trim()) {
      setSpecCard((current) => ({ ...current, status: 'empty', error: '请先输入技术方案或 PRD' }))
      return
    }
    setTasksRelayMessage('')
    setSelectedSpecTaskIndex(null)
    await runSpecToTasksWithInput(specCard.input)
  }

  // ── Phase 4.1B 自动流程编排 ───────────────────────────────────────────────
  // 单一阶段执行：用显式 input 调对应参数化 runner，按返回值推进下一阶段。
  // 数据只经 runner 返回值传递，绝不 setCard 后再读 card state。
  // runId 用于判断 await 结束后本 run 是否仍然有效（被更晚的 start/continue/retry 取代则丢弃）。

  // 状态写入唯一入口：同步更新 React state 与 ref.interlocked，避免互斥来源分裂。
  // running/paused/failed → 锁；idle/completed → 解锁。ref 同 tick 生效，手动 wrapper 立即可见。
  const applyAutoPipeline = (next: AutoPipelineState) => {
    autoRunRef.current.interlocked =
      next.status === 'running' || next.status === 'paused' || next.status === 'failed'
    setAutoPipeline(next)
  }

  const runAutoStage = async (
    stage: AutoPipelineStage,
    input: string,
    runId: number,
    sourceRecordId: string | null = null,
  ) => {
    applyAutoPipeline({ status: 'running', stage, pauseRequested: autoRunRef.current.pauseRequested })
    focusBuildWorkspace(stage === 'tasks' ? 'tasks' : 'tech')

    if (stage === 'idea') {
      const prd = await runIdeaToSpecWithInput(input, sourceRecordId || selectedIdeaId)
      if (autoRunRef.current.runId !== runId) return
      if (prd === null) { applyAutoPipeline({ status: 'failed', stage: 'idea' }); return }
      // 复用主 pipeline handoff：仅预填下游可编辑 input（不调用 Council handoff）。
      bringPrdToTechPlan(prd.markdown)
      if (autoRunRef.current.pauseRequested) { applyAutoPipeline({ status: 'paused', nextStage: 'tech' }); return }
      await runAutoStage('tech', prd.markdown, runId, prd.historyRecordId)
      return
    }

    if (stage === 'tech') {
      const techPlan = await runPrdToTechPlanWithInput(input, sourceRecordId)
      if (autoRunRef.current.runId !== runId) return
      if (techPlan === null) { applyAutoPipeline({ status: 'failed', stage: 'tech' }); return }
      bringTechPlanToTaskPlanner(techPlan.markdown)
      if (autoRunRef.current.pauseRequested) { applyAutoPipeline({ status: 'paused', nextStage: 'tasks' }); return }
      await runAutoStage('tasks', techPlan.markdown, runId, techPlan.historyRecordId)
      return
    }

    // stage === 'tasks'：终点，成功即完成；任务阶段完成后不进入「暂停」态。
    const tasks = await runSpecToTasksWithInput(input, sourceRecordId)
    if (autoRunRef.current.runId !== runId) return
    if (tasks === null) { applyAutoPipeline({ status: 'failed', stage: 'tasks' }); return }
    applyAutoPipeline({ status: 'completed' })
  }

  // 开始新流程：仅 idea 输入非空才允许；bump runId + 清 pauseRequested，从 idea 阶段起跑。
  const startAutoPipeline = () => {
    if (!ideaCard.input.trim()) return
    if (autoPipeline.status === 'running') return
    const runId = autoRunRef.current.runId + 1
    // 先锁 ref，再起跑：手动 wrapper 同 tick 即被互斥（runAutoStage 首行 applyAutoPipeline 也会锁，双保险）。
    autoRunRef.current = { runId, pauseRequested: false, interlocked: true }
    void runAutoStage('idea', ideaCard.input, runId)
  }

  // 暂停请求：只置标记，当前请求继续跑；不做任何 abort。
  const requestAutoPipelinePause = () => {
    if (autoPipeline.status !== 'running' || autoPipeline.pauseRequested) return
    autoRunRef.current.pauseRequested = true
    applyAutoPipeline({ status: 'running', stage: autoPipeline.stage, pauseRequested: true })
  }

  // 继续：从暂停点读取用户当前编辑后的下一阶段 input，开始该阶段（bump runId + 清 pause）。
  const continueAutoPipeline = () => {
    if (autoPipeline.status !== 'paused') return
    const nextStage = autoPipeline.nextStage
    const input = nextStage === 'tasks' ? specCard.input : techCard.input
    const sourceRecordId = nextStage === 'tasks' ? techCard.historyRecordId : ideaCard.historyRecordId
    const runId = autoRunRef.current.runId + 1
    autoRunRef.current = { runId, pauseRequested: false, interlocked: true }
    void runAutoStage(nextStage, input, runId, sourceRecordId)
  }

  // 修改后继续：重跑失败阶段，用用户当前编辑后的该阶段 input；前序成功产物保留、不重跑。
  const retryAutoPipeline = () => {
    if (autoPipeline.status !== 'failed') return
    const stage = autoPipeline.stage
    const input = stage === 'idea' ? ideaCard.input : stage === 'tech' ? techCard.input : specCard.input
    const sourceRecordId = stage === 'idea'
      ? selectedIdeaId
      : stage === 'tech'
        ? ideaCard.historyRecordId
        : techCard.historyRecordId
    const runId = autoRunRef.current.runId + 1
    autoRunRef.current = { runId, pauseRequested: false, interlocked: true }
    void runAutoStage(stage, input, runId, sourceRecordId)
  }

  // 改为手动：仅 paused / failed 可用（此二态无进行中的自动请求，故不 abort）。
  // bump runId 使任何潜在的陈旧回调失效；清 pause；解锁互斥；回到 idle。
  // 只改自动流程控制状态，绝不动 card 的 input / data / error / markdown，不重置 view、不改圆桌预填。
  const exitAutoPipelineToManual = () => {
    if (autoPipeline.status !== 'paused' && autoPipeline.status !== 'failed') return
    const runId = autoRunRef.current.runId + 1
    autoRunRef.current = { runId, pauseRequested: false, interlocked: false }
    applyAutoPipeline({ status: 'idle' })
  }

  // UI 层互斥判定（从 state 派生，驱动重渲染）。与 ref.interlocked 同源于 applyAutoPipeline，二者始终一致。
  // 手动生成按钮：running/paused/failed 全禁用。输入框：仅 running 禁用（paused/failed 允许编辑后继续）。
  const isAutoPipelineInterlocked =
    autoPipeline.status === 'running' || autoPipeline.status === 'paused' || autoPipeline.status === 'failed'
  const isAutoPipelineRunning = autoPipeline.status === 'running'

  const runTaskToCodingPrompt = async () => {
    if (!taskCard.input.trim()) {
      setTaskCard((current) => ({ ...current, status: 'empty', error: '请先输入任务' }))
      return
    }
    await runCardGeneration(
      setTaskCard,
      (onDelta) => taskToCodingPrompt(
        {
          task: taskCard.input,
          product_memory: memoryContext,
          related_files: toLines(taskRelatedFiles),
          project_id: currentProjectId || undefined,
          source_record_id: selectedTaskId || specCard.historyRecordId || undefined,
          parent_record_id: selectedTaskId || specCard.historyRecordId || undefined,
        },
        { onDelta },
      ),
      (r) => ({
        input: taskCard.input,
        markdown: r.coding_prompt,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => {
          saveWorkPackage(currentProjectId, { taskInput: taskCard.input, codingPrompt: r.coding_prompt })
          // 自动标记任务进行中（仅当有关联 task record）
          if (selectedTaskId) void updateTaskStatus(selectedTaskId, 'in_progress')
          // 自动填 review 字段（仅当为空），同步写入 WorkPackage
          const nextReviewTask = !reviewOriginalTask.trim() ? taskCard.input : reviewOriginalTask
          const nextReviewCriteria = (!reviewAcceptanceCriteria.trim() && ideaCard.data?.acceptance_criteria?.length)
            ? ideaCard.data.acceptance_criteria.join('\n')
            : reviewAcceptanceCriteria
          if (!reviewOriginalTask.trim()) setReviewOriginalTask(taskCard.input)
          if (!reviewAcceptanceCriteria.trim() && ideaCard.data?.acceptance_criteria?.length)
            setReviewAcceptanceCriteria(ideaCard.data.acceptance_criteria.join('\n'))
          saveWorkPackage(currentProjectId, { reviewOriginalTask: nextReviewTask, reviewAcceptanceCriteria: nextReviewCriteria })
        },
        onLoadHistory: loadHistory,
      },
    )
  }

  const runReviewCodeChange = async () => {
    if (!reviewOriginalTask.trim() || !reviewDiff.trim()) {
      setReviewCard((current) => ({ ...current, status: 'empty', error: '请先输入审查内容' }))
      return
    }
    await runCardGeneration(
      setReviewCard,
      (onDelta) => reviewCodeChange(
        {
          original_task: reviewOriginalTask,
          acceptance_criteria: toLines(reviewAcceptanceCriteria),
          diff_or_code: reviewDiff,
          project_id: currentProjectId || undefined,
          product_memory: memoryContext,
          source_record_id: selectedTaskId || taskCard.historyRecordId || undefined,
          parent_record_id: selectedTaskId || taskCard.historyRecordId || undefined,
          diff_source: reviewDiffSource,
          diff_source_ref: reviewDiffSourceRef,
        },
        { onDelta },
      ),
      (r) => ({
        input: [reviewOriginalTask, reviewAcceptanceCriteria, reviewDiff].filter(Boolean).join('\n\n'),
        markdown: r.conclusion,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => { saveWorkPackage(currentProjectId, { reviewConclusion: r.conclusion }) },
        onLoadHistory: loadHistory,
      },
    )
  }

  const handleFixPrompt = async () => {
    const mustFix = reviewCard.data?.must_fix ?? []
    if (!mustFix.length || !reviewOriginalTask.trim()) {
      return
    }
    setFixPromptLoading(true)
    setFixPromptError('')
    try {
      const result = await generateFixPrompt({
        original_task: reviewOriginalTask,
        acceptance_criteria: toLines(reviewAcceptanceCriteria),
        diff_summary: reviewDiff.slice(0, 1200),
        must_fix: mustFix,
      })
      setFixPromptData(result)
    } catch (error) {
      setFixPromptError(messageFromError(error))
    } finally {
      setFixPromptLoading(false)
    }
  }

  const handleBuildDelivery = async () => {
    setDeliveryPackageLoading(true)
    try {
      const result = await buildDeliveryPackage({
        project_id: currentProjectId || undefined,
        history_record_id: releaseCard.historyRecordId
          || qaCard.historyRecordId
          || reviewCard.historyRecordId
          || taskCard.historyRecordId
          || selectedTaskId
          || undefined,
        prd_summary: ideaCard.data?.prd_markdown?.split('\n').slice(0, 6).join('\n') || ideaCard.input.slice(0, 400),
        task: selectedTaskDetail?.source_input?.slice(0, 600) || taskCard.input.slice(0, 600) || '',
        coding_prompt: taskCard.data?.coding_prompt?.slice(0, 1200) || '',
        acceptance_criteria: ideaCard.data?.acceptance_criteria?.length
          ? ideaCard.data.acceptance_criteria
          : toLines(reviewAcceptanceCriteria),
        review_conclusion: reviewCard.data?.conclusion || '',
        must_fix: reviewCard.data?.must_fix ?? [],
        qa_checklist: qaCard.data?.qa_checklist?.slice(0, 800) || '',
        retrospective: releaseCard.data?.release_review?.slice(0, 600) || '',
        memory_context: memoryContext.slice(0, 600),
      })
      setDeliveryPackage(result)
    } catch (error) {
      setDeliveryPackage(null)
    } finally {
      setDeliveryPackageLoading(false)
    }
  }

  const runTestChecklist = async () => {
    if (![qaPrd, qaTasks, qaChangeSummary].some((value) => value.trim())) {
      setQaCard((current) => ({ ...current, status: 'empty', error: '请先输入 PRD、任务或改动描述' }))
      return
    }
    await runCardGeneration(
      setQaCard,
      (onDelta) => testChecklist(
        {
          feature_name: qaFeatureName,
          prd: qaPrd,
          tasks: qaTasks,
          change_summary: qaChangeSummary,
          product_memory: memoryContext,
          project_id: currentProjectId || undefined,
          source_record_id: reviewCard.historyRecordId || selectedTaskId || taskCard.historyRecordId || undefined,
          parent_record_id: reviewCard.historyRecordId || selectedTaskId || taskCard.historyRecordId || undefined,
        },
        { onDelta },
      ),
      (r) => ({
        input: joinNonEmptySections([qaFeatureName, qaPrd, qaTasks, qaChangeSummary]),
        markdown: r.qa_checklist,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      { onLoadHistory: loadHistory },
    )
  }

  const runReleaseReview = async () => {
    if (!releaseFeatureName.trim()) {
      setReleaseCard((current) => ({ ...current, status: 'empty', error: '请先输入功能名称' }))
      return
    }
    if (
      ![
        releaseCompletedWork,
        releasePendingWork,
        releaseKnownIssues,
        releaseNextSuggestions,
        releaseQaChecklist,
        releaseReviewSummary,
      ].some((value) => value.trim())
    ) {
      setReleaseCard((current) => ({ ...current, status: 'empty', error: '请先补充复盘上下文' }))
      return
    }
    setReleaseRelayMessage('')
    await runCardGeneration(
      setReleaseCard,
      (onDelta) => releaseReview(
        {
          feature_name: releaseFeatureName,
          completed_work: releaseCompletedWork,
          pending_work: releasePendingWork,
          known_issues: releaseKnownIssues,
          next_suggestions: releaseNextSuggestions,
          qa_checklist: releaseQaChecklist,
          review_summary: releaseReviewSummary,
          product_memory: memoryContext,
          project_id: currentProjectId || undefined,
          source_record_id: qaCard.historyRecordId || reviewCard.historyRecordId || selectedTaskId || taskCard.historyRecordId || undefined,
          parent_record_id: qaCard.historyRecordId || reviewCard.historyRecordId || selectedTaskId || taskCard.historyRecordId || undefined,
        },
        { onDelta },
      ),
      (r) => ({
        input: joinNonEmptySections([releaseFeatureName, releaseCompletedWork, releasePendingWork, releaseKnownIssues, releaseNextSuggestions, releaseQaChecklist, releaseReviewSummary]),
        markdown: r.release_review,
        nextAction: r.next_action,
        historyRecordId: r.history_record_id,
        usedMemoryIds: r.used_memory_ids,
        memoryOmissions: r.memory_omissions,
      }),
      {
        onSuccess: (r) => {
          saveWorkPackage(currentProjectId, { releaseMarkdown: r.release_review })
          // 自动组装交付包（不自动标记 done；用户通过显式按钮完成任务）
          void handleBuildDelivery()
        },
        onLoadHistory: loadHistory,
      },
    )
  }

  const runCurrentPrimaryAction = () => {
    if (workspaceView === 'ideas') {
      if (ideasStage === 'assets') {
        void handleIdeaCreate()
      } else {
        void runIdeaToSpec()
      }
      return
    }
    if (workspaceView === 'build') {
      if (buildStage === 'tech') {
        void runPrdToTechPlan()
      } else {
        void runSpecToTasks()
      }
      return
    }
    if (workspaceView === 'execute') {
      if (executeStage === 'prompt') {
        void runTaskToCodingPrompt()
      } else {
        void runReviewCodeChange()
      }
      return
    }
    if (workspaceView === 'finish') {
      if (finishStage === 'qa') {
        void runTestChecklist()
      } else {
        void runReleaseReview()
      }
      return
    }
    if (workspaceView === 'history') {
      void loadHistory()
      return
    }
    void refreshMemory()
  }

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!event.ctrlKey) {
        return
      }

      if (event.key === '1') {
        event.preventDefault()
        setWorkspaceView('parliament')
        return
      }
      if (event.key === '2') {
        event.preventDefault()
        openArchiveView('history')
        return
      }
      if (event.key === '3') {
        event.preventDefault()
        setWorkspaceView('settings')
        return
      }
      if (event.key === 'Enter') {
        event.preventDefault()
        runCurrentPrimaryAction()
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [buildStage, executeStage, finishStage, ideasStage, workspaceView, archiveTab])

  const isWorkbenchView =
    workspaceView === 'ideas' ||
    workspaceView === 'build' ||
    workspaceView === 'execute' ||
    workspaceView === 'finish'
  const activeWorkbenchSection =
    workspaceView === 'ideas'
      ? ideasStage === 'assets'
        ? 'ideas'
        : 'prd'
      : workspaceView === 'build'
      ? buildStage === 'tasks'
        ? 'tasks'
        : 'tech'
      : workspaceView === 'execute' || workspaceView === 'finish'
      ? 'delivery'
      : null
  const workbenchStageItems: StageItem[] = [
    { label: '想法', done: !!selectedIdeaDetail, active: activeWorkbenchSection === 'ideas' },
    { label: 'PRD', done: !!ideaCard.markdown.trim(), active: activeWorkbenchSection === 'prd' },
    {
      label: '技术方案',
      done: !!techCard.markdown.trim() || !!councilCard.markdown.trim() || !!apData,
      active: activeWorkbenchSection === 'tech',
    },
    { label: '任务拆解', done: !!specCard.markdown.trim(), active: activeWorkbenchSection === 'tasks' },
    {
      label: '执行与交付',
      done:
        !!taskCard.markdown.trim() ||
        !!reviewCard.markdown.trim() ||
        !!qaCard.markdown.trim() ||
        !!releaseCard.markdown.trim(),
      active: activeWorkbenchSection === 'delivery',
    },
  ]
  const workbenchDeliveryNote =
    workspaceView === 'execute'
      ? executeStage === 'prompt'
        ? '当前挂载的是兼容保留的编码提示词内容；执行与交付的真实收拢会在下一小步继续推进。'
        : '当前挂载的是兼容保留的代码审查内容；执行与交付的真实收拢会在下一小步继续推进。'
      : workspaceView === 'finish'
      ? finishStage === 'qa'
        ? '当前挂载的是兼容保留的测试验收内容；执行与交付的真实收拢会在下一小步继续推进。'
        : '当前挂载的是兼容保留的版本复盘内容；执行与交付的真实收拢会在下一小步继续推进。'
      : undefined
  const deliveryAction = deliveryPrimaryAction(taskCard, reviewCard, qaCard, releaseCard)
  const focusDeliveryTarget = (target: DeliveryPrimaryAction['target']) => {
    if (target === 'prompt' || target === 'review') {
      focusExecuteWorkspace(target)
    } else if (target === 'qa' || target === 'release') {
      focusFinishWorkspace(target)
    } else {
      focusExecuteWorkspace('prompt')
    }
  }

  return (
    <WorkspaceShell
      topBar={
        <TopStatusBar
          currentPhase={currentPhaseLabel}
          currentStage={currentStageLabel}
          activeObjectLabel={activeObjectLabel}
          activeObjectTitle={activeObjectTitle}
          activeObjectDim={activeObjectTitle === '还没有选定对象'}
          nextAction={shellMessage || currentNextAction}
          serviceStatus={serviceStatus}
          onNewIdea={() => focusIdeasWorkspace('assets')}
          onContinueLast={continueLastWorkspace}
          onVerifyLocal={() => void handleVerifyLocalShortcut()}
          onRefreshHistory={() => void loadHistory()}
          onRefreshMemory={() => void refreshMemory()}
        />
      }
      sidebar={
        <SidebarNav
          collapsed={sidebarCollapsed}
          items={[
            { id: 'parliament', label: '需求辩论', description: '把想法整理成 Codex Brief', shortcut: 'Ctrl+1', group: 'main' as const },
            { id: 'history', label: '历史', description: '记录 · 知识库 · 旧工作流', shortcut: 'Ctrl+2', group: 'main' as const },
            { id: 'settings', label: '设置', description: '模型与 API Key', shortcut: 'Ctrl+3', group: 'aux' as const },
          ]}
          activeId={workspaceView === 'parliament' || workspaceView === 'settings' ? workspaceView : 'history'}
          onSelect={(value) => {
            if (value === 'history') {
              openArchiveView('history')
              return
            }
            setWorkspaceView(value as WorkspaceView)
          }}
          onToggle={() => setSidebarCollapsed((current) => !current)}
        />
      }
      contextRail={
        <ContextRail
          activeObjectLabel={activeObjectLabel}
          activeObjectTitle={activeObjectTitle}
          activeObjectMeta={activeObjectMeta}
          nextAction={currentNextAction}
          memoryStatusNotice={historyMemoryStatusNotice}
          recentHistory={recentHistoryItems}
          recentMemory={recentMemoryItems}
          generationMemoryUsage={generationMemoryUsage}
          selectedMemorySourceSummary={selectedMemorySourceSummary}
          apData={apData}
          councilData={councilCard.data ?? null}
          overviewPayload={overviewPayload}
          projectName={projects.find((p) => p.id === currentProjectId)?.name ?? ''}
          currentStageName={currentStageLabel}
          chainSummary={stageItems}
          onHistorySelect={(recordId) => void refillFromHistory(recordId)}
          onHistoryAppend={(recordId) => void appendHistoryToMemory(recordId)}
          onMemorySelect={(itemId) => {
            openArchiveView('memory')
            handleMemorySelect(itemId)
          }}
          onOpenHistory={handleOpenHistoryView}
          onOpenMemory={handleOpenMemoryView}
        />
      }
    >
      <div aria-hidden="true" className="sr-only">
        <button type="button" data-testid="sidebar-nav-ideas" onClick={() => setWorkspaceView('ideas')} />
        <button type="button" data-testid="sidebar-nav-build" onClick={() => setWorkspaceView('build')} />
        <button type="button" data-testid="sidebar-nav-execute" onClick={() => setWorkspaceView('execute')} />
        <button type="button" data-testid="sidebar-nav-finish" onClick={() => setWorkspaceView('finish')} />
        <button type="button" data-testid="sidebar-nav-memory" onClick={handleOpenMemoryView} />
      </div>
      {workspaceView !== 'history' && workspaceView !== 'memory' && workspaceView !== 'parliament' && workspaceView !== 'settings' && workspaceView !== 'archive' && workspaceView !== 'delivery' ? (
        <ProjectHeader
          projects={projects}
          currentProjectId={currentProjectId}
          onSelect={(projectId) => {
            setCurrentProjectId(projectId)
            setApParentRecordId(null)
          }}
          onCreate={() => setCreatingProject(true)}
          creating={creatingProject}
          createName={newProjectName}
          onCreateNameChange={setNewProjectName}
          onCreateSubmit={() => void handleCreateProject()}
          onCreateCancel={() => { setCreatingProject(false); setNewProjectName('') }}
          onRepositoryPathSave={(path) => void handleRepositoryPathSave(path)}
        />
      ) : null}
      {workspaceView !== 'history' && workspaceView !== 'memory' && workspaceView !== 'parliament' && workspaceView !== 'settings' && workspaceView !== 'delivery' && workspaceView !== 'archive' ? (
        <NextStepPanel
          action={nextStep}
          onGo={(view, stage) => {
            if (view === 'memory') {
              openArchiveView('memory')
              return
            }
            if (view === 'history') {
              openArchiveView('history')
              return
            }
            if (view === 'delivery') {
              openArchiveView('delivery')
              return
            }
            setWorkspaceView(view)
            if (view === 'ideas' && stage === 'assets') setIdeasStage('assets')
            if (view === 'ideas' && stage === 'prd') setIdeasStage('prd')
            if (view === 'build' && stage === 'tasks') setBuildStage('tasks')
            if (view === 'build' && stage === 'tech') setBuildStage('tech')
            if (view === 'execute' && stage === 'prompt') setExecuteStage('prompt')
            if (view === 'execute' && stage === 'review') setExecuteStage('review')
            if (view === 'finish' && stage === 'release') setFinishStage('release')
          }}
        />
      ) : null}
      {workspaceView !== 'history' && workspaceView !== 'memory' && workspaceView !== 'parliament' && workspaceView !== 'settings' && workspaceView !== 'archive' && workspaceView !== 'delivery' ? (
        <div className="sr-only"><StageRail stages={stageItems} /></div>
      ) : null}
      {workspaceView === 'ideas' || workspaceView === 'build' || workspaceView === 'execute' || workspaceView === 'finish' ? (
        <div className="sr-only">
          <CurrentWorkPackage
            items={[
              { label: '产品想法', done: !!selectedIdeaDetail, active: workspaceView === 'ideas' && ideasStage === 'assets', onClick: () => { setWorkspaceView('ideas'); setIdeasStage('assets') } },
              { label: 'PRD', done: !!ideaCard.markdown.trim(), active: workspaceView === 'ideas' && ideasStage === 'prd', onClick: () => { setWorkspaceView('ideas'); setIdeasStage('prd') } },
              { label: '任务拆解', done: !!specCard.markdown.trim(), active: workspaceView === 'build' && buildStage === 'tasks', onClick: () => { setWorkspaceView('build'); setBuildStage('tasks') } },
              { label: '编码提示词', done: !!taskCard.markdown.trim(), active: workspaceView === 'execute' && executeStage === 'prompt', onClick: () => { setWorkspaceView('execute'); setExecuteStage('prompt') } },
              { label: '审查', done: !!reviewCard.markdown.trim(), active: workspaceView === 'execute' && executeStage === 'review', onClick: () => { setWorkspaceView('execute'); setExecuteStage('review') } },
              { label: '收尾复盘', done: !!releaseCard.markdown.trim(), active: workspaceView === 'finish' && finishStage === 'release', onClick: () => { setWorkspaceView('finish'); setFinishStage('release') } },
              { label: '知识库', done: memoryItems.length > 0, active: false, onClick: handleOpenMemoryView },
            ]}
          />
        </div>
      ) : null}
      {isWorkbenchView && councilHistoryRestore && councilCard.data ? (
        <section className="pp-card space-y-4" data-testid="council-history-restore">
          <div>
            <div className="pp-label text-[var(--pp-accent)]">Historical Council</div>
            <h2 className="mt-1 text-base font-semibold text-ink-900">历史 Council 兼容恢复</h2>
          </div>
          <CouncilFlowPanel
            councilInput={councilCard.input}
            councilSourceKind={councilSourceKind}
            councilMarkdown={councilCard.markdown}
            councilData={councilCard.data}
            onBringToTaskPlanner={() => bringCouncilToTaskPlanner(councilCard.data as CouncilFlowData)}
            onSaveToMemory={() => void appendCouncilDecisionToMemory()}
          />
        </section>
      ) : null}
      {isWorkbenchView ? (
        <nav
          className="mb-4 flex gap-0 border-b border-[var(--pp-border)]"
          data-testid="history-secondary-nav"
          aria-label="历史二级入口"
        >
          {[
            { id: 'history' as const, label: '历史' },
            { id: 'memory' as const, label: '知识库' },
            { id: 'delivery' as const, label: '交付包' },
            { id: 'workflow' as const, label: '旧工作流' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              data-testid={`history-tab-${tab.id}`}
              aria-current={tab.id === 'workflow' ? 'page' : undefined}
              onClick={() => {
                if (tab.id === 'workflow') {
                  openLegacyWorkflow()
                  return
                }
                openArchiveView(tab.id)
              }}
              className={`px-4 py-2 text-xs font-medium transition border-b-2 -mb-px ${
                tab.id === 'workflow'
                  ? 'border-ink-800 text-ink-900 font-semibold'
                  : 'border-transparent text-ink-500 hover:text-ink-700'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      ) : null}
      {isWorkbenchView ? (
        <div className="space-y-4">
          <StageRail stages={workbenchStageItems} />
          {apRelayMessage ? (
            <p role="status" className="text-[11px] text-ink-500" data-testid="workbench-relay-message">{apRelayMessage}</p>
          ) : null}
          <WorkbenchChainSection
            step="01"
            title="想法"
            description="先把今天要推进的对象放到同一条链路起点。"
            active={activeWorkbenchSection === 'ideas'}
            alwaysExpand={workspaceView === 'ideas'}
            done={!!selectedIdeaDetail}
            helperText="当前先保留想法池的旧实现；未激活时这里只显示轻占位，下一小步再继续接入更多真实内容。"
            ctaLabel="进入想法"
            onCta={() => {
              setWorkspaceView('ideas')
              setIdeasStage('assets')
            }}
          >
            <div className="space-y-4">
              <WorkflowSwitcher
                title="想法阶段"
                tabs={[
                  { id: 'assets', label: '想法池', description: '记录、筛选、暂缓或准备开发。' },
                  { id: 'prd', label: '想法转 PRD', description: '把当前想法收敛成可执行 PRD。' },
                ]}
                activeId={ideasStage}
                onSelect={(value) => setIdeasStage(value as IdeasStage)}
              />
              <IdeaPanel
                loading={historyStatus === 'loading'}
                error={ideaError}
                message={ideaMessage}
                savePending={ideaSavePending}
                statusPendingId={ideaStatusPendingId}
                items={ideaItems}
                selectedId={selectedIdeaId}
                selectedIdea={selectedIdeaDetail}
                selectedLoading={ideaDetailLoading}
                selectedError={ideaDetailError}
                draftTitle={ideaDraftTitle}
                draftDescription={ideaDraftDescription}
                onDraftTitleChange={setIdeaDraftTitle}
                onDraftDescriptionChange={setIdeaDraftDescription}
                onCreate={() => void handleIdeaCreate()}
                onSelect={handleIdeaSelect}
                onPromote={(recordId) => void handleIdeaPromote(recordId)}
                onUpdateStatus={(recordId, status) => void handleIdeaStatusUpdate(recordId, status)}
              />
            </div>
          </WorkbenchChainSection>
          <WorkbenchChainSection
            step="02"
            title="PRD"
            description="将基于当前想法生成可执行产品说明。"
            active={activeWorkbenchSection === 'prd'}
            alwaysExpand={workspaceView === 'ideas'}
            done={!!ideaCard.markdown.trim()}
            helperText="这一段先只保留标题、说明和轻提示；当前 PRD 生成逻辑会在激活时原样挂进来。"
            ctaLabel="进入 PRD"
            onCta={() => {
              setWorkspaceView('ideas')
              setIdeasStage('prd')
            }}
          >
            <div className="space-y-3">
              <GeneratorCard
                step="01"
                title="想法转 PRD"
                description="把一个模糊想法收敛成第一版可执行 PRD。"
                status={ideaCard.status}
                error={ideaCard.error}
                nextAction={ideaCard.nextAction}
                onGenerate={runIdeaToSpec}
                onCancel={cancelIdeaToSpec}
                generateDisabled={isAutoPipelineInterlocked}
                cancelDisabled={isAutoPipelineRunning}
                onCopy={async () => copyText(ideaCard.markdown)}
                copyLabel="复制 PRD"
                copyDisabled={!ideaCard.markdown.trim()}
              >
                <div className="space-y-4">
                  <label className="block">
                    <span className="mb-2 block text-sm font-medium text-ink-700">想法描述</span>
                    <textarea
                      value={ideaCard.input}
                      onChange={(event) => setIdeaCard((current) => ({ ...current, input: event.target.value }))}
                      disabled={isAutoPipelineRunning}
                      className="min-h-[160px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:bg-[var(--pp-surface-2)] disabled:text-ink-400"
                      placeholder="例如：做一个把零散想法整理成 PRD 和任务的 AI 工具。"
                    />
                  </label>
                  {!ideaCard.input.trim() && ideaCard.status === 'idle' ? (
                    <p className="text-xs leading-5 text-ink-400">
                      把产品想法写下来，系统会帮你收敛成可执行 PRD，再拆成开发任务。
                    </p>
                  ) : null}
                  <div className="space-y-3">
                    <StreamOrMarkdown streamText={ideaCard.streamText} markdown={ideaCard.markdown} />
                    {ideaCard.data ? (
                      <div className="grid gap-3 md:grid-cols-2">
                        <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                          <h4 className="mb-2 text-sm font-semibold text-ink-900">MVP 范围</h4>
                          {renderArray(ideaCard.data.mvp_scope, '暂无 MVP 范围')}
                        </div>
                        <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                          <h4 className="mb-2 text-sm font-semibold text-ink-900">暂不做</h4>
                          {renderArray(ideaCard.data.out_of_scope, '暂无暂不做范围')}
                        </div>
                      </div>
                    ) : null}
                    {ideaCard.status === 'success' && ideaCard.markdown.trim() ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => bringTechPlanToTaskPlanner(ideaCard.markdown)}
                          className="pp-relay-advance"
                        >
                          ↓ 用此 PRD 拆解任务
                        </button>
                        <button
                          type="button"
                          onClick={() => { setWorkspaceView('build'); setBuildStage('tech') }}
                          className="pp-btn-primary"
                        >
                          生成技术方案
                        </button>
                        <button
                          type="button"
                          onClick={() => bringInputToRoundtable('prd', ideaCard.markdown)}
                          className="pp-relay"
                        >
                          送上圆桌
                        </button>
                        <details className="relative">
                          <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                          <div className="absolute left-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                            <button
                              type="button"
                              onClick={() => openMemoryDraft({ title: 'PRD 产品约束', category: 'product_positioning', content: ideaCard.markdown, tagsText: '', pinned: false, scope: 'project' })}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              沉淀为产品约束
                            </button>
                          </div>
                        </details>
                      </div>
                    ) : null}
                  </div>
                </div>
              </GeneratorCard>
            </div>
          </WorkbenchChainSection>
        </div>
      ) : null}
      {workspaceView === 'history' ? (
        <HistoryPanel
          items={historyItems}
          loading={historyStatus === 'loading'}
          error={historyError}
          selectedId={selectedHistoryId}
          statusPendingId={statusPendingId}
          memoryStatusById={historyMemoryStatusById}
          memoryRelationById={historyMemoryRelationById}
          memoryStatusNotice={historyMemoryStatusNotice}
          total={historyTotal}
          hasMore={historyHasMore}
          loadingMore={historyLoadingMore}
          onRefresh={() => void loadHistory()}
          onLoadMore={() => void loadMoreHistory()}
          onSelect={(recordId) => void refillFromHistory(recordId)}
          onAppend={(recordId) => void appendHistoryToMemory(recordId)}
          onContinueAgentParliament={(recordId) => void continueAgentParliamentFromHistory(recordId)}
          onUpdateTaskStatus={(recordId, status) => void updateTaskStatus(recordId, status)}
        />
      ) : null}
      {workspaceView === 'memory' ? (
        <ProductMemoryBox
          aggregateValue={memoryContext}
          collapsed={memoryCollapsed}
          loading={memoryLoading}
          error={memoryError}
          savePending={memorySavePending}
          message={memoryMessage}
          items={memoryItems}
          selectedItemId={selectedMemoryItemId}
          selectedItem={selectedMemoryItem}
          selectedSourceSummary={selectedMemorySourceSummary}
          editorMode={memoryEditorMode}
          filters={{
            category: memoryFilters.category || '',
            status: memoryFilters.status || '',
            pinned: memoryFilters.pinned || 'all',
            tag: memoryFilters.tag || '',
          }}
          draft={memoryDraft}
          appendText={memoryAppendText}
          mergeSelectedIds={mergeSelectedIds}
          mergeTitle={mergeTitle}
          mergeCategory={mergeCategory}
          conflictWarning={conflictWarning}
          conflictItems={conflictItems}
          onConflictDismiss={clearMemoryConflict}
          onConflictProceed={() => void handleMemorySave(true)}
          onToggle={() => setMemoryCollapsed((current) => !current)}
          onRefresh={() => void refreshMemory()}
          onCreateNew={handleMemoryCreateNew}
          onSelectItem={handleMemorySelect}
          onToggleMergeSelection={toggleMergeSelection}
          onFilterChange={(key, value) =>
            setMemoryFilter(key, value)
          }
          onDraftChange={(key, value) =>
            setMemoryDraft((current) => ({
              ...current,
              [key]: value,
            }))
          }
          onAppendTextChange={setMemoryAppendText}
          onMergeTitleChange={setMergeTitle}
          onMergeCategoryChange={setMergeCategory}
          onSave={() => void handleMemorySave()}
          onAppend={() => void handleMemoryAppend()}
          onArchive={() => void handleMemoryArchive()}
          onMarkStale={() => void handleMemoryMarkStale()}
          onDelete={() => void handleMemoryDelete()}
          onMerge={() => void handleMemoryMerge()}
        />
      ) : null}

      {isWorkbenchView ? (
        <div className="mt-4 space-y-4">
          {workspaceView === 'build' ? (
            <div
              data-testid="auto-pipeline-control"
              className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <span className="text-[11px] font-medium text-ink-400">自动流程</span>
                  <p data-testid="auto-pipeline-status" className="text-xs text-ink-600">
                    {autoPipeline.status === 'idle' ? '想法 → PRD → 技术方案 → 任务拆解，可逐阶段暂停。'
                      : autoPipeline.status === 'running' ? AUTO_STAGE_RUNNING_LABEL[autoPipeline.stage]
                      : autoPipeline.status === 'paused' ? '已暂停'
                      : autoPipeline.status === 'failed' ? AUTO_STAGE_FAILED_LABEL[autoPipeline.stage]
                      : '自动流程完成'}
                  </p>
                  {autoPipeline.status === 'running' && autoPipeline.pauseRequested ? (
                    <p data-testid="auto-pipeline-pause-note" className="text-[11px] text-ink-500">将在当前阶段完成后暂停</p>
                  ) : null}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {autoPipeline.status === 'running' ? (
                    <button
                      type="button"
                      data-testid="auto-pipeline-pause"
                      onClick={requestAutoPipelinePause}
                      disabled={autoPipeline.pauseRequested}
                      className="rounded-full border border-[var(--pp-border)] bg-white px-3 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] disabled:opacity-50"
                    >
                      {autoPipeline.pauseRequested ? '将在当前阶段完成后暂停' : '当前阶段后暂停'}
                    </button>
                  ) : autoPipeline.status === 'paused' ? (
                    <button
                      type="button"
                      data-testid="auto-pipeline-continue"
                      onClick={continueAutoPipeline}
                      className="rounded-full border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)] px-3 py-1 text-xs font-medium text-[var(--pp-accent)] transition"
                    >
                      继续
                    </button>
                  ) : autoPipeline.status === 'failed' ? (
                    <button
                      type="button"
                      data-testid="auto-pipeline-retry"
                      onClick={retryAutoPipeline}
                      className="rounded-full border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)] px-3 py-1 text-xs font-medium text-[var(--pp-accent)] transition"
                    >
                      修改后继续
                    </button>
                  ) : (
                    <button
                      type="button"
                      data-testid="auto-pipeline-start"
                      onClick={startAutoPipeline}
                      disabled={!ideaCard.input.trim()}
                      className="rounded-full border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)] px-3 py-1 text-xs font-medium text-[var(--pp-accent)] transition disabled:opacity-50"
                    >
                      开始自动流程
                    </button>
                  )}
                  {autoPipeline.status === 'paused' || autoPipeline.status === 'failed' ? (
                    <button
                      type="button"
                      data-testid="auto-pipeline-exit-manual"
                      onClick={exitAutoPipelineToManual}
                      className="rounded-full border border-[var(--pp-border)] bg-white px-3 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)]"
                    >
                      改为手动
                    </button>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}
          <WorkbenchChainSection
            step="03"
            title="技术方案"
            description="将基于当前 PRD 生成，整理页面、接口、数据、状态和风险。"
            active={activeWorkbenchSection === 'tech'}
            alwaysExpand={isWorkbenchView}
            done={!!techCard.markdown.trim() || !!councilCard.markdown.trim() || !!apData}
            helperText="多人决策已合并到圆桌页。"
            ctaLabel="进入技术方案"
            onCta={() => {
              setWorkspaceView('build')
              setBuildStage('tech')
            }}
          >
            {activeWorkbenchSection === 'tech' ? (
            <div className="space-y-3">
              <WorkflowSwitcher
                title="当前阶段"
                dataTestId="workflow-switcher-build"
                tabs={[
                  { id: 'tech', label: '技术方案', description: '先整理页面、接口、数据、状态和风险。' },
                  { id: 'tasks', label: '任务拆解', description: '把技术方案切成可执行小任务。' },
                ]}
                activeId={buildStage}
                onSelect={(value) => setBuildStage(value as BuildStage)}
              />
              {buildStage === 'tech' ? (
                <GeneratorCard
                  step="01"
                  title="PRD 生成技术方案"
                  description="先把页面、接口、数据、状态和风险整理清楚，再进入正式拆任务。"
                  status={techCard.status}
                  error={techCard.error}
                  nextAction={techCard.nextAction}
                  onGenerate={runPrdToTechPlan}
                  onCancel={cancelPrdToTechPlan}
                  generateDisabled={isAutoPipelineInterlocked}
                  cancelDisabled={isAutoPipelineRunning}
                  onCopy={async () => copyText(techCard.data?.technical_plan_markdown || techCard.markdown)}
                  copyLabel="复制技术方案"
                  copyDisabled={!techCard.markdown.trim()}
                >
                  <div className="space-y-4">
                    <label className="block">
                      <span className="mb-2 block text-sm font-medium text-ink-700">PRD</span>
                      <textarea
                        value={techCard.input}
                        onChange={(event) => { setTechCard((current) => ({ ...current, input: event.target.value })); setTechRelayMessage('') }}
                        disabled={isAutoPipelineRunning}
                        className="min-h-[180px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:bg-[var(--pp-surface-2)] disabled:text-ink-400"
                        placeholder="先生成或粘贴 PRD，再整理成更稳的技术方案。"
                      />
                    </label>
                    {techRelayMessage ? <p className="text-[11px] text-ink-500" data-testid="tech-relay-message">{techRelayMessage}</p> : null}
                    <div className="space-y-3">
                      <StreamOrMarkdown streamText={techCard.streamText} markdown={techCard.markdown} />
                      {techCard.data ? (
                        <div className="space-y-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <button
                              type="button"
                              onClick={() => bringTechPlanToTaskPlanner(techCard.data?.technical_plan_markdown || techCard.markdown)}
                              className="pp-btn-primary"
                            >
                              拆解任务
                            </button>
                            <details className="relative">
                              <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                              <div className="absolute left-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                                <button
                                  type="button"
                                  onClick={() => openMemoryDraft({ title: '技术偏好', category: 'architecture_rule', content: techCard.data?.technical_plan_markdown || techCard.markdown, tagsText: '', pinned: false, scope: 'project' })}
                                  className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                                >
                                  沉淀技术偏好
                                </button>
                              </div>
                            </details>
                          </div>
                          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">前端变化</h4>
                              {renderArray(techCard.data.frontend_changes, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">后端变化</h4>
                              {renderArray(techCard.data.backend_changes, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">数据 / 状态</h4>
                              {renderArray(techCard.data.data_and_state_changes, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">实现风险</h4>
                              {renderArray(techCard.data.implementation_risks, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">推荐顺序</h4>
                              {renderArray(techCard.data.recommended_order, '暂无')}
                            </div>
                          </div>
                        </div>
                      ) : null}
                    </div>
                  </div>
                </GeneratorCard>
              ) : null}
            </div>
            ) : (
              <div className="space-y-3">
                <p className="text-[12px] leading-5 text-ink-300">将基于当前 PRD 生成，整理页面、接口、数据、状态和风险。</p>
                {(techCard.markdown.trim() || councilCard.markdown.trim() || apData) ? (
                  <button
                    type="button"
                    onClick={() => { setWorkspaceView('build'); setBuildStage('tech') }}
                    className="rounded-full border border-[var(--pp-border)] bg-white px-3 py-1.5 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
                  >
                    查看技术方案
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => bringInputToRoundtable('tech_plan', techCard.markdown || ideaCard.markdown)}
                  className="pp-relay"
                >
                  送上圆桌
                </button>
              </div>
            )}
          </WorkbenchChainSection>
          <WorkbenchChainSection
            step="04"
            title="任务拆解"
            description="将基于当前技术方案拆解为可执行的开发任务。"
            active={activeWorkbenchSection === 'tasks'}
            alwaysExpand={isWorkbenchView}
            done={!!specCard.markdown.trim()}
            helperText="任务拆解段当前只在激活时挂载旧卡片与旧任务面板；未激活时先显示轻量占位。"
            ctaLabel="进入任务拆解"
            onCta={() => {
              setWorkspaceView('build')
              setBuildStage('tasks')
            }}
          >
            {activeWorkbenchSection === 'tasks' ? (
            <div className="space-y-3">
               <WorkflowSwitcher
                title="当前阶段"
                dataTestId="workflow-switcher-build"
                 tabs={[
                   { id: 'tech', label: '技术方案', description: '先整理页面、接口、数据、状态和风险。' },
                   { id: 'tasks', label: '任务拆解', description: '把技术方案切成可执行小任务。' },
                 ]}
                 activeId={buildStage}
                 onSelect={(value) => setBuildStage(value as BuildStage)}
               />
              <div className="space-y-3">
                <GeneratorCard
                  step="03"
                  title="技术方案拆任务"
                  description="优先基于技术方案拆任务；如果你还没补方案，也兼容直接从 PRD 开始。"
                  status={specCard.status}
                  error={specCard.error}
                  nextAction={specCard.nextAction}
                  onGenerate={runSpecToTasks}
                  generateDisabled={isAutoPipelineInterlocked}
                  onCopy={async () => copyText(specCard.markdown)}
                  copyLabel="复制任务列表"
                  copyDisabled={!specCard.markdown.trim()}
                >
                  <div className="space-y-4">
                    <label className="block">
                      <span className="mb-2 block text-sm font-medium text-ink-700">技术方案 / PRD</span>
                      <textarea
                        value={specCard.input}
                        onChange={(event) => { setSpecCard((current) => ({ ...current, input: event.target.value })); setTasksRelayMessage('') }}
                        disabled={isAutoPipelineRunning}
                        className="min-h-[180px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:bg-[var(--pp-surface-2)] disabled:text-ink-400"
                        placeholder="优先使用技术方案，也兼容直接粘贴 PRD。"
                      />
                    </label>
                    {tasksRelayMessage ? <p className="text-[11px] text-ink-500" data-testid="tasks-relay-message">{tasksRelayMessage}</p> : null}
                    <div className="space-y-3">
                      <StreamOrMarkdown streamText={specCard.streamText} markdown={specCard.markdown} />
                      {specCard.data?.tasks?.length ? (
                        <div className="space-y-3">
                          {specCard.data.tasks.map((task, i) => (
                            <div
                              key={task.id}
                              role="button"
                              tabIndex={0}
                              onClick={() => setSelectedSpecTaskIndex(i)}
                              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setSelectedSpecTaskIndex(i) }}
                              className={`w-full cursor-pointer rounded-lg border p-4 text-left transition ${
                                selectedSpecTaskIndex === i
                                  ? 'border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)]/80'
                                  : 'border-[var(--pp-border)] bg-[var(--pp-surface-1)] hover:border-[var(--pp-border-strong)]'
                              }`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-3">
                                <h4 className="text-sm font-semibold text-ink-900">{task.id}. {task.title}</h4>
                                <button
                                  type="button"
                                  className="pp-relay"
                                  onClick={(e) => { e.stopPropagation(); void copyText(task.coding_prompt) }}
                                >
                                  复制编码提示词
                                </button>
                                <button
                                  type="button"
                                  className="pp-relay"
                                  onClick={(e) => { e.stopPropagation(); void copyText(task.acceptance_criteria.join('\n')) }}
                                  disabled={!task.acceptance_criteria.length}
                                >
                                  复制验收标准
                                </button>
                              </div>
                              <p className="mt-2 text-sm leading-6 text-ink-600">{task.goal}</p>
                              <div className="mt-3 grid gap-3 md:grid-cols-2">
                                <div>
                                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-[var(--pp-accent)]">相关文件</div>
                                  {renderArray(task.affected_files, '暂无')}
                                </div>
                                <div>
                                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-[var(--pp-accent)]">验收标准</div>
                                  {renderArray(task.acceptance_criteria, '暂无')}
                                </div>
                              </div>
                            </div>
                          ))}
                          {selectedSpecTaskIndex !== null ? (
                            <button
                              type="button"
                              onClick={() => {
                                const task = specCard.data!.tasks[selectedSpecTaskIndex]
                                setTaskCard(createInputOnlyCardState(formatTaskForPrompt(task)))
                                setTaskRelatedFiles(task.affected_files.join('\n'))
                                focusExecuteWorkspace('prompt')
                              }}
                              className="pp-relay-advance"
                            >
                              ↓ 用选中任务生成编码提示词
                            </button>
                          ) : (
                            <p className="text-xs text-ink-500">点击上方任务卡片选中，再带入编码提示词</p>
                          )}
                        </div>
                      ) : null}
                      {specCard.status === 'success' && !specCard.data?.tasks?.length ? (
                        <p className="text-xs leading-5 text-ink-400">未能拆解出任务，请检查输入内容是否包含完整的技术方案或 PRD。</p>
                      ) : null}
                    </div>
                  </div>
                </GeneratorCard>
                {specCard.status === 'success' && specCard.markdown.trim() ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" onClick={() => { setTaskCard(createInputOnlyCardState(specCard.markdown)); focusExecuteWorkspace('prompt') }} className="pp-relay-advance">↓ 带入任务列表，选一条生成提示词</button>
                    <button type="button" onClick={() => { setTaskCard(createInputOnlyCardState(specCard.markdown)); focusExecuteWorkspace('prompt') }} className="pp-btn-primary">生成编码提示</button>
                    <details className="relative">
                      <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                      <div className="absolute left-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                        <button type="button" onClick={() => openMemoryDraft({ title: '任务决策', category: 'decision', content: specCard.markdown, tagsText: '', pinned: false, scope: 'project' })} className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]">沉淀任务决策</button>
                      </div>
                    </details>
                  </div>
                ) : null}
                <TaskPanel
                  loading={historyStatus === 'loading'}
                  error={historyError}
                  items={taskItems}
                  selectedId={selectedTaskId}
                  selectedTask={selectedTaskDetail}
                  selectedLoading={taskDetailLoading}
                  selectedError={taskDetailError}
                  statusPendingId={statusPendingId}
                  filter={taskStatusFilter}
                  onRefresh={handleTaskRefresh}
                  onFilterChange={setTaskStatusFilter}
                  onSelect={handleTaskSelect}
                  onUpdateTaskStatus={(recordId, status) => void updateTaskStatus(recordId, status)}
                />
              </div>
            </div>
            ) : (
              <div className="space-y-3">
                <p className="text-[12px] leading-5 text-ink-300">将基于当前技术方案拆解为可执行的开发任务。</p>
                {specCard.markdown.trim() ? (
                  <button
                    type="button"
                    onClick={() => { setWorkspaceView('build'); setBuildStage('tasks') }}
                    className="rounded-full border border-[var(--pp-border)] bg-white px-3 py-1.5 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
                  >
                    查看任务拆解
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => bringInputToRoundtable('task', specCard.markdown)}
                  className="pp-relay"
                >
                  送上圆桌
                </button>
              </div>
            )}
          </WorkbenchChainSection>
        </div>
      ) : null}

      {isWorkbenchView ? (
        <div className="mt-4 space-y-4">
          <WorkbenchChainSection
            step="05"
            title="执行与交付"
            description="编码提示 · 代码审查 · 测试清单 · 版本复盘"
            active={activeWorkbenchSection === 'delivery'}
            alwaysExpand={isWorkbenchView}
            done={!!taskCard.markdown.trim() || !!reviewCard.markdown.trim() || !!qaCard.markdown.trim() || !!releaseCard.markdown.trim()}
            variant="terminal"
            helperText="执行与交付还未激活，点击按钮进入。"
            activeNote={workbenchDeliveryNote}
          >
            <div className="space-y-3">
              <div className="inline-flex items-stretch divide-x divide-[var(--pp-border)] rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] text-[11px]">
                <div className={`px-3 py-1.5 ${taskCard.markdown.trim() ? 'text-emerald-600' : 'text-ink-400'}`}>编码提示 {taskCard.markdown.trim() ? '✓' : '—'}</div>
                <div className={`px-3 py-1.5 ${reviewCard.markdown.trim() ? 'text-emerald-600' : 'text-ink-400'}`}>代码审查 {reviewCard.markdown.trim() ? '✓' : '—'}</div>
                <div className={`px-3 py-1.5 ${qaCard.markdown.trim() ? 'text-emerald-600' : 'text-ink-400'}`}>测试清单 {qaCard.markdown.trim() ? '✓' : '—'}</div>
                <div className={`px-3 py-1.5 ${releaseCard.markdown.trim() ? 'text-emerald-600' : 'text-ink-400'}`}>版本复盘 {releaseCard.markdown.trim() ? '✓' : '—'}</div>
              </div>
              {activeWorkbenchSection !== 'delivery' ? (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => focusDeliveryTarget(deliveryAction.target)}
                    className="pp-btn-primary"
                  >
                    {deliveryAction.label}
                  </button>
                  <details className="relative">
                    <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                    <div className="absolute left-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                      <button type="button" onClick={() => focusExecuteWorkspace('prompt')} className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]">编码提示</button>
                      <button type="button" onClick={() => focusExecuteWorkspace('review')} className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]">代码审查</button>
                      <button type="button" onClick={() => focusFinishWorkspace('qa')} className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]">测试清单</button>
                      <button type="button" onClick={() => focusFinishWorkspace('release')} className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]">版本复盘</button>
                    </div>
                  </details>
                </div>
              ) : null}
            {workspaceView === 'execute' ? (
              <div className="space-y-4">
                <WorkflowSwitcher
                  title="当前阶段"
                  dataTestId="workflow-switcher-execute"
                  tabs={[
                    { id: 'prompt', label: '编码提示词', description: '把任务转成可直接交给编码工具的 prompt。' },
                    { id: 'review', label: '代码审查', description: '完成编码后检查风险和缺漏。' },
                  ]}
                  activeId={executeStage}
                  onSelect={(value) => setExecuteStage(value as ExecuteStage)}
                />
                {executeStage === 'prompt' ? (
                  <>
                    <GeneratorCard
                      step="04"
                      title="任务生成编码提示词"
                      description="把单个任务转换成能直接粘贴给编码工具的提示词。"
                      status={taskCard.status}
                      error={taskCard.error}
                      nextAction={taskCard.nextAction}
                      onGenerate={runTaskToCodingPrompt}
                      onCopy={async () => copyText(taskCard.data?.coding_prompt || taskCard.markdown)}
                      copyLabel="复制编码提示词"
                      copyDisabled={!taskCard.markdown.trim()}
                    >
                      <div className="space-y-4">
                        <label className="block">
                          <span className="mb-2 block text-sm font-medium text-ink-700">任务描述</span>
                          <textarea
                            value={taskCard.input}
                            onChange={(event) => setTaskCard((current) => ({ ...current, input: event.target.value }))}
                            className="min-h-[160px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                            placeholder="粘贴某一个任务，必要时附上文件名或上下文。"
                          />
                          {taskCard.input.trim().includes('\n') ? (
                            <p className="mt-1.5 text-xs text-[var(--pp-warning)]">已带入任务列表，请保留其中一条任务再生成提示词。</p>
                          ) : null}
                        </label>
                        <label className="block">
                          <span className="mb-2 block text-sm font-medium text-ink-700">相关文件</span>
                          <textarea
                            value={taskRelatedFiles}
                            onChange={(event) => setTaskRelatedFiles(event.target.value)}
                            className="min-h-[110px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                            placeholder={`每行一个文件路径，例如：
backend/app/routes/parliament.py
frontend/src/App.tsx`}
                          />
                        </label>
                        <div className="space-y-3">
                          {taskCard.status === 'success' && taskCard.markdown.trim() ? (
                            <div className="rounded-lg border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)]/50 p-4">
                              <div className="mb-2 flex items-center gap-2">
                                <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--pp-accent)]">可交付</span>
                                <span className="rounded-full bg-[var(--pp-accent-soft)] px-2 py-0.5 text-[11px] text-[var(--pp-accent)]">复制给 Cursor / Codex</span>
                              </div>
                              <MarkdownOutput value={taskCard.markdown} />
                            </div>
                          ) : (
                            <StreamOrMarkdown streamText={taskCard.streamText} markdown={taskCard.markdown} />
                          )}
                          {taskCard.data?.checklist?.length ? (
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">执行检查清单</div>
                              <ol className="space-y-1">
                                {taskCard.data.checklist.map((item, i) => (
                                  <li key={i} className="flex items-start gap-2 text-sm text-ink-700">
                                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[var(--pp-surface-3)] text-[10px] font-bold text-ink-500">{i + 1}</span>
                                    <span>{item}</span>
                                  </li>
                                ))}
                              </ol>
                            </div>
                          ) : null}
                        </div>
                      </div>
                    </GeneratorCard>
                    {taskCard.status === 'success' && taskCard.markdown.trim() ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => { setReviewOriginalTask(taskCard.input.trim()); setReviewAcceptanceCriteria(taskCard.input.includes('验收标准') ? taskCard.input.split('\n').filter(l => l.trim().startsWith('-')).map(l => l.trim().slice(1).trim()).join('\n') : ''); focusExecuteWorkspace('review') }}
                          className="pp-btn-primary"
                        >
                          进入代码审查
                        </button>
                        <details className="relative">
                          <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                          <div className="absolute left-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                            <button
                              type="button"
                              onClick={async () => copyText(taskCard.markdown)}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              复制提示词
                            </button>
                            <button
                              type="button"
                              onClick={() => openArchiveView('delivery')}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              加入交付包
                            </button>
                          </div>
                        </details>
                      </div>
                    ) : null}
                  </>
                ) : null}
                {executeStage === 'review' ? (
                  <>
                    <GeneratorCard
                      step="05"
                      title="代码审查"
                      description="粘贴任务、验收标准和 diff / code，获取审查结论。"
                      status={reviewCard.status}
                      error={reviewCard.error}
                      nextAction={reviewCard.nextAction}
                      onGenerate={runReviewCodeChange}
                      onCopy={async () => copyText(reviewCard.data?.conclusion || reviewCard.markdown)}
                      copyLabel="复制结论"
                      copyDisabled={!reviewCard.markdown.trim()}
                    >
                      <div className="space-y-4">
                        <label className="block">
                          <span className="mb-2 block text-sm font-medium text-ink-700">原始任务</span>
                          <textarea
                            value={reviewOriginalTask}
                            onChange={(event) => setReviewOriginalTask(event.target.value)}
                            className="min-h-[120px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                            placeholder="写清楚这次修改的目标任务。"
                          />
                        </label>
                        <label className="block">
                          <span className="mb-2 block text-sm font-medium text-ink-700">验收标准</span>
                          <textarea
                            value={reviewAcceptanceCriteria}
                            onChange={(event) => setReviewAcceptanceCriteria(event.target.value)}
                            className="min-h-[120px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                            placeholder={`每行一个验收标准。
例如：页面可打开
例如：接口返回符合契约`}
                          />
                        </label>
                        <label className="block">
                          <span className="mb-2 flex items-center justify-between gap-3 text-sm font-medium text-ink-700">
                            <span>diff / code</span>
                            <button
                              type="button"
                              disabled={!currentProjectId || repositoryReadPending}
                              onClick={() => void handleReadProjectRepository()}
                              className="pp-btn-ghost text-[11px] px-2.5 py-1 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {repositoryReadPending ? '读取中...' : '读取本地仓库 diff'}
                            </button>
                          </span>
                          <textarea
                            value={reviewDiff}
                            onChange={(event) => {
                              setReviewDiff(event.target.value)
                              setReviewDiffSource('manual_paste')
                              setReviewDiffSourceRef('')
                            }}
                            className="min-h-[200px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                            placeholder="粘贴本次修改的关键 diff、代码片段或文件内容。"
                          />
                          {reviewDiffSource === 'local_git' && reviewDiffSourceRef ? (
                            <p className="mt-1.5 text-xs text-ink-400">来源：只读 git · {reviewDiffSourceRef}</p>
                          ) : null}
                          {repositoryReadError ? <p className="mt-1.5 text-xs text-red-700">{repositoryReadError}</p> : null}
                        </label>
                        <div className="space-y-3">
                          {reviewCard.data ? (
                            <div className={`rounded-lg border px-4 py-3 text-sm font-semibold ${
                              reviewCard.data.passed
                                ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                                : 'border-red-200 bg-red-50 text-red-700'
                            }`}>
                              审查结论：{reviewCard.data.passed ? '通过' : '未通过'}
                            </div>
                          ) : null}
                          <StreamOrMarkdown streamText={reviewCard.streamText} markdown={reviewCard.markdown} />
                          {reviewCard.data ? (
                            <div className="grid gap-3 md:grid-cols-3">
                              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
                                <h4 className="mb-2 text-sm font-semibold text-emerald-700">已完成</h4>
                                {renderArray(reviewCard.data.completed, '暂无')}
                              </div>
                              <div className="rounded-lg border border-red-200 bg-red-50 p-4">
                                <h4 className="mb-2 text-sm font-semibold text-red-700">必须修复</h4>
                                {renderArray(reviewCard.data.must_fix, '暂无')}
                              </div>
                              <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                                <h4 className="mb-2 text-sm font-semibold text-ink-900">建议优化</h4>
                                {renderArray(reviewCard.data.suggestions, '暂无')}
                              </div>
                            </div>
                          ) : null}
                          {reviewCard.data && !reviewCard.data.passed && reviewCard.data.must_fix.length > 0 ? (
                            <div className="rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4 space-y-3">
                              <div className="flex items-center justify-between gap-3">
                                <div>
                                  <div className="text-sm font-semibold text-ink-900">修复提示词</div>
                                  <div className="mt-1 text-xs text-ink-500">根据 must_fix 列表生成可直接粘贴的修复指令</div>
                                </div>
                                <button
                                  type="button"
                                  data-testid="generate-fix-prompt-button"
                                  disabled={fixPromptLoading}
                                  onClick={() => void handleFixPrompt()}
                                  className="shrink-0 rounded-full bg-[var(--pp-accent)] px-4 py-1.5 text-xs font-medium text-white transition hover:bg-[var(--pp-accent-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {fixPromptLoading ? '生成中...' : '生成修复提示词'}
                                </button>
                              </div>
                              {fixPromptError ? <p className="text-xs text-red-700">{fixPromptError}</p> : null}
                              {fixPromptData ? (
                                <div className="space-y-2">
                                  <textarea
                                    readOnly
                                    data-testid="fix-prompt-output"
                                    value={fixPromptData.fix_prompt}
                                    className="min-h-[200px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => void copyText(fixPromptData.fix_prompt)}
                                    className="rounded-md border border-[var(--pp-border)] bg-white/80 px-2.5 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
                                  >
                                    复制修复提示词
                                  </button>
                                </div>
                              ) : null}
                            </div>
                          ) : null}
                        </div>
                      </div>
                    </GeneratorCard>
                    {reviewCard.markdown.trim() ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => focusFinishWorkspace('qa')}
                          className="pp-btn-primary"
                        >
                          生成测试清单
                        </button>
                        <details className="relative">
                          <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                          <div className="absolute left-0 top-full z-10 mt-1 min-w-[160px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                            <button
                              type="button"
                              onClick={() => { setReleaseReviewSummary(reviewCard.markdown); setReleaseRelayMessage('审查结论已自动带入收尾复盘'); setWorkspaceView('finish'); setFinishStage('release') }}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              进入收尾复盘
                            </button>
                            <button
                              type="button"
                              onClick={() => { setSpecCard(createInputOnlyCardState(reviewCard.markdown)); focusBuildWorkspace('tasks') }}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              生成修复任务
                            </button>
                            <button
                              type="button"
                              onClick={() => openMemoryDraft({ title: '审查决策记录', category: 'risk', content: reviewCard.markdown, tagsText: '', pinned: false, scope: 'project' })}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              沉淀为决策记录
                            </button>
                            <button
                              type="button"
                              onClick={() => openArchiveView('delivery')}
                              className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                            >
                              加入交付包
                            </button>
                          </div>
                        </details>
                      </div>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}
            {workspaceView === 'finish' ? (
              <div className="space-y-4">
                <WorkflowSwitcher
                  title="当前阶段"
                  dataTestId="workflow-switcher-finish"
                  tabs={[
                    { id: 'qa', label: '测试验收', description: '确认功能是否真的可交付。' },
                    { id: 'release', label: '版本复盘', description: '梳理本次交付与下一步沉淀。' },
                  ]}
                  activeId={finishStage}
                  onSelect={(value) => setFinishStage(value as FinishStage)}
                />
                {finishStage === 'qa' ? (
                  <GeneratorCard
                    step="06"
                    title="测试验收清单"
                    description="基于 PRD、任务或已完成改动，生成可直接执行的测试验收清单。"
                    status={qaCard.status}
                    error={qaCard.error}
                    nextAction={qaCard.nextAction}
                    onGenerate={runTestChecklist}
                    onCopy={async () => copyText(qaCard.data?.qa_checklist || qaCard.markdown)}
                    copyLabel="复制测试清单"
                    copyDisabled={!qaCard.markdown.trim()}
                  >
                    <div className="space-y-4">
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">功能名称</span>
                        <input
                          value={qaFeatureName}
                          onChange={(event) => setQaFeatureName(event.target.value)}
                          className="w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="例如：历史记录与回填"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">PRD</span>
                        <textarea
                          value={qaPrd}
                          onChange={(event) => setQaPrd(event.target.value)}
                          className="min-h-[140px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="可选：粘贴 PRD，帮助补充验证范围。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">任务 / 改动描述</span>
                        <textarea
                          value={qaTasks}
                          onChange={(event) => setQaTasks(event.target.value)}
                          className="min-h-[120px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="可选：粘贴任务列表或关键任务。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">已完成改动描述</span>
                        <textarea
                          value={qaChangeSummary}
                          onChange={(event) => setQaChangeSummary(event.target.value)}
                          className="min-h-[120px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="至少填写 PRD、任务或改动描述中的一个。"
                        />
                      </label>
                      <div className="space-y-3">
                        <StreamOrMarkdown streamText={qaCard.streamText} markdown={qaCard.markdown} />
                        {qaCard.data ? (
                          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">核心路径</h4>
                              {renderArray(qaCard.data.core_paths, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">手动步骤</h4>
                              {renderArray(qaCard.data.manual_steps, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">边界条件</h4>
                              {renderArray(qaCard.data.edge_cases, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">回归检查</h4>
                              {renderArray(qaCard.data.regression_checks, '暂无')}
                            </div>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </GeneratorCard>
                ) : null}
                {finishStage === 'qa' && qaCard.markdown.trim() ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => focusFinishWorkspace('release')}
                      className="pp-btn-primary"
                    >
                      生成版本复盘
                    </button>
                  </div>
                ) : null}
                {finishStage === 'release' ? (
                  <GeneratorCard
                    step="07"
                    title="版本复盘"
                    description="对本次功能交付做简洁复盘，并提炼值得沉淀到产品记忆的内容。"
                    status={releaseCard.status}
                    error={releaseCard.error}
                    nextAction={releaseCard.nextAction}
                    onGenerate={runReleaseReview}
                    onCopy={async () => copyText(releaseCard.data?.release_review || releaseCard.markdown)}
                    copyLabel="复制版本复盘"
                    copyDisabled={!releaseCard.markdown.trim()}
                  >
                    <div className="space-y-4">
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">功能名称</span>
                        <input
                          value={releaseFeatureName}
                          onChange={(event) => setReleaseFeatureName(event.target.value)}
                          className="w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="例如：任务状态与历史回填"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">已完成内容</span>
                        <textarea
                          value={releaseCompletedWork}
                          onChange={(event) => setReleaseCompletedWork(event.target.value)}
                          className="min-h-[120px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="写清楚这次已经完成的内容。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">未完成内容</span>
                        <textarea
                          value={releasePendingWork}
                          onChange={(event) => setReleasePendingWork(event.target.value)}
                          className="min-h-[100px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="写清楚还没做完的部分。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">风险 / 已知问题</span>
                        <textarea
                          value={releaseKnownIssues}
                          onChange={(event) => setReleaseKnownIssues(event.target.value)}
                          className="min-h-[100px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="记录已知风险和未解决问题。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">后续建议</span>
                        <textarea
                          value={releaseNextSuggestions}
                          onChange={(event) => setReleaseNextSuggestions(event.target.value)}
                          className="min-h-[100px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="例如：下一步优先做什么。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">测试清单 / 结果</span>
                        <textarea
                          value={releaseQaChecklist}
                          onChange={(event) => setReleaseQaChecklist(event.target.value)}
                          className="min-h-[100px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="可选：贴入测试清单或测试结论。"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-2 block text-sm font-medium text-ink-700">审查结论</span>
                        <textarea
                          value={releaseReviewSummary}
                          onChange={(event) => { setReleaseReviewSummary(event.target.value); setReleaseRelayMessage('') }}
                          className="min-h-[100px] w-full rounded-lg border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                          placeholder="可选：贴入代码审查结论。"
                        />
                      </label>
                      {releaseRelayMessage ? <p className="text-[11px] text-ink-500" data-testid="release-relay-message">{releaseRelayMessage}</p> : null}
                      <div className="space-y-3">
                        <StreamOrMarkdown streamText={releaseCard.streamText} markdown={releaseCard.markdown} />
                        {releaseCard.data ? (
                          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">本次完成</h4>
                              {renderArray(releaseCard.data.completed_summary, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">尚未完成</h4>
                              {renderArray(releaseCard.data.remaining_work, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">风险</h4>
                              {renderArray(releaseCard.data.risks, '暂无')}
                            </div>
                            <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                              <h4 className="mb-2 text-sm font-semibold text-ink-900">建议写入记忆</h4>
                              {releaseCard.data.memory_items.length ? (
                                <div className="space-y-2">
                                  <p className="text-xs leading-5 text-ink-500">点击建议即可沉淀到 Product Memory。</p>
                                  {releaseCard.data.memory_items.map((suggestion, index) => {
                                    const sourceRecordId = resolveReleaseReviewSourceRecordId(
                                      releaseFeatureName,
                                      releaseCard.data?.history_record_id,
                                    )
                                    const saved = memoryLookupItems.some(
                                      (memoryItem) =>
                                        memoryItem.source_type === 'release_review' &&
                                        memoryItem.source_record_id === sourceRecordId &&
                                        memoryItem.summary.trim() === suggestion.trim(),
                                    )
                                    return (
                                      <div
                                        key={`${index}-${suggestion}`}
                                        data-testid={`release-memory-item-${index}`}
                                        className="flex items-start justify-between gap-3 rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2"
                                      >
                                        <p className="text-sm leading-6 text-ink-700">{suggestion}</p>
                                        <button
                                          type="button"
                                          disabled={memorySavePending || saved}
                                          onClick={() => void handleReleaseReviewMemoryAppend(suggestion)}
                                          className="shrink-0 rounded-md border border-[var(--pp-border)] bg-white/80 px-2.5 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] disabled:cursor-not-allowed disabled:opacity-40"
                                        >
                                          {saved ? '已追加' : '追加到产品记忆'}
                                        </button>
                                      </div>
                                    )
                                  })}
                                </div>
                              ) : (
                                <p className="text-sm text-ink-500">暂无可沉淀内容</p>
                              )}
                            </div>
                          </div>
                        ) : null}
                        {releaseCard.data ? (
                          <div className="flex flex-wrap items-center gap-2 pt-2">
                            <button
                              type="button"
                              onClick={() => openMemoryDraft({ title: '收尾复盘', category: 'decision', content: releaseCard.markdown, tagsText: '', pinned: false, scope: 'project' })}
                              className="pp-btn-primary"
                            >
                              沉淀本次决策
                            </button>
                            <details className="relative">
                              <summary className="pp-relay list-none cursor-pointer select-none">更多操作 ▾</summary>
                              <div className="absolute left-0 top-full z-10 mt-1 min-w-[160px] rounded-xl border border-[var(--pp-border)] bg-white py-1 shadow-lg">
                                {selectedTaskId ? (
                                  <button
                                    type="button"
                                    data-testid="mark-task-done-from-release"
                                    disabled={statusPendingId === selectedTaskId}
                                    onClick={() => void updateTaskStatus(selectedTaskId, 'done')}
                                    className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)] disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    {statusPendingId === selectedTaskId ? '处理中...' : '标记任务完成'}
                                  </button>
                                ) : null}
                                <button
                                  type="button"
                                  onClick={() => { void handleBuildDelivery(); openArchiveView('delivery') }}
                                  className="w-full px-4 py-2 text-left text-sm text-ink-700 hover:bg-[var(--pp-surface-2)]"
                                >
                                  生成交付包
                                </button>
                              </div>
                            </details>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </GeneratorCard>
                ) : null}
              </div>
            ) : null}
            </div>
          </WorkbenchChainSection>
        </div>
      ) : null}
      {workspaceView === 'parliament' ? (
        <div className="space-y-4">
          <div>
            <div className="pp-label text-[var(--pp-accent)]">决策工作台</div>
            <h2 aria-label="Parliament Lite" className="mt-0.5 text-lg font-semibold text-ink-900">开始需求辩论</h2>
          </div>
          <GeneratorCard
              step="◎"
              title=""
              description=""
              status={apLoading ? 'loading' : apData ? 'success' : apError ? 'error' : 'idle'}
              error={apError}
              nextAction=""
              onGenerate={runAgentParliament}
              onCancel={cancelAgentParliament}
              generateLabel="开始需求辩论"
              showGenerateAction={!apData}
            >
              <AgentParliamentPanel
                apInputText={apInputText}
                apInputKind={apInputKind}
                apMode={apMode}
                apModels={apModels}
                apContextualMemory={apContextualMemory}
                onApInputTextChange={setApInputText}
                onApInputKindChange={(v) => setApInputKind(v)}
                onApModeChange={setApMode}
                onApModelsChange={setApModels}
                onApContextualMemoryChange={setApContextualMemory}
                apStreamProgress={apStreamProgress}
                apCurrentStageLabel={apCurrentStageLabel}
                apData={apData}
                apLoading={apLoading}
                apError={apError}
                apCopyMessage={apCopyMessage}
                apRelayMessage={apRelayMessage}
                apHistoryMessage={apHistoryMessage}
                onRegenerate={runAgentParliament}
                onCancel={cancelAgentParliament}
                onCopyFinalAnswer={() => { void copyText(apData?.codex_prompt ?? ''); setApCopyMessage('已复制'); setTimeout(() => setApCopyMessage(''), 2000) }}
                onSaveHistory={() => { setApHistoryMessage('已保存到历史'); void loadHistory() }}
                onSaveToMemory={() => apData && openPrefilledMemoryDraft(buildAgentParliamentMemoryDraft(apData), '已生成多人决策 Memory 建议，可继续编辑后保存')}
                onContinueWithAssumptions={() => {
                  const nextContext = [
                    apContextualMemory.trim(),
                    '基于明确假设继续：对尚未确认的信息采用最小可行假设，并在 Codex Brief 的风险和假设中标记。',
                  ].filter(Boolean).join('\n\n')
                  setApContextualMemory(nextContext)
                  void runAgentParliament(nextContext)
                }}
              />
          </GeneratorCard>
        </div>
      ) : null}
      {workspaceView === 'delivery' ? (
        <section className="pp-card overflow-hidden">
          <div className="border-b border-[var(--pp-border)] px-5 py-4">
            <div className="pp-label text-[var(--pp-accent)]">Delivery Package</div>
            <h2 className="mt-1 text-lg font-semibold text-ink-900">交付包</h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-ink-600">
              汇总当前会话的 PRD、任务、编码提示词、审查结论、测试清单和复盘，生成可复制给 Cursor / Codex / GitHub Issue 的交付文档。
            </p>
          </div>
          <div className="space-y-4 p-5">
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                data-testid="build-delivery-package-button"
                disabled={deliveryPackageLoading}
                onClick={() => void handleBuildDelivery()}
                className="rounded-full bg-ink-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-ink-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {deliveryPackageLoading ? '生成中...' : '生成交付包'}
              </button>
              {deliveryPackage ? (
                <button
                  type="button"
                  onClick={() => void copyText(deliveryPackage.markdown)}
                  className="pp-relay"
                >
                  复制 Markdown
                </button>
              ) : null}
            </div>
            <div className="grid gap-3 md:grid-cols-4 text-xs text-ink-500">
              <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                PRD：{ideaCard.markdown.trim() ? '✓ 已生成' : '—'}
              </div>
              <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                编码提示词：{taskCard.markdown.trim() ? '✓ 已生成' : '—'}
              </div>
              <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                审查：{reviewCard.markdown.trim() ? (reviewCard.data?.passed ? '✓ 通过' : '✗ 未通过') : '—'}
              </div>
              <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                复盘：{releaseCard.markdown.trim() ? '✓ 已生成' : '—'}
              </div>
            </div>
            {deliveryPackage ? (
              <div>
                <div className="mb-2 text-sm font-semibold text-ink-900">交付包内容</div>
                <textarea
                  readOnly
                  data-testid="delivery-package-output"
                  value={deliveryPackage.markdown}
                  className="min-h-[420px] w-full rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
                />
              </div>
            ) : (
              <p className="text-sm text-ink-500">
                点击「生成交付包」，系统会自动汇总当前会话中已生成的内容。
              </p>
            )}
          </div>
        </section>
      ) : null}
      {workspaceView === 'settings' ? (
        <SettingsPanel />
      ) : null}
      {workspaceView === 'archive' ? (
        <div className="space-y-4">
          <div className="flex gap-0 border-b border-[var(--pp-border)]">
            {[
              { id: 'memory' as const, label: '知识库' },
              { id: 'history' as const, label: '历史' },
              { id: 'delivery' as const, label: '交付包' },
              { id: 'workflow' as const, label: '旧工作流' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                data-testid={`archive-tab-${tab.id}`}
                onClick={() => {
                  if (tab.id === 'workflow') {
                    openLegacyWorkflow()
                    return
                  }
                  setArchiveTab(tab.id)
                }}
                className={`px-4 py-2 text-xs font-medium transition border-b-2 -mb-px ${
                  archiveTab === tab.id
                    ? 'border-ink-800 text-ink-900 font-semibold'
                    : 'border-transparent text-ink-500 hover:text-ink-700'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
          {archiveTab === 'memory' ? (
            <ProductMemoryBox
              aggregateValue={memoryContext}
              collapsed={memoryCollapsed}
              loading={memoryLoading}
              error={memoryError}
              savePending={memorySavePending}
              message={memoryMessage}
              items={memoryItems}
              selectedItemId={selectedMemoryItemId}
              selectedItem={selectedMemoryItem}
              selectedSourceSummary={selectedMemorySourceSummary}
              editorMode={memoryEditorMode}
              filters={{
                category: memoryFilters.category || '',
                status: memoryFilters.status || '',
                pinned: memoryFilters.pinned || 'all',
                tag: memoryFilters.tag || '',
              }}
              draft={memoryDraft}
              appendText={memoryAppendText}
              mergeSelectedIds={mergeSelectedIds}
              mergeTitle={mergeTitle}
              mergeCategory={mergeCategory}
              conflictWarning={conflictWarning}
              conflictItems={conflictItems}
              onConflictDismiss={clearMemoryConflict}
              onConflictProceed={() => void handleMemorySave(true)}
              onToggle={() => setMemoryCollapsed((current) => !current)}
              onRefresh={() => void refreshMemory()}
              onCreateNew={handleMemoryCreateNew}
              onSelectItem={handleMemorySelect}
              onToggleMergeSelection={toggleMergeSelection}
              onFilterChange={(key, value) =>
                setMemoryFilter(key, value)
              }
              onDraftChange={(key, value) =>
                setMemoryDraft((current) => ({ ...current, [key]: value }))
              }
              onAppendTextChange={setMemoryAppendText}
              onMergeTitleChange={setMergeTitle}
              onMergeCategoryChange={setMergeCategory}
              onSave={() => void handleMemorySave()}
              onAppend={() => void handleMemoryAppend()}
              onArchive={() => void handleMemoryArchive()}
              onMarkStale={() => void handleMemoryMarkStale()}
              onDelete={() => void handleMemoryDelete()}
              onMerge={() => void handleMemoryMerge()}
            />
          ) : null}
          {archiveTab === 'history' ? (
            <HistoryPanel
              items={historyItems}
              loading={historyStatus === 'loading'}
              error={historyError}
              selectedId={selectedHistoryId}
              statusPendingId={statusPendingId}
              memoryStatusById={historyMemoryStatusById}
              memoryRelationById={historyMemoryRelationById}
              memoryStatusNotice={historyMemoryStatusNotice}
              total={historyTotal}
              hasMore={historyHasMore}
              loadingMore={historyLoadingMore}
              onRefresh={() => void loadHistory()}
              onLoadMore={() => void loadMoreHistory()}
              onSelect={(recordId) => void refillFromHistory(recordId)}
              onAppend={(recordId) => void appendHistoryToMemory(recordId)}
              onContinueAgentParliament={(recordId) => void continueAgentParliamentFromHistory(recordId)}
              onUpdateTaskStatus={(recordId, status) => void updateTaskStatus(recordId, status)}
            />
          ) : null}
          {archiveTab === 'delivery' ? (
            <section className="pp-card overflow-hidden">
              <div className="border-b border-[var(--pp-border)] px-5 py-4">
                <div className="pp-label text-[var(--pp-accent)]">Delivery Package</div>
                <h2 className="mt-1 text-lg font-semibold text-ink-900">交付包</h2>
                <p className="mt-2 max-w-2xl text-sm leading-6 text-ink-600">
                  汇总当前会话的 PRD、任务、编码提示词、审查结论、测试清单和复盘，生成可复制给 Cursor / Codex / GitHub Issue 的交付文档。
                </p>
              </div>
              <div className="space-y-4 p-5">
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    data-testid="build-delivery-package-button"
                    disabled={deliveryPackageLoading}
                    onClick={() => void handleBuildDelivery()}
                    className="rounded-full bg-ink-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-ink-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {deliveryPackageLoading ? '生成中...' : '生成交付包'}
                  </button>
                  {deliveryPackage ? (
                    <button
                      type="button"
                      onClick={() => void copyText(deliveryPackage.markdown)}
                      className="pp-relay"
                    >
                      复制 Markdown
                    </button>
                  ) : null}
                  {deliveryPackage ? (
                    <button
                      type="button"
                      onClick={() => openMemoryDraft({ title: '交付包决策记录', category: 'decision', content: deliveryPackage.markdown, tagsText: '', pinned: false, scope: 'project' })}
                      className="pp-relay"
                    >
                      沉淀本次决策
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => openArchiveView('history')}
                    className="pp-relay"
                  >
                    查看历史
                  </button>
                </div>
                <div className="grid gap-3 md:grid-cols-4 text-xs text-ink-500">
                  <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                    PRD：{ideaCard.markdown.trim() ? '✓ 已生成' : '—'}
                  </div>
                  <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                    编码提示词：{taskCard.markdown.trim() ? '✓ 已生成' : '—'}
                  </div>
                  <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                    审查：{reviewCard.markdown.trim() ? (reviewCard.data?.passed ? '✓ 通过' : '✗ 未通过') : '—'}
                  </div>
                  <div className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2">
                    复盘：{releaseCard.markdown.trim() ? '✓ 已生成' : '—'}
                  </div>
                </div>
                {deliveryPackage ? (
                  <div>
                    <div className="mb-2 text-sm font-semibold text-ink-900">交付包内容</div>
                    <textarea
                      readOnly
                      data-testid="delivery-package-output"
                      value={deliveryPackage.markdown}
                      className="min-h-[420px] w-full rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
                    />
                  </div>
                ) : (
                  <p className="text-sm text-ink-500">
                    点击「生成交付包」，系统会自动汇总当前会话中已生成的内容。
                  </p>
                )}
              </div>
            </section>
          ) : null}
        </div>
      ) : null}
    </WorkspaceShell>
  )
}

export default App
