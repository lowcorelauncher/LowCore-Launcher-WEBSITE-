import * as React from "react";
import { createFileRoute } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { LinuxIcon } from "@/components/linux-icon";
import {
  Zap,
  Gauge,
  Layers,
  UsersRound,
  PackageSearch,
  ShieldCheck,
  Download as DownloadIcon,
  ArrowRight,
  MessageSquare,
  Github,
  Search,
  CloudDownload,
  Puzzle,
  Palette,
  AppWindow,
  FolderOpen,
  Check,
  Crown,
  ChevronDown,
  Menu,
  Monitor,
  Cpu,
  Timer,
  Code2,
} from "lucide-react";
import { LauncherPreview } from "@/components/launcher-preview";


export const SITE_PRODUCT_NAME = "LowCore Launcher";
export const SITE_VERSION = "v1.3.2.0";

export const PERFORMANCE_STATS = [
  { value: "100 MB", label: "Client footprint", detail: "A compact install" },
  { value: "~0.5 MB", label: "RAM at idle", detail: "When the client is idle" },
  { value: "15–20 MB", label: "RAM in use", detail: "While the client is running" },
] as const;

export const BENCHMARK_CALLOUTS = [
  { value: "<0.5s", label: "Cold startup" },
  { value: "0", label: "Background processes after launch" },
  { value: "100%", label: "Native Python + PyQt6" },
] as const;

export const FREE_PLAN_FEATURES = [
  { id: "low-ram-launcher", title: "Ultra-low RAM footprint launcher (Windows & Linux)" },
  {
    id: "modrinth-curseforge-browser",
    title: "Built-in Modrinth & CurseForge mod, shader, and resource pack browser",
  },
  { id: "multi-instance-version-management", title: "Multi-instance & version management" },
  { id: "standard-dark-themes", title: "Standard dark minimalist UI themes" },
  { id: "manual-memory-settings", title: "Manual RAM, JVM & garbage collection settings" },
  { id: "standard-discord-rich-presence", title: "Standard Discord Rich Presence" },
] as const;

export const PRO_PLAN_FEATURES = [
  {
    id: "interactive-3d-villages",
    title: "Interactive 3D Minecraft Villages",
    description:
      "6 live 3D village backdrops (Plains, Snowy, Desert, Taiga, Savanna & Cherry Grove) featuring your live standing 3D Minecraft character.",
  },
  {
    id: "rgb-and-pro-themes",
    title: "5 Live RGB & 3 Pro Themes",
    description:
      "Unlock Crimson Pro, Royal Gold, Cyber Emerald, and live Chroma RGB accents.",
  },
  {
    id: "totem-crystal-huds-lc1-codes",
    title: "Totem, Crystal HUDs & LC1 Codes",
    description:
      "Built-in Totem Pop Counter, Crystal Supply HUD, and shareable LC1 Profile Codes.",
  },
  {
    id: "server-quick-launch",
    title: "1-Click Server Quick-Launch",
    description:
      "Skip the title screen and connect straight into your favorite multiplayer server.",
  },
  {
    id: "hardware-auto-tune-pro-kits",
    title: "Hardware Auto-Tune & Pro Kits",
    description:
      "Smart automatic RAM, GC, and CPU thread tuning matched to your PC hardware.",
  },
  {
    id: "custom-discord-spotify-horizon",
    title: "Custom Discord Status, Spotify RPC & Horizon",
    description:
      "Set a custom Discord status, display live Spotify tracks with a vinyl card, and launch Horizon (Rust).",
  },
] as const;

export const PLAN_COMPARISON = [
  ...FREE_PLAN_FEATURES.map(({ id, title }) => ({ id, title, free: true, pro: true })),
  ...PRO_PLAN_FEATURES.map(({ id, title }) => ({ id, title, free: false, pro: true })),
] as const;

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: `${SITE_PRODUCT_NAME} — Launch Faster. Play Smoother.` },
      {
        name: "description",
        content:
          "LowCore Launcher is a lightweight, open-source Minecraft Java launcher and Fabric optimization client for low-end PCs and competitive PvP.",
      },
      { property: "og:title", content: `${SITE_PRODUCT_NAME} — Minecraft, minus the bloat.` },
      {
        property: "og:description",
        content:
          "An ultra-lightweight Minecraft launcher with Fabric optimization, isolated instances, mod management, and built-in themes.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Index,
});

const DOWNLOAD_URL =
  "https://github.com/lowcorelauncher/LowCore-Launcher-WEBSITE-/releases/latest/download/LowCoreClientSetup.exe";
const LINUX_URL =
  "https://github.com/lowcorelauncher/LowCore-Launcher-WEBSITE-/releases/latest/download/LowCoreClient-Linux.zip";
const DISCORD_URL = "https://discord.gg/PxF3vqqstC";
const GITHUB_URL = "https://github.com/lowcorelauncher/LowCore-Launcher-WEBSITE-";
export const PRO_PURCHASE_URL =
  "https://www.patreon.com/LowCoreLauncher/posts/support-my-work-174078024?utm_medium=clipboard_copy&utm_source=copyLink&utm_campaign=postshare_creator&utm_content=join_link";

type VisitorOs = "unknown" | "windows" | "linux" | "other";

function startDirectDownload(url: string, filename: string) {
  const downloadLink = document.createElement("a");
  downloadLink.href = url;
  downloadLink.download = filename;
  downloadLink.rel = "noopener noreferrer";
  document.body.appendChild(downloadLink);
  downloadLink.click();
  downloadLink.remove();
}

function useVisitorOs(): VisitorOs {
  const [os, setOs] = React.useState<VisitorOs>("unknown");
  React.useEffect(() => {
    const ua = window.navigator.userAgent;
    if (/Android|iPhone|iPad/i.test(ua)) setOs("other");
    else if (/Linux|X11/i.test(ua)) setOs("linux");
    else if (/Win/i.test(ua)) setOs("windows");
    else setOs("other");
  }, []);
  return os;
}

const primaryButtonClass =
  "btn-glow btn-glow-hover group inline-flex items-center gap-3 rounded-xl bg-primary px-7 py-4 text-base font-semibold text-primary-foreground transition-all hover:scale-[1.02] active:scale-[0.98]";
const secondaryButtonClass =
  "glass-card card-lift inline-flex items-center gap-3 rounded-xl px-6 py-4 text-base font-semibold text-foreground transition-all hover:scale-[1.02] active:scale-[0.98]";

function PlatformDownloadButtons() {
  const os = useVisitorOs();
  const primaryPlatform = os === "linux" ? "linux" : "windows";
  const [discordInvitationOpen, setDiscordInvitationOpen] = React.useState(false);
  const [linuxInstructionsOpen, setLinuxInstructionsOpen] = React.useState(false);

  const startPlatformDownload = (platform: "windows" | "linux") => {
    if (platform === "windows") {
      startDirectDownload(DOWNLOAD_URL, "LowCoreClientSetup.exe");
      setDiscordInvitationOpen(true);
      return;
    }

    startDirectDownload(LINUX_URL, "LowCoreClient-Linux.zip");
    setLinuxInstructionsOpen(true);
  };

  const handlePlatformDownload = (
    event: React.MouseEvent<HTMLAnchorElement>,
    platform: "windows" | "linux",
  ) => {
    event.preventDefault();
    startPlatformDownload(platform);
  };

  const primaryUrl = primaryPlatform === "linux" ? LINUX_URL : DOWNLOAD_URL;
  const primaryFilename = primaryPlatform === "linux" ? "LowCoreClient-Linux.zip" : "LowCoreClientSetup.exe";
  const primaryLabel = primaryPlatform === "linux" ? "Linux ZIP" : "Windows .exe";

  return (
    <>
      <div className="flex items-stretch gap-2">
        <Button asChild className="btn-glow btn-glow-hover h-auto rounded-lg px-0 py-0 text-primary-foreground">
          <a
            href={primaryUrl}
            download={primaryFilename}
            rel="noopener noreferrer"
            onClick={(event) => handlePlatformDownload(event, primaryPlatform)}
            className="flex min-h-12 items-center gap-3 px-4 py-2.5"
          >
            <DownloadIcon className="h-5 w-5 shrink-0" />
            <span className="flex flex-col items-start leading-tight">
              <span>Download for {primaryPlatform === "linux" ? "Linux" : "Windows"}</span>
              <span className="font-mono text-[10px] font-normal opacity-80">{primaryLabel} · Latest release</span>
            </span>
          </a>
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button type="button" variant="outline" size="icon" className="h-12 w-11 shrink-0 rounded-lg" aria-label="Choose download platform">
              <ChevronDown className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-64">
            <DropdownMenuLabel>Choose a platform</DropdownMenuLabel>
            <DropdownMenuItem asChild>
              <a
                href={DOWNLOAD_URL}
                download="LowCoreClientSetup.exe"
                rel="noopener noreferrer"
                onClick={(event) => handlePlatformDownload(event, "windows")}
                className="flex w-full items-center gap-2"
              >
                <Monitor className="h-4 w-4" />
                <span>Windows 64-bit</span>
                <span className="ml-auto font-mono text-[10px] text-muted-foreground">.exe</span>
              </a>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <a
                href={LINUX_URL}
                download="LowCoreClient-Linux.zip"
                rel="noopener noreferrer"
                onClick={(event) => handlePlatformDownload(event, "linux")}
                className="flex w-full items-center gap-2"
              >
                <LinuxIcon className="h-4 w-4" />
                <span>Linux</span>
                <span className="ml-auto font-mono text-[10px] text-muted-foreground">.zip</span>
              </a>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <Dialog
        open={linuxInstructionsOpen}
        onOpenChange={(nextOpen) => {
          setLinuxInstructionsOpen(nextOpen);
          if (!nextOpen) window.setTimeout(() => setDiscordInvitationOpen(true), 200);
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-display">Linux installation instructions</DialogTitle>
            <DialogDescription>
              Your ZIP download has started. After extracting it, run the installer script from its folder:
            </DialogDescription>
          </DialogHeader>
          <pre className="overflow-x-auto rounded-lg bg-card px-4 py-3 font-mono text-xs leading-relaxed text-foreground ring-1 ring-border">
            bash install.sh
          </pre>
          <div className="space-y-3 text-sm text-muted-foreground">
            <h3 className="font-semibold text-foreground">Troubleshooting</h3>
            <p>
              If it asks for <code className="rounded bg-card px-1.5 py-0.5 font-mono text-xs text-foreground">libxcb-cursor0</code> or fails with an xcb error, run:
            </p>
            <pre className="overflow-x-auto rounded-lg bg-card px-4 py-3 font-mono text-xs leading-relaxed text-foreground ring-1 ring-border">
              sudo apt update &amp;&amp; sudo apt install -y libxcb-cursor0
            </pre>
            <p>
              On Ubuntu/GNOME, if the desktop shortcut does not open, right-click the desktop icon and choose <strong className="text-foreground">Allow Launching</strong>.
            </p>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button className="bg-primary text-primary-foreground hover:bg-primary/90">Got it</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={discordInvitationOpen} onOpenChange={setDiscordInvitationOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-display">
              Join the Discord for notifications about new updates?
            </DialogTitle>
            <DialogDescription>
              Get LowCore release announcements and updates in the community server.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Maybe later</Button>
            </DialogClose>
            <Button asChild className="bg-primary text-primary-foreground hover:bg-primary/90">
              <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer">
                <MessageSquare className="h-4 w-4" />
                Join Discord
              </a>
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function LinuxDownloadButton({
  className,
  onDownloadInstructionsClosed,
}: {
  className: string;
  onDownloadInstructionsClosed: () => void;
}) {
  const [open, setOpen] = React.useState(false);
  return (
    <>
      <a
        href={LINUX_URL}
        download="LowCoreClient-Linux.zip"
        className={className}
        onClick={(event) => {
          event.preventDefault();
          startDirectDownload(LINUX_URL, "LowCoreClient-Linux.zip");
          setOpen(true);
        }}
      >
        <LinuxIcon className="h-5 w-5" />
        <span className="flex flex-col items-start leading-tight">
          <span>Download for Linux</span>
          <span className="text-xs font-normal opacity-80">v1.3 (x64 .zip)</span>
        </span>
      </a>
      <Dialog
        open={open}
        onOpenChange={(nextOpen) => {
          setOpen(nextOpen);
          if (!nextOpen) onDownloadInstructionsClosed();
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-display">Linux installation instructions</DialogTitle>
            <DialogDescription>
              Your download has started. After it finishes, open a terminal in the extracted folder and run:
            </DialogDescription>
          </DialogHeader>
          <pre className="overflow-x-auto rounded-lg bg-card px-4 py-3 font-mono text-xs leading-relaxed text-foreground ring-1 ring-border">
            bash install.sh
          </pre>
          <div className="space-y-3 text-sm text-muted-foreground">
            <h3 className="font-semibold text-foreground">Troubleshooting</h3>
            <p>
              If it asks for <code className="rounded bg-card px-1.5 py-0.5 font-mono text-xs text-foreground">libxcb-cursor0</code> or fails with an xcb error, run:
            </p>
            <pre className="overflow-x-auto rounded-lg bg-card px-4 py-3 font-mono text-xs leading-relaxed text-foreground ring-1 ring-border">
              sudo apt update &amp;&amp; sudo apt install -y libxcb-cursor0
            </pre>
            <p>
              On Ubuntu/GNOME, if the desktop shortcut does not open, right-click the desktop icon and choose <strong className="text-foreground">Allow Launching</strong>.
            </p>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button className="bg-primary text-primary-foreground hover:bg-primary/90">
                Got it
              </Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

const NAV_LINKS = [
  { label: "Features", href: "#features" },
  { label: "Benchmarks", href: "#benchmarks" },
  { label: "Themes", href: "#themes" },
  { label: "FAQ", href: "#faq" },
];

const FEATURES = [
  {
    icon: Zap,
    title: "Instant Boot Time",
    body: "Zero Chromium or Electron bloat. Starts instantly with native speed.",
  },
  {
    icon: Gauge,
    title: "Automatic Full Optimization",
    body: "Automatically equips Sodium, Lithium, FerriteCore, and performance mods with zero duplicates.",
  },
  {
    icon: Layers,
    title: "Instance Isolation",
    body: "Keep separate mods, configs, and worlds — or import from Lunar, Prism, Modrinth & more.",
  },
  {
    icon: UsersRound,
    title: "Seamless Accounts",
    body: "Switch between Microsoft accounts and offline profiles effortlessly.",
  },
  {
    icon: PackageSearch,
    title: "Modrinth Integration",
    body: "Search mods with full hover previews, Read More details, and one-click installs.",
  },
  {
    icon: ShieldCheck,
    title: "Verified Clean",
    body: "Built with native toolchains, 0/62 clean scan on VirusTotal, zero malware flags.",
  },
];


function Logo() {
  return (
    <a href="#top" className="flex items-center gap-2.5">
      <img src="/lowcore-logo.png" alt="LowCore logo" className="h-8 w-8" />
      <span className="font-display text-lg font-bold tracking-tight text-foreground">
        LowCore Client
      </span>
    </a>
  );
}

function Navbar() {
  return (
    <header className="glass-nav fixed inset-x-0 top-0 z-50">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
        <Logo />
        <nav className="hidden items-center gap-5 md:flex" aria-label="Main navigation">
          {NAV_LINKS.map((link) => (
            <a
              key={link.label}
              href={link.href}
              className="text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
            >
              {link.label}
            </a>
          ))}
        </nav>
        <div className="flex items-center gap-1.5 sm:gap-2">
          <Button asChild variant="ghost" size="icon" className="hidden sm:inline-flex" aria-label="GitHub repository">
            <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer"><Github className="h-4 w-4" /></a>
          </Button>
          <Button asChild variant="ghost" size="icon" className="hidden sm:inline-flex" aria-label="Discord server">
            <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer"><MessageSquare className="h-4 w-4" /></a>
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button type="button" variant="ghost" size="icon" className="md:hidden" aria-label="Open navigation menu">
                <Menu className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {NAV_LINKS.map((link) => (
                <DropdownMenuItem key={link.label} asChild>
                  <a href={link.href} className="w-full">{link.label}</a>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button asChild size="sm" className="btn-glow btn-glow-hover rounded-lg">
            <a href="#download" className="gap-2">Download <ArrowRight className="h-3.5 w-3.5" /></a>
          </Button>
        </div>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section id="top" className="hero-aurora relative overflow-hidden border-b border-border pt-16">
      <div className="dot-grid absolute inset-0" aria-hidden="true" />
      <div className="relative mx-auto max-w-6xl px-4 pb-14 pt-12 text-center sm:px-6 sm:pb-16 sm:pt-16">
        <p className="mx-auto inline-flex items-center gap-2 rounded-sm border border-border bg-card/70 px-3 py-1.5 font-mono text-[10px] uppercase text-muted-foreground sm:text-xs">
          <span className="h-1.5 w-1.5 rounded-full bg-mint" />
          {SITE_VERSION} <span aria-hidden="true">·</span> Open source <span aria-hidden="true">·</span> Windows &amp; Linux
        </p>
        <h1 className="mx-auto mt-6 max-w-4xl font-display text-5xl font-bold leading-[1.06] text-foreground sm:text-6xl">
          Minecraft, <span className="text-coral">minus the bloat.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
          An ultra-lightweight Minecraft launcher and Fabric optimization client built for low-end PCs and competitive play. Launch fast, keep RAM use low, and manage everything in one place.
        </p>
        <div className="mt-7 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <PlatformDownloadButtons />
          <Button asChild variant="outline" className="h-12 rounded-lg px-5">
            <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="gap-2">
              <Github className="h-4 w-4" /> View Source on GitHub
            </a>
          </Button>
        </div>
        <div className="mx-auto mt-7 flex max-w-3xl flex-wrap items-center justify-center gap-x-6 gap-y-3 border-t border-border/70 pt-5">
          <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase text-muted-foreground sm:text-xs">
            <Code2 className="h-3.5 w-3.5 text-coral" /> 100% Open Source
          </span>
          <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase text-muted-foreground sm:text-xs">
            <ShieldCheck className="h-3.5 w-3.5 text-mint" /> VirusTotal 0/62
          </span>
          <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase text-muted-foreground sm:text-xs">
            <Check className="h-3.5 w-3.5 text-coral" /> Zero telemetry · No ads
          </span>
        </div>
      </div>
    </section>
  );
}

function PerformanceSnapshot() {
  return (
    <section
      id="benchmarks"
      className="scroll-mt-20 border-y border-border bg-card/30 py-16 sm:py-20"
      aria-labelledby="benchmark-title"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="grid gap-8 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] lg:items-center">
          <div>
            <p className="font-mono text-xs uppercase text-coral">Built for low-end hardware</p>
            <h2 id="benchmark-title" className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl">
              Less waiting. More playing.
            </h2>
            <p className="mt-4 max-w-lg leading-relaxed text-muted-foreground">
              LowCore keeps memory lean at idle and stays compact while you play — without giving up Fabric optimizations or instance control.
            </p>
            <p className="mt-5 inline-flex items-center gap-2 font-mono text-xs text-muted-foreground">
              <Monitor className="h-4 w-4 text-coral" /> 100 MB install footprint
            </p>
          </div>
          <div className="glass-card rounded-lg p-5 sm:p-6">
            <div className="mb-5 flex items-center justify-between gap-3">
              <div>
                <p className="font-mono text-[10px] uppercase text-muted-foreground">Memory profile</p>
                <h3 className="mt-1 font-display text-lg font-semibold text-foreground">LowCore at a glance</h3>
              </div>
              <span className="rounded-sm border border-border px-2 py-1 font-mono text-[9px] uppercase text-muted-foreground">RAM</span>
            </div>
            <div className="space-y-5">
              <div>
                <div className="mb-2 flex items-center justify-between gap-4 text-sm">
                  <span className="text-muted-foreground">At idle</span>
                  <span className="font-mono text-foreground">~0.5 MB</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-secondary">
                  <div className="h-full rounded-full bg-primary" style={{ width: "2.5%" }} />
                </div>
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between gap-4 text-sm">
                  <span className="text-muted-foreground">While running</span>
                  <span className="font-mono text-foreground">15–20 MB</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-secondary">
                  <div className="h-full w-full rounded-full bg-primary" />
                </div>
              </div>
            </div>
          </div>
        </div>
        <div className="mt-8 grid divide-y divide-border border-y border-border sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          {BENCHMARK_CALLOUTS.map((stat) => (
            <div key={stat.label} className="flex items-center gap-4 py-4 sm:px-5 sm:py-5">
              <span className="font-display text-2xl font-bold text-coral sm:text-3xl">{stat.value}</span>
              <span className="max-w-40 text-xs leading-relaxed text-muted-foreground">{stat.label}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Features() {
  return (
    <section id="features" className="relative mx-auto max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6 sm:py-20">
      <div className="mb-9 max-w-2xl">
        <p className="font-mono text-xs uppercase text-coral">Core features</p>
        <h2 className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl">
          Everything for your next launch.
        </h2>
        <p className="mt-4 leading-relaxed text-muted-foreground">
          Mods, isolated profiles, accounts, and performance tools work together in one fast, easy-to-use launcher.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <article className="glass-card card-lift rounded-lg p-5 sm:p-6 lg:col-span-7">
          <div className="flex items-start gap-3">
            <div className="rounded-md bg-primary/10 p-2.5 text-primary"><PackageSearch className="h-5 w-5" /></div>
            <div>
              <p className="font-mono text-[10px] uppercase text-muted-foreground">Mod library</p>
              <h3 className="mt-1 font-display text-xl font-semibold text-foreground">Mods, shaders &amp; packs — one search.</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">Browse Modrinth and CurseForge, install with one click, and let LowCore resolve dependencies.</p>
            </div>
          </div>
          <div className="mt-5 grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(180px,0.72fr)]">
            <div className="overflow-hidden rounded-md border border-border bg-card">
              <img src="/launcher-mods.png" alt="LowCore Mod Hub with mods, resource packs, and shaders" width={1670} height={961} className="block h-auto w-full" />
            </div>
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2 rounded-md border border-border bg-background px-3 py-2.5 text-xs text-muted-foreground">
                <Search className="h-3.5 w-3.5 shrink-0" /> Search mods and packs
              </div>
              {[
                { name: "Sodium", detail: "Performance" },
                { name: "Lithium", detail: "Optimization" },
                { name: "Iris", detail: "Shaders" },
                { name: "FerriteCore", detail: "Memory" },
              ].map((mod) => (
                <div key={mod.name} className="flex items-center justify-between gap-2 rounded-md border border-border bg-background px-3 py-2 text-xs">
                  <span className="min-w-0 truncate font-medium text-foreground">{mod.name}</span>
                  <span className="shrink-0 font-mono text-[9px] text-muted-foreground">{mod.detail} · Add</span>
                </div>
              ))}
            </div>
          </div>
        </article>

        <article className="glass-card card-lift rounded-lg p-5 sm:p-6 lg:col-span-5">
          <div className="flex items-start gap-3">
            <div className="rounded-md bg-primary/10 p-2.5 text-primary"><Layers className="h-5 w-5" /></div>
            <div>
              <p className="font-mono text-[10px] uppercase text-muted-foreground">Instances</p>
              <h3 className="mt-1 font-display text-xl font-semibold text-foreground">Keep every setup separate.</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">Crystal PvP, SMP, and mod testing profiles stay isolated with no config conflicts.</p>
            </div>
          </div>
          <div className="mt-5 overflow-hidden rounded-md border border-border bg-card">
            <img src="/launcher-instances.png" alt="LowCore Instances screen with separate Minecraft profiles" width={1667} height={963} className="block h-auto w-full" />
          </div>
        </article>

        <article className="glass-card card-lift rounded-lg p-5 sm:p-6 lg:col-span-5">
          <div className="flex items-start gap-3">
            <div className="rounded-md bg-primary/10 p-2.5 text-primary"><UsersRound className="h-5 w-5" /></div>
            <div>
              <p className="font-mono text-[10px] uppercase text-muted-foreground">Accounts</p>
              <h3 className="mt-1 font-display text-xl font-semibold text-foreground">Microsoft or offline. Your choice.</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">Use secure Microsoft sign-in or a local offline profile, then switch without leaving your launcher.</p>
            </div>
          </div>
          <div className="mt-5 overflow-hidden rounded-md border border-border bg-card">
            <img src="/launcher-hero.png" alt="LowCore home screen with the active instance and account controls" width={1667} height={962} className="block h-auto w-full" />
          </div>
        </article>

        <article className="glass-card card-lift rounded-lg p-5 sm:p-6 lg:col-span-7">
          <div className="grid gap-5 md:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] md:items-center">
            <div>
              <div className="mb-4 inline-flex rounded-md bg-primary/10 p-2.5 text-primary"><Cpu className="h-5 w-5" /></div>
              <p className="font-mono text-[10px] uppercase text-muted-foreground">Competitive &amp; low-end ready</p>
              <h3 className="mt-1 font-display text-xl font-semibold text-foreground">More frames. Less friction.</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">Fabric workflows are tuned for older CPUs and integrated graphics, with the tools you need close at hand.</p>
              <div className="mt-4 flex flex-wrap gap-2 font-mono text-[9px] uppercase text-muted-foreground">
                <span className="rounded-sm border border-border px-2 py-1">Fabric</span>
                <span className="rounded-sm border border-border px-2 py-1">Sodium</span>
                <span className="rounded-sm border border-border px-2 py-1">Lithium</span>
              </div>
            </div>
            <div className="overflow-hidden rounded-md border border-border bg-card">
              <img src="/launcher-stats.png" alt="LowCore Stats screen showing playtime and activity" width={1662} height={962} className="block h-auto w-full" />
            </div>
          </div>
        </article>
      </div>
    </section>
  );
}

function ProductScreenshots() {
  const screens = [
    {
      title: "Organize every instance",
      description: "Keep separate game setups together and open the one you want to play.",
      src: "/launcher-instances.png",
      alt: "LowCore Instances page with separate Minecraft profiles and instance controls",
      width: 1667,
      height: 963,
    },
    {
      title: "Track your play at a glance",
      description: "Review playtime, sessions, activity, and trends from your client.",
      src: "/launcher-stats.png",
      alt: "LowCore Stats page showing playtime, sessions, activity, and playtime trends",
      width: 1662,
      height: 962,
    },
  ] as const;

  return (
    <section
      className="scroll-mt-20 border-y border-border bg-card/30 py-16 sm:py-20"
      aria-labelledby="product-screenshots-title"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="max-w-2xl">
          <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
            Inside LowCore
          </p>
          <h2
            id="product-screenshots-title"
            className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl"
          >
            Your whole Minecraft setup, in one place.
          </h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">
            Manage isolated instances and check your play history without leaving LowCore.
          </p>
        </div>
        <div className="mt-10 grid gap-8 md:grid-cols-2">
          {screens.map((screen) => (
            <figure key={screen.title} className="min-w-0">
              <div className="overflow-hidden rounded-lg border border-border bg-card">
                <img
                  src={screen.src}
                  alt={screen.alt}
                  width={screen.width}
                  height={screen.height}
                  className="block h-auto w-full"
                />
              </div>
              <figcaption className="pt-4">
                <h3 className="font-display text-lg font-semibold text-foreground">
                  {screen.title}
                </h3>
                <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                  {screen.description}
                </p>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
    </section>
  );
}

function ModsSection() {
  const points = [
    {
      icon: Search,
      title: "One search box for everything",
      body: "Find mods, resource packs, and shaders from a single, clean search bar.",
    },
    {
      icon: Puzzle,
      title: "Dependency resolution built in",
      body: "Pick a mod and LowCore resolves every dependency for your instance automatically.",
    },
    {
      icon: CloudDownload,
      title: "Install with one click",
      body: "Download straight to the selected instance — no manual file juggling.",
    },
  ];

  return (
    <section id="mods" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6 sm:py-28">
      <div className="grid items-center gap-12 lg:grid-cols-2">
        <div className="relative order-2 lg:order-1">
          <div className="glass-card card-lift overflow-hidden rounded-2xl shadow-2xl">
            <img
              src="/launcher-mods.png"
              alt="LowCore Mod Hub with searchable mods, shaders, and resource packs"
              width={1670}
              height={961}
              className="block w-full"
            />
          </div>
        </div>
        <div className="order-1 lg:order-2">
          <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
            Mod Management
          </p>
          <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
            Easy mod management, zero headaches.
          </h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">
            Managing mods is lightning-fast and easy: search, click, done. LowCore resolves
            every dependency for you and installs straight into your instance — everything
            handled in one place, without touching a single folder.
          </p>
          <div className="mt-8 space-y-5">
            {points.map((point) => (
              <div key={point.title} className="flex items-start gap-4">
                <div className="inline-flex shrink-0 rounded-xl bg-coral/10 p-2.5 text-coral ring-1 ring-coral/20">
                  <point.icon className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="font-display font-semibold text-foreground">{point.title}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                    {point.body}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Customization() {
  const points = [
    {
      icon: Palette,
      title: "Make it yours",
      body: "Client themes built right in — switch the whole launcher look, like OLED Black, from a single dropdown.",
    },
    {
      icon: AppWindow,
      title: "Tune your game window",
      body: "Set your own width and height, or start straight into fullscreen. It remembers it for next time.",
    },
    {
      icon: FolderOpen,
      title: "Your folders, your rules",
      body: "Choose exactly where your instances, libraries, auto Java, and downloads live — everything stays where you put it.",
    },
  ];

  return (
    <section id="customize" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6 sm:py-28">
      <div className="grid items-center gap-12 lg:grid-cols-2">
        <div>
          <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
            Easy to Use &amp; Customizable
          </p>
          <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
            Simple on the surface. Deep where it counts.
          </h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">
            LowCore is easy to use out of the box and customizable where it matters: themes,
            resolutions, folders, accounts and instances — all handled in one clean place,
            with no config files or tech skills required.
          </p>
          <div className="mt-8 space-y-5">
            {points.map((point) => (
              <div key={point.title} className="flex items-start gap-4">
                <div className="inline-flex shrink-0 rounded-xl bg-coral/10 p-2.5 text-coral ring-1 ring-coral/20">
                  <point.icon className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="font-display font-semibold text-foreground">{point.title}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                    {point.body}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative">
          <div className="glass-card card-lift overflow-hidden rounded-2xl shadow-2xl">
            <img
              src="/launcher-settings.png"
              alt="LowCore Wardrobe page for previewing and managing Minecraft skins and capes"
              width={1662}
              height={964}
              className="block w-full"
            />
          </div>
        </div>
      </div>
    </section>
  );
}

function PlansSection() {
  return (
    <section
      id="plans"
      className="scroll-mt-20 border-y border-border bg-card/30 py-20 sm:py-28"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
            Compare Plans
          </h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">
            Lightweight Minecraft performance for everyone. Upgrade to LowCore Pro for advanced
            customization, automation, and exclusive engines.
          </p>
        </div>

        <div className="mt-12 grid items-stretch gap-6 lg:grid-cols-2">
          <article className="glass-card card-lift flex flex-col rounded-lg p-6 sm:p-8">
            <div className="flex items-center justify-between gap-4">
              <span className="inline-flex rounded-full border border-border bg-muted/50 px-3 py-1 text-xs font-semibold uppercase text-muted-foreground">
                Free forever
              </span>
            </div>
            <h3 className="mt-5 font-display text-2xl font-bold text-foreground">LowCore Free</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              Essential lightweight launching &amp; optimization.
            </p>
            <ul className="mt-7 space-y-4">
              {FREE_PLAN_FEATURES.map((feature) => (
                <li key={feature.id} className="flex items-start gap-3">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                  <span className="text-sm leading-relaxed text-foreground">{feature.title}</span>
                </li>
              ))}
            </ul>
            <Button asChild variant="outline" className="mt-8 w-full">
              <a href="#download">
                Download Free
                <ArrowRight className="h-4 w-4" />
              </a>
            </Button>
          </article>

          <article className="card-lift relative flex flex-col overflow-hidden rounded-lg border border-coral/40 bg-card p-6 ring-1 ring-coral/20 sm:p-8">
            <div className="absolute inset-x-0 top-0 h-1 bg-coral/80" aria-hidden="true" />
            <div className="flex items-center justify-between gap-4">
              <span className="inline-flex rounded-full border border-coral/30 bg-coral/10 px-3 py-1 text-xs font-semibold uppercase text-coral">
                Pro / Supporter
              </span>
              <Crown className="h-5 w-5 shrink-0 text-coral" aria-hidden="true" />
            </div>
            <h3 className="mt-5 font-display text-2xl font-bold text-foreground">LowCore Pro</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              Full visual customization, PvP HUDs, hardware auto-tuning, and Horizon.
            </p>
            <div className="mt-5 border-t border-border pt-5">
              <p className="text-sm font-semibold text-foreground">Everything in Free, plus</p>
              <ul className="mt-4 space-y-4">
                {PRO_PLAN_FEATURES.map((feature) => (
                  <li key={feature.id} className="flex items-start gap-3">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-coral" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="text-sm font-semibold leading-relaxed text-foreground">
                        {feature.title}
                      </p>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {feature.description}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <div className="mt-8 grid gap-3 sm:grid-cols-2">
              <Button asChild className="w-full">
                <a href={PRO_PURCHASE_URL} target="_blank" rel="noopener noreferrer">
                  Purchase LowCore Pro
                  <ArrowRight className="h-4 w-4" />
                </a>
              </Button>
              <Button asChild variant="outline" className="w-full">
                <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer">
                  <MessageSquare className="h-4 w-4" />
                  Join Discord
                </a>
              </Button>
            </div>
          </article>
        </div>

        <div className="mt-12">
          <h3 className="font-display text-xl font-semibold text-foreground">Feature comparison</h3>
          <div className="mt-4 overflow-x-auto rounded-lg border border-border">
            <table className="w-full min-w-[36rem] border-collapse text-sm" aria-label="LowCore Free and LowCore Pro feature comparison">
              <thead className="bg-muted/40 text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-3 text-left font-semibold">Feature</th>
                  <th scope="col" className="px-4 py-3 text-center font-semibold">LowCore Free</th>
                  <th scope="col" className="px-4 py-3 text-center font-semibold text-coral">LowCore Pro</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {PLAN_COMPARISON.map((feature) => (
                  <tr key={feature.id}>
                    <th scope="row" className="px-4 py-3 text-left font-medium text-foreground">
                      {feature.title}
                    </th>
                    <td className="px-4 py-3 text-center">
                      {feature.free ? (
                        <Check className="mx-auto h-4 w-4 text-muted-foreground" aria-label="Included" />
                      ) : (
                        <span className="text-muted-foreground" aria-label="Not included">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {feature.pro && (
                        <Check className="mx-auto h-4 w-4 text-coral" aria-label="Included" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

function Security() {
  return (
    <section id="security" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6 sm:py-28">
      <div className="glass-card card-lift relative overflow-hidden rounded-3xl p-8 sm:p-12">
        <div
          className="absolute -right-24 -top-24 h-64 w-64 rounded-full bg-mint/10 blur-3xl"
          aria-hidden="true"
        />
        <div className="relative flex flex-col items-start gap-8 sm:flex-row sm:items-center">
          <div className="inline-flex rounded-2xl bg-mint/10 p-4 text-mint ring-1 ring-mint/25">
            <ShieldCheck className="h-10 w-10" />
          </div>
          <div className="flex-1">
            <p className="font-display text-sm font-semibold uppercase tracking-widest text-mint">
              Security
            </p>
            <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground">
              Verified clean. 0/62.
            </h2>
            <p className="mt-4 max-w-xl leading-relaxed text-muted-foreground">
              LowCore is compiled with native toolchains and ships a fully clean
              VirusTotal report — zero malware flags across all 62 engines. Your worlds,
              your accounts, your machine: untouched.
            </p>
          </div>
          <a
            href="#download"
            className="group inline-flex items-center gap-2 whitespace-nowrap rounded-xl bg-secondary px-6 py-3 text-sm font-semibold text-secondary-foreground ring-1 ring-border transition-colors hover:bg-accent"
          >
            Get the installer
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </a>
        </div>
      </div>
    </section>
  );
}

function FAQSection() {
  const questions = [
    {
      question: "Is LowCore safe and open source?",
      answer: "LowCore is open source, and its current VirusTotal scan is clean across all 62 engines. Review the project source on GitHub before installing.",
    },
    {
      question: "Does it support Fabric and mods?",
      answer: "Yes. LowCore is built around Fabric and includes a browser for mods, shaders, and resource packs, with dependency resolution for your instances.",
    },
    {
      question: "Which operating systems are supported?",
      answer: "LowCore provides Windows 64-bit and Linux downloads. The download menu always points to the newest release for each platform.",
    },
    {
      question: "How does it use so little RAM?",
      answer: "The launcher is built with Python and PyQt6 instead of an embedded browser shell, keeping the launcher itself lightweight while Minecraft runs.",
    },
  ];

  return (
    <section id="faq" className="border-y border-border bg-card/30 py-16 sm:py-20" aria-labelledby="faq-title">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 sm:px-6 lg:grid-cols-[minmax(0,0.7fr)_minmax(0,1.3fr)]">
        <div>
          <p className="font-mono text-xs uppercase text-coral">FAQ</p>
          <h2 id="faq-title" className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl">Quick answers.</h2>
        </div>
        <Accordion type="single" collapsible className="border-t border-border">
          {questions.map((item, index) => (
            <AccordionItem key={item.question} value={`faq-${index}`} className="border-border">
              <AccordionTrigger className="text-left text-sm font-semibold text-foreground hover:no-underline sm:text-base">
                {item.question}
              </AccordionTrigger>
              <AccordionContent className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
                {item.answer}
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </div>
    </section>
  );
}

function Download() {
  const steps = [
    { title: "Choose your platform", body: "Select Windows or Linux. Both links follow the newest release." },
    { title: "Install LowCore", body: "Run the Windows setup file or follow the Linux ZIP instructions." },
    { title: "Launch & play", body: "Open your profile, choose an instance, and jump into Minecraft." },
  ];

  return (
    <section id="download" className="hero-aurora relative scroll-mt-20 border-t border-border py-16 sm:py-20">
      <div className="dot-grid absolute inset-0" aria-hidden="true" />
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="font-mono text-xs uppercase text-coral">Get LowCore</p>
          <h2 className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl">Your next launch starts here.</h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">Choose your system and download the latest release.</p>
        </div>
        <div className="mt-8 flex justify-center">
          <PlatformDownloadButtons />
        </div>
        <div className="mt-10 grid divide-y divide-border border-y border-border md:grid-cols-3 md:divide-x md:divide-y-0">
          {steps.map((step, index) => (
            <div key={step.title} className="py-4 md:px-5 md:py-5">
              <p className="font-mono text-xs text-coral">0{index + 1}</p>
              <h3 className="mt-2 font-display font-semibold text-foreground">{step.title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-border py-8">
      <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div>
          <div className="flex items-center gap-3"><Logo /><span className="font-mono text-[10px] text-muted-foreground">{SITE_VERSION}</span></div>
          <p className="mt-3 max-w-2xl text-xs leading-relaxed text-muted-foreground">
            Not an official Minecraft product. Not affiliated with, approved by, or associated with Mojang or Microsoft.
          </p>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 text-muted-foreground transition-colors hover:text-foreground">
            <Github className="h-4 w-4" /> GitHub
          </a>
          <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 text-muted-foreground transition-colors hover:text-foreground">
            <MessageSquare className="h-4 w-4" /> Discord
          </a>
        </div>
      </div>
    </footer>
  );
}

function Index() {
  return (
    <div className="min-h-screen bg-background">
      <Navbar />
      <main>
        <Hero />
        <LauncherPreview />
        <PerformanceSnapshot />
        <Features />
        <PlansSection />
        <FAQSection />
        <Download />
      </main>
      <Footer />
    </div>
  );
}
