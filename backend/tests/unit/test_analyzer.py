"""Unit tests for the static AST analyzer."""

from __future__ import annotations

from app.analyzer.ast_analyzer import analyze_code


def _paths(code: str, *, confidence: str | None = None) -> list[str]:
    result = analyze_code(code)
    assert result.ok, result.error
    return [
        s.symbol_path for s in result.symbols if confidence is None or s.confidence == confidence
    ]


def test_import_aliases_and_from_imports() -> None:
    code = """
import pandas as pd
from pydantic import validator as v

@v("name")
def check(cls, value):
    return value
"""
    result = analyze_code(code)
    assert result.ok
    assert any(s.symbol_path == "pydantic.validator" and s.kind == "import" for s in result.symbols)
    assert any(
        s.symbol_path == "pydantic.validator" and s.kind == "decorator" for s in result.symbols
    )
    assert any(s.symbol_path == "pandas" and s.kind == "import" for s in result.symbols)


def test_attribute_chain_resolution() -> None:
    code = """
import pandas as pd
x = pd.np.nan
"""
    assert "pandas.np.nan" in _paths(code)


def test_factory_return_type_inference() -> None:
    code = """
import pandas as pd
df = pd.read_csv("data.csv")
df.append({"a": 1})
"""
    result = analyze_code(code)
    assert result.ok
    assert any(
        s.symbol_path == "pandas.DataFrame.append" and s.confidence == "confirmed"
        for s in result.symbols
    )


def test_pydantic_subclass_method_and_nested_config() -> None:
    code = """
from pydantic import BaseModel

class User(BaseModel):
    name: str
    class Config:
        orm_mode = True

class Admin(User):
    role: str

u = User(name="a")
u.dict()
Admin.parse_obj({"name": "b", "role": "admin"})
"""
    result = analyze_code(code)
    assert result.ok
    paths = {(s.symbol_path, s.kind, s.confidence) for s in result.symbols}
    assert ("pydantic.BaseModel.Config", "nested_class", "confirmed") in paths
    assert ("pydantic.BaseModel.Config.orm_mode", "config_attr", "confirmed") in paths
    assert ("pydantic.BaseModel.dict", "method_call", "confirmed") in paths
    assert ("pydantic.BaseModel.parse_obj", "method_call", "confirmed") in paths


def test_type_annotation_and_self_resolution() -> None:
    code = """
from pydantic import BaseModel

class Item(BaseModel):
    x: int
    def dump(self):
        return self.dict()

def f(item: Item):
    return item.json()
"""
    paths = _paths(code, confidence="confirmed")
    assert "pydantic.BaseModel.dict" in paths
    assert "pydantic.BaseModel.json" in paths


def test_kwargs_detection() -> None:
    code = """
from pydantic import BaseModel, Field

class User(BaseModel):
    name: str = Field(..., regex="^[a-z]+$")
"""
    result = analyze_code(code)
    assert result.ok
    assert any(
        s.symbol_path == "pydantic.Field.regex" and s.kind == "kwarg" for s in result.symbols
    )


def test_list_append_not_flagged_as_dataframe_append() -> None:
    code = """
import pandas as pd
items = []
items.append(1)
other = list()
other.append(2)
"""
    result = analyze_code(code)
    assert result.ok
    assert not any("append" in s.symbol_path for s in result.symbols)


def test_user_class_method_not_flagged_as_possible() -> None:
    code = """
class Bag:
    def append(self, x):
        return x

b = Bag()
b.append(1)
"""
    result = analyze_code(code)
    assert result.ok
    assert not any("append" in s.symbol_path for s in result.symbols)


def test_unknown_receiver_marked_possible_only() -> None:
    code = """
def process(df):
    return df.append({"a": 1})
"""
    result = analyze_code(code)
    assert result.ok
    matches = [s for s in result.symbols if s.symbol_path == "append"]
    assert len(matches) == 1
    assert matches[0].confidence == "possible"


def test_shadowed_name_not_resolved_as_import() -> None:
    code = """
from pydantic import validator

def helper(validator):
    return validator("x")
"""
    result = analyze_code(code)
    assert result.ok
    # Line 2 import IS recorded; line 5 call must NOT be resolved as pydantic.validator.
    assert not any(s.line == 5 and s.symbol_path == "pydantic.validator" for s in result.symbols)


def test_sqlalchemy_engine_and_session_chain() -> None:
    code = """
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

engine = create_engine("sqlite:///:memory:")
engine.execute("select 1")
with engine.connect() as conn:
    conn.execute("select 1")
session = Session(engine)
session.query(object).get(1)
"""
    paths = _paths(code, confidence="confirmed")
    assert "sqlalchemy.Engine.execute" in paths
    assert "sqlalchemy.Connection.execute" in paths
    assert "sqlalchemy.orm.Query.get" in paths


def test_syntax_error_returns_line_and_message() -> None:
    result = analyze_code("def broken(\n")
    assert not result.ok
    assert result.error is not None
    assert result.error.code == "syntax_error"
    assert result.error.line == 1


def test_null_byte_and_deep_nesting_rejected() -> None:
    null_res = analyze_code("x = 1\x00")
    assert not null_res.ok
    assert null_res.error is not None
    assert null_res.error.code == "invalid_input"

    nested_lists = "[" * 120 + "1" + "]" * 120
    nest_res = analyze_code(nested_lists)
    assert not nest_res.ok
    assert nest_res.error is not None
    assert nest_res.error.code == "input_too_complex"

    too_many_nodes = "a=1\n" * 2600
    many_res = analyze_code(too_many_nodes)
    assert not many_res.ok
    assert many_res.error is not None
    assert many_res.error.code == "input_too_complex"


def test_control_flow_and_annotation_coverage() -> None:
    code = """
import numpy as np
from typing import Optional
from . import local_mod
from pydantic import *
from pydantic import BaseModel, Field

class ConfigModel(BaseModel):
    label: str = Field(..., min_length=1)
    class Config:
        allow_mutation: bool = False

async def handler(
    flag: bool,
    items: list[int],
    mapping: dict[str, int],
    maybe_model: Optional[ConfigModel],
    union_model: ConfigModel | None,
    fwd: "ConfigModel",
) -> None:
    arr = np.zeros((2, 2))
    _ = arr.dtype
    data = {"a": 1}
    vals = {1, 2}
    tup = (1, 2)
    b = b"bytes"
    s = "str"
    n = 1
    f = 1.5
    ok = True
    none_val = None
    _ = (data, vals, tup, b, s, n, f, ok, none_val)
    if flag:
        for i in items:
            maybe_model.dict()
            _ = i
    else:
        while flag:
            union_model.json()
            break
    try:
        async with maybe_model as ctx:
            _ = ctx
    except ValueError as err:
        raise RuntimeError("boom") from err
    finally:
        n += 1
        assert n > 0
        del n
    a, b_var = 1, 2
    _ = (a, b_var)
    annotated: ConfigModel = ConfigModel(label="x")
    annotated.dict()
    unknown_ann: "DoesNotExist" = object()
    _ = unknown_ann
    res = maybe_model.dict()
    _ = res
    fn_val = (lambda x: x)(1)
    _ = fn_val
    return None
"""
    result = analyze_code(code)
    assert result.ok
    paths = {s.symbol_path for s in result.symbols}
    assert "pydantic.BaseModel.Config.allow_mutation" in paths
    assert "pydantic.BaseModel.dict" in paths
    assert "pydantic.BaseModel.json" in paths
    assert "numpy.ndarray.dtype" in paths


def test_attribute_on_call_and_shadowing_and_decorators() -> None:
    code = """
import pandas as pd
import numpy as np

@pd.read_csv
def f(x=np.nan):
    def inner():
        return x
    return inner

def g():
    df = pd.read_csv("a.csv").copy()
    _ = df.dtypes
    [1, 2].append(3)
    obj = object()
    _ = obj.attr
    return pd.read_csv("b.csv").dtypes
"""
    result = analyze_code(code)
    assert result.ok
    paths = {s.symbol_path for s in result.symbols}
    assert "pandas.read_csv" in paths
    assert "numpy.nan" in paths
    assert "pandas.DataFrame.dtypes" in paths
    assert not any("append" in p for p in paths)


def test_self_and_sessionmaker_factory() -> None:
    code = """
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine("sqlite:///:memory:")
SessionLocal = sessionmaker(bind=engine)
sess = SessionLocal()
sess.query(object).get(1)
"""
    result = analyze_code(code)
    assert result.ok
    assert any(
        s.symbol_path == "sqlalchemy.orm.Query.get" and s.confidence == "confirmed"
        for s in result.symbols
    )


def test_oversized_snippet_rejected() -> None:
    huge = "x = 1\n" * 4000
    res = analyze_code(huge)
    assert not res.ok
    assert res.error is not None
    assert res.error.code == "input_too_complex"
