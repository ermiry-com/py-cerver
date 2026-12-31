## General
- Released pycerver 1.4b-1, for cerver 2.3: stops in two steps, times for the requests & limits for the ones that wait

## HTTP
- A route & a group can have a time for their requests, with timeout, & a handler asks how much it has left with http_receive_time_left ()
- Added http_in_time () to cut what an async handler awaits when the time of its request ends
- The requests that wait for a thread can have a time & a limit: http_cerver_set_queue_timeout (), & queue_timeout & max_parked in a pool
- The JSON encoder is reused for the responses of http_json, & their first headers are added without releasing the GIL

## Core
- Added cerver_set_stop_delay () for the stops in two steps, behind a load balancer
- Added cerver_set_stop_accept_timeout (), the time to accept the connections that wait in the port when the cerver stops
- A second SIGINT or SIGTERM in cerver_run () asks for the stop again, & it returns as soon as a cerver that fails to start does

## Packages
- It needs cerver 2.3, & the compiled packages & the image have it

## Docs
- Added the chapter of the guide about the stops & the load, & two examples
- Added the changes from 1.3b-1 to the incompatibilities, also the ones that cerver 2.2.1 to 2.3 bring

## Tests
- Added the e2e tests of the stops, the times & the limits of the requests, & of the functions that keep the GIL
