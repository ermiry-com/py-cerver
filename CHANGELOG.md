## General
- Released pycerver 1.2b-35, for cerver 2.1b-41 or newer: an authentication that returns False rejects
- To check before the update: the functions that authenticate in a service return the number 0 to accept, not False

## HTTP
- An authentication that returns False rejects, with an HttpAuthenticationHandler, an HttpAuthResponseHandler or a Delegate created by callback_wrap ()
- Rejecting the generators, the iterators & the futures that a param validator or an on_upgrade of a WebSocket returns, like what is async

## Threads
- A Worker, a WorkerManager, a WebSocketReference & an HttpTestClient are released only one time when a signal interrupts their release

## Docs
- Fixed the result of an HttpAuthenticationHandler in the README
- Added the changes of the authentications, the validators & the workers to the incompatibilities

## Tests
- Added the tests of an authentication that returns False or True, of the results that did not run yet & of the interrupted releases
