import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Switch } from '@/components/ui/switch'
import { getSkills, getToolsets, toggleSkill, toggleToolset } from '@/hermes'
import { Brain, Wrench } from '@/lib/icons'
import { notify, notifyError } from '@/store/notifications'
import type { SkillInfo, ToolsetInfo } from '@/types/hermes'

import { asText, includesQuery, prettyName, toolNames } from './helpers'
import { ListRow, LoadingState, Pill, SectionHeading, SettingsContent } from './primitives'
import { ToolsetConfigPanel } from './toolset-config-panel'
import type { SearchProps } from './types'

export function ToolsSettings({ query }: SearchProps) {
  const { t } = useTranslation()
  const [skills, setSkills] = useState<SkillInfo[] | null>(null)
  const [toolsets, setToolsets] = useState<ToolsetInfo[] | null>(null)
  const [savingSkill, setSavingSkill] = useState<string | null>(null)
  const [savingToolset, setSavingToolset] = useState<string | null>(null)
  const [expandedToolset, setExpandedToolset] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([getSkills(), getToolsets()])
      .then(([s, ts]) => {
        if (cancelled) {
          return
        }

        setSkills(s)
        setToolsets(ts)
      })
      .catch(err => notifyError(err, t('settings:tools.loadFailed')))

    return () => void (cancelled = true)
  }, [t])

  const refreshToolsets = useCallback(() => {
    getToolsets()
      .then(setToolsets)
      .catch(err => notifyError(err, t('settings:tools.refreshFailed')))
  }, [t])

  const filteredSkills = useMemo(() => {
    if (!skills) {
      return []
    }

    const q = query.trim().toLowerCase()

    return skills
      .filter(s => !q || includesQuery(s.name, q) || includesQuery(s.description, q) || includesQuery(s.category, q))
      .sort(
        (a, b) => asText(a.category).localeCompare(asText(b.category)) || asText(a.name).localeCompare(asText(b.name))
      )
  }, [query, skills])

  const filteredToolsets = useMemo(() => {
    if (!toolsets) {
      return []
    }

    const q = query.trim().toLowerCase()

    return toolsets
      .filter(ts => {
        if (!q) {
          return true
        }

        return (
          includesQuery(ts.name, q) ||
          includesQuery(ts.label, q) ||
          includesQuery(ts.description, q) ||
          toolNames(ts).some(n => includesQuery(n, q))
        )
      })
      .sort((a, b) => asText(a.label || a.name).localeCompare(asText(b.label || b.name)))
  }, [query, toolsets])

  const skillGroups = useMemo(() => {
    const groups = new Map<string, SkillInfo[]>()

    for (const skill of filteredSkills) {
      const cat = asText(skill.category) || 'other'
      groups.set(cat, [...(groups.get(cat) ?? []), skill])
    }

    return Array.from(groups).sort(([a], [b]) => a.localeCompare(b))
  }, [filteredSkills])

  async function handleToggleSkill(skill: SkillInfo, enabled: boolean) {
    setSavingSkill(skill.name)

    try {
      await toggleSkill(skill.name, enabled)
      setSkills(c => c?.map(s => (s.name === skill.name ? { ...s, enabled } : s)) ?? c)
      notify({
        kind: 'success',
        title: enabled ? t('settings:tools.skillEnabled') : t('settings:tools.skillDisabled'),
        message: t('settings:tools.skillUpdated', { name: skill.name })
      })
    } catch (err) {
      notifyError(err, t('settings:tools.skillUpdateFailed', { name: skill.name }))
    } finally {
      setSavingSkill(null)
    }
  }

  async function handleToggleToolset(toolset: ToolsetInfo, enabled: boolean) {
    setSavingToolset(toolset.name)

    try {
      await toggleToolset(toolset.name, enabled)
      setToolsets(c => c?.map(ts => (ts.name === toolset.name ? { ...ts, enabled, available: enabled } : ts)) ?? c)
      const label = asText(toolset.label || toolset.name)
      notify({
        kind: 'success',
        title: enabled ? t('settings:tools.toolsetEnabled') : t('settings:tools.toolsetDisabled'),
        message: t('settings:tools.toolsetUpdated', { name: label })
      })
    } catch (err) {
      const label = asText(toolset.label || toolset.name)
      notifyError(err, t('settings:tools.toolsetUpdateFailed', { name: label }))
    } finally {
      setSavingToolset(null)
    }
  }

  if (!skills || !toolsets) {
    return <LoadingState label={t('settings:tools.loading')} />
  }

  return (
    <SettingsContent>
      <div className="mb-6">
        <SectionHeading
          icon={Brain}
          meta={t('settings:tools.skillsEnabled', { count: filteredSkills.filter(s => s.enabled).length })}
          title={t('settings:tools.skills')}
        />
        {skillGroups.map(([category, list]) => (
          <div className="mt-4 first:mt-0" key={category}>
            <div className="mb-1 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
              {prettyName(category)}
            </div>
            <div className="divide-y divide-border/40">
              {list.map(skill => (
                <ListRow
                  action={
                    <Switch
                      checked={skill.enabled}
                      disabled={savingSkill === skill.name}
                      onCheckedChange={c => void handleToggleSkill(skill, c)}
                    />
                  }
                  description={asText(skill.description)}
                  key={asText(skill.name)}
                  title={asText(skill.name)}
                />
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="mb-6">
        <SectionHeading
          icon={Wrench}
          meta={t('settings:tools.skillsEnabled', { count: filteredToolsets.filter(ts => ts.enabled).length })}
          title={t('settings:tools.toolsets')}
        />
        <div className="divide-y divide-border/40">
          {filteredToolsets.map(toolset => {
            const tools = toolNames(toolset)
            const label = asText(toolset.label || toolset.name)
            const expanded = expandedToolset === toolset.name

            return (
              <ListRow
                action={
                  <div className="flex shrink-0 items-center gap-1.5">
                    <button
                      aria-expanded={expanded}
                      aria-label={t('settings:tools.configureAria', { name: label })}
                      className="cursor-pointer rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
                      onClick={() => setExpandedToolset(c => (c === toolset.name ? null : toolset.name))}
                      type="button"
                    >
                      <Pill tone={toolset.configured ? 'primary' : 'muted'}>
                        {toolset.configured ? t('settings:tools.configured') : t('settings:tools.needsKeys')}
                      </Pill>
                    </button>
                    <Switch
                      aria-label={t('settings:tools.toggleAria', { name: label })}
                      checked={toolset.enabled}
                      disabled={savingToolset === toolset.name}
                      onCheckedChange={c => void handleToggleToolset(toolset, c)}
                    />
                  </div>
                }
                below={
                  <>
                    {tools.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1">
                        {tools.slice(0, 10).map(name => (
                          <span
                            className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.64rem] text-muted-foreground"
                            key={name}
                          >
                            {name}
                          </span>
                        ))}
                        {tools.length > 10 && (
                          <span className="rounded-md bg-muted px-1.5 py-0.5 text-[0.64rem] text-muted-foreground">
                            {t('settings:tools.more', { count: tools.length - 10 })}
                          </span>
                        )}
                      </div>
                    )}
                    {expanded && (
                      <ToolsetConfigPanel onConfiguredChange={refreshToolsets} toolset={toolset.name} />
                    )}
                  </>
                }
                description={asText(toolset.description)}
                key={asText(toolset.name) || label}
                title={label}
              />
            )
          })}
        </div>
      </div>
    </SettingsContent>
  )
}
