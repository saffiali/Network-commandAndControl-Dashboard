# Network Command & Parental Control Dashboard for Pi-hole v6

A self-hosted, device-centric **Network Monitoring & Parental Control Dashboard** built natively on top of **Pi-hole v6** (`pihole-FTL` REST API).

While Pi-hole's built-in admin interface focuses on raw DNS tables and low-level group IDs, this control plane turns Pi-hole v6 into an intuitive household dashboard for inspecting per-device internet activity, pausing internet access on timers, and blocking specific apps, categories, or websites per device or profile.

---

## Key Features

- **Per-Device Internet Usage Insights**
  - Correlates `/api/network/devices`, `/api/clients`, and `/api/queries` (automatically splitting shared Wi-Fi extender proxy-MAC entries into distinct devices).
  - Translates noisy CDN and telemetry subdomains (e.g. `googlevideo.com`, `tiktokv.com`, `rbxcdn.com`) into clean app & category usage breakdowns, 24-hour hourly activity charts, late-night (`22:00–06:00`) activity counts, and ranked visited/blocked websites.
  - Detects client-side encrypted DNS bypasses (`_dns.resolver.arpa` Private DNS / DoT probes) and alerts the admin directly on the device card.
- **Instant Device & Group Internet Pause / Kill-Switch**
  - Cut off or pause DNS resolution for any device (`15m`, `30m`, `1h`, `2h`, `Until 7:00 AM`, or indefinitely) or across an entire household profile (e.g. **Pause All Kids Devices**).
  - Uses an exclusive `ncc_internet_blocked` group during pauses so `Default` group allowlists cannot bypass the block, restoring exact prior group memberships automatically when the background timer expires.
- **1-Click App, Category & Bypass Blocking**
  - 16 curated service & safety signatures: **TikTok**, **YouTube**, **Instagram**, **Snapchat**, **Facebook & Messenger**, **X (Twitter)**, **Reddit**, **Roblox**, **Discord**, **Fortnite & Epic Games**, **Steam**, **Twitch**, **Netflix**, **DoH & Private Relay Bypass Guard**, **Adult & NSFW**, and **Gambling**.
  - Manage via visual **Service Cards** (with inline per-device chips), a full **Device × Service Matrix**, or a 1-click **Kids Safety Pack** preset.
- **Custom Website Block & Whitelist Manager**
  - Paste any domain or full URL to create subdomain-safe regex blocks (`(^|\.)domain\.com$`) or whitelist exceptions scoped network-wide, per profile, or per device, with 1-click pause/enable toggles and automatic opposite-rule conflict cleanup.
- **Interactive Demo Sandbox Mode**
  - Built-in stateful Pi-hole v6 simulator allowing full offline evaluation and testing without a live Pi-hole instance.
- **LAN-Safe Admin Protection**
  - Protected behind a local Admin PIN/password (PBKDF2-HMAC-SHA256) with Fernet-encrypted local storage for Pi-hole credentials and WCAG 2.1 AA accessible minimalist UI.

---

## Architecture

```text
+-------------------------------------------------------------------------+
|                    Pi-hole v6 FTL REST API (/api/*)                     |
|   [/api/auth] [/api/network/devices] [/api/clients] [/api/groups]       |
|               [/api/domains] [/api/queries] [/api/stats/*]              |
+------------------------------------+------------------------------------+
                                     |  X-FTL-SID + Tenacity Backoff
                                     v
+-------------------------------------------------------------------------+
|                 FastAPI Backend Control Plane (Python 3.12)             |
|  - Thread-safe PiHoleV6Client + Offline DemoPiHoleClient                |
|  - Domain-to-Service Classifier & 24h Device Analytics Engine           |
|  - Idempotent Policy Engine (ncc_* namespace) + Auto-Resume Worker      |
|  - Local SQLite Store (Profiles, Timers, Encrypted Credentials)         |
+------------------------------------+------------------------------------+
                                     |  JSON REST + HttpOnly Session
                                     v
+-------------------------------------------------------------------------+
|             Minimalist Accessible Frontend (React + TypeScript)         |
|  - Overview KPIs & Bulk Profile Pause   - Per-Device Usage Inspector    |
|  - Service Cards & Device Matrix Grid   - Live DNS Activity Explorer    |
+-------------------------------------------------------------------------+
```

---

## Quick Start (Local macOS / Linux)

Prerequisites: **Python 3.11+** (`uv` or `pip`) and **Node.js 20+**.

```bash
chmod +x start.sh
./start.sh
```

Open **http://localhost:8000** in your browser:
1. Choose **Live Pi-hole v6** (enter your Pi-hole URL, e.g. `http://pi.hole` or `http://192.168.10.2`, and web/app password) — or select **Demo Sandbox** to explore with simulated household data.
2. Set a local **Dashboard Admin PIN/Password** (minimum 4 characters) and launch the dashboard.

---

## Docker Compose Deployment (x86_64 & Raspberry Pi ARM64)

```bash
cp .env.example .env
# Optionally set PIHOLE_BASE_URL in .env, or configure it in the web UI
docker compose up -d --build
```

Persistent device profiles, active pause timers, and encrypted credentials are stored in `./data/ncc.db`.

---

## Development & Automated Tests

```bash
# Backend unit & API integration suite
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -v

# Frontend TypeScript check & production build
cd ../frontend
npm install
npm run build
```

---

## License

Released under the [MIT License](LICENSE).
