# Azure Deployment Notes

## Branching strategy
- `main` - stable, fully local version (Phase 0 draft assistant + Phase 1 CBS scraper +
  mock draft + branding). No Azure dependency. Always kept working as a fallback.
- `azure_deploy` - adds the Azure OpenAI RAG chat feature (local app + cloud AI backend).
  Safer/smaller scope; a fallback if the full cloud migration isn't ready in time.
- `azure_full` - full migration attempt: containerize the entire app (web UI, chat, and the
  CBS scraper/auto-sync) into Azure Container Apps. Higher risk/complexity - see below.

## Azure Government resources (subscription: DEV, tenant 5af05be5-b9df-43d4-8897-ec17d3118935)
- Resource group: `rg-FF-automation` (usgovvirginia)
- Azure OpenAI: `ff-automation-openai` (kind=OpenAI, sku=S0)
  - Endpoint: `https://ff-automation-openai.openai.azure.us/`
  - Deployment: `gpt-4.1-mini` (model v2025-04-14, sku Standard, capacity 10)
- **Auth is key-less**: no API keys anywhere. The signed-in user was granted the
  "Cognitive Services OpenAI User" RBAC role scoped to the OpenAI resource; the app uses
  `azure.identity.AzureCliCredential` + `get_bearer_token_provider` with scope
  `https://cognitiveservices.azure.us/.default` (note the **.azure.us** Gov domain, not the
  commercial `.azure.com` scope). Once containerized, swap `AzureCliCredential` for the
  container's **managed identity** with the same RBAC role.

## CLI setup used
```powershell
az cloud set --name AzureUSGovernment
az login --tenant 5af05be5-b9df-43d4-8897-ec17d3118935 --use-device-code
az account set --subscription 6dca77a5-4af1-4f7a-a47d-86ccca965104
```
Note: this is separate from the VS Code "azure-extensions" auth context (commercial cloud,
different account) - the two auth systems don't share sign-in state.

## Known risks for full containerization (`azure_full`)
1. **No Edge browser in standard Linux containers.** `cbs/client.py` specifically uses a
   real Microsoft Edge binary (`channel="msedge"`) because CBS's CAPTCHA is far more
   aggressive against bare Chromium. A container image needs Edge for Linux installed, which
   is nonstandard and untested here.
2. **Authenticated session portability.** The CBS login session lives in a local Edge
   profile directory created via manual, interactive login (CAPTCHA can't be solved
   headlessly). Moving this into a container means shipping that profile data and hoping it
   still authenticates in a different runtime environment - unverified.
3. **Draft state persistence.** `data/draft_state.json` is a local file. Container Apps
   instances are ephemeral - this needs to move to a persistent store (Azure Files mount,
   Table Storage, or similar) or state is lost on restart/scale events.
4. **Cost/quota**: Azure OpenAI Gov Cloud model availability is more limited than commercial
   (only gpt-4o/4.1/4.1-mini/5.1 were available at provisioning time in usgovvirginia).

## Container Apps deployment - DONE (`azure_full`, 2026-08-30)
Web UI + RAG chat successfully deployed to Azure Container Apps. **CBS auto-sync/scraping
was intentionally left out of this deployment** (see risks above) - the container serves
the draft assistant, mock draft, and chat features only; CBS features remain local-only.

Resources added in `rg-FF-automation`:
- ACR: `ffautomationacr` (admin disabled; pulls use the container's managed identity)
- Storage account `ffautomationst` + file share `appdata`, registered with the Container
  Apps environment as `appdata-storage`, mounted at `/app/data` for persistent draft state.
- Container Apps environment: `ff-automation-env`
- Container App: `ff-automation-app`, public URL:
  `https://ff-automation-app.greenwave-b455ee05.usgovvirginia.azurecontainerapps.us/`
- System-assigned managed identity granted "Cognitive Services OpenAI User" (on the OpenAI
  resource) and "AcrPull" (on the ACR) - no secrets/API keys anywhere in the deployment.

Build/deploy gotchas hit and fixed:
- **`python:3.12-slim`'s Debian "trixie" base broke `playwright install --with-deps`**
  (font package names like `ttf-ubuntu-font-family`/`ttf-unifont` don't exist for trixie;
  Playwright's OS detection fell back to an unsupported ubuntu20.04 profile). Fixed by
  switching the Dockerfile to `mcr.microsoft.com/playwright/python:v1.49.0-noble`, which
  ships Python + all browser OS deps pre-installed and matched. Pinned `playwright==1.49.0`
  in requirements.txt to match the image tag exactly (avoid any browser-revision skew from
  patch-version mismatches).
- **`az acr build`'s source packaging does NOT respect `.dockerignore`/`.gitignore`** for
  what gets tarred/uploaded - it only excludes `.git`, `.gitignore`, and `.venv` by default.
  A local `data/edge_profile/` (586MB Edge browser profile) made the upload extremely slow
  until it was temporarily moved out of the repo root before running `az acr build`, then
  moved back afterward. If this bites again: check for any large git-ignored directories at
  the repo root before running ACR builds.
- **Azure Gov Cloud ACR domain (`.azurecr.us`) isn't recognized by the `containerapp`
  CLI extension's "is this ACR" detection**, which is presumably hardcoded for the
  commercial `.azurecr.io` suffix. `az containerapp create --registry-server ... --system-assigned`
  (no explicit username/password) fails with "Usage error: --registry-server,
  --registry-password and --registry-username are required together if not using Azure
  Container Registry" even though it IS an ACR. Workaround: temporarily enable ACR admin
  (`az acr update --admin-enabled true`), create the app with those admin credentials, then
  immediately switch to identity-based pull with `az containerapp registry set --identity
  system` and disable ACR admin again (`--admin-enabled false`). End state has zero
  standing admin credentials.
- Adding a persistent Azure Files volume mount isn't fully exposed via simple `create`/`update`
  flags in this preview CLI extension - had to `az containerapp show -o yaml`, hand-edit in
  a `volumes:` block + `volumeMounts:` on the container, then `az containerapp update --yaml`
  the whole file back. Azure CLI didn't complain about the extra read-only fields
  (`id`, `systemData`, `outboundIpAddresses`, etc.) left in the exported YAML.
- `core/chat.py` was switched from `AzureCliCredential` to `DefaultAzureCredential` (still
  with `authority=AzureAuthorityHosts.AZURE_GOVERNMENT`) specifically so the exact same code
  works unchanged both locally (falls back to the `az login` session) and in the container
  (picks up the system-assigned managed identity) - verified working in both environments.
- `cbs/client.py` now tries `channel="msedge"` first and falls back to bundled Chromium on
  any exception (e.g. no Edge binary in a container), reusing the same profile directory -
  written defensively for a future attempt at containerizing CBS features, NOT yet verified
  end-to-end (no Edge-authenticated profile has been tested via the Chromium fallback path).

## Local dev environment gotchas
- **uvicorn runs without `--reload`.** Editing any `core/*.py` file has no effect on an
  already-running server - it must be killed and restarted. Restart, THEN call `/api/reset`
  if league/scoring config changed (reset re-fetches ADP data; a bare restart just reloads
  the existing `data/draft_state.json` from disk).
- **Microsoft Defender for Endpoint (MDE) actively scans even localhost-bound ports** on
  managed Windows devices with real exploit-probe payloads (Struts2 paths, JNDI/Log4Shell-
  style `${jndi:dns://...}` strings tagged `MDEDiscovery...`, etc.). Seeing these in uvicorn
  logs is expected corporate endpoint security behavior, not a real attack - just confirm
  the app returns 404/405 to them.
- **Orphaned Edge automation processes.** Each `CBSClient` call launches a persistent Edge
  context; processes can leak if a call errors mid-flight. To clean up safely without
  touching the user's real Edge browsing session, filter by the automation profile path,
  not just process name:
  ```powershell
  Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" |
    Where-Object { $_.CommandLine -like "*edge_profile*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  ```
