"""Python kodundan AST ve Kontrol Akış Grafiği (CFG) üreten servis."""

import ast
from typing import List, Optional, Tuple

import networkx as nx

from app.models.schemas import GraphEdge, GraphNode, GraphResponse, GraphStats


class GraphService:
    """AST ve NetworkX kullanarak kodun graph temsilini oluşturur."""

    def build_graph(self, code: str, graph_type: str = "cfg") -> GraphResponse:
        """Verilen Python kodundan CFG, AST veya Call Graph üretir."""
        tree = ast.parse(code)
        lines = code.splitlines()

        if graph_type == "ast":
            nx_graph, nodes, edges = self._build_ast_graph(tree, lines)
        elif graph_type == "call":
            nx_graph, nodes, edges = self._build_call_graph(tree, lines)
        else:
            nx_graph, nodes, edges = self._build_cfg_graph(tree, lines)

        stats = self._compute_stats(nx_graph, nodes)
        return GraphResponse(
            graph_type=graph_type,
            nodes=nodes,
            edges=edges,
            stats=stats,
        )

    def _get_line_snippet(self, lines: List[str], lineno: Optional[int]) -> str:
        if lineno is None or lineno < 1 or lineno > len(lines):
            return ""
        return lines[lineno - 1].strip()

    def _build_ast_graph(
        self, tree: ast.AST, lines: List[str]
    ) -> Tuple[nx.DiGraph, List[GraphNode], List[GraphEdge]]:
        graph = nx.DiGraph()
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []
        counter = 0

        def next_id() -> str:
            nonlocal counter
            counter += 1
            return f"ast_{counter}"

        def classify(node: ast.AST) -> str:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return "entry"
            if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try)):
                return "branch"
            if isinstance(node, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                return "exit"
            if isinstance(node, (ast.Call, ast.Compare, ast.BoolOp, ast.BinOp)):
                return "op"
            return "statement"

        def label_for(node: ast.AST) -> str:
            name = type(node).__name__
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return f"{name}: {node.name}"
            if isinstance(node, ast.Name):
                return f"Name: {node.id}"
            if isinstance(node, ast.Constant):
                val = repr(node.value)
                return f"Const: {val[:18]}"
            if isinstance(node, ast.Attribute):
                return f"Attr: .{node.attr}"
            return name

        def visit(node: ast.AST, parent_id: Optional[str] = None, field_name: str = "") -> None:
            node_id = next_id()
            lineno = getattr(node, "lineno", None)
            snippet = self._get_line_snippet(lines, lineno)
            g_node = GraphNode(
                id=node_id,
                label=label_for(node),
                node_type=type(node).__name__,
                lineno=lineno,
                code_snippet=snippet,
                category=classify(node),
            )
            nodes.append(g_node)
            graph.add_node(node_id)

            if parent_id is not None:
                edge_id = f"e_{parent_id}_{node_id}"
                edges.append(
                    GraphEdge(
                        id=edge_id,
                        source=parent_id,
                        target=node_id,
                        label=field_name,
                        edge_type="ast",
                    )
                )
                graph.add_edge(parent_id, node_id)

            for field, value in ast.iter_fields(node):
                if isinstance(value, ast.AST):
                    visit(value, node_id, field)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, ast.AST):
                            visit(item, node_id, field)

        visit(tree)
        return graph, nodes, edges

    def _build_cfg_graph(
        self, tree: ast.AST, lines: List[str]
    ) -> Tuple[nx.DiGraph, List[GraphNode], List[GraphEdge]]:
        graph = nx.DiGraph()
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []
        node_counter = 0
        edge_counter = 0

        def add_node(
            label: str,
            node_type: str,
            lineno: Optional[int],
            snippet: str,
            category: str,
        ) -> str:
            nonlocal node_counter
            node_counter += 1
            nid = f"cfg_{node_counter}"
            nodes.append(
                GraphNode(
                    id=nid,
                    label=label,
                    node_type=node_type,
                    lineno=lineno,
                    code_snippet=snippet,
                    category=category,
                )
            )
            graph.add_node(nid)
            return nid

        def add_edge(src: str, dst: str, label: str = "", edge_type: str = "normal") -> None:
            nonlocal edge_counter
            edge_counter += 1
            eid = f"ce_{edge_counter}"
            edges.append(
                GraphEdge(
                    id=eid,
                    source=src,
                    target=dst,
                    label=label,
                    edge_type=edge_type,
                )
            )
            graph.add_edge(src, dst)

        def stmt_text(stmt: ast.AST) -> str:
            lineno = getattr(stmt, "lineno", None)
            line = self._get_line_snippet(lines, lineno)
            if line:
                return line[:42] + ("..." if len(line) > 42 else "")
            return type(stmt).__name__

        def process_block(
            stmts: List[ast.stmt],
            incoming: List[Tuple[str, str, str]],
            exit_id: str,
        ) -> List[Tuple[str, str, str]]:
            """Deyim listesini CFG düğümlerine dönüştürür ve açık çıkış kenarlarını döndürür."""
            current_incoming = incoming

            for stmt in stmts:
                # Docstring ifadelerini atla
                if (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                ):
                    continue

                lineno = getattr(stmt, "lineno", None)
                snippet = self._get_line_snippet(lines, lineno)

                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_id = add_node(
                        label=f"def {stmt.name}(...)",
                        node_type="FunctionDef",
                        lineno=lineno,
                        snippet=snippet,
                        category="entry",
                    )
                    for src, lbl, etype in current_incoming:
                        add_edge(src, fn_id, lbl, etype)
                    open_exits = process_block(stmt.body, [(fn_id, "body", "normal")], exit_id)
                    for src, lbl, etype in open_exits:
                        add_edge(src, exit_id, lbl, etype)
                    current_incoming = [(fn_id, "next", "normal")]

                elif isinstance(stmt, ast.If):
                    cond_src = ast.unparse(stmt.test) if hasattr(ast, "unparse") else "condition"
                    if_id = add_node(
                        label=f"if {cond_src[:32]}",
                        node_type="If",
                        lineno=lineno,
                        snippet=snippet,
                        category="branch",
                    )
                    for src, lbl, etype in current_incoming:
                        add_edge(src, if_id, lbl, etype)

                    true_exits = process_block(stmt.body, [(if_id, "True", "true")], exit_id)
                    if stmt.orelse:
                        false_exits = process_block(stmt.orelse, [(if_id, "False", "false")], exit_id)
                    else:
                        false_exits = [(if_id, "False", "false")]
                    current_incoming = true_exits + false_exits

                elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                    kind = "while" if isinstance(stmt, ast.While) else "for"
                    cond = (
                        ast.unparse(stmt.test)
                        if isinstance(stmt, ast.While) and hasattr(ast, "unparse")
                        else (
                            f"{ast.unparse(stmt.target)} in {ast.unparse(stmt.iter)}"
                            if hasattr(ast, "unparse")
                            else "loop"
                        )
                    )
                    loop_id = add_node(
                        label=f"{kind} {cond[:30]}",
                        node_type=type(stmt).__name__,
                        lineno=lineno,
                        snippet=snippet,
                        category="branch",
                    )
                    for src, lbl, etype in current_incoming:
                        add_edge(src, loop_id, lbl, etype)

                    body_exits = process_block(stmt.body, [(loop_id, "loop", "true")], exit_id)
                    for src, lbl, etype in body_exits:
                        add_edge(src, loop_id, "repeat", "loop")
                    current_incoming = [(loop_id, "exit loop", "false")]

                elif isinstance(stmt, (ast.Return, ast.Raise)):
                    ret_id = add_node(
                        label=stmt_text(stmt),
                        node_type=type(stmt).__name__,
                        lineno=lineno,
                        snippet=snippet,
                        category="exit",
                    )
                    for src, lbl, etype in current_incoming:
                        add_edge(src, ret_id, lbl, etype)
                    add_edge(ret_id, exit_id, "return", "exit")
                    current_incoming = []

                else:
                    st_id = add_node(
                        label=stmt_text(stmt),
                        node_type=type(stmt).__name__,
                        lineno=lineno,
                        snippet=snippet,
                        category="statement",
                    )
                    for src, lbl, etype in current_incoming:
                        add_edge(src, st_id, lbl, etype)
                    current_incoming = [(st_id, "", "normal")]

            return current_incoming

        start_id = add_node("START", "Entry", 1, "Program Başlangıcı", "entry")
        end_id = add_node("END", "Exit", len(lines), "Program Sonu", "exit")

        remaining = process_block(tree.body, [(start_id, "", "normal")], end_id)
        for src, lbl, etype in remaining:
            add_edge(src, end_id, lbl, etype)

        return graph, nodes, edges

    def _compute_stats(self, graph: nx.DiGraph, nodes: List[GraphNode]) -> GraphStats:
        node_count = graph.number_of_nodes()
        edge_count = graph.number_of_edges()
        branch_count = sum(1 for n in nodes if n.category == "branch")

        # Bağlı bileşen sayısı (yönsüz görünümde)
        components = nx.number_weakly_connected_components(graph) if node_count > 0 else 1
        cyclomatic_est = max(1, edge_count - node_count + 2 * components)

        max_depth = 0
        if node_count > 0:
            roots = [n for n, d in graph.in_degree() if d == 0] or [nodes[0].id]
            for r in roots:
                lengths = nx.single_source_shortest_path_length(graph, r)
                if lengths:
                    max_depth = max(max_depth, max(lengths.values()))

        return GraphStats(
            node_count=node_count,
            edge_count=edge_count,
            cyclomatic_complexity_est=cyclomatic_est,
            max_depth=max_depth,
            branch_count=branch_count,
        )

    def _build_call_graph(
        self, tree: ast.AST, lines: List[str]
    ) -> Tuple[nx.DiGraph, List[GraphNode], List[GraphEdge]]:
        """Tanımlı fonksiyonlar ve çağrı (Call) ilişkilerinden Call Graph oluşturur."""
        graph = nx.DiGraph()
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []
        node_map: dict[str, str] = {}
        edge_seen: set[tuple[str, str, str]] = set()

        def ensure_node(
            key: str,
            label: str,
            node_type: str,
            lineno: Optional[int],
            category: str,
        ) -> str:
            if key in node_map:
                return node_map[key]
            nid = f"call_{len(nodes) + 1}"
            node_map[key] = nid
            nodes.append(
                GraphNode(
                    id=nid,
                    label=label,
                    node_type=node_type,
                    lineno=lineno,
                    code_snippet=self._get_line_snippet(lines, lineno),
                    category=category,
                )
            )
            graph.add_node(nid)
            return nid

        def add_call_edge(src: str, dst: str, label: str, edge_type: str) -> None:
            sig = (src, dst, label)
            if sig in edge_seen:
                return
            edge_seen.add(sig)
            edges.append(
                GraphEdge(
                    id=f"ce_{len(edges) + 1}",
                    source=src,
                    target=dst,
                    label=label,
                    edge_type=edge_type,
                )
            )
            graph.add_edge(src, dst)

        def call_name(func_node: ast.AST) -> str:
            if isinstance(func_node, ast.Name):
                return func_node.id
            if isinstance(func_node, ast.Attribute):
                owner = call_name(func_node.value)
                return f"{owner}.{func_node.attr}" if owner else func_node.attr
            return "callable"

        defined_funcs: dict[str, ast.AST] = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defined_funcs[node.name] = node
                ensure_node(
                    f"fn:{node.name}",
                    f"def {node.name}()",
                    type(node).__name__,
                    getattr(node, "lineno", None),
                    "entry",
                )

        if not defined_funcs:
            ensure_node("mod:<module>", "<module>", "Module", 1, "entry")

        def walk_calls(node: ast.AST, current_fn: str) -> None:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_key = f"fn:{node.name}"
                for child in node.body:
                    walk_calls(child, fn_key)
                return

            if isinstance(node, ast.Call):
                callee = call_name(node.func)
                if callee in defined_funcs:
                    dst_id = ensure_node(
                        f"fn:{callee}",
                        f"def {callee}()",
                        "FunctionDef",
                        getattr(defined_funcs[callee], "lineno", None),
                        "entry",
                    )
                    src_id = node_map[current_fn]
                    is_self = current_fn == f"fn:{callee}"
                    add_call_edge(
                        src_id,
                        dst_id,
                        "özyineleme" if is_self else "çağırır",
                        "loop" if is_self else "true",
                    )
                else:
                    dst_id = ensure_node(
                        f"ext:{callee}",
                        f"{callee}()",
                        "ExternalCall",
                        getattr(node, "lineno", None),
                        "op",
                    )
                    add_call_edge(node_map[current_fn], dst_id, "calls", "normal")

            for child in ast.iter_child_nodes(node):
                walk_calls(child, current_fn)

        root_key = "mod:<module>"
        if defined_funcs:
            for top in tree.body:
                if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    walk_calls(top, f"fn:{top.name}")
                else:
                    ensure_node(root_key, "<module>", "Module", 1, "entry")
                    walk_calls(top, root_key)
        else:
            walk_calls(tree, root_key)

        return graph, nodes, edges
