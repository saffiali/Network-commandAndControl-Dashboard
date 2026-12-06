import React, { useCallback, useEffect, useState } from "react";
import { api, ApiClientError } from "./api/client";
import { DeviceInspectorModal } from "./components/devices/DeviceInspectorModal";
import { AppShell, NavTab } from "./components/layout/AppShell";
import { ActivityExplorerPage } from "./pages/ActivityExplorerPage";
import { DevicesPage } from "./pages/DevicesPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ParentalPoliciesPage } from "./pages/ParentalPoliciesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SetupAndLoginPage } from "./pages/SetupAndLoginPage";
import type {
  AuthStatusResponse,
  NetworkDevice,
  OverviewResponse,
  PolicyMatrixResponse,
} from "./types/api";

export const App: React.FC = () => {
  const [authState, setAuthState] = useState<AuthStatusResponse | null>(null);
  const [booting, setBooting] = useState(true);
  const [activeTab, setActiveTab] = useState<NavTab>("overview");

  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [devices, setDevices] = useState<NetworkDevice[]>([]);
  const [policyMatrix, setPolicyMatrix] = useState<PolicyMatrixResponse | null>(
    null
  );
  const [piholeUnavailable, setPiholeUnavailable] = useState(false);
  const [piholeErrorMsg, setPiholeErrorMsg] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [inspectedDeviceKey, setInspectedDeviceKey] = useState<string | null>(
    null
  );
  const [banner, setBanner] = useState<{
    type: "info" | "error" | "success";
    message: string;
  } | null>(null);

  const notify = useCallback(
    (type: "info" | "error" | "success", message: string) => {
      setBanner({ type, message });
    },
    []
  );

  const checkAuth = useCallback(async () => {
    try {
      const status = await api.getAuthStatus();
      setAuthState(status);
    } catch {
      setBanner({
        type: "error",
        message: "Cannot reach backend API server.",
      });
    } finally {
      setBooting(false);
    }
  }, []);

  const refreshTelemetry = useCallback(async () => {
    if (!authState?.authenticated) return;
    setRefreshing(true);
    try {
      const [ov, devList, matrix] = await Promise.all([
        api.getOverview(),
        api.listDevices(),
        api.getPolicyMatrix(),
      ]);
      setOverview(ov);
      setDevices(devList.devices);
      setPolicyMatrix(matrix);
      setPiholeUnavailable(false);
      setPiholeErrorMsg(null);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401 && !err.errorType?.includes("PiHole")) {
          setAuthState((prev) =>
            prev ? { ...prev, authenticated: false } : null
          );
          return;
        }
        if (err.errorType?.startsWith("PiHole")) {
          setPiholeUnavailable(true);
          setPiholeErrorMsg(err.message);
          return;
        }
        notify("error", err.message);
      } else {
        notify("error", "Unexpected error refreshing Pi-hole data.");
      }
    } finally {
      setRefreshing(false);
    }
  }, [authState?.authenticated, notify]);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    if (authState?.authenticated) {
      void refreshTelemetry();
    }
  }, [authState?.authenticated, refreshTelemetry]);

  const handleSetGlobalBlocking = async (
    enabled: boolean,
    timerSeconds?: number | null
  ) => {
    try {
      await api.setGlobalPiHoleBlocking(enabled, timerSeconds ?? null);
      notify(
        "success",
        enabled
          ? "Resumed global Pi-hole DNS protection."
          : timerSeconds
          ? `Paused global Pi-hole DNS protection for ${Math.round(
              timerSeconds / 60
            )} minutes.`
          : "Disabled global Pi-hole DNS protection."
      );
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed toggling Pi-hole blocking."
      );
    }
  };

  const handlePauseOrBlockDevice = async (
    dev: NetworkDevice,
    durationMinutes?: number | null,
    untilTomorrow?: boolean
  ) => {
    try {
      await api.setDeviceInternet(dev.device_key, {
        blocked: true,
        duration_minutes: durationMinutes ?? null,
        until_tomorrow_morning: untilTomorrow ?? false,
        reason: untilTomorrow
          ? "Paused until 7 AM"
          : durationMinutes
          ? `Paused ${durationMinutes}m`
          : "Blocked by Admin",
      });
      notify(
        "success",
        untilTomorrow
          ? `Paused internet on ${dev.display_name} until 7:00 AM.`
          : durationMinutes
          ? `Paused internet on ${dev.display_name} for ${durationMinutes} minutes.`
          : `Blocked internet access on ${dev.display_name}.`
      );
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : `Could not block ${dev.display_name}.`
      );
    }
  };

  const handleResumeDevice = async (dev: NetworkDevice) => {
    try {
      await api.setDeviceInternet(dev.device_key, { blocked: false });
      notify("success", `Resumed internet access on ${dev.display_name}.`);
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : `Could not resume ${dev.display_name}.`
      );
    }
  };

  const handleBulkPauseProfile = async (
    profileTag: string,
    durationMinutes: number | null,
    untilTomorrow: boolean
  ) => {
    try {
      const res = await api.setBulkInternet({
        scope: "profile",
        profile_tag: profileTag,
        blocked: true,
        duration_minutes: durationMinutes,
        until_tomorrow_morning: untilTomorrow,
        reason: untilTomorrow
          ? `${profileTag} Bedtime`
          : `Paused ${profileTag} ${durationMinutes ?? ""}m`,
      });
      notify(
        "success",
        untilTomorrow
          ? `Paused ${res.count} ${profileTag} device(s) until 7:00 AM.`
          : `Paused ${res.count} ${profileTag} device(s) for ${durationMinutes} minutes.`
      );
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : `Failed pausing ${profileTag} devices.`
      );
    }
  };

  const handleResumeAllPaused = async () => {
    try {
      const res = await api.setBulkInternet({
        scope: "all_paused",
        blocked: false,
      });
      notify(
        "success",
        `Resumed internet access on ${res.count} paused device(s).`
      );
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed resuming paused devices."
      );
    }
  };

  const handleQuickSaveProfile = async (
    dev: NetworkDevice,
    newName: string,
    newProfileTag: string
  ) => {
    try {
      await api.updateDeviceProfile(dev.device_key, {
        display_name: newName,
        profile_tag: newProfileTag,
        device_type: dev.device_type,
        owner_name: dev.owner_name,
        notes: dev.notes,
      });
      notify("success", `Updated ${newName} (${newProfileTag}).`);
      void refreshTelemetry();
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not save device profile."
      );
    }
  };

  const handleEnableDemoMode = async () => {
    try {
      await api.setDemoMode(true);
      await checkAuth();
      await refreshTelemetry();
      notify("info", "Interactive Demo Sandbox enabled.");
    } catch (err) {
      notify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed enabling Demo Sandbox."
      );
    }
  };

  const handleLock = async () => {
    await api.logout();
    setOverview(null);
    setDevices([]);
    setPolicyMatrix(null);
    await checkAuth();
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-canvas text-sm text-ink-secondary">
        Initializing Network Command &amp; Control...
      </div>
    );
  }

  if (!authState || authState.setup_required || !authState.authenticated) {
    return (
      <SetupAndLoginPage
        setupRequired={Boolean(authState?.setup_required)}
        defaultPiholeUrl={authState?.pihole_base_url || "http://pi.hole"}
        onAuthenticated={() => {
          void checkAuth();
        }}
      />
    );
  }

  const pausedDeviceCount = devices.filter((d) => d.internet_blocked).length;
  const isDemo = Boolean(overview?.pihole.demo_mode ?? authState.demo_mode);

  return (
    <>
      <AppShell
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        piholeUrl={authState.pihole_base_url || "http://pi.hole"}
        piholeConnected={
          Boolean(overview?.pihole.connected) && !piholeUnavailable
        }
        demoMode={isDemo}
        globalBlockingEnabled={overview?.pihole.blocking !== "disabled"}
        globalBlockingTimer={overview?.pihole.timer ?? null}
        deviceCount={devices.length}
        pausedDeviceCount={pausedDeviceCount}
        onSetGlobalBlocking={(enabled, secs) =>
          void handleSetGlobalBlocking(enabled, secs)
        }
        onRefresh={() => void refreshTelemetry()}
        onLockDashboard={handleLock}
        statusBanner={banner}
        onDismissBanner={() => setBanner(null)}
        isRefreshing={refreshing}
      >
        {activeTab === "overview" && (
          <OverviewPage
            data={overview}
            devices={devices}
            loading={refreshing}
            piholeUnavailable={piholeUnavailable}
            errorMessage={piholeErrorMsg}
            onInspectDevice={(key) => setInspectedDeviceKey(key)}
            onQuickBlockDevice={(dev, mins, tomorrow) =>
              void handlePauseOrBlockDevice(dev, mins, tomorrow)
            }
            onQuickResumeDevice={(dev) => void handleResumeDevice(dev)}
            onBulkPauseProfile={(tag, mins, tomorrow) =>
              void handleBulkPauseProfile(tag, mins, tomorrow)
            }
            onResumeAllPaused={() => void handleResumeAllPaused()}
            onEnableDemoMode={() => void handleEnableDemoMode()}
            onRetryConnection={() => void refreshTelemetry()}
            onNavigateDevices={() => setActiveTab("devices")}
            onNavigatePolicies={() => setActiveTab("policies")}
            onNavigateSettings={() => setActiveTab("settings")}
          />
        )}

        {activeTab === "devices" && (
          <DevicesPage
            devices={devices}
            loading={refreshing}
            onInspectDevice={(key) => setInspectedDeviceKey(key)}
            onPauseOrBlock={(dev, mins, tomorrow) =>
              void handlePauseOrBlockDevice(dev, mins, tomorrow)
            }
            onResumeDevice={(dev) => void handleResumeDevice(dev)}
            onQuickSaveProfile={handleQuickSaveProfile}
            onBulkPauseProfile={(tag, mins, tomorrow) =>
              void handleBulkPauseProfile(tag, mins, tomorrow)
            }
            onResumeAllPaused={() => void handleResumeAllPaused()}
          />
        )}

        {activeTab === "policies" && (
          <ParentalPoliciesPage
            matrix={policyMatrix}
            loading={refreshing}
            onRefresh={() => void refreshTelemetry()}
            onNotify={notify}
          />
        )}

        {activeTab === "explorer" && (
          <ActivityExplorerPage
            devices={devices}
            onInspectDevice={(key) => setInspectedDeviceKey(key)}
            onNotify={notify}
          />
        )}

        {activeTab === "settings" && (
          <SettingsPage
            onConnectionUpdated={() => {
              void checkAuth();
              void refreshTelemetry();
            }}
            onNotify={notify}
          />
        )}
      </AppShell>

      <DeviceInspectorModal
        deviceKey={inspectedDeviceKey}
        onClose={() => setInspectedDeviceKey(null)}
        onMutated={(msg) => {
          notify("success", msg);
          void refreshTelemetry();
        }}
        onError={(msg) => notify("error", msg)}
      />
    </>
  );
};

export default App;
