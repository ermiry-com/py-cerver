## General
- Released pycerver 1.1.8, bound to cerver 2.0b-82: the whole filenames & values of the parts of a multipart
- Updating the releases that already exist in the release & pre-release workflows instead of failing

## Bindings
- Added http_multi_part_get_original_filename, its length & the "client" filename of http_multi_part_get_file
- Added the sizes of the saved names, the content types of mov & mkv & the setter of the chunk of videos
- Added http_response_add_whitelist_cors_header_from_cerver, with the whitelist of the cerver that is given

## Tests
- Checking the new content types & the sizes of the saved names in the probe
- Added the e2e test of a long filename in UTF-8 as the client sends it
- Pinned cerver 2.0b-82 in the Dockerfiles, the workflows & cerver-install.sh
