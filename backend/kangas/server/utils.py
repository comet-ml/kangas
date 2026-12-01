# -*- coding: utf-8 -*-
######################################################
#     _____                  _____      _     _      #
#    (____ \       _        |  ___)    (_)   | |     #
#     _   \ \ ____| |_  ____| | ___ ___ _  _ | |     #
#    | |  | )/ _  |  _)/ _  | |(_  / __) |/ || |     #
#    | |__/ ( ( | | | ( ( | | |__| | | | ( (_| |     #
#    |_____/ \_||_|___)\_||_|_____/|_| |_|\____|     #
#                                                    #
#    Copyright (c) 2023-2024 Kangas Development Team #
#    All rights reserved                             #
######################################################

import ast
import base64
import inspect
import io
import pickle
import re
import subprocess
import sys
import urllib

try:
    import marko
except Exception:
    marko = None


def safe_builtin_funcs():
    return {
        "abs": abs,
        "all": all,
        "any": any,
        "ascii": ascii,
        "bin": bin,
        "bool": bool,
        "bytes": bytes,
        "callable": callable,
        "chr": chr,
        "complex": complex,
        "dict": dict,
        "dir": dir,
        "divmod": divmod,
        "enumerate": enumerate,
        "filter": filter,
        "float": float,
        "format": format,
        "hasattr": hasattr,
        "hash": hash,
        "hex": hex,
        "id": id,
        "int": int,
        "isinstance": isinstance,
        "issubclass": issubclass,
        "iter": iter,
        "len": len,
        "list": list,
        "map": map,
        "max": max,
        "min": min,
        "oct": oct,
        "ord": ord,
        "pow": pow,
        "range": range,
        "repr": repr,
        "reversed": reversed,
        "round": round,
        "set": set,
        "slice": slice,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "tuple": tuple,
        "type": type,
        "zip": zip,
    }


# Attribute names that allow walking from an ordinary object to
# frames, code objects, or module globals without using a
# "_"-prefixed name. str.format/format_map can also traverse
# attributes (and dunders) from inside a format string.
_UNSAFE_ATTRIBUTES = {
    "ag_code",
    "ag_frame",
    "co_code",
    "cr_code",
    "cr_frame",
    "f_back",
    "f_builtins",
    "f_code",
    "f_globals",
    "f_locals",
    "format",
    "format_map",
    "func_globals",
    "gi_code",
    "gi_frame",
    "gi_yieldfrom",
    "mro",
    "tb_frame",
    "tb_next",
}


def validate_expression(tree):
    """
    Reject expressions that could escape the restricted
    environment. Replacing __builtins__ alone is not a sandbox:
    `().__class__.__base__.__subclasses__()` reaches the real
    builtins through attribute access, without any name lookup.
    So we forbid any "_"-prefixed attribute or name, and known
    frame/globals attributes.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr in _UNSAFE_ATTRIBUTES:
                raise ValueError("access to attribute %r is not allowed" % node.attr)
        elif isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError("access to name %r is not allowed" % node.id)
    return tree


try:
    import RestrictedPython
    import RestrictedPython.Eval
    import RestrictedPython.Guards

    HAS_RESTRICTED_PYTHON = True
except Exception:
    HAS_RESTRICTED_PYTHON = False


def safe_compile(source):
    """
    Compile an expression for eval() in safe_env(). The AST
    validation always runs; RestrictedPython, if installed, adds
    its own guards on top.
    """
    tree = validate_expression(ast.parse(source, mode="eval"))
    if HAS_RESTRICTED_PYTHON:
        result = RestrictedPython.compile_restricted_eval(source)
        if result.errors:
            raise ValueError("; ".join(result.errors))
        return result.code
    return compile(tree, "<string>", "eval")


def safe_builtins():
    if HAS_RESTRICTED_PYTHON:
        env = RestrictedPython.Guards.safe_builtins.copy()
    else:
        env = {}
    env.update(safe_builtin_funcs())
    return env


def safe_env(**kwargs):
    env = {"__builtins__": safe_builtins()}
    if HAS_RESTRICTED_PYTHON:
        env.update(
            {
                "_getattr_": RestrictedPython.Guards.safer_getattr,
                "_getitem_": RestrictedPython.Eval.default_guarded_getitem,
                "_getiter_": RestrictedPython.Eval.default_guarded_getiter,
                "_iter_unpack_sequence_": RestrictedPython.Guards.guarded_iter_unpack_sequence,
                "__name__": "restricted namespace",
            }
        )
    env.update(kwargs)
    return env


def get_argument_bindings(function, args, kwargs):
    signature = inspect.signature(function)
    try:
        binding = signature.bind(*args, **kwargs)
    except TypeError:
        return None
    # Set default values for missing values:
    binding.apply_defaults()
    ignore_param_list = ["self"]
    # Side-effect, remove ignored items:
    [
        binding.arguments.pop(item)
        for item in ignore_param_list
        if item in binding.arguments
    ]
    # Returns OrderedDict:
    return binding.arguments


def parse_args_kwargs(params):
    """
    Parse the text of a call's argument list (from an About page
    `.show(...)` example) into (args, kwargs). Only literal values
    are accepted; nothing is evaluated.
    """
    tree = ast.parse("f(%s)" % params, mode="eval")
    call = tree.body
    if not isinstance(call, ast.Call):
        raise ValueError("not a call")
    args = []
    for node in call.args:
        if isinstance(node, ast.Starred):
            raise ValueError("*args is not allowed")
        args.append(ast.literal_eval(node))
    kwargs = {}
    for keyword in call.keywords:
        if keyword.arg is None:
            raise ValueError("**kwargs is not allowed")
        kwargs[keyword.arg] = ast.literal_eval(keyword.value)
    return tuple(args), kwargs


def create_markdown_button(url, dgid, params):
    import kangas

    try:
        args, kwargs = parse_args_kwargs(params)
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        # Not a literal-only argument list; show no button
        return ""

    if (
        len(args) > 0
        and isinstance(args[0], str)
        and args[0].endswith(".datagrid")
        or "datagrid" in kwargs
    ):
        params = get_argument_bindings(kangas.show, list(args), kwargs)
    else:
        # Add an arg for self:
        params = get_argument_bindings(
            kangas.DataGrid.show, [None] + list(args), kwargs
        )

    if params is None:
        return ""

    # Copy kwargs to params:
    if "kwargs" in params:
        params.update(params["kwargs"])

    if params:
        query_args = {
            key: value
            for key, value in params.items()
            if key
            in ["filter", "sort", "group", "page", "rows", "select", "descending"]
            and value is not None
        }
        query_args["datagrid"] = dgid
    else:
        query_args = {"datagrid": dgid}

    qargs = urllib.parse.urlencode(query_args)
    return f"""<a href="{url}?{qargs}"><button>Show DataGrid</button></a>"""


def process_about(url, dgid, text):
    if marko is not None:
        regex = r"```python.*?\.show\((.*?)\)[^`]*```"
        retval = ""
        start = 0
        matches = re.finditer(regex, text, re.MULTILINE | re.DOTALL)
        found = False
        for match in matches:
            found = True
            end, newstart = match.span()
            previous = text[start:end]
            retval += previous
            code = match.group(0)
            retval += code + "\n\n"
            retval += create_markdown_button(url, dgid, match.groups(0)[0])
            start = newstart
        if not found:
            retval = text
            retval = re.sub(r"(\s)(http\S+)(\s)", r"\1[\2](\2)\3", retval, re.MULTILINE)
        return marko.Markdown().convert(retval)
    else:
        return ""


def get_node_version():
    try:
        import nodejs
    except Exception:
        nodejs = None

    if nodejs is not None:
        return nodejs.__version__

    output = subprocess.check_output(["node", "--version"])
    if output:
        return output.decode("utf-8").strip()

    return "unknown"


class RestrictedUnpickler(pickle.Unpickler):
    def __init__(self, safe, *args, **kwargs):
        self.safe = safe
        super().__init__(*args, **kwargs)

    def find_class(self, module, name):
        if (module, name) in self.safe:
            if module != "builtins":
                return getattr(sys.modules[module], name)

        raise pickle.UnpicklingError(
            "global module '%s', name '%s' is forbidden" % (module, name)
        )


def pickle_dumps(obj):
    """
    Helper function analogous to pickle.dumps().
    """
    return base64.b64encode(pickle.dumps(obj)).decode("ascii")


def pickle_loads(safe, ascii_string):
    """
    Helper function analogous to pickle.loads().
    """
    return RestrictedUnpickler(
        safe,
        io.BytesIO(base64.b64decode(ascii_string)),
    ).load()


def pickle_loads_embedding_unsafe(ascii_string):
    return pickle.Unpickler(
        io.BytesIO(base64.b64decode(ascii_string)),
    ).load()


def pickle_loads_embedding(ascii_string):
    safe = {
        ("numpy", "dtype"),
        ("numpy", "ndarray"),
        ("numpy.core.multiarray", "_reconstruct"),
        ("numpy.core.multiarray", "scalar"),
        ("openTSNE.affinity", "MultiscaleMixture"),
        ("openTSNE.nearest_neighbors", "Sklearn"),
        ("openTSNE.tsne", "TSNEEmbedding"),
        ("openTSNE.tsne", "gradient_descent"),
        ("scipy.sparse._csr", "csr_matrix"),
        ("sklearn.base", "clone"),
        ("sklearn.metrics._dist_metrics", "EuclideanDistance"),
        ("sklearn.metrics._dist_metrics", "newObj"),
        ("sklearn.neighbors._kd_tree", "KDTree"),
        ("sklearn.neighbors._kd_tree", "newObj"),
        ("sklearn.neighbors._unsupervised", "NearestNeighbors"),
        ("openTSNE.nearest_neighbors", "Annoy"),
    }
    import numpy  # noqa
    import openTSNE.tsne  # noqa
    import scipy.sparse.csr  # noqa
    import sklearn  # noqa
    import sklearn.decomposition  # noqa

    return pickle_loads(safe, ascii_string)


class Cache:
    """
    LRU Cache.

    Note: Make sure you copy retrieved items to avoid
    changing it in cache.
    """

    def __init__(self, size):
        self.cache = {}
        self.max_size = 100

    def contains(self, key):
        return key in self.cache

    def put(self, key, value):
        # Check size:
        if len(self.cache) >= self.max_size:
            # too many
            first_in_key = list(self.cache.keys())[0]
            # del the first-in
            del self.cache[first_in_key]
        self.cache[key] = value

    def get(self, key):
        return self.cache[key]

    def clear(self):
        self.cache.clear()
