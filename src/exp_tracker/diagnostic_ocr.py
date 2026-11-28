"""Diagnostic EXP fields from one OCR line, including partial and ambiguous evidence."""

import re

from .parsing import parse_exp


NUMBER = r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)'
PERCENT = r'[0-9]{1,2}\.[0-9]{2}'


def interpret(text):
    """Untrusted diagnostics: missing punctuation allowed, missing numbers never filled.

    Two quantities need an opening delimiter or whitespace plus an explicit percent
    sign. Concatenated numbers with a missing opener are deliberately ambiguous.
    """
    result = dict(exp=None, percentage=None, pair=None, bracketed_syntax=False,
                  trusted=False, reason='no_single_line', tokens=None)
    if text is None:
        return result
    strict = parse_exp(text)
    loose = re.fullmatch(rf'\s*(?:EXP[.:]?)?\s*({NUMBER})(\s*[\[(]\s*|\s+)'
                         rf'({PERCENT})\s*(%?)\s*[\])]?\s*', text, re.I)
    loose_pair = loose and (any(c in loose[2] for c in '[(') or loose[4] == '%')
    if strict is not None:
        result.update(exp=strict[0], percentage=strict[1], bracketed_syntax=True)
    elif loose_pair:
        result.update(exp=int(loose[1].replace(',', '').replace('.', '')), percentage=float(loose[3]))
    else:
        exp = re.match(rf'\s*(?:EXP[.:]?)?\s*({NUMBER})\s*[\[(]', text, re.I)
        percent = re.search(rf'[\[(]\s*({PERCENT})\s*%\s*[\])]?\s*$', text)
        result.update(exp=int(exp[1].replace(',', '').replace('.', '')) if exp else None,
                      percentage=float(percent[1]) if percent else None)
    tokens = re.fullmatch(r'\s*(?:EXP[.:]?)?\s*([^\[\]()]+)[\[(]([^\[\]()%]+)%?[\])]?\s*', text, re.I)
    if tokens:
        result['tokens'] = dict(exp=tokens[1].strip(), percentage=tokens[2].strip())
    delimited = re.fullmatch(r'\s*(?:EXP[.:]?)?\s*([^\[\(]+)[\[(]([^%]+)%(.*)', text, re.I)
    if delimited:
        # Explicitly retain extra suffix digits; token diagnostics never rescue a pair.
        result['tokens'] = dict(exp=delimited[1].strip(), percentage=delimited[2].strip(),
                                suffix=delimited[3])
    if strict is not None or loose_pair:
        if result['exp'] > 2**63-1 or not 0 <= result['percentage'] < 100:
            result['reason'] = 'out_of_range'
        elif result['exp'] == 0 and result['percentage'] != 0:
            result['reason'] = 'inconsistent_zero'
        else:
            result['pair'] = [result['exp'], result['percentage']]
            result['reason'] = 'bracketed_diagnostic' if result['bracketed_syntax'] else 'insufficient_punctuation'
    else:
        result['reason'] = 'partial_or_unparseable'
    return result


def bracketed_pair(parsed):
    """A strict candidate is separate from the diagnostic record retained with it."""
    if parsed['bracketed_syntax'] and parsed['pair'] is not None:
        return parsed['pair'].copy()
    return None
