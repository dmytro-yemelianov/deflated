#!/bin/sh
set -u

log=$(mktemp "${TMPDIR:-/tmp}/axioms.XXXXXX") || exit 1
trap 'rm -f "$log"' EXIT HUP INT TERM

if lake env lean spec/scripts/axioms.lean >"$log" 2>&1; then
    cat "$log"
else
    status=$?
    cat "$log" >&2
    echo "axiom checker failed with status $status" >&2
    exit "$status"
fi

# Allow only Lean's standard axioms, so sorryAx, compiler trust and any
# project-defined axiom all fail. Long lists may wrap: join lines first.
if ! grep -q 'axioms' "$log"; then
    echo "axiom checker reported no theorems" >&2
    exit 1
fi
bad=$(tr '\n' ' ' <"$log" | grep -oE 'axioms: \[[^]]*' | sed 's/^axioms: \[//' |
    tr ',' '\n' | sed 's/^ *//; s/ *$//; /^$/d' |
    grep -vxE 'propext|Classical\.choice|Quot\.sound' | sort -u)
if [ -n "$bad" ]; then
    echo "a headline theorem depends on a nonstandard axiom:" >&2
    printf '%s\n' "$bad" >&2
    exit 1
fi
