import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { COMPLETION_DRAWER_CLASS } from './completion-drawer'

const COMMON_COMMANDS: [string, string][] = [
  ['/help', 'composer:help.cmd.help'],
  ['/clear', 'composer:help.cmd.clear'],
  ['/resume', 'composer:help.cmd.resume'],
  ['/details', 'composer:help.cmd.details'],
  ['/copy', 'composer:help.cmd.copy'],
  ['/quit', 'composer:help.cmd.quit']
]

const HOTKEYS: [string, string][] = [
  ['@', 'composer:help.hotkey.at'],
  ['/', 'composer:help.hotkey.slash'],
  ['?', 'composer:help.hotkey.question'],
  ['Enter', 'composer:help.hotkey.enter'],
  ['Cmd/Ctrl+K', 'composer:help.hotkey.sendNext'],
  ['Cmd/Ctrl+L', 'composer:help.hotkey.redraw'],
  ['Esc', 'composer:help.hotkey.esc'],
  ['↑ / ↓', 'composer:help.hotkey.arrows']
]

export function HelpHint() {
  const { t } = useTranslation()
  const helpPrefix = <span className="font-mono text-foreground/80">/help</span>

  return (
    <div className={COMPLETION_DRAWER_CLASS} data-slot="composer-completion-drawer" data-state="open" role="dialog">
      <Section title={t('composer:help.section.common')}>
        {COMMON_COMMANDS.map(([key, descKey]) => (
          <Row description={t(descKey)} key={key} keyLabel={key} mono />
        ))}
      </Section>

      <Section title={t('composer:help.section.hotkeys')}>
        {HOTKEYS.map(([key, descKey]) => (
          <Row description={t(descKey)} key={key} keyLabel={key} />
        ))}
      </Section>

      <p className="px-2.5 py-1 text-xs text-muted-foreground/80">
        {t('composer:help.footer', { prefix: helpPrefix })}
      </p>
    </div>
  )
}

function Section({ children, title }: { children: ReactNode; title: string }) {
  return (
    <div className="grid gap-0.5 pt-0.5">
      <p className="px-2.5 pb-0.5 pt-1 text-[0.65rem] font-medium uppercase tracking-wide text-muted-foreground/75">
        {title}
      </p>
      {children}
    </div>
  )
}

function Row({ description, keyLabel, mono = false }: { description: string; keyLabel: string; mono?: boolean }) {
  return (
    <div className="flex min-w-0 items-baseline gap-2 rounded-md px-2.5 py-1 text-xs">
      <span
        className={
          mono ? 'shrink-0 truncate font-mono font-medium text-foreground/85' : 'shrink-0 truncate text-foreground/85'
        }
      >
        {keyLabel}
      </span>
      <span className="min-w-0 truncate text-muted-foreground/80">{description}</span>
    </div>
  )
}
