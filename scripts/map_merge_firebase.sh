#!/usr/bin/env bash
# Put the scan viewer online with Firebase (project cave-mapping), or try it all on the emulators.
#
#   scripts/map_merge_firebase.sh rules [EMAIL]     render the rules for EMAIL (default: the owner)
#   scripts/map_merge_firebase.sh test              run the rules tests on the emulators
#   scripts/map_merge_firebase.sh emulators         the viewer on a blank local Firebase (Ctrl-C stops)
#   scripts/map_merge_firebase.sh deploy [all|hosting|rules] [--dry-run]
#                                                   build, then deploy to cave-mapping (default all)
#   scripts/map_merge_firebase.sh cors              let browsers fetch scan files from Storage (once)
#
# Keys and the owner's email stay out of git. The Firebase web config is tools/map_merge/web/.env
# (copy web/.env.example), and the owner's email is OWNER_EMAIL=... in tools/map_merge/.env; both
# are gitignored. The committed rules (tools/map_merge/firebase/*.rules) are templates: every
# command renders them into tools/map_merge/firebase/.generated/ (gitignored) first.
#
# The emulators run as project demo-cave-mapping, which can't reach the real project, with the
# owner owner@example.test. They need Java 21 and the Firebase CLI (npm install -g firebase-tools).
# deploy and emulators rebuild tools/map_merge/web/build and delete its .sources, so the next
# scripts/map_merge.sh builds its own again. DRY_RUN=1 works like --dry-run.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tool="$(cd "$here/../tools/map_merge" && pwd)"
web="$tool/web"
gen="$tool/firebase/.generated"
prod=cave-mapping
demo=demo-cave-mapping
test_email=owner@example.test

die() { echo "$*" >&2; exit 1; }
usage() { sed -n '2,/^set -eo/p' "$0" | sed '$d' | sed -E 's/^# ?//'; }

# The value of KEY in a .env file. The file is read, not sourced, so nothing in it runs.
env_value() {
  local v
  v=$(sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$2[[:space:]]*=[[:space:]]*//p" "$1" | tail -n 1 | tr -d '\r')
  v="${v%"${v##*[![:space:]]}"}"
  v="${v#\"}"; v="${v%\"}"; v="${v#\'}"; v="${v%\'}"
  printf '%s' "$v"
}

owner_email() {
  [ -f "$tool/.env" ] || die "No $tool/.env: create it (it's gitignored) with the line OWNER_EMAIL=<the owner's Google email>"
  local e; e=$(env_value "$tool/.env" OWNER_EMAIL)
  [ -n "$e" ] || die "$tool/.env has no OWNER_EMAIL=...: add the owner's Google email there"
  printf '%s' "$e"
}

# Render the rule templates into firebase/.generated/ for EMAIL (never printed: it may be real).
render() {
  local email="$1" f
  [[ "$email" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]+$ ]] || die "Not an email address: '$email'"
  mkdir -p "$gen"
  for f in firestore.rules storage.rules; do
    sed "s/__OWNER_EMAIL__/$email/g" "$tool/firebase/$f" > "$gen/$f.tmp"
    if grep -q __OWNER_EMAIL__ "$gen/$f.tmp" || ! grep -qF "'$email'" "$gen/$f.tmp"; then
      rm -f "$gen/$f.tmp"; die "Couldn't render $f"
    fi
    mv "$gen/$f.tmp" "$gen/$f"
  done
}

need_firebase() {
  command -v firebase >/dev/null || die "The Firebase CLI isn't installed: npm install -g firebase-tools"
}

find_bun() {
  local bun; bun=$(command -v bun || echo "$HOME/.bun/bin/bun")
  [ -x "$bun" ] || die "The interface is built with Bun, which isn't installed. Install it (no root):
  curl -fsSL https://bun.sh/install | bash"
  printf '%s' "$bun"
}

# Install web/'s packages if bun.lock or package.json changed (the same stamp as map_merge.sh's).
web_deps() {
  local bun="$1" lock
  lock=$(cat "$web/bun.lock" "$web/package.json" | sha1sum | cut -d' ' -f1)
  if [ "$(cat "$web/node_modules/.lock-sha" 2>/dev/null)" != "$lock" ]; then
    (cd "$web" && "$bun" install --frozen-lockfile)
    echo "$lock" > "$web/node_modules/.lock-sha"
  fi
}

# Build the interface afresh into web/build with a package.json script (build, build:emulators),
# then delete build/.sources so that map_merge.sh doesn't take this build for its own.
build_web() {
  local script="$1" bun ver log run
  bun=$(find_bun)
  web_deps "$bun"
  # Bun before 1.4 quits during SvelteKit's last build step, so there Node runs Vite.
  ver=$("$bun" --version)
  run=("$bun" --bun run "$script")
  if [ "$(printf '1.4.0\n%s\n' "$ver" | sort -V | head -n 1)" != 1.4.0 ]; then
    command -v node >/dev/null || die "Bun $ver is too old to build the interface (it needs 1.4 or newer): run bun upgrade"
    run=("$bun" run "$script")
  fi
  echo "Building the interface ($script)..."
  log=$(mktemp)
  if ! (cd "$web" && "${run[@]}") >"$log" 2>&1 || [ ! -f "$web/build/index.html" ]; then
    cat "$log" >&2; rm -f "$log"
    die "The interface didn't build (see above)."
  fi
  rm -f "$log" "$web/build/.sources"
}

cmd_rules() {
  local email="${1:-}"
  [ -n "$email" ] || email=$(owner_email)
  render "$email"
  echo "Rules rendered into $gen"
}

cmd_test() {
  local bun args=""
  need_firebase
  bun=$(find_bun)
  web_deps "$bun"
  render "$test_email"
  [ $# -gt 0 ] && args=" $(printf '%q ' "$@")"
  cd "$tool"
  firebase emulators:exec --project "$demo" --only auth,firestore,storage \
    "cd web && $(printf '%q' "$bun") test ./rules-tests$args"
}

cmd_emulators() {
  need_firebase
  render "$test_email"
  build_web build:emulators
  # Say where things are once the emulators answer (their own log would scroll it away).
  (
    for _ in $(seq 240); do
      if curl -fs -o /dev/null http://localhost:5050/; then
        cat <<EOF

  The viewer on the emulators:  http://localhost:5050    (Emulator UI: http://localhost:4000)
  Project $demo: nothing here can reach the real $prod.
  map_merge.sh's local server serves this same emulator build until it rebuilds the interface
  (its next start does, since web/build has no .sources).
  To sign in as the owner ($test_email), use the emulator build's test sign-in: see docs.
  Ctrl-C stops the emulators; their data isn't kept.

EOF
        exit 0
      fi
      sleep 0.5
    done
  ) &
  local waiter=$!
  trap 'kill $waiter 2>/dev/null || true' EXIT
  cd "$tool"
  firebase emulators:start --project "$demo" --only auth,firestore,storage,hosting
}

cmd_deploy() {
  local target=all dry="" only a email
  [ -n "$DRY_RUN" ] && [ "$DRY_RUN" != 0 ] && dry=--dry-run
  for a in "$@"; do
    case "$a" in
      all|hosting|rules) target="$a" ;;
      --dry-run) dry=--dry-run ;;
      *) die "deploy: unknown argument '$a' (all, hosting, rules or --dry-run)" ;;
    esac
  done
  [ -f "$web/.env" ] || die "No $web/.env (the Firebase web config): copy web/.env.example to web/.env and fill it in from the Firebase console (Project settings → Your apps)"
  [ -f "$tool/.env" ] || die "No $tool/.env: create it (it's gitignored) with the line OWNER_EMAIL=<the owner's Google email>"
  if [ "$target" != rules ]; then
    [ -n "$(env_value "$web/.env" VITE_FIREBASE_API_KEY)" ] || die "$web/.env has no VITE_FIREBASE_API_KEY: fill it in from the Firebase console"
    [ "$(env_value "$web/.env" VITE_FIREBASE_PROJECT_ID)" = "$prod" ] || die "$web/.env's VITE_FIREBASE_PROJECT_ID isn't $prod"
  fi
  need_firebase
  email=$(owner_email)
  render "$email"
  case "$target" in
    hosting) only=hosting ;;
    rules) only=firestore:rules,firestore:indexes,storage ;;
    all) only=hosting,firestore:rules,firestore:indexes,storage ;;
  esac
  cd "$tool"
  # Deploying Firestore rules creates a missing database in nam5 (US), and a database can't move.
  if [ "$target" != hosting ] && [ -z "$dry" ] \
     && ! firebase firestore:databases:get --project "$prod" >/dev/null 2>&1; then
    die "Couldn't find $prod's Firestore database (firebase firestore:databases:get --project $prod says why).
Deploying the rules would create it in nam5 (US), for good. Create it first where you want it:
  firebase firestore:databases:create '(default)' --project $prod --location=<eur3, europe-west2, nam5, ...>"
  fi
  [ "$target" = rules ] || build_web build
  firebase deploy --project "$prod" --only "$only" $dry
}

cmd_cors() {
  local bucket email update
  [ -f "$web/.env" ] || die "No $web/.env (the Firebase web config): copy web/.env.example to web/.env and fill it in"
  bucket=$(env_value "$web/.env" VITE_FIREBASE_STORAGE_BUCKET)
  bucket="${bucket#gs://}"
  [ -n "$bucket" ] || die "$web/.env has no VITE_FIREBASE_STORAGE_BUCKET: fill it in from the Firebase console"
  email=$(owner_email)
  update=(gcloud storage buckets update "gs://$bucket" "--cors-file=$tool/firebase/cors.json" "--account=$email")
  # Only as the owner: gcloud's active account may well be someone else's.
  if command -v gcloud >/dev/null && gcloud auth list --format='value(account)' 2>/dev/null | grep -qxF "$email"; then
    "${update[@]}"
    echo "CORS set on gs://$bucket: browsers on any site may now GET its files."
  else
    echo "gcloud isn't signed in as the owner. Run these two commands (the first opens a browser):"
    echo
    echo "  gcloud auth login $(printf '%q' "$email")"
    local cmd; cmd=$(printf '%q ' "${update[@]}")
    echo "  ${cmd% }"
  fi
}

cmd="${1:-}"
[ $# -gt 0 ] && shift
case "$cmd" in
  rules) cmd_rules "$@" ;;
  test) cmd_test "$@" ;;
  emulators) cmd_emulators "$@" ;;
  deploy) cmd_deploy "$@" ;;
  cors) cmd_cors "$@" ;;
  -h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
