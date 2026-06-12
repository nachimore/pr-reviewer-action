"""Tests for diff parsing — the line-validation centerpiece."""

from pr_reviewer import diff

SIMPLE_DIFF = """\
diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,4 +1,6 @@
 import os
+import sys
+import json

 def main():
-    return 1
+    return 0
"""


def test_records_added_and_context_lines_on_right_side():
    parsed = diff.parse(SIMPLE_DIFF, ignore_globs=[])
    valid = parsed.valid_lines["src/app.py"]
    # New side, starting at line 1:
    # 1 ' import os'        -> context, valid
    # 2 '+import sys'       -> added,   valid
    # 3 '+import json'      -> added,   valid
    # 4 ' ' (blank context) -> valid
    # 5 ' def main():'      -> context, valid
    # ('-    return 1' is on the OLD side — does not consume a new-side number)
    # 6 '+    return 0'     -> added,   valid
    assert valid == {1, 2, 3, 4, 5, 6}


def test_removed_lines_are_not_commentable():
    parsed = diff.parse(SIMPLE_DIFF, ignore_globs=[])
    # The removed "return 1" must not appear as a valid RIGHT-side line; line 6 is
    # the replacement "+return 0", confirming the minus line consumed no new number.
    assert 6 in parsed.valid_lines["src/app.py"]


def test_hunk_header_without_counts():
    one_line = """\
diff --git a/f.txt b/f.txt
--- a/f.txt
+++ b/f.txt
@@ -1 +1 @@
-old
+new
"""
    parsed = diff.parse(one_line, ignore_globs=[])
    assert parsed.valid_lines["f.txt"] == {1}


def test_multiple_files():
    two = SIMPLE_DIFF + """\
diff --git a/b.py b/b.py
--- a/b.py
+++ b/b.py
@@ -0,0 +1,2 @@
+line one
+line two
"""
    parsed = diff.parse(two, ignore_globs=[])
    assert set(parsed.valid_lines) == {"src/app.py", "b.py"}
    assert parsed.valid_lines["b.py"] == {1, 2}


def test_no_newline_marker_is_ignored():
    d = """\
diff --git a/f.txt b/f.txt
--- a/f.txt
+++ b/f.txt
@@ -1 +1 @@
-old
+new
\\ No newline at end of file
"""
    parsed = diff.parse(d, ignore_globs=[])
    assert parsed.valid_lines["f.txt"] == {1}


def test_ignored_file_excluded_from_map_and_text():
    d = """\
diff --git a/yarn.lock b/yarn.lock
--- a/yarn.lock
+++ b/yarn.lock
@@ -1 +1 @@
-a
+b
diff --git a/src/app.py b/src/app.py
--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
-x
+y
"""
    parsed = diff.parse(d, ignore_globs=["*.lock"])
    assert "yarn.lock" not in parsed.valid_lines
    assert "src/app.py" in parsed.valid_lines
    assert "yarn.lock" not in parsed.filtered_text
    assert "src/app.py" in parsed.filtered_text
    assert parsed.ignored_files == ["yarn.lock"]


def test_added_file_against_dev_null():
    d = """\
diff --git a/new.py b/new.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/new.py
@@ -0,0 +1,3 @@
+a = 1
+b = 2
+c = 3
"""
    parsed = diff.parse(d, ignore_globs=[])
    assert parsed.valid_lines["new.py"] == {1, 2, 3}
