import { cleanup, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { GeneratorCard } from './GeneratorCard'

describe('GeneratorCard actions', () => {
  afterEach(cleanup)

  it('exposes only the configured visible generate action', () => {
    render(
      <GeneratorCard
        step="1"
        title=""
        description=""
        status="idle"
        error=""
        nextAction=""
        onGenerate={vi.fn()}
        generateLabel="生成决策"
      >
        <div>内容</div>
      </GeneratorCard>,
    )

    expect(screen.getByText('生成决策')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: '生成' })).toHaveLength(1)
  })
})
