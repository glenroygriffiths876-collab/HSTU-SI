"""Capture the approved public site in a clean, isolated browser context."""
import argparse
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

def capture(base, output):
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"), args=["--no-sandbox"])
        for label, width, height in [("desktop", 1440, 900), ("phone", 390, 844)]:
            context = browser.new_context(viewport={"width": width, "height": height}, service_workers="block", reduced_motion="reduce")
            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((base, "data:", "blob:")) else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_function("document.documentElement.dataset.hstuRefinements930 === 'ready'")
            page.wait_for_function("document.getElementById('refineResearchStatus').textContent.includes('276')")
            page.wait_for_timeout(950)
            page.screenshot(path=str(output / (label + ".jpg")), type="jpeg", quality=76, animations="disabled")
            metrics = page.evaluate("""() => ({
              title: document.title, views: [...document.querySelectorAll('section.view')].map(v=>v.id),
              hero: document.querySelector('.home-hero h1').textContent, tracks: document.querySelectorAll('.hstu-collage-track').length,
              tiles: document.querySelectorAll('.hstu-collage-tile').length, gallery: document.querySelector('#hstuGalleryGrid').children.length,
              manuals: document.querySelectorAll('#manualGrid article.manual-card').length, research: document.querySelector('#refineResearchStatus').textContent,
              objectiveOptions: document.querySelector('#refineResearchObjective').options.length,
              services: document.querySelector('#locationCount').textContent, width: document.documentElement.scrollWidth,
              palette: [...document.querySelectorAll('.hstu-purpose-cta-930 button')].map(el=>getComputedStyle(el).backgroundColor),
              canonical: document.querySelector('link[rel=canonical]').href, attribution: !!document.querySelector('a[href*="beginningconcepts.org"]'),
              headings: [...document.querySelectorAll('section.view')].map(el=>el.querySelector('h1')?.textContent)
            })""")
            assert len(metrics["views"]) == 8 and metrics["gallery"] == 51 and metrics["manuals"] == 18
            assert metrics["objectiveOptions"] == 16 and metrics["width"] <= width
            page.goto(base + "#gallery")
            for name, count in (("HIV", 21), ("STI", 5), ("TB", 1), ("PrEP", 2), ("All", 51)):
                page.locator('#hstuGalleryFilters button[data-gallery-filter="' + name + '"]').click()
                assert page.locator("#hstuGalleryGrid > :visible").count() == count, (label, name, count)
            results[label] = dict(metrics, page_errors=errors)
            context.close()
        browser.close()
    (output / "observed.json").write_text(json.dumps(results, indent=2) + "\n")
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    capture(args.base, args.output)
