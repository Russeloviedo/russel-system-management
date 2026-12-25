# Security Policy — Russel System Management (RSM) `v3.0.0-beta.1`

> **Beta Notice:** RSM is under active development. Certain features are experimental and conservative defaults are enforced in the public beta.

## Public Beta Safeguards

- **Local-only HTTP API**: binds exclusively to `127.0.0.1:18763` with `Host`, `Origin`, CSP, and separate read/session tokens.
- **External AI Providers Disabled by Default**: `aiChat` restricts remote providers (`openai`, `anthropic`, `claude`, `nvidia`, `gemini`) unless `RSM_ALLOW_EXTERNAL_AI=1` is explicitly set by the user. Local **Ollama** remains enabled.
- **Fail-Closed Terminal Sandbox**: Sandbox/Educational modes require working Bubblewrap (`bwrap`) with `--unshare-net` and minimal mounts; if unavailable, execution is blocked (`code=126`) rather than falling back to unisolated Bash.
- **Metadata-Only File Inspection by Default**: CIE inspects files at Level 1 (`metadata_only`) by default; structural analysis requires explicit authorization (`RSM_ALLOW_PROJECT_INSPECT=1`). Symlinks, hardlinks, `.env*`, `.ssh`, `.gnupg`, `.aws`, `ai_keys.json`, cookies, and special files are blocked via `O_NOFOLLOW` + `fstat()`.
- **Prompt Injection Framing**: inspected file names, paths, and logs are framed as untrusted data and never trigger automatic task or system modifications.

## Known Limitations

- Multi-GPU per-PCI metric correlation is still being refined on multi-card systems.
- Clean `.deb` installation has not yet been tested on fresh Ubuntu 22.04 / 24.04 VMs.
