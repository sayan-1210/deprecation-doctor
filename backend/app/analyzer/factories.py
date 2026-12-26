"""Static tables for known factory return types, base classes, and builtins."""

from __future__ import annotations

BUILTIN_TYPES: frozenset[str] = frozenset(
    {
        "bool",
        "bytearray",
        "bytes",
        "complex",
        "dict",
        "float",
        "frozenset",
        "int",
        "list",
        "memoryview",
        "object",
        "range",
        "set",
        "str",
        "tuple",
    }
)

# Maps fully qualified factory call paths to the canonical type they return.
KNOWN_FACTORY_RETURNS: dict[str, str] = {
    # pandas
    "pandas.read_csv": "pandas.DataFrame",
    "pandas.read_table": "pandas.DataFrame",
    "pandas.read_excel": "pandas.DataFrame",
    "pandas.read_json": "pandas.DataFrame",
    "pandas.read_parquet": "pandas.DataFrame",
    "pandas.read_sql": "pandas.DataFrame",
    "pandas.read_sql_query": "pandas.DataFrame",
    "pandas.read_sql_table": "pandas.DataFrame",
    "pandas.read_feather": "pandas.DataFrame",
    "pandas.read_pickle": "pandas.DataFrame",
    "pandas.read_html": "builtins.list",
    "pandas.json_normalize": "pandas.DataFrame",
    "pandas.merge": "pandas.DataFrame",
    "pandas.DataFrame": "pandas.DataFrame",
    "pandas.DataFrame.from_dict": "pandas.DataFrame",
    "pandas.DataFrame.from_records": "pandas.DataFrame",
    "pandas.Series": "pandas.Series",
    "pandas.date_range": "pandas.DatetimeIndex",
    "pandas.Index": "pandas.Index",
    # numpy
    "numpy.array": "numpy.ndarray",
    "numpy.asarray": "numpy.ndarray",
    "numpy.zeros": "numpy.ndarray",
    "numpy.ones": "numpy.ndarray",
    "numpy.empty": "numpy.ndarray",
    "numpy.arange": "numpy.ndarray",
    "numpy.linspace": "numpy.ndarray",
    "numpy.full": "numpy.ndarray",
    "numpy.ndarray": "numpy.ndarray",
    # sqlalchemy
    "sqlalchemy.create_engine": "sqlalchemy.Engine",
    "sqlalchemy.engine.create_engine": "sqlalchemy.Engine",
    "sqlalchemy.ext.asyncio.create_async_engine": "sqlalchemy.ext.asyncio.AsyncEngine",
    "sqlalchemy.orm.Session": "sqlalchemy.orm.Session",
    "sqlalchemy.Session": "sqlalchemy.orm.Session",
    "sqlalchemy.orm.sessionmaker": "sqlalchemy.orm.sessionmaker",
    "sqlalchemy.orm.scoped_session": "sqlalchemy.orm.Session",
    "sqlalchemy.MetaData": "sqlalchemy.MetaData",
    "sqlalchemy.Table": "sqlalchemy.Table",
    "sqlalchemy.Column": "sqlalchemy.Column",
    "sqlalchemy.select": "sqlalchemy.Select",
    "sqlalchemy.text": "sqlalchemy.TextClause",
    "sqlalchemy.Engine.connect": "sqlalchemy.Connection",
    "sqlalchemy.Engine.begin": "sqlalchemy.Connection",
    "sqlalchemy.orm.Session.query": "sqlalchemy.orm.Query",
    "sqlalchemy.orm.sessionmaker.__call__": "sqlalchemy.orm.Session",
}

# Maps known instance method calls on a canonical receiver type to the return type.
KNOWN_METHOD_RETURNS: dict[tuple[str, str], str] = {
    ("sqlalchemy.Engine", "connect"): "sqlalchemy.Connection",
    ("sqlalchemy.Engine", "begin"): "sqlalchemy.Connection",
    ("sqlalchemy.orm.Session", "query"): "sqlalchemy.orm.Query",
    ("sqlalchemy.orm.Session", "execute"): "sqlalchemy.Result",
    ("sqlalchemy.Connection", "execute"): "sqlalchemy.CursorResult",
    ("sqlalchemy.orm.sessionmaker", "__call__"): "sqlalchemy.orm.Session",
    ("pandas.DataFrame", "copy"): "pandas.DataFrame",
    ("pandas.DataFrame", "dropna"): "pandas.DataFrame",
    ("pandas.DataFrame", "fillna"): "pandas.DataFrame",
    ("pandas.DataFrame", "reset_index"): "pandas.DataFrame",
    ("pandas.DataFrame", "sort_values"): "pandas.DataFrame",
    ("pandas.DataFrame", "groupby"): "pandas.DataFrameGroupBy",
    ("pandas.Series", "copy"): "pandas.Series",
    ("pandas.Series", "dropna"): "pandas.Series",
    ("pandas.Series", "fillna"): "pandas.Series",
    ("pandas.Series", "reset_index"): "pandas.DataFrame",
}

# Known library class prefixes that carry instance methods we care about.
TRACKED_LIBRARY_PREFIXES: tuple[str, ...] = (
    "pydantic.",
    "pandas.",
    "numpy.",
    "sqlalchemy.",
)

# Canonical base classes whose subclasses inherit tracked methods/nested classes.
PYDANTIC_BASE_MODELS: frozenset[str] = frozenset(
    {
        "pydantic.BaseModel",
        "pydantic.main.BaseModel",
        "pydantic.v1.BaseModel",
        "pydantic.generics.GenericModel",
    }
)

KNOWN_CONSTRUCTORS: dict[str, str] = {
    "BaseModel": "pydantic.BaseModel",
    "DataFrame": "pandas.DataFrame",
    "Series": "pandas.Series",
    "Session": "sqlalchemy.orm.Session",
    "Engine": "sqlalchemy.Engine",
}
