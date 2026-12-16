#!/bin/sh
# Run these probes from a trusted, clean source copy with assertions enabled.
set -eu
if [ "$#" -ne 1 ]; then
    echo 'Usage: sh tests/round2/reproduce.sh /path/to/alparn-cpu3d' >&2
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
python -c 'import sys; sys.exit(0 if __debug__ else "Enable Python assertions first.")'
out=$(mktemp -d "${TMPDIR:-/tmp}/cpu3d-round2.XXXXXXXX")
echo "Writing measurements to $out"
python build_native.py
python -m unittest -v
node "$project/reference.mjs" "$upstream" "$out/buffers"
python "$here/compare.py" "$project" "$out/buffers" > "$out/compare.json"
for n in 1 8
do
    OMP_DYNAMIC=FALSE OMP_NUM_THREADS=$n python "$here/depth.py" "$project" "$upstream" > "$out/depth-$n.json"
done
node "$here/bounds.mjs" "$upstream" > "$out/bounds.json"
OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 python "$here/png.py" "$project" > "$out/png.json"
OMP_NUM_THREADS=8 python "$here/runs.py" "$project" > "$out/runs.json"
echo "Fresh measurements and buffers are in $out"
python "$here/verify.py" "$out"
