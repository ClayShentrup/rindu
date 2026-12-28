# Start here

This branch is unfinished work, handed over on 2026-12-27 from one coding agent to another. It is not a release and must not be merged as it is.

Read in this order:
1. `handoff/RULES.md`: the owner's rules, and the previous agent's limits, which you may change.
2. `handoff/HANDOFF.md`: this amp's goal, what is decided, proven and open, the next steps, and how to set up a Linux machine.

## All four amps

| Amp | Repo | Branch | Released | In work | Order |
|---|---|---|---|---|---|
| Rindu | ClayShentrup/rindu | `handoff/2.3.0` | 2.2.1 | 2.3.0 | 1, closest to done |
| Hanwell | ClayShentrup/hanwell | `handoff/1.4` (the full plug-in project, older: `handoff/1.4-release-tree`) | 1.3.2 | 1.4 | 2 |
| Rickhouse | ClayShentrup/rickhouse | `handoff/1.0` | none | 1.0 | 3 |
| Unterholz UH-20 | ClayShentrup/unterholz-uh20 | `handoff/0.5.0` (preamp and engine: `handoff/0.5.0-preamp`) | 0.4.1 | 0.5.0 | 4 |

Shared code: ClayShentrup/rootstock, branch `fast-j201-knee-tail` (UH-20 and Hanwell 1.4 need it; it has to be merged there before either is released).
The newest shared test suite is in the Rickhouse branch under `handoff/engine/suite`.

## Good to know
- Commit hashes in the notes may not exist here: some branches are one snapshot, because the working history stayed on the owner's machine. The snapshot is the newest state named in the notes.
- "The coordinator" in the notes was the previous agent. Those decisions are now yours, inside the owner's rules.
- Pushing runs CI. Put `[skip ci]` in the message of a commit that isn't meant to pass yet.
- Sound can't be judged in the cloud. Mac and Windows plug-in builds come from CI.

## Questions waiting for the owner (none blocks work)
- UH-20 at Drive 10: a clear singing lead (the current plan), or as heavy as 0.4.1?
- Rindu: "Kintsugi Station" is a dedication; keep it unless told otherwise.
- Rootstock: the branch above needs the owner's OK to merge.
