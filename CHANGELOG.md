## General
- Released pycerver 1.1.6, bound to cerver 2.0b-80: the stats requests & the resync of the receive

## Bindings
- Added cerver_set_stats_requests & client_request_cerver_stats with CERVER_PACKET_TYPE_STATS
- Added the CerverStatsSummary of the stats event with its schema version
- Added cerver_set_receive_resync & client_set_receive_resync with their defaults

## Tests
- Checking the size & the offsets of CerverStatsSummary & the new constants in the probe
- Added the e2e tests of the stats requests of a client to an echo cerver
- Pinned cerver 2.0b-80 in the Dockerfiles, the workflows & cerver-install.sh
