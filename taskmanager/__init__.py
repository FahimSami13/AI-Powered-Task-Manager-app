import re

# Python keeps the last 512 patterns that it has worked out. Bolt knows more than a thousand, so it threw some away for every
# sentence and had to work them out again. That is most of what a sentence takes.
if getattr(re, "_MAXCACHE", 0):
    re._MAXCACHE = 4000
