# Sourced by the VHS tapes (Hidden) to isolate recording state.
# Points HOME at a scratch dir so hook_state.json, bookshelf/polyglot config,
# and ~/.claude are throwaway — real user state is never read or written.
# Usage: source record_env.sh [polyglot-pair-id]

export HOME="$(mktemp -d /tmp/vhs-home-XXXXXX)"

if [ -n "$1" ]; then
  mkdir -p "$HOME/Library/Application Support/polyglot"
  printf '{"active_pair_id": "%s"}\n' "$1" > "$HOME/Library/Application Support/polyglot/config.json"
fi
