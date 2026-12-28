"""The data of the routes: what each one gets and what it answers, declared once. From here come
the validation of a request, its errors and the OpenAPI document of the service.
"""

from typing import Literal

from cerver.http import HttpSchema, field

EMAIL_MAXIMUM = 254

# a name and a domain with an @ between them; a message to the address is what proves that it exists
EMAIL_PATTERN = r"[^@\s]+@[^@\s]+"
NAME_MAXIMUM = 64

PASSWORD_MINIMUM = 12
PASSWORD_MAXIMUM = 128

TITLE_MAXIMUM = 128
TEXT_MAXIMUM = 4096
TAGS_MAXIMUM = 16
TAG_MAXIMUM = 32

LIMIT_DEFAULT = 20
LIMIT_MAXIMUM = 100

# the seconds that a note lives without a ttl
TTL_DEFAULT = 3600
TTL_MAXIMUM = 86400

class UserInput (HttpSchema):
	"""What a client sends to create its account."""
	email: str = field (min_len=3, max_len=EMAIL_MAXIMUM, pattern=EMAIL_PATTERN)
	name: str = field (min_len=1, max_len=NAME_MAXIMUM)
	password: str = field (min_len=PASSWORD_MINIMUM, max_len=PASSWORD_MAXIMUM)

class LoginInput (HttpSchema):
	"""The email and the password of an account."""
	email: str = field (min_len=3, max_len=EMAIL_MAXIMUM, pattern=EMAIL_PATTERN)
	password: str = field (min_len=1, max_len=PASSWORD_MAXIMUM)

class User (HttpSchema):
	"""An account, without anything of its password."""
	id: str
	email: str
	name: str
	date: int

class Token (HttpSchema):
	"""The bearer token of a login, the value of the Authorization header."""
	token: str

class OrganizationInput (HttpSchema):
	"""What a client sends to create an organization."""
	name: str = field (min_len=1, max_len=NAME_MAXIMUM)

class Organization (HttpSchema):
	"""An organization, with the role that who asks has in it."""
	id: str
	name: str
	role: Literal ["reader", "member", "owner"]
	date: int

class Organizations (HttpSchema):
	organizations: list [Organization]

class MemberInput (HttpSchema):
	"""The account that an owner adds to its organization, and its role."""
	email: str = field (min_len=3, max_len=EMAIL_MAXIMUM, pattern=EMAIL_PATTERN)
	role: Literal ["reader", "member", "owner"]

class Member (HttpSchema):
	"""A member of an organization."""
	user: str
	role: Literal ["reader", "member", "owner"]
	date: int

class Members (HttpSchema):
	members: list [Member]

class NoteInput (HttpSchema):
	"""What a member sends to create a note."""
	title: str = field (min_len=1, max_len=TITLE_MAXIMUM)
	text: str = field (default="", max_len=TEXT_MAXIMUM)
	tags: list [str] = field (default=list, max_items=TAGS_MAXIMUM, items=field (min_len=1, max_len=TAG_MAXIMUM))
	ttl: int = field (default=TTL_DEFAULT, minimum=1, maximum=TTL_MAXIMUM, description="The seconds that it lives.")

class Note (HttpSchema):
	"""A note of an organization."""
	id: str
	organization: str
	author: str
	title: str
	text: str
	tags: list [str]
	date: int

class NotesQuery (HttpSchema):
	limit: int = field (default=LIMIT_DEFAULT, minimum=1, maximum=LIMIT_MAXIMUM)
	tag: str | None = field (default=None, max_len=TAG_MAXIMUM, description="Only the notes with this tag.")

class Notes (HttpSchema):
	notes: list [Note]
	count: int

class Deleted (HttpSchema):
	deleted: str

class Removed (HttpSchema):
	removed: str
