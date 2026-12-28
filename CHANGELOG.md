## General
- Released pycerver 1.2.1, for cerver 2.1 or newer: a signal always stops a service that runs cerver_start () in its main thread

## Core
- Fixed the signals that cerver_start () lost in the main thread: while it started, &, with a thread for each connection, while clients connected all the time
- A SIGINT or a SIGTERM stops the cerver at once
- The handlers of signal.signal () are called when cerver_start () returns, as before
- cerver_start () is now a function of Python, & cerver_start_wait () is the one of ctypes

## Packages
- The image has the tags 1.2.1 & 1.2: the tag latest does not move, it stays in the 1.1.28

## Docs
- Added to the guide the processes that a handler creates, & what a signal does to them
- Added the changes of the signals to the incompatibilities

## Tests
- Added the tests of the signals that stop a busy cerver, with threads & with event loops, & the ones of a Ctrl+C that is typed in a terminal
- The test of the names that went away finds the entry of the 1.2 by its name
