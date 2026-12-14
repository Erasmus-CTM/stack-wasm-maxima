;;; SPDX-License-Identifier: AGPL-3.0-or-later
;;; Start-up file for the same-source NATIVE Maxima that the acceptance replays use (via MAXIMA_USERDIR).
;;;
;;; The Wasm runtime is built with ECL's bytecodes compiler only (--with-cmp=no --with-bytecmp=builtin), so Maxima's
;;; compile() and translate-and-load never run the C compiler there. A native build compiles with the C compiler, and
;;; ECL 26.5.5 checks the declared types of translated code: a block variable that Maxima declares boolean (simp) and
;;; leaves unbound at block entry is then rejected when the function is called ("The constant value $SIMP is not a
;;; BOOLEAN"). Installing the bytecodes compiler first makes the native reference evaluate the same way the Wasm
;;; runtime does, so the replays compare the programs and not the C compiler's type checks.
(ext:install-bytecodes-compiler)
