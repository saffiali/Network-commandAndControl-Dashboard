import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  ChevronDown,
  FlaskConical,
  Laptop,
  LayoutDashboard,
  Lock,
  type LucideIcon,
  RefreshCw,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";

export type NavTab =
  | "overview"
  | "devices"
  | "policies"
  | "explorer"
  | "settings";

interface AppShellProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  piholeUrl: string;
  piholeConnected: boolean;
  demoMode: boolean;
  globalBlockingEnabled: boolean;
  globalBlockingTimer: number | null;
  deviceCount: number;
  pausedDeviceCount: number;
  onSetGlobalBlocking: (enabled: boolean, timerSeconds?: number | null) => void;
  onRefresh: () => void;
  onLockDashboard: () => void;
  statusBanner: { type: "info" | "error" | "success"; message: string } | null;
  onDismissBanner: () => void;
  isRefreshing: boolean;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{
  id: NavTab;
  label: string;
  icon: LucideIcon;
}> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "devices", label: "Devices & Usage", icon: Laptop },
  { id: "policies", label: "Parental Policies", icon: Shield },
  { id: "explorer", label: "Live DNS Activity", icon: Activity },
  { id: "settings", label: "Settings", icon: Settings },
];

export const AppShell: React.FC<AppShellProps> = ({
  activeTab,
  onSelectTab,
  piholeUrl,
  piholeConnected,
  demoMode,
  globalBlockingEnabled,
  globalBlockingTimer,
  deviceCount,
  pausedDeviceCount,
  onSetGlobalBlocking,
  onRefresh,
  onLockDashboard,
  statusBanner,
  onDismissBanner,
  isRefreshing,
  children,
}) => {
  const [dnsMenuOpen, setDnsMenuOpen] = useState(false);
  const dnsMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!dnsMenuOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (
        dnsMenuRef.current &&
        !dnsMenuRef.current.contains(e.target as Node)
      ) {
        setDnsMenuOpen(false);
      }
    };
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDnsMenuOpen(false);
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [dnsMenuOpen]);

  // Auto-dismiss success/info banners after 4.5s so they don't clutter the layout
  useEffect(() => {
    if (!statusBanner || statusBanner.type === "error") return;
    const id = window.setTimeout(() => {
      onDismissBanner();
    }, 4500);
    return () => window.clearTimeout(id);
  }, [statusBanner, onDismissBanner]);

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink-primary">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-ink-strong focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-hairline bg-surface/95 backdrop-blur">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex min-h-[4rem] py-2 items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-hairline bg-subtle text-ink-accent">
                <Shield className="h-5 w-5" aria-hidden={true} />
              </div>
              <div className="min-w-0">
                <span className="block truncate text-sm font-semibold tracking-tight text-ink-primary">
                  Network Command &amp; Parental Control
                </span>
                <span className="block truncate text-xs text-ink-secondary font-mono">
                  {demoMode ? "Interactive Demo Sandbox" : piholeUrl}
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-wrap justify-end">
              {demoMode ? (
                <button
                  type="button"
                  onClick={() => onSelectTab("settings")}
                  className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 bg-subtle px-2.5 py-1 text-xs font-medium text-ink-primary hover:bg-slate-200 transition-colors"
                  title="Running simulated household data — click to connect a live Pi-hole v6"
                >
                  <FlaskConical className="h-3.5 w-3.5 text-ink-accent" aria-hidden={true} />
                  <span>Demo Sandbox</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => onSelectTab("settings")}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                    piholeConnected
                      ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                      : "border-amber-200 bg-amber-50 text-amber-900 hover:bg-amber-100"
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      piholeConnected ? "bg-emerald-600" : "bg-amber-600"
                    }`}
                    aria-hidden={true}
                  />
                  <span>
                    {piholeConnected ? "Pi-hole Connected" : "Connect Pi-hole"}
                  </span>
                </button>
              )}

              {piholeConnected && (
                <div className="relative" ref={dnsMenuRef}>
                  <button
                    type="button"
                    aria-expanded={dnsMenuOpen}
                    aria-haspopup="menu"
                    onClick={() => setDnsMenuOpen((prev) => !prev)}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                      globalBlockingEnabled
                        ? "border-hairline bg-surface text-ink-primary hover:bg-subtle"
                        : "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                    }`}
                  >
                    {globalBlockingEnabled ? (
                      <>
                        <ShieldCheck
                          className="h-3.5 w-3.5 text-emerald-700"
                          aria-hidden={true}
                        />
                        <span className="hidden sm:inline">DNS Protection On</span>
                        <span className="sm:hidden">Protected</span>
                      </>
                    ) : (
                      <>
                        <ShieldAlert
                          className="h-3.5 w-3.5 text-red-700"
                          aria-hidden={true}
                        />
                        <span>
                          Protection Paused
                          {globalBlockingTimer
                            ? ` (${Math.ceil(globalBlockingTimer / 60)}m)`
                            : ""}
                        </span>
                      </>
                    )}
                    <ChevronDown className="h-3.5 w-3.5 opacity-70" aria-hidden={true} />
                  </button>

                  {dnsMenuOpen && (
                    <div
                      role="menu"
                      aria-label="Global Pi-hole DNS protection options"
                      className="absolute right-0 mt-1.5 w-56 rounded-md border border-hairline bg-surface py-1 shadow-lg z-40"
                    >
                      {globalBlockingEnabled ? (
                        <>
                          <div className="px-3 py-1.5 text-[11px] font-medium text-ink-secondary border-b border-hairline">
                            Temporarily pause Pi-hole filtering:
                          </div>
                          {[
                            { label: "Pause for 5 minutes", secs: 300 },
                            { label: "Pause for 15 minutes", secs: 900 },
                            { label: "Pause for 1 hour", secs: 3600 },
                            { label: "Disable until re-enabled", secs: null },
                          ].map((opt) => (
                            <button
                              key={opt.label}
                              type="button"
                              role="menuitem"
                              onClick={() => {
                                setDnsMenuOpen(false);
                                onSetGlobalBlocking(false, opt.secs);
                              }}
                              className="block w-full px-3 py-2 text-left text-xs text-ink-primary hover:bg-subtle"
                            >
                              {opt.label}
                            </button>
                          ))}
                        </>
                      ) : (
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setDnsMenuOpen(false);
                            onSetGlobalBlocking(true, null);
                          }}
                          className="block w-full px-3 py-2 text-left text-xs font-semibold text-emerald-800 hover:bg-emerald-50"
                        >
                          Resume Global DNS Protection Now
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}

              <button
                type="button"
                onClick={onRefresh}
                disabled={isRefreshing}
                className="ncc-btn-secondary !px-2.5 !py-1.5 text-xs"
                aria-label="Refresh network telemetry"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`}
                  aria-hidden={true}
                />
                <span className="hidden md:inline">Refresh</span>
              </button>

              <button
                type="button"
                onClick={onLockDashboard}
                className="ncc-btn-secondary !px-2.5 !py-1.5 text-xs"
                aria-label="Lock parental admin dashboard"
              >
                <Lock className="h-3.5 w-3.5" aria-hidden={true} />
                <span className="hidden md:inline">Lock</span>
              </button>
            </div>
          </div>

          <nav
            aria-label="Primary dashboard sections"
            className="-mb-px flex gap-1 overflow-x-auto"
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isCurrent = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  aria-current={isCurrent ? "page" : undefined}
                  className={`inline-flex items-center gap-2 whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors ${
                    isCurrent
                      ? "border-ink-strong text-ink-primary"
                      : "border-transparent text-ink-secondary hover:border-slate-300 hover:text-ink-primary"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden={true} />
                  <span>{item.label}</span>
                  {item.id === "devices" && deviceCount > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[11px] font-mono ${
                        pausedDeviceCount > 0
                          ? "bg-red-100 text-red-800"
                          : "bg-subtle text-ink-secondary"
                      }`}
                    >
                      {pausedDeviceCount > 0
                        ? `${pausedDeviceCount} paused`
                        : deviceCount}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <div
        aria-live="polite"
        className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8"
      >
        {statusBanner && (
          <div
            role={statusBanner.type === "error" ? "alert" : "status"}
            className={`mt-4 flex items-center justify-between gap-3 rounded-md border px-4 py-2.5 text-sm ${
              statusBanner.type === "error"
                ? "border-red-200 bg-red-50 text-red-900"
                : statusBanner.type === "success"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : "border-hairline bg-surface text-ink-primary"
            }`}
          >
            <span>{statusBanner.message}</span>
            <button
              type="button"
              onClick={onDismissBanner}
              aria-label="Dismiss notification"
              className="rounded p-1 text-xs opacity-75 hover:opacity-100"
            >
              <X className="h-4 w-4" aria-hidden={true} />
            </button>
          </div>
        )}
      </div>

      <main
        id="main-content"
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8"
      >
        {children}
      </main>

      <footer className="border-t border-hairline bg-surface py-4">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 text-xs text-ink-secondary sm:flex-row sm:px-6 lg:px-8">
          <span>
            Pi-hole v6 Network Monitoring &amp; Parental Admin Control Plane
          </span>
          <span className="font-mono">
            Non-destructive group namespace: ncc_*
          </span>
        </div>
      </footer>
    </div>
  );
};
