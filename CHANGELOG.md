## General
- Binding cerver 2.1b-22 in all the Dockerfiles of the images
- Binding cerver 2.1b-22 in the CIs & the script of the install
- Added the Beta 1.2b-9 changes to the incompatibilities file
- Running the integrations without the validation on 2.1b-22

## Bindings
- Added the TLS package with its settings & the certificates
- Bound the TLS of the cervers with the settings & the stats
- Bound the TLS of clients with their settings & connections
- Exporting the TLS package from the top package of cerver
- Bound the certificate of a client & routes that ask for mTLS
- Bound wss:// & the callbacks in the loop of the WebSocket

## Tests
- Probing the structures of TLS with the certificates & stats
- Checking the bindings of each TLS header of the cerver C
- Added the integration tests of the TLS of cervers & clients
- Accepting a reset as the state of closed clients on 2.1b-22

## Notes
- cerver 2.1b-22 leaves the client certificate of the settings of the routes without its default
  (`http_route_settings_init ()`): an endpoint that its memory makes ask for a certificate answers 403,
  as the multipart routes of the legacy validation do in the CI, so its integration test does not run
  with this version. On the runners, 2.1b-22 can also find a client that closed its connection as reset.
  cerver 2.1b-23 fixes the default, and pycerver 1.2b-10 runs both tests as before.
