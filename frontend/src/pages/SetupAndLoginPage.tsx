import React, { useState } from "react";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  FlaskConical,
  Lock,
  Server,
  Shield,
} from "lucide-react";
import { api, ApiClientError } from "../api/client";

interface SetupAndLoginPageProps {
  setupRequired: boolean;
  defaultPiholeUrl: string;
  onAuthenticated: () => void;
}

export const SetupAndLoginPage: React.FC<SetupAndLoginPageProps> = ({
  setupRequired,
  defaultPiholeUrl,
  onAuthenticated,
}) => {
  const [connectionMode, setConnectionMode] = useState<"live" | "demo">("live");
  const [adminPassword, setAdminPassword] = useState("");
  const [confirmAdminPassword, setConfirmAdminPassword] = useState("");
  const [piholeUrl, setPiholeUrl] = useState(
    defaultPiholeUrl || "http://pi.hole"
  );
  const [piholePassword, setPiholePassword] = useState("");
  const [showAdminPin, setShowAdminPin] = useState(false);
  const [showPiholePass, setShowPiholePass] = useState(false);

  const [testResult, setTestResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);

  const handleTestPiHole = async () => {
    setError(null);
    setTestResult(null);
    setTesting(true);
    try {
      const res = await api.testPiHoleConnection(
        piholeUrl.trim(),
        piholePassword
      );
      setTestResult(
        `Connected to ${res.base_url} (${res.latency_ms ?? 0} ms) — DNS filtering ${
          res.blocking ?? "enabled"
        }.`
      );
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? err.message
          : "Failed connecting to Pi-hole.";
      setError(msg);
    } finally {
      setTesting(false);
    }
  };

  const handleSetupSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (adminPassword.trim().length < 4) {
      setError("Admin PIN / password must be at least 4 characters.");
      return;
    }
    if (adminPassword !== confirmAdminPassword) {
      setError("Admin PIN / password confirmation does not match.");
      return;
    }

    setBusy(true);
    try {
      await api.completeSetup({
        admin_password: adminPassword,
        pihole_base_url: piholeUrl.trim(),
        pihole_password: connectionMode === "demo" ? "" : piholePassword,
        demo_mode: connectionMode === "demo",
      });
      onAuthenticated();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Could not complete initial setup."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.login(adminPassword);
      onAuthenticated();
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Invalid Admin PIN / password."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-canvas px-4 py-12">
      <main className="mx-auto w-full max-w-md">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-lg border border-hairline bg-surface text-ink-accent shadow-sm">
            {setupRequired ? (
              <Shield className="h-6 w-6" aria-hidden={true} />
            ) : (
              <Lock className="h-6 w-6" aria-hidden={true} />
            )}
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-primary">
            {setupRequired
              ? "Set Up Network Command & Parental Control"
              : "Unlock Parental Admin Dashboard"}
          </h1>
          <p className="mt-1.5 text-sm text-ink-secondary">
            {setupRequired
              ? "Connect your Pi-hole v6 server (or explore in Demo Sandbox mode) and set a local Admin PIN."
              : "Enter your local Admin PIN or password to inspect devices and manage network rules."}
          </p>
        </div>

        <section
          className="ncc-card p-6"
          aria-label={setupRequired ? "Initial setup form" : "Admin login form"}
        >
          {error && (
            <div
              role="alert"
              className="mb-4 rounded-md border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-900"
            >
              {error}
            </div>
          )}

          {testResult && (
            <div
              role="status"
              aria-live="polite"
              className="mb-4 flex items-start gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-900"
            >
              <CheckCircle2
                className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700"
                aria-hidden={true}
              />
              <span>{testResult}</span>
            </div>
          )}

          {setupRequired ? (
            <form onSubmit={handleSetupSubmit} className="space-y-5">
              <div>
                <span className="block text-xs font-semibold uppercase tracking-wider text-ink-secondary mb-2">
                  1. Data Source
                </span>
                <div
                  className="grid grid-cols-2 gap-2"
                  role="group"
                  aria-label="Choose live Pi-hole or demo sandbox"
                >
                  <button
                    type="button"
                    aria-pressed={connectionMode === "live"}
                    onClick={() => {
                      setConnectionMode("live");
                      setError(null);
                    }}
                    className={`flex items-center justify-center gap-2 rounded-md border px-3 py-2 text-xs font-semibold transition-colors ${
                      connectionMode === "live"
                        ? "border-ink-strong bg-ink-accent text-white"
                        : "border-hairline bg-surface text-ink-secondary hover:bg-subtle"
                    }`}
                  >
                    <Server className="h-3.5 w-3.5" aria-hidden={true} />
                    Live Pi-hole v6
                  </button>
                  <button
                    type="button"
                    aria-pressed={connectionMode === "demo"}
                    onClick={() => {
                      setConnectionMode("demo");
                      setError(null);
                      setTestResult(null);
                    }}
                    className={`flex items-center justify-center gap-2 rounded-md border px-3 py-2 text-xs font-semibold transition-colors ${
                      connectionMode === "demo"
                        ? "border-ink-strong bg-ink-accent text-white"
                        : "border-hairline bg-surface text-ink-secondary hover:bg-subtle"
                    }`}
                  >
                    <FlaskConical className="h-3.5 w-3.5" aria-hidden={true} />
                    Demo Sandbox
                  </button>
                </div>

                {connectionMode === "live" ? (
                  <div className="mt-3 space-y-3">
                    <div>
                      <label
                        htmlFor="setup-pihole-url"
                        className="block text-sm font-medium text-ink-primary mb-1"
                      >
                        Pi-hole v6 Base URL
                      </label>
                      <input
                        id="setup-pihole-url"
                        type="url"
                        required
                        value={piholeUrl}
                        onChange={(e) => setPiholeUrl(e.target.value)}
                        className="ncc-input font-mono"
                        placeholder="http://pi.hole or http://192.168.10.2"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="setup-pihole-password"
                        className="block text-sm font-medium text-ink-primary mb-1"
                      >
                        Pi-hole Web or App Password
                      </label>
                      <div className="flex gap-2">
                        <div className="relative flex-1">
                          <input
                            id="setup-pihole-password"
                            type={showPiholePass ? "text" : "password"}
                            value={piholePassword}
                            onChange={(e) => setPiholePassword(e.target.value)}
                            className="ncc-input pr-9"
                            placeholder="Pi-hole password"
                            autoComplete="off"
                          />
                          <button
                            type="button"
                            onClick={() => setShowPiholePass((v) => !v)}
                            aria-label={
                              showPiholePass
                                ? "Hide Pi-hole password"
                                : "Show Pi-hole password"
                            }
                            className="absolute right-2.5 top-2.5 text-ink-secondary hover:text-ink-primary"
                          >
                            {showPiholePass ? (
                              <EyeOff className="h-4 w-4" aria-hidden={true} />
                            ) : (
                              <Eye className="h-4 w-4" aria-hidden={true} />
                            )}
                          </button>
                        </div>
                        <button
                          type="button"
                          onClick={handleTestPiHole}
                          disabled={testing || !piholeUrl.trim()}
                          className="ncc-btn-secondary shrink-0"
                        >
                          {testing ? "Testing..." : "Test"}
                        </button>
                      </div>
                      <p className="mt-1 text-xs text-ink-secondary">
                        Encrypted locally at rest. You can also connect or change this later in Settings.
                      </p>
                    </div>
                  </div>
                ) : (
                  <p className="mt-3 rounded-md border border-hairline bg-canvas p-3 text-xs text-ink-secondary">
                    Launches with simulated household devices, DNS usage timelines, and stateful blocking controls. You can connect a live Pi-hole v6 anytime in Settings.
                  </p>
                )}
              </div>

              <hr className="border-hairline" />

              <div>
                <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-secondary">
                  <Lock className="h-3.5 w-3.5" aria-hidden={true} />
                  2. Local Admin PIN / Password
                </h2>
                <div className="mt-2.5 space-y-3">
                  <div>
                    <label
                      htmlFor="setup-admin-pin"
                      className="block text-sm font-medium text-ink-primary mb-1"
                    >
                      Create Admin PIN or Password
                    </label>
                    <div className="relative">
                      <input
                        id="setup-admin-pin"
                        type={showAdminPin ? "text" : "password"}
                        required
                        minLength={4}
                        value={adminPassword}
                        onChange={(e) => setAdminPassword(e.target.value)}
                        className="ncc-input pr-9"
                        placeholder="Minimum 4 characters"
                        autoComplete="new-password"
                      />
                      <button
                        type="button"
                        onClick={() => setShowAdminPin((v) => !v)}
                        aria-label={
                          showAdminPin ? "Hide Admin PIN" : "Show Admin PIN"
                        }
                        className="absolute right-2.5 top-2.5 text-ink-secondary hover:text-ink-primary"
                      >
                        {showAdminPin ? (
                          <EyeOff className="h-4 w-4" aria-hidden={true} />
                        ) : (
                          <Eye className="h-4 w-4" aria-hidden={true} />
                        )}
                      </button>
                    </div>
                  </div>
                  <div>
                    <label
                      htmlFor="setup-admin-pin-confirm"
                      className="block text-sm font-medium text-ink-primary mb-1"
                    >
                      Confirm Admin PIN or Password
                    </label>
                    <input
                      id="setup-admin-pin-confirm"
                      type={showAdminPin ? "text" : "password"}
                      required
                      minLength={4}
                      value={confirmAdminPassword}
                      onChange={(e) => setConfirmAdminPassword(e.target.value)}
                      className="ncc-input"
                      placeholder="Re-enter PIN or password"
                      autoComplete="new-password"
                    />
                  </div>
                </div>
              </div>

              <button
                type="submit"
                disabled={busy}
                className="ncc-btn-primary w-full"
              >
                {busy ? "Saving..." : "Save & Open Dashboard"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleLoginSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="login-admin-password"
                  className="block text-sm font-medium text-ink-primary mb-1"
                >
                  Admin PIN or Password
                </label>
                <div className="relative">
                  <input
                    id="login-admin-password"
                    type={showAdminPin ? "text" : "password"}
                    required
                    autoFocus
                    value={adminPassword}
                    onChange={(e) => setAdminPassword(e.target.value)}
                    className="ncc-input pr-9"
                    placeholder="Enter Admin PIN or password"
                    autoComplete="current-password"
                  />
                  <button
                    type="button"
                    onClick={() => setShowAdminPin((v) => !v)}
                    aria-label={
                      showAdminPin ? "Hide Admin PIN" : "Show Admin PIN"
                    }
                    className="absolute right-2.5 top-2.5 text-ink-secondary hover:text-ink-primary"
                  >
                    {showAdminPin ? (
                      <EyeOff className="h-4 w-4" aria-hidden={true} />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden={true} />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={busy || !adminPassword}
                className="ncc-btn-primary w-full"
              >
                {busy ? "Unlocking..." : "Unlock Dashboard"}
              </button>
            </form>
          )}
        </section>
      </main>
    </div>
  );
};
