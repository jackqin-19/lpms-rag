"""Conservative model-independent estimates, not an exact tokenizer."""
import math
import re


def estimate_tokens(text):
    # English characters are not tokens. Count word pieces plus punctuation
    # and whitespace separately; retain a conservative 2/token CJK allowance.
    # Long unbroken identifiers still consume budget, unlike a word counter.
    total = 0
    for part in re.findall(r'[A-Za-z]+|\d{1,3}|\s+|.', text, re.S):
        if part.isascii() and part.isalpha():
            total += math.ceil(len(part)/3)
        elif part.isascii():
            total += 1
        else:
            total += 2 if ord(part[0]) <= 0xffff else 4
    return total
