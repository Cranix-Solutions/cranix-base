#!/bin/bash
#
# Non-interactive build & OBS check-in for cranix-base.
# Based on `make dist`, but:
#   * no prompts / no vi / no xterm
#   * refuses to build unless the repo is clean and pushed
#   * writes HEAD's uuid and its changes into cranix-base.changes
#
set -euo pipefail

PACKAGE="cranix-base"
REPO="$HOME/OSC/home:pvarkoly:CRANIX/$PACKAGE"
CHANGES="$REPO/$PACKAGE.changes"
TARBALL="$REPO/$PACKAGE.tar.bz2"
AUTHOR="Peter Varkoly <pvarkoly@cephalix.eu>"

# --- must run from the cranix-base root --------------------------------------
if [ ! -f Makefile ] || [ ! -d salt ] || [ ! -d sbin ]; then
    echo "ERROR: run this from the cranix-base root." >&2
    exit 1
fi
if [ ! -d "$REPO/.osc" ]; then
    echo "ERROR: OBS working copy not found at $REPO." >&2
    exit 1
fi

# --- check: everything committed and pushed --------------------------------
if [ -n "$(git status --porcelain)" ]; then
    echo "ERROR: uncommitted changes; commit or discard them first." >&2
    git status --short >&2
    exit 1
fi
git fetch --quiet origin
UPSTREAM=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}')
LOCAL=$(git rev-parse '@')
REMOTE=$(git rev-parse '@{u}')
if [ "$LOCAL" != "$REMOTE" ]; then
    echo "ERROR: HEAD is not in sync with $UPSTREAM ($LOCAL vs $REMOTE)." >&2
    exit 1
fi
echo "OK: clean tree, HEAD $(git rev-parse --short HEAD) pushed to $UPSTREAM."
HEAD_UUID="$LOCAL"

# --- build -------------------------------------------------------------------
# Reuse the packaging recipe of `make dist`, but skip its interactive
# xterm / osc vc / osc ci steps: the changelog and the check-in are done here.
make dist OSC_CHECKIN=no
if [ ! -f "$PACKAGE.tar.bz2" ]; then
    echo "ERROR: expected build artifact $PACKAGE.tar.bz2 not found." >&2
    exit 1
fi
echo "Built $PACKAGE.tar.bz2"

# --- refresh OBS working copy and copy the tarball ---------------------------
( cd "$REPO" && osc up )
mv "$PACKAGE.tar.bz2" "$TARBALL"
echo "Wrote $TARBALL"

# --- changelog entry ---------------------------------------------------------
LAST_UUID=$(grep -m1 -oE '^- [0-9a-f]{40}' "$CHANGES" | awk '{print $2}' || true)
if [ -n "$LAST_UUID" ] && git cat-file -e "${LAST_UUID}^{commit}" 2>/dev/null; then
    RANGE="${LAST_UUID}..HEAD"
else
    RANGE="HEAD"
fi

ENTRY=$(mktemp)
{
    echo "-------------------------------------------------------------------"
    echo "$(LC_ALL=C date -u) - $AUTHOR"
    echo
    echo "- $HEAD_UUID"
    git log --reverse --format='%H' "$RANGE" | while read -r sha; do
        echo "  o $(git log -1 --format='%s' "$sha")"
        body=$(git log -1 --format='%b' "$sha")
        if [ -n "$body" ]; then
            echo
            printf '%s\n' "$body" | awk '{ if (length($0)>0) print "    "$0; else print "" }'
        fi
    done
} > "$ENTRY"

cat "$ENTRY" "$CHANGES" > "$CHANGES.new"
mv "$CHANGES.new" "$CHANGES"
rm -f "$ENTRY"
echo "Updated $CHANGES"

# --- check-in ----------------------------------------------------------------
( cd "$REPO" && osc ci -n )
echo "Checked in."
