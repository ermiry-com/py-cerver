## General
- Binding cerver 2.1b-29 in all the Dockerfiles of the images
- Binding cerver 2.1b-29 in the CIs & the script of the install
- Updating releases that already exist from the CI workflows
- Added the Beta 1.2b-16 changes to the incompatibility file

## Bindings
- Bound the content types for QuickTime & Matroska videos
- Bound the setter for the max size of the chunks of a video
- Bound the CORS header from the whitelist of a web cerver
- Documented the deprecation of the first API for the routes
- Documented the warning for the web cervers with threads
- Documented that 0 sets a default for the max url & header

## Examples
- Using the event loops in the web examples & the README

## Tests
- Probing the constants of the new content types for videos
- Added the e2e tests of the ranges of the videos in chunks
- Added the e2e tests of the CORS whitelist of a web cerver
