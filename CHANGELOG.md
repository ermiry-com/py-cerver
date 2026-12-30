## General
- Released pycerver 1.3b-1, for cerver 2.2: async handlers, live events & works that run after the response

## HTTP
- A handler can be a coroutine: its request waits without a thread, in one loop of asyncio for the process
- Added http_after () to run a function once its request ended, without making the client wait
- Added the live events, with Server-Sent Events: a stream for each client, channels & their limits
- Added the bindings of the responses that a handler defers & any thread completes later

## Core
- A SIGINT or a SIGTERM that comes while cerver_start () starts to watch them asks for one stop, they are blocked until it does
- Added cerver_set_poll_send_timeout_milliseconds (), the time that a send of the main poll waits for a client
- It has everything of 1.2.4, also the short C functions that keep the GIL

## Packages
- It needs cerver 2.2, & the compiled packages & the image have it

## Docs
- Added the changes from 1.2.4 to the incompatibilities, also the ones that cerver 2.1.5 brings
- Added the chapter of the guide that updates a service of pycerver 1.1

## Tests
- Added the e2e tests of the async handlers & the live events, & of their stops
