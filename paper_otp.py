#!/usr/bin/env python3
#
# Copyright (c) 2014 by Coinkite Inc.
# All rights reserved.
# 
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions
# are met:
# 
# 1. Redistributions of source code must retain the above copyright
# notice, this list of conditions and the following disclaimer.
# 
# 2. Redistributions in binary form must reproduce the above copyright
# notice, this list of conditions and the following disclaimer in the
# documentation and/or other materials provided with the distribution.
# 
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
# "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
# LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
# FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
# COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
# INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
# BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
# LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN
# ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.
# 
#
# Manage a single-page PDF containing single-use numeric tokens. The tokens
# are generated using the HOTP algorithm (RFC4226) with the X/Y coordinate as
# the counter. The "secret" seed values used here are base32-encoded strings;
# use at least 26 characters (128 bits) for anything real.
#
# When deploying this, it's important to never use the same code twice. It's 
# probably best to pick randomly from the set of codes you've never asked for.
# 
# Original Author: Peter D. Gray (@dochex)
# 
import argparse, base64, binascii, hashlib, hmac, io, os, random, secrets, struct, sys

# Card is a 10x10 grid, A1 is top left corner, B1 is next etc to K0 at bottom right
X_COORDS = 'ABCDEFGHJK'
NUM_CODES = 100

# RFC4226 requires shared secrets of at least 128 bits, and recommends 160.
MIN_SECRET_BITS = 128
NEW_SECRET_BYTES = 20

def decode_secret(secret):
    "convert base32 text into raw key bytes; spaces, case and padding don't matter"
    text = ''.join(secret.split()).rstrip('=')
    try:
        key = base64.b32decode(text + '=' * (-len(text) % 8), casefold=True)
    except (binascii.Error, ValueError):
        raise ValueError("secret is not valid base32") from None
    if not key:
        raise ValueError("secret is empty")
    return key

def new_secret():
    "make a new random secret, as base32 text"
    return base64.b32encode(secrets.token_bytes(NEW_SECRET_BYTES)).decode('ascii')

def get_hotp(secret, counter):
    "calculate one 6-digit code (RFC4226), as a string with leading zeros"
    digest = hmac.new(decode_secret(secret), struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack('>I', digest[offset:offset+4])[0] & 0x7fffffff
    return '%06d' % (number % 1000000)

def xy_to_num(xy):
    "convert A5 into number from zero to NUM_CODES"
    xy = xy.strip().upper()
    if len(xy) != 2 or xy[0] not in X_COORDS or xy[1] not in '0123456789':
        raise ValueError("bad coordinate %r: need a letter from %s and a digit, like B7"
                                % (xy, X_COORDS))

    return X_COORDS.find(xy[0]) + (((10 + int(xy[1]) - 1) % 10)*10)

def num_to_xy(num):
    "Map 0..99 into A1 and so on"
    if not 0 <= num < NUM_CODES:
        raise ValueError("code number out of range: %r" % num)
    return '%s%d' % (X_COORDS[num % 10], ((num//10)+1) % 10)

def calc_values(secret):
    "Calculate all the tokens for a single page"
    return [get_hotp(secret, i) for i in range(NUM_CODES)]

def valid_guess_xy(secret, coord, guess):
    """test if correct answer given; leading zeros are optional

    Does not remember anything: the caller must refuse coordinates that were
    already used, and limit the number of wrong guesses.
    """
    expect = get_hotp(secret, xy_to_num(coord))
    guess = ''.join(str(guess).split())
    if not (guess.isascii() and guess.isdigit()):
        return False
    return hmac.compare_digest(expect, guess.zfill(6))

def text_version(secret):
    "Make a text-only version of the card -- suggested for debug only"
    values = calc_values(secret)
    
    rv = []
    rv.append('    ' + ''.join(['   %s   ' % X_COORDS[x] for x in range(10)]))

    for y in range(10):
        l = '  %d  ' % ((y+1)%10)
        for x in range(10):
            l += values[x+(10*y)] + ' '
        rv.append(l)

    return rv

def modulate(values):
    "for each string of values (a list), split into two areas; always 3 + 3 digits"
    rng = random.SystemRandom()
    a,b = [], []
    for v in values:
        here = rng.sample(range(6), 3)
        a.append(''.join([(' ' if n not in here else i) for n,i in enumerate(v)]))
        b.append(''.join([(' ' if n in here else i) for n,i in enumerate(v)]))

    return a, b
    
def genpdf(pdf_file, secret, example=False, paper='a4'):
    "Make a PDF file containing 100 single-use codes, in decoder-ring style"
    # pdf_file is a filename, or a file opened in binary mode
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.units import cm, inch
    from reportlab.lib.enums import TA_CENTER

    if 0:
        # This works fine, but could not find a BOLD, fixed-width, 7-segment display font that 
        # was free for commerical. Change also one line before to use "Numbers" as font.
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        font_file = os.path.realpath(__file__+'/../numbers-font.ttf')
        pdfmetrics.registerFont(TTFont("Numbers", font_file))  

    # split into top and bottom halfs of numbers
    values = calc_values(secret) if not example else (['123123'] * NUM_CODES)
    valuesT, valuesB = modulate(values)

    style = TableStyle([    # (col,row) here
                # center all cells
                ('ALIGN', (0,0), (10,10), 'CENTER'),
                ('VALIGN', (0,0), (10,10), 'MIDDLE'),
                ('INNERGRID', (0,0), (10,10), 1, (0,0,0)),
                # larger headers
                ('FONTNAME', (0,0), (10,0), 'Helvetica-Bold'),
                ('FONTNAME', (0,0), (0,10), 'Helvetica-Bold'),
                ('FONTSIZE', (0,0), (10,0), 18),
                ('FONTSIZE', (0,0), (0,10), 18),
                ('LEADING', (0,0), (10,0), 18+2),
                ('LEADING', (0,0), (0,10), 18+2),

                # fine tune positiing of header line
                ('BOTTOMPADDING', (0,0), (10,0), 8),
                # .. left edge
                ('TOPPADDING', (0,0), (0,10), 1),
                ('BOTTOMPADDING', (0,0), (0,10), 4),

                # codes in fixed-width font
                ('FONTNAME', (1,1), (10,10), 'Courier-Bold'),
                #('FONTNAME', (1,1), (10,10), 'Numbers'),
            ])

    # This table will draw upside down and mirror-imaged
    class MirrorTable(Table):
        def draw(self):
            c = self.canv
            c.rotate(180)
            c.scale(-1, 1)
            c.translate(0, -self._height)
            Table.draw(self)

    # fold here line
    txt = ('-  '*20) + '    fold    ' + ('  -' *20)
    fold = Paragraph(txt, ParagraphStyle('style-name',
                fontName = 'Helvetica', alignment=TA_CENTER,
                spaceBefore = 0.15*inch,
                spaceAfter = 0.15*inch,
            ))

    doc = SimpleDocTemplate(pdf_file, pagesize={'a4': A4, 'letter': letter}[paper])

    hdr = [' '] + [X_COORDS[x] for x in range(10)]
    rowsT, rowsB = [hdr], [hdr]

    for y in range(10):
        rowsT.append([str((y+1) % 10)] + [valuesT[i] for i in range((y*10), (y*10)+10)])
        rowsB.append([str((y+1) % 10)] + [valuesB[i] for i in range((y*10), (y*10)+10)])

    table = Table(rowsT, style=style)
    table2 = MirrorTable(rowsB, style=style)

    elements = []
    elements.append(table)
    elements.append(fold)
    elements.append(table2)
    doc.build(elements) 

def write_private(path, data):
    "create a new file only its owner can read; never overwrites"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)

def read_secret(path):
    "load a secret from a file, or stdin if path is '-'"
    if path == '-':
        secret = sys.stdin.readline()
    else:
        with open(path, encoding='ascii') as f:
            secret = f.read()
    bits = len(decode_secret(secret)) * 8
    if bits < MIN_SECRET_BITS:
        print("warning: secret is only %d bits; use at least %d for anything real"
                    % (bits, MIN_SECRET_BITS), file=sys.stderr)
    return secret

def render_pdf(secret, paper):
    "build the whole PDF in memory, so that a failure leaves no files behind"
    buf = io.BytesIO()
    genpdf(buf, secret, paper=paper)
    return buf.getvalue()

def cmd_new(args):
    secret_file = args.secret_file or os.path.splitext(args.pdf)[0] + '.secret'
    secret = new_secret()
    data = render_pdf(secret, args.paper)
    write_private(secret_file, secret.encode('ascii') + b'\n')
    try:
        write_private(args.pdf, data)
    except OSError:
        os.unlink(secret_file)      # we just made it, and no card uses it
        raise
    print("Card to print:      %s" % args.pdf)
    print("Secret (keep safe): %s" % secret_file)

def cmd_pdf(args):
    write_private(args.pdf, render_pdf(read_secret(args.secret_file), args.paper))
    print("Card to print: %s" % args.pdf)

def cmd_text(args):
    print('\n'.join(text_version(read_secret(args.secret_file))))

def cmd_check(args):
    secret = read_secret(args.secret_file)
    xy_to_num(args.coord)           # complain about a bad coordinate before asking
    code = args.code
    if code is None:
        code = input("Code at %s: " % args.coord.upper())
    ok = valid_guess_xy(secret, args.coord, code)
    print("valid" if ok else "INVALID")
    return 0 if ok else 1

def main(argv=None):
    parser = argparse.ArgumentParser(description="Make and check printable cards of single-use codes.")
    sub = parser.add_subparsers(dest='command', required=True)

    def command(name, func, help):
        p = sub.add_parser(name, help=help, description=help)
        p.set_defaults(func=func)
        return p

    secret_help = "file holding the base32 secret, or - for stdin"
    paper = dict(choices=['a4', 'letter'], default='a4', help="paper size (default: %(default)s)")

    p = command('new', cmd_new, "make a new random secret and its card")
    p.add_argument('pdf', help="PDF file to create")
    p.add_argument('--secret-file', help="where to save the secret (default: PDF name with .secret)")
    p.add_argument('--paper', **paper)

    p = command('pdf', cmd_pdf, "make a card from an existing secret")
    p.add_argument('secret_file', help=secret_help)
    p.add_argument('pdf', help="PDF file to create")
    p.add_argument('--paper', **paper)

    p = command('text', cmd_text, "show all the codes as plain text (for debug)")
    p.add_argument('secret_file', help=secret_help)

    p = command('check', cmd_check, "check one code; exit status is 0 if valid, 1 if not")
    p.add_argument('secret_file', help=secret_help)
    p.add_argument('coord', help="position on the card, like B7")
    p.add_argument('code', nargs='?', help="the code (default: ask for it)")

    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except (OSError, ValueError, EOFError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    except ImportError as e:
        print("error: %s (try: pip install -r requirements.txt)" % e, file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())

# EOF
