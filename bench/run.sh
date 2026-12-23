#!/usr/bin/env bash
# Times the original zoxide against this one on databases of 100 and 10,000 directories.
# Prints medians. Needs hyperfine 2 and Python 3. Usage: bench/run.sh [runs]
set -euo pipefail
cd "$(dirname "$0")/.."
original=${ZOXIDE:-$(command -v zoxide)}
blood build --release zoxide_cli.main -o build/zoxide
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work" _ZO_MAXAGE=4000000000

for size in 100 10000; do
  mkdir "$work/$size"
  python3 - "$size" > "$work/$size/db.txt" <<'PY'
import random, sys, time
rng, now = random.Random(1), int(time.time())
words = "api app assets bin blog build client code config core data docs infra lib notes server site src test web".split()
for i in range(int(sys.argv[1])):
    path = "/".join(["", "home", "me"] + [rng.choice(words) for _ in range(rng.randrange(1, 6))] + [f"{rng.choice(words)}{i}"])
    print(f"{now - rng.randrange(10**7):010}\t{rng.random() * 100 + 0.01:010.2f}\t{path}")
PY
  cp "$work/$size/db.txt" "$work/$size.txt"
done

# Stands in for fzf: reads the whole list and picks something.
mkdir "$work/bin"
printf '#!/bin/sh\ncat > /dev/null\nprintf "   1.0\\t/picked\\n"\n' > "$work/bin/fzf"
chmod +x "$work/bin/fzf"
export PATH="$work/bin:$PATH"

# Both use the same database. `reset` puts it back out of order before each run, so that a query has
# something to save; otherwise only the first one does.
compare() {
  local name=$1 prepare=()
  export _ZO_DATA_DIR="$work/$2"
  if [ "$3" = reset ]; then
    prepare=(--prepare "cp $work/$2.txt $work/$2/db.txt")
    shift
  fi
  shift 2
  hyperfine --shell=none --warmup 20 --runs "$runs" ${prepare[@]+"${prepare[@]}"} --export-json "build/$name.json" \
    --command-name "original $name" "$original $*" \
    --command-name "blood $name" "$PWD/build/zoxide $*"
}
runs=${1:-300}
compare init 100 init zsh
for size in 100 10000; do
  compare "query-$size" "$size" query --all code
  compare "query-save-$size" "$size" reset query --all code
  compare "list-$size" "$size" query --all --list
  compare "interactive-$size" "$size" query --all --interactive
  compare "add-$size" "$size" add /usr/local
done

python3 - build/{init,{query,query-save,list,interactive,add}-{100,10000}}.json <<'PY'
import json, os, sys
print("| Command | original | Blood | original CPU | Blood CPU |\n|---|---|---|---|---|")
for path in sys.argv[1:]:
    cells = [os.path.basename(path)[:-5]]
    results = [r["summary"] for r in json.load(open(path))["results"]]
    cells += [f"{r['time_wall_clock']['median'] * 1000:.2f} ms" for r in results]
    cells += [f"{r['time_cpu']['median'] * 1000:.2f} ms" for r in results]
    print("| " + " | ".join(cells) + " |")
PY
