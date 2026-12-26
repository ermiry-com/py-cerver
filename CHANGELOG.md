## General
- Released pycerver 1.1.14, for cerver 2.0.2 or newer: the settings of a service, checked when it starts
- Added cerver.settings, with Settings, that reads the variables of a service & reports every wrong one at once
- Reporting each variable by its name & never with its value, also in the error of a value of another type
- Added Secret, a value that is never printed, formatted or serialized; reveal () returns it
- Added setting_str, setting_int, setting_float, setting_bool, setting_secret, setting_choice & setting_list
- Reading a variable from the file that NAME_FILE names, without the mark at its start & one new line at its end
- Checking the default of each setting when it is declared, & describing them all with Settings.describe ()

## Tests
- Added the tests of the settings & their example, that also load the module without libcerver
