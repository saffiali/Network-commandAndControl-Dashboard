import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Ban,
  Clock,
  FlaskConical,
  Globe,
  Laptop,
  Moon,
  Play,
  RefreshCw,
  Settings,
  ShieldAlert,
  Users,
  WifiOff,
} from "lucide-react";
import type { NetworkDevice, OverviewResponse } from "../types/api";
import {
  formatNumber,
  formatPauseCountdown,
  formatRelativeTime,
} from "../utils/format";

interface OverviewPageProps {
  data: OverviewResponse | null;
  devices: NetworkDevice[];
  loading: boolean;
  piholeUnavailable: boolean;
  errorMessage: string | null;
  onInspectDevice: (deviceKey: string) => void;
  onQuickBlockDevice: (
    device: NetworkDevice,
    durationMinutes?: number | null,
    untilTomorrow?: boolean
  ) => void;
  onQuickResumeDevice: (device: NetworkDevice) => void;
  onBulkPauseProfile: (
    profileTag: string,
    durationMinutes: number | null,
    untilTomorrow: boolean
  ) => void;
  onResumeAllPaused: () => void;
  onEnableDemoMode: () => void;
  onRetryConnection: () => void;
  onNavigateDevices: () => void;
  onNavigatePolicies: () => void;
  onNavigateSettings: () => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  data,
  devices,
  loading,
  piholeUnavailable,
  errorMessage,
  onInspectDevice,
  onQuickBlockDevice,
  onQuickResumeDevice,
  onBulkPauseProfile,
  onResumeAllPaused,
  onEnableDemoMode,
  onRetryConnection,
  onNavigateDevices,
  onNavigatePolicies,
  onNavigateSettings,
}) => {
  // Live ticker so pause countdowns update smoothly without manual reload
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 15000);
    return () => window.clearInterval(id);
  }, []);

  if (piholeUnavailable) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
            Network &amp; Parental Overview
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Connect your Pi-hole v6 instance or switch to Demo Sandbox mode to explore the dashboard.
          </p>
        </div>

        <section className="ncc-card p-6 sm:p-8 space-y-5">
          <div className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink-primary">
              Pi-hole v6 Connection Unavailable
            </h2>
            <p className="text-sm text-ink-secondary max-w-2xl">
              {errorMessage ||
                "Could not authenticate or reach your Pi-hole v6 server. Verify the Pi-hole URL and password in Settings, or explore all features offline using Demo Sandbox mode."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={onNavigateSettings}
              className="ncc-btn-primary"
            >
              <Settings className="h-4 w-4" aria-hidden={true} />
              Configure Pi-hole Connection
            </button>
            <button
              type="button"
              onClick={onRetryConnection}
              disabled={loading}
              className="ncc-btn-secondary"
            >
              <RefreshCw
                className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}
                aria-hidden={true}
              />
              Retry Connection
            </button>
            <button
              type="button"
              onClick={onEnableDemoMode}
              className="ncc-btn-secondary"
            >
              <FlaskConical className="h-4 w-4" aria-hidden={true} />
              Try Interactive Demo Sandbox
            </button>
          </div>
        </section>
      </div>
    );
  }

  const timelineSlices = (data?.timeline || []).slice(-36);
  const maxBucket = Math.max(1, ...timelineSlices.map((bucket) => bucket.total));
  const kidsCount = devices.filter(
    (d) => d.profile_tag.toLowerCase() === "kids"
  ).length;
  const pausedCount = data?.kpis.blocked_or_paused_devices ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
            Network &amp; Parental Overview
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Household device internet activity, DNS traffic categories, and instant parental controls.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onNavigatePolicies}
            className="ncc-btn-secondary text-xs"
          >
            <span>Manage App &amp; Site Rules</span>
          </button>
          <button
            type="button"
            onClick={onNavigateDevices}
            className="ncc-btn-primary text-xs"
          >
            <span>All Devices ({devices.length})</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden={true} />
          </button>
        </div>
      </div>

      {/* Household Quick Parental Actions Bar */}
      {data && (
        <section
          aria-label="Quick household parental actions"
          className="ncc-card px-4 py-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between bg-surface"
        >
          <div className="flex items-center gap-2.5 text-xs text-ink-secondary">
            <Users className="h-4 w-4 shrink-0 text-ink-accent" aria-hidden={true} />
            {kidsCount > 0 ? (
              <span>
                <strong className="font-semibold text-ink-primary">
                  Kids Profile ({kidsCount} device{kidsCount === 1 ? "" : "s"}):
                </strong>{" "}
                Pause internet across all Kids devices at once
              </span>
            ) : (
              <span>
                <strong className="font-semibold text-ink-primary">
                  Tip:
                </strong>{" "}
                Tag children&apos;s devices as <strong>Kids</strong> on the Devices tab to unlock 1-click group bedtime &amp; study pauses.
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {pausedCount > 0 && (
              <button
                type="button"
                onClick={onResumeAllPaused}
                className="ncc-btn-primary !py-1.5 !px-3 text-xs"
              >
                <Play className="h-3.5 w-3.5" aria-hidden={true} />
                Resume All Paused ({pausedCount})
              </button>
            )}
            {kidsCount > 0 && (
              <>
                <button
                  type="button"
                  onClick={() => onBulkPauseProfile("Kids", 30, false)}
                  className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                >
                  <Clock className="h-3.5 w-3.5" aria-hidden={true} />
                  Pause Kids 30m
                </button>
                <button
                  type="button"
                  onClick={() => onBulkPauseProfile("Kids", 60, false)}
                  className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                >
                  Pause Kids 1h
                </button>
                <button
                  type="button"
                  onClick={() => onBulkPauseProfile("Kids", null, true)}
                  className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                >
                  <Moon className="h-3.5 w-3.5" aria-hidden={true} />
                  Kids Bedtime (7 AM)
                </button>
              </>
            )}
          </div>
        </section>
      )}

      {loading && !data ? (
        <div
          className="ncc-card p-8 text-center text-sm text-ink-secondary"
          aria-live="polite"
        >
          Loading network telemetry...
        </div>
      ) : data ? (
        <>
          <section
            aria-label="Household network metrics"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            <article className="ncc-card p-4">
              <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-ink-secondary">
                <span>Active Devices</span>
                <Laptop className="h-4 w-4 text-ink-accent" aria-hidden={true} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-primary">
                {formatNumber(data.kpis.active_devices)}
                <span className="ml-1.5 text-sm font-normal text-ink-secondary">
                  / {formatNumber(data.kpis.total_devices)} seen
                </span>
              </p>
              <p className="mt-1 text-xs text-ink-secondary">
                Active DNS lookups in last 15 min
              </p>
            </article>

            <article className="ncc-card p-4">
              <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-ink-secondary">
                <span>Parental Controls</span>
                <WifiOff className="h-4 w-4 text-ink-accent" aria-hidden={true} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-primary">
                {formatNumber(data.kpis.blocked_or_paused_devices)}
                <span className="ml-1.5 text-sm font-normal text-ink-secondary">
                  paused · {formatNumber(data.kpis.restricted_devices)} filtered
                </span>
              </p>
              <p className="mt-1 text-xs text-ink-secondary">
                {data.global_blocked_services.length} network-wide app block
                {data.global_blocked_services.length === 1 ? "" : "s"}
              </p>
            </article>

            <article className="ncc-card p-4">
              <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-ink-secondary">
                <span>24h DNS Activity</span>
                <Globe className="h-4 w-4 text-ink-accent" aria-hidden={true} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-primary">
                {formatNumber(data.kpis.queries_24h)}
              </p>
              <p className="mt-1 text-xs text-ink-secondary">
                {formatNumber(data.kpis.unique_domains)} unique domains ·{" "}
                {data.kpis.queries_per_second} qps
              </p>
            </article>

            <article className="ncc-card p-4">
              <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-ink-secondary">
                <span>Blocked Requests (24h)</span>
                <ShieldAlert
                  className="h-4 w-4 text-ink-accent"
                  aria-hidden={true}
                />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-primary">
                {formatNumber(data.kpis.blocked_queries_24h)}
                <span className="ml-1.5 text-sm font-normal text-ink-secondary">
                  ({data.kpis.percent_blocked}%)
                </span>
              </p>
              <p className="mt-1 text-xs text-ink-secondary">
                Blocked by parental policies &amp; adlists
              </p>
            </article>
          </section>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <section
              className="ncc-card p-5 lg:col-span-2"
              aria-labelledby="timeline-heading"
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2
                    id="timeline-heading"
                    className="text-base font-semibold text-ink-primary"
                  >
                    24-Hour Network Activity Timeline
                  </h2>
                  <p className="text-xs text-ink-secondary">
                    Allowed lookups vs. blocked policy &amp; adlist requests over time
                  </p>
                </div>
                <div className="flex items-center gap-3 text-xs text-ink-secondary">
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      className="h-2.5 w-2.5 rounded-sm bg-ink-accent"
                      aria-hidden={true}
                    />
                    Allowed
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      className="h-2.5 w-2.5 rounded-sm bg-slate-300"
                      aria-hidden={true}
                    />
                    Blocked
                  </span>
                </div>
              </div>

              {timelineSlices.length === 0 ? (
                <p className="py-12 text-center text-sm text-ink-secondary">
                  No historical query intervals recorded yet.
                </p>
              ) : (
                <div className="mt-5">
                  <div
                    className="flex h-44 items-end gap-1 border-b border-hairline pb-1"
                    role="img"
                    aria-label="24-hour bar chart comparing allowed and blocked DNS requests"
                  >
                    {timelineSlices.map((b) => {
                      const allowedPct = Math.max(
                        b.allowed > 0 ? 3 : 0,
                        Math.round((b.allowed / maxBucket) * 100)
                      );
                      const blockedPct = Math.max(
                        b.blocked > 0 ? 2 : 0,
                        Math.round((b.blocked / maxBucket) * 100)
                      );
                      return (
                        <div
                          key={b.timestamp}
                          className="group relative flex h-full flex-1 flex-col justify-end"
                          title={`${b.label}: ${formatNumber(
                            b.allowed
                          )} allowed, ${formatNumber(b.blocked)} blocked`}
                        >
                          <div
                            style={{ height: `${blockedPct}%` }}
                            className="w-full rounded-t-[2px] bg-slate-300 transition-opacity group-hover:opacity-80"
                          />
                          <div
                            style={{ height: `${allowedPct}%` }}
                            className="w-full bg-ink-accent transition-opacity group-hover:opacity-90"
                          />
                        </div>
                      );
                    })}
                  </div>
                  <div className="mt-2 flex justify-between text-[11px] font-mono text-ink-secondary">
                    <span>{timelineSlices[0]?.label}</span>
                    <span>
                      {
                        timelineSlices[Math.floor(timelineSlices.length / 2)]
                          ?.label
                      }
                    </span>
                    <span>
                      {timelineSlices[timelineSlices.length - 1]?.label}
                    </span>
                  </div>
                </div>
              )}
            </section>

            <section
              className="ncc-card p-5"
              aria-labelledby="categories-heading"
            >
              <h2
                id="categories-heading"
                className="text-base font-semibold text-ink-primary"
              >
                Traffic by Category
              </h2>
              <p className="text-xs text-ink-secondary">
                Recent household queries classified by service type
              </p>

              <div className="mt-4 space-y-3">
                {data.categories.slice(0, 7).map((cat) => (
                  <div key={cat.category} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-ink-primary">
                        {cat.category}
                      </span>
                      <span className="font-mono text-ink-secondary">
                        {formatNumber(cat.queries)} ({cat.percentage}%)
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-subtle">
                      <div
                        className="h-full rounded-full bg-ink-accent"
                        style={{ width: `${Math.max(2, cat.percentage)}%` }}
                      />
                    </div>
                  </div>
                ))}
                {data.categories.length === 0 && (
                  <p className="py-8 text-center text-sm text-ink-secondary">
                    No recent query data available.
                  </p>
                )}
              </div>
            </section>
          </div>

          <section
            className="ncc-card overflow-hidden"
            aria-labelledby="quick-devices-heading"
          >
            <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
              <div>
                <h2
                  id="quick-devices-heading"
                  className="text-base font-semibold text-ink-primary"
                >
                  Most Active &amp; Restricted Devices
                </h2>
                <p className="text-xs text-ink-secondary">
                  Click any device to inspect its visited websites and app usage, or pause its internet immediately.
                </p>
              </div>
            </div>

            <div className="divide-y divide-hairline">
              {data.devices_highlight.map((dev) => {
                const effectiveCount = (
                  dev.effective_blocked_services || dev.blocked_services
                ).length;
                return (
                  <article
                    key={dev.device_key}
                    className="flex flex-col gap-3 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between hover:bg-canvas/60 transition-colors"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => onInspectDevice(dev.device_key)}
                          className="text-sm font-semibold text-ink-primary hover:underline text-left"
                        >
                          {dev.display_name}
                        </button>
                        {dev.profile_tag !== "Unassigned" && (
                          <span className="rounded border border-hairline bg-subtle px-2 py-0.5 text-[11px] font-medium text-ink-accent">
                            {dev.profile_tag}
                          </span>
                        )}
                        {dev.internet_blocked ? (
                          <span className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-800">
                            <WifiOff className="h-3 w-3" aria-hidden={true} />
                            {dev.paused_until
                              ? `Paused · ${formatPauseCountdown(
                                  dev.paused_until
                                )}`
                              : "Internet Blocked"}
                          </span>
                        ) : effectiveCount > 0 ? (
                          <span className="rounded border border-hairline bg-subtle px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                            {effectiveCount} app
                            {effectiveCount === 1 ? "" : "s"} blocked
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-secondary">
                        <span className="font-mono">
                          {dev.primary_ip || dev.mac_address}
                        </span>
                        {dev.vendor && <span>{dev.vendor}</span>}
                        <span>Last active: {formatRelativeTime(dev.last_query)}</span>
                        <span>
                          24h: {formatNumber(dev.queries_24h)} lookups (
                          {dev.block_rate_24h}% blocked)
                        </span>
                        {dev.top_services.length > 0 && (
                          <span>
                            Apps:{" "}
                            <strong className="font-medium text-ink-primary">
                              {dev.top_services.join(", ")}
                            </strong>
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      {dev.internet_blocked ? (
                        <button
                          type="button"
                          onClick={() => onQuickResumeDevice(dev)}
                          className="ncc-btn-primary !py-1.5 !px-3 text-xs"
                        >
                          <Play className="h-3.5 w-3.5" aria-hidden={true} />
                          Resume
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => onQuickBlockDevice(dev, 30, false)}
                            className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                            title={`Pause internet for 30 minutes on ${dev.display_name}`}
                          >
                            <Clock className="h-3.5 w-3.5" aria-hidden={true} />
                            30m
                          </button>
                          <button
                            type="button"
                            onClick={() => onQuickBlockDevice(dev, 60, false)}
                            className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                            title={`Pause internet for 1 hour on ${dev.display_name}`}
                          >
                            1h
                          </button>
                          <button
                            type="button"
                            onClick={() => onQuickBlockDevice(dev, null, false)}
                            className="ncc-btn-danger !py-1.5 !px-2.5 text-xs"
                            title={`Block all internet on ${dev.display_name}`}
                          >
                            <Ban className="h-3.5 w-3.5" aria-hidden={true} />
                            Block
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => onInspectDevice(dev.device_key)}
                        className="ncc-btn-secondary !py-1.5 !px-3 text-xs"
                      >
                        Usage &amp; Rules
                      </button>
                    </div>
                  </article>
                );
              })}
              {data.devices_highlight.length === 0 && (
                <div className="p-8 text-center text-sm text-ink-secondary">
                  No client devices reported by Pi-hole yet.
                </div>
              )}
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
};
