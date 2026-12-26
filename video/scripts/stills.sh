#!/usr/bin/env bash
# Контрольные кадры перед полным рендером: scripts/stills.sh <CompositionId> 150 520 990 ...
set -euo pipefail
cd "$(dirname "$0")/.."
COMP="${1:?Укажи id композиции}"; shift
[[ "$COMP" =~ ^[a-zA-Z0-9-]+$ && $# -gt 0 ]]
mkdir -p out/stills
for f in "$@"; do
	[[ "$f" =~ ^[0-9]+$ ]]
	node_modules/.bin/remotion still "${REMOTION_ENTRY:-src/active.ts}" "$COMP" "out/stills/$COMP-$f.jpg" --frame="$f" --scale=0.5 --log=error
	echo "out/stills/$COMP-$f.jpg"
done
