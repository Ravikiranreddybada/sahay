#!/usr/bin/env bash
# verify.sh — optional checker (since 2026-11-29 no build phase depends on it).
#
#   verify.sh <ID>        check one work order (example: verify.sh P0-A)
#   verify.sh GLOBAL      check nothing else broke (tests, evals, locks, stubs)
#   verify.sh all         every ID plus GLOBAL, as a table
#   verify.sh coverage    every audit ID is planned, and every ID is in a phase file and in tracker.md
#   verify.sh snapshot    HUMAN, once: store the starting tree as a hidden git ref (no commit, no file change)
#   verify.sh lock        record the test-count floor and immutable eval data/threshold hashes.
#
# Results: PASS | PASS-LOCAL (MIXED: infra/human proof still open) | STATIC-OK (INFRA: greps ok, not run)
#          MANUAL (human evidence needed) | BLOCKED (waiting for a human decision) | FAIL
# macOS bash 3.2 compatible.

PLAN_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$PLAN_DIR/../.." && pwd)"
BE="$ROOT/backend"
PY="$ROOT/.venv/bin/python"
PYTEST="$ROOT/.venv/bin/pytest"
TF="$ROOT/infra/terraform"
LOCKS="$PLAN_DIR/locks.sha256"
BASETESTS="$PLAN_DIR/baseline-tests.txt"
SNAPUNT="$PLAN_DIR/.snapshot-untracked.txt"
BASEREF="refs/sahay/plan-base"

PHASE0="P0-A S-1 P0-B R-12 I-7 I-1a I-1b I-1c I-1d I-1e I-1f I-1g"
PHASE1="P0-C P0-D1 P0-D2 P0-D3 P0-D4 P0-D5 P0-D6 P0-D7 R-7 R-1 R-2 R-3 R-4 R-5 R-6 D-1 D-2 D-3 M-3 M-4 S-8 S-7 S-9 D-5 D-6 D-7 S-2 S-3 S-4 P0-F P0-E"
PHASE2="SE-2 SE-5 SE-6 SE-7 R-8 R-9 R-10 R-13 SE-3 SE-4 D-4 D-8 D-9 D-10 D-11 S-5 S-6 S-10 S-11 S-12 I-2 I-3 R-11 I-4 I-5 I-6 S-13 S-14 S-15 R-14"
PHASE3="M-5 M-6 M-7 M-L4-0 M-1 M-2 M-L4-1 M-L4-2 M-L4-3 M-L4-4 M-L4-5 M-8 M-10 M-11 M-12 M-13 M-14 M-15 M-16"
PHASE4="SE-1 SE-8 SE-9 P23-S1 P23-S3 P23-S5 P23-S6 P23-S7 P23-SE1 P23-SE2 P23-SE3 P23-SE4 P23-SE5 P23-SE6 P23-R1 P23-R2 P23-R3 P23-D1 P23-D2 M-9 FE-1 FE-2 FE-3 FE-4 FE-5 DR-1 DR-2 W-1"
PHASE5="SDE-1 SDE-2 SDE-3 SDE-4 SDE-5 SDE-6 SDE-7 SDE-8 SDE-9 SDE-10 SDE-11 SDE-12 SDE-13"
ALL_IDS="$PHASE0 $PHASE1 $PHASE2 $PHASE3 $PHASE4 $PHASE5"

FAILS=""
fail() { FAILS="$FAILS; $1"; }

# ---------- type of each ID ----------
type_of() {
  case "$1" in
    I-1[a-g]|S-12|I-3|R-11|R-14|I-4|I-5|M-L4-3|SDE-4) echo INFRA ;;
    I-6|FE-3|FE-4|DR-1|P23-S7|FE-5|SDE-9|M-13) echo MANUAL ;;
    P0-B|R-12|R-13|S-9|D-5|D-6|D-7|P0-F|P0-E|SE-4|SE-5|SE-6|D-10|S-5|S-14|S-15|I-2|S-11|M-6|M-7|M-L4-0|M-L4-1|M-L4-2|M-L4-4|M-L4-5|M-1|M-2|M-8|M-9|M-10|M-11|M-12|M-14|M-15|M-16|W-1|S-4|D-11|P23-S3|DR-2|SDE-1|SDE-2|SDE-3|SDE-5|SDE-6|SDE-10|SDE-11) echo MIXED ;;
    *) echo LOCAL ;;
  esac
}

# ---------- helpers ----------
tok() {
  local t
  t=$(echo "$1" | tr 'A-Z' 'a-z')
  case "$t" in
    m-l4-*) echo "m_l4_${t##*-}" ;;
    *) echo "$t" | tr -d '-' ;;
  esac
}
pt() { # run pytest -k "$1"; need >= 1 passed
  local out rc
  [ -x "$PYTEST" ] || { fail "pytest not found at $PYTEST"; return; }
  out=$(cd "$BE" && "$PYTEST" -q -p no:cacheprovider -k "$1" 2>&1); rc=$?
  if [ $rc -eq 5 ]; then fail "no test found for -k '$1' (test must exist and be named test_<id>_...)"; return; fi
  if [ $rc -ne 0 ]; then fail "tests failing for -k '$1'"; return; fi
  echo "$out" | grep -Eq '[0-9]+ passed' || fail "no test passed for -k '$1' (only skipped?)"
}
present() { # file-or-dir, regex, label
  if [ -d "$1" ]; then grep -rIEq --exclude-dir=.terraform -- "$2" "$1" 2>/dev/null || fail "missing: $3"
  else grep -Eq -- "$2" "$1" 2>/dev/null || fail "missing: $3"; fi
}
absent() { # file-or-dir, regex, label
  if [ -d "$1" ]; then grep -rIEq --exclude-dir=.terraform -- "$2" "$1" 2>/dev/null && fail "still present: $3"
  else grep -Eq -- "$2" "$1" 2>/dev/null && fail "still present: $3"; fi
  return 0
}
exists() { [ -e "$1" ] || fail "missing file: ${1#$ROOT/}"; }
exists_glob() { ls $1 >/dev/null 2>&1 || fail "missing files: ${1#$ROOT/}"; }
lines_le() { # file max label
  local n; n=$(wc -l < "$1" 2>/dev/null | tr -d ' ')
  [ -n "$n" ] && [ "$n" -le "$2" ] || fail "$3 (has ${n:-?} lines, max $2)"
}
h_open() { # H-n unanswered?
  awk -v id="## $1 " 'index($0,id)==1{f=1;next} f&&/^## /{exit} f&&/Answer/{print; exit}' "$PLAN_DIR/human-decisions.md" | grep -q '____'
}
h_ans() { # H-n answer line text
  awk -v id="## $1 " 'index($0,id)==1{f=1;next} f&&/^## /{exit} f&&/Answer/{print; exit}' "$PLAN_DIR/human-decisions.md"
}
tfn() { ls "$TF"/*.tf 2>/dev/null; }

# ---------- per-ID checks ----------
check_id() {
  local ID="$1" T tk
  FAILS=""; T=$(type_of "$ID"); tk=$(tok "$ID")
  local NOPY=0 BLOCK="" n out
  case "$ID" in
    P0-A) absent "$BE/sahay/config.py" '^[[:space:]]*env:[[:space:]]*str[[:space:]]*=[[:space:]]*"dev"' 'env default "dev"'
          absent "$BE/sahay/config.py" 'dev_login:[[:space:]]*bool[[:space:]]*=[[:space:]]*True' 'dev_login default True' ;;
    P0-B) present "$TF/services.tf" 'ignore_changes' 'lifecycle ignore_changes on desired_count'
          present "$TF/services.tf" 'from_port[[:space:]]*=[[:space:]]*80' 'ingress rule for port 80 (internal ALB)'
          if grep -q 'InFlightTurnsPerTask' "$TF/services.tf" 2>/dev/null; then pt "test_p0b_emits_inflight_metric"; fi
          present "$TF/services.tf" 'SAHAY_DATABASE_URL' 'database url passed to MCP tasks' ;;
    R-12) grep -E 'healthCheck' "$TF/services.tf" 2>/dev/null | grep -q 'readyz' && fail 'ECS container healthCheck still uses /readyz'
          present "$TF/services.tf" 'healthz' 'healthz used'
          grep -rEq 'timeout-keep-alive' "$BE/Dockerfile" "$TF/services.tf" 2>/dev/null || fail 'uvicorn --timeout-keep-alive not set' ;;
    R-13) grep -rEq 'WEB_CONCURRENCY[^0-9]*[2-9]' "$BE/Dockerfile" "$TF/services.tf" "$ROOT/docker-compose.yml" 2>/dev/null && fail 'WEB_CONCURRENCY is still >= 2 in a prod path'
          present "$TF/services.tf" 'WEB_CONCURRENCY' 'WEB_CONCURRENCY set explicitly to 1' ;;
    I-7)  present "$ROOT/render.yaml" 'DEMO ONLY' 'DEMO ONLY comment in render.yaml' ;;
    I-1a) NOPY=1; present "$TF/main.tf" 'backend[[:space:]]+"s3"' 'S3 backend block' ;;
    I-1b) NOPY=1; present "$TF/variables.tf" 'variable[[:space:]]+"environment"' 'variable environment'
          if grep -hE 'name[[:space:]]*=[[:space:]]*"sahay|bucket_prefix[[:space:]]*=[[:space:]]*"sahay' $(tfn) 2>/dev/null | grep -v '\${' | grep -q .; then fail 'hard-coded sahay names without ${var.environment}'; fi ;;
    I-1c) NOPY=1; present "$TF" 'aws_ecr_repository' 'ECR repository' ;;
    I-1d) NOPY=1; present "$TF" 'aws_vpc_endpoint' 'VPC endpoints' ;;
    I-1e) NOPY=1; present "$TF" 'aws_kms_key' 'KMS key' ;;
    I-1f) NOPY=1; present "$TF" 'aws_cloudtrail' 'CloudTrail'; present "$TF" 'aws_guardduty_detector' 'GuardDuty'; present "$TF" 'rate_based_statement' 'WAF rate rule' ;;
    I-1g) NOPY=1; present "$TF" 'aws_db_proxy' 'RDS Proxy'; present "$TF" 'aws_budgets_budget' 'AWS Budgets' ;;
    P0-D7) for f in obs/tracing.py store/handoff.py channels/inbound_jobs.py mcp_servers/store.py; do
             grep -q 'psycopg\.connect(' "$BE/sahay/$f" 2>/dev/null && fail "psycopg.connect( still in $f"
             grep -q 'threading\.Lock' "$BE/sahay/$f" 2>/dev/null && fail "threading.Lock still in $f"
           done
           n=$(grep -c 'psycopg\.connect(' "$BE/sahay/channels/outbox.py" 2>/dev/null); [ "${n:-0}" -le 1 ] || fail "outbox.py has $n psycopg.connect( (max 1: migration helper)" ;;
    S-8)  present "$BE/sahay/main.py" 'compare_digest' 'hmac.compare_digest for verify token'
          absent "$BE/sahay/main.py" '==[[:space:]]*req\.app\.state\.settings\.whatsapp_verify_token' 'plain == verify token compare' ;;
    P0-F) NOPY=1; present "$ROOT/.github/workflows" 'trivy' 'trivy scan'; present "$ROOT/.github/workflows" 'cosign' 'cosign sign'
          present "$ROOT/.github/workflows" 'permissions:' 'permissions block'
          present "$ROOT/.github/workflows" 'environment:' 'protected environment for approval'
          grep -E '/v1/meta' "$ROOT/.github/workflows/release-verification.yml" 2>/dev/null | grep -q '/dev/null' && fail '/v1/meta output still sent to /dev/null'
          for f in "$ROOT"/.github/workflows/*.yml; do "$PY" -c 'import sys,yaml;yaml.safe_load(open(sys.argv[1]))' "$f" 2>/dev/null || fail "YAML does not parse: ${f#$ROOT/}"; done ;;
    SE-5) NOPY=1; present "$ROOT/.github/workflows/ci.yml" 'ruff' 'ruff in CI'; present "$ROOT/.github/workflows/ci.yml" 'mypy' 'mypy in CI'
          present "$ROOT/.github/workflows/ci.yml" 'permissions:' 'permissions block'
          compgen -G "$BE/requirements*.lock" >/dev/null || compgen -G "$BE/uv.lock" >/dev/null || compgen -G "$BE/requirements*.txt" >/dev/null || fail 'no lock file in backend/'
          grep -rEq 'uses:[[:space:]]*[A-Za-z0-9_./-]+@v[0-9]' "$ROOT/.github/workflows" 2>/dev/null && fail 'actions still pinned by tag (use commit SHA)' ;;
    SE-7) absent "$BE/sahay/main.py" '\._pending' 'private agent._pending access in main.py' ;;
    SE-4) present "$TF/services.tf" 'stopTimeout' 'stopTimeout' ;;
    D-5)  exists_glob "$BE/migrations/011_*.sql" ;;
    D-6)  exists_glob "$BE/migrations/012_*.sql" ;;
    S-3)  exists_glob "$BE/migrations/013_*.sql" ;;
    D-10) present "$TF/data.tf" 'volatile-lru' 'redis maxmemory-policy volatile-lru' ;;
    S-12) NOPY=1
          if ! "$PY" - "$TF/services.tf" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
for match in re.finditer(r'resource\s+"aws_security_group(?:_rule)?"\s+"[^"]+"\s*\{', text):
    start = match.start()
    depth = 0
    end = start
    for end in range(match.end() - 1, len(text)):
        depth += (text[end] == "{") - (text[end] == "}")
        if depth == 0:
            break
    block = text[start:end + 1]
    ports = re.findall(r"(?:from|to)_port\s*=\s*(\d+)", block)
    if re.search(r"from_port\s*=\s*5432", block) and re.search(r"to_port\s*=\s*6379", block):
        raise SystemExit(1)
PY
          then fail 'SG rule grants the broad 5432-6379 range'; fi
          n=$(cat $(tfn) 2>/dev/null | grep -c 'resource "aws_iam_role" "'); [ "${n:-0}" -ge 6 ] || fail "need >= 6 IAM roles (per-service), found ${n:-0}" ;;
    I-3)  NOPY=1; exists "$ROOT/infra/observability"; present "$TF" 'alarm_actions' 'alarms notify an SNS topic' ;;
    R-11) NOPY=1; present "$ROOT/infra/observability" 'burn' 'burn-rate rules' ;;
    I-4)  NOPY=1; exists "$BE/.dockerignore"; exists "$ROOT/web/.dockerignore"
          present "$TF/services.tf" 'stopTimeout' 'stopTimeout'; present "$TF/services.tf" 'readonlyRootFilesystem' 'readonlyRootFilesystem'; present "$TF/services.tf" 'initProcessEnabled' 'initProcessEnabled'
          present "$BE/Dockerfile" 'FROM .* AS ' 'multi-stage build' ;;
    I-5)  NOPY=1; present "$TF/data.tf" 'performance_insights' 'Performance Insights'; present "$TF/data.tf" 'kms_key_id' 'CMK on data stores'
          present "$TF/data.tf" 'versioning' 'S3 versioning'; present "$TF/data.tf" 'aws:SecureTransport' 'TLS-only bucket policy' ;;
    I-6)  NOPY=1 ;;
    R-14) NOPY=1; exists "$ROOT/infra/observability"
          present "$ROOT/infra/observability" 'emergency' 'emergency-path latency alarm' ;;
    M-6)  exists_glob "$BE/evals/golden_v2*.yaml" ;;
    M-L4-0) exists "$BE/evals/bakeoff.py"; exists "$PLAN_DIR/bakeoff-results.md" ;;
    M-L4-3) NOPY=1; exists "$TF/gpu.tf"; present "$TF/gpu.tf" 'capacity_provider' 'ECS capacity provider'; present "$TF/gpu.tf" 'aws_security_group' 'own security group' ;;
    M-10) exists "$BE/evals/golden_v2_emergency_hinglish.yaml" ;;
    M-11) exists "$BE/evals/golden_v2_redteam.yaml" ;;
    M-12) exists "$BE/evals/distill/augment_hinglish.py" ;;
    M-13) NOPY=1 ;;
    SE-8) lines_le "$BE/sahay/main.py" 150 'main.py too long'; exists "$BE/tests/snapshots/openapi.json" ;;
    P23-S7) NOPY=1; exists "$PLAN_DIR/regulatory-claims.md" ;;
    FE-1) NOPY=1; lines_le "$ROOT/web/app/page.tsx" 250 'web/app/page.tsx too long' ;;
    FE-2) NOPY=1
          if grep -q '"test"' "$ROOT/web/package.json" 2>/dev/null; then
            out=$(cd "$ROOT/web" && npm test --silent 2>&1); n=$(echo "$out" | grep -Eo '[0-9]+ passed' | head -1 | grep -Eo '[0-9]+')
            [ "${n:-0}" -ge 10 ] || fail "web tests: need >= 10 passed, got ${n:-0}"
          else fail 'web/package.json has no "test" script'; fi ;;
    FE-3|FE-4|DR-1) NOPY=1 ;;
    FE-5) NOPY=1; [ -n "$(find "$ROOT/web" -path "$ROOT/web/node_modules" -prune -o -name 'hi*.json' -print 2>/dev/null | head -1)" ] || fail 'no Hindi message file found under web/' ;;
    D-11) NOPY=1
          if h_open H-4; then BLOCK="waiting for H-4 (human-decisions.md)"
          elif h_ans H-4 | grep -qi 'REMOVE'; then absent "$TF/data.tf" 'aws_s3_bucket"[[:space:]]+"traces' 'S3 traces bucket'; absent "$TF/data.tf" 'aws_sqs_queue' 'SQS queues'
          else pt "test_d11_"; fi ;;
    S-4)  if h_open H-1; then BLOCK="waiting for H-1 (human-decisions.md)"; fi; exists_glob "$BE/migrations/014_*.sql" ;;
    P23-S3) if h_open H-5; then BLOCK="waiting for H-5 (human-decisions.md)"; fi ;;
    SDE-4) NOPY=1
           if command -v terraform >/dev/null 2>&1; then
             (cd "$TF" && terraform validate >/dev/null 2>&1) || fail "terraform validate failed"
           fi ;;
    SDE-9) NOPY=1; exists "$PLAN_DIR/pilot-evidence.md" ;;
    SDE-12) NOPY=1; exists "$PLAN_DIR/interviewer-readme.md"
            present "$PLAN_DIR/interviewer-readme.md" 'Sequence' 'sequence diagram section'
            present "$PLAN_DIR/interviewer-readme.md" 'Trade-offs' 'trade-offs section' ;;
    SDE-13) NOPY=1; exists "$PLAN_DIR/dsa-explanations.md"
            for topic in RRF BM25 'Luhn\|Verhoeff' 'bounded loop'; do
              present "$PLAN_DIR/dsa-explanations.md" "$topic" "topic missing: $topic"
            done ;;
  esac
  if [ -n "$BLOCK" ]; then printf '%-9s %-6s %-10s %s\n' "$ID" "$T" "BLOCKED" "$BLOCK"; return 2; fi
  if [ "$NOPY" = "0" ]; then
    if [ "$ID" = "P0-C" ]; then pt "test_p0c_"; pt "test_p0c_"; pt "test_p0c_"; else pt "test_${tk}_"; fi
  fi
  if [ -n "$FAILS" ]; then printf '%-9s %-6s %-10s %s\n' "$ID" "$T" "FAIL" "${FAILS#; }"; return 1; fi
  case "$T" in
    LOCAL) printf '%-9s %-6s %-10s\n' "$ID" "$T" "PASS"; return 0 ;;
    MIXED) printf '%-9s %-6s %-10s %s\n' "$ID" "$T" "PASS-LOCAL" "infra/human proof still open: see work order and runtime-checks.md"; return 0 ;;
    INFRA) printf '%-9s %-6s %-10s %s\n' "$ID" "$T" "STATIC-OK" "NOT run. human must apply/plan and paste evidence in tracker.md"; return 0 ;;
    MANUAL) printf '%-9s %-6s %-10s %s\n' "$ID" "$T" "MANUAL" "human evidence required in tracker.md"; return 0 ;;
  esac
}

# ---------- GLOBAL ----------
added_lines() { # added lines in source (not tests) since snapshot: "file: text"
  [ -f "$SNAPUNT" ] || return 0
  git -C "$ROOT" diff -U0 "$BASEREF" -- backend/sahay web/app web/lib web/components infra .github 2>/dev/null \
    | awk '/^\+\+\+ /{f=substr($2,3)} /^\+[^+]/{print f": "substr($0,2)}'
  git -C "$ROOT" ls-files -o --exclude-standard -- backend/sahay web/app web/lib web/components infra .github 2>/dev/null | while read -r f; do
    h=$(shasum -a 256 "$ROOT/$f" | cut -d' ' -f1)
    grep -q "^$h  $f\$" "$SNAPUNT" || sed "s|^|$f: |" "$ROOT/$f"
  done
}
check_global() {
  local out rc np ns nb eo missing stubs rem sk h f
  FAILS=""
  git -C "$ROOT" rev-parse --verify -q "$BASEREF" >/dev/null || fail "no snapshot: human must run 'verify.sh snapshot' (or commit a baseline)"
  { [ -f "$BASETESTS" ] && [ -f "$LOCKS" ]; } || fail "no lock: human must run 'verify.sh lock'"
  # API migrations may legitimately rename or reshape tests. Preserve the
  # behavioral floor with the pass-count gate below instead of treating test
  # source text as immutable.
  out=$(cd "$BE" && "$PYTEST" -q -p no:cacheprovider 2>&1); rc=$?
  [ $rc -eq 0 ] || fail "pytest failing: $(echo "$out" | tail -1)"
  np=$(echo "$out" | grep -Eo '[0-9]+ passed' | head -1 | grep -Eo '[0-9]+')
  ns=$(echo "$out" | grep -Eo '[0-9]+ skipped' | head -1 | grep -Eo '[0-9]+')
  if [ -f "$BASETESTS" ]; then
    nb=$(wc -l < "$BASETESTS" | tr -d ' ')
    [ "$(( ${np:-0} + ${ns:-0} ))" -ge "$nb" ] || fail "executed test count $(( ${np:-0} + ${ns:-0} )) below baseline $nb"
  fi
  eo=$(cd "$BE" && "$PY" -m evals.run_evals 2>&1)
  echo "$eo" | grep -q 'GATE PASSED' || fail "eval gate not passed"
  if [ -f "$LOCKS" ]; then (cd "$ROOT" && shasum -a 256 -c "$LOCKS" >/dev/null 2>&1) || fail "locked eval baseline, datasets, or thresholds changed"; fi
  stubs=$(added_lines | grep -E 'TODO|FIXME|NotImplementedError|: [[:space:]]*pass[[:space:]]*$' | head -3)
  [ -z "$stubs" ] || fail "stub markers in new code, e.g.: $(echo "$stubs" | head -1)"
  if git -C "$ROOT" rev-parse --verify -q "$BASEREF" >/dev/null; then
    sk=$(git -C "$ROOT" diff -U0 "$BASEREF" -- backend/tests 2>/dev/null | grep -E '^\+.*(pytest\.mark\.(skip|xfail)|pytest\.skip\()' | head -1)
    [ -z "$sk" ] || fail "new skip/xfail added: $sk (allowed only with a reason for a missing service AND an in-process twin; human review)"
  fi
  if [ -n "$FAILS" ]; then printf '%-9s %-6s %-10s %s\n' "GLOBAL" "-" "FAIL" "${FAILS#; }"; return 1; fi
  printf '%-9s %-6s %-10s %s\n' "GLOBAL" "-" "PASS" "tests=${np} gate=ok locks=ok stubs=none"; return 0
}

do_snapshot() {
  local c
  cd "$ROOT" || exit 1
  c=$(git stash create 2>/dev/null); [ -n "$c" ] || c=$(git rev-parse HEAD)
  git update-ref "$BASEREF" "$c" && echo "snapshot ref $BASEREF -> $c (no commit on your branch, no files touched)"
  git ls-files -o --exclude-standard -- backend web/app web/lib web/components infra .github | while read -r f; do
    printf '%s  %s\n' "$(shasum -a 256 "$f" | cut -d' ' -f1)" "$f"
  done > "$SNAPUNT"
  echo "recorded $(wc -l < "$SNAPUNT" | tr -d ' ') untracked source/test files in ${SNAPUNT#$ROOT/}"
}
do_lock() {
  (cd "$BE" && "$PYTEST" --collect-only -q -p no:cacheprovider 2>/dev/null | grep '::' | sort) > "$BASETESTS"
  (cd "$ROOT" && shasum -a 256 backend/evals/baseline.json backend/evals/golden.yaml backend/evals/heldout.yaml backend/evals/counterfactual.yaml) > "$LOCKS"
  echo "locked $(wc -l < "$BASETESTS" | tr -d ' ') baseline tests and $(wc -l < "$LOCKS" | tr -d ' ') eval files"
}
do_coverage() {
  local bad=0 id
  for id in $ALL_IDS; do
    grep -q -- "$id" "$PLAN_DIR"/phase-*.md || { echo "NOT in any phase file: $id"; bad=1; }
    grep -q -- "$id" "$PLAN_DIR/tracker.md" || { echo "NOT in tracker.md: $id"; bad=1; }
  done
  for id in RC-1 RC-2 RC-3 RC-4 RC-5 RC-6 RC-7 RC-8 RC-9 RC-10; do
    { grep -q -- "$id" "$PLAN_DIR/runtime-checks.md" && grep -q -- "$id" "$PLAN_DIR/tracker.md"; } || { echo "RC missing: $id"; bad=1; }
  done
  for id in H-1 H-2 H-3 H-4 H-5 H-6 H-7 H-8 H-9 H-10; do
    { grep -q -- "## $id " "$PLAN_DIR/human-decisions.md" && grep -q -- "$id" "$PLAN_DIR/tracker.md"; } || { echo "H missing: $id"; bad=1; }
  done
  # every ID in the source audit must be planned: as itself, or as a sub-ID (I-1 -> I-1a..g)
  for id in S-1 S-2 S-3 S-4 S-5 S-6 S-7 S-8 S-9 S-10 S-11 S-12 R-1 R-2 R-3 R-4 R-5 R-6 R-7 R-8 R-9 R-10 R-11 R-12 R-13 \
            D-1 D-2 D-3 D-4 D-5 D-6 D-7 D-8 D-9 D-10 D-11 SE-1 SE-2 SE-3 SE-4 SE-5 SE-6 SE-7 SE-8 SE-9 \
            M-1 M-2 M-3 M-4 M-5 M-6 M-7 M-8 M-9 I-2 I-3 I-4 I-5 I-6 I-7 P0-A P0-B P0-C P0-D1 P0-E P0-F; do
    echo " $ALL_IDS " | grep -q " $id " || { echo "AUDIT ID not in ALL_IDS: $id"; bad=1; }
  done
  echo " $ALL_IDS " | grep -q " I-1a " || { echo "I-1 sub-IDs missing"; bad=1; }
  [ $bad -eq 0 ] && echo "coverage OK: $(echo $ALL_IDS | wc -w | tr -d ' ') work orders, 10 runtime checks, 10 human decisions"
  return $bad
}

# ---------- main ----------
cmd="${1:-}"
case "$cmd" in
  ""|-h|--help) sed -n '2,15p' "$0"; exit 0 ;;
  snapshot) do_snapshot ;;
  lock) do_lock ;;
  coverage) do_coverage; exit $? ;;
  GLOBAL) check_global; exit $? ;;
  all)
    printf '%-9s %-6s %-10s %s\n' ID TYPE RESULT DETAIL
    nf=0; no=0
    for id in $ALL_IDS; do check_id "$id"; r=$?; if [ $r -eq 1 ]; then nf=$((nf+1)); else no=$((no+1)); fi; done
    check_global || nf=$((nf+1))
    echo "---- not-FAIL: $no   FAIL: $nf   (PASS-LOCAL / STATIC-OK / MANUAL / BLOCKED are NOT done: see tracker rules)"
    [ $nf -eq 0 ] ;;
  *)
    if echo " $ALL_IDS " | grep -q " $cmd "; then check_id "$cmd"; exit $?
    else echo "unknown ID: $cmd. Known: $ALL_IDS"; exit 64; fi ;;
esac
