# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.62.0"]
# ///
"""Qualify the offline Journey and, on request, one real local browser execution."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright


def visit(page: Page, url: str) -> None:
    page.goto(url)
    expect(page.locator("html")).to_have_attribute("data-ready", "true")
    expect(page.locator("#map")).to_be_visible()
    expect(page.locator("#quick-check")).to_have_text("Verified")


def exercise_cue_preview(page: Page) -> None:
    """Intervene on one cue, including a tie, impossible evidence, and an action change."""
    page.locator(".model-tabs [href='#whatif']").click()
    expect(page.locator('[id^="cue-option-"]')).to_have_count(12)
    page.locator("#cue-option-4").click()
    summary = page.locator("#cue-summary")
    expect(summary).to_contain_text("28.125%")
    expect(summary).to_contain_text("#0 & #1")
    impossible = page.locator("#cue-option-9")
    expect(impossible).to_contain_text("Cue 9")
    expect(impossible).to_have_accessible_name(
        "Cue 9, creek · no odor, 0%, impossible under this prior"
    )
    impossible.click()
    expect(summary).to_have_count(0)
    expect(page.locator(".cue-result")).to_contain_text("zero evidence")
    with page.expect_download() as file:
        page.locator("#step-download").click()
    packet = json.loads(file.value.path().read_text())
    assert packet["schema"] == "homeward-cue-preview/1"
    assert packet["reconstructed"]["agrees"]
    assert packet["preview"]["status"] == "zero-evidence"
    assert packet["preview"]["result"] is None
    page.locator(".cue-result a").click()
    expect(page.locator("#matrix-detail")).to_contain_text("A[9, 0]")
    expect(page.locator("#matrix-owner")).to_have_value("agent")
    page.reload()
    expect(page.locator("#matrix-detail")).to_contain_text("A[9, 0]")
    page.locator("#matrix-pickers a[href*='whatif']").click()
    expect(page.locator("#cue-option-9")).to_have_attribute("aria-pressed", "true")
    page.locator("#calc-step").fill("26")
    page.locator("#cue-option-6").click()
    action = summary.locator("tbody tr").last.locator("td")
    expect(action).to_have_text(["upstream", "downstream"])
    expect(page.locator("#step-link")).to_have_attribute("href", "#whatif/26/6")
    page.locator("#step-link").click()
    page.reload()
    expect(page.locator("#cue-option-6")).to_have_attribute("aria-pressed", "true")
    expect(action).to_have_text(["upstream", "downstream"])
    page.locator("#calc-step").press("Home")
    page.locator(".model-tabs [href='#calculations']").click()
    expect(page.locator("#matrix-detail")).to_contain_text("A[1, 0]")


def exercise_model(page: Page) -> None:
    """Read the actual weights, switch matrix slices, and audit exported calculations."""
    page.locator(".masthead a[href='#calculations']").click()
    expect(page.locator("#calc-step")).to_have_value("47")
    page.locator("#calc-step").press("Home")
    expect(page.locator("#matrix-grid tbody tr")).to_have_count(12)
    expect(page.locator("#matrix-grid button")).to_have_count(12 * 26)
    detail = page.locator("#matrix-detail")
    expect(detail).to_contain_text("9/16")
    focus = page.locator("#matrix-grid [aria-pressed=true]")
    focus.press("ArrowRight")
    expect(detail).to_contain_text("3/32")
    page.locator("#focus-cell").select_option("auto")
    expect(detail).to_contain_text("A[1, 0]")
    with page.expect_download() as csv_file:
        page.locator("#matrix-download").click()
    rows = list(csv.reader(csv_file.value.path().read_text().splitlines()))
    assert len(rows) == 13 and float(rows[2][1]) == 9 / 16
    exercise_cue_preview(page)
    for key, count in (("B", 676), ("C", 12), ("D", 26), ("E", 4)):
        page.locator(f'#matrix-keys [data-key="{key}"]').click()
        expect(page.locator("#matrix-grid button")).to_have_count(count)
        expect(page.locator("#matrix-inspector pre")).not_to_be_empty()
        if key == "B":
            page.locator("#focus-action").select_option("0")
            expect(detail).to_contain_text("B[0, 0, 0]")
            page.locator("#focus-action").select_option("auto")
            focus.press("ArrowDown")
            expect(detail).to_contain_text("B[1, 0, 2]")
            page.locator("#matrix-pickers a").click()
            expect(page.locator("#workings .equation").first).to_contain_text(
                "P(next = 1)"
            )
            page.locator(".model-tabs [href='#calculations']").click()
            focus.press("ArrowUp")
            focus.press("End")
            for _ in range(14):
                focus.press("ArrowDown")
            expect(detail).to_contain_text("B[14, 25, 2]")
            page.locator("#focus-cell").select_option("auto")
        elif key == "C":
            size = page.viewport_size
            page.set_viewport_size({"width": 390, "height": 844})
            for _ in range(11):
                focus.press("ArrowDown")
            assert focus.evaluate("""node => {
              const b = node.getBoundingClientRect();
              const grid = document.getElementById('matrix-grid').getBoundingClientRect();
              return node === document.activeElement && b.bottom <= grid.bottom + 1 && b.top >= grid.top;
            }""")
            if size:
                page.set_viewport_size(size)
    page.locator(".model-tabs [href='#belief']").click()
    expect(page.locator("#workings")).to_contain_text("57/128")
    expect(page.locator("#workings")).to_contain_text("18/19")
    expect(page.locator("#belief-rows tbody tr")).to_have_count(26)
    with page.expect_download() as event:
        page.locator("#step-download").click()
    packet = json.loads(event.value.path().read_bytes())
    frame = packet["reconstructed"]
    record = packet["recorded"]
    assert len(packet["viewerTemplateSHA256"]) == 64
    assert record["previousAction"] is None and record["previousPosterior"] is None
    assert record["followingPrior"] == record["nextPrior"]
    assert abs(record["posteriorEntropy"] - frame["posteriorEntropy"]) < 1e-12
    assert frame["step"] == 0 and frame["agrees"]
    assert (
        frame["evidence"] == 57 / 128 and abs(frame["posterior"][0] - 18 / 19) < 1e-12
    )
    assert abs(frame["freeEnergy"] + math.log(57 / 128)) < 1e-12
    assert abs(sum(p["probability"] for p in frame["policies"]) - 1) < 1e-12
    page.locator(".model-tabs [href='#policy']").click()
    expect(page.locator("#policy-rows")).to_be_attached()
    for step, low in ((26, "turn"), (32, "downstream")):
        page.locator("#calc-step").fill(str(step))
        expect(page.locator("#workings .working-lead strong")).to_have_text(low)
        expect(page.locator("#policy-rows")).to_contain_text("upstream · chosen")
    page.locator(".model-tabs [href='#forecast']").click()
    page.locator("#focus-action").select_option("0")
    expect(page.locator("#workings")).to_contain_text("Alternative action")
    page.locator("#focus-action").select_option("auto")
    page.locator("#calc-step").press("End")
    expect(page.locator("#workings")).to_contain_text("last observation")
    expect(page.locator("#model-error")).to_be_hidden()
    page.locator(".model-tabs [href='#belief']").click()
    checked = page.evaluate("""() => {
      const slider = document.querySelector('#calc-step');
      return Array.from({length:Number(slider.max)+1},(_,step)=>{
        slider.value=step;
        slider.dispatchEvent(new Event('input'));
        return document.querySelector('#model-error').hidden &&
          document.querySelector('#model-caption').textContent.startsWith('Reconstructed values agree');
      });
    }""")
    assert len(checked) == 48 and all(checked)
    page.locator("#calc-step").fill("26")
    page.locator(".masthead nav [href='#map']").click()
    expect(page.locator("#step")).to_have_value("26")
    expect(page.locator("#stop-title")).to_have_text("Home at last")


def exercise_matrices(page: Page) -> None:
    """Show every agent array at once, export one and open an entry in Model."""
    page.locator(".masthead nav a[href='#matrices']").click()
    expect(page.locator("#matrices section")).to_have_count(5)
    expect(page.locator("#matrices-agent-A .all-heat td")).to_have_count(12 * 26)
    expect(page.locator("#matrices-agent-B .all-heat td")).to_have_count(4 * 26 * 26)
    for key, rows in (("C", 12), ("D", 26), ("E", 4)):
        expect(page.locator(f"#matrices-agent-{key} tbody tr")).to_have_count(rows)
    expect(page.locator("#matrices-agent-A")).to_contain_text("All 26 cell columns sum")
    sums = page.locator("#matrices-agent-B .hint", has_text="origin columns sum to one")
    expect(sums).to_have_count(4)
    entry = page.locator("#matrices-agent-A tbody tr").nth(1).locator("td").first
    expect(entry).to_have_text("9/16")
    expect(entry).to_have_attribute("title", re.compile(r"^A\[1, 0\] = 9/16 "))
    habits = page.locator("#matrices-agent-E")
    with page.expect_download() as event:
        habits.get_by_role("button", name="Download CSV").click()
    assert event.value.suggested_filename == "homeward-agent-E.csv"
    rows = list(csv.reader(event.value.path().read_text().splitlines()))
    assert rows[0] == ["index", "label", "E"] and len(rows) == 5, rows
    assert math.isclose(sum(float(row[2]) for row in rows[1:]), 1.0), rows
    inspect = page.locator("#matrices-agent-B").get_by_role("link", name="Inspect one")
    # A later visit at another step must retarget the link before anyone clicks it.
    page.evaluate("() => { location.hash = 'matrices/5'; }")
    expect(inspect).to_have_attribute("href", "#calculations/5/B")
    inspect.click()
    expect(page.locator(".masthead [aria-current=page]")).to_have_text("Model")
    expect(page.locator('#matrix-keys [data-key="B"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.locator("#step")).to_have_value("5")


def exercise(page: Page) -> None:
    """Exercise the reference in a browser, including the six previously wrong maxima."""
    page.set_default_timeout(6000)
    assert page.locator("#play").get_attribute("aria-pressed") is None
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
        (1180, 800),
        (1440, 920),
    ):
        page.set_viewport_size(dict(width=width, height=height))
        for tab in (
            "Journey",
            "Model",
            "Matrices",
            "Compare",
            "Experiment",
            "Evidence",
        ):
            page.locator(".masthead nav").get_by_text(tab, exact=True).click()
            expect(page.locator(".masthead [aria-current=page]")).to_have_text(tab)
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (width, tab)
            # The nav scrolls rather than overflowing the page, so check it separately.
            assert page.locator(".masthead nav").evaluate(
                "nav => nav.scrollWidth <= nav.clientWidth"
            ), (width, tab, "view links clipped")
            if width == 320:
                # Linux falls back to wider fonts than macOS; try that width everywhere.
                overflow = page.evaluate(
                    """() => {
                      const root = document.documentElement;
                      for (const name of ['--font', '--book'])
                        root.style.setProperty(name, "Verdana, 'DejaVu Sans', sans-serif");
                      const extra = root.scrollWidth - innerWidth;
                      for (const name of ['--font', '--book']) root.style.removeProperty(name);
                      return extra;
                    }"""
                )
                assert overflow <= 0, (width, tab, "wide font", overflow)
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
    exercise_model(page)
    exercise_matrices(page)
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
    base = path.resolve().as_uri()
    visit(page, base + "?trace=4")
    for node, value, owner in [(1, "56.25%", "process"), (2, "18.75%", "agent")]:
        page.locator(".masthead nav a[href='#verdict']").click()
        target = page.locator(".loop rect.lp-box").nth(node)
        expect(target).to_be_visible()
        target.press("Enter")
        expect(page.locator("#matrix-inspector")).to_be_visible()
        expect(page.locator("#matrix-owner")).to_have_value(owner)
        expect(page.locator("#matrix-detail .matrix-value")).to_contain_text(value)
    page.goto(base + "?trace=4#matrices")
    expect(page.locator("#matrices section[id^='matrices-process-']")).to_have_count(2)
    # Count the differing entries here, from the embedded models, not from the viewer.
    agent, process = page.locator("#homeward-data").evaluate(
        """node => {
          const data = JSON.parse(node.textContent), run = data.experiments[4];
          return [run.agent, run.process].map((name) => data.models[name].values);
        }"""
    )

    def flat(x: object) -> list[object]:
        return [v for item in x for v in flat(item)] if isinstance(x, list) else [x]

    differing = 0
    for key in ("A", "B"):
        mine, theirs = flat(process[key]), flat(agent[key])
        changed = sum(a != b for a, b in zip(mine, theirs, strict=True))
        differing += changed
        expect(page.locator(f"#matrices-process-{key} .all-diff")).to_have_text(
            f"Differs from the agent’s {key} in {changed} of {len(mine)} entries."
            if changed
            else f"Identical to the agent’s {key}."
        )
    assert differing, "trace 4 should pair the agent with a different environment"
    page.goto(base + "?trace=0#forecast/25")
    tied = page.locator("#workings .working-lead")
    expect(tied).to_contain_text("tied")
    expect(tied).to_contain_text("#22")
    expect(tied).to_contain_text("#23")
    page.goto(base + "?trace=0#map/26")
    expect(page.locator("#cue")).to_contain_text("22")
    expect(page.locator("#cue")).to_contain_text("23")
    page.goto(base + "?trace=6#map/19")
    expect(page.locator("#ro-kv")).to_contain_text("The environment can emit it")
    expect(page.locator("#role-law")).to_contain_text("The environment can emit it")
    page.locator("#truth").uncheck()
    expect(page.locator("#ro-kv")).not_to_contain_text("Why zero posterior?")
    page.locator(".masthead a[href='#calculations']").click()
    page.locator(".model-tabs [href='#whatif']").click()
    page.locator("#cue-option-6").click()
    page.locator("#experiment-select select").select_option("1")
    expect(page.locator("#experiment-select select")).to_have_value("1")
    expect(page.locator("#calc-step")).to_have_value("19")
    expect(page.locator("#cue-option-6")).to_have_attribute("aria-pressed", "true")
    visit(page, base + "?trace=11")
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
    page.locator(".masthead a[href='#calculations']").click()
    page.locator('#matrix-keys [data-key="B"]').click()
    detail = page.locator("#matrix-detail")
    expect(detail).to_contain_text("B[0, 0, 2]")
    expect(detail.locator(".matrix-value")).to_contain_text("1/2")
    page.locator("#matrix-owner").select_option("process")
    expect(detail.locator(".matrix-value")).to_contain_text("100%")
    expect(page.locator('#matrix-keys [data-key="E"]')).to_be_disabled()
    page.locator(".model-tabs [href='#forecast']").click()
    expect(page.locator("#workings .law-pair")).to_contain_text("100%")
    expect(page.locator("#workings .substitute")).to_contain_text("0.4736842")
    expect(page.locator("#model-error")).to_be_hidden()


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
    page.locator(".masthead a[href='#calculations']").click()
    page.locator(".model-tabs [href='#policy']").click()
    page.locator("#calc-step").press("End")
    expect(page.locator("#calc-step")).to_have_value("3")
    expect(page.locator("#model-caption")).to_contain_text("agree with")
    expect(page.locator("#model-error")).to_be_hidden()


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
