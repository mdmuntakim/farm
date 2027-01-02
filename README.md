# Randomized Browser QA — US localization

This project performs a small number of randomized browser interactions against a website you own or are authorized to test. It clicks only visible elements explicitly opted in with `data-qa-safe-click="true"`; it is not an ad-view or impression generator.

## US runner and location verification

The GitHub Actions workflow uses `ubuntu-24.04` (pinned because Playwright 1.56.0 does not support ubuntu26.04-x64), then checks the runner's actual public egress IP using an IP-geolocation endpoint. The job **fails closed** unless the egress IP reports country code `US`. The workflow logs the detected country, region, city, and timezone (not the public IP).

Important: GitHub's standard hosted runner does not let a workflow select a specific physical US region. This guard verifies US public egress before the browser starts; it does not prove the VM's precise physical datacenter. If you need a guaranteed US-hosted VM/region rather than US egress, configure a self-hosted runner physically in the US or an eligible GitHub larger-runner pool in a US region, then change `runs-on` to that runner's group/labels. Larger runners are plan/organization dependent.

The location check depends on `ipapi.co` being reachable and accurate. If the service is unavailable or does not return `US`, the job stops rather than continuing without verification.

## US browser localization

The browser context uses:

- Locale and language: `en-US` / `Accept-Language: en-US,en;q=0.9`
- Browser timezone: `America/New_York`
- QA currency hint: `USD` via `window.__QA_TEST_SETTINGS__`

Currency is website-specific; browsers do not have a universal currency preference API. Your staging site can read `window.__QA_TEST_SETTINGS__.currency` in its test build, or configure its own currency preference to USD. This does not spoof the runner's IP or change its actual location.

## Safe-click requirement

Only visible controls explicitly marked by your test page are eligible:

```html
<button data-qa-safe-click="true">Open test panel</button>
<a data-qa-safe-click="true" href="/test/next">Next test page</a>
```

It chooses a random eligible element and a random point inside that element. Links to other origins are blocked; same-origin navigation is allowed. It waits for document loading and a short network-idle window after each interaction.

Do not mark ads, sponsored content, purchase/checkout controls, account actions, or other monetized/sensitive controls as QA-safe.

## Configure and run

Edit `config.json` and replace `website_url` with your authorized staging/test URL. Defaults are 2–3 randomized interactions over up to 350 minutes.

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
python verify_us_runner.py  # Run only from a US-egress environment
python bot.py
```

The workflow runs every six hours and can also be started manually. Scheduled jobs can start later than their cron time.

## Adaptive QA growth (not traffic growth)

Each run performs a passive QA-check budget that starts randomly between 40 and 60. At the end of a run, it randomly selects a factor from 1.50x to 2.00x and calculates the next run's passive-check target (rounded to a whole check, capped at 10,000). For example, 50 × 1.70 = 85, then 85 × 1.50 = 128. The checks inspect page readiness, same-origin status, browser locale, timezone, and the USD QA hint. They do not navigate, reload, click, or create visits/impressions. The existing 2–3 safe interactions remain unchanged.

The workflow restores and saves `state.json` through GitHub Actions cache so the target and growth history carry across scheduled runs. The artifact is also uploaded for inspection. GitHub cache eviction is possible; if state is missing, the target safely restarts at a random value from 40 to 60.

## State

`state.json` records completed runs, successful safe clicks, page visits, passive QA checks, the last growth factor, and the next passive-check target. Each workflow run uploads this file as an artifact.

## Live run logging

The Actions console streams timestamped events while the job runs: run start, initial page load, each main-frame page visit, HTTP error responses, failed requests, safe-click outcomes, and a final summary. The workflow also uploads `qa-live.log` and `state.json` as artifacts. A “page visit” here means a real main-frame navigation during authorized QA; it is not an advertising impression metric.

The 1.5x–2.0x multiplier applies only to passive QA-check coverage. It never multiplies visits, clicks, ad impressions, or monetized traffic.


## Safety boundary: analytics and CPM

This workflow is for non-monetized QA only. It must not click ads, manufacture
impressions, inflate visits, or attempt to create CPM/revenue events through
click handlers. CPM is an analytics metric calculated from legitimate ad
impressions and revenue; validate its formula with synthetic test fixtures or
your ad platform's test mode, not automated production traffic. The adaptive
1.5x–2.0x growth applies only to passive QA assertions and is capped at 10,000.

## Publisher-reported ad metrics (optional)

See [`ad_reporting/README.md`](ad_reporting/README.md) for a provider-neutral CSV importer and local dashboard. It calculates CPM only from actual publisher-exported impressions and revenue. It never treats page visits, automated QA runs, or clicks as ad impressions. The dashboard reads a locally selected report file; do not publish earnings JSON publicly.

The ad-reporting folder is an optional utility, not a live ad integration. The uploaded ZIP does not contain the `auto-rate-hub` website source. The public website repository currently appears to have Monetag tags configured; that configuration alone does not confirm account approval or actual served impressions. See the publisher dashboard for authoritative status.


## Interpreting request failures and Monetag checks

The runner now reports the distinct QA assertion counts, failed network requests, and the Monetag zone IDs present in the loaded page's script tags. A detected script tag is only a configuration check; it is not evidence of an ad response, impression, or revenue. Never use this QA runner against the live monetized site to create ad activity. Use an ad-free staging build for automated QA and let genuine human visitors generate eligible ad opportunities.

A `net::ERR_FAILED` for `https://api.binance.com/api/v3/klines` is generated by the website's market-data integration, not by this QA script. This ZIP does not include the website's JavaScript source (for example, its chart/data-fetch module), so it cannot safely implement a retry, alternate endpoint, or cached-data fallback for that request. The website source must be updated to catch fetch errors, show a clear unavailable state, and use a documented fallback only if one is available.
