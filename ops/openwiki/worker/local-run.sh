#!/usr/bin/env bash
# Run only inside a dedicated sandbox. The approved model must already be loaded.
set -euo pipefail
umask 077
if [[ $# != 2 || ! "$2" =~ ^(init|update)$ ]]; then
  printf '%s\n' 'Usage: local-run.sh /absolute/path/to/isolated-worktree init|update' >&2
  exit 2
fi
: "${OPENWIKI_MODEL_ID:?Set the approved offline model alias}"
: "${OPENAI_COMPATIBLE_API_KEY:?Use a scoped sidecar token, or ollama for isolated direct loopback}"
: "${OPENWIKI_BIN:?Set the absolute reviewed OpenWiki CLI path in the worker image}"
[[ "$1" == /* && "$OPENWIKI_BIN" == /* && -x "$OPENWIKI_BIN" ]] || exit 2
worker_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
export OPENWIKI_PROVIDER=openai-compatible
export OPENAI_COMPATIBLE_BASE_URL=http://127.0.0.1:11434/v1
export OPENWIKI_TELEMETRY_DISABLED=1 OPENWIKI_PAGE_CONCURRENCY=1
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy NO_PROXY no_proxy
unset LANGSMITH_API_KEY LANGCHAIN_API_KEY LANGCHAIN_TRACING_V2 LANGSMITH_TRACING
HOME="$(mktemp -d)"
export HOME XDG_CONFIG_HOME="$HOME/.config"
trap 'rm -rf -- "$HOME"' EXIT
cd -- "$1"
python3 "$worker_dir/probe.py"
"$OPENWIKI_BIN" code "--$2" --print
