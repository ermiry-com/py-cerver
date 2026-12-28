## General
- Released pycerver 1.1.29, for the cervers 2.0 from 2.0.4: a signal always stops a service that runs cerver_start () in its main thread

## Core
- A SIGINT or a SIGTERM stops the cerver at once, also with many clients that connect all the time: before, some signals were lost
- The handlers of signal.signal () are called when cerver_start () returns, as before
- cerver_start () is now a function of Python, & cerver_start_wait () is the one of ctypes

## Packages
- The compiled packages & the image have cerver 2.0.11, before it was 2.0.5
- With it, when a service stops, the clients that do not read their response or that send their request slowly are cut in the end of its drain
- With it a response with a status 1xx, 204 or 304 never has a body, & a strong ETag is sent as a weak one when its body is compressed
- The image has the tags 1.1.29 & 1.1: the tag latest does not move, it stays in the 1.1.28

## Docs
- Added to the guide the processes that a handler creates, & what a signal does to them
- Fixed the chapter that measures a service: the log was empty out of the image of the tests
- Added the changes of the signals & the ones of cerver 2.0.11 to the incompatibilities

## Tests
- Added the tests of the signals that stop a busy cerver, & the ones of a Ctrl+C that is typed in a terminal
- The blocks of the guide run without the variables that only the image of the tests has
