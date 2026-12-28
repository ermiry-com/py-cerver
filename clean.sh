#!/bin/bash
# removes what the builds and the tests leave

find . -name __pycache__ -type d -prune -exec rm -r {} +
rm -rf build dist pycerver.egg-info
