"""Radon ve AST kullanarak Python kodundan 15+ kod metriği üreten servis."""

import ast
from typing import List

from radon.complexity import cc_rank, cc_visit
from radon.metrics import h_visit, mi_visit
from radon.raw import analyze

from app.models.schemas import FunctionComplexityItem, MetricItem, MetricsResponse


class MetricsService:
    """Kod metriklerini hesaplayan iş mantığı servisi."""

    def analyze_code(self, code: str) -> MetricsResponse:
        """Verilen Python kodundan en az 10 (16 adet) kod metriği üretir."""
        tree = ast.parse(code)

        raw = analyze(code)
        cc_blocks = cc_visit(code)
        mi_score = round(float(mi_visit(code, multi=True)), 2)
        halstead = h_visit(code).total

        max_cc = max((b.complexity for b in cc_blocks), default=1)
        avg_cc = (
            round(sum(b.complexity for b in cc_blocks) / len(cc_blocks), 2)
            if cc_blocks
            else 1.0
        )

        ast_stats = self._extract_ast_metrics(tree)

        metrics: List[MetricItem] = [
            MetricItem(
                key="loc",
                name="LOC (Toplam Satır)",
                value=raw.loc,
                category="Boyut",
                description="Toplam fiziksel satır sayısı",
            ),
            MetricItem(
                key="lloc",
                name="LLOC (Mantıksal Satır)",
                value=raw.lloc,
                category="Boyut",
                description="Mantıksal deyim/satır sayısı",
            ),
            MetricItem(
                key="sloc",
                name="SLOC (Kaynak Satır)",
                value=raw.sloc,
                category="Boyut",
                description="Boşluk ve yorum hariç kod satırı",
            ),
            MetricItem(
                key="comments",
                name="Yorum Satırları",
                value=raw.comments + raw.multi,
                category="Boyut",
                description="Tek satır ve çok satırlı yorumlar",
            ),
            MetricItem(
                key="blank",
                name="Boş Satırlar",
                value=raw.blank,
                category="Boyut",
                description="Koddaki boş satır sayısı",
            ),
            MetricItem(
                key="max_cc",
                name="Maks. Cyclomatic Complexity",
                value=max_cc,
                category="Karmaşıklık",
                description="En karmaşık bloğun McCabe karmaşıklığı",
            ),
            MetricItem(
                key="avg_cc",
                name="Ort. Cyclomatic Complexity",
                value=avg_cc,
                category="Karmaşıklık",
                description="Fonksiyon/blok başına ortalama karmaşıklık",
            ),
            MetricItem(
                key="mi",
                name="Maintainability Index (MI)",
                value=mi_score,
                category="Karmaşıklık",
                description="Bakım yapılabilirlik indeksi (0-100)",
            ),
            MetricItem(
                key="halstead_volume",
                name="Halstead Volume (V)",
                value=round(float(halstead.volume), 2),
                category="Halstead",
                description="Kodun bilgi/hacim ölçütü",
            ),
            MetricItem(
                key="halstead_difficulty",
                name="Halstead Difficulty (D)",
                value=round(float(halstead.difficulty), 2),
                category="Halstead",
                description="Kodun anlaşılma/yazılma zorluğu",
            ),
            MetricItem(
                key="halstead_effort",
                name="Halstead Effort (E)",
                value=round(float(halstead.effort), 2),
                category="Halstead",
                description="Geliştirme/bakım için tahmini efor",
            ),
            MetricItem(
                key="halstead_bugs",
                name="Halstead Tahmini Hata (B)",
                value=round(float(halstead.bugs), 4),
                category="Halstead",
                description="Halstead formülüne göre beklenen hata sayısı",
            ),
            MetricItem(
                key="halstead_h1",
                name="Halstead Tekil Operatör (n1)",
                value=int(halstead.h1),
                category="Halstead",
                description="Farklı operatör sayısı (n1)",
            ),
            MetricItem(
                key="halstead_h2",
                name="Halstead Tekil Operand (n2)",
                value=int(halstead.h2),
                category="Halstead",
                description="Farklı operand sayısı (n2)",
            ),
            MetricItem(
                key="halstead_N1",
                name="Halstead Toplam Operatör (N1)",
                value=int(halstead.N1),
                category="Halstead",
                description="Toplam operatör kullanımı (N1)",
            ),
            MetricItem(
                key="halstead_N2",
                name="Halstead Toplam Operand (N2)",
                value=int(halstead.N2),
                category="Halstead",
                description="Toplam operand kullanımı (N2)",
            ),
            MetricItem(
                key="halstead_vocabulary",
                name="Halstead Vocabulary (n)",
                value=int(halstead.vocabulary),
                category="Halstead",
                description="Sözcük dağarcığı (n1 + n2)",
            ),
            MetricItem(
                key="halstead_length",
                name="Halstead Length (N)",
                value=int(halstead.length),
                category="Halstead",
                description="Program uzunluğu (N1 + N2)",
            ),
            MetricItem(
                key="halstead_calculated_length",
                name="Halstead Hesaplanan Uzunluk",
                value=round(float(halstead.calculated_length), 2),
                category="Halstead",
                description="Teorik program uzunluğu tahmini",
            ),
            MetricItem(
                key="halstead_time",
                name="Halstead Süre (T, sn)",
                value=round(float(halstead.time), 2),
                category="Halstead",
                description="Tahmini programlama süresi (E / 18 sn)",
            ),
            MetricItem(
                key="function_count",
                name="Fonksiyon Sayısı",
                value=ast_stats["function_count"],
                category="AST Yapısal",
                description="Tanımlanan toplam fonksiyon sayısı",
            ),
            MetricItem(
                key="branch_count",
                name="Karar / Dallanma Noktası",
                value=ast_stats["branch_count"],
                category="AST Yapısal",
                description="if, for, while, try, ternary sayısı",
            ),
            MetricItem(
                key="max_nesting",
                name="Maks. İç İçe Derinlik",
                value=ast_stats["max_nesting"],
                category="AST Yapısal",
                description="En derin kontrol bloğu seviyesi",
            ),
            MetricItem(
                key="param_count",
                name="Toplam Parametre Sayısı",
                value=ast_stats["param_count"],
                category="AST Yapısal",
                description="Fonksiyonların aldığı toplam parametre",
            ),
        ]

        functions = [
            FunctionComplexityItem(
                name=b.name,
                lineno=b.lineno,
                complexity=b.complexity,
                rank=cc_rank(b.complexity),
            )
            for b in cc_blocks
        ]

        return MetricsResponse(
            total_metrics_count=len(metrics),
            metrics=metrics,
            functions=functions,
        )

    def _extract_ast_metrics(self, tree: ast.AST) -> dict:
        function_count = 0
        branch_count = 0
        param_count = 0
        max_nesting = 0

        nesting_nodes = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With)

        def walk(node: ast.AST, depth: int) -> None:
            nonlocal function_count, branch_count, param_count, max_nesting

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function_count += 1
                param_count += len(node.args.args) + len(node.args.kwonlyargs)

            if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.IfExp)):
                branch_count += 1

            next_depth = depth + 1 if isinstance(node, nesting_nodes) else depth
            if next_depth > max_nesting:
                max_nesting = next_depth

            for child in ast.iter_child_nodes(node):
                walk(child, next_depth)

        walk(tree, 0)
        return {
            "function_count": function_count,
            "branch_count": branch_count,
            "param_count": param_count,
            "max_nesting": max_nesting,
        }
