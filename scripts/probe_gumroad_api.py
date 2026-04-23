"""Try direct form submit + check for captcha + extract API token."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "browser_profiles", "gumroad")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        PROFILE, headless=False, channel="chromium",
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    requests_log = []
    page.on("request", lambda r: requests_log.append(f"{r.method} {r.url[:100]}"))

    # ── CHECK 1: Extract API token via settings ────────────────────
    page.goto("https://gumroad.com/settings/advanced", timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    token_info = page.evaluate("""() => {
        // Try to find API token in page
        const inputs = document.querySelectorAll('input[type="text"], input[type="password"]');
        const tokenVals = Array.from(inputs).map(i => ({
            id: i.id, value: i.value.substring(0, 30), placeholder: i.placeholder
        }));

        // Check localStorage/sessionStorage
        const localKeys = Object.keys(localStorage).filter(k =>
            k.toLowerCase().includes('token') || k.toLowerCase().includes('auth'));
        const localVals = localKeys.map(k => ({key: k, val: localStorage.getItem(k)?.substring(0, 50)}));

        // Check meta tags
        const metas = Array.from(document.querySelectorAll('meta')).map(m => ({
            name: m.name, content: m.content?.substring(0, 50)
        }));

        // Check window.__INERTIA__ or similar
        const inertia = typeof window.__inertia_page !== 'undefined' ? 'yes' : 'no';
        const page = window.__inertia_page ? JSON.stringify(window.__inertia_page).substring(0, 200) : 'none';
        return {inputs: tokenVals, localKeys: localVals, inertia, page};
    }""")
    print(f"Settings page token info: {json.dumps(token_info, indent=2)[:600]}")

    # ── CHECK 2: Try the API directly ─────────────────────────────
    # Gumroad uses Inertia.js - check for CSRF token / session
    csrf_info = page.evaluate("""() => {
        const csrf = document.querySelector('meta[name="csrf-token"]');
        const xsrf = document.querySelector('meta[name="x-csrf-token"]');
        // Try Inertia shared data
        const scripts = document.querySelectorAll('script');
        for (const s of scripts) {
            if (s.textContent.includes('sharedData') || s.textContent.includes('initialPage')) {
                return {found: true, snippet: s.textContent.substring(0, 500)};
            }
        }
        return {csrf: csrf?.content, xsrf: xsrf?.content};
    }""")
    print(f"\nCSRF/Inertia: {json.dumps(csrf_info, indent=2)[:300]}")

    # ── CHECK 3: Try requestSubmit() on the /products/new form ────
    page.goto("https://gumroad.com/products/new", timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    # Fill inputs
    page.locator("input[placeholder='Name of product']").first.press_sequentially(
        "API TEST DELETE ME", delay=20)
    page.locator("input[placeholder='Price your product']").first.press_sequentially(
        "4.99", delay=20)
    time.sleep(0.5)

    requests_log.clear()
    result = page.evaluate("""() => {
        const form = document.querySelector('form');
        if (!form) return {error: 'no form found'};
        try {
            form.requestSubmit();
            return {submitted: true};
        } catch(e) {
            return {error: e.message};
        }
    }""")
    print(f"\nrequestSubmit result: {result}")
    time.sleep(3)
    print(f"Network requests after requestSubmit: {requests_log[:5]}")
    print(f"URL after requestSubmit: {page.url}")

    # ── CHECK 4: Check for Turnstile/CAPTCHA ──────────────────────
    captcha = page.evaluate("""() => {
        // Check for Cloudflare Turnstile
        const turnstile = document.querySelector('[id*="turnstile"], [class*="turnstile"], iframe[src*="challenges.cloudflare.com"]');
        // Check for reCAPTCHA
        const recaptcha = document.querySelector('.g-recaptcha, [data-sitekey], iframe[src*="recaptcha"]');
        // Check for hCaptcha
        const hcaptcha = document.querySelector('[data-hcaptcha-widget-id], iframe[src*="hcaptcha"]');
        return {
            turnstile: turnstile ? turnstile.outerHTML.substring(0, 100) : null,
            recaptcha: recaptcha ? recaptcha.outerHTML.substring(0, 100) : null,
            hcaptcha: hcaptcha ? hcaptcha.outerHTML.substring(0, 100) : null,
            frames: Array.from(document.querySelectorAll('iframe')).map(f => f.src.substring(0, 80))
        };
    }""")
    print(f"\nCAPTCHA check: {json.dumps(captcha, indent=2)}")

    # ── CHECK 5: Try Gumroad's JSON API directly ──────────────────
    # Navigate to products page to get auth cookies, then make API call
    page.goto("https://gumroad.com/products", timeout=30000, wait_until="domcontentloaded")
    time.sleep(3)

    # Try the Gumroad v2 API
    api_result = page.evaluate("""async () => {
        try {
            const resp = await fetch('/api/products', {
                method: 'GET',
                headers: {'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest'},
                credentials: 'include'
            });
            return {status: resp.status, ok: resp.ok, url: resp.url};
        } catch(e) {
            return {error: e.message};
        }
    }""")
    print(f"\nGumroad internal API check: {api_result}")

    # Check what internal API Gumroad uses to create products
    create_api = page.evaluate("""async () => {
        try {
            const resp = await fetch('/api/products', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Accept': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                credentials: 'include',
                body: JSON.stringify({
                    name: 'API TEST DELETE ME',
                    price: 499,
                    file_type: 'digital'
                })
            });
            const text = await resp.text();
            return {status: resp.status, text: text.substring(0, 300)};
        } catch(e) {
            return {error: e.message};
        }
    }""")
    print(f"\nGumroad create product API: {create_api}")

    ctx.close()
    print("\nDONE")
