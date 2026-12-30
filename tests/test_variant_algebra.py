from __future__ import annotations

import platform
from textwrap import dedent

import pytest

from conda_smithy.variant_algebra import (
    parse_migrator_ts,
    parse_variant,
    variant_add,
)

tv1 = parse_variant("""\
foo:
    - 1.10
bar:
    - 2
""")

tv2 = parse_variant("""\
foo:
    - 1.2
bar:
    - 3
""")

tv3 = parse_variant("""\
baz:
    - 1
bar:
    - 3
""")

tv4 = parse_variant("""\
baz:
    - 1
bar:
    - 0
    - 6
""")


def test_add():
    variant_add(tv1, tv2)

    # %%

    variant_add(tv1, tv3)

    # %%

    variant_add(tv2, tv3)
    # %%

    variant_add(tv1, variant_add(tv2, tv3))

    # %%

    variant_add(tv1, tv4)

    # %%

    variant_add(tv4, tv1)


def test_ordering():
    start = parse_variant(dedent("""\
    c_compiler:
        - toolchain
    """))

    mig_compiler = parse_variant(dedent("""\
    __migrator:
        ordering:
            c_compiler:
                - toolchain
                - gcc
    c_compiler:
        - gcc
    """))

    res = variant_add(start, mig_compiler)
    assert res["c_compiler"] == ["gcc"]


def test_ordering_with_tail():
    # c.f. https://github.com/conda-forge/conda-smithy/issues/2331
    start = parse_variant(dedent("""\
    cuda_compiler_version:
        - "None"
        - "12.6"
    """))

    cuda_migrator = parse_variant(dedent("""\
    __migrator:
        ordering:
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
    cuda_compiler_version:
        - "12.9"
    """))

    res = variant_add(start, cuda_migrator)
    assert res["cuda_compiler_version"] == ["None", "12.9"]


@pytest.mark.parametrize("gcc_for_12dot6", ["13", "14", "15", "16"])
def test_ordering_with_primary_key(gcc_for_12dot6):
    # ensure that GCC pins matching the respective CUDA versions get merged
    # correctly; the GCC pin for 12.6 should never get picked since that CUDA
    # version gets dropped in the merge of the primary keys (based on ordering).
    start = parse_variant(dedent(f"""\
    cuda_compiler_version:
        - "None"
        - "12.6"
    c_compiler_version:
        - "15"
        - "{gcc_for_12dot6}"
    zip_keys:
        - - c_compiler_version
          - cuda_compiler_version
    """))

    cuda_migrator = parse_variant(dedent("""\
    __migrator:
        primary_key: cuda_compiler_version
        ordering:
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
    cuda_compiler_version:
        - "12.9"
    c_compiler_version:
        - "14"
    """))

    res = variant_add(start, cuda_migrator)
    assert res["cuda_compiler_version"] == ["None", "12.9"]
    assert res["c_compiler_version"] == ["15", "14"]


@pytest.mark.parametrize("initial_min", ["12.6", "None"])
def test_ordering_with_tail_and_readd(initial_min):
    # test interaction between migrating CUDA from ("None", "12.6") to ("None", "12.9"),
    # while also allowing an opt-in migrator to re-add CUDA 11.8, see
    # https://github.com/conda-forge/conda-forge-pinning-feedstock/pull/7472
    # since CUDA for PPC was removed, need to handle cuda_compiler_version_min == "None"
    start = parse_variant(dedent(f"""\
    cuda_compiler:
        - cuda-nvcc
    cuda_compiler_version:
        - "None"
        - "12.6"
    cuda_compiler_version_min:
        - "{initial_min}"
    """))

    cuda129_migrator = parse_variant(dedent("""\
    __migrator:
        ordering:
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
                - "11.8"
    cuda_compiler_version:
        - "12.9"
    """))

    cuda118_migrator = parse_variant(dedent("""\
    __migrator:
        operation: key_add
        primary_key: cuda_compiler_version
        additional_zip_keys:
            - cuda_compiler
        ordering:
            cuda_compiler:
                - None
                - cuda-nvcc
                - nvcc
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
                - "11.8"
            cuda_compiler_version_min:
                - "None"
                - "12.6"
                - "12.9"
                - "11.8"
    cuda_compiler_version:
        - "11.8"
    cuda_compiler_version_min:
        - "11.8"
    cuda_compiler:
        - nvcc
    """))

    res = variant_add(start, cuda129_migrator)
    res2 = variant_add(res, cuda118_migrator)
    assert res2["cuda_compiler_version"] == ["None", "12.9", "11.8"]
    assert res2["cuda_compiler"] == ["cuda-nvcc", "cuda-nvcc", "nvcc"]
    assert res2["cuda_compiler_version_min"] == ["11.8"]


def test_ordering_with_coinciding_pk():
    # test interaction between tegra migrator, which uses `primary_key: cuda_compiler_version` but
    # *does not* set a previously-unknown value for it (the distinguishing key `arm_variant_type`
    # cannot be the primary key, because it needs to be zipped into `cuda_compiler_version`).
    # therefore, this tests that uniqueness a new _set_ of values across the relevant zip_keys
    # will still be inserted, not discarded
    start = parse_variant(dedent("""\
    cuda_compiler:
        - cuda-nvcc
    cuda_compiler_version:
        - "None"
        - "12.6"
    # does not participate in first two migrations!
    arm_variant_type:
        - "sbsa"
    """))

    cuda129_migrator = parse_variant(dedent("""\
    __migrator:
        ordering:
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
                - "11.8"
    cuda_compiler_version:
        - "12.9"
    """))

    cuda130_migrator = parse_variant(dedent("""\
    __migrator:
        operation: key_add
        primary_key: cuda_compiler_version
        ordering:
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
                - "13.0"
    cuda_compiler_version:
        - "13.0"
    """))

    tegra_migrator = parse_variant(dedent("""\
    __migrator:
        operation: key_add
        primary_key: cuda_compiler_version
        ordering:
            arm_variant_type:
                - None
                - sbsa
                - tegra
        additional_zip_keys:
            - arm_variant_type
    # same value as before in primary_key!
    cuda_compiler_version:
        - "12.9"
    arm_variant_type:
        - "tegra"
    """))

    res = variant_add(start, cuda129_migrator)
    res2 = variant_add(res, cuda130_migrator)
    res3 = variant_add(res2, tegra_migrator)
    assert res3["cuda_compiler_version"] == ["None", "12.9", "12.9", "13.0"]
    assert res3["arm_variant_type"] == ["sbsa", "sbsa", "tegra", "sbsa"]


@pytest.mark.parametrize("initial_min", ["12.6", "None"])
def test_fail_on_missing_zip_component(initial_min):
    # since CUDA for PPC was removed, need to handle cuda_compiler_version_min == "None"
    start = parse_variant(dedent(f"""\
    cuda_compiler:
        - cuda-nvcc
    cuda_compiler_version:
        - "None"
        - "12.9"
    cuda_compiler_version_min:
        - "{initial_min}"
    c_stdlib_version:
        - "2.17"
        - "2.28"
    zip_keys:
        - - cuda_compiler_version
          - c_stdlib_version
    """))

    # if this migrator is missing c_stdlib_version, the migration should not be
    # insert `c_stdlib_version: None` silently, but the rerender needs to fail
    cuda118_migrator = parse_variant(dedent("""\
    __migrator:
        operation: key_add
        primary_key: cuda_compiler_version
        additional_zip_keys:
            - cuda_compiler
        ordering:
            cuda_compiler:
                - None
                - cuda-nvcc
                - nvcc
            cuda_compiler_version:
                - "12.6"
                - "None"
                - "12.9"
                - "11.8"
            cuda_compiler_version_min:
                - "None"
                - "12.6"
                - "12.9"
                - "11.8"
    cuda_compiler_version:
        - "11.8"
    cuda_compiler_version_min:
        - "11.8"
    cuda_compiler:
        - nvcc
    # commented out intentionally!
    # c_stdlib_version:
    #     - "2.17"
    """))

    with pytest.raises(ValueError):
        variant_add(start, cuda118_migrator)


def test_no_ordering():
    start = parse_variant(dedent("""\
    xyz:
        - 1
    """))

    mig_compiler = parse_variant(dedent("""\
    __migrator:
        kind:
            version
        migration_no:
            1
    xyz:
        - 2
    """))

    res = variant_add(start, mig_compiler)
    assert res["xyz"] == ["2"]


def test_no_ordering_value_already_present():
    start = parse_variant(dedent("""\
    pythia8:
        - 8.311
        - 8.312
        - 8.318
    """))

    mig = parse_variant(dedent("""\
    __migrator:
        kind:
            version
        migration_number:
            1
    pythia8:
        - 8.318
    """))

    res = variant_add(start, mig)
    assert res["pythia8"] == ["8.311", "8.312", "8.318"]


def test_no_ordering_value_not_present():
    start = parse_variant(dedent("""\
    pythia8:
        - 8.311
        - 8.312
    """))

    mig = parse_variant(dedent("""\
    __migrator:
        kind:
            version
        migration_number:
            1
    pythia8:
        - 8.318
    """))

    res = variant_add(start, mig)
    assert res["pythia8"] == ["8.318", "8.312"]


def test_ordering_value_already_present():
    # With an ordering the merge is done by value, so the existing values are
    # kept by variant_key_add itself rather than by the shortcut for unordered keys
    start = parse_variant(dedent("""\
    pythia8:
        - 8.311
        - 8.312
        - 8.318
    """))

    mig = parse_variant(dedent("""\
    __migrator:
        kind:
            version
        migration_number:
            1
        ordering:
            pythia8:
                - 8.311
                - 8.312
                - 8.318
    pythia8:
        - 8.318
    """))

    res = variant_add(start, mig)
    assert res["pythia8"] == ["8.311", "8.312", "8.318"]


def test_no_ordering_value_already_present_zipped():
    # pythia8 is zipped with hepmc3, so its values must be merged position by
    # position like the hepmc3 values. Keeping the existing pythia8 values would
    # pair 8.311 with the migrated hepmc3 3.3.
    start = parse_variant(dedent("""\
    pythia8:
        - 8.311
        - 8.312
        - 8.318
    hepmc3:
        - 3.2.5
        - 3.2.6
        - 3.2.7
    zip_keys:
        - - pythia8
          - hepmc3
    """))

    mig = parse_variant(dedent("""\
    __migrator:
        kind:
            version
        migration_number:
            1
    pythia8:
        - 8.318
    hepmc3:
        - 3.3
    zip_keys:
        - - pythia8
          - hepmc3
    """))

    res = variant_add(start, mig)
    assert res["pythia8"] == ["8.318", "8.312", "8.318"]
    assert res["hepmc3"] == ["3.3", "3.2.6", "3.2.7"]


def test_ordering_downgrade():
    start = parse_variant(dedent("""\
    jpeg:
        - 3.0
    """))

    mig_compiler = parse_variant(dedent("""\
    __migrator:
        ordering:
            jpeg:
                - 3.0
                - 2.0
    jpeg:
        - 2.0
    """))

    res = variant_add(start, mig_compiler)
    assert res["jpeg"] == ["2.0"]


def test_ordering_space():
    start = parse_variant(dedent("""\
    python:
        - 2.7
    """))

    mig_compiler = parse_variant(dedent("""\
    python:
        - 2.7 *_cpython
    """))

    res = variant_add(start, mig_compiler)
    assert res["python"] == ["2.7 *_cpython"]


def test_new_pinned_package():
    start = parse_variant(dedent("""\
    pin_run_as_build:
        jpeg:
            max_pin: x
    jpeg:
        - 3.0
    """))

    mig_compiler = parse_variant(dedent("""\
    pin_run_as_build:
        gprc-cpp:
            max_pin: x.x
    gprc-cpp:
        - 1.23
    """))

    res = variant_add(start, mig_compiler)
    assert res["gprc-cpp"] == ["1.23"]
    assert res["pin_run_as_build"]["gprc-cpp"]["max_pin"] == "x.x"


def test_zip_keys():
    start = parse_variant(dedent("""\
    zip_keys:
        -
            - vc
            - python
        -
            - qt
            - pyqt
    """))

    mig_compiler = parse_variant(dedent("""\
    zip_keys:
        -
            - python
            - vc
            - vc_runtime
        -
            - root
            - c_compiler
    """))

    res = variant_add(start, mig_compiler)

    assert len(res["zip_keys"]) == 3
    assert ["python", "vc", "vc_runtime"] in res["zip_keys"]


def test_migrate_windows_compilers():
    start = parse_variant(dedent("""
        c_compiler:
            - vs2008
            - vs2015
        vc:
            - '9'
            - '14'
        zip_keys:
            - - vc
              - c_compiler
        """))

    mig = parse_variant(dedent("""
        c_compiler:
            - vs2008
            - vs2017
        vc:
            - '9'
            - '14.1'
        """))

    res = variant_add(start, mig)

    assert len(res["c_compiler"]) == 2
    assert res["c_compiler"] == ["vs2008", "vs2017"]
    assert len(res["zip_keys"][0]) == 2


def test_pin_run_as_build():
    start = parse_variant(dedent("""\
    pin_run_as_build:
        python:
            max_pin: x.x
        boost-cpp:
            max_pin: x
    """))

    mig_compiler = parse_variant(dedent("""\
    pin_run_as_build:
        boost-cpp:
            max_pin: x.x
        rust:
            max_pin: x
    """))

    res = variant_add(start, mig_compiler)

    assert len(res["pin_run_as_build"]) == 3


@pytest.mark.skipif(
    platform.system() == "Darwin" and platform.machine() == "arm64",
    reason="No Python below 3.8 on Apple Silicon",
)
def test_py39_migration():
    """Test that running the python 3.9 keyadd migrator has the desired effect."""
    base = parse_variant(dedent("""
            python:
              - 3.6.* *_cpython    # [not (osx and arm64)]
              - 3.7.* *_cpython    # [not (osx and arm64)]
              - 3.8.* *_cpython
            python_impl:
              - cpython
            zip_keys:
              -
                - python
              -                             # ["linux-64"]
                - cuda_compiler_version     # ["linux-64"]
                - docker_image              # ["linux-64"]

            """))

    migration_pypy = parse_variant(dedent("""
    python:
      - 3.6.* *_cpython   # [not (osx and arm64)]
      - 3.7.* *_cpython   # [not (osx and arm64)]
      - 3.8.* *_cpython
      - 3.6.* *_73_pypy   # [not (osx and arm64)]

    numpy:
      - 1.16       # [not (osx and arm64)]
      - 1.16       # [not (osx and arm64)]
      - 1.16
      - 1.18       # [not (osx and arm64)]

    python_impl:
      - cpython    # [not (osx and arm64)]
      - cpython    # [not (osx and arm64)]
      - cpython
      - pypy       # [not (osx and arm64)]


    zip_keys:
      -
        - python
        - numpy
        - python_impl
    """))

    migration_py39 = parse_variant(dedent("""
        __migrator:
            operation: key_add
            primary_key: python
            ordering:
                python:
                    - 3.6.* *_cpython
                    - 3.9.* *_cpython   # new entry
                    - 3.7.* *_cpython
                    - 3.8.* *_cpython
                    - 3.6.* *_73_pypy
        python:
          - 3.9.* *_cpython
        # additional entries to add for zip_keys
        numpy:
          - 1.100
        python_impl:
          - cpython
        """))

    res = variant_add(base, migration_pypy)
    res2 = variant_add(res, migration_py39)

    assert res2["python"] == migration_py39["__migrator"]["ordering"]["python"]
    # assert that we've ordered the numpy bits properly
    assert res2["numpy"] == [
        "1.16",
        "1.100",
        "1.16",
        "1.16",
        "1.18",
    ]

    res3 = variant_add(base, migration_py39)
    assert res3["python"] == [
        "3.6.* *_cpython",
        "3.9.* *_cpython",  # newly added
        "3.7.* *_cpython",
        "3.8.* *_cpython",
    ]
    # The base doesn't have an entry for numpy
    assert "numpy" not in res3


@pytest.mark.skipif(
    platform.system() == "Darwin" and platform.machine() == "arm64",
    reason="No Python below 3.8 on Apple Silicon",
)
def test_multiple_key_add_migration():
    """Test that running the python 3.9 keyadd migrator has the desired effect."""
    base = parse_variant(dedent("""
            python:
              - 3.6.* *_cpython    # [not (osx and arm64)]
              - 3.7.* *_cpython    # [not (osx and arm64)]
              - 3.8.* *_cpython
            python_impl:
              - cpython
            zip_keys:
              -
                - python
              -                             # ["linux-64"]
                - cuda_compiler_version     # ["linux-64"]
                - docker_image              # ["linux-64"]

            """))

    migration_pypy = parse_variant(dedent("""
    python:
      - 3.6.* *_cpython   # [not (osx and arm64)]
      - 3.7.* *_cpython   # [not (osx and arm64)]
      - 3.8.* *_cpython
      - 3.6.* *_73_pypy   # [not (osx and arm64)]

    numpy:
      - 1.16       # [not (osx and arm64)]
      - 1.16       # [not (osx and arm64)]
      - 1.16
      - 1.18       # [not (osx and arm64)]

    python_impl:
      - cpython    # [not (osx and arm64)]
      - cpython    # [not (osx and arm64)]
      - cpython
      - pypy       # [not (osx and arm64)]


    zip_keys:
      -
        - python
        - numpy
        - python_impl
    """))

    migration_py39 = parse_variant(dedent("""
        __migrator:
            operation: key_add
            primary_key: python
            ordering:
                python:
                    - 3.6.* *_cpython
                    - 3.9.* *_cpython   # new entry
                    - 3.10.* *_cpython  # new entry
                    - 3.7.* *_cpython
                    - 3.8.* *_cpython
                    - 3.6.* *_73_pypy
        python:
          - 3.9.* *_cpython
          - 3.10.* *_cpython
        # additional entries to add for zip_keys
        numpy:
          - 1.100
          - 1.200
        python_impl:
          - cpython
          - cpython
        """))

    res = variant_add(base, migration_pypy)
    res2 = variant_add(res, migration_py39)

    assert res2["python"] == migration_py39["__migrator"]["ordering"]["python"]
    # assert that we've ordered the numpy bits properly
    assert res2["numpy"] == [
        "1.16",
        "1.100",
        "1.200",
        "1.16",
        "1.16",
        "1.18",
    ]

    res3 = variant_add(base, migration_py39)
    assert res3["python"] == [
        "3.6.* *_cpython",
        "3.9.* *_cpython",  # newly added
        "3.10.* *_cpython",
        "3.7.* *_cpython",
        "3.8.* *_cpython",
    ]
    # The base doesn't have an entry for numpy
    assert "numpy" not in res3


def test_variant_key_remove():
    base = parse_variant(dedent("""
    python:
      - 3.6.* *_cpython
      - 3.8.* *_cpython
      - 3.6.* *_73_pypy
    numpy:
      - 1.16
      - 1.16
      - 1.18
    python_impl:
      - cpython
      - cpython
      - pypy
    zip_keys:
      -
        - python
        - numpy
        - python_impl
    """))
    removal = parse_variant(dedent("""
            __migrator:
                operation: key_remove
                primary_key: python
                ordering:
                    python:
                        - 3.6.* *_73_pypy
                        - 3.6.* *_cpython
                        - 3.7.* *_cpython
                        - 3.8.* *_cpython
                        - 3.9.* *_cpython
            python:
              - 3.6.* *_cpython
            """))

    res = variant_add(base, removal)

    assert res["python"] == ["3.6.* *_73_pypy", "3.8.* *_cpython"]
    assert res["numpy"] == ["1.18", "1.16"]
    assert res["python_impl"] == ["pypy", "cpython"]


@pytest.mark.parametrize(
    "platform,arch", [["osx", "64"], ["osx", "arm64"], ["linux", "64"]]
)
def test_variant_remove_add(platform, arch):
    from conda_build.config import Config

    config = Config(platform=platform, arch=arch)
    base = parse_variant(
        dedent("""
            python:
              - 3.7.* *_cpython   # [not (osx and arm64)]
              - 3.8.* *_cpython
              - 3.6.* *_73_pypy   # [not (win64 or (osx and arm64))]

            numpy:
              - 1.16       # [not (osx and arm64)]
              - 1.16
              - 1.18       # [not (win64 or (osx and arm64))]

            python_impl:
              - cpython    # [not (osx and arm64)]
              - cpython
              - pypy       # [not (win64 or (osx and arm64))]


            zip_keys:
              -
                - python
                - numpy
                - python_impl
            """),
        config=config,
    )

    remove = parse_variant(
        dedent("""
            __migrator:
                operation: key_remove
                primary_key: python
            python:
              - 3.8.* *_cpython
            """),
        config=config,
    )

    remove2 = parse_variant(
        dedent("""
            __migrator:
                operation: key_remove
                primary_key: python
            python:
              - 3.8.* *_cpython  # [(osx and arm64)]
            """),
        config=config,
    )

    add = parse_variant(
        dedent("""
            __migrator:
                operation: key_add
                primary_key: python
            python:
              - 3.8.* *_cpython  # [not (osx and arm64)]
            numpy:
              - 1.16            # [not (osx and arm64)]
            python_impl:
              - cpython          # [not (osx and arm64)]
            """),
        config=config,
    )

    add_py39 = parse_variant(dedent("""
        __migrator:
            operation: key_add
            primary_key: python
        python:
          - 3.9.* *_cpython
        # additional entries to add for zip_keys
        numpy:
          - 1.100
        python_impl:
          - cpython
        """))

    res = variant_add(base, remove)
    res = variant_add(res, add)
    res = variant_add(res, add_py39)

    # alternatively we could just remove py38_osx-arm64 and then add py39
    res2 = variant_add(base, remove2)
    res2 = variant_add(res2, add_py39)
    assert res2 == res

    if (platform, arch) == ("osx", "arm64"):
        assert res["python"] == ["3.9.* *_cpython"]
    elif (platform, arch) in {("osx", "64"), ("linux", "64")}:
        assert res["python"] == [
            "3.6.* *_73_pypy",
            "3.7.* *_cpython",
            "3.8.* *_cpython",
            "3.9.* *_cpython",
        ]
    else:
        raise RuntimeError("Should have a check")


@pytest.mark.parametrize(
    "value",
    [
        1790912420,
        1790912420.0,
        "1790912420",
        "1790912420.0",
        "2026-10-02T03:40:20Z",
        "2026-10-02T03:40:20+00:00",
        "2026-10-01T23:40:20-04:00",
        "2026-10-02T09:10:20+05:30",
        "2026-10-02 03:40:20Z",
    ],
)
def test_parse_migrator_ts(value):
    assert parse_migrator_ts(value) == 1790912420.0


def test_parse_migrator_ts_fractional_seconds():
    assert parse_migrator_ts("2026-10-02T03:40:20.5Z") == 1790912420.5
    assert parse_migrator_ts("1790912420.5") == 1790912420.5


@pytest.mark.parametrize(
    "value",
    [
        # no UTC offset: which instant this is depends on who reads it
        "2026-10-02T03:40:20",
        "2026-10-02",
        "not a timestamp",
    ],
)
def test_parse_migrator_ts_invalid(value):
    with pytest.raises(ValueError):
        parse_migrator_ts(value)


def test_parse_variant_iso_migrator_ts():
    variant = parse_variant(dedent("""\
    migrator_ts: 2026-10-02T03:40:20Z
    foo:
        - 1.10
    """))
    assert variant["migrator_ts"] == 1790912420.0
    assert variant["foo"] == ["1.10"]


def test_parse_migrator_ts_mixed_formats():
    # migrations are ordered by timestamp, whichever way each one is written
    epoch = parse_migrator_ts("1790912420")
    one_hour_later = parse_migrator_ts("2026-10-02T04:40:20Z")
    half_hour_later = parse_migrator_ts("2026-10-02T00:10:20-04:00")

    assert one_hour_later - epoch == 3600
    assert half_hour_later - epoch == 1800
    assert sorted([one_hour_later, epoch, half_hour_later]) == [
        epoch,
        half_hour_later,
        one_hour_later,
    ]
