**Added:**

* ``linter.skip`` in feedstock configuration now accepts ``LinterMessage`` class names to provide a more fine-grained control over skipped lints. An additional subset of lints can now be skipped. (#2793)

**Changed:**

* <news item>

**Deprecated:**

* The legacy ``linter.skip`` values are now deprecated in favor of ``LinterMessage`` class names, and trigger a hint. (#2793)

**Removed:**

* <news item>

**Fixed:**

* All previously supported legacy ``linter.skip`` values are now permitted in the schema. (#2793)

**Security:**

* <news item>
