## General
- Binding cerver 2.1b-21 in each Dockerfile of all the images
- Binding cerver 2.1b-21 in the CIs & the scripts of the install
- Using the _to_string names of HTTP in all of the examples
- Using the queues & rooms of WebSockets in the examples
- Added the Beta 1.2b-8 changes to the incompatibilities file

## Bindings
- Renamed the HTTP getters of strings to _to_string names
- Bound the getter of the lenient flags of the parser of HTTP
- Bound the method of a request that is found with its name
- Bound the queue, the targets & the rooms of WebSockets

## Tests
- Using the _to_string names of HTTP in its e2e & unit tests
- Testing the lenient getter & the method found by its name
- Probing the queues & the target structures of WebSockets
- Added the unit tests of the queue & targets of WebSocket
- Updated the e2e tests of WebSockets with rooms & queue
