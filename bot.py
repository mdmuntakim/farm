"""Randomized browser QA for explicitly opted-in, non-monetized test controls.

The script never clicks arbitrary page content. A target must be marked
[data-qa-safe-click="true"]. Links are restricted to the configured origin.
"""
import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).parent
CONFIG_PATH = ROOT / "config.json"
STATE_PATH = ROOT / "state.json"
LOG_PATH = ROOT / "qa-live.log"


def log(message):
    line = f"[{utc_now()}] {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def load_json(path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_state(state):
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def run():
    cfg = load_json(CONFIG_PATH, {})
    url = cfg.get("website_url", "")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Set config.json website_url to an authorized staging/test URL")

    run_minutes = min(350, max(1, int(cfg.get("run_minutes", 350))))
    clicks_min = max(1, int(cfg.get("clicks_min", 2)))
    clicks_max = max(clicks_min, int(cfg.get("clicks_max", 3)))
    timeout_ms = max(3000, int(cfg.get("navigation_timeout_ms", 20000)))
    click_count = random.randint(clicks_min, clicks_max)
    duration = run_minutes * 60
    start = time.monotonic()
    deadlines = sorted(random.uniform(0, duration) for _ in range(click_count))
    origin = f"{parsed.scheme}://{parsed.netloc}"

    state = load_json(STATE_PATH, {"completed_runs": 0, "total_safe_clicks": 0, "page_visits": 0})
    run_visits = 0
    run_clicks = 0
    run_errors = 0
    run_qa_checks = 0
    failed_requests = []
    qa_check_counts = {name: {"passed": 0, "failed": 0} for name in ["document-ready", "same-origin", "locale", "timezone", "currency-hint"]}
    # Growth applies to passive QA assertions, never to page visits or clicks.
    state.setdefault(
        "qa_coverage_target",
        random.randint(
            max(40, int(cfg.get("qa_checks_min", 40))),
            min(60, int(cfg.get("qa_checks_max", 60))),
        ),
    )
    coverage_target = max(1, min(10000, int(state["qa_coverage_target"])))
    LOG_PATH.write_text("", encoding="utf-8")
    log(f"RUN START: {click_count} randomized safe interactions planned over {run_minutes} minutes")
    log(f"ADAPTIVE QA COVERAGE: {coverage_target} passive checks planned; this target does not represent visits or impressions")
    log('Eligible controls must explicitly carry [data-qa-safe-click="true"].')

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1365, "height": 768},
            locale=cfg.get("locale", "en-US"),
            timezone_id=cfg.get("timezone", "America/New_York"),
            extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        page = context.new_page()

        def on_frame_navigated(frame):
            nonlocal run_visits
            if frame == page.main_frame:
                run_visits += 1
                state["page_visits"] = int(state.get("page_visits", 0)) + 1
                state["last_url"] = page.url
                save_state(state)
                log(f"PAGE VISIT {run_visits}: {page.url}")

        page.on("framenavigated", on_frame_navigated)
        def on_request_failed(request):
            item = {"method": request.method, "url": request.url, "failure": str(request.failure)}
            failed_requests.append(item)
            log(f"REQUEST FAILED: {request.method} {request.url} :: {request.failure}")
        page.on("requestfailed", on_request_failed)
        page.on("response", lambda response: log(f"HTTP {response.status}: {response.url}") if response.status >= 400 else None)
        # A site under test may read this explicit QA hint to select USD.
        # Currency is app-specific; browsers do not expose a universal currency setting.
        page.add_init_script("window.__QA_TEST_SETTINGS__ = Object.freeze({locale: 'en-US', currency: 'USD', timeZone: 'America/New_York'});")
        log(
            f"BROWSER SETTINGS: locale={cfg.get('locale', 'en-US')}; "
            f"timezone={cfg.get('timezone', 'America/New_York')}; "
            f"QA currency hint={cfg.get('currency', 'USD')}"
        )
        page.set_default_timeout(timeout_ms)
        log(f"INITIAL NAVIGATION: {url}")
        page.goto(url, wait_until="domcontentloaded")
        log(f"INITIAL PAGE READY: {page.url}")
        # Presence check only: this does not prove that an ad was served or counted.
        monetag_zones = page.locator('script[src*="quge5.com/88/tag.min.js"]').evaluate_all(
            "els => els.map(el => el.getAttribute('data-zone')).filter(Boolean)"
        )
        log(f"MONETAG TAG AUDIT: detected_zone_ids={sorted(set(monetag_zones))}; served_impressions_not_verified")

        # Run a growing budget of passive, non-navigating QA assertions. These
        # checks inspect browser/page state only; they do not click or reload.
        check_names = ["document-ready", "same-origin", "locale", "timezone", "currency-hint"]
        for check_index in range(coverage_target):
            try:
                snapshot = page.evaluate("""() => ({
                    ready: document.readyState,
                    origin: location.origin,
                    language: navigator.language,
                    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                    currency: window.__QA_TEST_SETTINGS__?.currency
                })""")
                checks = {
                    "document-ready": snapshot.get("ready") in ("interactive", "complete"),
                    "same-origin": snapshot.get("origin") == origin,
                    "locale": snapshot.get("language") == cfg.get("locale", "en-US"),
                    "timezone": snapshot.get("timezone") == cfg.get("timezone", "America/New_York"),
                    "currency-hint": snapshot.get("currency") == cfg.get("currency", "USD"),
                }
                selected = check_names[check_index % len(check_names)]
                passed = bool(checks[selected])
                run_qa_checks += 1
                qa_check_counts[selected]["passed" if passed else "failed"] += 1
                if not passed:
                    run_errors += 1
                    log(f"QA CHECK {check_index + 1}/{coverage_target}: FAIL {selected}; observed={snapshot}")
                elif check_index < 5 or (check_index + 1) % 25 == 0 or check_index + 1 == coverage_target:
                    log(f"QA CHECK {check_index + 1}/{coverage_target}: PASS {selected}")
            except Exception as exc:
                run_errors += 1
                log(f"QA CHECK {check_index + 1}/{coverage_target}: ERROR {type(exc).__name__}: {exc}")

        # Prevent opted-in links from taking the test outside the configured origin.
        def guard_navigation(route):
            request_url = route.request.url
            if request_url.startswith(origin + "/") or request_url == origin or request_url.startswith(origin + "?") or request_url.startswith(origin + "#") or request_url.startswith("data:") or request_url.startswith("blob:"):
                route.continue_()
            else:
                route.abort()
        page.route("**/*", guard_navigation)

        for index, offset in enumerate(deadlines, 1):
            remaining = start + offset - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            if page.is_closed():
                break
            try:
                # Choose a random viewport point, then proceed only if it lands
                # on an explicitly opted-in QA control. Never click arbitrary content.
                candidates = page.locator('[data-qa-safe-click="true"]:visible')
                total = candidates.count()
                if total == 0:
                    log(f"INTERACTION {index}/{click_count}: skipped; no opted-in QA controls")
                    continue

                chosen = candidates.nth(random.randrange(total))
                box = chosen.bounding_box()
                if not box or box["width"] < 2 or box["height"] < 2:
                    log(f"INTERACTION {index}/{click_count}: skipped; control not interactable")
                    continue

                x = random.uniform(box["x"] + 1, box["x"] + box["width"] - 1)
                y = random.uniform(box["y"] + 1, box["y"] + box["height"] - 1)
                href = chosen.get_attribute("href")
                if href:
                    target = urlparse(href)
                    if target.netloc and f"{target.scheme or parsed.scheme}://{target.netloc}" != origin:
                        log(f"INTERACTION {index}/{click_count}: skipped; external link")
                        continue

                old_url = page.url
                page.mouse.click(x, y)
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
                except PlaywrightTimeoutError:
                    # SPA updates may not trigger a full navigation.
                    pass
                try:
                    page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 5000))
                except PlaywrightTimeoutError:
                    pass

                run_clicks += 1
                state["total_safe_clicks"] = int(state.get("total_safe_clicks", 0)) + 1
                state["last_interaction_utc"] = utc_now()
                state["last_url"] = page.url
                save_state(state)
                log(f"INTERACTION {index}/{click_count}: safe click completed; navigated={page.url != old_url}; current_url={page.url}")
            except Exception as exc:
                run_errors += 1
                log(f"INTERACTION {index}/{click_count}: safely skipped after error: {type(exc).__name__}: {exc}")

        browser.close()

    state["completed_runs"] = int(state.get("completed_runs", 0)) + 1
    state["last_run_finished_utc"] = utc_now()
    state["last_qa_checks"] = run_qa_checks
    state["total_qa_checks"] = int(state.get("total_qa_checks", 0)) + run_qa_checks
    # Select the next run's growth factor uniformly from [1.5, 2.0].
    growth_factor = round(random.uniform(1.5, 2.0), 2)
    next_target = min(10000, max(1, round(coverage_target * growth_factor)))
    state["last_growth_factor"] = growth_factor
    state["qa_coverage_target"] = next_target
    save_state(state)
    log(f"ADAPTIVE QA GROWTH: factor={growth_factor:.2f}x; next_run_passive_check_target={next_target}")
    log("QA CHECK BREAKDOWN: " + "; ".join(
        f"{name}={counts['passed']} passed/{counts['failed']} failed"
        for name, counts in qa_check_counts.items()
    ))
    if failed_requests:
        binance_failures = [item for item in failed_requests if "api.binance.com" in item["url"]]
        log(f"NETWORK DIAGNOSTICS: failed_requests={len(failed_requests)}; binance_api_failures={len(binance_failures)}")
        if binance_failures:
            log("BINANCE NOTE: This QA runner can report the failed request, but the site's market-data fetch/fallback code is not included in this project ZIP.")
    log(
        f"RUN SUMMARY: page_visits={run_visits}; safe_clicks={run_clicks}; "
        f"qa_checks={run_qa_checks}; total_qa_checks={state.get('total_qa_checks', 0)}; errors={run_errors}; lifetime_page_visits={state.get('page_visits', 0)}; "
        f"lifetime_safe_clicks={state.get('total_safe_clicks', 0)}; "
        f"completed_runs={state['completed_runs']}"
    )
    log("RUN FINISHED: state saved")


if __name__ == "__main__":
    run()
