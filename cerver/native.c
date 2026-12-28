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

static int context_can_respond (const Context *self) {

	const bool open = context_check (self);
	if (open && (self->response != NATIVE_RESPONSE_NONE)) {
		PyErr_SetString (native_context_error, "this request already has a response");
	}

	return open && (self->response == NATIVE_RESPONSE_NONE);

}

// keeps a response, that is sent without the GIL when the handler ends; it takes the reference of the data, that is
// NULL when it failed. It is checked again: to encode a value runs code of Python
static PyObject *context_respond (Context *self, const NativeResponse response, PyObject *data, const int status) {

	if (!data || !context_can_respond (self)) {
		Py_XDECREF (data);
		return NULL;
	}

	if (status) {
		if (!native_status_check (status)) {
			Py_DECREF (data);
			return NULL;
		}

		self->status = status;
	}

	self->response = response;
	self->data = data;

	Py_RETURN_NONE;

}

static char *context_text_names[] = { "text", "status", NULL };

static PyObject *context_send_text (Context *self, PyObject *args, PyObject *kwargs) {

	PyObject *text = NULL;
	int status = 0;
	if (!PyArg_ParseTupleAndKeywords (args, kwargs, "U|i:send_text", context_text_names, &text, &status)) return NULL;

	// a value of a request can have what utf-8 can not
	return context_respond (
		self, NATIVE_RESPONSE_TEXT, PyUnicode_AsEncodedString (text, "utf-8", "replace"), status
	);

}

static char *context_json_names[] = { "value", "status", NULL };

static PyObject *context_send_json (Context *self, PyObject *args, PyObject *kwargs) {

	PyObject *value = NULL;
	int status = 0;
	if (
		!PyArg_ParseTupleAndKeywords (args, kwargs, "O|i:send_json", context_json_names, &value, &status)
		|| !context_can_respond (self)
	) return NULL;

	PyObject *text = PyObject_CallOneArg (native_json_encode, value);

	// what utf-8 can not have is escaped like \ud800, that is also how JSON does it
	PyObject *data = text ? PyUnicode_AsEncodedString (text, "utf-8", "backslashreplace") : NULL;
	Py_XDECREF (text);

	return context_respond (self, NATIVE_RESPONSE_JSON, data, status);

}

static char *context_bytes_names[] = { "data", "content_type", "status", NULL };

static PyObject *context_send_bytes (Context *self, PyObject *args, PyObject *kwargs) {

	PyObject *data = NULL;
	const char *content_type = NULL;
	int status = 0;
	if (
		!PyArg_ParseTupleAndKeywords (args, kwargs, "O|si:send_bytes", context_bytes_names, &data, &content_type, &status)
		|| !context_can_respond (self)
	) return NULL;

	// a number is not a body: bytes (5) would be five zeros
	PyObject *copy = PyObject_CheckBuffer (data) ? PyBytes_FromObject (data) : PyErr_Format (
		PyExc_TypeError, "send_bytes () takes bytes or a buffer, not %s", Py_TYPE (data)->tp_name
	);

	if (!content_type && !headers_have_type (self->headers)) content_type = "application/octet-stream";

	if (copy && content_type && context_add_field (self, "Content-Type", content_type, false)) Py_CLEAR (copy);

	return context_respond (self, NATIVE_RESPONSE_BYTES, copy, status);

}

static char *context_file_names[] = { "path", "status", NULL };

static PyObject *context_send_file (Context *self, PyObject *args, PyObject *kwargs) {

	PyObject *path = NULL;
	int status = 0;
	if (!PyArg_ParseTupleAndKeywords (
		args, kwargs, "O&|i:send_file", context_file_names, PyUnicode_FSConverter, &path, &status
	)) return NULL;

	return context_respond (self, NATIVE_RESPONSE_FILE, path, status);

}

// forgets the response that was not sent yet and its headers, for the error of a handler that had already answered
static PyObject *context_reset (Context *self, PyObject *unused) {

	(void) unused;

	if (!context_check (self)) return NULL;

	self->response = NATIVE_RESPONSE_NONE;
	self->status = NATIVE_STATUS_OK;
	Py_CLEAR (self->headers);
	Py_CLEAR (self->data);

	Py_RETURN_NONE;

}

// how many views of its body are alive, also after the request ended
static PyObject *context_get_views (Context *self, void *closure) {

	(void) closure;

	return PyLong_FromSsize_t (self->views);

}

static PyObject *context_get_status (Context *self, void *closure) {

	(void) closure;

	return context_check (self) ? PyLong_FromLong (self->status) : NULL;

}

static int context_set_status (Context *self, PyObject *value, void *closure) {

	(void) closure;

	if (!context_check (self)) return -1;

	if (!value) {
		PyErr_SetString (PyExc_AttributeError, "the status can not be deleted");
		return -1;
	}

	const long status = PyLong_AsLong (value);
	if (PyErr_Occurred ()) return -1;

	if (!native_status_check (status)) return -1;

	self->status = (int) status;

	return 0;

}

// the closure is the offset of the member
static PyObject *context_get_member (Context *self, void *closure) {

	if (!context_check (self)) return NULL;

	PyObject *value = *(PyObject **) ((char *) self + (size_t) closure);

	return Py_NewRef (value ? value : Py_None);

}

static int context_set_member (Context *self, PyObject *value, void *closure) {

	if (!context_check (self)) return -1;

	PyObject **member = (PyObject **) ((char *) self + (size_t) closure);
	PyObject *previous = *member;

	*member = Py_XNewRef (value);
	Py_XDECREF (previous);

	return 0;

}

#define CONTEXT_GETTER(name, doc) { #name, (getter) context_get_##name, NULL, doc, NULL }
#define CONTEXT_MEMBER(name, doc)	\
	{ #name, (getter) context_get_member, (setter) context_set_member, doc, (void *) offsetof (Context, name) }

static PyGetSetDef context_getters[] = {
	CONTEXT_GETTER (method, "The method of the request, like \"GET\"."),
	CONTEXT_GETTER (path, "The path of its url."),
	CONTEXT_GETTER (query_string, "What follows the ? of its url, None without it."),
	CONTEXT_GETTER (id, "The id of the request, None in an application without request_id."),
	CONTEXT_GETTER (client_ip, "The address of the client, the one that a trusted proxy tells behind it."),
	CONTEXT_GETTER (peer_ip, "The address of who connected."),
	CONTEXT_GETTER (params, "The params of the route, by name."),
	CONTEXT_GETTER (query, "The values of the query, by key; the first one of a key that is repeated."),
	CONTEXT_GETTER (form, "The values of an application/x-www-form-urlencoded body, by key."),
	CONTEXT_GETTER (body, "The body, a memoryview of the memory of cerver: the request ends when its last view does."),
	CONTEXT_GETTER (client_is_gone, "Whether nobody waits for the response anymore."),
	CONTEXT_GETTER (is_secure, "Whether the request came with TLS."),
	CONTEXT_GETTER (is_answered, "Whether the request already has a response."),
	CONTEXT_GETTER (views, "The views of its body that are alive, it can be read when the request ended."),
	CONTEXT_GETTER (route, "The index of its route, it can be read when the request ended."),
	{ "status", (getter) context_get_status, (setter) context_set_status, "The status of the response.", NULL },
	CONTEXT_MEMBER (user, "What the authentication of the route returned."),
	CONTEXT_MEMBER (state, "A value of the application, from a middleware to the handler."),
	{ NULL, NULL, NULL, NULL, NULL }
};

#define CONTEXT_SENDER(name, doc)	\
	{ #name, (PyCFunction) (void (*) (void)) context_##name, METH_VARARGS | METH_KEYWORDS, doc }

static PyMethodDef context_methods[] = {
	{ "body_copy", (PyCFunction) context_body_copy, METH_NOARGS, "Returns the body in bytes that outlive the request." },
	{ "header", (PyCFunction) context_header, METH_VARARGS, "Returns a header of the request, or the second argument." },
	{ "set_header", (PyCFunction) context_set_header, METH_VARARGS, "Sets a header of the response." },
	{ "add_header", (PyCFunction) context_add_header, METH_VARARGS, "Adds a value to a header of the response." },
	{ "json", (PyCFunction) context_json, METH_NOARGS, "Returns the value of a JSON body." },
	CONTEXT_SENDER (send_text, "Answers with text."),
	CONTEXT_SENDER (send_json, "Answers with a value in JSON."),
	CONTEXT_SENDER (send_bytes, "Answers with bytes, application/octet-stream without a content type."),
	CONTEXT_SENDER (
		send_file, "Answers with a file, or with 404 when it does not exist. The path is not checked: a param can have ../"
	),
	{ "reset", (PyCFunction) context_reset, METH_NOARGS, "Forgets the response that was set." },
	{ NULL, NULL, 0, NULL }
};

static PyTypeObject ContextType = {
	PyVarObject_HEAD_INIT (NULL, 0)
	.tp_name = "cerver.native.Context",
	.tp_doc = "A request, until its handler ends.",
	.tp_basicsize = sizeof (Context),
	.tp_dealloc = (destructor) context_dealloc,
	.tp_flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION,
	.tp_getset = context_getters,
	.tp_methods = context_methods
};

static void body_dealloc (Body *self) {

	Context *owner = self->owner;

	context_release (owner);

	Py_DECREF (owner);

	PyObject_Free (self);

}

static int body_buffer (Body *self, Py_buffer *view, int flags) {

	return PyBuffer_FillInfo (view, (PyObject *) self, (void *) self->data, self->length, 1, flags);

}

static PyBufferProcs body_procs = { (getbufferproc) body_buffer, NULL };

static PyTypeObject BodyType = {
	PyVarObject_HEAD_INIT (NULL, 0)
	.tp_name = "cerver.native.Body",
	.tp_doc = "The owner of the memory of a body, each memoryview of it keeps it alive.",
	.tp_basicsize = sizeof (Body),
	.tp_dealloc = (destructor) body_dealloc,
	.tp_flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION,
	.tp_as_buffer = &body_procs
};

#pragma endregion

#pragma region exchange

// what is sent without the GIL: the bytes belong to objects that the exchange keeps
typedef struct NativeReply {

	CerverHttpContext *context;
	int status;
	NativeResponse response;
	const char *data;
	size_t length;

	// a list that its closed context keeps, nothing changes it anymore
	PyObject *headers;

} NativeReply;

static bool native_file_is_readable (const char *path) {

	struct stat info;

	return !stat (path, &info) && S_ISREG (info.st_mode) && !access (path, R_OK);

}

// gives the headers of the response to cerver, returns 1 when one does not fit
static int native_reply_headers (const NativeReply *reply) {

	const Py_ssize_t count = reply->headers ? PyList_GET_SIZE (reply->headers) : 0;

	int result = 0;
	for (Py_ssize_t idx = 0; !result && (idx < count); idx++) {
		PyObject *field = PyList_GET_ITEM (reply->headers, idx);
		const char *name = PyBytes_AS_STRING (PyTuple_GET_ITEM (field, 0));
		const char *value = PyBytes_AS_STRING (PyTuple_GET_ITEM (field, 1));

		result = (PyTuple_GET_ITEM (field, 2) == Py_True) ?
			native.cerver_http_response_add_header_with_name (reply->context, name, value) :
			native.cerver_http_response_set_header_with_name (reply->context, name, value);
	}

	if (result) (void) fprintf (stderr, "cerver: the headers of a response did not fit, it is answered with 500\n");

	return result;

}

static void native_reply_not_found (const NativeReply *reply) {

	(void) native.cerver_http_response_send_json_error (
		reply->context, (CerverHttpStatus) NATIVE_STATUS_NOT_FOUND, "Not found!"
	);

}

static void native_reply_send (const NativeReply *reply) {

	native.cerver_http_response_set_status (reply->context, (CerverHttpStatus) reply->status);

	switch (reply->response) {
		case NATIVE_RESPONSE_TEXT:
			(void) native.cerver_http_response_send_text (reply->context, reply->data, reply->length);
			break;

		case NATIVE_RESPONSE_JSON:
			(void) native.cerver_http_response_send_json (reply->context, reply->data, reply->length);
			break;

		case NATIVE_RESPONSE_BYTES:
			(void) native.cerver_http_response_send (reply->context, reply->data, reply->length);
			break;

		case NATIVE_RESPONSE_FILE:
			if (native.cerver_http_response_send_file (reply->context, reply->data)) native_reply_not_found (reply);
			break;

		default: break;
	}

}

// a request without a response is answered with 500 by cerver, when it is completed
static void native_reply (const NativeReply *reply) {

	const bool without_body = (reply->status == NATIVE_STATUS_NO_CONTENT)
		|| (reply->status == NATIVE_STATUS_NOT_MODIFIED);

	if (reply->response != NATIVE_RESPONSE_NONE) {
		// it does not have the headers that were for the file
		if ((reply->response == NATIVE_RESPONSE_FILE) && !native_file_is_readable (reply->data)) {
			native_reply_not_found (reply);
		}

		else if (!native_reply_headers (reply)) {
			NativeReply sent = *reply;

			// these statuses do not have a body
			if (without_body) {
				sent.response = NATIVE_RESPONSE_BYTES;
				sent.data = "";
				sent.length = 0;
			}

			// the methods of cerver for text and JSON would set their own
			else if ((reply->response != NATIVE_RESPONSE_FILE) && headers_have_type (reply->headers)) {
				sent.response = NATIVE_RESPONSE_BYTES;
			}

			native_reply_send (&sent);
		}
	}

}

// ends the use of a context: what is returned is sent by the caller. Its values can run code of Python when they are
// released, so the context is already closed
static NativeReply context_close (Context *self, PyObject **data, PyObject **headers) {

	NativeReply reply = {
		.context = self->context, .status = self->status, .response = self->response,
		.data = self->data ? PyBytes_AS_STRING (self->data) : NULL,
		.length = self->data ? (size_t) PyBytes_GET_SIZE (self->data) : 0,
		.headers = self->headers
	};

	*data = self->data;
	*headers = self->headers;
	self->data = NULL;
	self->headers = NULL;

	self->closed = true;

	return reply;

}

// exchange (context, milliseconds): sends the response of a context, that can be None, and takes the next request.
// Returns its context, None when none arrived in the time, or False when the queue is closed
static PyObject *queue_exchange (Queue *self, PyObject *const *args, Py_ssize_t n_args) {

	if (n_args != 2) {
		PyErr_SetString (PyExc_TypeError, "exchange () takes a context and the milliseconds");
		return NULL;
	}

	Context *previous = (args[0] == Py_None) ? NULL : (Context *) args[0];
	if (previous && !Py_IS_TYPE (args[0], &ContextType)) {
		PyErr_SetString (PyExc_TypeError, "exchange () takes a context or None");
		return NULL;
	}

	const unsigned long milliseconds = PyLong_AsUnsignedLong (args[1]);
	if (PyErr_Occurred () || (previous && !context_check (previous))) return NULL;

	PyObject *data = NULL, *headers = NULL;
	NativeReply reply = { 0 };
	bool completes = false;

	if (previous) {
		// this counts as a view while it sends: with another one alive, the last of them completes the request
		previous->views += 1;

		reply = context_close (previous, &data, &headers);
		context_clear (previous);

		completes = (previous->views == 1);
		if (completes) {
			previous->queue->active -= 1;
			previous->context = NULL;
			previous->views = 0;
		}
	}

	if (previous && !completes) {
		Py_BEGIN_ALLOW_THREADS
		native_reply (&reply);
		Py_END_ALLOW_THREADS

		context_release (previous);
	}

	CerverHttpContext *context = NULL;
	CerverHttpTake result = CERVER_HTTP_TAKE_TIMEOUT;

	Py_BEGIN_ALLOW_THREADS

	if (completes) {
		native_reply (&reply);
		(void) native.cerver_http_context_complete (reply.context);
	}

	result = native.cerver_http_pool_take (self->pool, &context, (unsigned int) milliseconds);

	Py_END_ALLOW_THREADS

	Py_XDECREF (data);
	Py_XDECREF (headers);

	if (result == CERVER_HTTP_TAKE_TIMEOUT) Py_RETURN_NONE;
	if (result == CERVER_HTTP_TAKE_CLOSED) Py_RETURN_FALSE;

	PyObject *taken = (PyObject *) context_create (self, context);
	if (!taken) (void) native.cerver_http_context_complete (context);

	return taken;

}

// route (index): the address that an endpoint has as its custom data, valid until the queue is released
static PyObject *queue_route (Queue *self, PyObject *index) {

	const Py_ssize_t value = PyLong_AsSsize_t (index);
	if (PyErr_Occurred ()) return NULL;

	NativeRoute *route = (NativeRoute *) malloc (sizeof (NativeRoute));
	if (!route) return PyErr_NoMemory ();

	*route = (NativeRoute) { .queue = self, .index = value, .next = self->routes };
	self->routes = route;

	return PyLong_FromVoidPtr (route);

}

static PyObject *queue_new (PyTypeObject *type, PyObject *args, PyObject *kwargs) {

	(void) kwargs;

	PyObject *pool = NULL;
	if (!PyArg_ParseTuple (args, "O:Queue", &pool)) return NULL;

	void *pointer = PyLong_AsVoidPtr (pool);
	if (PyErr_Occurred ()) return NULL;

	if (!native.loaded || !pointer) {
		PyErr_SetString (PyExc_ValueError, "a queue needs a loaded cerver and an external pool of it");
		return NULL;
	}

	Queue *self = (Queue *) type->tp_alloc (type, 0);
	if (self) self->pool = (HttpPool *) pointer;

	return (PyObject *) self;

}

static void queue_dealloc (Queue *self) {

	while (self->routes) {
		NativeRoute *route = self->routes;
		self->routes = route->next;
		free (route);
	}

	Py_TYPE (self)->tp_free ((PyObject *) self);

}

static PyObject *queue_get_active (Queue *self, void *closure) {

	(void) closure;

	return PyLong_FromSsize_t (self->active);

}

static PyGetSetDef queue_getters[] = {
	{ "active", (getter) queue_get_active, NULL, "The requests that were taken and did not end.", NULL },
	{ NULL, NULL, NULL, NULL, NULL }
};

static PyMethodDef queue_methods[] = {
	{ "exchange", (PyCFunction) (void (*) (void)) queue_exchange, METH_FASTCALL, "Answers a context and takes the next request." },
	{ "route", (PyCFunction) queue_route, METH_O, "Returns the custom data of the endpoint with an index." },
	{ NULL, NULL, 0, NULL }
};

static PyTypeObject QueueType = {
	PyVarObject_HEAD_INIT (NULL, 0)
	.tp_name = "cerver.native.Queue",
	.tp_doc = "Queue (pool): where the threads of Python take the requests from.",
	.tp_basicsize = sizeof (Queue),
	.tp_dealloc = (destructor) queue_dealloc,
	.tp_flags = Py_TPFLAGS_DEFAULT,
	.tp_getset = queue_getters,
	.tp_methods = queue_methods,
	.tp_new = queue_new
};

#pragma endregion

#pragma region module

// configure (decode, encode): the methods of the JSON of the bodies and of the responses
static PyObject *native_configure (PyObject *self, PyObject *args) {

	(void) self;

	PyObject *decode = NULL, *encode = NULL;
	if (!PyArg_ParseTuple (args, "OO:configure", &decode, &encode)) return NULL;

	Py_XSETREF (native_json_decode, Py_NewRef (decode));
	Py_XSETREF (native_json_encode, Py_NewRef (encode));

	Py_RETURN_NONE;

}

static PyMethodDef native_methods[] = {
	{ "configure", (PyCFunction) native_configure, METH_VARARGS, "Sets how JSON is decoded and encoded." },
	{ "load", (PyCFunction) native_load, METH_O, "Takes the functions of an open libcerver." },
	{ NULL, NULL, 0, NULL }
};

static struct PyModuleDef native_module = {
	PyModuleDef_HEAD_INIT,
	.m_name = "cerver.native",
	.m_doc = "The path of a request between cerver and Python.",
	.m_size = -1,
	.m_methods = native_methods
};

PyMODINIT_FUNC PyInit_native (void) {

	if (PyType_Ready (&ContextType) || PyType_Ready (&BodyType) || PyType_Ready (&QueueType)) return NULL;

	PyObject *module = PyModule_Create (&native_module);
	if (!module) return NULL;

	native_context_error = PyErr_NewExceptionWithDoc (
		"cerver.native.HttpContextError", "A context was used after its request ended, or answered twice.",
		PyExc_RuntimeError, NULL
	);

	if (
		!native_context_error
		|| PyModule_AddObjectRef (module, "HttpContextError", native_context_error)
		|| PyModule_AddObjectRef (module, "Context", (PyObject *) &ContextType)
		|| PyModule_AddObjectRef (module, "Queue", (PyObject *) &QueueType)
	) {
		Py_CLEAR (module);
	}

	return module;

}

#pragma endregion
