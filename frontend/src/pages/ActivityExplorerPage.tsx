import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { NetworkDevice, QueryRecord } from "../types/api";
import { formatClockTime, formatNumber } from "../utils/format";

interface ActivityExplorerPageProps {
  devices: NetworkDevice[];
  onInspectDevice: (deviceKey: string) => void;
  onNotify: (type: "success" | "error" | "info", message: string) => void;
}

const CATEGORIES = [
  "",
  "Social Media",
  "Video & Streaming",
  "Gaming",
  "Messaging & Chat",
  "Safety & Security",
  "Ads & Trackers",
  "Search & Productivity",
  "Shopping & Cloud",
  "Education",
  "System & Cloud",
  "General Web",
];

export const ActivityExplorerPage: React.FC<ActivityExplorerPageProps> = ({
  devices,
  onInspectDevice,
  onNotify,
}) => {
  const [selectedDeviceKey, setSelectedDeviceKey] = useState("");
  const [domainFilter, setDomainFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<
    "all" | "allowed" | "blocked"
  >("all");
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [queries, setQueries] = useState<QueryRecord[]>([]);
  const [stats, setStats] = useState<{
    allowed: number;
    blocked: number;
    unique_domains: number;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const fetchQueries = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.exploreQueries({
        device_key: selectedDeviceKey || undefined,
        domain: domainFilter || undefined,
        category: categoryFilter || undefined,
        status_filter: statusFilter,
        limit: 250,
      });
      setQueries(res.queries);
      setStats(res.stats || null);
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed loading DNS activity stream."
      );
    } finally {
      setLoading(false);
    }
  }, [
    selectedDeviceKey,
    domainFilter,
    categoryFilter,
    statusFilter,
    onNotify,
  ]);

  useEffect(() => {
    void fetchQueries();
  }, [fetchQueries]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => {
      void fetchQueries();
    }, 10000);
    return () => window.clearInterval(id);
  }, [autoRefresh, fetchQueries]);

  const handleQuickRule = async (
    row: QueryRecord,
    action: "deny" | "allow",
    scope: "device" | "global"
  ) => {
    const key = `${row.id}:${action}:${scope}`;
    setBusyKey(key);
    try {
      await api.addCustomDomain({
        domain: row.root_domain,
        action,
        include_subdomains: true,
        scope,
        device_keys:
          scope === "device" && row.device_key ? [row.device_key] : [],
        comment: "Added from Live DNS Activity Explorer",
      });
      onNotify(
        "success",
        `${action === "deny" ? "Blocked" : "Whitelisted"} *.${
          row.root_domain
        } (${
          scope === "global"
            ? "Entire Network"
            : row.device_name || row.client_ip
        }).`
      );
      void fetchQueries();
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError ? err.message : "Rule update failed."
      );
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
            Live DNS Activity Explorer
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Filterable log of every domain visited across your network, with 1-click blocking per device or household-wide.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs font-medium text-ink-primary cursor-pointer">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="h-4 w-4 rounded border-hairline text-ink-accent"
            />
            <span>Auto-refresh (10s)</span>
          </label>
          <button
            type="button"
            onClick={() => void fetchQueries()}
            disabled={loading}
            className="ncc-btn-secondary !py-1.5 !px-3 text-xs"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              aria-hidden={true}
            />
            Reload
          </button>
        </div>
      </div>

      <section className="ncc-card p-4 space-y-3" aria-label="DNS activity log filters">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label
              htmlFor="explorer-device-filter"
              className="block text-xs font-medium text-ink-secondary mb-1"
            >
              Device
            </label>
            <select
              id="explorer-device-filter"
              value={selectedDeviceKey}
              onChange={(e) => setSelectedDeviceKey(e.target.value)}
              className="ncc-input text-xs"
            >
              <option value="">All Network Devices</option>
              {devices.map((d) => (
                <option key={d.device_key} value={d.device_key}>
                  {d.display_name} ({d.primary_ip || d.device_key})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="explorer-category-filter"
              className="block text-xs font-medium text-ink-secondary mb-1"
            >
              Service Category
            </label>
            <select
              id="explorer-category-filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="ncc-input text-xs"
            >
              <option value="">All Categories</option>
              {CATEGORIES.filter(Boolean).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="explorer-status-filter"
              className="block text-xs font-medium text-ink-secondary mb-1"
            >
              Resolution Status
            </label>
            <select
              id="explorer-status-filter"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as "all" | "allowed" | "blocked")
              }
              className="ncc-input text-xs"
            >
              <option value="all">All Lookups</option>
              <option value="allowed">Allowed Only</option>
              <option value="blocked">Blocked Only</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="explorer-domain-input"
              className="block text-xs font-medium text-ink-secondary mb-1"
            >
              Domain Contains
            </label>
            <input
              id="explorer-domain-input"
              type="search"
              value={domainFilter}
              onChange={(e) => setDomainFilter(e.target.value)}
              placeholder="e.g. youtube, roblox, tiktok..."
              className="ncc-input text-xs font-mono"
            />
          </div>
        </div>

        {stats && (
          <div className="flex flex-wrap items-center gap-4 border-t border-hairline pt-2.5 text-xs text-ink-secondary">
            <span>
              Showing <strong className="text-ink-primary">{formatNumber(queries.length)}</strong> lookups
            </span>
            <span>
              Allowed: <strong className="text-ink-primary">{formatNumber(stats.allowed)}</strong>
            </span>
            <span>
              Blocked: <strong className="text-ink-primary">{formatNumber(stats.blocked)}</strong>
            </span>
            <span>
              Unique websites: <strong className="text-ink-primary">{formatNumber(stats.unique_domains)}</strong>
            </span>
          </div>
        )}
      </section>

      <section
        className="ncc-card overflow-hidden"
        aria-label="DNS query results"
      >
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-hairline text-xs">
            <thead className="bg-canvas text-ink-secondary">
              <tr>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Time
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Device
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Queried Domain
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  App / Category
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Status
                </th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">
                  Quick Control
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline bg-surface">
              {queries.map((row, idx) => (
                <tr
                  key={`${row.id ?? idx}-${row.timestamp}`}
                  className="hover:bg-canvas/60"
                >
                  <td className="whitespace-nowrap px-4 py-2.5 font-mono text-ink-secondary">
                    {formatClockTime(row.timestamp)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5">
                    {row.device_key ? (
                      <button
                        type="button"
                        onClick={() => onInspectDevice(row.device_key!)}
                        className="font-medium text-ink-primary hover:underline text-left"
                      >
                        {row.device_name || row.client_ip}
                      </button>
                    ) : (
                      <span className="font-mono text-ink-primary">
                        {row.client_ip}
                      </span>
                    )}
                    {row.profile_tag && row.profile_tag !== "Unassigned" && (
                      <span className="ml-1.5 rounded bg-subtle px-1.5 py-0.5 text-[10px] text-ink-secondary">
                        {row.profile_tag}
                      </span>
                    )}
                  </td>
                  <td
                    className="max-w-xs truncate px-4 py-2.5 font-mono text-ink-primary"
                    title={row.domain}
                  >
                    {row.domain}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-ink-secondary">
                    {row.service_name ? (
                      <span>
                        <strong className="font-medium text-ink-primary">
                          {row.service_name}
                        </strong>{" "}
                        · {row.category}
                      </span>
                    ) : (
                      row.category
                    )}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5">
                    <span
                      className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${
                        row.is_blocked
                          ? "border border-red-200 bg-red-50 text-red-800"
                          : "bg-subtle text-ink-primary"
                      }`}
                    >
                      {row.is_blocked ? `Blocked (${row.status})` : row.status}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-right space-x-2">
                    {row.is_blocked ? (
                      <button
                        type="button"
                        disabled={Boolean(busyKey)}
                        onClick={() => handleQuickRule(row, "allow", "device")}
                        className="font-medium text-ink-accent underline hover:text-ink-primary"
                      >
                        Allow on Device
                      </button>
                    ) : (
                      <>
                        <button
                          type="button"
                          disabled={Boolean(busyKey)}
                          onClick={() => handleQuickRule(row, "deny", "device")}
                          className="font-medium text-red-800 underline hover:text-red-950"
                        >
                          Block Device
                        </button>
                        <button
                          type="button"
                          disabled={Boolean(busyKey)}
                          onClick={() => handleQuickRule(row, "deny", "global")}
                          className="font-medium text-ink-secondary underline hover:text-ink-primary"
                        >
                          Block All
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {!loading && queries.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-10 text-center text-ink-secondary"
                  >
                    No DNS queries match the current filter selection.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
