"""Static AST-based symbol resolver.

Security guarantee: parses untrusted Python text with ``ast.parse`` ONLY.
Never executes, evaluates, imports, or spawns subprocesses on user input.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from app.analyzer.factories import (
    BUILTIN_TYPES,
    KNOWN_FACTORY_RETURNS,
    KNOWN_METHOD_RETURNS,
    PYDANTIC_BASE_MODELS,
    TRACKED_LIBRARY_PREFIXES,
)
from app.analyzer.models import (
    AnalysisError,
    AnalysisResult,
    ResolvedSymbol,
    SymbolConfidence,
    SymbolKind,
)

MAX_AST_NODES = 10_000
MAX_CODE_CHARS = 20_000
MAX_NESTING_DEPTH = 100


@dataclass
class _Scope:
    """Tracks imported aliases, variable types, shadowed names, and subclasses."""

    parent: _Scope | None = None
    aliases: dict[str, str] = field(default_factory=dict)
    var_types: dict[str, str] = field(default_factory=dict)
    shadowed: set[str] = field(default_factory=set)
    class_bases: dict[str, list[str]] = field(default_factory=dict)
    enclosing_class: str | None = None

    def resolve_alias(self, name: str) -> str | None:
        if name in self.aliases:
            return self.aliases[name]
        if name in self.shadowed:
            return None
        if self.parent is not None:
            return self.parent.resolve_alias(name)
        return None

    def resolve_var_type(self, name: str) -> str | None:
        if name in self.var_types:
            return self.var_types[name]
        if name in self.shadowed:
            return None
        if self.parent is not None:
            return self.parent.resolve_var_type(name)
        return None

    def get_enclosing_class(self) -> str | None:
        if self.enclosing_class is not None:
            return self.enclosing_class
        if self.parent is not None:
            return self.parent.get_enclosing_class()
        return None

    def is_pydantic_model(self, type_path: str, _seen: set[str] | None = None) -> bool:
        if type_path in PYDANTIC_BASE_MODELS:
            return True
        seen = _seen if _seen is not None else set()
        if type_path in seen:
            return False
        seen.add(type_path)
        bases = self._lookup_bases(type_path)
        return any(self.is_pydantic_model(b, seen) for b in bases)

    def _lookup_bases(self, class_name: str) -> list[str]:
        if class_name in self.class_bases:
            return self.class_bases[class_name]
        if self.parent is not None:
            return self.parent._lookup_bases(class_name)
        return []

    def canonical_type_for_method(self, type_path: str) -> str:
        """Normalize user subclasses of BaseModel to ``pydantic.BaseModel``."""
        if self.is_pydantic_model(type_path):
            return "pydantic.BaseModel"
        if type_path.startswith("sqlalchemy.orm.Query"):
            return "sqlalchemy.orm.Query"
        return type_path

    def is_user_or_builtin_type(self, type_path: str) -> bool:
        """True if receiver is known NOT to be a tracked library object."""
        if type_path.startswith("builtins.") or type_path in BUILTIN_TYPES:
            return True
        return type_path.startswith("user.") and not self.is_pydantic_model(type_path)


def _attribute_chain(node: ast.AST) -> list[str] | None:
    """Return dotted parts if ``node`` is a pure Name/Attribute chain."""
    parts: list[str] = []
    current: ast.AST = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        parts.reverse()
        return parts
    return None


def _is_tracked_library_path(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in TRACKED_LIBRARY_PREFIXES)


def _check_complexity(tree: ast.AST) -> AnalysisError | None:
    """Guard against excessively large or deeply nested ASTs."""
    count = 0
    stack: list[tuple[ast.AST, int]] = [(tree, 0)]
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > MAX_AST_NODES:
            return AnalysisError(
                code="input_too_complex",
                message=f"Code exceeds maximum AST node limit ({MAX_AST_NODES}).",
            )
        if depth > MAX_NESTING_DEPTH:
            return AnalysisError(
                code="input_too_complex",
                message=f"Code exceeds maximum nesting depth ({MAX_NESTING_DEPTH}).",
            )
        for child in ast.iter_child_nodes(node):
            stack.append((child, depth + 1))
    return None


class _Analyzer:
    """Single-pass AST walker building scoped symbol resolutions."""

    def __init__(self) -> None:
        self.symbols: list[ResolvedSymbol] = []
        self._dedupe: set[tuple[int, str, SymbolKind]] = set()

    def _emit(
        self,
        node: ast.AST,
        symbol_path: str,
        kind: SymbolKind,
        raw_name: str,
        *,
        confidence: SymbolConfidence = "confirmed",
        receiver_type: str | None = None,
    ) -> None:
        line = int(getattr(node, "lineno", 1))
        col = int(getattr(node, "col_offset", 0))
        key = (line, symbol_path, kind)
        if key in self._dedupe:
            return
        self._dedupe.add(key)
        self.symbols.append(
            ResolvedSymbol(
                line=line,
                column=col,
                symbol_path=symbol_path,
                kind=kind,
                confidence=confidence,
                raw_name=raw_name,
                receiver_type=receiver_type,
            )
        )

    def _resolve_chain(self, parts: list[str], scope: _Scope) -> str | None:
        head = scope.resolve_alias(parts[0])
        if head is None:
            return None
        if len(parts) == 1:
            return head
        return f"{head}.{'.'.join(parts[1:])}"

    def _infer_expr_type(self, node: ast.AST, scope: _Scope) -> str | None:
        if isinstance(node, ast.Name):
            if node.id == "self":
                return scope.get_enclosing_class()
            return scope.resolve_var_type(node.id)
        if isinstance(node, (ast.List, ast.ListComp)):
            return "builtins.list"
        if isinstance(node, (ast.Dict, ast.DictComp)):
            return "builtins.dict"
        if isinstance(node, (ast.Set, ast.SetComp)):
            return "builtins.set"
        if isinstance(node, ast.Tuple):
            return "builtins.tuple"
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return "builtins.bool"
            if isinstance(node.value, int):
                return "builtins.int"
            if isinstance(node.value, float):
                return "builtins.float"
            if isinstance(node.value, str):
                return "builtins.str"
            if isinstance(node.value, bytes):
                return "builtins.bytes"
            return None
        if isinstance(node, ast.Call):
            return self._infer_call_return_type(node, scope)
        if isinstance(node, ast.Attribute):
            # e.g., chain like df.copy() handled in Call; attribute itself:
            parts = _attribute_chain(node)
            if parts is not None:
                resolved = self._resolve_chain(parts, scope)
                if resolved and _is_tracked_library_path(resolved):
                    return resolved
        return None

    def _infer_call_return_type(self, node: ast.Call, scope: _Scope) -> str | None:
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in BUILTIN_TYPES:
                return f"builtins.{func.id}"
            alias_target = scope.resolve_alias(func.id)
            if alias_target is not None:
                if alias_target in KNOWN_FACTORY_RETURNS:
                    return KNOWN_FACTORY_RETURNS[alias_target]
                return alias_target
            var_type = scope.resolve_var_type(func.id)
            if var_type is not None:
                return KNOWN_METHOD_RETURNS.get((var_type, "__call__"))
            return None

        if isinstance(func, ast.Attribute):
            parts = _attribute_chain(func)
            if parts is not None:
                resolved = self._resolve_chain(parts, scope)
                if resolved is not None:
                    if resolved in KNOWN_FACTORY_RETURNS:
                        return KNOWN_FACTORY_RETURNS[resolved]
                    if _is_tracked_library_path(resolved):
                        return resolved
            receiver_type = self._infer_expr_type(func.value, scope)
            if receiver_type is not None:
                canonical = scope.canonical_type_for_method(receiver_type)
                return KNOWN_METHOD_RETURNS.get((canonical, func.attr))
        return None

    def _extract_annotation_type(self, annotation: ast.AST | None, scope: _Scope) -> str | None:
        if annotation is None:
            return None
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            return scope.resolve_alias(annotation.value)
        if isinstance(annotation, ast.Subscript):
            # Handle list[int], Optional[DataFrame], etc.
            base = self._extract_annotation_type(annotation.value, scope)
            if base in {"typing.Optional", "builtins.list", "builtins.dict", "builtins.set"}:
                if base == "typing.Optional":
                    return self._extract_annotation_type(annotation.slice, scope)
                return base
            return base
        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            left = self._extract_annotation_type(annotation.left, scope)
            if left is not None:
                return left
            return self._extract_annotation_type(annotation.right, scope)
        parts = _attribute_chain(annotation)
        if parts is None:
            return None
        if len(parts) == 1 and parts[0] in BUILTIN_TYPES:
            return f"builtins.{parts[0]}"
        return self._resolve_chain(parts, scope)

    def visit_module(self, tree: ast.Module) -> None:
        scope = _Scope()
        self._visit_body(tree.body, scope)

    def _visit_body(self, stmts: list[ast.stmt], scope: _Scope) -> None:
        for stmt in stmts:
            self._visit_stmt(stmt, scope)

    def _visit_stmt(self, stmt: ast.stmt, scope: _Scope) -> None:
        if isinstance(stmt, ast.Import):
            self._visit_import(stmt, scope)
        elif isinstance(stmt, ast.ImportFrom):
            self._visit_import_from(stmt, scope)
        elif isinstance(stmt, ast.ClassDef):
            self._visit_class(stmt, scope)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._visit_function(stmt, scope)
        elif isinstance(stmt, ast.Assign):
            self._visit_assign(stmt, scope)
        elif isinstance(stmt, ast.AnnAssign):
            self._visit_ann_assign(stmt, scope)
        elif isinstance(stmt, ast.With):
            self._visit_with(stmt, scope)
        elif isinstance(stmt, ast.AsyncWith):
            self._visit_async_with(stmt, scope)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            self._visit_expr(stmt.iter, scope)
            self._shadow_target(stmt.target, scope)
            self._visit_body(stmt.body, scope)
            self._visit_body(stmt.orelse, scope)
        elif isinstance(stmt, ast.If):
            self._visit_expr(stmt.test, scope)
            self._visit_body(stmt.body, scope)
            self._visit_body(stmt.orelse, scope)
        elif isinstance(stmt, ast.Try):
            self._visit_body(stmt.body, scope)
            for handler in stmt.handlers:
                if handler.type is not None:
                    self._visit_expr(handler.type, scope)
                if handler.name:
                    scope.shadowed.add(handler.name)
                    scope.aliases.pop(handler.name, None)
                    scope.var_types.pop(handler.name, None)
                self._visit_body(handler.body, scope)
            self._visit_body(stmt.orelse, scope)
            self._visit_body(stmt.finalbody, scope)
        elif isinstance(stmt, ast.While):
            self._visit_expr(stmt.test, scope)
            self._visit_body(stmt.body, scope)
            self._visit_body(stmt.orelse, scope)
        elif isinstance(stmt, ast.Expr):
            self._visit_expr(stmt.value, scope)
        elif isinstance(stmt, ast.Return):
            if stmt.value is not None:
                self._visit_expr(stmt.value, scope)
        elif isinstance(stmt, ast.Raise):
            if stmt.exc is not None:
                self._visit_expr(stmt.exc, scope)
            if stmt.cause is not None:
                self._visit_expr(stmt.cause, scope)
        elif isinstance(stmt, ast.AugAssign):
            self._visit_expr(stmt.target, scope)
            self._visit_expr(stmt.value, scope)
        elif isinstance(stmt, ast.Assert):
            self._visit_expr(stmt.test, scope)
            if stmt.msg is not None:
                self._visit_expr(stmt.msg, scope)
        elif isinstance(stmt, ast.Delete):
            for target in stmt.targets:
                self._visit_expr(target, scope)

    def _visit_import(self, stmt: ast.Import, scope: _Scope) -> None:
        for alias in stmt.names:
            module_name = alias.name
            if alias.asname:
                scope.aliases[alias.asname] = module_name
                scope.shadowed.discard(alias.asname)
            else:
                top_level = module_name.split(".", 1)[0]
                scope.aliases[top_level] = top_level
                scope.shadowed.discard(top_level)
            if _is_tracked_library_path(f"{module_name}."):
                self._emit(stmt, module_name, "import", module_name)

    def _visit_import_from(self, stmt: ast.ImportFrom, scope: _Scope) -> None:
        if stmt.level > 0 or not stmt.module:
            return
        for alias in stmt.names:
            if alias.name == "*":
                continue
            full_path = f"{stmt.module}.{alias.name}"
            local_name = alias.asname or alias.name
            scope.aliases[local_name] = full_path
            scope.shadowed.discard(local_name)
            if _is_tracked_library_path(full_path):
                self._emit(stmt, full_path, "import", alias.name)

    def _visit_class(self, stmt: ast.ClassDef, scope: _Scope) -> None:
        for decorator in stmt.decorator_list:
            self._visit_decorator(decorator, scope)

        resolved_bases: list[str] = []
        for base in stmt.bases:
            self._visit_expr(base, scope)
            parts = _attribute_chain(base)
            if parts is not None:
                resolved = self._resolve_chain(parts, scope)
                if resolved is not None:
                    resolved_bases.append(resolved)
                    if _is_tracked_library_path(resolved):
                        self._emit(base, resolved, "class_base", ".".join(parts))

        qualified_name = f"user.{stmt.name}"
        scope.aliases[stmt.name] = qualified_name
        scope.class_bases[qualified_name] = resolved_bases
        scope.shadowed.discard(stmt.name)

        class_scope = _Scope(parent=scope, enclosing_class=qualified_name)
        is_model = class_scope.is_pydantic_model(qualified_name)
        for body_stmt in stmt.body:
            if is_model and isinstance(body_stmt, ast.ClassDef) and body_stmt.name == "Config":
                self._emit(
                    body_stmt,
                    "pydantic.BaseModel.Config",
                    "nested_class",
                    "Config",
                    receiver_type="pydantic.BaseModel",
                )
                self._visit_pydantic_config(body_stmt)
            else:
                self._visit_stmt(body_stmt, class_scope)

    def _visit_pydantic_config(self, config_stmt: ast.ClassDef) -> None:
        for item in config_stmt.body:
            if isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        self._emit(
                            item,
                            f"pydantic.BaseModel.Config.{target.id}",
                            "config_attr",
                            target.id,
                            receiver_type="pydantic.BaseModel.Config",
                        )
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                self._emit(
                    item,
                    f"pydantic.BaseModel.Config.{item.target.id}",
                    "config_attr",
                    item.target.id,
                    receiver_type="pydantic.BaseModel.Config",
                )

    def _visit_function(
        self,
        stmt: ast.FunctionDef | ast.AsyncFunctionDef,
        scope: _Scope,
    ) -> None:
        for decorator in stmt.decorator_list:
            self._visit_decorator(decorator, scope)

        for default in (*stmt.args.defaults, *stmt.args.kw_defaults):
            if default is not None:
                self._visit_expr(default, scope)

        # Function name shadows imports in the enclosing scope.
        scope.shadowed.add(stmt.name)
        scope.aliases.pop(stmt.name, None)
        scope.var_types.pop(stmt.name, None)

        fn_scope = _Scope(parent=scope)
        all_args = [
            *stmt.args.posonlyargs,
            *stmt.args.args,
            *stmt.args.kwonlyargs,
        ]
        if stmt.args.vararg is not None:
            all_args.append(stmt.args.vararg)
        if stmt.args.kwarg is not None:
            all_args.append(stmt.args.kwarg)

        for arg in all_args:
            fn_scope.shadowed.add(arg.arg)
            if arg.arg == "self" and scope.enclosing_class is not None:
                fn_scope.var_types["self"] = scope.enclosing_class
                continue
            ann_type = self._extract_annotation_type(arg.annotation, scope)
            if ann_type is not None:
                fn_scope.var_types[arg.arg] = ann_type

        self._visit_body(stmt.body, fn_scope)

    def _visit_assign(self, stmt: ast.Assign, scope: _Scope) -> None:
        self._visit_expr(stmt.value, scope)
        inferred = self._infer_expr_type(stmt.value, scope)
        for target in stmt.targets:
            if isinstance(target, ast.Name):
                scope.aliases.pop(target.id, None)
                if inferred is not None:
                    scope.var_types[target.id] = inferred
                    scope.shadowed.discard(target.id)
                else:
                    scope.var_types.pop(target.id, None)
                    scope.shadowed.add(target.id)
            else:
                self._shadow_target(target, scope)

    def _visit_ann_assign(self, stmt: ast.AnnAssign, scope: _Scope) -> None:
        if stmt.value is not None:
            self._visit_expr(stmt.value, scope)
        if isinstance(stmt.target, ast.Name):
            ann_type = self._extract_annotation_type(stmt.annotation, scope)
            inferred = (
                self._infer_expr_type(stmt.value, scope)
                if stmt.value is not None and ann_type is None
                else ann_type
            )
            scope.aliases.pop(stmt.target.id, None)
            if inferred is not None:
                scope.var_types[stmt.target.id] = inferred
                scope.shadowed.discard(stmt.target.id)
            else:
                scope.var_types.pop(stmt.target.id, None)
                scope.shadowed.add(stmt.target.id)

    def _visit_with(self, stmt: ast.With, scope: _Scope) -> None:
        self._visit_with_items(stmt.items, scope)
        self._visit_body(stmt.body, scope)

    def _visit_async_with(self, stmt: ast.AsyncWith, scope: _Scope) -> None:
        self._visit_with_items(stmt.items, scope)
        self._visit_body(stmt.body, scope)

    def _visit_with_items(self, items: list[ast.withitem], scope: _Scope) -> None:
        for item in items:
            self._visit_expr(item.context_expr, scope)
            if item.optional_vars is not None and isinstance(item.optional_vars, ast.Name):
                inferred = self._infer_expr_type(item.context_expr, scope)
                if inferred is not None:
                    scope.var_types[item.optional_vars.id] = inferred
                    scope.shadowed.discard(item.optional_vars.id)
                else:
                    scope.var_types.pop(item.optional_vars.id, None)
                    scope.shadowed.add(item.optional_vars.id)

    def _shadow_target(self, target: ast.AST, scope: _Scope) -> None:
        if isinstance(target, ast.Name):
            scope.aliases.pop(target.id, None)
            scope.var_types.pop(target.id, None)
            scope.shadowed.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._shadow_target(elt, scope)
        elif isinstance(target, ast.Starred):
            self._shadow_target(target.value, scope)

    def _visit_decorator(self, decorator: ast.AST, scope: _Scope) -> None:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        parts = _attribute_chain(target)
        if parts is not None:
            resolved = self._resolve_chain(parts, scope)
            if resolved is not None and _is_tracked_library_path(resolved):
                self._emit(decorator, resolved, "decorator", ".".join(parts))
                if isinstance(decorator, ast.Call):
                    self._visit_call_args(decorator, resolved, scope)
                return
        self._visit_expr(decorator, scope)

    def _visit_call_args(
        self,
        call: ast.Call,
        resolved_callee: str | None,
        scope: _Scope,
    ) -> None:
        for arg in call.args:
            self._visit_expr(arg, scope)
        for kw in call.keywords:
            if (
                kw.arg is not None
                and resolved_callee is not None
                and _is_tracked_library_path(resolved_callee)
            ):
                self._emit(
                    kw,
                    f"{resolved_callee}.{kw.arg}",
                    "kwarg",
                    kw.arg,
                    receiver_type=resolved_callee,
                )
            self._visit_expr(kw.value, scope)

    def _visit_expr(self, node: ast.AST, scope: _Scope) -> None:
        if isinstance(node, ast.Call):
            self._visit_call(node, scope)
        elif isinstance(node, ast.Attribute):
            self._visit_attribute(node, scope)
        elif isinstance(node, ast.Name):
            resolved = scope.resolve_alias(node.id)
            if resolved is not None and _is_tracked_library_path(resolved):
                self._emit(node, resolved, "attribute", node.id)
        else:
            for child in ast.iter_child_nodes(node):
                self._visit_expr(child, scope)

    def _visit_call(self, node: ast.Call, scope: _Scope) -> None:
        func = node.func
        if isinstance(func, ast.Name):
            resolved = scope.resolve_alias(func.id)
            if resolved is not None and _is_tracked_library_path(resolved):
                self._emit(node, resolved, "call", func.id)
            self._visit_call_args(node, resolved, scope)
            return

        if isinstance(func, ast.Attribute):
            parts = _attribute_chain(func)
            if parts is not None:
                resolved = self._resolve_chain(parts, scope)
                if resolved is not None and _is_tracked_library_path(resolved):
                    self._emit(node, resolved, "call", ".".join(parts))
                    self._visit_call_args(node, resolved, scope)
                    return
                # Static class method on user subclass of BaseModel: e.g. User.parse_obj(data)
                if len(parts) == 2:
                    head_alias = scope.resolve_alias(parts[0])
                    if head_alias is not None and scope.is_pydantic_model(head_alias):
                        canonical = "pydantic.BaseModel"
                        method_path = f"{canonical}.{parts[1]}"
                        self._emit(
                            node,
                            method_path,
                            "method_call",
                            f"{parts[0]}.{parts[1]}",
                            receiver_type=canonical,
                        )
                        self._visit_call_args(node, method_path, scope)
                        return

            self._visit_expr(func.value, scope)
            receiver_type = self._infer_expr_type(func.value, scope)
            if receiver_type is not None:
                if scope.is_user_or_builtin_type(receiver_type):
                    self._visit_call_args(node, None, scope)
                    return
                canonical = scope.canonical_type_for_method(receiver_type)
                if _is_tracked_library_path(canonical):
                    method_path = f"{canonical}.{func.attr}"
                    self._emit(
                        node,
                        method_path,
                        "method_call",
                        func.attr,
                        receiver_type=canonical,
                    )
                    self._visit_call_args(node, method_path, scope)
                    return

            # Unknown receiver: emit bare method name as ``possible`` only.
            self._emit(
                node,
                func.attr,
                "method_call",
                func.attr,
                confidence="possible",
                receiver_type=None,
            )
            self._visit_call_args(node, None, scope)
            return

        self._visit_expr(func, scope)
        self._visit_call_args(node, None, scope)

    def _visit_attribute(self, node: ast.Attribute, scope: _Scope) -> None:
        parts = _attribute_chain(node)
        if parts is not None:
            resolved = self._resolve_chain(parts, scope)
            if resolved is not None and _is_tracked_library_path(resolved):
                self._emit(node, resolved, "attribute", ".".join(parts))
                return
            if len(parts) >= 2:
                receiver_type = self._infer_expr_type(node.value, scope)
                if receiver_type is not None:
                    if scope.is_user_or_builtin_type(receiver_type):
                        return
                    canonical = scope.canonical_type_for_method(receiver_type)
                    if _is_tracked_library_path(canonical):
                        self._emit(
                            node,
                            f"{canonical}.{node.attr}",
                            "attribute",
                            node.attr,
                            receiver_type=canonical,
                        )
                        return
        else:
            self._visit_expr(node.value, scope)
            receiver_type = self._infer_expr_type(node.value, scope)
            if receiver_type is not None and not scope.is_user_or_builtin_type(receiver_type):
                canonical = scope.canonical_type_for_method(receiver_type)
                if _is_tracked_library_path(canonical):
                    self._emit(
                        node,
                        f"{canonical}.{node.attr}",
                        "attribute",
                        node.attr,
                        receiver_type=canonical,
                    )


def analyze_code(code: str) -> AnalysisResult:
    """Safely parse and statically analyze Python source text."""
    if "\x00" in code:
        return AnalysisResult(
            error=AnalysisError(
                code="invalid_input",
                message="Code must not contain null bytes.",
            )
        )
    if len(code) > MAX_CODE_CHARS:
        return AnalysisResult(
            error=AnalysisError(
                code="input_too_complex",
                message=f"Code exceeds maximum length ({MAX_CODE_CHARS} characters).",
            )
        )
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return AnalysisResult(
            error=AnalysisError(
                code="syntax_error",
                message=exc.msg or "Syntax error in Python snippet.",
                line=exc.lineno,
            )
        )
    except (RecursionError, MemoryError, ValueError):
        return AnalysisResult(
            error=AnalysisError(
                code="input_too_complex",
                message="Code could not be parsed safely due to excessive nesting or size.",
            )
        )

    complexity_error = _check_complexity(tree)
    if complexity_error is not None:
        return AnalysisResult(error=complexity_error)

    try:
        analyzer = _Analyzer()
        analyzer.visit_module(tree)
    except (RecursionError, MemoryError):
        return AnalysisResult(
            error=AnalysisError(
                code="input_too_complex",
                message="Code exceeded static analysis complexity limits.",
            )
        )

    return AnalysisResult(symbols=analyzer.symbols)
