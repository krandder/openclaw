# WEBREDO-M8-02 — Cross-browser matrix + compatibility policy

Date: 2026-03-03 UTC  
Task: T724  
Parent: T603 (META-8)

## Objective

Define the cross-browser compatibility policy for the Futarchy web redo with:
- an explicit browser/version/device matrix,
- release-blocking must-pass critical paths,
- a governance process for known exceptions.

---

## 1) Compatibility policy

### 1.1 Support tiers

- **Tier 1 — Fully supported (release-blocking)**
  - Critical-path failures block release.
- **Tier 2 — Supported with caveats**
  - Critical-path failures require approved exception before release.
- **Tier 3 — Best effort**
  - Not release-blocking by default; triaged by impact.

### 1.2 Version policy terms

- **Latest stable**: current public stable version at test time.
- **Previous stable major**: immediate prior major version.
- **Mobile OS support window**: current + previous major iOS/Android where relevant to browser support.

---

## 2) Browser/version/device matrix

## 2.1 Release matrix (required)

| Browser | Channel/Version | Platform | Device class | Tier | Release requirement |
|---|---|---|---|---|---|
| Chrome | Latest stable + previous major | Windows/macOS/Linux | Desktop | Tier 1 | Must pass all critical paths |
| Chrome (Android) | Latest stable | Android (current + previous major) | Mobile | Tier 1 | Must pass all critical paths |
| Safari | Latest stable + previous major | macOS | Desktop | Tier 1 | Must pass all critical paths |
| Safari (iOS) | Safari on iOS current + previous major | iPhone Safari | Mobile | Tier 1 | Must pass all critical paths |
| Firefox | Latest stable + previous major | Windows/macOS/Linux | Desktop | Tier 1 | Must pass all critical paths |
| Firefox (Android) | Latest stable | Android | Mobile | Tier 2 | Critical failures require approved exception |
| Edge (Chromium) | Latest stable + previous major | Windows/macOS | Desktop | Tier 2 | Critical failures require approved exception |
| In-app WebView | OEM/current only where measurable | iOS/Android | Mobile | Tier 3 | Monitor + backlog unless high impact |

### 2.2 Device-profile minimums

Per release cycle, execute at least:
- **Desktop**
  - 1366×768 standard DPI
  - 1920×1080 high DPI (retina-equivalent)
- **Mobile**
  - Small: ~360×780
  - Medium: ~390×844
  - Large: ~430×932
- **Tablet sanity** (non-blocking unless explicitly promoted)
  - iPad class viewport (~820×1180) on Safari and one Chromium profile

### 2.3 Environment fidelity

- Tier 1 runs must include at least one real-device or equivalent high-fidelity cloud device for:
  - iOS Safari,
  - Android Chrome,
  - desktop WebKit/Chromium coverage.
- Wallet and signing flows require manual-assisted validation on Safari+iOS and one Chromium mobile profile.

---

## 3) Must-pass critical paths (release gates)

Critical paths are mandatory on all Tier 1 rows.

## 3.1 Global critical paths

1. **App entry + routing**
   - `futarchy.ai` loads and routes into Townhall/FAO/Markets.
2. **Authentication/session continuity**
   - Login/session survives app-to-app navigation and refresh.
3. **Wallet connect lifecycle**
   - Connect, account/network detect, disconnect, reconnect.
4. **Core read path**
   - Lists/details render correctly without blocking errors.
5. **Core write path initiation**
   - User can reach create/submit/trade preflight + confirmation entry point.

## 3.2 Domain critical paths

- **Townhall**
  - Proposal list → proposal detail → create/edit proposal entry.
- **FAO**
  - Treasury/dashboard load → key panel interactions update state.
- **Markets**
  - Market list → market detail → trade preflight → submit entry path.

## 3.3 Cross-cutting safety-critical checks

- Risk/legal disclosures appear at required decision points.
- Degraded/stale-state banners render correctly and do not hide safe actions.
- No silent failures on permission prompts or signature rejection states.

## 3.4 Gate behavior by tier

- **Tier 1**: any critical-path fail = release blocker.
- **Tier 2**: fail allowed only with approved, unexpired exception.
- **Tier 3**: track and prioritize; block only for severe user, security, or compliance impact.

---

## 4) Execution cadence

- **PR gate**: smoke subset on Chromium + WebKit baseline.
- **Nightly**: full Tier 1 critical-path matrix.
- **Pre-release**: full Tier 1 + targeted Tier 2 runs.
- **Post-release (24h/72h checks)**: verify top user-agent cohorts and regression signals.

Automation first, with manual-assisted checks for wallet prompts, iOS Safari gestures, and browser-native permission UX.

---

## 5) Known exception governance process

## 5.1 Exception record (required fields)

Each exception must include:
- Exception ID,
- affected browser/version/device row,
- impacted critical path(s),
- impact severity + user segment affected,
- mitigation/workaround,
- owner (engineering) + owner (product/QA),
- target fix milestone,
- expiry date.

## 5.2 Approval policy

Minimum approvals:
- QA/domain owner,
- engineering owner,
- product owner.

Additional required approval:
- security/compliance reviewer when issue touches transaction safety, disclosures, or jurisdictional constraints.

## 5.3 Governance rules

- No perpetual exceptions (expiry mandatory).
- Expired exception auto-reverts to release blocker.
- Renewal requires fresh justification + new expiry.
- Multiple renewals on same path trigger escalation in release-readiness review.

## 5.4 User mitigation expectations

For user-impacting exceptions:
- provide explicit fallback guidance in-product where feasible,
- avoid silent no-op behavior,
- publish support path/recovery steps in release notes or help surface.

---

## 6) Reporting and auditability

Track per release:
- pass rate by matrix row,
- Tier 1 critical-path fail count,
- active exceptions by age/owner,
- renewal rate and expired-exception count,
- browser-specific conversion/error deltas.

Alert on:
- any Tier 1 post-release critical-path regression,
- sharp error spikes on Safari iOS or Chrome Android,
- exception backlog growth above governance threshold.

---

## 7) Acceptance mapping (T724)

- **Browser/version/device matrix**
  - Defined in Section 2 (rows, versions, platforms, device classes, tiers).
- **Must-pass critical paths**
  - Defined in Section 3 (global + domain + safety-critical checks and gate rules).
- **Known exception governance process**
  - Defined in Section 5 (record schema, approvals, expiry/renewal policy, mitigations).
