# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.62.0"]
# ///
"""Qualify the offline Journey and, on request, one real local browser execution."""

from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright


def visit(page: Page, url: str) -> None:
    page.goto(url)
    expect(page.locator("html")).to_have_attribute("data-ready", "true")
    expect(page.locator("#map")).to_be_visible()
    expect(page.locator("#quick-check")).to_have_text("Verified")


def exercise(page: Page) -> None:
    """Exercise the reference in a browser, including the six previously wrong maxima."""
    page.set_default_timeout(6000)
    step = page.locator("#step")
    step.focus()
    page.keyboard.press("ArrowRight")
    expect(step).to_have_value("1")
    page.locator("#step").press("Home")
    page.locator("#next-stop").click()
    expect(step).to_have_value("8")
    data = page.locator("#homeward-data").evaluate(
        "node => JSON.parse(node.textContent).steps"
    )
    page.locator("#why summary").click()
    for source in ("prior", "posterior"):
        page.locator(f"input[value={source}] + span").click()
        readings = page.evaluate(
            """() => Array.from({length: Number(document.querySelector('#step').max)+1}, (_, i) => {
              const slider = document.querySelector('#step');
              slider.value=i;
              slider.dispatchEvent(new Event('input'));
              return ['#ro-kv','#ro-why','#ro-live'].map(id=>document.querySelector(id).textContent);
            })"""
        )
        for t, (position, explanation, live) in enumerate(readings):
            values = data[source][t]
            expected = values.index(max(values))
            assert f"cell {expected}," in position, (source, t, position)
            assert f"Step {t}." in live
            terms = data["policies"][t]
            low = min(p["efe"] for p in terms)
            choices = " and ".join(
                name
                for name, scores in zip(
                    ("hold", "downstream", "upstream", "turn"), terms, strict=True
                )
                if scores["efe"] == low
            )
            assert f"energy is {choices} (" in explanation, (t, explanation)
    page.locator("#jump").select_option("26")
    expect(page.locator("#stop-body")).to_contain_text("14.6%")
    page.locator("#truth").uncheck()
    expect(page.locator("#ro-live")).not_to_contain_text("Fish at")
    page.locator("#predict").select_option("25")
    page.locator("#truth").check()
    expect(page.locator("#cone-note")).to_contain_text("Correct.")
    page.locator("#play").click()
    expect(step).not_to_have_value("26")
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_attribute("data-playing", "false")
    page.locator("#step").press("Home")
    page.locator("#why summary").click()
    for width, height in (
        (320, 640),
        (390, 844),
        (768, 1024),
        (1024, 768),
        (1440, 920),
    ):
        page.set_viewport_size(dict(width=width, height=height))
        for tab in ("Journey", "Compare", "Experiment", "Evidence"):
            page.locator(".masthead nav").get_by_text(tab, exact=True).click()
            expect(page.locator(".masthead [aria-current=page]")).to_have_text(tab)
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (width, tab)
            if tab == "Journey":
                assert page.locator("#map-svg").bounding_box()["y"] < height
                assert page.locator("#play").bounding_box()["y"] < height
            if tab == "Compare":
                assert page.locator("#left option").count() == 33
                page.locator("#compare-step").press("End")
                expect(page.locator("#compare-out")).to_contain_text("47")
                page.locator("#swap").click()
    page.locator("#charts").press("End")
    expect(step).to_have_value("47")
    page.locator("#matrix-inspector button").last.click()
    expect(page.locator("#matrix-inspector pre")).not_to_be_empty()
    page.locator(".masthead nav").get_by_text("Experiment").click()
    page.locator("#seeds").fill("7,7")
    expect(page.locator("#save")).to_be_disabled()
    page.locator("#seeds").fill("0,7")
    page.locator("#preset").select_option("matrix")
    expect(page.locator("#estimate")).to_contain_text("8 trajectories")
    page.locator("#preset").select_option("custom")
    page.locator("#habit0_0").fill("0")
    expect(page.locator("#save")).to_be_disabled()
    page.locator("#habit0_0").fill("8")
    expect(page.locator("#save")).to_be_enabled()
    with page.expect_download() as event:
        page.locator("#save").click()
    page.locator("#advanced summary").click()
    page.locator("#recipe").fill('{"run": {}, "run": {}}')
    page.locator("#apply").click()
    expect(page.locator("#estimate")).to_contain_text("Duplicate design key")
    expect(page.locator("#save")).to_be_disabled()
    page.locator("#import").set_input_files(event.value.path())
    expect(page.locator("#changes")).to_contain_text("imported JSON")
    expect(page.locator("#save")).to_be_enabled()
    for recipe, total in [("paired", 192), ("sensitivity", 40)]:
        page.locator(f"#{recipe}-design").click()
        expect(page.locator("#estimate")).to_contain_text(f"{total} trajectories")
        expect(page.locator("#command")).to_contain_text("study --design")


def exercise_pair(page: Page, path: Path) -> None:
    """The two-seed, six-case release design has the blocked process at index 11."""
    visit(page, path.resolve().as_uri() + "?trace=11")
    expect(page.locator("#role-law")).to_contain_text("50.0% to stay")
    expect(page.locator("#role-law")).to_contain_text("100.000% to stay")
    page.locator(".masthead a[href='#compare']").click()
    expect(page.locator(".curve")).to_have_count(6)
    # Switch from a 48-frame archive to a potentially longer fresh run.
    horizon = page.locator("#followup").get_attribute("max")
    page.locator("#right").select_option(index=12)
    expect(page.locator("#compare-step")).to_have_attribute("max", "47")
    page.locator("#followup").press("End")
    page.locator(".curve button").last.click()
    expect(page.locator("#compare-step")).to_have_value(horizon)
    expect(page.locator("#right-text")).to_contain_text("unreachable")
    page.locator(".masthead nav a[href='#verdict']").click()
    page.locator("#matrix-inspector select").select_option("process")
    page.locator('#matrix-inspector button[data-key="B"]').click()
    expect(page.locator("#matrix-inspector p")).to_contain_text("Environment")


def execute(page: Page, custom: bool) -> None:
    """The explicit --app option creates a small two-seed experiment."""
    page.locator(".masthead nav").get_by_text("Experiment").click()
    page.locator("#horizon").fill("4")
    page.locator("#seeds").fill("0,7")
    if custom:
        page.locator("#preset").select_option("custom")
        page.locator("#preferences0_3").fill("3.25")
    expect(page.locator("#progress")).not_to_be_empty()
    before = page.locator("#jobs a").count()
    page.locator("#run").click()
    expect(page.locator("#cancel")).to_be_enabled(timeout=15000)
    page.reload()
    expect(page.locator("#jobs a")).to_have_count(before + 2, timeout=180000)
    page.locator("#jobs a").first.click()
    expect(page.locator("html")).to_have_attribute("data-ready", "true")
    expect(page.locator("#step")).to_have_attribute("max", "3")
    page.locator("#experiment-select select").select_option("1")
    expect(page.locator("#experiment-select select")).to_have_value("1")
    expect(page.locator("#foot")).to_contain_text("Process seed 7")
    expect(page.locator("#journey")).not_to_contain_text("step null")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument(
        "--pairs", type=Path, help="Optional two-seed six-case results page"
    )
    parser.add_argument(
        "--browser", choices=("chromium", "firefox", "webkit"), required=True
    )
    parser.add_argument("--url", help="Read-only reference URL")
    parser.add_argument(
        "--app", help="Opt in to creating an experiment in this loopback app"
    )
    parser.add_argument(
        "--custom", action="store_true", help="Exercise the prepared exporter"
    )
    args = parser.parse_args()
    if args.custom and not args.app:
        parser.error("--custom requires --app")
    for uri in (args.url, args.app):
        if uri and (
            urlsplit(uri).hostname != "127.0.0.1" or urlsplit(uri).scheme != "http"
        ):
            parser.error("provide a loopback HTTP URL")
    errors = []
    with sync_playwright() as pw:
        browser = getattr(pw, args.browser).launch()
        page = browser.new_page(reduced_motion="reduce")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda request: (
                errors.append(request.url)
                if urlsplit(request.url).scheme in ("http", "https")
                and urlsplit(request.url).hostname != "127.0.0.1"
                else None
            ),
        )
        visit(page, args.file.resolve().as_uri())
        exercise(page)
        if args.pairs:
            exercise_pair(page, args.pairs)
        if args.url:
            visit(page, args.url)
            exercise(page)
        if args.app:
            visit(page, args.app)
            execute(page, args.custom)
        browser.close()
    assert not errors, errors
    print(
        f"PASS {args.browser} offline, {bool(args.url)=}, {bool(args.app)=}, {args.custom=}"
    )


if __name__ == "__main__":
    main()
