#!/bin/zsh
# nice 10, one thread, and a memory brake (coordinator, 2026-12-26, after a stage trace reached 48 GB): once a second the resident memory of the script and everything it started is read; any one process at 3 GB stops them all. The peak goes to mem.log
renice 10 -p $$ >/dev/null 2>&1
cd ~/rindu-work/r29; export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
"STUDIO/.venv/bin/python" -u "$@" & M=$!
tree() { local q=($1) r=(); while (( $#q )); do r+=($q); q=($(pgrep -P ${(j:,:)q})); done; print $r }
trap 'kill $(tree $M) 2>/dev/null; exit 143' TERM INT
PEAK=0
while kill -0 $M 2>/dev/null; do
  T=($(tree $M)); R=$(ps -o rss= -p ${(j:,:)T} 2>/dev/null | sort -n | tail -1); R=${R// /}; (( ${R:-0} > PEAK )) && PEAK=$R
  if (( ${R:-0} > 3000000 )); then kill -9 $T; echo "MEMORY BRAKE: $* stopped at $((R/1024)) MB" | tee -a mem.log >&2; exit 137; fi
  sleep 1 & wait $!
done
wait $M; X=$?; echo "$(date +%H:%M) peak $((PEAK/1024)) MB, exit $X: $*" >> mem.log; exit $X
