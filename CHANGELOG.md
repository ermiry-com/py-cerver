## General
- Released pycerver 1.1.20, for cerver 2.0.4 or newer: the log of an exception & the example of the metrics of a service

## Library
- Writing the control characters of cerver_log_traceback as spaces: in the log in JSON they took the end of the message
- cerver_log_traceback never cuts a character in half, & it shows the bytes of a message that are not UTF-8
- An exception whose traceback can not be read is still written by cerver_log_traceback, with the name of its type if it has one

## Docs
- A thread that changes or reads the metrics of a cerver ends before cerver_teardown, & how to end it with cerver_run
- Added where the admin routes are, that cerver_log_set_format goes before cerver_start & functools.wraps in a signature

## Examples
- The metrics of the observability example need a key & have the format of Prometheus
- Fixed the address of the metrics in the example of the custom authentication

## Tests
- Added the tests of the control characters, the bytes & the exceptions that can not be read in the log
- Added the tests of the metrics of the examples, with their key & without it
