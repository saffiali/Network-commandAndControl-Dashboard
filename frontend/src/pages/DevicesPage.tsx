import React, { useEffect, useMemo, useState } from "react";
import {
  Ban,
  Check,
  Clock,
  Laptop,
  Monitor,
  Moon,
  Pencil,
  Play,
  Router,
  Search,
  Smartphone,
  Tablet,
  Tv,
  WifiOff,
  X,
} from "lucide-react";
import type { NetworkDevice } from "../types/api";
import {
  formatNumber,
  formatPauseCountdown,
  formatRelativeTime,
} from "../utils/format";

interface DevicesPageProps {
  devices: NetworkDevice[];
  loading: boolean;
  onInspectDevice: (deviceKey: string) => void;
  onPauseOrBlock: (
    device: NetworkDevice,
    durationMinutes?: number | null,
    untilTomorrow?: boolean
  ) => void;
  onResumeDevice: (device: NetworkDevice) => void;
  onQuickSaveProfile: (
    device: NetworkDevice,
    newName: string,
    newProfileTag: string
  ) => Promise<void>;
  onBulkPauseProfile: (
    profileTag: string,
    durationMinutes: number | null,
    untilTomorrow: boolean
  ) => void;
  onResumeAllPaused: () => void;
}

const PROFILE_OPTIONS = [
  "Unassigned",
  "Kids",
  "Teen",
  "Adult",
  "Guest",
  "IoT",
];

const FILTER_TABS = [
  "All",
  "Kids",
  "Teen",
  "Adult",
  "Guest",
  "IoT",
  "Paused / Restricted",
];

type SortMode = "activity" | "paused" | "recent" | "name";

function DeviceIcon({ type }: { type: string }) {
  switch (type) {
    case "phone":
      return <Smartphone className="h-4 w-4" aria-hidden={true} />;
    case "tablet":
      return <Tablet className="h-4 w-4" aria-hidden={true} />;
    case "tv":
    case "console":
      return <Tv className="h-4 w-4" aria-hidden={true} />;
    case "desktop":
      return <Monitor className="h-4 w-4" aria-hidden={true} />;
    case "iot":
      return <Router className="h-4 w-4" aria-hidden={true} />;
    default:
      return <Laptop className="h-4 w-4" aria-hidden={true} />;
  }
}

export const DevicesPage: React.FC<DevicesPageProps> = ({
  devices,
  loading,
  onInspectDevice,
  onPauseOrBlock,
  onResumeDevice,
  onQuickSaveProfile,
  onBulkPauseProfile,
  onResumeAllPaused,
}) => {
  const [selectedFilter, setSelectedFilter] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortMode, setSortMode] = useState<SortMode>("activity");
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");

  // Live ticker for active pause countdowns
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 15000);
    return () => window.clearInterval(id);
  }, []);

  const tabCounts = useMemo(() => {
    const counts: Record<string, number> = { All: devices.length };
    for (const tab of PROFILE_OPTIONS) counts[tab] = 0;
    counts["Paused / Restricted"] = 0;
    for (const dev of devices) {
      counts[dev.profile_tag] = (counts[dev.profile_tag] || 0) + 1;
      const eff = dev.effective_blocked_services || dev.blocked_services;
      if (dev.internet_blocked || eff.length > 0) {
        counts["Paused / Restricted"] += 1;
      }
    }
    return counts;
  }, [devices]);

  const filteredDevices = useMemo(() => {
    const list = devices.filter((dev) => {
      const eff = dev.effective_blocked_services || dev.blocked_services;
      if (selectedFilter === "Paused / Restricted") {
        if (!dev.internet_blocked && eff.length === 0) {
          return false;
        }
      } else if (selectedFilter !== "All") {
        if (dev.profile_tag.toLowerCase() !== selectedFilter.toLowerCase()) {
          return false;
        }
      }

      if (!searchQuery.trim()) return true;
      const q = searchQuery.trim().toLowerCase();
      return (
        dev.display_name.toLowerCase().includes(q) ||
        (dev.primary_ip || "").toLowerCase().includes(q) ||
        (dev.mac_address || "").toLowerCase().includes(q) ||
        (dev.vendor || "").toLowerCase().includes(q) ||
        (dev.hostname || "").toLowerCase().includes(q) ||
        dev.profile_tag.toLowerCase().includes(q) ||
        dev.top_services.some((s) => s.toLowerCase().includes(q))
      );
    });

    list.sort((a, b) => {
      if (sortMode === "paused") {
        if (a.internet_blocked !== b.internet_blocked) {
          return a.internet_blocked ? -1 : 1;
        }
        return b.queries_24h - a.queries_24h;
      }
      if (sortMode === "recent") {
        return (b.last_query || 0) - (a.last_query || 0);
      }
      if (sortMode === "name") {
        return a.display_name.localeCompare(b.display_name);
      }
      return b.queries_24h - a.queries_24h;
    });
    return list;
  }, [devices, selectedFilter, searchQuery, sortMode]);

  const pausedTotal = devices.filter((d) => d.internet_blocked).length;
  const isProfileTabSelected =
    selectedFilter !== "All" &&
    selectedFilter !== "Paused / Restricted" &&
    (tabCounts[selectedFilter] || 0) > 0;

  const startRename = (dev: NetworkDevice) => {
    setEditingKey(dev.device_key);
    setEditingName(dev.display_name);
  };

  const commitRename = async (dev: NetworkDevice) => {
    const trimmed = editingName.trim();
    setEditingKey(null);
    if (!trimmed || trimmed === dev.display_name) return;
    await onQuickSaveProfile(dev, trimmed, dev.profile_tag);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
            Network Devices &amp; Internet Usage
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Assign devices to household profiles directly on each card, pause internet on a timer, or open Usage &amp; Controls for full domain insights.
          </p>
        </div>
        {pausedTotal > 0 && (
          <button
            type="button"
            onClick={onResumeAllPaused}
            className="ncc-btn-primary text-xs self-start sm:self-auto"
          >
            <Play className="h-3.5 w-3.5" aria-hidden={true} />
            Resume All Paused ({pausedTotal})
          </button>
        )}
      </div>

      <section
        className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between"
        aria-label="Device filters and sorting"
      >
        <div
          className="flex flex-wrap gap-1.5"
          role="group"
          aria-label="Filter devices by household profile"
        >
          {FILTER_TABS.map((tab) => {
            const active = selectedFilter === tab;
            const count = tabCounts[tab] ?? 0;
            return (
              <button
                key={tab}
                type="button"
                aria-pressed={active}
                onClick={() => setSelectedFilter(tab)}
                className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "border-ink-strong bg-ink-accent text-white"
                    : "border-hairline bg-surface text-ink-secondary hover:bg-subtle hover:text-ink-primary"
                }`}
              >
                <span>{tab}</span>
                <span
                  className={`rounded-full px-1.5 py-0.2 text-[10px] font-mono ${
                    active ? "bg-white/20 text-white" : "bg-subtle text-ink-secondary"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div>
            <label htmlFor="devices-sort-select" className="sr-only">
              Sort devices
            </label>
            <select
              id="devices-sort-select"
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value as SortMode)}
              className="ncc-input !py-2 text-xs sm:w-44"
            >
              <option value="activity">Sort: Most Active (24h)</option>
              <option value="paused">Sort: Paused First</option>
              <option value="recent">Sort: Recently Seen</option>
              <option value="name">Sort: Name (A–Z)</option>
            </select>
          </div>

          <div className="relative w-full sm:w-64">
            <label htmlFor="devices-search-input" className="sr-only">
              Search network devices
            </label>
            <Search
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-secondary"
              aria-hidden={true}
            />
            <input
              id="devices-search-input"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, IP, vendor, app..."
              className="ncc-input pl-9 text-xs !py-2"
            />
          </div>
        </div>
      </section>

      {/* Contextual Group Action Strip when a Profile Tab (e.g. Kids) is active */}
      {isProfileTabSelected && (
        <section
          aria-label={`Bulk actions for ${selectedFilter} profile`}
          className="ncc-card bg-surface px-4 py-3 flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between"
        >
          <span className="text-xs text-ink-secondary">
            Bulk internet control for all{" "}
            <strong className="font-semibold text-ink-primary">
              {tabCounts[selectedFilter]} {selectedFilter}
            </strong>{" "}
            device{tabCounts[selectedFilter] === 1 ? "" : "s"}:
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onBulkPauseProfile(selectedFilter, 30, false)}
              className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
            >
              <Clock className="h-3.5 w-3.5" aria-hidden={true} />
              Pause All 30m
            </button>
            <button
              type="button"
              onClick={() => onBulkPauseProfile(selectedFilter, 60, false)}
              className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
            >
              Pause All 1h
            </button>
            <button
              type="button"
              onClick={() => onBulkPauseProfile(selectedFilter, null, true)}
              className="ncc-btn-secondary !py-1 !px-2.5 text-xs"
            >
              <Moon className="h-3.5 w-3.5" aria-hidden={true} />
              Until 7 AM
            </button>
          </div>
        </section>
      )}

      {loading && devices.length === 0 ? (
        <div className="ncc-card p-8 text-center text-sm text-ink-secondary">
          Discovering network devices...
        </div>
      ) : (
        <section
          aria-label="Discovered devices list"
          className="grid grid-cols-1 gap-4 md:grid-cols-2"
        >
          {filteredDevices.map((dev) => {
            const devBlocks = dev.blocked_services.length;
            const totalEff = (
              dev.effective_blocked_services || dev.blocked_services
            ).length;
            const globalOnlyBlocks = Math.max(0, totalEff - devBlocks);
            const isRenaming = editingKey === dev.device_key;

            return (
              <article
                key={dev.device_key}
                className={`ncc-card flex flex-col justify-between p-5 transition-colors ${
                  dev.internet_blocked ? "border-red-200 bg-red-50/20" : ""
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0 flex-1">
                      <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-hairline bg-subtle text-ink-accent">
                        <DeviceIcon type={dev.device_type} />
                      </div>
                      <div className="min-w-0 flex-1">
                        {isRenaming ? (
                          <div className="flex items-center gap-1.5">
                            <label
                              htmlFor={`rename-${dev.device_key}`}
                              className="sr-only"
                            >
                              Device friendly name
                            </label>
                            <input
                              id={`rename-${dev.device_key}`}
                              type="text"
                              autoFocus
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") void commitRename(dev);
                                if (e.key === "Escape") setEditingKey(null);
                              }}
                              className="ncc-input !py-1 !px-2 text-sm font-semibold"
                            />
                            <button
                              type="button"
                              onClick={() => void commitRename(dev)}
                              aria-label="Save device name"
                              className="rounded border border-hairline bg-surface p-1.5 text-emerald-700 hover:bg-emerald-50"
                            >
                              <Check className="h-3.5 w-3.5" aria-hidden={true} />
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingKey(null)}
                              aria-label="Cancel rename"
                              className="rounded border border-hairline bg-surface p-1.5 text-ink-secondary hover:bg-subtle"
                            >
                              <X className="h-3.5 w-3.5" aria-hidden={true} />
                            </button>
                          </div>
                        ) : (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => onInspectDevice(dev.device_key)}
                              className="truncate text-base font-semibold text-ink-primary hover:underline text-left"
                            >
                              {dev.display_name}
                            </button>
                            <button
                              type="button"
                              onClick={() => startRename(dev)}
                              aria-label={`Rename ${dev.display_name}`}
                              title="Quick rename"
                              className="rounded p-1 text-ink-secondary hover:bg-subtle hover:text-ink-primary"
                            >
                              <Pencil className="h-3 w-3" aria-hidden={true} />
                            </button>
                            <span
                              className={`inline-block h-2 w-2 rounded-full ${
                                dev.online_status === "active"
                                  ? "bg-emerald-600"
                                  : dev.online_status === "idle"
                                  ? "bg-slate-400"
                                  : "bg-slate-300"
                              }`}
                              title={`Status: ${dev.online_status}`}
                              aria-hidden={true}
                            />
                          </div>
                        )}
                        <p className="mt-0.5 text-xs font-mono text-ink-secondary truncate">
                          {dev.primary_ip || "No IPv4"}
                          {dev.mac_address ? ` · ${dev.mac_address}` : ""}
                        </p>
                        {dev.vendor && (
                          <p className="text-xs text-ink-secondary truncate">
                            {dev.vendor}
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Inline 1-Click Profile Selector + Block Status */}
                    <div className="flex flex-col items-end gap-1.5 shrink-0">
                      <div>
                        <label
                          htmlFor={`profile-select-${dev.device_key}`}
                          className="sr-only"
                        >
                          Assign household profile for {dev.display_name}
                        </label>
                        <select
                          id={`profile-select-${dev.device_key}`}
                          value={dev.profile_tag}
                          onChange={(e) =>
                            void onQuickSaveProfile(
                              dev,
                              dev.display_name,
                              e.target.value
                            )
                          }
                          className="rounded border border-hairline bg-subtle px-2 py-1 text-[11px] font-medium text-ink-primary focus:border-ink-accent focus:outline-none"
                          title="Assign household profile"
                        >
                          {PROFILE_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt === "Unassigned" ? "Profile: None" : opt}
                            </option>
                          ))}
                        </select>
                      </div>

                      {dev.internet_blocked ? (
                        <span className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-800">
                          <WifiOff className="h-3 w-3" aria-hidden={true} />
                          {dev.paused_until
                            ? formatPauseCountdown(dev.paused_until)
                            : "Blocked"}
                        </span>
                      ) : totalEff > 0 ? (
                        <span className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                          {devBlocks > 0
                            ? `${devBlocks} device${
                                globalOnlyBlocks > 0
                                  ? ` + ${globalOnlyBlocks} global`
                                  : ""
                              } rules`
                            : `${globalOnlyBlocks} global rule${
                                globalOnlyBlocks === 1 ? "" : "s"
                              }`}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="mt-4 grid grid-cols-3 gap-2 rounded-md border border-hairline bg-canvas px-3 py-2 text-xs">
                    <div>
                      <span className="block text-[11px] text-ink-secondary">
                        24h Activity
                      </span>
                      <span className="font-semibold text-ink-primary">
                        {formatNumber(dev.queries_24h)} reqs
                      </span>
                    </div>
                    <div>
                      <span className="block text-[11px] text-ink-secondary">
                        Blocked Ratio
                      </span>
                      <span className="font-semibold text-ink-primary">
                        {dev.block_rate_24h}%
                      </span>
                    </div>
                    <div>
                      <span className="block text-[11px] text-ink-secondary">
                        Last Active
                      </span>
                      <span className="font-semibold text-ink-primary">
                        {formatRelativeTime(dev.last_query)}
                      </span>
                    </div>
                  </div>

                  <div className="mt-3 min-h-[1.75rem] space-y-1.5">
                    {dev.dns_bypass_suspected && (
                      <p className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] text-amber-900">
                        <strong>Private DNS active on device:</strong> Turn off &ldquo;Private DNS&rdquo; in this device&apos;s Wi-Fi settings so Pi-hole blocks apply.
                      </p>
                    )}
                    {dev.top_services.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] text-ink-secondary">
                          Visited apps:
                        </span>
                        {dev.top_services.map((svc) => (
                          <span
                            key={svc}
                            className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] font-medium text-ink-primary"
                          >
                            {svc}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="text-xs text-ink-secondary">
                        Open Usage &amp; Controls to view domain history and toggle apps.
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-3.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {dev.internet_blocked ? (
                      <button
                        type="button"
                        onClick={() => onResumeDevice(dev)}
                        className="ncc-btn-primary !py-1.5 !px-3 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" aria-hidden={true} />
                        Resume Internet
                      </button>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => onPauseOrBlock(dev, 30, false)}
                          className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                          title="Pause internet for 30 minutes"
                        >
                          <Clock className="h-3.5 w-3.5" aria-hidden={true} />
                          30m
                        </button>
                        <button
                          type="button"
                          onClick={() => onPauseOrBlock(dev, 60, false)}
                          className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                          title="Pause internet for 1 hour"
                        >
                          1h
                        </button>
                        <button
                          type="button"
                          onClick={() => onPauseOrBlock(dev, null, true)}
                          className="ncc-btn-secondary !py-1.5 !px-2.5 text-xs"
                          title="Pause internet until 7:00 AM tomorrow"
                        >
                          <Moon className="h-3.5 w-3.5" aria-hidden={true} />
                          7 AM
                        </button>
                        <button
                          type="button"
                          onClick={() => onPauseOrBlock(dev, null, false)}
                          className="ncc-btn-danger !py-1.5 !px-2.5 text-xs"
                          title="Block all internet until manually resumed"
                        >
                          <Ban className="h-3.5 w-3.5" aria-hidden={true} />
                          Block
                        </button>
                      </>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => onInspectDevice(dev.device_key)}
                    className="ncc-btn-primary !py-1.5 !px-3 text-xs"
                  >
                    Usage &amp; Controls
                  </button>
                </div>
              </article>
            );
          })}

          {filteredDevices.length === 0 && (
            <div className="ncc-card col-span-full p-8 text-center text-sm text-ink-secondary">
              No devices match the current filter or search query.
            </div>
          )}
        </section>
      )}
    </div>
  );
};
