"""Official library configuration and allowlisted documentation URLs for ingestion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocSourceSpec:
    version: str
    url: str
    title: str


@dataclass(frozen=True)
class LibrarySpec:
    name: str
    min_version: str
    max_minors: int
    docs: tuple[DocSourceSpec, ...]


LIBRARY_SPECS: dict[str, LibrarySpec] = {
    "pydantic": LibrarySpec(
        name="pydantic",
        min_version="1.10.0",
        max_minors=10,
        docs=(
            DocSourceSpec(
                version="2.0",
                url="https://pydantic.dev/docs/validation/latest/get-started/migration/",
                title="Pydantic V2 Migration Guide",
            ),
        ),
    ),
    "pandas": LibrarySpec(
        name="pandas",
        min_version="1.4.0",
        max_minors=9,
        docs=(
            DocSourceSpec(
                version="2.0",
                url="https://pandas.pydata.org/docs/whatsnew/v2.0.0.html",
                title="Pandas 2.0.0 What's New",
            ),
            DocSourceSpec(
                version="2.1",
                url="https://pandas.pydata.org/docs/whatsnew/v2.1.0.html",
                title="Pandas 2.1.0 What's New",
            ),
            DocSourceSpec(
                version="2.2",
                url="https://pandas.pydata.org/docs/whatsnew/v2.2.0.html",
                title="Pandas 2.2.0 What's New",
            ),
        ),
    ),
    "numpy": LibrarySpec(
        name="numpy",
        min_version="1.23.0",
        max_minors=9,
        docs=(
            DocSourceSpec(
                version="2.0",
                url="https://numpy.org/doc/stable/numpy_2_0_migration_guide.html",
                title="NumPy 2.0 Migration Guide",
            ),
            DocSourceSpec(
                version="1.24",
                url="https://numpy.org/doc/stable/release/1.24.0-notes.html",
                title="NumPy 1.24.0 Release Notes",
            ),
        ),
    ),
    "sqlalchemy": LibrarySpec(
        name="sqlalchemy",
        min_version="1.4.0",
        max_minors=4,
        docs=(
            DocSourceSpec(
                version="2.0",
                url="https://docs.sqlalchemy.org/en/20/changelog/migration_20.html",
                title="SQLAlchemy 2.0 Migration Guide",
            ),
        ),
    ),
}

# Canonical public re-exports mapped to the canonical graph symbol path.
KNOWN_ALIASES: list[tuple[str, str, str]] = [
    ("pydantic", "pydantic.main.BaseModel.dict", "pydantic.BaseModel.dict"),
    ("pydantic", "pydantic.main.BaseModel.json", "pydantic.BaseModel.json"),
    ("pydantic", "pydantic.main.BaseModel.parse_obj", "pydantic.BaseModel.parse_obj"),
    ("pydantic", "pydantic.main.BaseModel.parse_raw", "pydantic.BaseModel.parse_raw"),
    ("pydantic", "pydantic.main.BaseModel.parse_file", "pydantic.BaseModel.parse_file"),
    ("pydantic", "pydantic.main.BaseModel.from_orm", "pydantic.BaseModel.from_orm"),
    ("pydantic", "pydantic.main.BaseModel.schema", "pydantic.BaseModel.schema"),
    ("pydantic", "pydantic.main.BaseModel.schema_json", "pydantic.BaseModel.schema_json"),
    ("pydantic", "pydantic.main.BaseModel.construct", "pydantic.BaseModel.construct"),
    ("pydantic", "pydantic.main.BaseModel.copy", "pydantic.BaseModel.copy"),
    ("pydantic", "pydantic.main.BaseModel.validate", "pydantic.BaseModel.validate"),
    (
        "pydantic",
        "pydantic.main.BaseModel.update_forward_refs",
        "pydantic.BaseModel.update_forward_refs",
    ),
    ("pydantic", "pydantic.class_validators.validator", "pydantic.validator"),
    ("pydantic", "pydantic.class_validators.root_validator", "pydantic.root_validator"),
    ("pydantic", "pydantic.deprecated.class_validators.validator", "pydantic.validator"),
    ("pydantic", "pydantic.deprecated.class_validators.root_validator", "pydantic.root_validator"),
    ("pydantic", "pydantic.fields.Field.regex", "pydantic.Field.regex"),
    ("pydantic", "pydantic.BaseConfig.orm_mode", "pydantic.BaseModel.Config.orm_mode"),
    ("pydantic", "pydantic.BaseConfig.allow_mutation", "pydantic.BaseModel.Config.allow_mutation"),
    ("pydantic", "pydantic.BaseConfig.schema_extra", "pydantic.BaseModel.Config.schema_extra"),
    ("pydantic", "pydantic.BaseConfig.validate_all", "pydantic.BaseModel.Config.validate_all"),
    ("pydantic", "pydantic.BaseConfig.anystr_lower", "pydantic.BaseModel.Config.anystr_lower"),
    ("pydantic", "pydantic.BaseConfig.anystr_upper", "pydantic.BaseModel.Config.anystr_upper"),
    (
        "pydantic",
        "pydantic.BaseConfig.anystr_strip_whitespace",
        "pydantic.BaseModel.Config.anystr_strip_whitespace",
    ),
    (
        "pydantic",
        "pydantic.BaseConfig.min_anystr_length",
        "pydantic.BaseModel.Config.min_anystr_length",
    ),
    (
        "pydantic",
        "pydantic.BaseConfig.max_anystr_length",
        "pydantic.BaseModel.Config.max_anystr_length",
    ),
    ("pydantic", "pydantic.BaseConfig.keep_untouched", "pydantic.BaseModel.Config.keep_untouched"),
    ("pydantic", "pydantic.BaseConfig.smart_union", "pydantic.BaseModel.Config.smart_union"),
    ("pandas", "pandas.core.frame.DataFrame.append", "pandas.DataFrame.append"),
    ("pandas", "pandas.core.frame.DataFrame.iteritems", "pandas.DataFrame.iteritems"),
    ("pandas", "pandas.core.frame.DataFrame.applymap", "pandas.DataFrame.applymap"),
    ("pandas", "pandas.core.series.Series.append", "pandas.Series.append"),
    ("pandas", "pandas.core.series.Series.iteritems", "pandas.Series.iteritems"),
    ("numpy", "np.float", "numpy.float"),
    ("numpy", "np.int", "numpy.int"),
    ("numpy", "np.bool", "numpy.bool"),
    ("numpy", "np.object", "numpy.object"),
    ("numpy", "np.str", "numpy.str"),
    ("numpy", "np.product", "numpy.product"),
    ("numpy", "np.NaN", "numpy.NaN"),
    ("numpy", "np.Inf", "numpy.Inf"),
    ("sqlalchemy", "sqlalchemy.engine.Engine.execute", "sqlalchemy.Engine.execute"),
    ("sqlalchemy", "sqlalchemy.future.Engine.execute", "sqlalchemy.Engine.execute"),
    ("sqlalchemy", "sqlalchemy.orm.query.Query.get", "sqlalchemy.orm.Query.get"),
]
