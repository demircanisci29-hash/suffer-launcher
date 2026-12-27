# Accounts

## Offline accounts
Name only (3–16 letters/digits/underscore). The UUID is derived like a server in offline mode does (`OfflinePlayer:<name>`).
They are labelled **Offline** everywhere and are **not** verified by Microsoft/Mojang: no online-mode servers, no skin/cape.

## Microsoft accounts (official flow)
OAuth 2.0 **device-code flow** → Xbox Live → XSTS → Minecraft Services → profile. A *public client*: there is **no client secret**
anywhere in the app. What you must provide is the launcher's own **Application (client) ID** (public, not secret):

1. Azure Portal → *App registrations* → *New registration*. Supported account types: **personal Microsoft accounts**. No redirect URI.
2. *Authentication* → **Allow public client flows = Yes**.
3. **Ask Mojang to approve the Application (client) ID** (https://aka.ms/mce-reviewappid). Until it is approved, Minecraft Services
   answers `Invalid app registration` (the launcher explains this in its error message).
4. Give the ID to the launcher: Accounts page → *Microsoft* (it asks once), or set `SUFFER_MS_CLIENT_ID`, or `ms_client_id` in settings.json.

Scope used: `XboxLive.signin offline_access`. Minecraft tokens last ~24 h and are renewed silently using the refresh token
(which rotates on every use); if it is revoked/expired the account shows **sign in again**.

## Where secrets live
| Data | Location |
|---|---|
| names, uuids, flags | `~/.suffer_launcher/accounts.json` (no tokens – tested) |
| refresh token, Minecraft token | Windows: encrypted with DPAPI (`secrets.dat`, readable only by your Windows user) · macOS/Linux: OS keychain if the `keyring` package is installed · otherwise **memory only** (sign in again after restart) |
| passwords | never requested, never stored (you sign in on Microsoft's own page) |
Tokens are registered with the log redactor: they are masked in the launcher log, the game console and command logging.
Tokens are never sent to Suffer Cloud (phase 7).

## Errors you may see
`Invalid app registration` → app id not approved by Mojang · `no Xbox profile` (XSTS 2148916233) · `country` (…235) ·
`adult verification` (…236/7) · `child account` (…238 – needs a Microsoft family) · `does not own Minecraft` (profile 404).
