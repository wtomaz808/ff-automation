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
