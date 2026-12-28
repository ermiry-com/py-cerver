## General
- Released pycerver 1.2, the stable version of the 1.2 line, for cerver 2.1: event loops, HTTP/2, TLS, WebSockets, a client of HTTP requests, named pools & bodies that are read by pieces
- A service of the 1.1 has to change eleven names & to update its cerver: the chapter 9 of the guide does it step by step

## Core
- The oldest cerver is the 2.1, its betas are rejected with an error that says what to install

## HTTP
- Fixed redirect (): a location that does not fit in the headers is an error & nothing is sent, before it was a redirect without its Location
- redirect () raises ValueError for a location with a NUL, that was cut there

## Packages
- The compiled packages have the cerver 2.1 inside, & the release has them with their sums
- The image is `ermiry/pycerver:1.2`, built with the cerver 2.1. `ermiry/pycerver:latest` is not moved: it stays in the 1.1 line, for the images that are built from it without a version

## Docs
- Added the chapter of the guide that updates a service from pycerver 1.1
- Added one entry with every incompatibility from 1.1.28 to 1.2, & the ones of the versions 1.1.1 to 1.1.29
- Fixed the chapter that measures a service: the log was empty out of the image of the tests
- The wiki is published with an own step, that also removes the pages that the docs do not have

## Tests
- Added the tests of the redirects that can not be sent, of the responses that cerver leaves unsent & of the routes that ask for the certificate of the client
