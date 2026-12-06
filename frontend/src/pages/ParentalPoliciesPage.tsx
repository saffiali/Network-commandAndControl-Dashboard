import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  Globe,
  Grid,
  LayoutGrid,
  Plus,
  Search,
  Shield,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { PolicyMatrixResponse } from "../types/api";

interface ParentalPoliciesPageProps {
  matrix: PolicyMatrixResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onNotify: (type: "success" | "error" | "info", message: string) => void;
}

function previewNormalizedDomain(raw: string, includeSubdomains: boolean): string {
  let cleaned = raw.trim().toLowerCase();
  cleaned = cleaned.replace(/^[a-z][a-z0-9+.-]*:\/\//, "");
  if (cleaned.includes("@")) cleaned = cleaned.split("@").pop() || "";
  cleaned = cleaned.split(/[/?#:]/)[0].replace(/\.+$/, "");
  cleaned = cleaned.replace(/^(\*\.|\*|\.)+/, "");
  if (includeSubdomains && cleaned.startsWith("www.")) {
    cleaned = cleaned.slice(4);
  }
  if (!cleaned || !cleaned.includes(".")) return "";
  return includeSubdomains ? `*.${cleaned} (and ${cleaned})` : cleaned;
}

export const ParentalPoliciesPage: React.FC<ParentalPoliciesPageProps> = ({
  matrix,
  loading,
  onRefresh,
  onNotify,
}) => {
  const [viewMode, setViewMode] = useState<"cards" | "grid">("cards");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [busyId, setBusyId] = useState<string | null>(null);

  // Custom website form state
  const [domainInput, setDomainInput] = useState("");
  const [ruleAction, setRuleAction] = useState<"deny" | "allow">("deny");
  const [includeSubdomains, setIncludeSubdomains] = useState(true);
  const [domainScope, setDomainScope] = useState<
    "global" | "profile" | "device"
  >("global");
  const [domainProfileTag, setDomainProfileTag] = useState("Kids");
  const [domainDeviceKeys, setDomainDeviceKeys] = useState<string[]>([]);
  const [ruleComment, setRuleComment] = useState("");
  const [ruleSearch, setRuleSearch] = useState("");
  const [addingDomain, setAddingDomain] = useState(false);

  const devices = matrix?.devices || [];
  const kidsDevices = devices.filter(
    (d) => d.profile_tag.toLowerCase() === "kids"
  );

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const s of matrix?.services || []) set.add(s.category);
    return ["All", ...Array.from(set)];
  }, [matrix?.services]);

  const visibleServices = useMemo(() => {
    return (matrix?.services || []).filter(
      (s) => categoryFilter === "All" || s.category === categoryFilter
    );
  }, [matrix?.services, categoryFilter]);

  const activeBlockedServiceIds = useMemo(() => {
    const active = new Set<string>(matrix?.global_blocked_services || []);
    for (const dev of devices) {
      for (const sid of dev.blocked_services) active.add(sid);
    }
    return active;
  }, [matrix?.global_blocked_services, devices]);

  const activeConflicts = useMemo(() => {
    return (matrix?.whitelist_conflicts || []).filter((c) =>
      activeBlockedServiceIds.has(c.service_id)
    );
  }, [matrix?.whitelist_conflicts, activeBlockedServiceIds]);

  const handleToggleGlobalService = async (
    serviceId: string,
    serviceName: string,
    currentlyGlobal: boolean
  ) => {
    setBusyId(`global:${serviceId}`);
    try {
      await api.setServicePolicy({
        service_id: serviceId,
        blocked: !currentlyGlobal,
        scope: "global",
      });
      onRefresh();
      onNotify(
        "success",
        `${!currentlyGlobal ? "Blocked" : "Unblocked"} ${serviceName} across the entire network.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : `Failed updating ${serviceName}.`
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleDeviceService = async (
    serviceId: string,
    serviceName: string,
    deviceKey: string,
    deviceName: string,
    currentlyBlocked: boolean
  ) => {
    setBusyId(`dev:${serviceId}:${deviceKey}`);
    try {
      await api.setServicePolicy({
        service_id: serviceId,
        blocked: !currentlyBlocked,
        scope: "device",
        device_keys: [deviceKey],
      });
      onRefresh();
      onNotify(
        "success",
        `${!currentlyBlocked ? "Blocked" : "Allowed"} ${serviceName} on ${deviceName}.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : `Failed updating ${serviceName} on ${deviceName}.`
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleApplyKidsPackAll = async () => {
    if (!matrix) return;
    if (kidsDevices.length === 0) {
      onNotify(
        "info",
        'Assign at least one device to the "Kids" profile on the Devices tab first.'
      );
      return;
    }
    const recommendedIds = matrix.services
      .filter((s) => s.recommended_for_kids)
      .map((s) => s.id);

    setBusyId("kids-pack-all");
    try {
      await api.setServicePolicyBatch({
        service_ids: recommendedIds,
        blocked: true,
        scope: "profile",
        profile_tag: "Kids",
      });
      onRefresh();
      onNotify(
        "success",
        `Applied Kids Safety Pack (${recommendedIds.length} services) across ${kidsDevices.length} Kids device(s).`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed applying Kids Safety Pack."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleResolveWhitelistConflict = async (
    kind: "exact" | "regex",
    domain: string
  ) => {
    setBusyId(`conflict:${domain}`);
    try {
      await api.deleteCustomDomain({ action: "allow", kind, domain });
      onRefresh();
      onNotify(
        "success",
        `Removed global whitelist override for ${domain} so per-device blocks take effect.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed removing whitelist conflict."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleAddCustomDomain = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!domainInput.trim()) return;
    if (domainScope === "device" && domainDeviceKeys.length === 0) {
      onNotify(
        "error",
        "Select at least one target device for a device-scoped rule."
      );
      return;
    }
    setAddingDomain(true);
    try {
      const created = await api.addCustomDomain({
        domain: domainInput.trim(),
        action: ruleAction,
        include_subdomains: includeSubdomains,
        scope: domainScope,
        device_keys: domainScope === "device" ? domainDeviceKeys : [],
        profile_tag: domainScope === "profile" ? domainProfileTag : undefined,
        comment: ruleComment.trim(),
      });
      setDomainInput("");
      setRuleComment("");
      onRefresh();
      onNotify(
        "success",
        `${ruleAction === "deny" ? "Blocked" : "Whitelisted"} ${
          created.rule.display_domain
        } (${created.rule.scope_label}).`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not add custom website rule."
      );
    } finally {
      setAddingDomain(false);
    }
  };

  const handleToggleCustomRule = async (
    action: "deny" | "allow",
    kind: "exact" | "regex",
    domain: string,
    displayDomain: string,
    nextEnabled: boolean
  ) => {
    setBusyId(`tog:${domain}`);
    try {
      await api.toggleCustomDomain({
        action,
        kind,
        domain,
        enabled: nextEnabled,
      });
      onRefresh();
      onNotify(
        "success",
        `${nextEnabled ? "Enabled" : "Paused"} rule for ${displayDomain}.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not toggle custom rule."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteRule = async (
    action: "deny" | "allow",
    kind: "exact" | "regex",
    domain: string,
    displayDomain: string
  ) => {
    setBusyId(`del:${domain}`);
    try {
      await api.deleteCustomDomain({ action, kind, domain });
      onRefresh();
      onNotify("success", `Removed rule for ${displayDomain}.`);
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not delete custom rule."
      );
    } finally {
      setBusyId(null);
    }
  };

  const toggleSelectedCustomDevice = (key: string) => {
    setDomainDeviceKeys((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]
    );
  };

  const domainPreview = previewNormalizedDomain(domainInput, includeSubdomains);

  const filteredCustomRules = (matrix?.custom_rules || []).filter((r) => {
    if (!ruleSearch.trim()) return true;
    const q = ruleSearch.trim().toLowerCase();
    return (
      r.display_domain.toLowerCase().includes(q) ||
      r.scope_label.toLowerCase().includes(q) ||
      r.comment.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
            Parental Policies &amp; Website Blocking
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Control apps, streaming platforms, gaming services, and custom websites across the whole network or per household device.
          </p>
        </div>

        {kidsDevices.length > 0 && (
          <button
            type="button"
            disabled={Boolean(busyId)}
            onClick={handleApplyKidsPackAll}
            className="ncc-btn-primary text-xs self-start sm:self-auto"
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden={true} />
            {busyId === "kids-pack-all"
              ? "Applying..."
              : `Apply Kids Safety Pack (${kidsDevices.length} Kids)`}
          </button>
        )}
      </div>

      {/* Default Group Whitelist Conflict Warning */}
      {activeConflicts.length > 0 && (
        <section
          role="alert"
          aria-label="Global allowlist conflicts"
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 space-y-2.5"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-800"
              aria-hidden={true}
            />
            <div className="text-xs text-amber-950">
              <strong className="font-semibold">
                Pi-hole Default Allowlist Override Detected:
              </strong>{" "}
              Your Pi-hole <code>Default</code> group contains explicit whitelist rules that override per-device blocks for{" "}
              <strong>
                {Array.from(
                  new Set(activeConflicts.map((c) => c.service_name))
                ).join(", ")}
              </strong>
              . Remove any global allow rule below if you want per-device blocks to stop those domains:
            </div>
          </div>
          <div className="flex flex-wrap gap-2 pl-6">
            {activeConflicts.map((c) => (
              <span
                key={`${c.kind}:${c.domain}`}
                className="inline-flex items-center gap-2 rounded border border-amber-300 bg-white px-2.5 py-1 text-xs font-mono text-ink-primary"
              >
                <span>
                  {c.domain} ({c.service_name})
                </span>
                <button
                  type="button"
                  disabled={busyId === `conflict:${c.domain}`}
                  onClick={() =>
                    handleResolveWhitelistConflict(c.kind, c.domain)
                  }
                  className="font-sans font-semibold text-red-800 underline hover:no-underline"
                >
                  Remove Allow
                </button>
              </span>
            ))}
          </div>
        </section>
      )}

      {/* 1-Click App, Service & Safety Controls */}
      <section
        className="ncc-card p-5 space-y-5"
        aria-labelledby="services-matrix-heading"
      >
        <div className="flex flex-col gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2
              id="services-matrix-heading"
              className="flex items-center gap-2 text-base font-semibold text-ink-primary"
            >
              <Shield className="h-4 w-4 text-ink-accent" aria-hidden={true} />
              1-Click App, Service &amp; Safety Controls
            </h2>
            <p className="mt-0.5 text-xs text-ink-secondary">
              Block an app for everyone with the Network-Wide switch, or click any device chip inside a card to toggle it on specific devices.
            </p>
          </div>

          <div
            className="inline-flex rounded-md border border-hairline bg-canvas p-0.5 self-start sm:self-auto"
            role="group"
            aria-label="Service display layout"
          >
            <button
              type="button"
              aria-pressed={viewMode === "cards"}
              onClick={() => setViewMode("cards")}
              className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium ${
                viewMode === "cards"
                  ? "bg-surface text-ink-primary shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" aria-hidden={true} />
              Cards
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "grid"}
              onClick={() => setViewMode("grid")}
              className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium ${
                viewMode === "grid"
                  ? "bg-surface text-ink-primary shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <Grid className="h-3.5 w-3.5" aria-hidden={true} />
              Device Matrix
            </button>
          </div>
        </div>

        {/* Category Filter Pills */}
        <div
          className="flex flex-wrap gap-1.5"
          role="group"
          aria-label="Filter services by category"
        >
          {categories.map((cat) => {
            const active = categoryFilter === cat;
            return (
              <button
                key={cat}
                type="button"
                aria-pressed={active}
                onClick={() => setCategoryFilter(cat)}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "border-ink-strong bg-ink-accent text-white"
                    : "border-hairline bg-surface text-ink-secondary hover:bg-subtle hover:text-ink-primary"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>

        {loading && !matrix ? (
          <p className="py-8 text-center text-sm text-ink-secondary">
            Loading parental policy catalog...
          </p>
        ) : viewMode === "cards" ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {visibleServices.map((svc) => {
              const globallyBlocked =
                matrix?.global_blocked_services.includes(svc.id) ?? false;
              const blockedDevices = devices.filter((d) =>
                d.blocked_services.includes(svc.id)
              );

              return (
                <article
                  key={svc.id}
                  className={`flex flex-col justify-between rounded-md border p-4 transition-colors ${
                    globallyBlocked
                      ? "border-red-200 bg-red-50/25"
                      : blockedDevices.length > 0
                      ? "border-slate-300 bg-subtle/40"
                      : "border-hairline bg-surface"
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-ink-primary">
                          {svc.name}
                        </h3>
                        <span className="inline-block mt-0.5 rounded bg-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary">
                          {svc.category}
                        </span>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={globallyBlocked}
                        aria-label={`Block ${svc.name} across entire network`}
                        disabled={busyId === `global:${svc.id}`}
                        onClick={() =>
                          handleToggleGlobalService(
                            svc.id,
                            svc.name,
                            globallyBlocked
                          )
                        }
                        className={`shrink-0 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                          globallyBlocked
                            ? "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                            : "border-hairline bg-surface text-ink-primary hover:bg-subtle"
                        }`}
                      >
                        {busyId === `global:${svc.id}`
                          ? "Saving..."
                          : globallyBlocked
                          ? "Blocked Everywhere"
                          : "Block All"}
                      </button>
                    </div>

                    <p className="mt-2 text-xs text-ink-secondary">
                      {svc.description}
                    </p>
                  </div>

                  {/* Per-device quick chips */}
                  {devices.length > 0 && (
                    <div className="mt-3.5 border-t border-hairline pt-2.5">
                      <span className="block text-[11px] font-medium text-ink-secondary mb-1.5">
                        {globallyBlocked
                          ? "Active on all household devices (Global)"
                          : blockedDevices.length > 0
                          ? `Blocked on ${blockedDevices.length} device${
                              blockedDevices.length === 1 ? "" : "s"
                            } — click device to toggle:`
                          : "Allowed — click a device to block individually:"}
                      </span>
                      {!globallyBlocked && (
                        <div className="flex flex-wrap gap-1">
                          {devices.slice(0, 8).map((dev) => {
                            const isBlockedOnDev = dev.blocked_services.includes(
                              svc.id
                            );
                            const chipBusy =
                              busyId === `dev:${svc.id}:${dev.device_key}`;
                            return (
                              <button
                                key={dev.device_key}
                                type="button"
                                aria-pressed={isBlockedOnDev}
                                disabled={chipBusy}
                                onClick={() =>
                                  handleToggleDeviceService(
                                    svc.id,
                                    svc.name,
                                    dev.device_key,
                                    dev.display_name,
                                    isBlockedOnDev
                                  )
                                }
                                className={`rounded border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                                  isBlockedOnDev
                                    ? "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                                    : "border-hairline bg-surface text-ink-secondary hover:bg-subtle hover:text-ink-primary"
                                }`}
                                title={`${
                                  isBlockedOnDev ? "Unblock" : "Block"
                                } ${svc.name} on ${dev.display_name}`}
                              >
                                {isBlockedOnDev ? `✕ ${dev.display_name}` : dev.display_name}
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        ) : (
          /* Device × Service Matrix Table */
          <div className="overflow-x-auto rounded-md border border-hairline">
            <table className="min-w-full divide-y divide-hairline text-xs">
              <thead className="bg-canvas text-ink-secondary">
                <tr>
                  <th
                    scope="col"
                    className="sticky left-0 bg-canvas px-3.5 py-2.5 text-left font-semibold text-ink-primary"
                  >
                    Service
                  </th>
                  <th
                    scope="col"
                    className="px-3 py-2.5 text-center font-semibold text-ink-primary"
                  >
                    Entire Network
                  </th>
                  {devices.map((d) => (
                    <th
                      key={d.device_key}
                      scope="col"
                      className="px-3 py-2.5 text-center font-medium max-w-[9rem] truncate"
                      title={`${d.display_name} (${d.primary_ip || d.device_key})`}
                    >
                      <span className="block truncate text-ink-primary">
                        {d.display_name}
                      </span>
                      {d.profile_tag !== "Unassigned" && (
                        <span className="text-[10px] text-ink-secondary">
                          {d.profile_tag}
                        </span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline bg-surface">
                {visibleServices.map((svc) => {
                  const globallyBlocked =
                    matrix?.global_blocked_services.includes(svc.id) ?? false;
                  return (
                    <tr key={svc.id} className="hover:bg-canvas/50">
                      <th
                        scope="row"
                        className="sticky left-0 bg-surface px-3.5 py-2.5 text-left font-medium text-ink-primary whitespace-nowrap"
                      >
                        {svc.name}
                        <span className="ml-2 text-[10px] font-normal text-ink-secondary">
                          {svc.category}
                        </span>
                      </th>
                      <td className="px-3 py-2 text-center">
                        <button
                          type="button"
                          aria-pressed={globallyBlocked}
                          aria-label={`Block ${svc.name} globally`}
                          disabled={Boolean(busyId)}
                          onClick={() =>
                            handleToggleGlobalService(
                              svc.id,
                              svc.name,
                              globallyBlocked
                            )
                          }
                          className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                            globallyBlocked
                              ? "border-red-200 bg-red-50 text-red-800"
                              : "border-hairline bg-subtle text-ink-secondary hover:text-ink-primary"
                          }`}
                        >
                          {globallyBlocked ? "Blocked" : "Allow"}
                        </button>
                      </td>
                      {devices.map((dev) => {
                        const devBlocked = dev.blocked_services.includes(
                          svc.id
                        );
                        const effective = globallyBlocked || devBlocked;
                        return (
                          <td
                            key={dev.device_key}
                            className="px-3 py-2 text-center"
                          >
                            <button
                              type="button"
                              aria-pressed={effective}
                              aria-label={`${
                                devBlocked ? "Allow" : "Block"
                              } ${svc.name} on ${dev.display_name}`}
                              disabled={Boolean(busyId) || globallyBlocked}
                              onClick={() =>
                                handleToggleDeviceService(
                                  svc.id,
                                  svc.name,
                                  dev.device_key,
                                  dev.display_name,
                                  devBlocked
                                )
                              }
                              className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                                globallyBlocked
                                  ? "border-slate-200 bg-subtle text-ink-secondary cursor-not-allowed"
                                  : devBlocked
                                  ? "border-red-200 bg-red-50 text-red-800 hover:bg-red-100"
                                  : "border-hairline bg-surface text-ink-secondary hover:bg-subtle hover:text-ink-primary"
                              }`}
                            >
                              {globallyBlocked
                                ? "Global"
                                : devBlocked
                                ? "Blocked"
                                : "Allow"}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Custom Website Block / Allow Manager */}
      <section
        className="ncc-card p-5 space-y-5"
        aria-labelledby="custom-websites-heading"
      >
        <div>
          <h2
            id="custom-websites-heading"
            className="flex items-center gap-2 text-base font-semibold text-ink-primary"
          >
            <Globe className="h-4 w-4 text-ink-accent" aria-hidden={true} />
            Custom Website Block &amp; Whitelist Rules
          </h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Paste any domain or URL to block it (including subdomains) or create a whitelist exception. Conflicting opposite rules are cleaned up automatically.
          </p>
        </div>

        <form
          onSubmit={handleAddCustomDomain}
          className="rounded-md border border-hairline bg-canvas p-4 space-y-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
            <div className="sm:col-span-5">
              <label
                htmlFor="custom-domain-input"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                Website Domain or URL
              </label>
              <input
                id="custom-domain-input"
                type="text"
                required
                value={domainInput}
                onChange={(e) => setDomainInput(e.target.value)}
                placeholder="e.g. poki.com or https://www.miniclip.com"
                className="ncc-input font-mono"
              />
              {domainPreview && (
                <p className="mt-1 text-[11px] font-mono text-ink-secondary">
                  Will match: <strong>{domainPreview}</strong>
                </p>
              )}
            </div>

            <div className="sm:col-span-3">
              <label
                htmlFor="custom-domain-action"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                Rule Type
              </label>
              <select
                id="custom-domain-action"
                value={ruleAction}
                onChange={(e) =>
                  setRuleAction(e.target.value as "deny" | "allow")
                }
                className="ncc-input"
              >
                <option value="deny">Block Website (Deny)</option>
                <option value="allow">Allow Exception (Whitelist)</option>
              </select>
            </div>

            <div className="sm:col-span-4">
              <label
                htmlFor="custom-domain-scope"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                Apply To
              </label>
              <div className="flex gap-2">
                <select
                  id="custom-domain-scope"
                  value={domainScope}
                  onChange={(e) =>
                    setDomainScope(
                      e.target.value as "global" | "profile" | "device"
                    )
                  }
                  className="ncc-input"
                >
                  <option value="global">Entire Network</option>
                  <option value="profile">Profile Group</option>
                  <option value="device">Selected Device(s)</option>
                </select>
                {domainScope === "profile" && (
                  <select
                    aria-label="Select profile group for custom domain rule"
                    value={domainProfileTag}
                    onChange={(e) => setDomainProfileTag(e.target.value)}
                    className="ncc-input w-28"
                  >
                    {["Kids", "Teen", "Guest", "IoT", "Adult"].map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </div>
          </div>

          {domainScope === "device" && (
            <div>
              <span className="block text-xs font-medium text-ink-primary mb-1.5">
                Select Target Device(s)
              </span>
              <div className="flex flex-wrap gap-2">
                {devices.map((d) => {
                  const checked = domainDeviceKeys.includes(d.device_key);
                  return (
                    <button
                      key={d.device_key}
                      type="button"
                      aria-pressed={checked}
                      onClick={() => toggleSelectedCustomDevice(d.device_key)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                        checked
                          ? "border-ink-strong bg-ink-accent text-white"
                          : "border-hairline bg-surface text-ink-primary hover:bg-subtle"
                      }`}
                    >
                      {d.display_name}
                      {d.profile_tag !== "Unassigned"
                        ? ` (${d.profile_tag})`
                        : ""}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-2 text-xs text-ink-primary cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeSubdomains}
                  onChange={(e) => setIncludeSubdomains(e.target.checked)}
                  className="h-4 w-4 rounded border-hairline text-ink-accent focus:ring-slate-500"
                />
                <span>Include all subdomains (e.g. www, m, cdn)</span>
              </label>

              <div className="w-60">
                <label htmlFor="custom-domain-note" className="sr-only">
                  Optional rule note
                </label>
                <input
                  id="custom-domain-note"
                  type="text"
                  value={ruleComment}
                  onChange={(e) => setRuleComment(e.target.value)}
                  placeholder="Optional note (e.g. School portal)"
                  className="ncc-input !py-1.5 text-xs"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={addingDomain || !domainInput.trim()}
              className="ncc-btn-primary text-xs shrink-0"
            >
              <Plus className="h-4 w-4" aria-hidden={true} />
              {addingDomain ? "Saving Rule..." : "Add Website Rule"}
            </button>
          </div>
        </form>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <span className="text-xs font-medium text-ink-secondary">
            Active &amp; Saved Website Rules ({filteredCustomRules.length})
          </span>
          {(matrix?.custom_rules || []).length > 4 && (
            <div className="relative w-full sm:w-64">
              <label htmlFor="custom-rules-search" className="sr-only">
                Search custom website rules
              </label>
              <Search
                className="pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 text-ink-secondary"
                aria-hidden={true}
              />
              <input
                id="custom-rules-search"
                type="search"
                value={ruleSearch}
                onChange={(e) => setRuleSearch(e.target.value)}
                placeholder="Search saved website rules..."
                className="ncc-input pl-8 !py-1.5 text-xs"
              />
            </div>
          )}
        </div>

        <div className="overflow-x-auto rounded-md border border-hairline">
          <table className="min-w-full divide-y divide-hairline text-xs">
            <thead className="bg-canvas text-ink-secondary">
              <tr>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Website / Pattern
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Rule Type
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Applied To
                </th>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">
                  Status
                </th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline bg-surface">
              {filteredCustomRules.map((rule) => (
                <tr
                  key={`${rule.action}:${rule.kind}:${rule.domain}`}
                  className={!rule.enabled ? "opacity-60" : ""}
                >
                  <td className="px-4 py-2.5 font-mono font-medium text-ink-primary">
                    {rule.display_domain}{" "}
                    <span className="ml-1 font-sans text-[11px] font-normal text-ink-secondary">
                      ({rule.kind})
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-block rounded px-2 py-0.5 text-[11px] font-medium ${
                        rule.action === "deny"
                          ? "border border-red-200 bg-red-50 text-red-800"
                          : "border border-emerald-200 bg-emerald-50 text-emerald-800"
                      }`}
                    >
                      {rule.action === "deny" ? "Blocked" : "Allowed"}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-ink-primary">
                    {rule.scope_label}
                  </td>
                  <td className="px-4 py-2.5">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={rule.enabled}
                      disabled={busyId === `tog:${rule.domain}`}
                      onClick={() =>
                        handleToggleCustomRule(
                          rule.action,
                          rule.kind,
                          rule.domain,
                          rule.display_domain,
                          !rule.enabled
                        )
                      }
                      className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                        rule.enabled
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-hairline bg-subtle text-ink-secondary"
                      }`}
                    >
                      {rule.enabled ? "Enabled" : "Paused"}
                    </button>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      type="button"
                      disabled={busyId === `del:${rule.domain}`}
                      onClick={() =>
                        handleDeleteRule(
                          rule.action,
                          rule.kind,
                          rule.domain,
                          rule.display_domain
                        )
                      }
                      aria-label={`Delete rule for ${rule.display_domain}`}
                      className="inline-flex items-center gap-1 rounded border border-hairline px-2 py-1 text-ink-secondary hover:bg-red-50 hover:text-red-800 hover:border-red-200"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden={true} />
                      <span>Remove</span>
                    </button>
                  </td>
                </tr>
              ))}
              {filteredCustomRules.length === 0 && (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-8 text-center text-ink-secondary"
                  >
                    No custom website block or allow overrides found.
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
