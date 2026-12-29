## General
- Released pycerver 1.2.4: a response takes less CPU when many threads work at once

## HTTP
- The short C functions that every response uses keep the GIL, each release of it was a switch of threads
- With 8 connections that are reused it answered from 28 to 40 % more requests than 1.2.2, & from 4 to 11 % more with new ones

## Packages
- The compiled packages & the image have cerver 2.1.3, as in 1.2.3
- The image has the tags 1.2.4 & 1.2: the tag latest does not move, it stays in the 1.1.28

## Tests
- Added the e2e tests of a process that stops while many threads create & release responses
