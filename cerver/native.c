/*
 * The path of a request between cerver and Python: the external pool that the threads of Python take from, the
 * context that they get, and the view of its body.
 *
 * It is not linked with cerver: the functions are looked for in the library that ctypes already opened, a second
 * copy would have its own state. Everything of a context changes with the GIL; what runs without it (the wait for a
 * request, and sending a response) only uses a context that nobody else has.
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>

#include <sys/stat.h>

#include <dlfcn.h>

#include <cerver/http/core/context.h>
#include <cerver/http/core/pool.h>
#include <cerver/http/headers/types.h>
#include <cerver/http/requests/request.h>
#include <cerver/http/responses/response.h>

#define NATIVE_STATUS_OK			200
#define NATIVE_STATUS_NO_CONTENT		204
#define NATIVE_STATUS_NOT_MODIFIED		304
#define NATIVE_STATUS_NOT_FOUND		404
#define NATIVE_STATUS_LAST			599

typedef enum NativeResponse {

	NATIVE_RESPONSE_NONE	= 0,
	NATIVE_RESPONSE_TEXT	= 1,
	NATIVE_RESPONSE_JSON	= 2,
	NATIVE_RESPONSE_BYTES	= 3,
	NATIVE_RESPONSE_FILE	= 4

} NativeResponse;

static PyObject *native_context_error = NULL;

// the decoder of the bodies and the encoder of the responses, set by configure ()
static PyObject *native_json_decode = NULL;
static PyObject *native_json_encode = NULL;

#pragma region library

// the functions of cerver that every request uses, name and pointer
#define NATIVE_FUNCTIONS_MAP(XX)							\
	XX (cerver_http_context_endpoint_custom_data)			\
	XX (cerver_http_context_client_is_gone)					\
	XX (cerver_http_pool_take)								\
	XX (cerver_http_context_is_secure)						\
	XX (cerver_http_context_complete)						\
	XX (cerver_http_method_to_string)						\
	XX (cerver_http_request_method)							\
	XX (cerver_http_request_path)							\
	XX (cerver_http_request_query)							\
	XX (cerver_http_request_id)								\
	XX (cerver_http_request_client_ip)						\
	XX (cerver_http_request_peer_ip)						\
	XX (cerver_http_request_params_count)					\
	XX (cerver_http_request_param_at)						\
	XX (cerver_http_request_param_name_at)					\
	XX (cerver_http_request_query_values_count)				\
	XX (cerver_http_request_query_value_at)					\
	XX (cerver_http_request_header_with_name)				\
	XX (cerver_http_request_body)							\
	XX (cerver_http_request_form_values_count)				\
	XX (cerver_http_request_form_value_at)					\
	XX (cerver_http_response_set_status)					\
	XX (cerver_http_response_set_header_with_name)			\
	XX (cerver_http_response_add_header_with_name)			\
	XX (cerver_http_response_send)							\
	XX (cerver_http_response_send_text)						\
	XX (cerver_http_response_send_json)						\
	XX (cerver_http_response_send_file)						\
	XX (cerver_http_response_send_json_error)

static struct {

	#define XX(name) __typeof__ (&name) name;
	NATIVE_FUNCTIONS_MAP (XX)
	#undef XX

	bool loaded;

} native;

static int native_function_load (void *library, const char *name, void *function) {

	void *symbol = dlsym (library, name);
	if (symbol) (void) memcpy (function, &symbol, sizeof (void *));
	else (void) PyErr_Format (PyExc_ImportError, "the cerver that is loaded does not have %s ()", name);

	return symbol ? 0 : 1;

}

// load (handle): the handle of the library, the one that ctypes got from dlopen ()
static PyObject *native_load (PyObject *self, PyObject *handle) {

	(void) self;

	void *library = PyLong_AsVoidPtr (handle);
	if (!library) {
		if (!PyErr_Occurred ()) PyErr_SetString (PyExc_ValueError, "the handle of the library is NULL");
		return NULL;
	}

	#define XX(name) if (native_function_load (library, #name, &native.name)) return NULL;
	NATIVE_FUNCTIONS_MAP (XX)
	#undef XX

	native.loaded = true;

	Py_RETURN_NONE;

}

#pragma endregion

#pragma region queue

struct Queue;

// what an endpoint has as its custom data
typedef struct NativeRoute {

	struct Queue *queue;
	Py_ssize_t index;

	struct NativeRoute *next;

} NativeRoute;

typedef struct Queue {

	PyObject_HEAD

	// the external pool of cerver, that the application releases after this
	HttpPool *pool;

	NativeRoute *routes;

	// the requests that were taken and are not completed, changed with the GIL
	Py_ssize_t active;

} Queue;

#pragma endregion
