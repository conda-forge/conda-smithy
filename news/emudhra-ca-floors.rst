**Added:**

* <news item>

**Changed:**

* Change the default ``docker.fallback_image`` from ``linux-anvil-comp7``, which is no longer updated and still trusts the compromised eMudhra CA certificates, to ``linux-anvil-x86_64:alma10`` (the current Conda-Forge default).

**Deprecated:**

* <news item>

**Removed:**

* <news item>

**Fixed:**

* <news item>

**Security:**

* Require ``pixi >=0.82.1``, patched against the eMudhra CA certificate compromise, via ``requires-pixi`` in the generated ``pixi.toml``  of feedstocks with ``conda_install_tool: pixi``. Also require it in this repo's ``environment.yml``.
