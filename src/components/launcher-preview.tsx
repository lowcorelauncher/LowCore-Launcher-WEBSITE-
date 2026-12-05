import * as React from "react";
import {
  Activity,
  Box,
  ChevronDown,
  Command,
  Gamepad2,
  Home,
  Layers3,
  Search,
  Settings,
  ShieldCheck,
  UserRound,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DEFAULT_LAUNCHER_PREVIEW_THEME,
  LAUNCHER_PREVIEW_THEMES,
  type LauncherTheme,
} from "@/lib/launcher-themes";

type PreviewStyle = React.CSSProperties & {
  "--preview-background": string;
  "--preview-surface": string;
  "--preview-panel": string;
  "--preview-border": string;
  "--preview-text": string;
  "--preview-muted": string;
  "--preview-accent": string;
  "--preview-accent-text": string;
};

const PREVIEW_NAV = [
  { label: "Home", icon: Home, active: true },
  { label: "Instances", icon: Layers3, active: false },
  { label: "Mod Browser", icon: Search, active: false },
  { label: "Settings", icon: Settings, active: false },
] as const;

function createPreviewStyle(theme: LauncherTheme): PreviewStyle {
  return {
    "--preview-background": theme.background,
    "--preview-surface": theme.surface,
    "--preview-panel": theme.panel,
    "--preview-border": theme.border,
    "--preview-text": theme.text,
    "--preview-muted": theme.muted,
    "--preview-accent": theme.accent,
    "--preview-accent-text": theme.accentText,
  };
}

export function LauncherPreview() {
  const [theme, setTheme] = React.useState(DEFAULT_LAUNCHER_PREVIEW_THEME);
  const themeStyle = createPreviewStyle(theme);

  return (
    <section
      id="themes"
      className="scroll-mt-24 border-b border-border bg-background py-16 sm:py-20"
      aria-labelledby="launcher-preview-title"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl">
            <p className="font-mono text-xs font-medium uppercase text-emerald">LIVE PREVIEW</p>
            <h2
              id="launcher-preview-title"
              className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl"
            >
              Your launcher. Your look.
            </h2>
          </div>
          <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">
            Switch the palette and see the LowCore interface change instantly.
          </p>
        </div>

        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Launcher preview themes">
          {LAUNCHER_PREVIEW_THEMES.map((option) => {
            const selected = option.name === theme.name;
            return (
              <Button
                key={option.name}
                type="button"
                size="sm"
                variant={selected ? "secondary" : "outline"}
                aria-pressed={selected}
                onClick={() => setTheme(option)}
                className="gap-2 border-border px-3"
              >
                <span
                  className="h-2.5 w-2.5 rounded-full ring-1 ring-foreground/20"
                  style={{ backgroundColor: option.accent }}
                  aria-hidden="true"
                />
                {option.name}
              </Button>
            );
          })}
        </div>

        <div
          className="launcher-preview-window overflow-hidden rounded-lg border shadow-2xl"
          style={themeStyle}
          aria-label="Interactive LowCore Launcher interface preview"
        >
          <div className="flex min-h-12 items-center justify-between gap-3 border-b px-4 py-3" style={{ borderColor: theme.border }}>
            <div className="flex min-w-0 items-center gap-2.5">
              <img src="/lowcore-logo.png" alt="" className="h-5 w-5 shrink-0" />
              <span className="truncate font-mono text-[11px] font-semibold">LOWCORE LAUNCHER BETA</span>
              <span className="hidden rounded-sm border px-1.5 py-0.5 font-mono text-[9px] sm:inline" style={{ borderColor: theme.border, color: theme.muted }}>
                EVERYTHING IN ONE
              </span>
            </div>
            <div className="flex shrink-0 items-center gap-1.5" aria-hidden="true">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: theme.border }} />
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: theme.border }} />
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: theme.accent }} />
            </div>
          </div>

          <div className="flex min-h-[420px]">
            <aside className="hidden w-44 shrink-0 flex-col border-r p-3 sm:flex" style={{ borderColor: theme.border }}>
              <div className="mb-3 px-2 py-2 font-mono text-[9px] uppercase" style={{ color: theme.muted }}>
                Workspace
              </div>
              <nav className="space-y-1" aria-label="Launcher preview sections">
                {PREVIEW_NAV.map(({ label, icon: Icon, active }) => (
                  <div
                    key={label}
                    className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs"
                    style={{
                      backgroundColor: active ? theme.panel : "transparent",
                      color: active ? theme.text : theme.muted,
                    }}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span>{label}</span>
                    {active && <span className="ml-auto h-1.5 w-1.5 rounded-full" style={{ backgroundColor: theme.accent }} />}
                  </div>
                ))}
              </nav>
              <div className="mt-auto rounded-md border p-3" style={{ borderColor: theme.border, backgroundColor: theme.surface }}>
                <div className="flex items-center gap-2 text-xs">
                  <Activity className="h-3.5 w-3.5" style={{ color: theme.accent }} />
                  <span>Client status</span>
                </div>
                <p className="mt-2 font-mono text-[10px]" style={{ color: theme.muted }}>READY · v1.3.2.0</p>
              </div>
            </aside>

            <div className="min-w-0 flex-1 p-4 sm:p-6">
              <div className="mb-4 flex items-center justify-between gap-3 sm:hidden">
                <span className="font-mono text-[10px] uppercase" style={{ color: theme.muted }}>Home</span>
                <div className="flex items-center gap-1.5" style={{ color: theme.muted }}>
                  <Home className="h-3.5 w-3.5" />
                  <Layers3 className="h-3.5 w-3.5" />
                  <Search className="h-3.5 w-3.5" />
                  <Settings className="h-3.5 w-3.5" />
                </div>
              </div>

              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="font-mono text-[10px] uppercase" style={{ color: theme.muted }}>Good evening</p>
                  <h3 className="mt-1 text-xl font-semibold sm:text-2xl">Ready when you are.</h3>
                </div>
                <div className="flex items-center gap-2 rounded-md border px-2.5 py-1.5 font-mono text-[10px]" style={{ borderColor: theme.border, color: theme.muted }}>
                  <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: theme.success }} />
                  ALL SYSTEMS READY
                </div>
              </div>

              <div className="mt-5 grid gap-3 xl:grid-cols-[minmax(0,1.35fr)_minmax(210px,0.65fr)]">
                <div className="launcher-preview-surface rounded-md border p-4 sm:p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className="launcher-preview-panel flex h-10 w-10 shrink-0 items-center justify-center rounded-md border">
                        <Gamepad2 className="h-5 w-5 launcher-preview-accent" />
                      </div>
                      <div>
                        <p className="font-mono text-[9px] uppercase launcher-preview-muted">Active isolated instance</p>
                        <h4 className="mt-1 text-base font-semibold">1.21.4 Fabric</h4>
                        <p className="mt-1 text-xs launcher-preview-muted">Crystal PvP · Fabric Loader 0.16.10</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 rounded-sm border px-2 py-1 font-mono text-[9px] launcher-preview-muted">
                      <ShieldCheck className="h-3 w-3 launcher-preview-accent" />
                      ISOLATED
                    </div>
                  </div>

                  <div className="mt-5 grid grid-cols-2 gap-2">
                    <div className="launcher-preview-panel rounded-md border p-3">
                      <div className="flex items-center gap-2 text-xs">
                        <UserRound className="h-3.5 w-3.5 launcher-preview-accent" />
                        <span>Account</span>
                      </div>
                      <p className="mt-2 truncate font-mono text-[10px] launcher-preview-muted">Microsoft · Johnny</p>
                    </div>
                    <div className="launcher-preview-panel rounded-md border p-3">
                      <div className="flex items-center gap-2 text-xs">
                        <Box className="h-3.5 w-3.5 launcher-preview-accent" />
                        <span>Memory allocation</span>
                      </div>
                      <p className="mt-2 flex items-center justify-between font-mono text-[10px] launcher-preview-muted">
                        4 GB · High-performance <ChevronDown className="h-3 w-3" />
                      </p>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center gap-2 rounded-md border px-3 py-2.5" style={{ borderColor: theme.border, color: theme.muted }}>
                    <Search className="h-3.5 w-3.5 shrink-0" />
                    <span className="min-w-0 flex-1 truncate text-xs">18 mods, shaders and resource packs ready</span>
                    <span className="hidden font-mono text-[9px] sm:inline">VIEW</span>
                  </div>

                  <div className="launcher-preview-accent-bg mt-4 flex min-h-11 items-center justify-center gap-2 rounded-md px-4 py-3 text-sm font-bold">
                    <Command className="h-4 w-4" />
                    PLAY
                    <span className="font-mono text-[10px] font-medium opacity-80">1.21.4 FABRIC</span>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
                  <div className="launcher-preview-surface rounded-md border p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-mono text-[9px] uppercase launcher-preview-muted">Playtime</p>
                      <Activity className="h-3.5 w-3.5 launcher-preview-accent" />
                    </div>
                    <p className="mt-2 text-xl font-semibold">24h 18m</p>
                    <p className="mt-1 text-[10px] launcher-preview-muted">Across all instances</p>
                  </div>
                  <div className="launcher-preview-surface rounded-md border p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-mono text-[9px] uppercase launcher-preview-muted">Installed mods</p>
                      <Box className="h-3.5 w-3.5 launcher-preview-accent" />
                    </div>
                    <p className="mt-2 text-xl font-semibold">18</p>
                    <p className="mt-1 text-[10px] launcher-preview-muted">Dependencies resolved</p>
                  </div>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t pt-3 font-mono text-[9px] launcher-preview-muted" style={{ borderColor: theme.border }}>
                <span>LOWCORE · WINDOWS 64-BIT</span>
                <span>RAM AT IDLE ~0.5 MB · STATUS READY</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}