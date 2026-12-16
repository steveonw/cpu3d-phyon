#!/bin/sh
# Run from a clean checkout with dependencies installed. Pass the upstream source directory.
set -eu
if [ "$#" -ne 1 ]; then
    echo "Usage: sh tests/review/reproduce.sh /path/to/alparn-cpu3d" >&2
    exit 2
fi
upstream=$(cd "$1" && pwd -P)
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$here/../.."
project=$(pwd -P)
test -f "$upstream/src/index.js" && test -f "$upstream/examples/index.json" || {
    echo 'Expected the upstream src and examples directories.' >&2
    exit 2
}
if [ -e "$upstream/.git" ]; then
    revision=$(git -C "$upstream" rev-parse HEAD)
    if [ "$revision" != 122de8a48c802065fd8a606f075f2939429d155e ]; then
        echo "Expected upstream 122de8a, got $revision" >&2
        exit 2
    fi
    git -C "$upstream" diff --quiet HEAD -- src examples package.json || {
        echo 'Use a clean upstream reference checkout.' >&2
        exit 2
    }
fi
out=$(mktemp -d "${TMPDIR:-/tmp}/cpu3d-review.XXXXXXXX")
echo "Writing new results to $out"
python build_native.py
python -m unittest -v
node reference.mjs "$upstream" "$out/reference-buffers"
python "$here/checks.py" "$project" "$out/reference-buffers" > "$out/checks.json"
python "$here/ties.py" "$project" > "$out/ties.json"
node "$here/ties.mjs" "$upstream" "$out/ties.json" > "$out/reference-ties.json"
node "$here/flags.mjs" "$upstream" > "$out/flags.json"
node "$here/motion.mjs" "$upstream" > "$out/motion.json"
echo "Fresh measurements and buffers are in $out"
python "$here/verify.py" "$out"
