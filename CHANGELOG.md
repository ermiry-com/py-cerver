## General
- Released pycerver 1.2.3: its packages & its image have cerver 2.1.3

## Packages
- The compiled packages & the image have cerver 2.1.3, before it was 2.1.1
- With it a multipart/form-data request with a part that has more than 16 params in its header is answered with 400
- The image has the tags 1.2.3 & 1.2: the tag latest does not move, it stays in the 1.1.28

## Tests
- Fixed the test of many starts, that could send its signal before the signals were watched
