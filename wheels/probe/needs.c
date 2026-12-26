#include <cerver/version.h>

// a library that needs libcerver.so by its name, like the ones that are linked with -l cerver
const char *needs_cerver_version (void) {

	return cerver_version_get ();

}
