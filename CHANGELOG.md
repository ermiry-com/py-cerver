## General
- Released pycerver 1.1.7, bound to cerver 2.0b-81: the stats requests with some of the fields

## Bindings
- Added client_request_cerver_stats_with_fields with the CERVER_STATS_FIELD bits
- Added the CerverStatsRequest of a stats request with its schema version

## Tests
- Checking the size & the offset of CerverStatsRequest & the new constants in the probe
- Added the e2e test of a stats request with some fields to an echo cerver
- Pinned cerver 2.0b-81 in the Dockerfiles, the workflows & cerver-install.sh
