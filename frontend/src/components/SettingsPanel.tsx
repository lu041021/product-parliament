import { useEffect, useState, type ReactNode } from 'react'
import {
  getModelConfig,
  saveModelConfig,
  testModelConfig,
  type ModelConfigResponse,
} from '../api'
import { friendlyError } from '../statusText'
import { SkeletonRows, ErrorState } from './StatusViews'

type SettingsPanelProps = Record<string, never>

type SaveState = 'idle' | 'saving' | 'saved' | 'error'
type TestState = 'idle' | 'testing' | 'success' | 'error'

export function SettingsPanel(_props: SettingsPanelProps) {
  const [config, setConfig] = useState<ModelConfigResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [apiKeyInput, setApiKeyInput] = useState('')
  const [showApiKey, setShowApiKey] = useState(false)
  const [modelInput, setModelInput] = useState('')
  const [baseUrlInput, setBaseUrlInput] = useState('')

  const [saveState, setSaveState] = useState<SaveState>('idle')
  const [saveMessage, setSaveMessage] = useState('')

  const [testState, setTestState] = useState<TestState>('idle')
  const [testMessage, setTestMessage] = useState('')

  const busy = saveState === 'saving' || testState === 'testing'

  const loadConfig = () => {
    setLoading(true)
    setLoadError('')
    getModelConfig()
      .then((data) => {
        setConfig(data)
        setModelInput(data.model)
        setBaseUrlInput(data.baseUrl)
      })
      .catch((err: unknown) => {
        setLoadError(friendlyError(err, '设置加载失败'))
      })
      .finally(() => {
        setLoading(false)
      })
  }

  useEffect(() => {
    loadConfig()
  }, [])

  const handleSave = async () => {
    setSaveState('saving')
    setSaveMessage('')
    try {
      const result = await saveModelConfig({
        apiKey: apiKeyInput.trim() || undefined,
        model: modelInput.trim() || undefined,
        baseUrl: baseUrlInput.trim() || undefined,
      })
      setSaveState('saved')
      setSaveMessage(result.message)
      setApiKeyInput('')
      const updated = await getModelConfig()
      setConfig(updated)
      setModelInput(updated.model)
      setBaseUrlInput(updated.baseUrl)
    } catch (err: unknown) {
      setSaveState('error')
      setSaveMessage(friendlyError(err, '保存失败'))
    }
  }

  const handleTest = async () => {
    setTestState('testing')
    setTestMessage('')
    try {
      const result = await testModelConfig({
        apiKey: apiKeyInput.trim() || undefined,
        model: modelInput.trim() || undefined,
        baseUrl: baseUrlInput.trim() || undefined,
      })
      setTestState(result.ok ? 'success' : 'error')
      setTestMessage(result.message)
    } catch (err: unknown) {
      setTestState('error')
      setTestMessage(friendlyError(err, '测试失败'))
    }
  }

  if (loading) {
    return (
      <div className="max-w-2xl space-y-8">
        <div>
          <h2 className="text-base font-semibold text-ink-900">模型设置</h2>
          <p className="mt-1 text-sm leading-5 text-ink-500">
            配置用于生成 PRD、任务、提示词和审查的模型服务。
          </p>
        </div>
        <div className="pp-config-module">
          <SkeletonRows rows={3} />
        </div>
      </div>
    )
  }

  if (loadError) {
    return (
      <div className="max-w-2xl space-y-8">
        <div>
          <h2 className="text-base font-semibold text-ink-900">模型设置</h2>
          <p className="mt-1 text-sm leading-5 text-ink-500">
            配置用于生成 PRD、任务、提示词和审查的模型服务。
          </p>
        </div>
        <ErrorState message={loadError} onRetry={loadConfig} retryLabel="重新加载" />
      </div>
    )
  }

  const availableModels = config?.availableModels ?? []
  const modelOptions =
    modelInput && !availableModels.includes(modelInput)
      ? [...availableModels, modelInput]
      : availableModels

  const inputClass =
    'w-full rounded-ctrl border border-[var(--pp-border)] bg-white px-3 py-2 text-sm text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]'

  return (
    <div className="max-w-2xl space-y-8">
      <div>
        <h2 className="text-base font-semibold text-ink-900">模型设置</h2>
        <p className="mt-1 text-sm leading-5 text-ink-500">
          配置用于生成 PRD、任务、提示词和审查的模型服务。
        </p>
      </div>

      <SettingsGroup title="当前配置" description="正在使用的模型服务状态。">
        {config ? (
          <div className="pp-config-module space-y-2">
            <StatusRow label="配置状态" value={config.envReady ? '已就绪' : '未配置'} ok={config.envReady} />
            <StatusRow label="API Key" value={config.apiKeyConfigured ? config.apiKeyPreview || '已配置' : '未配置'} ok={config.apiKeyConfigured} />
            <StatusRow label="模型" value={config.model} />
            <StatusRow label="Base URL" value={config.baseUrl} />
            <StatusRow
              label="可用 Provider"
              value={config.availableProviders.length > 0 ? config.availableProviders.join('、') : '未配置'}
            />
            {config.requiresRestart ? (
              <p className="pt-1 text-xs text-[var(--pp-warning)]">修改配置后需重启应用生效。</p>
            ) : null}
          </div>
        ) : (
          <div className="text-sm text-ink-500">加载中…</div>
        )}
      </SettingsGroup>

      <SettingsGroup title="修改配置" description="留空的字段不会覆盖已有配置。">
        <SettingRow label="API Key" hint={config?.apiKeyConfigured ? `当前：${config.apiKeyPreview}` : undefined}>
          <div className="relative max-w-md">
            <input
              type={showApiKey ? 'text' : 'password'}
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="留空则不修改已有 Key"
              autoComplete="off"
              className={`${inputClass} pr-16`}
            />
            <button
              type="button"
              onClick={() => setShowApiKey((v) => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-ink-500 hover:text-[var(--pp-accent)]"
            >
              {showApiKey ? '隐藏' : '显示'}
            </button>
          </div>
        </SettingRow>

        <SettingRow label="模型">
          <select
            value={modelInput}
            onChange={(e) => setModelInput(e.target.value)}
            className={`${inputClass} max-w-sm`}
          >
            {modelOptions.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </SettingRow>

        <SettingRow label="Base URL">
          <input
            type="text"
            value={baseUrlInput}
            onChange={(e) => setBaseUrlInput(e.target.value)}
            className={`${inputClass} max-w-md`}
          />
        </SettingRow>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSave()}
            className="pp-btn-primary"
          >
            {saveState === 'saving' ? '保存中…' : '保存配置'}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleTest()}
            className="pp-btn-secondary"
          >
            {testState === 'testing' ? '测试中…' : '测试连接'}
          </button>
        </div>

        {saveMessage ? (
          <p className={`text-sm ${saveState === 'error' ? 'text-red-600' : 'text-emerald-600'}`}>
            {saveMessage}
          </p>
        ) : null}
        {testMessage ? (
          <p className={`whitespace-pre-line text-sm ${testState === 'error' ? 'text-red-600' : 'text-emerald-600'}`}>
            {testMessage}
          </p>
        ) : null}
      </SettingsGroup>

      <p className="border-t border-[var(--pp-border)] pt-4 text-xs leading-5 text-ink-400">
        API Key 只保存在本机配置文件，不写入历史记录、日志或版本控制。
      </p>
    </div>
  )
}

function SettingsGroup({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children: ReactNode
}) {
  return (
    <section className="space-y-3">
      <div>
        <h3 className="pp-label text-ink-500">{title}</h3>
        {description ? <p className="mt-1 text-xs text-ink-400">{description}</p> : null}
      </div>
      {children}
    </section>
  )
}

function SettingRow({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-[9rem_1fr] sm:items-start sm:gap-4">
      <div className="sm:pt-2">
        <span className="pp-field-label mb-0">{label}</span>
        {hint ? <p className="mt-0.5 text-xs text-ink-400">{hint}</p> : null}
      </div>
      <div>{children}</div>
    </div>
  )
}

function StatusRow({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 text-sm">
      <span className="text-ink-500">{label}</span>
      <span className={`font-medium ${ok === false ? 'text-red-600' : ok === true ? 'text-emerald-600' : 'text-ink-800'}`}>
        {value}
      </span>
    </div>
  )
}
