"""The routes of the service: the public ones, and the ones of the organizations that need a token."""

from cerver import version
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_ROUTE_AUTH_TYPE_BEARER, REQUEST_METHOD_GET
from cerver.http import HttpOpenApi, http_group, http_handler, http_json
from cerver.http import http_cerver_set_method_not_allowed, http_cerver_set_not_found_route
from cerver.http import http_group_set_auth, http_group_set_decode_data_into_json

import schemas
from controllers import notes
from controllers import organizations
from controllers import users
from errors import SERVICE_ERROR_NOT_FOUND, ServiceError
from handler import route_handler
from once import once

@http_json
def version_handler (http_receive, request):
	"""GET /version"""
	return version

@http_json
def not_found_handler (http_receive, request):
	"""Every request that no route matched, also the ones with a param that is not an id"""
	raise ServiceError (SERVICE_ERROR_NOT_FOUND)

def routes_register (http_cerver: int, max_body_size: int, accounts: int, document: bool = False) -> None:
	"""Registers the groups of the service.

	Args:
		http_cerver: The HttpCerver.
		max_body_size: The biggest body of a route that has one.
		accounts: The HttpLimiter of the logins and of the new accounts.
		document: True to add the route of the OpenAPI document.
	"""
	# without them cerver answers 200 to a path without a route, and 404 to a method that a path does not have
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found_handler))
	http_cerver_set_method_not_allowed (http_cerver, True)

	# the first group: the admin routes of cerver, with its metrics, go under it, in /api/cerver
	public = http_group (http_cerver, "api")

	http_group (http_cerver, "version", REQUEST_METHOD_GET, version_handler)

	public.post ("/users", max_body_size=max_body_size, limiter=accounts) (route_handler (
		users.user_create, HTTP_STATUS_CREATED, authenticated=False, body=schemas.UserInput, response=schemas.User
	))
	public.post ("/login", max_body_size=max_body_size, limiter=accounts) (route_handler (
		users.user_login, authenticated=False, body=schemas.LoginInput, response=schemas.Token
	))

	# cerver validates the token of every route of the group before its handler, and answers 401 without one
	private = http_group (
		http_cerver, "api/organizations", REQUEST_METHOD_GET,
		route_handler (organizations.organizations_list, response=schemas.Organizations)
	)
	http_group_set_auth (private.group, HTTP_ROUTE_AUTH_TYPE_BEARER)
	http_group_set_decode_data_into_json (private.group)

	private.post ("/", max_body_size=max_body_size) (route_handler (
		organizations.organization_create, HTTP_STATUS_CREATED,
		body=schemas.OrganizationInput, response=schemas.Organization
	))

	private.get ("/:organization<objectid>/members") (
		route_handler (organizations.members_list, response=schemas.Members)
	)
	private.post ("/:organization<objectid>/members", max_body_size=max_body_size, limiter=accounts) (route_handler (
		organizations.member_add, HTTP_STATUS_CREATED, body=schemas.MemberInput, response=schemas.Member
	))
	private.delete ("/:organization<objectid>/members/:user<objectid>") (
		route_handler (organizations.member_remove, response=schemas.Removed)
	)

	private.get ("/:organization<objectid>/notes") (
		route_handler (notes.notes_list, query=schemas.NotesQuery, response=schemas.Notes)
	)
	private.post ("/:organization<objectid>/notes", max_body_size=max_body_size) (route_handler (
		notes.note_create, HTTP_STATUS_CREATED, body=schemas.NoteInput, response=schemas.Note, once=once
	))
	private.get ("/:organization<objectid>/notes/:id<objectid>") (
		route_handler (notes.note_get, response=schemas.Note)
	)
	private.delete ("/:organization<objectid>/notes/:id<objectid>") (
		route_handler (notes.note_delete, response=schemas.Deleted)
	)

	# the document shows every route: only where the settings ask for it. It is a route of the group of the
	# API, like the rest
	if (document):
		openapi = HttpOpenApi (http_cerver, title="Notes", version=version["id"])

		public.get ("/openapi.json") (openapi.json (openapi.handle))
