## General
- Released pycerver 1.2b-37, for cerver 2.1, from its beta 2.1b-41: a service always stops when it gets a SIGINT or a SIGTERM

## Core
- Fixed a signal that could hang cerver_run () for ever, when it arrived in the moment of its wait that has a lock, or right after another signal

## Docs
- Added the change of cerver_run () to the incompatibilities
- The README & the guide say that it is also for cerver 2.1, & the README the cervers that pycerver 1.0 & 1.1 take

## Tests
- Added the test of a signal in every line of the wait of cerver_run ()
- The test of the stop with SIGTERM does not send a SIGINT too
