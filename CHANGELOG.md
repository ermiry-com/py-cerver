## General
- Binding cerver 2.1b-38 in all the Dockerfiles of the images
- Binding cerver 2.1b-38 in the CIs & the script of the install
- Added the Beta 1.2b-24 changes to the incompatibility file

## Bindings
- Requiring cerver 2.1b-38 when the cerver library is loaded
- Returning if the size of the early data of TLS was accepted
- Documented the authorities & the keys of the TLS reloads
- Documented the clients that other threads can also delete
- Documented the clients that can not create or join lobbies
- Documented the resync without auth & the failed compiles
- Documented the callbacks that are empty instead of None

## Tests
- Added the integration tests of the lobbies of game cervers
