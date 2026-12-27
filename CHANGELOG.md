## General
- Released pycerver 1.1.21, for cerver 2.0.4 or newer: a guide in the order that a service is built, & a complete service

## Docs
- Added a guide in guide/, from the install to the deployment & the metrics, with every block of its code run by the workflows
- Added the chapter of what changes for who comes from FastAPI or Flask, with the same service in the three
- Added the guide & the complete service to the README

## Examples
- The service of the examples has users, organizations with roles & their notes in MongoDB, with its tests & its image
- It uses the checked settings, the schemas, a limiter, the health listener, requests that run once & the metrics with a key
- Its deployment has two copies behind nginx, with the same secrets in both of them & a test that stops each one
- Moved examples/deployment into examples/service/deployment

## Tests
- Added the e2e tests that run every block of the guide, & the job of the guide in the tests workflow
- Added a workflow that installs a release like the first chapter of the guide does, after it is published
