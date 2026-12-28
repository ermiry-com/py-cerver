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

#pragma region context

typedef struct Context {

	PyObject_HEAD

	// NULL when the request was completed: it is of another request then
	CerverHttpContext *context;

	Queue *queue;
	Py_ssize_t route;

	// the views of the body that are alive: the request is not completed under them
	Py_ssize_t views;

	// the handler ended, nothing of the request can be used anymore
	bool closed;

	int status;

	NativeResponse response;
	PyObject *data;

	// the headers of the response, that are given to cerver when the handler ends: an error does not have them
	PyObject *headers;

	// made the first time that they are asked for
	PyObject *params;
	PyObject *query;

	// what the middlewares leave for the handler
	PyObject *user;
	PyObject *state;

} Context;

typedef struct Body {

	PyObject_HEAD

	Context *owner;

	const char *data;
	Py_ssize_t length;

} Body;

static PyTypeObject ContextType;
static PyTypeObject BodyType;

static bool context_check (const Context *self) {

	if (self->closed) {
		PyErr_SetString (native_context_error, "the request of this context already ended");
	}

	return !self->closed;

}

static bool native_status_check (const long status) {

	const bool valid = (status >= NATIVE_STATUS_OK) && (status <= NATIVE_STATUS_LAST);
	if (!valid) PyErr_SetString (PyExc_ValueError, "the status of a response goes from 200 to 599");

	return valid;

}

static void context_complete (Context *self) {

	CerverHttpContext *context = self->context;
	self->context = NULL;

	if (context) {
		self->queue->active -= 1;
		(void) native.cerver_http_context_complete (context);
	}

}

// ends a use of the memory of the request, the last one after its handler completes it
static void context_release (Context *self) {

	self->views -= 1;
	if (self->closed && !self->views) context_complete (self);

}

static void context_clear (Context *self) {

	Py_CLEAR (self->data);
	Py_CLEAR (self->headers);
	Py_CLEAR (self->params);
	Py_CLEAR (self->query);
	Py_CLEAR (self->user);
	Py_CLEAR (self->state);

}

// a context that no exchange got back, like the one of a thread that ended: cerver answers it with 500
static void context_dealloc (Context *self) {

	self->closed = true;
	context_complete (self);
	context_clear (self);
	Py_DECREF ((PyObject *) self->queue);

	Py_TYPE (self)->tp_free ((PyObject *) self);

}

static Context *context_create (Queue *queue, CerverHttpContext *pointer) {

	Context *self = PyObject_New (Context, &ContextType);
	if (self) {
		(void) memset ((char *) self + sizeof (PyObject), 0, sizeof (Context) - sizeof (PyObject));

		self->context = pointer;
		self->queue = (Queue *) Py_NewRef ((PyObject *) queue);
		queue->active += 1;

		self->status = NATIVE_STATUS_OK;
		self->route = ((const NativeRoute *) native.cerver_http_context_endpoint_custom_data (pointer))->index;
	}

	return self;

}

// what a client sends is not always utf-8: its bytes are kept, like the paths of the os module
