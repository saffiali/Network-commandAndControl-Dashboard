import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Ban,
  Check,
  Clock,
  Moon,
  Play,
  RotateCcw,
  Search,
  Shield,
  Sparkles,
  WifiOff,
  X,
} from "lucide-react";
import { api, ApiClientError } from "../../api/client";
import type {
  DeviceInsightsResponse,
  ServiceControlState,
} from "../../types/api";
import {
  formatClockTime,
  formatNumber,
  formatPauseCountdown,
  formatRelativeTime,
} from "../../utils/format";

interface DeviceInspectorModalProps {
  deviceKey: string | null;
  onClose: () => void;
  onMutated: (message: string) => void;
  onError: (message: string) => void;
}

type InspectorTab = "usage" | "services" | "websites" | "profile";

const PROFILE_TAGS = ["Unassigned", "Kids", "Teen", "Adult", "Guest", "IoT"];
const DEVICE_TYPES = [
  "device",
  "phone",
  "tablet",
  "laptop",
  "desktop",
  "tv",
  "console",
  "iot",
];

export const DeviceInspectorModal: React.FC<DeviceInspectorModalProps> = ({
  deviceKey,
  onClose,
  onMutated,
  onError,
}) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const [insights, setInsights] = useState<DeviceInsightsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>("usage");

  const [displayName, setDisplayName] = useState("");
  const [profileTag, setProfileTag] = useState("Unassigned");
  const [deviceType, setDeviceType] = useState("device");
  const [ownerName, setOwnerName] = useState("");
  const [notes, setNotes] = useState("");

  const [serviceSearch, setServiceSearch] = useState("");
  const [websiteSearch, setWebsiteSearch] = useState("");
  const [querySearch, setQuerySearch] = useState("");

  const loadInsights = async (key: string) => {
    setLoading(true);
    try {
      const res = await api.getDeviceInsights(key);
      setInsights(res);
      setDisplayName(res.device.display_name || "");
      setProfileTag(res.device.profile_tag || "Unassigned");
      setDeviceType(res.device.device_type || "device");
      setOwnerName(res.device.owner_name || "");
      setNotes(res.device.notes || "");
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : "Failed loading device insights."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!deviceKey) {
      setInsights(null);
      return;
    }
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    setActiveTab("usage");
    setServiceSearch("");
    setWebsiteSearch("");
    setQuerySearch("");
    void loadInsights(deviceKey);

    const timer = window.setTimeout(() => {
      closeBtnRef.current?.focus();
    }, 30);

    return () => {
      window.clearTimeout(timer);
      previousFocusRef.current?.focus?.();
    };
  }, [deviceKey]);

  // WCAG 2.1 AA Focus Trap & Escape handler
  useEffect(() => {
    if (!deviceKey) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [deviceKey, onClose]);

  const groupedServices = useMemo(() => {
    const groups: Record<string, ServiceControlState[]> = {};
    const term = serviceSearch.trim().toLowerCase();
    for (const svc of insights?.service_controls || []) {
      if (
        term &&
        !svc.name.toLowerCase().includes(term) &&
        !svc.category.toLowerCase().includes(term) &&
        !svc.description.toLowerCase().includes(term)
      ) {
        continue;
      }
      if (!groups[svc.category]) groups[svc.category] = [];
      groups[svc.category].push(svc);
    }
    return Object.entries(groups);
  }, [insights?.service_controls, serviceSearch]);

  if (!deviceKey) return null;

  const dev = insights?.device;

  const handlePauseOrBlock = async (opts: {
    blocked: boolean;
    duration_minutes?: number | null;
    until_tomorrow_morning?: boolean;
    label: string;
  }) => {
    if (!dev) return;
    setBusyAction(opts.label);
    try {
      await api.setDeviceInternet(dev.device_key, {
        blocked: opts.blocked,
        duration_minutes: opts.duration_minutes ?? null,
        until_tomorrow_morning: opts.until_tomorrow_morning ?? false,
        reason: opts.label,
      });
      await loadInsights(dev.device_key);
      onMutated(`${dev.display_name}: ${opts.label}`);
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : "Could not update device internet access."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleToggleService = async (
    serviceId: string,
    serviceName: string,
    nextBlocked: boolean
  ) => {
    if (!dev) return;
    setBusyAction(`svc:${serviceId}`);
    try {
      await api.setServicePolicy({
        service_id: serviceId,
        blocked: nextBlocked,
        scope: "device",
        device_keys: [dev.device_key],
      });
      await loadInsights(dev.device_key);
      onMutated(
        `${nextBlocked ? "Blocked" : "Unblocked"} ${serviceName} on ${
          dev.display_name
        }.`
      );
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : `Failed updating ${serviceName} rule.`
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleApplyKidsPreset = async () => {
    if (!dev || !insights) return;
    const recommendedIds = insights.service_controls
      .filter((s) => s.recommended_for_kids && !s.blocked_on_device)
      .map((s) => s.id);

    if (recommendedIds.length === 0) {
      onMutated(
        `Recommended Kids Safety Pack is already active on ${dev.display_name}.`
      );
      return;
    }

    setBusyAction("kids-preset");
    try {
      await api.setServicePolicyBatch({
        service_ids: recommendedIds,
        blocked: true,
        scope: "device",
        device_keys: [dev.device_key],
      });
      if (profileTag === "Unassigned") {
        await api.updateDeviceProfile(dev.device_key, {
          display_name: displayName || dev.display_name,
          profile_tag: "Kids",
          device_type: deviceType,
          owner_name: ownerName,
          notes,
        });
      }
      await loadInsights(dev.device_key);
      onMutated(
        `Applied ${recommendedIds.length} Kids Safety Pack rules on ${dev.display_name}.`
      );
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : "Failed applying Kids Safety Pack."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleClearAllDeviceServices = async () => {
    if (!dev || !insights) return;
    const activeIds = insights.service_controls
      .filter((s) => s.blocked_on_device)
      .map((s) => s.id);
    if (activeIds.length === 0) return;

    setBusyAction("clear-services");
    try {
      await api.setServicePolicyBatch({
        service_ids: activeIds,
        blocked: false,
        scope: "device",
        device_keys: [dev.device_key],
      });
      await loadInsights(dev.device_key);
      onMutated(`Cleared ${activeIds.length} device app blocks on ${dev.display_name}.`);
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : "Failed clearing device service blocks."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleInlineDomainRule = async (
    domain: string,
    action: "deny" | "allow"
  ) => {
    if (!dev) return;
    setBusyAction(`dom:${action}:${domain}`);
    try {
      await api.addCustomDomain({
        domain,
        action,
        include_subdomains: true,
        scope: "device",
        device_keys: [dev.device_key],
        comment: `${action === "deny" ? "Blocked" : "Allowed"} for ${
          dev.display_name
        }`,
      });
      await loadInsights(dev.device_key);
      onMutated(
        `${action === "deny" ? "Blocked" : "Allowed"} *.${domain} on ${
          dev.display_name
        }.`
      );
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : `Failed updating rule for ${domain}.`
      );
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dev) return;
    setBusyAction("save-profile");
    try {
      await api.updateDeviceProfile(dev.device_key, {
        display_name: displayName,
        profile_tag: profileTag,
        device_type: deviceType,
        owner_name: ownerName,
        notes,
      });
      await loadInsights(dev.device_key);
      onMutated(`Saved profile for ${displayName || dev.device_key}.`);
    } catch (err) {
      onError(
        err instanceof ApiClientError ? err.message : "Could not save profile."
      );
    } finally {
      setBusyAction(null);
    }
  };

  const maxHourly = Math.max(
    1,
    ...(insights?.hourly_timeline || []).map((h) => h.total)
  );

  const activeDeviceBlockCount = (insights?.service_controls || []).filter(
    (s) => s.effective_blocked
  ).length;
  const deviceScopedBlockCount = (insights?.service_controls || []).filter(
    (s) => s.blocked_on_device
  ).length;

  const siteFilter = websiteSearch.trim().toLowerCase();
  const filteredVisited = (insights?.top_visited_domains || []).filter(
    (d) =>
      !siteFilter ||
      d.root_domain.toLowerCase().includes(siteFilter) ||
      (d.service_name || "").toLowerCase().includes(siteFilter)
  );
  const filteredBlocked = (insights?.top_blocked_domains || []).filter(
    (d) =>
      !siteFilter ||
      d.root_domain.toLowerCase().includes(siteFilter) ||
      (d.service_name || "").toLowerCase().includes(siteFilter)
  );

  const filteredQueries = (insights?.recent_queries || []).filter((q) => {
    if (!querySearch.trim()) return true;
    const term = querySearch.trim().toLowerCase();
    return (
      q.domain.toLowerCase().includes(term) ||
      (q.service_name || "").toLowerCase().includes(term) ||
      q.category.toLowerCase().includes(term)
    );
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-3 sm:p-6 backdrop-blur-[1px]"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="device-inspector-title"
        className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-hairline bg-surface shadow-xl"
      >
        {/* Modal Header */}
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-hairline px-5 py-4 bg-canvas">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2
                id="device-inspector-title"
                className="text-lg font-semibold text-ink-primary"
              >
                {dev ? dev.display_name : "Inspecting Device..."}
              </h2>
              {dev && dev.profile_tag !== "Unassigned" && (
                <span className="rounded border border-hairline bg-surface px-2 py-0.5 text-xs font-medium text-ink-accent">
                  {dev.profile_tag}
                </span>
              )}
              {dev?.internet_blocked && (
                <span className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2 py-0.5 text-xs font-medium text-red-800">
                  <WifiOff className="h-3.5 w-3.5" aria-hidden={true} />
                  {dev.paused_until
                    ? `Paused · ${formatPauseCountdown(dev.paused_until)}`
                    : "Internet Blocked"}
                </span>
              )}
            </div>
            {dev && (
              <p className="mt-1 text-xs text-ink-secondary font-mono">
                IP: {dev.primary_ip || "N/A"}
                {dev.mac_address ? ` · MAC: ${dev.mac_address}` : ""}
                {dev.vendor ? ` · ${dev.vendor}` : ""}
                {dev.hostname ? ` · ${dev.hostname}` : ""}
              </p>
            )}
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close device inspector"
            className="rounded-md border border-hairline bg-surface p-1.5 text-ink-secondary hover:bg-subtle hover:text-ink-primary"
          >
            <X className="h-4 w-4" aria-hidden={true} />
          </button>
        </div>

        {/* Encrypted Private DNS Warning */}
        {dev?.dns_bypass_suspected && (
          <div
            role="status"
            className="shrink-0 border-b border-amber-200 bg-amber-50 px-5 py-2.5 text-xs text-amber-950"
          >
            <strong>Encrypted Private DNS Detected on Device:</strong> This device is sending DNS-over-TLS discovery probes (<code>_dns.resolver.arpa</code>) without standard DNS lookups. Set <strong>Private DNS &rarr; Off</strong> (Android) or disable <strong>Private Relay</strong> (Apple) so Pi-hole parental controls apply.
          </div>
        )}

        {/* Instant Internet Kill-Switch & Timed Pause Strip */}
        {dev && (
          <div className="flex shrink-0 flex-col gap-2.5 border-b border-hairline bg-surface px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="text-xs text-ink-secondary">
              <strong className="font-semibold text-ink-primary">
                Internet Access:
              </strong>{" "}
              {dev.internet_blocked
                ? dev.paused_until
                  ? `Paused (${formatPauseCountdown(dev.paused_until)})`
                  : "All DNS lookups blocked for this device"
                : "Active"}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {dev.internet_blocked ? (
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={() =>
                    handlePauseOrBlock({
                      blocked: false,
                      label: "Resumed internet access",
                    })
                  }
                  className="ncc-btn-primary !py-1.5 !px-3 text-xs"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden={true} />
                  Resume Internet Now
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        duration_minutes: 15,
                        label: "Paused internet for 15m",
                      })
                    }
                    className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
                  >
                    <Clock className="h-3 w-3" aria-hidden={true} />
                    15m
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        duration_minutes: 30,
                        label: "Paused internet for 30m",
                      })
                    }
                    className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
                  >
                    30m
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        duration_minutes: 60,
                        label: "Paused internet for 1h",
                      })
                    }
                    className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
                  >
                    1h
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        duration_minutes: 120,
                        label: "Paused internet for 2h",
                      })
                    }
                    className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
                  >
                    2h
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        until_tomorrow_morning: true,
                        label: "Paused internet until 7:00 AM",
                      })
                    }
                    className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
                  >
                    <Moon className="h-3 w-3" aria-hidden={true} />
                    Until 7 AM
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() =>
                      handlePauseOrBlock({
                        blocked: true,
                        duration_minutes: null,
                        label: "Blocked all internet",
                      })
                    }
                    className="ncc-btn-danger !py-1 !px-2.5 text-xs"
                  >
                    <Ban className="h-3 w-3" aria-hidden={true} />
                    Block Internet
                  </button>
                </>
              )}
            </div>
          </div>
        )}

        {/* Sub-navigation tabs */}
        <div
          className="flex shrink-0 gap-1 border-b border-hairline bg-canvas px-5 overflow-x-auto"
          role="tablist"
          aria-label="Device details sections"
        >
          {(
            [
              ["usage", "Usage Insights"],
              [
                "services",
                `App & Safety Blocks${
                  insights ? ` (${activeDeviceBlockCount})` : ""
                }`,
              ],
              [
                "websites",
                `Visited Websites${
                  insights
                    ? ` (${insights.summary.unique_websites_visited})`
                    : ""
                }`,
              ],
              ["profile", "Profile & Live DNS Log"],
            ] as Array<[InspectorTab, string]>
          ).map(([tabId, label]) => (
            <button
              key={tabId}
              type="button"
              role="tab"
              aria-selected={activeTab === tabId}
              onClick={() => setActiveTab(tabId)}
              className={`whitespace-nowrap border-b-2 px-3.5 py-2.5 text-xs font-semibold transition-colors ${
                activeTab === tabId
                  ? "border-ink-strong text-ink-primary"
                  : "border-transparent text-ink-secondary hover:text-ink-primary"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Scrollable Content Body */}
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          {loading && !insights ? (
            <p
              className="py-12 text-center text-sm text-ink-secondary"
              aria-live="polite"
            >
              Analyzing 24-hour DNS activity for this device...
            </p>
          ) : insights ? (
            <>
              {activeTab === "usage" && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-md border border-hairline bg-canvas p-3">
                      <span className="text-[11px] uppercase tracking-wider text-ink-secondary">
                        24h Lookups
                      </span>
                      <p className="mt-1 text-lg font-semibold text-ink-primary">
                        {formatNumber(insights.summary.total_queries)}
                      </p>
                      <span className="text-xs text-ink-secondary">
                        {insights.summary.active_hours_24h} active hrs
                      </span>
                    </div>
                    <div className="rounded-md border border-hairline bg-canvas p-3">
                      <span className="text-[11px] uppercase tracking-wider text-ink-secondary">
                        Websites Visited
                      </span>
                      <p className="mt-1 text-lg font-semibold text-ink-primary">
                        {formatNumber(insights.summary.unique_websites_visited)}
                      </p>
                      <span className="text-xs text-ink-secondary">
                        Unique root domains
                      </span>
                    </div>
                    <div className="rounded-md border border-hairline bg-canvas p-3">
                      <span className="text-[11px] uppercase tracking-wider text-ink-secondary">
                        Blocked Attempts
                      </span>
                      <p className="mt-1 text-lg font-semibold text-ink-primary">
                        {formatNumber(insights.summary.blocked_queries)}
                      </p>
                      <span className="text-xs text-ink-secondary">
                        {insights.summary.block_rate}% block rate
                      </span>
                    </div>
                    <div className="rounded-md border border-hairline bg-canvas p-3">
                      <span className="text-[11px] uppercase tracking-wider text-ink-secondary">
                        Late-Night (22:00–06:00)
                      </span>
                      <p className="mt-1 text-lg font-semibold text-ink-primary">
                        {formatNumber(insights.summary.late_night_queries)}
                      </p>
                      <span className="text-xs text-ink-secondary">
                        Off-hours lookups
                      </span>
                    </div>
                  </div>

                  <div>
                    <h3 className="text-sm font-semibold text-ink-primary">
                      24-Hour Hourly Activity Pattern
                    </h3>
                    <p className="text-xs text-ink-secondary">
                      Shows which hours this device actively accessed websites or apps
                    </p>
                    <div className="mt-3 flex h-36 items-end gap-1 border-b border-hairline pb-1">
                      {insights.hourly_timeline.map((h) => {
                        const allowedPct = Math.max(
                          h.allowed > 0 ? 4 : 0,
                          Math.round((h.allowed / maxHourly) * 100)
                        );
                        const blockedPct = Math.max(
                          h.blocked > 0 ? 3 : 0,
                          Math.round((h.blocked / maxHourly) * 100)
                        );
                        return (
                          <div
                            key={h.timestamp}
                            className="flex h-full flex-1 flex-col justify-end"
                            title={`${h.hour_label}: ${h.allowed} allowed, ${h.blocked} blocked`}
                          >
                            <div
                              style={{ height: `${blockedPct}%` }}
                              className="w-full rounded-t-[2px] bg-slate-300"
                            />
                            <div
                              style={{ height: `${allowedPct}%` }}
                              className="w-full bg-ink-accent"
                            />
                          </div>
                        );
                      })}
                    </div>
                    <div className="mt-1.5 flex justify-between text-[11px] font-mono text-ink-secondary">
                      <span>{insights.hourly_timeline[0]?.hour_label}</span>
                      <span>{insights.hourly_timeline[12]?.hour_label}</span>
                      <span>
                        {
                          insights.hourly_timeline[
                            insights.hourly_timeline.length - 1
                          ]?.hour_label
                        }
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary mb-3">
                        Detected Apps &amp; Services
                      </h3>
                      <div className="divide-y divide-hairline rounded-md border border-hairline">
                        {insights.services_used.slice(0, 10).map((svc) => (
                          <div
                            key={svc.service_name}
                            className="flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                          >
                            <div>
                              <span className="font-medium text-ink-primary">
                                {svc.service_name}
                              </span>
                              <span className="ml-2 text-ink-secondary">
                                {svc.category}
                              </span>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-ink-secondary">
                                {formatNumber(svc.queries)} reqs
                              </span>
                              {svc.service_id && (
                                <button
                                  type="button"
                                  disabled={Boolean(busyAction)}
                                  onClick={() =>
                                    handleToggleService(
                                      svc.service_id!,
                                      svc.service_name,
                                      !svc.is_blocked_policy
                                    )
                                  }
                                  className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                                    svc.is_blocked_policy
                                      ? "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                                      : "border-hairline bg-subtle text-ink-primary hover:bg-slate-200"
                                  }`}
                                >
                                  {svc.is_blocked_policy ? "Blocked" : "Block"}
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                        {insights.services_used.length === 0 && (
                          <p className="p-4 text-xs text-ink-secondary">
                            No categorized app signatures recorded in the last 24h.
                          </p>
                        )}
                      </div>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary mb-3">
                        Activity Breakdown by Category
                      </h3>
                      <div className="space-y-2.5">
                        {insights.categories.map((c) => (
                          <div key={c.category} className="space-y-1">
                            <div className="flex justify-between text-xs">
                              <span className="font-medium text-ink-primary">
                                {c.category}
                              </span>
                              <span className="font-mono text-ink-secondary">
                                {formatNumber(c.allowed)} allowed ·{" "}
                                {formatNumber(c.blocked)} blocked ({c.percentage}%)
                              </span>
                            </div>
                            <div className="h-2 w-full rounded-full bg-subtle overflow-hidden">
                              <div
                                className="h-full rounded-full bg-ink-accent"
                                style={{ width: `${Math.max(2, c.percentage)}%` }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === "services" && (
                <div className="space-y-5">
                  <div className="flex flex-col gap-3 rounded-md border border-hairline bg-canvas p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary">
                        Per-Device App &amp; Safety Switches
                      </h3>
                      <p className="text-xs text-ink-secondary">
                        Rules toggled here apply specifically to{" "}
                        <strong>{insights.device.display_name}</strong>.
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {deviceScopedBlockCount > 0 && (
                        <button
                          type="button"
                          disabled={Boolean(busyAction)}
                          onClick={handleClearAllDeviceServices}
                          className="ncc-btn-secondary text-xs !py-1.5"
                        >
                          <RotateCcw className="h-3.5 w-3.5" aria-hidden={true} />
                          Clear Device Blocks ({deviceScopedBlockCount})
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={Boolean(busyAction)}
                        onClick={handleApplyKidsPreset}
                        className="ncc-btn-primary text-xs !py-1.5"
                      >
                        <Sparkles className="h-3.5 w-3.5" aria-hidden={true} />
                        {busyAction === "kids-preset"
                          ? "Applying..."
                          : "Apply Kids Safety Pack"}
                      </button>
                    </div>
                  </div>

                  <div className="relative max-w-sm">
                    <label htmlFor="modal-service-search" className="sr-only">
                      Filter apps and services
                    </label>
                    <Search
                      className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-secondary"
                      aria-hidden={true}
                    />
                    <input
                      id="modal-service-search"
                      type="search"
                      value={serviceSearch}
                      onChange={(e) => setServiceSearch(e.target.value)}
                      placeholder="Filter services (e.g. YouTube, Roblox, TikTok)..."
                      className="ncc-input pl-8 !py-1.5 text-xs"
                    />
                  </div>

                  <div className="space-y-5">
                    {groupedServices.map(([catName, svcs]) => (
                      <div key={catName} className="space-y-2.5">
                        <h4 className="text-xs font-semibold uppercase tracking-wider text-ink-secondary">
                          {catName}
                        </h4>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          {svcs.map((svc) => {
                            const blockedHere = Boolean(svc.blocked_on_device);
                            const blockedGlobal = Boolean(svc.blocked_globally);
                            return (
                              <div
                                key={svc.id}
                                className={`flex items-start justify-between gap-3 rounded-md border p-3.5 ${
                                  blockedHere || blockedGlobal
                                    ? "border-slate-300 bg-subtle/60"
                                    : "border-hairline bg-surface"
                                }`}
                              >
                                <div className="min-w-0">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-sm font-semibold text-ink-primary">
                                      {svc.name}
                                    </span>
                                    {svc.recommended_for_kids && (
                                      <span className="rounded bg-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary">
                                        Kids Pack
                                      </span>
                                    )}
                                  </div>
                                  <p className="mt-1 text-xs text-ink-secondary">
                                    {svc.description}
                                  </p>
                                  {blockedGlobal && (
                                    <p className="mt-1 text-[11px] font-medium text-ink-accent">
                                      Blocked network-wide in Parental Policies
                                    </p>
                                  )}
                                </div>
                                <button
                                  type="button"
                                  role="switch"
                                  aria-checked={blockedHere || blockedGlobal}
                                  aria-label={`Block ${svc.name} on ${insights.device.display_name}`}
                                  disabled={
                                    Boolean(busyAction) || blockedGlobal
                                  }
                                  onClick={() =>
                                    handleToggleService(
                                      svc.id,
                                      svc.name,
                                      !blockedHere
                                    )
                                  }
                                  title={
                                    blockedGlobal
                                      ? "Blocked globally across all devices — toggle in Parental Policies"
                                      : undefined
                                  }
                                  className={`shrink-0 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                                    blockedGlobal
                                      ? "border-slate-300 bg-subtle text-ink-secondary cursor-not-allowed"
                                      : blockedHere
                                      ? "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                                      : "border-hairline bg-surface text-ink-primary hover:bg-subtle"
                                  }`}
                                >
                                  {blockedGlobal
                                    ? "Global Block"
                                    : blockedHere
                                    ? "Blocked"
                                    : "Allowed"}
                                </button>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {activeTab === "websites" && (
                <div className="space-y-4">
                  <div className="relative max-w-sm">
                    <label htmlFor="modal-website-search" className="sr-only">
                      Search visited or blocked websites
                    </label>
                    <Search
                      className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-secondary"
                      aria-hidden={true}
                    />
                    <input
                      id="modal-website-search"
                      type="search"
                      value={websiteSearch}
                      onChange={(e) => setWebsiteSearch(e.target.value)}
                      placeholder="Filter websites..."
                      className="ncc-input pl-8 !py-1.5 text-xs"
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary">
                        Top Visited Websites (Allowed)
                      </h3>
                      <p className="text-xs text-ink-secondary mb-3">
                        Block any website and its subdomains strictly on this device in one click.
                      </p>
                      <div className="divide-y divide-hairline rounded-md border border-hairline">
                        {filteredVisited.map((item) => (
                          <div
                            key={item.root_domain}
                            className="flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="truncate font-mono font-medium text-ink-primary">
                                {item.root_domain}
                              </p>
                              <p className="text-[11px] text-ink-secondary">
                                {item.service_name
                                  ? `${item.service_name} · `
                                  : ""}
                                {item.category} ·{" "}
                                {formatRelativeTime(item.last_seen)}
                              </p>
                            </div>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="font-mono text-ink-secondary">
                                {formatNumber(item.count)}
                              </span>
                              <button
                                type="button"
                                disabled={Boolean(busyAction)}
                                onClick={() =>
                                  handleInlineDomainRule(
                                    item.root_domain,
                                    "deny"
                                  )
                                }
                                className="ncc-btn-danger !px-2 !py-1 text-[11px]"
                              >
                                Block
                              </button>
                            </div>
                          </div>
                        ))}
                        {filteredVisited.length === 0 && (
                          <p className="p-4 text-xs text-ink-secondary">
                            No matching visited domains.
                          </p>
                        )}
                      </div>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold text-ink-primary">
                        Top Blocked Attempts
                      </h3>
                      <p className="text-xs text-ink-secondary mb-3">
                        Domains this device attempted to visit that were blocked. Click Allow to whitelist for this device.
                      </p>
                      <div className="divide-y divide-hairline rounded-md border border-hairline">
                        {filteredBlocked.map((item) => (
                          <div
                            key={item.root_domain}
                            className="flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="truncate font-mono font-medium text-ink-primary">
                                {item.root_domain}
                              </p>
                              <p className="text-[11px] text-ink-secondary">
                                {item.service_name
                                  ? `${item.service_name} · `
                                  : ""}
                                {item.category} ·{" "}
                                {formatRelativeTime(item.last_seen)}
                              </p>
                            </div>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="font-mono text-ink-secondary">
                                {formatNumber(item.count)}
                              </span>
                              <button
                                type="button"
                                disabled={Boolean(busyAction)}
                                onClick={() =>
                                  handleInlineDomainRule(
                                    item.root_domain,
                                    "allow"
                                  )
                                }
                                className="ncc-btn-secondary !px-2 !py-1 text-[11px]"
                              >
                                <Check
                                  className="h-3 w-3"
                                  aria-hidden={true}
                                />
                                Allow
                              </button>
                            </div>
                          </div>
                        ))}
                        {filteredBlocked.length === 0 && (
                          <p className="p-4 text-xs text-ink-secondary">
                            No matching blocked attempts.
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === "profile" && (
                <div className="space-y-6">
                  <form
                    onSubmit={handleSaveProfile}
                    className="rounded-md border border-hairline bg-canvas p-4 space-y-4"
                  >
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink-primary">
                      <Shield className="h-4 w-4" aria-hidden={true} />
                      Device Identity &amp; Parental Profile
                    </h3>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label
                          htmlFor="dev-display-name"
                          className="block text-xs font-medium text-ink-primary mb-1"
                        >
                          Friendly Name
                        </label>
                        <input
                          id="dev-display-name"
                          type="text"
                          value={displayName}
                          onChange={(e) => setDisplayName(e.target.value)}
                          className="ncc-input"
                          placeholder="e.g. Kids Tablet"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="dev-profile-tag"
                          className="block text-xs font-medium text-ink-primary mb-1"
                        >
                          Household Profile Group
                        </label>
                        <select
                          id="dev-profile-tag"
                          value={profileTag}
                          onChange={(e) => setProfileTag(e.target.value)}
                          className="ncc-input"
                        >
                          {PROFILE_TAGS.map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor="dev-type"
                          className="block text-xs font-medium text-ink-primary mb-1"
                        >
                          Device Form Factor
                        </label>
                        <select
                          id="dev-type"
                          value={deviceType}
                          onChange={(e) => setDeviceType(e.target.value)}
                          className="ncc-input"
                        >
                          {DEVICE_TYPES.map((dt) => (
                            <option key={dt} value={dt}>
                              {dt.toUpperCase()}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="dev-owner"
                          className="block text-xs font-medium text-ink-primary mb-1"
                        >
                          Assigned Person / Room
                        </label>
                        <input
                          id="dev-owner"
                          type="text"
                          value={ownerName}
                          onChange={(e) => setOwnerName(e.target.value)}
                          className="ncc-input"
                          placeholder="Optional owner or room"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="dev-notes"
                          className="block text-xs font-medium text-ink-primary mb-1"
                        >
                          Admin Notes
                        </label>
                        <input
                          id="dev-notes"
                          type="text"
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                          className="ncc-input"
                          placeholder="Bedtime rules, school device, etc."
                        />
                      </div>
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={busyAction === "save-profile"}
                        className="ncc-btn-primary text-xs"
                      >
                        {busyAction === "save-profile"
                          ? "Saving..."
                          : "Save Device Profile"}
                      </button>
                    </div>
                  </form>

                  <div>
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between mb-2.5">
                      <h3 className="text-sm font-semibold text-ink-primary">
                        Recent DNS Lookups from {insights.device.display_name}
                      </h3>
                      <div className="w-full sm:w-64">
                        <label
                          htmlFor="inspector-query-filter"
                          className="sr-only"
                        >
                          Filter device DNS log
                        </label>
                        <input
                          id="inspector-query-filter"
                          type="search"
                          value={querySearch}
                          onChange={(e) => setQuerySearch(e.target.value)}
                          placeholder="Filter domain or app..."
                          className="ncc-input !py-1.5 text-xs"
                        />
                      </div>
                    </div>
                    <div className="overflow-x-auto rounded-md border border-hairline">
                      <table className="min-w-full divide-y divide-hairline text-xs">
                        <thead className="bg-canvas text-ink-secondary">
                          <tr>
                            <th
                              scope="col"
                              className="px-3 py-2 text-left font-medium"
                            >
                              Time
                            </th>
                            <th
                              scope="col"
                              className="px-3 py-2 text-left font-medium"
                            >
                              Domain
                            </th>
                            <th
                              scope="col"
                              className="px-3 py-2 text-left font-medium"
                            >
                              App / Category
                            </th>
                            <th
                              scope="col"
                              className="px-3 py-2 text-left font-medium"
                            >
                              Status
                            </th>
                            <th
                              scope="col"
                              className="px-3 py-2 text-right font-medium"
                            >
                              Action
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-hairline bg-surface">
                          {filteredQueries.slice(0, 60).map((q, idx) => (
                            <tr key={`${q.id ?? idx}-${q.timestamp}`}>
                              <td className="whitespace-nowrap px-3 py-2 font-mono text-ink-secondary">
                                {formatClockTime(q.timestamp)}
                              </td>
                              <td className="max-w-xs truncate px-3 py-2 font-mono text-ink-primary">
                                {q.domain}
                              </td>
                              <td className="whitespace-nowrap px-3 py-2 text-ink-secondary">
                                {q.service_name
                                  ? `${q.service_name} (${q.category})`
                                  : q.category}
                              </td>
                              <td className="whitespace-nowrap px-3 py-2">
                                <span
                                  className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${
                                    q.is_blocked
                                      ? "bg-red-50 text-red-800 border border-red-200"
                                      : "bg-subtle text-ink-primary"
                                  }`}
                                >
                                  {q.is_blocked ? "Blocked" : "Allowed"}
                                </span>
                              </td>
                              <td className="whitespace-nowrap px-3 py-2 text-right">
                                <button
                                  type="button"
                                  disabled={Boolean(busyAction)}
                                  onClick={() =>
                                    handleInlineDomainRule(
                                      q.root_domain,
                                      q.is_blocked ? "allow" : "deny"
                                    )
                                  }
                                  className="underline font-medium text-ink-accent hover:text-ink-primary"
                                >
                                  {q.is_blocked ? "Allow" : "Block"}
                                </button>
                              </td>
                            </tr>
                          ))}
                          {filteredQueries.length === 0 && (
                            <tr>
                              <td
                                colSpan={5}
                                className="px-3 py-6 text-center text-ink-secondary"
                              >
                                No matching DNS lookups found.
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
};
