import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  FlaskConical,
  Lock,
  Server,
} from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { PiHoleSettingsStatus } from "../types/api";

interface SettingsPageProps {
  onConnectionUpdated: () => void;
  onNotify: (type: "success" | "error" | "info", message: string) => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  onConnectionUpdated,
  onNotify,
}) => {
  const [statusInfo, setStatusInfo] = useState<PiHoleSettingsStatus | null>(
    null
  );
  const [baseUrl, setBaseUrl] = useState("http://pi.hole");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [testing, setTesting] = useState(false);
  const [savingConn, setSavingConn] = useState(false);
  const [togglingDemo, setTogglingDemo] = useState(false);

  const [currentPin, setCurrentPin] = useState("");
  const [newPin, setNewPin] = useState("");
  const [confirmPin, setConfirmPin] = useState("");
  const [savingPin, setSavingPin] = useState(false);

  const loadSettings = async () => {
    try {
      const info = await api.getPiHoleSettings();
      setStatusInfo(info);
      if (info.base_url && !info.base_url.startsWith("demo://")) {
        setBaseUrl(info.base_url);
      }
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not load Pi-hole settings."
      );
    }
  };

  useEffect(() => {
    void loadSettings();
  }, []);

  const handleTest = async () => {
    setTesting(true);
    try {
      const res = await api.testPiHoleConnection(baseUrl.trim(), password);
      setStatusInfo(res);
      onNotify(
        "success",
        `Connected to ${res.base_url} in ${res.latency_ms ?? 0} ms.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Pi-hole connection test failed."
      );
    } finally {
      setTesting(false);
    }
  };

  const handleSaveConnection = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingConn(true);
    try {
      const res = await api.updatePiHoleSettings(baseUrl.trim(), password);
      setStatusInfo(res);
      setPassword("");
      onConnectionUpdated();
      onNotify(
        "success",
        `Saved and connected to live Pi-hole v6 at ${res.base_url}.`
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not save Pi-hole credentials."
      );
    } finally {
      setSavingConn(false);
    }
  };

  const handleToggleDemo = async (nextDemo: boolean) => {
    setTogglingDemo(true);
    try {
      await api.setDemoMode(nextDemo);
      await loadSettings();
      onConnectionUpdated();
      onNotify(
        "info",
        nextDemo
          ? "Switched to Interactive Demo Sandbox mode."
          : "Switched back to Live Pi-hole v6 mode."
      );
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Could not switch data source mode."
      );
    } finally {
      setTogglingDemo(false);
    }
  };

  const handleRotatePin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPin.trim().length < 4) {
      onNotify(
        "error",
        "New Admin PIN / password must be at least 4 characters."
      );
      return;
    }
    if (newPin !== confirmPin) {
      onNotify(
        "error",
        "New Admin PIN / password confirmation does not match."
      );
      return;
    }
    setSavingPin(true);
    try {
      await api.changeAdminPassword(currentPin, newPin);
      setCurrentPin("");
      setNewPin("");
      setConfirmPin("");
      onNotify("success", "Updated local Dashboard Admin PIN / password.");
    } catch (err) {
      onNotify(
        "error",
        err instanceof ApiClientError
          ? err.message
          : "Failed updating Admin PIN / password."
      );
    } finally {
      setSavingPin(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink-primary">
          Connection &amp; Security Settings
        </h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Configure your Pi-hole v6 API endpoint, toggle the offline Demo Sandbox, or rotate your local Dashboard Admin PIN.
        </p>
      </div>

      <section
        className="ncc-card p-6 space-y-4"
        aria-labelledby="pihole-conn-heading"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2
              id="pihole-conn-heading"
              className="flex items-center gap-2 text-base font-semibold text-ink-primary"
            >
              <Server className="h-4 w-4 text-ink-accent" aria-hidden={true} />
              Pi-hole v6 Server Connection
            </h2>
            <p className="mt-0.5 text-xs text-ink-secondary">
              Communicates with <code>pihole-FTL</code> via <code>X-FTL-SID</code> session headers and encrypted local credential storage.
            </p>
          </div>
          {statusInfo && (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                statusInfo.demo_mode
                  ? "border-slate-300 bg-subtle text-ink-primary"
                  : statusInfo.connected
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              {statusInfo.demo_mode ? (
                "Demo Sandbox Active"
              ) : statusInfo.connected ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden={true} />
                  Connected ({statusInfo.latency_ms ?? 0} ms)
                </>
              ) : (
                "Disconnected"
              )}
            </span>
          )}
        </div>

        {statusInfo?.error && !statusInfo.demo_mode && (
          <div className="rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
            {statusInfo.error}
          </div>
        )}

        <form onSubmit={handleSaveConnection} className="space-y-4">
          <div>
            <label
              htmlFor="settings-pihole-url"
              className="block text-sm font-medium text-ink-primary mb-1"
            >
              Pi-hole v6 Base URL
            </label>
            <input
              id="settings-pihole-url"
              type="url"
              required
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              className="ncc-input font-mono"
              placeholder="http://pi.hole or http://192.168.10.2"
            />
          </div>

          <div>
            <label
              htmlFor="settings-pihole-pass"
              className="block text-sm font-medium text-ink-primary mb-1"
            >
              Pi-hole Web Password or App Password
            </label>
            <div className="relative">
              <input
                id="settings-pihole-pass"
                type={showPass ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="ncc-input pr-9"
                placeholder={
                  statusInfo?.has_password && !statusInfo.demo_mode
                    ? "Stored encrypted — enter new password to replace"
                    : "Enter your Pi-hole v6 password"
                }
                autoComplete="off"
              />
              <button
                type="button"
                onClick={() => setShowPass((v) => !v)}
                aria-label={showPass ? "Hide password" : "Show password"}
                className="absolute right-2.5 top-2.5 text-ink-secondary hover:text-ink-primary"
              >
                {showPass ? (
                  <EyeOff className="h-4 w-4" aria-hidden={true} />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden={true} />
                )}
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2.5">
            <button
              type="button"
              disabled={testing}
              onClick={handleTest}
              className="ncc-btn-secondary"
            >
              {testing ? "Testing..." : "Test Live Connection"}
            </button>
            <button
              type="submit"
              disabled={savingConn || !baseUrl.trim()}
              className="ncc-btn-primary"
            >
              {savingConn ? "Connecting..." : "Save & Connect Live Pi-hole"}
            </button>
          </div>
        </form>
      </section>

      <section
        className="ncc-card p-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
        aria-labelledby="demo-mode-heading"
      >
        <div>
          <h2
            id="demo-mode-heading"
            className="flex items-center gap-2 text-base font-semibold text-ink-primary"
          >
            <FlaskConical
              className="h-4 w-4 text-ink-accent"
              aria-hidden={true}
            />
            Interactive Demo Sandbox Mode
          </h2>
          <p className="mt-0.5 text-xs text-ink-secondary max-w-lg">
            Test device pauses, Kids Safety Pack presets, and analytics offline with simulated household devices without touching a live Pi-hole.
          </p>
        </div>
        <button
          type="button"
          disabled={togglingDemo}
          onClick={() => void handleToggleDemo(!statusInfo?.demo_mode)}
          className={
            statusInfo?.demo_mode ? "ncc-btn-primary shrink-0" : "ncc-btn-secondary shrink-0"
          }
        >
          {statusInfo?.demo_mode
            ? "Exit Demo Sandbox"
            : "Enable Demo Sandbox"}
        </button>
      </section>

      <section
        className="ncc-card p-6 space-y-4"
        aria-labelledby="admin-pin-heading"
      >
        <div>
          <h2
            id="admin-pin-heading"
            className="flex items-center gap-2 text-base font-semibold text-ink-primary"
          >
            <Lock className="h-4 w-4 text-ink-accent" aria-hidden={true} />
            Dashboard Admin Lock (LAN Protection)
          </h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Prevents household devices on the same Wi-Fi from modifying parental blocks or unpausing themselves.
          </p>
        </div>

        <form onSubmit={handleRotatePin} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label
                htmlFor="settings-cur-pin"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                Current PIN / Password
              </label>
              <input
                id="settings-cur-pin"
                type="password"
                required
                value={currentPin}
                onChange={(e) => setCurrentPin(e.target.value)}
                className="ncc-input"
                autoComplete="current-password"
              />
            </div>
            <div>
              <label
                htmlFor="settings-new-pin"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                New PIN / Password
              </label>
              <input
                id="settings-new-pin"
                type="password"
                required
                minLength={4}
                value={newPin}
                onChange={(e) => setNewPin(e.target.value)}
                className="ncc-input"
                autoComplete="new-password"
              />
            </div>
            <div>
              <label
                htmlFor="settings-confirm-pin"
                className="block text-xs font-medium text-ink-primary mb-1"
              >
                Confirm New PIN / Password
              </label>
              <input
                id="settings-confirm-pin"
                type="password"
                required
                minLength={4}
                value={confirmPin}
                onChange={(e) => setConfirmPin(e.target.value)}
                className="ncc-input"
                autoComplete="new-password"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={savingPin}
              className="ncc-btn-primary"
            >
              {savingPin ? "Updating..." : "Update Admin PIN"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
};
