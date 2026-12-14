; SPDX-License-Identifier: AGPL-3.0-or-later
; Translation-process adapter only. Pinned Maxima/STACK files are unchanged.
(in-package :maxima)
(load (merge-pathnames #P"display2d-bridge.lisp" *load-truename*))
(defun ctm-stack-noun-translator-present-p (symbol)
  (loop for tail on (symbol-plist symbol) by #'cddr
        thereis (eq (car tail) 'translate)))

(defun ctm-translate-stack-noun-call (form)
  ;; Use ordinary apply dispatch for STACK's two TeX constructors and nounor.
  ;; mfunction-call warns for these unbound/self-bound noun symbols, contaminating
  ;; captured validation output. Fixed noun construction would lose dispatch.
  ;; Translate arguments normally so compiled lexical locals remain available.
  ;; Quote the original operator: ordinary function definitions retain priority
  ;; over its value cell, just as in an interpreted call.
  (translate `(($apply) ((mquote) ,(caar form)) ((mlist) ,@(cdr form)))))

(defun ctm-with-stack-noun-call-translation (thunk)
  (let ((originals
          (mapcar (lambda (symbol)
                    (list symbol (get symbol 'translate)
                          (ctm-stack-noun-translator-present-p symbol)))
                  '($texcolor $texcolorplain $nounor))))
    (unwind-protect
         (progn
           (dolist (row originals)
             (setf (get (first row) 'translate) 'ctm-translate-stack-noun-call))
           (funcall thunk))
      (dolist (row originals)
        (if (third row)
            (setf (get (first row) 'translate) (second row))
            (remprop (first row) 'translate)))
      (unless (every (lambda (row)
                       (and (eq (get (first row) 'translate) (second row))
                            (eq (ctm-stack-noun-translator-present-p (first row))
                                (third row))))
                     originals)
        (error "Translation-process noun translators were not restored")))))

(defparameter *ctm-stack-special-forms* '($mminusbp100 $mminusbp101 $mminusbp120 $mminusbp134)
  "STACK's four binding-power special forms (stacktex.lisp defmspec); the entry calls them while displaying expressions.")

(defun ctm-translation-time-special-form (form)
  (declare (ignore form))
  (error "Placeholder special form: only its presence is used while translating"))

(defun ctm-with-stack-special-forms-known (thunk)
  ;; The translator turns a call to an unknown name into mfunction-call, whose first execution prints a
  ;; once-only warning into whatever output is being captured (the first displayed list then validates as
  ;; invalid). A known special form is translated into an ordinary meval of the call, which finds the
  ;; real definition at run time. Only the presence of the property matters during translation.
  (let ((originals (mapcar (lambda (symbol) (list symbol (get symbol 'mfexpr*) (and (get symbol 'mfexpr*) t)))
                           *ctm-stack-special-forms*)))
    (unwind-protect
         (progn
           (dolist (row originals)
             (unless (second row)
               (setf (get (first row) 'mfexpr*) 'ctm-translation-time-special-form)))
           (funcall thunk))
      (dolist (row originals)
        (if (third row)
            (setf (get (first row) 'mfexpr*) (second row))
            (remprop (first row) 'mfexpr*)))
      (unless (every (lambda (row) (eq (get (first row) 'mfexpr*) (second row))) originals)
        (error "Translation-process special forms were not restored")))))

(defun ctm-boolean-mode-variables ()
  "Maxima option variables the translator treats as boolean-valued (mode property $boolean), except the constants."
  (let ((found nil))
    (do-symbols (symbol (find-package :maxima))
      (when (and (eq (symbol-package symbol) (find-package :maxima))
                 (eq (get symbol 'mode) '$boolean)
                 (not (member symbol '($true $false t nil))))
        (push symbol found)))
    (sort found #'string< :key #'symbol-name)))

(defun ctm-with-boolean-mode-hints-removed (thunk)
  ;; The translator declares an option variable such as simp or keepfloat boolean in every block that lists it as a
  ;; local, but an unbound local holds its own symbol, as a source-loaded block does. ECL 26.5.5's C compiler
  ;; rejects that value when the function is called (The constant value $SIMP is not a BOOLEAN). Without the hint the
  ;; translated block evaluates exactly as the interpreted one. The mode property is restored afterwards.
  (let ((variables (ctm-boolean-mode-variables)))
    (unless (member '$simp variables)
      (error "Expected the pinned translator to hint simp as boolean"))
    (unwind-protect
         (progn
           (dolist (variable variables) (remprop variable 'mode))
           (funcall thunk))
      (dolist (variable variables) (setf (get variable 'mode) '$boolean))
      (unless (every (lambda (variable) (eq (get variable 'mode) '$boolean)) variables)
        (error "Translation-process boolean mode hints were not restored")))))

(defun ctm-props-registration-p (form)
  (and (consp form)
       (or (and (eq (car form) 'add2lnc) (eq (third form) '$props))
           (ctm-props-registration-p (car form))
           (ctm-props-registration-p (cdr form)))))
(defun ctm-translate-stack-entry (source)
  (let* ((originals nil)
         ($packagefile t))
    (do-symbols (variable (find-package :maxima))
      (when (and (eq (symbol-package variable) (find-package :maxima))
                 (functionp (get variable 'assign)))
        (push (cons variable (get variable 'assign)) originals)))
    (unless (assoc '$display2d originals)
      (error "Expected the pinned display2d hook among adapter inputs"))
    (setf originals (sort originals #'string< :key (lambda (row) (symbol-name (car row)))))
    (let ((*print-length* nil) (*print-level* nil))
      (format t "~&CTM-ASSIGNMENT-HOOKS|~S~%" (mapcar #'car originals)))
    (let ((*ctm-original-assignment-hooks* originals))
      (unwind-protect
           (progn
             (dolist (row originals)
               (setf (get (car row) 'assign) 'ctm-stack-assignment-bridge))
             (let ((result (ctm-with-boolean-mode-hints-removed
                             (lambda ()
                               (ctm-with-stack-special-forms-known
                                (lambda ()
                                  (ctm-with-stack-noun-call-translation
                                   (lambda () (translate-file source nil)))))))))
               (with-standard-io-syntax
                 (let ((*package* (find-package :maxima)) (*read-eval* nil)
                       (eof (gensym)) (dependencies nil))
                   (with-open-file (stream (make-pathname :defaults source :type "LISP"))
                     (loop for form = (read stream nil eof) until (eq form eof)
                           do (when (ctm-props-registration-p form)
                                (error "Package entry still registers translated functions in props"))
                              (dolist (dependency '("assessment.mac" "stack_logic.lisp"))
                                (when (equal form (list 'simplify (list '$load dependency)))
                                  (pushnew dependency dependencies :test #'equal)))))
                   (unless (every (lambda (name) (member name dependencies :test #'equal))
                                  '("assessment.mac" "stack_logic.lisp"))
                     (error "Translated entry lost an original runtime dependency load"))))
               (format t "~&CTM-PACKAGE-REGISTRATION-OK~%")
               result))
        (dolist (row originals) (setf (get (car row) 'assign) (cdr row)))
        (unless (every (lambda (row) (eq (get (car row) 'assign) (cdr row))) originals)
          (error "Translation-process assignment hooks were not restored"))))))
