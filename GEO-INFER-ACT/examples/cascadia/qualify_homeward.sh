#!/usr/bin/env bash
# Run the Homeward integration gate on a clean, committed checkout.
set -euo pipefail

example=GEO-INFER-ACT/examples/cascadia
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Homeward qualification requires a clean checkout of the candidate." >&2
  exit 1
fi

revision=$(git rev-parse HEAD)
out=$(mktemp -d "${TMPDIR:-/tmp}/homeward-qualification.XXXXXXXX")
out=$(cd "$out" && pwd -P)
echo "Qualifying $revision. Evidence directory is $out"
printf '%s\n' "$revision" > "$out/revision.txt"
unset VIRTUAL_ENV UV_PROJECT UV_WORKING_DIRECTORY
export UV_PROJECT_ENVIRONMENT="$out/venv"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

uv sync --locked --package geo-infer-act \
  --extra examples --extra gnn --extra dev --extra integrations
python_cmd="$UV_PROJECT_ENVIRONMENT/bin/python"
uv run --no-project --with playwright==1.62.0 python -m playwright install chromium firefox webkit
"$python_cmd" -m pytest -q -o addopts= GEO-INFER-ACT/tests/integration/test_{cascadia,homeward}*.py

"$python_cmd" "$example/homeward.py" prepare-gnn --tools "$out/tools"
"$python_cmd" - "$example/homeward_study.json" "$out/design.json" <<'DESIGN'
import json
import sys
from pathlib import Path

design = json.loads(Path(sys.argv[1]).read_bytes())
design["run"]["seeds"] = [0, 7]
Path(sys.argv[2]).write_text(json.dumps(design), encoding="utf-8")
DESIGN
"$python_cmd" "$example/homeward.py" study --design "$out/design.json" \
  --tools "$out/tools" --output "$out/paired"
"$python_cmd" "$example/homeward.py" check --output "$out/paired" \
  --delivery --replay | tee "$out/replay.json"
"$python_cmd" "$example/local_check.py" --output "$out/reference" --json | tee "$out/reference.log"

stop_servers() {
  for pid in "${readonly_pid:-}" "${app_pid:-}"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap stop_servers EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"$python_cmd" -u "$example/local_check.py" --output "$out/reference" \
  --serve-only --port 0 --json > "$out/readonly.log" 2>&1 &
readonly_pid=$!
"$python_cmd" -u "$example/homeward.py" app --reference "$out/reference" \
  --tools "$out/tools" --output "$out/jobs" --port 0 > "$out/app.log" 2>&1 &
app_pid=$!

for ((attempt = 0; attempt < 90; attempt++)); do
  if grep -q '^{' "$out/readonly.log" && grep -q '^READY ' "$out/app.log"; then
    break
  fi
  if ! kill -0 "$readonly_pid" "$app_pid" 2>/dev/null; then
    break
  fi
  sleep 1
done
if ! grep -q '^{' "$out/readonly.log" || ! grep -q '^READY ' "$out/app.log"; then
  cat "$out/readonly.log" "$out/app.log" >&2
  exit 1
fi
url=$("$python_cmd" - "$out" <<'SERVER'
import json
import sys
from pathlib import Path

directory = Path(sys.argv[1])
reference = json.loads((directory / "reference.log").read_text().splitlines()[-1])
launch = next(
    json.loads(line)
    for line in (directory / "readonly.log").read_text().splitlines()
    if line.startswith("{")
)
if launch["verification"] != "bound" or any(
    launch[key] != reference[key] for key in ("dashboard_sha256", "report_sha256")
):
    raise SystemExit("The server's dashboard or report differs from this qualification run.")
print(launch["dashboard_url"])
SERVER
)
app=$(sed -n 's/^READY //p' "$out/app.log")
curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -fsS "$url" |
  cmp "$out/reference/dashboard.html" -
for engine in chromium firefox webkit; do
  uv run --no-project "$example/check_homeward_browser.py" --browser "$engine" \
    --file "$out/reference/dashboard.html" --url "$url" --app "$app" \
    --custom --pairs "$out/paired/dashboard.html"
done

if [[ "$(git rev-parse HEAD)" != "$revision" || -n "$(git status --porcelain)" ]]; then
  echo "The candidate changed during Homeward qualification." >&2
  exit 1
fi
printf 'PASS %s\n' "$revision" | tee "$out/result.txt"
