"""The stop signals of a cerver_start () in the main thread, with a start that waits instead of a cerver.

Each test leaves the signals of the process as they were, and it checks that the code did it too.
"""

import asyncio
import ctypes
import os
import pytest
import signal
import subprocess
import sys
import threading
import time

from cerver.core import signals
from cerver.lib import libc

WAIT_SECONDS = 8
SETTLE_SECONDS = 0.1

STOPS = signals.CERVER_STOP_SIGNALS

CERVER = 42

# a signal that is not of the cerver, as python writes it
OTHER = bytes ((signal.SIGUSR1, ))

# a function of C that takes an int, like a handler, and does nothing with it
C_HANDLER = ctypes.cast (libc.abs, ctypes.c_void_p).value

# sa_flags goes after the handler and the mask, of 1024 bits in linux and of 32 in macOS
FLAGS_OFFSET = ctypes.sizeof (ctypes.c_void_p) + (128 if (sys.platform == "linux") else 4)

class Cerver:
	"""A start that blocks in C with the GIL released, like cerver_start (), and what stops it."""

	def __init__ (self, before=None, needs: int = 1):
		self.reader, self.writer = os.pipe ()
		self.before = before
		self.needs = needs
		self.stops = 0
		self.events = []

	def start (self, cerver: int) -> int:
		assert cerver == CERVER

		if (self.before is not None):
			self.before ()

		for _ in range (self.needs):
			os.read (self.reader, 1)

		self.events.append ("returned")
		return 7

	def shutdown (self, cerver: int) -> int:
		assert cerver == CERVER
		self.stops += 1
		os.write (self.writer, b"x")
		return 0

	def run (self) -> int:
		return signals.cerver_signals_start (CERVER, self.start, self.shutdown)

	def handler (self, number: int, frame) -> None:
		self.events.append (number)

def later (function, seconds: float = SETTLE_SECONDS) -> threading.Thread:
	"""Runs a function in another thread, that blocks the stop signals like the ones of cerver."""
	def run ():
		signal.pthread_sigmask (signal.SIG_BLOCK, STOPS)
		time.sleep (seconds)
		function ()

	thread = threading.Thread (target=run, daemon=True)
	thread.start ()
	return thread

def send (*numbers: int):
	def run ():
		for number in numbers:
			os.kill (os.getpid (), number)
			time.sleep (SETTLE_SECONDS)

	return run

def action (number: int) -> tuple:
	"""Returns the address of the handler of a signal and its flags, the rest of the struct can have anything."""
	data = signals.signals_action (number)

	return signals.signals_action_handler (data), ctypes.c_int.from_buffer (data, FLAGS_OFFSET).value

def state () -> tuple:
	"""What the code has to leave as it was."""
	wakeup = signal.set_wakeup_fd (-1)
	signal.set_wakeup_fd (wakeup)

	return (
		[signal.getsignal (number) for number in STOPS],
		[action (number) for number in STOPS],
		signal.pthread_sigmask (signal.SIG_BLOCK, ()), wakeup, len (os.listdir ("/dev/fd")),
		[thread.name for thread in threading.enumerate () if (thread.name == "cerver-signals")]
	)

@pytest.fixture (autouse=True)
def restored ():
	previous = {number: signal.getsignal (number) for number in STOPS}
	actions = {number: signals.signals_action (number) for number in STOPS}

	yield

	for number in STOPS:
		signal.signal (number, previous[number])
		libc.sigaction (number, actions[number], None)

@pytest.fixture
def cerver ():
	result = Cerver ()
	for number in STOPS:
		signal.signal (number, result.handler)

	return result

class TestStops:

	@pytest.mark.parametrize ("number", STOPS)
	def test_a_signal_stops_it_and_the_handler_is_called_after (self, cerver, number):
		before = state ()
		later (send (number))

		assert cerver.run () == 7
		assert cerver.events == ["returned", number]
		assert cerver.stops == 1
		assert state () == before

	def test_two_signals_ask_twice (self, cerver):
		cerver.needs = 2
		before = state ()
		later (send (signal.SIGTERM, signal.SIGINT))

		cerver.run ()

		assert cerver.stops == 2
		assert cerver.events[0] == "returned"
		assert sorted (cerver.events[1:]) == sorted (STOPS)
		assert state () == before

	def test_the_same_signal_twice_calls_the_handler_once_like_python (self, cerver):
		cerver.needs = 2
		later (send (signal.SIGTERM, signal.SIGTERM))

		cerver.run ()

		assert (cerver.stops, cerver.events) == (2, ["returned", signal.SIGTERM])

	def test_a_signal_before_the_thread_is_not_lost (self, cerver, monkeypatch):
		start = threading.Thread.start

		def start_late (thread: threading.Thread) -> None:
			# its handler was taken, and nobody reads yet
			signal.raise_signal (signal.SIGTERM)
			start (thread)

		monkeypatch.setattr (threading.Thread, "start", start_late)

		cerver.run ()

		assert (cerver.stops, cerver.events) == (1, ["returned", signal.SIGTERM])

	def test_a_signal_in_any_line_of_the_open_stops_it_once (self, cerver):
		"""From the file descriptor on: one before it is one before cerver_start (). Each round is a line later."""
		opened = signals.CerverSignals.open.__code__
		target, lines = 0, 0

		def trace (frame, event, argument):
			return trace_line if (frame.f_code is opened) else None

		def trace_line (frame, event, argument):
			nonlocal lines

			if (frame.f_locals["self"].watches):
				lines += 1
				if (lines == target):
					os.kill (os.getpid (), signal.SIGTERM)

					# its thread, when it started, reads it before the next line
					time.sleep (SETTLE_SECONDS / 2)

			return trace_line

		def release () -> None:
			if (lines < target):
				os.write (cerver.writer, b"x")

		cerver.before = release
		previous = sys.gettrace ()
		found = []

		while (lines >= target):
			target, lines = target + 1, 0
			cerver.stops = 0
			cerver.events.clear ()

			sys.settrace (trace)
			try:
				cerver.run ()

			finally:
				sys.settrace (previous)

			found.append ((cerver.stops, cerver.events.count (signal.SIGTERM)))

		# the last round had no line for its signal
		assert found.pop () == (0, 0)
		assert len (found) > 5
		assert found == [(1, 1)] * len (found)

	def test_a_handler_that_raises_does_not_interrupt_the_open (self, cerver, monkeypatch):
		signal.signal (signal.SIGINT, signal.default_int_handler)
		before = state ()
		set_wakeup_fd, sent = signal.set_wakeup_fd, []

		def set_wakeup_fd_interrupted (*arguments, **named) -> int:
			previous = set_wakeup_fd (*arguments, **named)
			if (not sent):
				sent.append (signal.SIGINT)
				signal.raise_signal (signal.SIGINT)

			return previous

		monkeypatch.setattr (signals.signal, "set_wakeup_fd", set_wakeup_fd_interrupted)

		with pytest.raises (KeyboardInterrupt):
			cerver.run ()

		# it was called after the cerver stopped
		assert (cerver.stops, cerver.events) == (1, ["returned"])
		assert state () == before

	def test_a_handler_that_raises_before_the_open_leaves_everything_as_it_was (self, cerver, monkeypatch):
		signal.signal (signal.SIGINT, signal.default_int_handler)
		before = state ()
		pthread_sigmask, sent = signal.pthread_sigmask, []

		def pthread_sigmask_late (how: int, mask) -> set:
			if (mask and (not sent)):
				sent.append (signal.SIGINT)
				signal.raise_signal (signal.SIGINT)

			return pthread_sigmask (how, mask)

		monkeypatch.setattr (signals.signal, "pthread_sigmask", pthread_sigmask_late)

		# like a Ctrl+C before cerver_start ()
		with pytest.raises (KeyboardInterrupt):
			cerver.run ()

		assert (cerver.stops, cerver.events) == (0, [])
		assert state () == before

	def test_a_start_that_returns_by_itself_calls_no_handler (self, cerver):
		before = state ()
		cerver.needs = 0

		assert cerver.run () == 7
		assert (cerver.stops, cerver.events) == (0, ["returned"])
		assert state () == before

	def test_it_can_start_again (self, cerver):
		before = state ()
		senders = []

		# from the start: one that comes before the signals are watched is of the application, and nothing would stop it
		cerver.before = lambda: senders.append (later (send (signal.SIGTERM), 0.005))

		for _ in range (32):
			cerver.run ()
			senders.pop ().join ()

		assert cerver.stops == 32
		assert state () == before

class TestLeavesEverythingAsItWas:

	def test_after_a_handler_that_raises (self, cerver):
		# the one of python for a Ctrl+C
		signal.signal (signal.SIGINT, signal.default_int_handler)
		before = state ()
		later (send (signal.SIGINT))

		with pytest.raises (KeyboardInterrupt):
			cerver.run ()

		assert cerver.stops == 1
		assert state () == before

	def test_after_a_start_that_raises (self, cerver):
		before = state ()

		def fails (address: int) -> int:
			raise ctypes.ArgumentError ("the address")

		with pytest.raises (ctypes.ArgumentError):
			signals.cerver_signals_start (CERVER, fails, cerver.shutdown)

		assert state () == before

	@pytest.mark.parametrize ("name", ("pipe", "thread", "wakeup"))
	def test_when_the_signals_can_not_be_watched (self, cerver, monkeypatch, name):
		warnings = []
		monkeypatch.setattr (signals, "cerver_log_warning", warnings.append)
		before = state ()

		def fails (*args, **values):
			raise {"pipe": OSError, "thread": RuntimeError, "wakeup": ValueError}[name] ("no more")

		with monkeypatch.context () as patch:
			if (name == "pipe"):
				patch.setattr (signals.os, "pipe", fails)

			elif (name == "thread"):
				patch.setattr (threading.Thread, "start", fails)

			else:
				wakeup = signal.set_wakeup_fd
				patch.setattr (signals.signal, "set_wakeup_fd", lambda fd, **values: fails () if (values) else wakeup (fd))

			cerver.needs = 0

			assert cerver.run () == 7

		assert len (warnings) == 1
		assert state () == before

	@pytest.mark.parametrize ("name", ("mask", "wakeup", "join", "handlers"))
	def test_when_the_handler_of_another_signal_raises_at_the_end (self, cerver, monkeypatch, name):
		"""It runs in the main thread, between two lines of the end."""
		class Raised (Exception):
			pass

		def fails (number, frame):
			raise Raised ()

		owner, function = {
			"mask": (signal, "pthread_sigmask"), "wakeup": (signal, "set_wakeup_fd"),
			"join": (threading.Thread, "join"), "handlers": (signal, "signal")
		}[name]

		original = getattr (owner, function)
		raised = []

		def interrupted (*args, **values):
			if (("returned" in cerver.events) and (not raised)):
				raised.append (True)
				signal.raise_signal (signal.SIGUSR1)

			return original (*args, **values)

		user = signal.signal (signal.SIGUSR1, fails)
		before = state ()
		later (send (signal.SIGTERM))

		try:
			with monkeypatch.context () as patch:
				patch.setattr (owner, function, interrupted)

				with pytest.raises (Raised):
					cerver.run ()

			assert state () == before
			assert cerver.events == ["returned", signal.SIGTERM]
			assert signals.signals_active == []

		finally:
			signal.signal (signal.SIGUSR1, user)

	def test_when_the_pipe_is_full_at_the_end (self, cerver, monkeypatch):
		"""The thread does not read until the end waits for it, so no part of it depends on the time."""
		reader, writer = os.pipe ()
		os.set_blocking (writer, False)
		previous = signal.set_wakeup_fd (writer)
		stalled = threading.Event ()
		released = threading.Event ()
		set_blocking = os.set_blocking

		def forward (self, data: bytes) -> None:
			stalled.set ()
			released.wait (WAIT_SECONDS)

		def set_blocking_released (descriptor: int, blocking: bool) -> None:
			set_blocking (descriptor, blocking)
			if (blocking):
				released.set ()

		def fill () -> None:
			watched = signals.signals_active[0].writer
			os.write (watched, OTHER)
			assert stalled.wait (WAIT_SECONDS)

			with pytest.raises (BlockingIOError):
				while (True):
					os.write (watched, OTHER)

		cerver.before = fill
		cerver.needs = 0

		try:
			before = state ()

			with monkeypatch.context () as patch:
				patch.setattr (signals.CerverSignals, "forward", forward)
				patch.setattr (signals.os, "set_blocking", set_blocking_released)

				assert cerver.run () == 7

			assert released.is_set ()
			assert state () == before

		finally:
			signal.set_wakeup_fd (previous)
			os.close (reader)
			os.close (writer)

	def test_when_the_owner_of_the_descriptor_closed_it (self, cerver):
		reader, writer = os.pipe ()
		os.set_blocking (writer, False)
		previous = signal.set_wakeup_fd (writer)
		cerver.before = lambda: os.close (writer)
		later (send (signal.SIGTERM))

		try:
			assert cerver.run () == 7
			assert signal.set_wakeup_fd (-1) == -1
			assert cerver.events == ["returned", signal.SIGTERM]

		finally:
			signal.set_wakeup_fd (previous)
			os.close (reader)

	def test_when_a_handler_can_not_be_read_again (self, cerver, monkeypatch):
		monkeypatch.setattr (signals, "cerver_log_warning", lambda message: None)
		before = state ()
		original = signals.signals_action
		reads = []

		def fails (number: int) -> ctypes.Array:
			reads.append (number)
			if (len (reads) == 2):
				raise OSError ("no more")

			return original (number)

		cerver.needs = 0
		with monkeypatch.context () as patch:
			patch.setattr (signals, "signals_action", fails)
			assert cerver.run () == 7

		assert state () == before

	def test_the_flags_of_a_handler (self, cerver):
		signal.siginterrupt (signal.SIGTERM, False)
		before = state ()
		later (send (signal.SIGTERM))

		cerver.run ()

		assert state () == before

class TestLeavesWhatIsNotOurs:

	@pytest.mark.parametrize ("handler", (signal.SIG_DFL, signal.SIG_IGN))
	def test_a_signal_without_a_handler_of_python (self, cerver, handler):
		signal.signal (signal.SIGTERM, handler)
		seen = []
		cerver.before = lambda: seen.append ((signal.getsignal (signal.SIGTERM), signal.pthread_sigmask (signal.SIG_BLOCK, ())))
		later (send (signal.SIGINT))

		cerver.run ()

		assert seen == [(handler, {signal.SIGINT})]

	def test_the_handler_of_a_library_of_c (self, cerver):
		"""Python still knows the one that it had, and signal.signal () would take the other one out."""
		libc.signal.argtypes = [ctypes.c_int, ctypes.c_void_p]
		libc.signal.restype = ctypes.c_void_p
		libc.signal (signal.SIGTERM, C_HANDLER)
		before = state ()
		seen = []
		cerver.before = lambda: seen.append ((
			signals.signals_action_handler (signals.signals_action (signal.SIGTERM)), signal.pthread_sigmask (signal.SIG_BLOCK, ())
		))
		later (send (signal.SIGTERM, signal.SIGINT))

		cerver.run ()

		assert seen == [(C_HANDLER, {signal.SIGINT})]
		assert (cerver.stops, cerver.events) == (1, ["returned", signal.SIGINT])
		assert state () == before

	def test_a_signal_that_the_application_blocked (self, cerver):
		signal.pthread_sigmask (signal.SIG_BLOCK, (signal.SIGTERM, ))

		try:
			before = state ()
			later (send (signal.SIGTERM, signal.SIGINT))
			cerver.run ()

			assert cerver.stops == 1
			assert state () == before
			assert signal.SIGTERM in signal.sigpending ()

		finally:
			signal.pthread_sigmask (signal.SIG_UNBLOCK, (signal.SIGTERM, ))

	def test_another_thread_starts_without_it (self, cerver):
		cerver.needs = 0
		before = state ()
		results = []
		thread = threading.Thread (target=lambda: results.append (cerver.run ()))
		thread.start ()
		thread.join ()

		assert results == [7]
		assert state () == before

class TestOwner:
	"""Who had the file descriptor of signal.set_wakeup_fd () before."""

	def test_it_gets_the_other_signals_at_once_and_ours_after (self, cerver):
		reader, writer = os.pipe ()
		os.set_blocking (writer, False)
		os.set_blocking (reader, False)
		previous = signal.set_wakeup_fd (writer)
		user = signal.signal (signal.SIGUSR1, lambda number, frame: None)
		seen = []

		def run ():
			os.kill (os.getpid (), signal.SIGUSR1)
			time.sleep (SETTLE_SECONDS)
			seen.append (os.read (reader, 8))
			os.kill (os.getpid (), signal.SIGTERM)

		try:
			before = state ()
			later (run)
			cerver.run ()

			assert state () == before
			assert seen == [bytes ((signal.SIGUSR1, ))]
			assert os.read (reader, 8) == bytes ((signal.SIGTERM, ))

		finally:
			signal.set_wakeup_fd (previous)
			signal.signal (signal.SIGUSR1, user)
			os.close (reader)
			os.close (writer)

	def test_the_handlers_of_asyncio (self, cerver):
		called = []

		async def main ():
			loop = asyncio.get_running_loop ()
			loop.add_signal_handler (signal.SIGTERM, called.append, "asyncio")
			before = state ()
			later (send (signal.SIGTERM))

			# it blocks the loop, like any cerver_start () in it
			cerver.run ()

			assert state () == before
			await asyncio.sleep (SETTLE_SECONDS)

		asyncio.run (main ())

		assert (cerver.stops, called) == (1, ["asyncio"])

class TestChildren:

	def test_a_signal_to_a_forked_child_is_not_of_its_parent (self, cerver):
		codes = []

		def run ():
			child = os.fork ()
			if (child == 0):
				# it is alone: its own handler is the one of the application, and it does not write to the pipe of its parent
				code = 1
				try:
					handler = signal.getsignal (signal.SIGTERM)
					signal.signal (signal.SIGTERM, handler)
					signal.pthread_sigmask (signal.SIG_UNBLOCK, STOPS)
					signal.raise_signal (signal.SIGTERM)
					code = 0 if ((handler == cerver.handler) and (cerver.events == [signal.SIGTERM]) and (signal.set_wakeup_fd (-1) == -1)) else 2

				finally:
					os._exit (code)

			codes.append (os.waitstatus_to_exitcode (os.waitpid (child, 0)[1]))
			time.sleep (SETTLE_SECONDS)
			codes.append (cerver.stops)
			os.kill (os.getpid (), signal.SIGTERM)

		later (run)
		cerver.run ()

		assert codes == [0, 0]
		assert (cerver.stops, cerver.events) == (1, ["returned", signal.SIGTERM])

	def test_a_process_that_is_created_after_gets_its_signals (self, cerver):
		later (send (signal.SIGTERM))
		cerver.run ()

		code = "import signal; print (sorted (signal.pthread_sigmask (signal.SIG_BLOCK, ())))"
		written = subprocess.run ([sys.executable, "-c", code], capture_output=True, text=True, timeout=WAIT_SECONDS).stdout

		assert written.strip () == "[]"
