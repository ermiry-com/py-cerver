## General
- Binding cerver 2.1b-30 in all the Dockerfiles of the images
- Binding cerver 2.1b-30 in the CIs & the script of the install
- Added the Beta 1.2b-17 changes to the incompatibility file

## Bindings
- Bound the methods for the listeners of a cerver & a helper
- Bound the getter for the listener that a connection came in
- Bound the setter for the one listener that a group serves in
- Added the listener of a group to the methods & decorators
- Bound the methods for the TLS of each listener of a cerver
- Bound the redirect to https & the HSTS header of a cerver
- Bound the method to drain a thread pool before a deadline
- Documented the drain deadline & the limit of part headers

## Examples
- Added an example of a web cerver that has many listeners

## Tests
- Probing the constants of the listeners & the https methods
- Added the integration tests for the listeners of the cervers
- Added the integration tests for the https redirects & HSTS
- Added the unit tests for the listener that a group serves in
- Added the unit test to drain a thread pool until its deadline
- Added the e2e tests of a web cerver with several listeners
- Added the e2e tests of the TLS & the pool of a HTTP client
