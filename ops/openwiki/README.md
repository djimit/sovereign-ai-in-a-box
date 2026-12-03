# OpenWiki recovery mode

The previous cloud refresh is suspended. The scheduled job is a synthetic
policy canary, not a document refresh, and it has no repository write or OIDC
permissions. The reusable workflow fetches this public test harness by
commit SHA without checking out the calling repository. Tests use synthetic
Git worktrees and loopback HTTP mocks, never cloud models or provider keys.

## Local validation

Use a disposable source worktree on a trusted host with effective outbound
isolation. For private repositories keep the complete worktree, output,
logs and runtime state in the approved local environment. Run Ollama in
local-only mode on loopback with cloud access disabled and denied at the
network layer, or use a loopback sidecar to an approved private inference
service. Preload the reviewed model. This script does not add a runner,
install a service, change credentials, or publish anything.

`worker/local-run.sh /absolute/path/to/worktree init|update` uses the reviewed
CLI at the absolute `OPENWIKI_BIN` path and the approved alias from
`OPENWIKI_MODEL_ID`. A separately provisioned sidecar can use a scoped
credential from `OPENAI_COMPATIBLE_API_KEY`. The string `ollama` is suitable
only as an SDK placeholder for a directly isolated local Ollama process,
not as an authentication control. The script runs a synthetic tool-call
probe before starting the CLI. Keep logs local.

Use `tests/fixture` for `init` and `update`. The test facts are a pending
queue limit of seven and the marker `ARCHIVE_READY`. Change the limit to
nine for an update. Verify source evidence and that all planned pages finish
without skips. Run again without a source change to establish a baseline
for no-op behaviour. Do not infer completion from an exit code alone.

The read-only staged-diff helper `worker/gate.py` requires a receipt from a
trusted, isolated supervisor, not from the generator. It rejects mismatched
commits, incomplete plans, unsupported paths and symlinks. The allowlist it
emits excludes runtime metadata and suppresses timestamp-only changes. Its
output is not yet wired to an automated publisher. Restarting scheduled
content refresh requires a verified local worker and a tested
version-specific receipt adapter, then isolated publication with a
separate least-privilege identity.
