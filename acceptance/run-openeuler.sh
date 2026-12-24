#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if ! grep -qiE '^ID="?openEuler"?[[:space:]]*$' /etc/os-release; then
    echo 'Run the acceptance experiment on openEuler.' >&2
    exit 2
fi
for command in gcc make python3 sha256sum tar gzip; do
    command -v "$command" >/dev/null || { echo "Missing dependency: $command" >&2; exit 2; }
done
if [[ -e build || -e results ]]; then
    echo 'Extract the source ZIP into an empty directory for each run.' >&2
    exit 2
fi
mkdir results
evidence=$(mktemp -d "results/contest-$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
archive_evidence() {
    local status=$?
    if tar -czf "$evidence.tar.gz" -C results "$(basename -- "$evidence")"; then
        printf 'Evidence archive: %s.tar.gz\n' "$evidence"
    else
        echo "Archiving failed. Partial evidence is in $evidence." >&2
        exit 1
    fi
    exit "$status"
}
trap archive_evidence EXIT
mkdir "$evidence/check-results" "$evidence/check-traces"
cp source-version.txt source-manifest.sha256 "$evidence/"
printf '%s  source-manifest.sha256\n' "$(sed -n 's/^Source manifest SHA-256: //p' source-version.txt)" | sha256sum -c --strict
sha256sum -c --strict source-manifest.sha256 > "$evidence/source-check.log" 2>&1
{
    date -u -Iseconds
    cat /etc/os-release
    uname -a
    gcc --version
    make --version
    python3 --version
    printf 'GitHub Actions commit: %s\n' "${GITHUB_SHA:-local run}"
} > "$evidence/environment.txt"

set +e
TRACE_TEST_ARTIFACT_DIR="$PWD/$evidence/check-traces" make check-linux 2>&1 | tee "$evidence/check-linux.log"
check_codes=("${PIPESTATUS[@]}")
make admission-demo 2>&1 | tee "$evidence/admission-demo.log"
demo_codes=("${PIPESTATUS[@]}")
set -e
printf '{"check_linux_exit":%d,"admission_demo_exit":%d,"check_log_exit":%d,"demo_log_exit":%d}\n' \
    "${check_codes[0]}" "${demo_codes[0]}" "${check_codes[1]}" "${demo_codes[1]}" > "$evidence/command-status.json"
for file in schedule-first.csv schedule-rr.csv io-blocking.csv io-event.csv summary.json; do
    if [[ -f "results/$file" ]]; then cp -- "results/$file" "$evidence/check-results/"; fi
done
shopt -s nullglob
demos=(results/admission-demo.*)
if (( ${#demos[@]} == 1 )) && [[ -d "${demos[0]}" ]]; then
    cp -a -- "${demos[0]}" "$evidence/admission"
fi
# Still write the overall failure verdict if this trace is absent or invalid.
if ! python3 acceptance/handoff.py "$evidence/admission/request-phase-aware.csv" > "$evidence/handoff.json"; then
    printf 'null\n' > "$evidence/handoff.json"
fi
python3 acceptance/verify.py "$evidence"
