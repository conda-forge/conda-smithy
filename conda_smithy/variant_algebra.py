"""Variant algebras

This set of utilities are used to compose conda-build variants in a consistent way in
order to facilitate storing migration state within recipes rather than relying on
global state stored in something like `conda-forge-pinning`

The primary function to run here is ``variant_add`` that will add two variant configs
together and produce a desired outcome.

For full details on how this is supposed to work see CFEP-9

https://github.com/conda-forge/conda-forge-enhancement-proposals/pull/13

"""

from __future__ import annotations

from datetime import datetime
from functools import partial
from typing import Any, Optional, Union

import conda_build.variants as variants
import tlz
import yaml
from conda.exports import VersionOrder
from conda_build.config import Config
from conda_build.utils import ensure_list


def parse_migrator_ts(value: Union[str, int, float]) -> float:
    """Convert a ``migrator_ts`` value to seconds since the Unix epoch.

    Accepts either a number of seconds since the epoch (``1790912420.569922``)
    or an ISO 8601 date and time with an explicit UTC offset
    (``2026-10-02T03:40:20Z``, ``2026-10-01T23:40:20-04:00``).
    """
    try:
        return float(value)
    except ValueError:
        ts = datetime.fromisoformat(value)
    if ts.tzinfo is None:
        # would otherwise be read in the local timezone of whoever rerenders
        raise ValueError(f"migrator_ts {value!r} must include a UTC offset")
    return ts.timestamp()


def parse_variant(variant_file_content: str, config: Optional[Config] = None) -> dict[
    str,
    Union[
        list[str],
        float,
        list[list[str]],
        dict[str, dict[str, str]],
        dict[str, dict[str, list[str]]],
    ],
]:
    """
    Parameters
    ----------
    variant_file_content : str
        The loaded variant contents.  This can include selectors etc.
    """
    if not config:
        from conda_build.config import Config

        config = Config()
    from conda_build.metadata import get_selectors, select_lines

    contents = select_lines(
        variant_file_content, get_selectors(config), variants_in_place=False
    )
    content = yaml.load(contents, Loader=yaml.loader.BaseLoader) or {}
    variants.trim_empty_keys(content)
    # TODO: Base this default on mtime or something
    content["migrator_ts"] = parse_migrator_ts(content.get("migrator_ts", -1.0))
    return content


def _version_order(
    v: Union[str, float], ordering: Optional[list[str]] = None
) -> Union[int, VersionOrder, float]:
    if ordering is not None:
        return ordering.index(v)
    else:
        if isinstance(v, str):
            v = v.replace(" ", ".").replace("*", "1")
        try:
            return VersionOrder(v)
        except Exception:
            return v


def variant_key_add(
    k: str,
    v_left: Union[list[str], list[float]],
    v_right: Union[list[str], list[float]],
    ordering: Optional[list[str]] = None,
) -> Union[list[str], list[float]]:
    """Version summation adder.

    This takes the higher version of the two things.

    If there's a non-None ordering and the lengths of v_left/v_right do not
    match, we need to perform a merge based on the ordered values. For example,
    if ordering=["x", "y", "z"] and v_left=["y", "x"] resp. v_right=["z"], then
    we need to ensure the result is ["y", "z"], and not ["z", "x"]; which would
    happen if we only apply the ordering on the common set of initial entries.
    """
    out_v = []
    if ordering is None:
        common_length = min(len(v_left), len(v_right))
        for i in range(common_length):
            e_l, e_r = v_left[i], v_right[i]
            if _version_order(e_l, ordering) < _version_order(e_r, ordering):
                out_v.append(e_r)
            else:
                out_v.append(e_l)
        # Tail items
        for vs in (v_left, v_right):
            if len(vs) > common_length:
                out_v.extend(vs[common_length:])
        return out_v
    else:
        v_left_ordinal = [_version_order(v, ordering) for v in v_left]
        v_right_ordinal = [_version_order(v, ordering) for v in v_right]
        v_merge_ordinal = sorted(list(set(v_left_ordinal) | set(v_right_ordinal)))
        # take the number of elements corresponding to the longer of v_left/v_right
        longer = max(len(v_left), len(v_right))
        if len(v_merge_ordinal) < longer:
            # this can happen when the are many identical values in v_left/v_right
            if len(v_merge_ordinal) == 1:
                # only one value across v_left/v_right; merge is trivial by definition
                return [v_left[0]] * longer
            raise ValueError(
                "ambiguous merge due to duplicate values and non-None ordering"
            )
        # take the right number of elements from the back of v_merge_ordinal
        v_merge_ordinal = v_merge_ordinal[-longer:]
        out_v = [ordering[i] for i in v_merge_ordinal]

    return out_v


def variant_key_replace(k, v_left, v_right):
    return v_right


def variant_key_set_merge(k, v_left, v_right, ordering=None):
    """Merges two sets in order, preserving common keys"""
    out_v = set(v_left) & set(v_right)
    return sorted(out_v, key=partial(_version_order, ordering=ordering))


def variant_key_set_union(k, v_left, v_right, ordering=None):
    """Merges two sets in order, preserving all keys"""
    out_v = set(v_left) | set(v_right)
    return sorted(out_v, key=partial(_version_order, ordering=ordering))


def op_variant_key_add(v1: dict, v2: dict):
    """Operator for performing a key-add

    key-add is additive so you will end up with more entries in the resulting dictionary
    This will append a the version specied by the primary_key migrator field.

    Additionally all dependencies specified by zip_keys will be updated with additional
    entries from v2.

    If an ordering reorders the primary key all the zip_keys referring to that primary key will also
    be reodered in the same manner.

    additional_zip_keys can be specified to either create a new zip_key or
    add additional keys to the zip_key keyset containing the primary key
    """
    primary_key = v2["__migrator"]["primary_key"]
    additional_zip_keys = v2["__migrator"].get("additional_zip_keys", [])

    ordering = v2["__migrator"].get("ordering", {})
    if primary_key not in v2:
        return v1
    if primary_key not in v1:
        raise RuntimeError("unhandled")

    newly_added_zip_keys = set()

    result = v1.copy()

    # if primary_key is part of a zip_keys, pk_group will be overwritten below;
    # otherwise, the pk_group is trivially only the primary_key itself.
    pk_group = [primary_key]
    for chunk in result.get("zip_keys", []):
        if primary_key in set(chunk):
            pk_group = chunk

    if additional_zip_keys:
        for chunk in result.get("zip_keys", []):
            zip_keyset = set(chunk)
            if primary_key in zip_keyset:
                # The primary is already part of some zip_key, add the additional keys
                for additional_key in additional_zip_keys:
                    if additional_key not in zip_keyset:
                        # this modifies results["zip_keys"] in place!
                        chunk.append(additional_key)
                        newly_added_zip_keys.add(additional_key)
                        pk_group = chunk.copy()
                break
        else:
            # The for loop didn't break thus the primary is not part of any zip_key,
            # create a new one including the primary key
            pk_group = [primary_key] + additional_zip_keys
            result.setdefault("zip_keys", []).append(pk_group)
            newly_added_zip_keys.update(additional_zip_keys)

    for pkey_ind, pkey_val in enumerate(v2[primary_key]):
        # For newly added keys, we have to broadcast them correctly to the expected length.
        left = result.copy()
        num_existing = len(left[primary_key])
        for key in newly_added_zip_keys:
            if len(left[key]) != 1:
                raise ValueError(
                    f"Cannot broadcast non-unit-length {key} to length {num_existing}; "
                    f"received {left[key]}"
                )
            # broadcast to correct length
            left[key] = [left[key][0]] * num_existing

        for key in pk_group:
            if key not in v2:
                raise ValueError(f"Required zip_key {key} not specified in v2!")

        # form tuples from groups of values
        existing_tuples = list(zip(*(left[k] for k in pk_group)))
        new_tuple = tuple(v2[k][pkey_ind] for k in pk_group)

        # to determine whether the key (or more likely: the combination of keys) being added
        # is already present, we need to compare against all existing combinations.
        if new_tuple in existing_tuples:
            # exact combination already exists in result, ignore
            continue

        all_tuples_unsorted = variant_key_set_union(
            None,
            existing_tuples,
            [new_tuple],
        )
        pk_idx_in_group = pk_group.index(primary_key)
        sorter = lambda x: _version_order(
            x[pk_idx_in_group], ordering=ordering.get(primary_key, None)
        )
        all_tuples = sorted(all_tuples_unsorted, key=sorter)

        # turn tuples of values (across keys) back into groups of values per key
        values = list(zip(*all_tuples))
        # fill in values of tuples into corresponding keys of result
        for i, key in enumerate(pk_group):
            # convert tuples back to lists
            result[key] = list(values[i])

    # case where there's a non-primary, non-zipped key with an ordering
    extra_ordering = set(ordering.keys()).difference(
        set(newly_added_zip_keys) | {primary_key}
    )
    for key in extra_ordering:
        result[key] = variant_key_add(key, v1[key], v2[key], ordering[key])

    return result


def op_variant_key_remove(v1: dict, v2: dict):
    """Inverse of op_variant_key_add

    Will remove a given value from the field identified by primary_key and associated
    zip_keys
    """
    primary_key = v2["__migrator"]["primary_key"]
    ordering = v2["__migrator"].get("ordering", {})
    if primary_key not in v2:
        return v1
    assert len(v2[primary_key]) == 1
    result = v1.copy()
    if primary_key not in v1:
        return v1
    if v2[primary_key][0] not in v1[primary_key]:
        return v1
    new_keys = variant_key_set_union(
        None, v1[primary_key], [], ordering=ordering.get(primary_key)
    )
    new_keys.remove(v2[primary_key][0])
    position_map = {i: v1[primary_key].index(v) for i, v in enumerate(new_keys)}
    result[primary_key] = new_keys

    # handle zip_keys
    for chunk in v1.get("zip_keys", []):
        zip_keyset = frozenset(chunk)
        if primary_key in zip_keyset:
            for key in zip_keyset:
                if key == primary_key:
                    continue
                # Create a new version of the key from, using the order from the primary key
                new_value = [None] * len(new_keys)
                for i, j in position_map.items():
                    new_value[i] = v1[key][j]
                result[key] = new_value

    return result


VARIANT_OP = {
    "key_add": op_variant_key_add,
    "key_remove": op_variant_key_remove,
}


def variant_add(v1: dict, v2: dict) -> dict[str, Any]:
    """Adds the two variants together.

    Present this assumes mostly flat dictionaries.

    TODO:
        - Add support for special sums like replace
    """
    left = set(v1.keys()).difference(v2.keys())
    right = set(v2.keys()).difference(v1.keys())
    joint = set(v1.keys()) & set(v2.keys())

    # deal with __migrator: ordering etc.
    ordering = {}
    primary_key = []
    if "__migrator" in v2:
        ordering = v2["__migrator"].get("ordering", {})
        primary_key = v2["__migrator"].get("primary_key", [])
        operation = v2["__migrator"].get("operation")
        # handle special operations
        if operation:
            return VARIANT_OP[operation](v1, v2)

    # special keys
    if "__migrator" in right:
        right.remove("__migrator")

    # special keys in joint
    special_variants = {}
    if "pin_run_as_build" in joint:
        # For run_as_build we enforce the migrator's pin
        # TODO: should this just be a normal ordering merge, favoring more exact pins?
        joint.remove("pin_run_as_build")
        special_variants["pin_run_as_build"] = {
            **v1["pin_run_as_build"],
            **v2["pin_run_as_build"],
        }

    if "zip_keys" in joint:
        # zip_keys is a bit weird to join on as we don't have a particularly good way of identifying
        # a block.  Longer term having these be named blocks would make life WAY simpler
        # That does require changes to conda-build itself though
        #
        # A zip_keys block is deemed mergeable if zkₛ,ᵢ ⊂ zkₘ,ᵢ
        zk_out = []
        zk_l = {frozenset(e) for e in v1["zip_keys"]}
        zk_r = {frozenset(e) for e in v2["zip_keys"]}

        for zk_r_i in sorted(zk_r, key=lambda x: -len(x)):
            for zk_l_i in sorted(zk_l, key=lambda x: -len(x)):
                # Merge the longest common zk first
                if zk_l_i.issubset(zk_r_i):
                    zk_l.remove(zk_l_i)
                    zk_r.remove(zk_r_i)
                    zk_out.append(zk_r_i)
                    break
            else:
                # Nothing to do
                pass

        zk_out.extend(zk_l)
        zk_out.extend(zk_r)
        zk_out = sorted([sorted(zk) for zk in zk_out], key=lambda x: (len(x), str(x)))

        joint.remove("zip_keys")
        special_variants["zip_keys"] = zk_out

    joint_variant = {}
    # determine set of keys attached to primary_key, if any
    pk_group = set()
    already_handled = set()
    # it's possible that primary key is defined in v2, while corresponding
    # zip group is defined in v1; joint zip_keys handled above already
    zip_key_groups = v1.get("zip_keys", []) + v2.get("zip_keys", [])
    for pk in ensure_list(primary_key):
        if pk not in v2:
            continue
        pk_left, pk_right = ensure_list(v1[pk]), ensure_list(v2[pk])
        pk_merge = variant_key_add(
            pk, pk_left, pk_right, ordering=ordering.get(pk, None)
        )
        joint_variant[pk] = pk_merge

        # keys in same zip_keys-group with primary key
        pk_group = [g for g in zip_key_groups if pk in g]
        # even if primary key exists, we don't enforce anywhere that it belongs to
        # a group in zip_keys, so we might not find a match; if we do find a match,
        # it's unique though, so extract it from the comprehenshion result.
        pk_group = set(pk_group[0] if pk_group else [])
        if not pk_group:
            continue
        # determine which values of primary_key were chosen upon merging,
        # relative to concatenation of left/right values
        chosen_ordinals = []
        for i, v in enumerate(pk_left + pk_right):
            if v in pk_merge:
                chosen_ordinals.append(i)

        # for non-primary keys of the zip_keys group, choose the values from the
        # same positions as those that were chosen for the primary key
        for k in pk_group - {pk}:
            v_left, v_right = ensure_list(v1[k]), ensure_list(v2[k])
            res = []
            for i, v in enumerate(v_left + v_right):
                if i in chosen_ordinals:
                    res.append(v)
            joint_variant[k] = res

        already_handled |= pk_group

    # all other keys
    zipped_keys = {k for g in zip_key_groups for k in g}
    for key in joint - already_handled:
        v_left, v_right = ensure_list(v1[key]), ensure_list(v2[key])
        key_ordering = ordering.get(key, None)
        if (
            # With an ordering, variant_key_add merges by value rather than by
            # position, so values that are already present are kept anyway.
            key_ordering is None
            # Values of zipped keys are paired by position with the values of
            # the other keys in their group. Keeping the existing values for one
            # key while another key of the group is merged positionally would
            # misalign the pairs.
            and key not in zipped_keys
            and len(v_right) <= len(v_left)
            and set(v_right) <= set(v_left)
        ):
            # Every value of the migration is already present, e.g. because the
            # recipe lists it explicitly next to older values. The positional
            # merge in variant_key_add would overwrite the first entry with the
            # migrated value and silently drop it, so keep the values as they are.
            joint_variant[key] = v_left
            continue
        joint_variant[key] = variant_key_add(
            key, v_left, v_right, ordering=key_ordering
        )

    out = {
        **tlz.keyfilter(lambda k: k in left, v1),
        **tlz.keyfilter(lambda k: k in right, v2),
        **joint_variant,
        **special_variants,
    }

    return out
