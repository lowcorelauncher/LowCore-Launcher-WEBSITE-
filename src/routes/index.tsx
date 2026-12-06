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
  const linuxPrimary = os === "linux";
  const [discordInvitationOpen, setDiscordInvitationOpen] = React.useState(false);

  const windowsButton = (
    <a
      href={DOWNLOAD_URL}
      download="LowCoreClientSetup.exe"
      onClick={(event) => {
        event.preventDefault();
        startDirectDownload(DOWNLOAD_URL, "LowCoreClientSetup.exe");
        setDiscordInvitationOpen(true);
      }}
      className={cn(
        "order-2 sm:order-none",
        linuxPrimary ? secondaryButtonClass : primaryButtonClass,
      )}
    >
      <DownloadIcon className="h-5 w-5 transition-transform group-hover:translate-y-0.5" />
      <span className="flex flex-col items-start leading-tight">
        <span>Download for Windows (.exe)</span>
        <span className="text-xs font-normal opacity-80">v1.3 • Windows 64-bit</span>
      </span>
    </a>
  );

  const linuxButton = (
    <LinuxDownloadButton
      onDownloadInstructionsClosed={() => {
        window.setTimeout(() => setDiscordInvitationOpen(true), 200);
      }}
      className={cn(
        "order-1 sm:order-none",
        linuxPrimary ? primaryButtonClass : secondaryButtonClass,
      )}
    />
  );

  return (
    <>
      <div className="flex flex-col items-center justify-center gap-4 sm:flex-row">
        {linuxPrimary ? (
          <React.Fragment key="linux-first">
            {linuxButton}
            {windowsButton}
          </React.Fragment>
        ) : (
          <React.Fragment key="windows-first">
            {windowsButton}
            {linuxButton}
          </React.Fragment>
        )}
      </div>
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
  { label: "Mods", href: "#mods" },
  { label: "Customize", href: "#customize" },
  { label: "Performance", href: "#performance" },
  { label: "Plans", href: "#plans" },
  { label: "Security", href: "#security" },
  { label: "Discord", href: DISCORD_URL, external: true },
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
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Logo />
        <nav className="hidden items-center gap-7 md:flex">
          {NAV_LINKS.map((link) => (
            <a
              key={link.label}
              href={link.href}
              {...("external" in link ? { target: "_blank", rel: "noopener noreferrer" } : {})}
              className="text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
            >
              {link.label}
            </a>
          ))}
        </nav>
        <a
          href="#download"
          className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground transition-all hover:opacity-90"
        >
          Download Now
        </a>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section id="top" className="hero-aurora relative overflow-hidden pt-16">
      <div className="grid-fade absolute inset-0" aria-hidden="true" />
      <div className="relative mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pb-20 sm:pt-20">
        <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,0.88fr)_minmax(0,1.12fr)] lg:gap-10">
          <div className="max-w-xl">
            <div className="mb-6 flex flex-wrap gap-2">
              <span className="chip">Native Minecraft client</span>
              <span className="chip chip-mint">
                <ShieldCheck className="h-3.5 w-3.5" />
                VirusTotal 0/62
              </span>
              <span className="chip">100 MB footprint</span>
            </div>
            <h1 className="font-display text-5xl font-bold leading-[1.04] text-foreground sm:text-6xl">
              LowCore
              <br />
              <span className="text-coral">Client.</span>
            </h1>
            <p className="mt-5 font-display text-xl font-semibold text-foreground sm:text-2xl">
              Launch Faster. Play Smoother.
            </p>
            <p className="mt-4 max-w-lg text-base leading-relaxed text-muted-foreground sm:text-lg">
              A lightweight, easy-to-use Minecraft client that keeps instances, mods, accounts,
              and settings together — so you can get in and play without the busywork.
            </p>
            <div className="mt-8">
              <PlatformDownloadButtons />
            </div>
            <div className="mt-4 flex flex-wrap gap-3">
              <a
                href={DISCORD_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="glass-card card-lift inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold text-foreground"
              >
                <MessageSquare className="h-4 w-4 text-mint" />
                Join Discord
              </a>
              <a
                href={GITHUB_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="glass-card card-lift inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold text-foreground"
              >
                <Github className="h-4 w-4" />
                GitHub
              </a>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-2xl lg:max-w-none">
            <div className="overflow-hidden rounded-lg border border-border bg-card shadow-2xl">
              <img
                src="/launcher-hero.png"
                alt="LowCore home screen with the active game instance and instance list"
                width={1667}
                height={962}
                className="block w-full"
              />
            </div>
            <div className="mt-3 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
              <span>Everything you need, in one place.</span>
              <span className="font-semibold text-coral">LOWCORE CLIENT / v1.3</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function PerformanceSnapshot() {
  return (
    <section
      id="performance"
      className="scroll-mt-20 border-y border-border bg-card/30 py-14 sm:py-20"
      aria-labelledby="performance-title"
    >
      <div className="mx-auto grid max-w-6xl gap-9 px-4 sm:px-6 lg:grid-cols-[0.8fr_1.2fr] lg:items-center lg:gap-14">
        <div className="max-w-md">
          <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
            Performance snapshot
          </p>
          <h2 id="performance-title" className="mt-3 font-display text-3xl font-bold text-foreground sm:text-4xl">
            Lightweight by design.
          </h2>
          <p className="mt-4 leading-relaxed text-muted-foreground">
            LowCore Client stays out of the way when you are not using it, and keeps its footprint
            small while you play.
          </p>
        </div>
        <div className="grid divide-y divide-border sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          {PERFORMANCE_STATS.map((stat) => (
            <div key={stat.label} className="py-5 sm:px-5 sm:py-2 lg:px-6">
              <p className="text-xs font-semibold uppercase text-muted-foreground">{stat.label}</p>
              <p className="mt-2 font-display text-4xl font-bold text-coral sm:text-3xl lg:text-4xl">
                {stat.value}
              </p>
              <p className="mt-2 text-sm text-muted-foreground">{stat.detail}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Features() {
  return (
    <section id="features" className="relative mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6 sm:py-28">
      <div className="max-w-2xl">
        <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
          Features
        </p>
        <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
          Everything you need. Nothing you don't.
        </h2>
        <p className="mt-4 text-muted-foreground">
          Built from scratch for speed — no wrappers, no webviews, no wasted megabytes.
        </p>
      </div>

      <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((feature) => (
          <div
            key={feature.title}
            className="glass-card card-lift group rounded-2xl p-6"
          >
            <div className="inline-flex rounded-xl bg-coral/10 p-3 text-coral ring-1 ring-coral/20 transition-colors group-hover:bg-coral/15">
              <feature.icon className="h-6 w-6" />
            </div>
            <h3 className="mt-5 font-display text-lg font-semibold text-foreground">
              {feature.title}
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{feature.body}</p>
          </div>
        ))}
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

function Download() {
  const steps = [
    {
      title: "Download",
      body: "Grab the installer for your platform — LowCoreClientSetup.exe v1.3 on Windows or the Linux .zip.",
    },
    {
      title: "Run the installer wizard",
      body: "A few clicks and you're done. No administrator rights needed.",
    },
    {
      title: "Launch & play",
      body: "Open it from your desktop shortcut and jump straight into your worlds.",
    },
  ];

  return (
    <section
      id="download"
      className="hero-aurora relative scroll-mt-20 border-t border-border py-20 sm:py-28"
    >
      <div className="grid-fade absolute inset-0" aria-hidden="true" />
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="font-display text-sm font-semibold uppercase tracking-widest text-coral">
            Download
          </p>
          <h2 className="mt-3 font-display text-3xl font-bold tracking-tight text-foreground sm:text-4xl">
            Ready in under a minute.
          </h2>
        </div>

        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {steps.map((step, index) => (
            <div key={step.title} className="glass-card card-lift relative rounded-2xl p-6">
              <div className="font-display text-5xl font-bold text-coral/25">
                {String(index + 1).padStart(2, "0")}
              </div>
              <h3 className="mt-3 font-display text-lg font-semibold text-foreground">
                {step.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-12 flex flex-col items-center">
          <PlatformDownloadButtons />
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-border py-10">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-6 px-4 sm:flex-row sm:px-6">
        <div className="flex flex-col items-center gap-3 sm:items-start">
          <Logo />
          <p className="text-center text-xs text-muted-foreground sm:text-left">
            Copyright © 2026 LowCore. Not an official Minecraft product, not approved by or
            associated with Mojang or Microsoft.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <a
            href={DISCORD_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Discord"
            className="glass-card card-lift rounded-xl p-2.5 text-muted-foreground transition-colors hover:text-foreground"
          >
            <MessageSquare className="h-5 w-5" />
          </a>
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="GitHub"
            className="glass-card card-lift rounded-xl p-2.5 text-muted-foreground transition-colors hover:text-foreground"
          >
            <Github className="h-5 w-5" />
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
        <PerformanceSnapshot />
        <ProductScreenshots />
        <Features />
        <ModsSection />
        <Customization />
        <PlansSection />
        <Security />
        <Download />
      </main>
      <Footer />
    </div>
  );
}
