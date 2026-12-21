# Paper OTP

## Paper OTP Code Generator

Manage a single-page PDF containing single-use numeric tokens. The tokens
are generated using the HOTP algorithm (RFC4226) with the X/Y coordinate as
the counter. The "secret" seed values are base32-encoded strings.

## Usage

Needs Python 3.8 or later.

```
pip install -r requirements.txt

python3 paper_otp.py new card.pdf                # makes card.pdf and card.secret
python3 paper_otp.py check card.secret B7        # asks for the code at B7
python3 paper_otp.py pdf card.secret again.pdf   # reprint from the same secret
python3 paper_otp.py text card.secret            # plain text, for debug
```

Add `--paper letter` to `new` or `pdf` for US Letter instead of A4. Existing files
are never overwritten. `check` exits with status 0 if the code is valid, 1 if it's
not, and 2 on any other error.

Print the card on one side, fold it back along the line so the print faces out, and
hold it up to the light with the upright half facing you: each half
shows three of the six digits.

Anyone with the secret or the PDF has every code, so keep the secret safe and
delete the PDF once it's printed.

## Deploying

`check` doesn't remember anything. Your system needs to track which codes were used
and limit wrong guesses.

When deploying this, it's important to never use the same code twice. It's 
probably best to pick randomly from the set of codes you've never asked for.

See the example files, both generated with 'aaaaaaaaaaaaaaaa' as the secret (don't
use that one!).

- [Example PDF file](example.pdf)
- [Example text file](example.txt)

![Example as PNG](example.png "Example OTP Sheet")

## Tests

```
python3 -m unittest
```

# More about Coinkite

[Learn more about Coinkite](https://coinkite.com/)
