(in-package #:maxima)

#+emscripten (load "/maxima-plot")

($put '$draw 2 '$version)

(unless (member :mk-defsystem *features*) ($load "lisp-utils/defsystem.lisp"))

(load (merge-pathnames (make-pathname :name "draw" :type "system") (maxima-load-pathname-directory)))

(mk:oos "draw" :compile)
