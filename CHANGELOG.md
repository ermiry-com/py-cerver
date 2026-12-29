## General
- Released pycerver 1.2.2: it needs cerver 2.1.1 or newer, that has limits to the fields of a request, & it does not load with cerver 2.1

## Core
- The oldest cerver is the 2.1.1, an older one is rejected with an error that says what to install

## HTTP
- Added http_pairs_set_max () & http_pairs_get_max (), the limit of the fields of a query & of a form, HTTP_PAIRS_DEFAULT_MAX (4096) by default: a request with more is answered with 400

## Packages
- The compiled packages & the image have cerver 2.1.1, before it was 2.1
- The image has the tags 1.2.2 & 1.2: the tag latest does not move, it stays in the 1.1.28

## Docs
- Added the limits of the fields to the incompatibilities

## Tests
- Added the tests of the limits of the fields of a query & of a form
