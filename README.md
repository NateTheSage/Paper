![Paper OTP: one-time codes you can fold](assets/banner.svg)

[![Tests](https://github.com/NateTheSage/Paper/actions/workflows/tests.yml/badge.svg)](https://github.com/NateTheSage/Paper/actions/workflows/tests.yml)

Paper OTP prints 100 single-use codes on one sheet of paper. Each code is split
between two halves of the page, so you can't read a full code until you fold them
together.

![How it works: print the card, fold it back along the line, then hold it up to the light to read the full codes](assets/how-it-works.svg)

## Why paper?

Most second factors need a charged phone, an app or a signal. A sheet of paper
needs none of them. There's no battery to run out, no account to lose, and nothing
on it for malware to infect. It works as a backup for when your phone doesn't.

It's still a sheet of secrets, though. Anyone who photographs both halves has your
codes, and a fake login page can still trick you into typing one.

## Make a card

You need Python 3.8 or later.

```bash
git clone https://github.com/NateTheSage/Paper.git
cd Paper
pip install -r requirements.txt
python3 paper_otp.py new card.pdf
```

This makes two files:

- `card.pdf` is the card. Print it on one side, then delete the file.
- `card.secret` is what checks the codes. Keep it safe: it can recreate every code.

To read a code, fold the sheet back along the line so the print faces out. Hold it
up to the light with the upright half facing you, and find the position you were
asked for, like B7.

## Commands

| Command | What it does |
|---|---|
| `new card.pdf` | Make a random secret and its card |
| `check card.secret B7` | Ask for the code at B7 and check it |
| `pdf card.secret again.pdf` | Print another copy from the same secret |
| `text card.secret` | Show every code as plain text, for debugging |

Run each one as `python3 paper_otp.py <command>`. Add `--paper letter` to `new` or
`pdf` for US Letter instead of A4. Existing files are never overwritten.

`check` exits with status 0 if the code is valid, 1 if it isn't, and 2 for any other
error, so it's easy to use from a script.

## Using it for real logins

`check` doesn't remember anything, so the system asking for codes has to:

- **Never accept the same code twice.** Pick a random position you haven't asked for
  yet, and replace the card before you run out.
- **Limit wrong guesses.** Six digits is only a million possibilities.
- **Protect the secret.** Treat it like a password database.

The draft library below does the first two for you.

## Python library (draft)

`paper_cards.py` picks the positions, remembers which codes were used, and locks a
card after five wrong codes in a row. **It hasn't been independently reviewed, so
don't protect anything important with it yet.** The API may still change.

```python
from paper_cards import Card, SQLiteStorage

storage = SQLiteStorage("cards.db")

# Set up: save card.id with the user's account, and have them print the PDF
card = Card.new(storage)
pdf = card.pdf()

# Log in, after checking their password
card = Card.load(storage, card.id)
position = card.challenge()     # "B7": random, and never one already used
card.verify("812658")           # True once, then B7 is spent
card.remaining                  # 99
card.running_low                # True at 10 codes or fewer
```

- `challenge()` gives the same position until it's answered, so nobody can keep
  asking until they get one they've seen.
- After too many wrong codes, `challenge()` and `verify()` raise `CardLocked` until
  you call `card.unlock()`. When every code is used, `challenge()` raises `CardUsedUp`.
- Always check the password first. Otherwise anyone can lock someone else's card.
- The database holds the secrets unencrypted, because checking a code needs them.
- To use another database, write a class with the same four methods as `MemoryStorage`.

To install it, along with a `paper-otp` command, run `pip install .` in this folder.

## How the codes work

Codes are standard HOTP ([RFC 4226](https://www.rfc-editor.org/rfc/rfc4226)), with
the position on the card as the counter: A1 is 0, B1 is 1, and so on to K0, which is
99. There's no column I, because it looks too much like a 1. New secrets are 160 bits,
stored as base32.

For a sample, see [example.pdf](example.pdf) and [example.txt](example.txt). Both use
the secret `aaaaaaaaaaaaaaaa`, so don't use that one!

## Tests

```bash
python3 -m unittest
```

## Credits and license

Paper OTP was created in 2014 by Peter D. Gray and Rodolfo Novak at
[Coinkite](https://coinkite.com/), as
[coinkite/paper_otp](https://github.com/coinkite/paper_otp). This is an independent
fork, updated for Python 3.

Coinkite's original code came with two permissive notices: the MIT license in
[licence.md](licence.md), and BSD-style terms at the top of
[paper_otp.py](paper_otp.py). Both are kept, so keep both if you redistribute it.
The lettering in the artwork is drawn from
[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono).
