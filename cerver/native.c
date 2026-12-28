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
static PyObject *view_text (const CerverHttpView view) {

	if (!view.data) Py_RETURN_NONE;

	return PyUnicode_DecodeUTF8 (view.data, (Py_ssize_t) view.length, "surrogateescape");

}

#define CONTEXT_VIEW_GETTER(name, method)								\
	static PyObject *context_get_##name (Context *self, void *closure) {	\
		(void) closure;													\
		return context_check (self) ? view_text (native.method (self->context)) : NULL;	\
	}

CONTEXT_VIEW_GETTER (path, cerver_http_request_path)
CONTEXT_VIEW_GETTER (query_string, cerver_http_request_query)
CONTEXT_VIEW_GETTER (id, cerver_http_request_id)
CONTEXT_VIEW_GETTER (client_ip, cerver_http_request_client_ip)
CONTEXT_VIEW_GETTER (peer_ip, cerver_http_request_peer_ip)

static PyObject *context_get_method (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? PyUnicode_InternFromString (
		native.cerver_http_method_to_string (native.cerver_http_request_method (self->context))
	) : NULL;

}

static PyObject *context_get_client_is_gone (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? PyBool_FromLong (native.cerver_http_context_client_is_gone (self->context)) : NULL;

}

static PyObject *context_get_is_secure (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? PyBool_FromLong (native.cerver_http_context_is_secure (self->context)) : NULL;

}

static PyObject *context_get_is_answered (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? PyBool_FromLong (self->response != NATIVE_RESPONSE_NONE) : NULL;

}

static PyObject *context_get_route (Context *self, void *closure) {

	(void) closure;

	return PyLong_FromSsize_t (self->route);

}

// takes the references of the key and of the value, also when it fails
static int pairs_set (PyObject *pairs, PyObject *key, PyObject *value) {

	const int result = (key && value) ? PyDict_SetItem (pairs, key, value) : -1;

	Py_XDECREF (key);
	Py_XDECREF (value);

	return result;

}

// the collector could have run code that already filled it, that one stays
static void member_fill (PyObject **member, PyObject *value) {

	if (*member) Py_XDECREF (value);
	else *member = value;

}

static PyObject *context_get_params (Context *self, void *closure) {

	(void) closure;

	if (!context_check (self)) return NULL;

	if (!self->params) {
		self->views += 1;

		PyObject *params = PyDict_New ();

		const unsigned int count = native.cerver_http_request_params_count (self->context);
		for (unsigned int idx = 0; params && (idx < count); idx++) {
			if (pairs_set (
				params,
				PyUnicode_FromString (native.cerver_http_request_param_name_at (self->context, idx)),
				view_text (native.cerver_http_request_param_at (self->context, idx))
			)) Py_CLEAR (params);
		}

		member_fill (&self->params, params);

		context_release (self);
	}

	return Py_XNewRef (self->params);

}

typedef CerverHttpView (*NativePairAt) (const CerverHttpContext *, const size_t, CerverHttpView *);

// of a key that is repeated the first value stays, the one that cerver returns for it
static PyObject *context_pairs (Context *self, const size_t count, const NativePairAt pair_at) {

	// the collector can run code of Python here, and that code another thread
	self->views += 1;

	PyObject *pairs = PyDict_New ();

	for (size_t idx = 0; pairs && (idx < count); idx++) {
		CerverHttpView key = { 0 };
		const CerverHttpView value = pair_at (self->context, idx, &key);

		PyObject *name = view_text (key);
		const int found = name ? PyDict_Contains (pairs, name) : -1;
		if (found) Py_XDECREF (name);

		if ((found < 0) || (!found && pairs_set (pairs, name, view_text (value)))) Py_CLEAR (pairs);
	}

	context_release (self);

	return pairs;

}

static PyObject *context_get_query (Context *self, void *closure) {

	(void) closure;

	if (!context_check (self)) return NULL;

	if (!self->query) {
		member_fill (&self->query, context_pairs (
			self,
			native.cerver_http_request_query_values_count (self->context),
			native.cerver_http_request_query_value_at
		));
	}

	return Py_XNewRef (self->query);

}

static PyObject *context_get_form (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? context_pairs (
		self,
		native.cerver_http_request_form_values_count (self->context),
		native.cerver_http_request_form_value_at
	) : NULL;

}

static PyObject *context_get_body (Context *self, void *closure) {

	(void) closure;

	if (!context_check (self)) return NULL;

	Body *body = PyObject_New (Body, &BodyType);
	if (!body) return NULL;

	const CerverHttpView view = native.cerver_http_request_body (self->context);

	body->owner = (Context *) Py_NewRef ((PyObject *) self);
	body->data = view.data ? view.data : "";
	body->length = view.data ? (Py_ssize_t) view.length : 0;

	self->views += 1;

	PyObject *memory = PyMemoryView_FromObject ((PyObject *) body);
	Py_DECREF (body);

	return memory;

}

static PyObject *context_body_copy (Context *self, PyObject *unused) {

	(void) unused;

	if (!context_check (self)) return NULL;

	const CerverHttpView view = native.cerver_http_request_body (self->context);

	return PyBytes_FromStringAndSize (view.data ? view.data : "", view.data ? (Py_ssize_t) view.length : 0);

}

static PyObject *context_header (Context *self, PyObject *args) {

	const char *name = NULL;
	PyObject *missing = Py_None;
	if (!PyArg_ParseTuple (args, "s|O:header", &name, &missing) || !context_check (self)) return NULL;

	const CerverHttpView view = native.cerver_http_request_header_with_name (self->context, name);

	return view.data ? view_text (view) : Py_NewRef (missing);

}

// the names that cerver keeps for itself: only it says where a response ends
static const char *native_managed_headers[] = { "Connection", "Content-Length", "Transfer-Encoding" };

#define NATIVE_MANAGED_HEADERS		(sizeof (native_managed_headers) / sizeof (native_managed_headers[0]))

// the rules of cerver: it is told now, and not when the handler already ended
static bool field_is_valid (const char *name, const char *value) {

	const size_t length = strlen (name);

	bool valid = length && (length <= HTTP_HEADER_NAME_MAX)
		&& (strspn (
			name, "!#$%&'*+-.^_`|~0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
		) == length)
		&& !strpbrk (value, "\r\n");

	for (size_t idx = 0; valid && (idx < NATIVE_MANAGED_HEADERS); idx++) {
		valid = (strcasecmp (name, native_managed_headers[idx]) != 0);
	}

	return valid;

}

// returns 1 with an exception when it could not be added
static int context_add_field (Context *self, const char *name, const char *value, const bool adds) {

	if (!context_check (self)) return 1;

	if (!field_is_valid (name, value)) {
		(void) PyErr_Format (PyExc_ValueError, "the header %s can not be set with that value", name);
		return 1;
	}

	if (!self->headers) member_fill (&self->headers, PyList_New (0));

	PyObject *field = self->headers ? Py_BuildValue ("(yyO)", name, value, adds ? Py_True : Py_False) : NULL;
	const int result = (field && context_check (self) && self->headers) ? PyList_Append (self->headers, field) : -1;
	Py_XDECREF (field);

	return result ? 1 : 0;

}

static PyObject *context_field (Context *self, PyObject *args, const bool adds) {

	const char *name = NULL, *value = NULL;
	if (!PyArg_ParseTuple (args, "ss", &name, &value) || context_add_field (self, name, value, adds)) return NULL;

	Py_RETURN_NONE;

}

static PyObject *context_set_header (Context *self, PyObject *args) {

	return context_field (self, args, false);

}

static PyObject *context_add_header (Context *self, PyObject *args) {

	return context_field (self, args, true);

}

// whether the application chose the content type. It only reads, it is also called without the GIL
static bool headers_have_type (PyObject *headers) {

	const Py_ssize_t count = headers ? PyList_GET_SIZE (headers) : 0;

	bool found = false;
	for (Py_ssize_t idx = 0; !found && (idx < count); idx++) {
		PyObject *field = PyList_GET_ITEM (headers, idx);

		found = !strcasecmp (PyBytes_AS_STRING (PyTuple_GET_ITEM (field, 0)), "Content-Type");
	}

	return found;

}

static PyObject *context_json (Context *self, PyObject *unused) {

	PyObject *body = context_body_copy (self, unused);
	PyObject *text = body ? PyUnicode_FromEncodedObject (body, "utf-8", "strict") : NULL;
	PyObject *value = text ? PyObject_CallOneArg (native_json_decode, text) : NULL;
	Py_XDECREF (text);
	Py_XDECREF (body);

	// the client did it, like any other body that is not valid
	if (!value && PyErr_ExceptionMatches (PyExc_RecursionError)) {
		PyErr_Clear ();
		PyErr_SetString (PyExc_ValueError, "the JSON of the body has too many levels");
	}

	return value;

}
