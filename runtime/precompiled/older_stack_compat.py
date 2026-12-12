#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The one session setting the older STACK pin needs on Maxima 5.50.

The older pin declares the noun operators `nounand`, `nounor` (assessment.mac) and `nouneq` (noun_simp.mac) both left- and
right-associative. Maxima 5.50 lists that pair among its inconsistent declarations and stops with "declare: inconsistent
declaration"; Maxima 5.49 accepted it. The newer pin declares only the left-associative property, so it needs nothing.

For the older pin only, a session removes the two associativity pairs from `*inconsistent-declarations*` before STACK loads, which
is Maxima 5.49's behaviour for exactly those declarations. No STACK byte and no Maxima byte changes. A session of the newer pin,
and every runtime shipped to a consumer, is untouched.

usage: older_stack_compat.py PIN     prints the Lisp form for the pin (nothing for another pin)
"""
import sys

OLDER_PIN = '10d323311b7f39fb7b092dd10ce75f7d8632f525'
LISP = ("(setq maxima::*inconsistent-declarations* (remove-if (lambda (pair) "
        "(member (car pair) '(maxima::$lassociative maxima::$rassociative))) maxima::*inconsistent-declarations*))")


def lisp_form(pin: str) -> str:
    return LISP if pin == OLDER_PIN else ''


def batch_line(pin: str) -> str:
    """A line for the start of a Maxima batch file, or an empty string."""
    return ':lisp ' + LISP + '\n' if pin == OLDER_PIN else ''


if __name__ == '__main__':
    sys.stdout.write(lisp_form(sys.argv[1]))
