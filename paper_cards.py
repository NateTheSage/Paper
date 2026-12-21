"""Use Paper OTP cards as a second login factor.

DRAFT: not independently reviewed yet, and the API may change.

    storage = SQLiteStorage('cards.db')

    card = Card.new(storage)            # save card.id with the user's account
    pdf = card.pdf()                    # for the user to print

    card = Card.load(storage, card_id)
    position = card.challenge()         # ask the user for the code at, say, B7
    if card.verify(code):               # True once, then that position is spent
        ...

Check the user's password first. Anyone who can reach verify() can lock the card
by guessing wrong.
"""
import contextlib, json, os, secrets, sqlite3, threading
from dataclasses import dataclass, field, replace
from typing import FrozenSet, Optional

import paper_otp

MAX_FAILURES = 5        # wrong codes in a row before a card locks
LOW_CODES = 10          # running_low is True at this many codes or fewer

class CardError(Exception):
    "base class for the errors below"

class UnknownCard(CardError):
    "no card has that id"

class CardLocked(CardError):
    "too many wrong codes in a row"

class CardUsedUp(CardError):
    "every code on the card was used"

@dataclass(frozen=True)
class CardState:
    "Everything stored about one card. Positions are numbers from 0 to 99."
    secret: str = field(repr=False)
    used: FrozenSet[int] = frozenset()
    pending: Optional[int] = None       # position we've asked for, if any
    failures: int = 0                   # wrong codes since the last right one
    version: int = 0                    # goes up by one with every change

class Card:
    "One printed card. Holds no state itself, so it's never out of date."

    def __init__(self, storage, card_id):
        self.storage = storage
        self.id = card_id

    def __repr__(self):
        return 'Card(%r)' % self.id

    @classmethod
    def new(cls, storage):
        "make and store a card with a new random secret"
        card_id = secrets.token_hex(16)
        storage.create(card_id, CardState(paper_otp.new_secret()))
        return cls(storage, card_id)

    @classmethod
    def load(cls, storage, card_id):
        "find an existing card; raises UnknownCard"
        storage.load(card_id)
        return cls(storage, card_id)

    def pdf(self, paper='a4'):
        "the printable card, as bytes; paper is 'a4' or 'letter'"
        return paper_otp.render_pdf(self.storage.load(self.id).secret, paper)

    def challenge(self):
        """position to ask the user for, like 'B7'

        Gives the same answer until that code is entered. Otherwise someone who
        has seen a few codes could keep asking until one of those came up.
        """
        def change(state):
            self._check_lock(state)
            if state.pending is not None:
                return state, state.pending
            unused = [n for n in range(paper_otp.NUM_CODES) if n not in state.used]
            if not unused:
                raise CardUsedUp("every code on this card was used")
            num = secrets.choice(unused)
            return replace(state, pending=num), num

        return paper_otp.num_to_xy(self._update(change))

    def verify(self, code):
        """True if this is the code at the position we asked for

        That spends the position, so a repeat is False. A wrong code counts
        toward the lock; raises CardLocked once there were too many.
        """
        def change(state):
            self._check_lock(state)
            if state.pending is None:
                return state, False     # didn't ask, or was just answered
            if paper_otp.valid_guess_xy(state.secret, paper_otp.num_to_xy(state.pending), code):
                return replace(state, used=state.used | {state.pending},
                                    pending=None, failures=0), True
            return replace(state, failures=state.failures + 1), False

        return self._update(change)

    @property
    def remaining(self):
        "how many codes are left"
        return paper_otp.NUM_CODES - len(self.storage.load(self.id).used)

    @property
    def running_low(self):
        "True when it's time to print a new card"
        return self.remaining <= LOW_CODES

    @property
    def locked(self):
        return self.storage.load(self.id).failures >= MAX_FAILURES

    def unlock(self):
        "allow guesses again; first make sure it's really the owner asking"
        self._update(lambda state: (replace(state, failures=0), None))

    def delete(self):
        "forget the card, so that none of its codes work"
        self.storage.delete(self.id)

    def _check_lock(self, state):
        if state.failures >= MAX_FAILURES:
            raise CardLocked("too many wrong codes")

    def _update(self, change):
        "apply change(state) -> (new state, result), starting over if someone else got in first"
        while True:
            old = self.storage.load(self.id)
            new, result = change(old)
            if new == old:
                return result
            if self.storage.swap(self.id, old, replace(new, version=old.version + 1)):
                return result

# Storage: to use another database, write a class with these four methods.

class MemoryStorage:
    "Keeps cards in memory, for tests. Shows what a storage class needs to do."

    def __init__(self):
        self._cards = {}
        self._lock = threading.Lock()

    def create(self, card_id, state):
        "store a new card"
        with self._lock:
            self._cards[card_id] = state

    def load(self, card_id):
        "return the card's CardState, or raise UnknownCard"
        with self._lock:
            try:
                return self._cards[card_id]
            except KeyError:
                raise UnknownCard(card_id) from None

    def swap(self, card_id, old, new):
        """replace old with new, and return True

        If the stored version isn't old.version any more, or the card is gone,
        change nothing and return False. This must be a single atomic step: it's
        what stops two logins from using the same code.
        """
        with self._lock:
            current = self._cards.get(card_id)
            if current is None or current.version != old.version:
                return False
            self._cards[card_id] = new
            return True

    def delete(self, card_id):
        "remove the card, if it exists"
        with self._lock:
            self._cards.pop(card_id, None)

class SQLiteStorage:
    """Keeps cards in an SQLite file, safely shared by threads and processes.

    Secrets are stored unencrypted, because checking a code needs them. A new
    file is readable only by its owner.
    """

    def __init__(self, path):
        self.path = os.path.abspath(path)
        os.close(os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600))
        with self._connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS paper_cards (
                            id TEXT PRIMARY KEY,
                            secret TEXT NOT NULL,
                            used TEXT NOT NULL,
                            pending INTEGER,
                            failures INTEGER NOT NULL,
                            version INTEGER NOT NULL)''')

    @contextlib.contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:        # commits, or rolls back on an error
                yield db
        finally:
            db.close()

    def create(self, card_id, state):
        with self._connect() as db:
            db.execute('INSERT INTO paper_cards (id, secret, used, pending, failures, version)'
                       ' VALUES (?, ?, ?, ?, ?, ?)',
                       (card_id, state.secret, json.dumps(sorted(state.used)),
                        state.pending, state.failures, state.version))

    def load(self, card_id):
        with self._connect() as db:
            row = db.execute('SELECT secret, used, pending, failures, version'
                             ' FROM paper_cards WHERE id = ?', (card_id,)).fetchone()
        if row is None:
            raise UnknownCard(card_id)
        secret, used, pending, failures, version = row
        return CardState(secret, frozenset(json.loads(used)), pending, failures, version)

    def swap(self, card_id, old, new):
        with self._connect() as db:
            done = db.execute('UPDATE paper_cards SET used = ?, pending = ?, failures = ?, version = ?'
                              ' WHERE id = ? AND version = ?',
                              (json.dumps(sorted(new.used)), new.pending, new.failures, new.version,
                               card_id, old.version))
            return done.rowcount == 1

    def delete(self, card_id):
        with self._connect() as db:
            db.execute('DELETE FROM paper_cards WHERE id = ?', (card_id,))

# EOF
