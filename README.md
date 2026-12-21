Overview
--------

`conda-smithy` is a tool for combining a conda recipe with configurations to build using freely hosted CI services into a single repository, also known as a feedstock.
`conda-smithy` is still a work-in-progress, but when complete, `conda-smithy` will:

+ Create a git repo with a conda recipe and the files to run conda builds via CI
  services.
+ Register the repo on github and push it.
+ Connect the repo to the CI services dev.azure.com

[![tests](https://github.com/conda-forge/conda-smithy/actions/workflows/tests.yml/badge.svg)](https://github.com/conda-forge/conda-smithy/actions/workflows/tests.yml)
[![Coverage Status](https://coveralls.io/repos/github/conda-forge/conda-smithy/badge.svg?branch=main)](https://coveralls.io/github/conda-forge/conda-smithy?branch=main)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/ambv/black)

Installation
------------

The easiest way to install conda-smithy is to use conda and conda-forge:

```sh
conda install -n root -c conda-forge conda-smithy
```

To install conda-smithy from source, see the requirements file in `requirements.txt`, clone this
repo, and `python -m pip install .`.

Setup
-----

You need a token from github to try out
`conda-smithy`. The commands which need this will tell you where to get these tokens and where to
place them. If you need help getting tokens please ask on the
[conda-forge google group](https://groups.google.com/forum/?hl=en#!forum/conda-forge).

You should be able to test parts of `conda-smithy` with whatever tokens you have.
For example, you should be able to `conda smithy register-github` without the CI service tokens.
Re-rendering an existing feedstock is also possible without CI service tokens set.

Re-rendering an existing feedstock
----------------------------------

Periodically feedstocks need to be upgraded to include new features. To do
this we use `conda-smithy` to go through a process called re-rendering.
Make sure you have installed `conda-smithy` before proceeding.
Re-rendering an existing feedstock is possible without CI service tokens set.

1. `cd <feedstock directory>`
2. `conda smithy rerender [--commit]`
3. Commit and push all changes

Optionally one can commit the changes automatically with `conda-smithy` version `1.4.1+`.
To do this just use the `--commit`/`-c` option. By default this will open an editor to make a commit.
It will provide a default commit message and show the changes to be added. If you wish to do this
automatically, please just use `--commit auto`/`-c auto` and it will use the stock commit message.

Making a new feedstock
----------------------

1. **Make the feedstock repo:** `conda smithy init
<directory_of_conda_recipe>`.     For a recipe called `foo`, this creates a
directory called `foo-feedstock`, populates it with CI setup skeletons, adds the recipe under
`recipe` and initializes it as a git repo.

2. **Create a github repo:** `conda smithy register-github --organization conda-forge ./foo-feedstock`.
This requires a github token. You can try it out with a github user account
instead of an organization by replacing the organization argument with
`--user github_user_name`. If you are interested in adding teams for your feedstocks,
you can provide the `--add-teams` option to create them. This can be done when creating
the feedstock or after.

3. **Register the feedstock with CI services:**
`conda smithy register-ci --organization conda-forge --feedstock_directory ./foo-feedstock`.
This requires tokens for the CI services. You can give the name of a user instead
of organization with `--user github_user_name`. By default this command requires an Anaconda/Binstar token
to be available in `~/.conda-smithy/anaconda.token`, or as BINSTAR_TOKEN in the environment. This can be opted
out of by specifying `--without-anaconda-token`, as such execpted package uploads will not be attempted.
     * For Azure, you will have to create a service connection with the same name as your github user or org
        `https://dev.azure.com/YOUR_ORG/feedstock-builds/_settings/adminservices`
     * For Azure builds, you will have to export the environment variable `AZURE_ORG_OR_USER` to point to your Azure org
     * If this is your first build on Azure, make sure to add [Library Variable Group](https://docs.microsoft.com/en-us/azure/devops/pipelines/process/variables?view=azure-devops&tabs=yaml%2Cbatch#share-variables-across-pipelines) containing your BINSTAR_TOKEN for automated anaconda uploads.

4. **Specify the feedstock channel and label:**
   Optionally, you can specify source channels and choose a channel to upload to in `recipe/conda_build_config.yaml`.
     ```yaml
     channel_sources:
       - mysourcechannel1,mysourcechannel2,conda-forge,defaults
     channel_targets:
       - target_channel target_label
     ```
   Default source channels are `conda-forge,defaults`. Default for channel targets is `conda-forge main`.

5. **Specify your branding in the README.md:**
   Optionally, you can specify the branding on the README.md file by adding the following the `conda-forge.yml` file:
   ```
   github:
     user_or_org: YOUR_GITHUB_USER_OR_ORG
   ```

6. **Re-render the feedstock:** ``conda smithy rerender --feedstock_directory ./foo-feedstock``

7. **Commit the changes:** ``cd foo-feedstock && git commit``, then push ``git push upstream master``.

Running a build
---------------

When everything is configured you can trigger a build with a push to the feedstock repo on github.

Developing `conda-smithy`
-----------------------

If you don’t already have a conda-based environment manager, install one. For example [Miniforge](https://github.com/conda-forge/miniforge).

To develop `conda-smithy`, use said environment manager and create an environment based on the included `environment.yml` file.

```sh
$ conda env create -f environment.yml
```

Then activate the environment, check that it works and install the dependencies:

```sh
$ conda activate conda-smithy
$ which python
# ☝️ should now point to an environment-specific python
$ python -m pip install -e . --no-deps
```

You might want to switch Python versions, for example if you wish to exactly replicate a CI issue locally. To do that:

```sh
conda install -n conda-smithy python=x.y
```

### Testing

Run all tests with `pytest`.

Run specific test file:
```sh
pytest tests/test_configure_feedstock.py
```

Run specific test within a file:
```sh
pytest tests/test_configure_feedstock.py::test_cuda_enabled_render
```

Run with coverage (this is how the tests are run in CI):

```sh
pytest tests --cov conda_smithy --cov-report lcov --cov-report term-missing
```

#### Troubleshooting Tests

If test coverage is reported as 0%, your `pytest` and `pytest-cov` plugin might be from different environments/Python instances. You can force the use the of the environment versions by prefixing the commands with `python -m`, so to run the tests with coverage:

```sh
python -m pytest tests --cov conda_smithy --cov-report lcov --cov-report term-missing
```

### Linting and Formatting

This repo currently uses `flake8` for linting (but doesn’t enforce it) and `black` for auto-formatting. `black` is already configured in the pre-commit hook, but you can run it manually whenever you like with:

```sh
pre-commit run --all-files
```

To run flake, just type `flake8`. Note that `black` doesn’t auto-fix all errors found by `flake8`.

Releasing conda-smithy
----------------------

Before making a release, consult `@conda-forge/core` and wait some time for objections.

To release a new version of conda-smithy, run the
[release workflow](https://github.com/conda-forge/conda-smithy/actions/workflows/release.yml)
from the `main` branch. By default, the version is today's date (UTC) in `YYYY.M.D` format
(e.g. `2026.12.20`); a manual override can be passed as input, e.g. to release twice on
the same day (increment the day by one in such cases). The workflow acts as `conda-forge-admin`
(via the `CONDA_FORGE_ADMIN_TOKEN` secret) and

* uses [rever](https://regro.github.io/rever-docs/index.html) to update `AUTHORS.rst` and
  to collate the entries in `news/` into `CHANGELOG.rst`,
* pushes these commits and the `vYYYY.M.D` tag to `main`,
* creates a GitHub release with the changelog entry and the sdist attached.

Afterwards, the version in
[conda-smithy-feedstock](https://github.com/conda-forge/conda-smithy-feedstock)
needs to be updated (the autotick bot will usually open a PR).

Deprecation policy
------------------

`conda-smithy`'s API is defined as the collection of all reachable symbols whose fully qualified import
path does not feature a leading underscore in any of its components. The API covers renames
and, if callable, changes in signatures (argument and keyword argument names and types,
plus the return types). The API also covers the command-line interface. Any other symbol may change
at any time and has no guaranteed API.

All API changes must undergo a 60-day deprecation period, must be clearly indicated via
a `DeprecationWarning`, and must have a news entry in the ``Deprecated`` section.

Conda-smithy in a nutshell
--------------------------

#### xkcd 1319: Automation

[![xkcd 1319: Automation](https://imgs.xkcd.com/comics/automation.png)](https://xkcd.com/1319/)
