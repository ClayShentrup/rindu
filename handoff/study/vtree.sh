#!/bin/zsh
# vtree.sh TARGETS: build and stamp in the scratch copy (r29/tree), one compiler at a time
sed 's#~/rindu-222#~/rindu-work/r29/tree#' ~/rindu-work/r29/b222.sh > ~/rindu-work/r29/btree.sh; zsh ~/rindu-work/r29/btree.sh $@
