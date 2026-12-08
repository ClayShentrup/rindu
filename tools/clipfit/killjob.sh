#!/bin/zsh
# killjob.sh MAIN_PID: SIGKILL a queued job's whole tree (pool workers stopped by cpu_gate included) and drop it from mains.txt
D=$(cd "$(dirname "$0")" && pwd)
tree(){ local p=$1; echo $p; for c in $(pgrep -P $p); do tree $c; done; }
ids=($(tree $1)); kill -9 "${ids[@]}" 2>/dev/null; grep -v "^$1$" $D/mains.txt > $D/m2; mv $D/m2 $D/mains.txt; echo "killed ${#ids[@]} processes"
