"""Uygulama Servisleri ve API Uçları İçin White-Box Birim ve Stres Testleri (K1-7 & ORT-3).

Bu test paketi, platformun tüm çekirdek katmanlarını beyaz kutu (white-box) yaklaşımıyla;
iç karar dalları, sınır değerleri, SyntaxError toleransı, sonsuz döngü (timeout) kurtarma,
input() ve 1/0 koruması, çift kanallı (return + capsys stdout) RL test üretimi ve AST mutasyon
skorlaması açısından doğrular.
"""

from __future__ import annotations

import io
import openpyxl
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import MutationRequest, RLCoverageRequest
from app.repositories.humaneval_repository import HumanEvalRepository
from app.services.coverage_service import CoverageService
from app.services.graph_service import GraphService
from app.services.metrics_service import MetricsService
from app.services.mutation_service import MutationService
from app.services.rl_agent_service import ASTSignatureExtractor, RLAgentService
from app.services.sandbox_runner import SandboxRunner, _execute_task_in_worker

client = TestClient(app)


def test_wb01_graph_service_cfg_and_ast_branches() -> None:
    """WB-01: GraphService hem CFG hem AST modunda dallanma ve döngü düğümlerini üretmelidir."""
    code = (
        "def sample(items):\n"
        '    """Docstring atlanmali."""\n'
        "    total = 0\n"
        "    for x in items:\n"
        "        if x > 0:\n"
        "            total += x\n"
        "        else:\n"
        "            total -= 1\n"
        "    return total\n"
    )
    svc = GraphService()
    cfg = svc.build_graph(code, "cfg")
    ast_g = svc.build_graph(code, "ast")

    assert cfg.graph_type == "cfg"
    assert cfg.stats.branch_count >= 2
    assert cfg.stats.cyclomatic_complexity_est >= 3
    assert any(e.edge_type == "loop" for e in cfg.edges)
    assert ast_g.graph_type == "ast"
    assert ast_g.stats.node_count > cfg.stats.node_count


def test_wb02_metrics_service_halstead_and_complexity() -> None:
    """WB-02: MetricsService en az 16 kod metriğini ve fonksiyon karmaşıklık derecesini hesaplamalıdır."""
    code = (
        "def classify(a: int, b: int) -> str:\n"
        "    if a > 10 and b > 10:\n"
        "        return 'high'\n"
        "    elif a == 0 or b == 0:\n"
        "        return 'zero'\n"
        "    return 'normal'\n"
    )
    resp = MetricsService().analyze_code(code)
    assert resp.total_metrics_count >= 16
    keys = {m.key for m in resp.metrics}
    assert {"loc", "max_cc", "mi", "halstead_bugs", "branch_count", "param_count"}.issubset(keys)
    assert len(resp.functions) == 1
    assert resp.functions[0].name == "classify"
    assert resp.functions[0].complexity >= 4


def test_wb03_singleton_repository_and_humaneval_api() -> None:
    """WB-03: HumanEvalRepository Singleton örneğini korumalı ve API üzerinden erişilebilmelidir."""
    r1 = HumanEvalRepository()
    r2 = HumanEvalRepository()
    assert r1 is r2
    assert len(r1.list_all()) >= 10

    res = client.get("/api/story1/humaneval")
    assert res.status_code == 200
    assert len(res.json()) >= 10


def test_wb04_sandbox_infinite_loop_timeout_and_auto_recovery() -> None:
    """WB-04: Sonsuz döngü (while True) timeout ile durdurulmalı ve sonraki çağrı temiz çalışmalıdır."""
    sbx = SandboxRunner(default_timeout_sec=0.35)
    try:
        inf_res, _ = sbx.run_function_call(
            "def spin():\n    while True:\n        pass\n",
            "spin",
            timeout_sec=0.3,
        )
        assert inf_res.ok is False
        assert inf_res.timed_out is True

        # İşçi alt süreci otomatik yeniden başlamalı ve bir sonraki çağrıyı hatasız yürütmeli
        next_res, _ = sbx.run_function_call(
            "def add(a, b):\n    return a + b\n",
            "add",
            args=(7, 8),
        )
        assert next_res.ok is True
        assert next_res.timed_out is False
        assert next_res.return_value_repr == "15"
    finally:
        sbx.close()


def test_wb05_sandbox_input_zerodiv_and_bounded_stdout() -> None:
    """WB-05: input(), 1/0 ZeroDivisionError ve aşırı print() çağrıları çökmeden yönetilmelidir."""
    sbx = SandboxRunner(default_timeout_sec=0.6)
    try:
        inp_res, _ = sbx.run_function_call(
            "def read_add():\n    x = int(input('Gir: '))\n    return x + 10\n",
            "read_add",
        )
        assert inp_res.ok is True
        assert inp_res.return_value_repr == "11"

        div_res, _ = sbx.run_function_call(
            "def boom():\n    return 1 / 0\n",
            "boom",
        )
        assert div_res.ok is False
        assert div_res.exception_type == "ZeroDivisionError"

        flood_res, _ = sbx.run_function_call(
            "def flood():\n    for _ in range(5000):\n        print('A' * 50)\n",
            "flood",
        )
        assert flood_res.ok is True
        assert len(flood_res.stdout_text) <= 65536
    finally:
        sbx.close()


def test_wb06_coverage_service_covered_partial_missed_and_emma_summary() -> None:
    """WB-06: CoverageService covered, partial, missed ve non_executable satırlarını doğru ayırmalıdır."""
    code = (
        "def check_val(x: int) -> str:\n"
        "    if x > 50:\n"
        "        return 'big'\n"
        "    return 'small'\n"
    )
    cov = CoverageService()

    # Sadece x=80 testi: Satır 2 (if x > 50) sadece True dalına girdiği için 'partial' olmalı
    partial_rep = cov.evaluate_code_with_tests(code, "def test_one():\n    assert check_val(80) == 'big'\n")
    status_by_line = {item.lineno: item.status for item in partial_rep.lines}
    assert status_by_line[1] == "non_executable"
    assert status_by_line[2] == "partial"
    assert status_by_line[3] == "covered"
    assert status_by_line[4] == "missed"
    assert partial_rep.branch_cover_rate == 50.0

    # Her iki dalı da kapsayan test paketi: %100 satır ve %100 dal kapsaması
    full_rep = cov.evaluate_code_with_tests(
        code,
        "def test_both():\n    assert check_val(80) == 'big'\n    assert check_val(10) == 'small'\n",
    )
    assert full_rep.line_cover_rate == 100.0
    assert full_rep.branch_cover_rate == 100.0
    assert full_rep.functions[0].line_coverage_pct == 100.0
    assert full_rep.functions[0].branch_coverage_pct == 100.0


def test_wb07_ast_signature_extractor_per_param_constants_and_varargs() -> None:
    """WB-07: ASTSignatureExtractor parametre sabitlerini, *args yapısını ve kombinatorik bayrağını çıkarmalıdır."""
    extractor = ASTSignatureExtractor()
    sig = extractor.extract(
        "def check(age: int, days: int) -> bool:\n"
        "    if age > 65 and days >= 7000:\n"
        "        return True\n"
        "    return False\n"
    )
    assert sig.entry_point == "check"
    assert 65.0 in sig.params[0].bound_numbers
    assert 7000.0 in sig.params[1].bound_numbers
    assert sig.has_return_value is True

    var_sig = extractor.extract("def mean(*numbers: float) -> None:\n    print(sum(numbers))\n")
    assert var_sig.params[0].is_vararg is True
    assert var_sig.has_print_call is True

    comb_sig = extractor.extract("def permutation(seq: list[int]):\n    return permutation(seq[1:])\n")
    assert comb_sig.is_combinatorial is True


def test_wb08_rl_agent_return_oracle_and_optimal_estimation() -> None:
    """WB-08: RLAgentService çok dallı return fonksiyonlarında yüksek kapsama ve tahmin verisi üretmelidir."""
    code = (
        "def student_grade(score: float) -> str:\n"
        "    if score > 100 or score < 0:\n"
        "        return 'invalid'\n"
        "    elif score >= 90:\n"
        "        return 'AA'\n"
        "    elif score >= 70:\n"
        "        return 'BB'\n"
        "    elif score >= 50:\n"
        "        return 'CC'\n"
        "    return 'FF'\n"
    )
    resp = RLAgentService().generate_tests_and_coverage(
        RLCoverageRequest(code=code, episodes=45, steps_per_episode=8, seed=42)
    )
    assert resp.compilation_ok is True
    assert resp.cover_rate == 100.0
    assert resp.branch_cover_rate == 100.0
    assert resp.test_count >= 5
    assert "assert student_grade(" in resp.pytest_suite_code
    assert resp.estimation is not None
    assert resp.estimation.optimal_test_count >= 5
    assert resp.estimation.mccabe_independent_paths >= 5


def test_wb09_rl_agent_stdout_capsys_and_both_oracles() -> None:
    """WB-09: print() kullanan fonksiyonlarda capsys tabanlı çift kanallı pytest testleri üretilmelidir."""
    code = (
        "def status_printer(val: int) -> None:\n"
        "    if val % 2 == 0:\n"
        "        print('EVEN')\n"
        "    else:\n"
        "        print('ODD')\n"
    )
    resp = RLAgentService().generate_tests_and_coverage(
        RLCoverageRequest(code=code, episodes=25, steps_per_episode=6, seed=7)
    )
    assert resp.cover_rate == 100.0
    assert resp.branch_cover_rate == 100.0
    assert "capsys" in resp.pytest_suite_code
    assert "captured.out ==" in resp.pytest_suite_code
    assert all(tc.oracle_type == "stdout" for tc in resp.test_cases)


def test_wb10_excel_dataset_row50_syntax_error_and_print_functions() -> None:
    """WB-10: 67_Phython_Code_Small_DataSet.xlsx içindeki 50. satır SyntaxError çökmeden yakalanmalıdır."""
    wb = openpyxl.load_workbook("67_Phython_Code_Small_DataSet.xlsx", read_only=True)
    rows = [r[0] for r in wb.active.iter_rows(values_only=True) if r and r[0]]
    assert len(rows) == 67

    svc = RLAgentService()
    # 50. satır (indeks 49): bozuk lower_case fonksiyonu
    broken_resp = svc.generate_tests_and_coverage(RLCoverageRequest(code=rows[49], episodes=10))
    assert broken_resp.compilation_ok is False
    assert broken_resp.syntax_error is not None

    # 3. satır (indeks 2): body_mass_index (None dönüp print kullanan fonksiyon)
    bmi_resp = svc.generate_tests_and_coverage(RLCoverageRequest(code=rows[2], episodes=45))
    assert bmi_resp.compilation_ok is True
    assert bmi_resp.cover_rate == 100.0
    assert "capsys" in bmi_resp.pytest_suite_code


def test_wb11_mutation_service_killed_vs_survived_and_compilation_rate() -> None:
    """WB-11: Güçlü test paketi yüksek Mutation Score, zayıf test paketi Survived mutant üretmelidir."""
    code = (
        "def bonus(salary: int, kids: int) -> int:\n"
        "    if kids >= 3:\n"
        "        return salary + 300\n"
        "    return salary + 100\n"
    )
    mut_svc = MutationService()

    weak_test = "def test_weak():\n    bonus(1000, 1)\n"  # Hiç assert yok -> mutantlar yaşamalı!
    weak_res = mut_svc.analyze(MutationRequest(code=code, test_code=weak_test, max_mutants=15))
    assert weak_res.compilation_rate == 100.0
    assert weak_res.survived_mutants > 0
    assert weak_res.mutation_score < 50.0

    strong_test = (
        "def test_high():\n    assert bonus(1000, 3) == 1300\n\n"
        "def test_low():\n    assert bonus(1000, 2) == 1100\n"
    )
    strong_res = mut_svc.analyze(MutationRequest(code=code, test_code=strong_test, max_mutants=15))
    assert strong_res.compilation_rate == 100.0
    assert strong_res.mutation_score >= 90.0
    assert strong_res.killed_mutants >= 1


def test_wb12_mutation_partial_broken_tests_compilation_rate() -> None:
    """WB-12: Yarısı hatalı olan test paketinde Compilation Rate (%) doğru oranlanmalıdır."""
    code = "def double(x: int) -> int:\n    return x * 2\n"
    mixed_tests = (
        "def test_ok():\n    assert double(4) == 8\n\n"
        "def test_bad():\n    assert undefined_symbol_xyz(4) == 8\n"
    )
    res = MutationService().analyze(MutationRequest(code=code, test_code=mixed_tests, max_mutants=10))
    assert res.total_tests_count == 2
    assert res.compiled_tests_count == 1
    assert res.compilation_rate == 50.0


def test_wb13_api_endpoints_story1_story2_story3_story5_end_to_end() -> None:
    """WB-13: FastAPI US-1, US-2, US-3/4 ve US-5 uç noktaları uçtan uca uyumlu çalışmalıdır."""
    code = (
        "def abs_diff(a: int, b: int) -> int:\n"
        "    if a >= b:\n"
        "        return a - b\n"
        "    return b - a\n"
    )
    assert client.post("/api/story1/graph", json={"code": code, "graph_type": "cfg"}).status_code == 200
    assert client.post("/api/story2/metrics", json={"code": code}).status_code == 200

    rl_r = client.post("/api/story3/generate-rl", json={"code": code, "episodes": 25})
    assert rl_r.status_code == 200
    suite = rl_r.json()["pytest_suite_code"]
    assert rl_r.json()["cover_rate"] == 100.0

    man_r = client.post("/api/story3/evaluate-manual", json={"code": code, "test_code": suite})
    assert man_r.status_code == 200
    assert man_r.json()["line_cover_rate"] == 100.0

    mut_r = client.post("/api/story5/analyze", json={"code": code, "test_code": suite})
    assert mut_r.status_code == 200
    # abs_diff içinde 'a >= b' -> 'a > b' eşdeğer (equivalent) mutant olduğundan 3/4 = %75 skor beklenir
    assert mut_r.json()["mutation_score"] >= 75.0


def test_wb14_acceptance_stress_shield_no_crash_on_hostile_inputs() -> None:
    """WB-14 [ORT-3]: Boş girdi, SyntaxError, while True, input() ve 1/0 API'yi asla çökertmemelidir."""
    hostile_snippets = [
        "   ",
        "def syntax_err(:\n    pass",
        "def inf_loop(x: int) -> int:\n    while True:\n        x += 1\n",
        "def ask_user() -> str:\n    return input('Name: ')\n",
        "def div_zero(x: int) -> float:\n    return x / 0\n",
    ]
    for snippet in hostile_snippets:
        r3 = client.post(
            "/api/story3/generate-rl",
            json={"code": snippet, "episodes": 5, "steps_per_episode": 2, "timeout_sec": 0.25},
        )
        assert r3.status_code in (200, 400)

        r_man = client.post(
            "/api/story3/evaluate-manual",
            json={"code": snippet, "test_code": "def test_x():\n    pass\n", "timeout_sec": 0.25},
        )
        assert r_man.status_code in (200, 400)

        r5 = client.post(
            "/api/story5/analyze",
            json={"code": snippet, "max_mutants": 5, "timeout_sec": 0.25},
        )
        assert r5.status_code in (200, 400)


def test_wb15_worker_internal_instrumentation_and_string_list_rl() -> None:
    """WB-15: Alt süreç içi AST dal/mesafe enstrümantasyonu ve string/liste RL dalları doğrulanmalıdır."""
    code = (
        "def analyze_items(words, flag=True):\n"
        "    out = []\n"
        "    for w in words:\n"
        "        tag = 'LONG' if len(w) >= 4 else 'SHORT'\n"
        "        if flag and w != '':\n"
        "            out.append(w.upper() + ':' + tag)\n"
        "    print('COUNT', len(out))\n"
        "    return out\n"
    )
    res_call = _execute_task_in_worker(
        {
            "mode": "call_function",
            "code": code,
            "entry_point": "analyze_items",
            "args": (["elma", "su"], True),
        }
    )
    assert res_call["ok"] is True
    assert "COUNT 2" in res_call["stdout_text"]
    assert len(res_call["executed_branches"]) >= 4

    res_tests = _execute_task_in_worker(
        {
            "mode": "run_tests",
            "code": code,
            "test_code": (
                "def test_a(capsys):\n"
                "    r = analyze_items(['test'], True)\n"
                "    assert r == ['TEST:LONG']\n"
                "    assert 'COUNT 1' in capsys.readouterr().out\n"
            ),
        }
    )
    assert res_tests["ok"] is True
    assert res_tests["tests_passed"] == 1

    # Hem return hem print içeren (oracle_type='both') fonksiyon üzerinde RL üretimi
    rl_resp = RLAgentService().generate_tests_and_coverage(
        RLCoverageRequest(code=code, episodes=25, steps_per_episode=6, seed=11)
    )
    assert rl_resp.compilation_ok is True
    assert rl_resp.cover_rate == 100.0
    assert any(tc.oracle_type == "both" for tc in rl_resp.test_cases)


def test_wb16_type_guard_cross_type_probe_on_excel_row48_length() -> None:
    """WB-16: type(_str) is str savunma dalı içeren 48. satır length fonksiyonu %100 kapsanmalıdır."""
    wb = openpyxl.load_workbook("67_Phython_Code_Small_DataSet.xlsx", read_only=True)
    rows = [r[0] for r in wb.active.iter_rows(values_only=True) if r and r[0]]
    length_code = rows[47]

    resp = RLAgentService().generate_tests_and_coverage(
        RLCoverageRequest(code=length_code, episodes=30, steps_per_episode=6, seed=42)
    )
    assert resp.compilation_ok is True
    assert resp.cover_rate == 100.0
    assert resp.branch_cover_rate == 100.0


def test_wb17_equivalent_mutant_hint_detection() -> None:
    """WB-17: abs_diff fonksiyonundaki 'a >= b' -> 'a > b' yaşayan sınır mutantı eşdeğer ipucu almalıdır."""
    code = (
        "def abs_diff(a: int, b: int) -> int:\n"
        "    if a >= b:\n"
        "        return a - b\n"
        "    return b - a\n"
    )
    tests = (
        "def test_1():\n    assert abs_diff(10, 4) == 6\n\n"
        "def test_2():\n    assert abs_diff(4, 10) == 6\n\n"
        "def test_3():\n    assert abs_diff(5, 5) == 0\n"
    )
    mut_res = MutationService().analyze(MutationRequest(code=code, test_code=tests))
    assert mut_res.equivalent_mutant_hints >= 1
    assert any(m.is_equivalent_hint and m.status == "survived" for m in mut_res.mutants)


def test_wb18_export_standalone_pytest_endpoint_and_lifespan() -> None:
    """WB-18: /api/story3/export-pytest indirilebilir bağımsız .py üretmeli ve lifespan temiz kapanmalıdır."""
    code = "def cube(n: int) -> int:\n    return n * n * n\n"
    with TestClient(app) as scoped_client:
        res = scoped_client.post("/api/story3/export-pytest", json={"code": code, "episodes": 10})
        assert res.status_code == 200
        assert "def cube(" in res.text
        assert "def test_cube_rl_" in res.text
        assert "test_cube_rl.py" in res.headers.get("content-disposition", "")


def test_wb19_malformed_jsonl_upload_shield() -> None:
    """WB-19: Bozuk, liste/sayı içeren, boş veya geçersiz tipli JSONL yüklemeleri 500 yerine 400 dönmelidir."""
    malformed_payloads = [
        b"",
        b"   \n\n  ",
        b"{bozuk_json",
        b"[1, 2, 3]\n",
        b"12345\n",
        b"null\n",
        b'{"aciklama": "kod_ve_task_id_yok"}\n',
        b'{"task_id": "X/1", "prompt": 999}\n',
        b"\xff\xfe\x00\x01binary_garbage",
    ]
    for idx, payload in enumerate(malformed_payloads):
        r1 = client.post(
            "/api/story1/humaneval/upload",
            files={"file": (f"bad_{idx}.jsonl", payload, "application/json")},
        )
        assert r1.status_code == 400, f"story1 upload idx={idx} status={r1.status_code}"

        r6 = client.post(
            "/api/story6/upload",
            data={"dataset_name": "CustomBadCheck"},
            files={"file": (f"bad_{idx}.jsonl", payload, "application/json")},
        )
        assert r6.status_code == 400, f"story6 upload idx={idx} status={r6.status_code}"

    # HumanEval özelinde task_id zorunluluğu kontrolü
    r_missing_tid = client.post(
        "/api/story1/humaneval/upload",
        files={"file": ("no_tid.jsonl", b'{"prompt": "def f(): pass"}\n', "application/json")},
    )
    assert r_missing_tid.status_code == 400


def test_wb20_malformed_and_valid_xlsx_upload_shield() -> None:
    """WB-20: Bozuk/boş .xlsx yüklemeleri 400 dönmeli, geçerli .xlsx US-6'ya hatasız yüklenmelidir."""
    # Story1 üzerinde .xlsx uzantılı dosya 400 ile reddedilmeli
    r_s1_xlsx = client.post(
        "/api/story1/humaneval/upload",
        files={"file": ("broken.xlsx", b"not_a_zip_xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_s1_xlsx.status_code == 400

    # Story6 üzerinde bozuk zip/xlsx ve boş çalışma sayfası 400 ile reddedilmeli
    for bad_bytes in (b"", b"PK\x03\x04corrupted_zip_stream", b"plain text pretending to be xlsx"):
        r_bad = client.post(
            "/api/story6/upload",
            data={"dataset_name": "CustomXlsxTest"},
            files={"file": ("corrupt.xlsx", bad_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_bad.status_code == 400

    empty_wb = openpyxl.Workbook()
    empty_buf = io.BytesIO()
    empty_wb.save(empty_buf)
    r_empty = client.post(
        "/api/story6/upload",
        data={"dataset_name": "CustomXlsxTest"},
        files={"file": ("empty.xlsx", empty_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_empty.status_code == 400

    # Geçerli .xlsx yüklemesi 200 dönmeli
    valid_wb = openpyxl.Workbook()
    ws = valid_wb.active
    ws.append(["def double_val(x: int) -> int:\n    return x * 2\n"])
    valid_buf = io.BytesIO()
    valid_wb.save(valid_buf)
    r_ok = client.post(
        "/api/story6/upload",
        data={"dataset_name": "CustomXlsxValid"},
        files={"file": ("valid.xlsx", valid_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["loaded"] == 1


def test_wb21_dataset_repository_and_story1_call_graph() -> None:
    """WB-21: DatasetRepository tekil Small67 anahtarları, /datasets uçları ve Call Graph."""
    from app.repositories.dataset_repository import DatasetRepository

    repo = DatasetRepository()
    p51 = repo.get_by_id("67_Phython_Code_Small", "Small67/51")
    p52 = repo.get_by_id("67_Phython_Code_Small", "Small67/52")
    assert p51 is not None and p52 is not None
    assert p51.entry_point == "count_character" and p52.entry_point == "count_character"

    r_ds = client.get("/api/story1/datasets")
    assert r_ds.status_code == 200 and len(r_ds.json()) >= 4

    r_items = client.get("/api/story1/datasets/TestGenEvalLite")
    assert r_items.status_code == 200 and len(r_items.json()) >= 4
    assert client.get("/api/story1/datasets/OlmayanSet").status_code == 404

    call_code = (
        "def helper(x):\n"
        "    return len(str(x))\n\n"
        "def rec(n):\n"
        "    if n <= 0:\n"
        "        return helper(n)\n"
        "    return rec(n - 1)\n\n"
        "val = rec(2)\n"
    )
    r_call = client.post("/api/story1/graph", json={"code": call_code, "graph_type": "call"})
    assert r_call.status_code == 200
    assert r_call.json()["stats"]["node_count"] >= 3


def test_wb22_rl_dict_subscript_and_in_is_rvr_mutants() -> None:
    """WB-22: RL dict/subscript tip çıkarımı ve in/is/RVR mutasyon operatörleri."""
    dict_code = (
        "def check_keys(d):\n"
        "    if len(d.keys()) == 0:\n"
        "        return False\n"
        "    return True\n"
    )
    sub_code = (
        "def span_len(iv):\n"
        "    return iv[1] - iv[0]\n"
    )
    rl = RLAgentService()
    r_dict = rl.generate_tests_and_coverage(RLCoverageRequest(code=dict_code, episodes=15, profile="fast_batch"))
    r_sub = rl.generate_tests_and_coverage(RLCoverageRequest(code=sub_code, episodes=15, profile="fast_batch"))
    assert r_dict.compilation_ok and r_dict.cover_rate >= 90.0
    assert r_sub.compilation_ok and r_sub.cover_rate >= 90.0

    mut = MutationService()
    in_is_code = (
        "def has_item(items: list[int], target: int) -> bool:\n"
        "    if target is None:\n"
        "        return False\n"
        "    return target in items\n"
    )
    m_in = mut.analyze(MutationRequest(code=in_is_code, max_mutants=10, profile="fast_batch"))
    assert m_in.compilation_ok and m_in.total_mutants >= 2

    simple_ret = "def str_len(s: str) -> int:\n    return len(s)\n"
    m_rvr = mut.analyze(MutationRequest(code=simple_ret, max_mutants=5))
    assert m_rvr.compilation_ok and m_rvr.total_mutants >= 1
    assert any(m.operator == "RVR" for m in m_rvr.mutants)


def test_wb23_story6_batch_sync_async_and_exports() -> None:
    """WB-23: US-6 senkron/asenkron toplu test ve CSV/JSON/HTML dışa aktarma uçları."""
    import time

    assert client.get("/api/story6/datasets").status_code == 200
    assert client.post("/api/story6/run-batch", json={"datasets": []}).status_code == 400
    assert client.post("/api/story6/run-batch-async", json={"datasets": []}).status_code == 400
    assert client.get("/api/story6/jobs/olmayan_id").status_code == 404
    assert client.get("/api/story6/export/olmayan_id?format=csv").status_code == 404
    assert client.get("/api/story6/export/olmayan_id?format=json").status_code == 404
    assert client.get("/api/story6/export/olmayan_id?format=html").status_code == 404

    r_sync = client.post(
        "/api/story6/run-batch",
        json={"datasets": ["TestGenEvalLite"], "limit_per_dataset": 1, "profile": "fast_batch"},
    )
    assert r_sync.status_code == 200
    bid = r_sync.json()["batch_id"]
    assert client.get(f"/api/story6/export/{bid}?format=csv").status_code == 200
    assert client.get(f"/api/story6/export/{bid}?format=json").status_code == 200
    assert "text/html" in client.get(f"/api/story6/export/{bid}?format=html").headers["content-type"]

    r_async = client.post(
        "/api/story6/run-batch-async",
        json={"datasets": ["TestGenEvalLite"], "limit_per_dataset": 1, "include_mutation": False},
    )
    assert r_async.status_code == 200
    jid = r_async.json()["job_id"]
    for _ in range(40):
        st = client.get(f"/api/story6/jobs/{jid}").json()
        if st["status"] == "completed":
            break
        time.sleep(0.15)
    assert st["status"] == "completed" and st["result"] is not None


def test_wb24_mutation_salvage_bare_assert_and_timeout() -> None:
    """WB-24: Mutasyon motoru bozuk test bloğu ayıklama, bare assert ve timeout mutantı yakalamalıdır."""
    mut = MutationService()
    src = "def inc(x: int) -> int:\n    return x + 1\n"

    # 1. SyntaxError içeren blok + geçerli blok ayıklaması (_salvage_test_blocks)
    broken_suite = (
        "def test_ok():\n"
        "    assert inc(2) == 3\n\n"
        "def test_syntax_err(:\n"
        "    assert inc(1) == 2\n"
    )
    r_salvage = mut.analyze(MutationRequest(code=src, test_code=broken_suite, max_mutants=5))
    assert r_salvage.compilation_ok and r_salvage.compilation_rate == 50.0
    assert r_salvage.compiled_tests_count == 1 and r_salvage.total_tests_count == 2

    # 2. def test_ içermeyen çıplak assert testi
    r_bare = mut.analyze(MutationRequest(code=src, test_code="assert inc(4) == 5\n", max_mutants=5))
    assert r_bare.compilation_ok and r_bare.compilation_rate == 100.0

    # 3. Döngü adımının mutasyonu ile timeout yakalama
    loop_src = (
        "def count_to(n: int) -> int:\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        i += 1\n"
        "    return i\n"
    )
    r_to = mut.analyze(
        MutationRequest(
            code=loop_src,
            test_code="def test_loop():\n    assert count_to(3) == 3\n",
            max_mutants=10,
            timeout_sec=0.25,
        )
    )
    assert r_to.compilation_ok and r_to.total_mutants >= 2
    assert r_to.timeout_mutants >= 1 or r_to.killed_mutants >= 1


def test_wb25_router_syntax_guards_and_sandbox_edges() -> None:
    """WB-25: Router 400 hata korumaları ve SandboxRunner uç durumları."""
    bad_code = "def broken(:\n    pass\n"
    assert client.post("/api/story1/graph", json={"code": bad_code, "graph_type": "cfg"}).status_code == 400
    assert client.post("/api/story2/metrics", json={"code": bad_code}).status_code == 400
    assert client.post("/api/story3/export-pytest", json={"code": bad_code}).status_code == 400

    # Story1 & Story2 boş kod 422 doğrulaması
    assert client.post("/api/story1/graph", json={"code": "", "graph_type": "cfg"}).status_code == 422
    assert client.post("/api/story2/metrics", json={"code": ""}).status_code == 422

    # SandboxRunner doğrudan SyntaxError ve RuntimeError aday koşumu
    sb = SandboxRunner.get_shared()
    res_syn, _ = sb.run_function_call(bad_code, "broken", ())
    assert not res_syn.ok and res_syn.syntax_error is not None

    res_rt, _ = sb.run_function_call("def boom(x):\n    raise ValueError('patladi')\n", "boom", (1,))
    assert not res_rt.ok and res_rt.exception_type == "ValueError"


def test_wb26_sandbox_worker_operators_and_branch_distances() -> None:
    """WB-26: _execute_task_in_worker içindeki tüm karşılaştırma operatörleri ve dal mesafeleri."""
    code = (
        "def all_ops(a, b, items, text_a, text_b):\n"
        "    if a == b:\n"
        "        pass\n"
        "    if a != 99:\n"
        "        pass\n"
        "    if a < 10:\n"
        "        pass\n"
        "    if a <= 10:\n"
        "        pass\n"
        "    if a > -5:\n"
        "        pass\n"
        "    if a >= -5:\n"
        "        pass\n"
        "    if a in items:\n"
        "        pass\n"
        "    if 999 not in items:\n"
        "        pass\n"
        "    if a is not None:\n"
        "        pass\n"
        "    if a is None:\n"
        "        pass\n"
        "    if text_a == text_b:\n"
        "        return True\n"
        "    if (a > 0) == True:\n"
        "        return False\n"
        "    return False\n"
    )
    res = _execute_task_in_worker({
        "mode": "call_function",
        "code": code,
        "entry_point": "all_ops",
        "args": [3, 4, [1, 2, 3], "abc", "ab"],
    })
    assert res["ok"] is True
    assert len(res["executed_branches"]) >= 8

    # NaN / inf dal mesafesi ve test_code içinde syntax/assertion hatası yolları
    nan_res = _execute_task_in_worker({
        "mode": "call_function",
        "code": "def cmp_nan(x):\n    if x < 1.0:\n        return True\n    return False\n",
        "entry_point": "cmp_nan",
        "args": [float("nan")],
    })
    assert nan_res["ok"] is True

    bad_test_res = _execute_task_in_worker({
        "mode": "run_tests",
        "code": "def f(x):\n    return x\n",
        "test_code": "def test_fail():\n    assert f(1) == 2\n",
    })
    assert bad_test_res["ok"] is False


def test_wb27_rl_synthesizer_float_bool_modulo_and_list_str() -> None:
    """WB-27: RLInputSynthesizer float, bool, list[str], list[float] ve modulo sabitleri."""
    code = (
        "from typing import List\n\n"
        "def classify(x: float, flag: bool, words: List[str], vals: List[float]) -> str:\n"
        "    if not isinstance(x, (int, float)):\n"
        "        return 'bad_type'\n"
        "    if flag and int(x) % 15 == 0:\n"
        "        return 'fizzbuzz'\n"
        "    if len(words) > 0 and len(vals) > 0 and x < 0.5:\n"
        "        return words[0]\n"
        "    return 'other'\n"
    )
    rl = RLAgentService()
    resp = rl.generate_tests_and_coverage(
        RLCoverageRequest(code=code, episodes=25, steps_per_episode=8, profile="standard")
    )
    assert resp.compilation_ok and resp.cover_rate >= 70.0 and resp.test_count >= 2


def test_wb28_sandbox_worker_inprocess_edge_paths() -> None:
    """WB-28: _execute_task_in_worker doğrudan çağrı ile input, SyntaxError, top-level hata ve test modları."""
    # 1. input() ve print() ile _safe_input_factory & _BoundedStringIO
    r_in = _execute_task_in_worker({
        "mode": "call_function",
        "code": "def ask_name():\n    v = input('isim?')\n    print('selam', v)\n    return v\n",
        "entry_point": "ask_name",
        "args": (),
    })
    assert r_in["ok"] is True and "selam" in r_in["stdout_text"]

    # 2. Kaynak kodda SyntaxError
    r_syn = _execute_task_in_worker({
        "mode": "call_function",
        "code": "def bozuk(:\n    pass\n",
        "entry_point": "bozuk",
        "args": (),
    })
    assert r_syn["ok"] is False and r_syn["syntax_error"] is not None

    # 3. Top-level çalışma zamanı hatası (exec sırasında)
    r_top = _execute_task_in_worker({
        "mode": "call_function",
        "code": "x = 1 / 0\ndef f():\n    return 1\n",
        "entry_point": "f",
        "args": (),
    })
    assert r_top["ok"] is False and r_top["exception_type"] == "ZeroDivisionError"

    # 4. Olmayan entry_point
    r_missing = _execute_task_in_worker({
        "mode": "call_function",
        "code": "def f():\n    return 1\n",
        "entry_point": "olmayan_fn",
        "args": (),
    })
    assert r_missing["ok"] is False

    # 5. run_tests: test_code içinde SyntaxError ve bare assert
    r_tsyn = _execute_task_in_worker({
        "mode": "run_tests",
        "code": "def f(x):\n    return x + 1\n",
        "test_code": "def test_bad(:\n    pass\n",
    })
    assert r_tsyn["ok"] is False and r_tsyn["syntax_error"] is not None

    r_tbare = _execute_task_in_worker({
        "mode": "run_tests",
        "code": "def f(x):\n    return x + 1\n",
        "test_code": "assert f(2) == 3\n",
    })
    assert r_tbare["ok"] is True









# ============================================================================
# WB-29..WB-35: Gerçek test dosyası biçimleri, çok hedefli RL, Compilation Rate
# tanımı ve TestGenEvalLite kalibrasyonu
# ============================================================================

_CALC_SRC = "def add(a, b):\n    if a > b:\n        return a - b\n    return a + b\n"


def test_wb21_manual_tests_with_user_module_imports() -> None:
    """WB-29: Test dosyasındaki kullanıcı modülü import'ları kaynak koda bağlanmalıdır."""
    test_code = (
        "from hesap import add\n"
        "import hesap as h\n"
        "import paket.modul\n\n"
        "def test_from_import():\n    assert add(3, 2) == 1\n\n"
        "def test_module_alias():\n    assert h.add(1, 2) == 3\n\n"
        "def test_dotted_module():\n    assert paket.modul.add(1, 2) == 3\n"
    )
    rep = CoverageService().evaluate_code_with_tests(_CALC_SRC, test_code)
    assert rep.line_cover_rate == 100.0 and rep.branch_cover_rate == 100.0
    assert (rep.tests_run, rep.tests_passed, rep.tests_compile_errors) == (3, 3, 0)
    assert any("hesap" in w for w in rep.warnings)


def test_wb22_manual_unittest_testcase_setup_skip_and_assert_raises() -> None:
    """WB-30: unittest.TestCase sınıfları setUp/skip/assertRaises ile çalıştırılmalıdır."""
    test_code = (
        "import unittest\nfrom calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def setUp(self):\n        self.big = 5\n"
        "    def test_sub(self):\n        self.assertEqual(add(self.big, 2), 3)\n"
        "    def test_sum(self):\n        self.assertEqual(add(1, 2), 3)\n"
        "    def test_type_error(self):\n"
        "        with self.assertRaises(TypeError):\n            add('a', 1)\n"
        "    def test_wrong(self):\n        self.assertEqual(add(1, 2), 99)\n"
        "    @unittest.skip('atla')\n    def test_skipped(self):\n        self.fail()\n\n"
        "if __name__ == '__main__':\n    unittest.main()\n"
    )
    rep = CoverageService().evaluate_code_with_tests(_CALC_SRC, test_code)
    statuses = {t.name: t.status for t in rep.test_results}
    assert statuses["AddTests::test_sub"] == "passed"
    assert statuses["AddTests::test_wrong"] == "failed"
    assert statuses["AddTests::test_skipped"] == "skipped"
    assert (rep.tests_run, rep.tests_passed, rep.tests_failed, rep.tests_skipped) == (4, 3, 1, 1)
    assert rep.line_cover_rate == 100.0


def test_wb23_manual_pytest_parametrize_fixtures_classes_and_plain_asserts() -> None:
    """WB-31: parametrize, fixture (yield dahil), Test* sınıfı, pytest.raises ve düz assert betiği."""
    test_code = (
        "import pytest\n\n"
        "@pytest.fixture\ndef base():\n    return 10\n\n"
        "@pytest.fixture\ndef bigger(base):\n    yield base + 1\n\n"
        "class TestAdd:\n"
        "    def test_fixture(self, bigger):\n        assert add(bigger, 2) == 9\n"
        "    @pytest.mark.parametrize('a,b,exp', [(1, 2, 3), (5, 2, 3), pytest.param(0, 0, 0)])\n"
        "    def test_table(self, a, b, exp):\n        assert add(a, b) == exp\n\n"
        "@pytest.mark.parametrize('a', [1, 2])\n@pytest.mark.parametrize('b', [3])\n"
        "def test_cross(a, b):\n    assert add(a, b) == a + b\n\n"
        "def test_raises_and_capsys(capsys, tmp_path, monkeypatch):\n"
        "    with pytest.raises(TypeError):\n        add('a', 1)\n"
        "    print('ok')\n    assert capsys.readouterr().out == 'ok\\n'\n"
        "    assert tmp_path.exists()\n\n"
        "@pytest.mark.xfail\ndef test_expected_failure():\n    assert add(1, 2) == 0\n"
    )
    rep = CoverageService().evaluate_code_with_tests(_CALC_SRC, test_code)
    assert rep.tests_run == 8 and rep.tests_passed == 8, [(t.name, t.status, t.message) for t in rep.test_results]
    assert "TestAdd::test_table[2]" in {t.name for t in rep.test_results}

    plain = CoverageService().evaluate_code_with_tests(_CALC_SRC, "assert add(1, 2) == 3\nassert add(5, 2) == 3\n")
    assert plain.tests_run == 1 and plain.tests_passed == 1 and plain.line_cover_rate == 100.0

    no_tests = CoverageService().evaluate_code_with_tests(_CALC_SRC, "x = 1\n")
    assert no_tests.tests_run == 0
    assert any("çalıştırılabilir test bulunamadı" in w for w in no_tests.warnings)


def test_wb24_compilation_rate_separates_compile_errors_from_failing_tests() -> None:
    """WB-32: Assertion'ı kalan test derlenmiş sayılır; NameError / sözdizimi hatası derlenmemiş sayılır."""
    svc = MutationService()

    failing = svc.analyze(MutationRequest(code=_CALC_SRC, test_code="def test_a():\n    assert add(1, 2) == 999\n"))
    assert failing.compilation_rate == 100.0 and failing.test_pass_rate == 0.0
    assert failing.total_mutants == 0 and failing.note and "geçmedi" in failing.note

    mixed = svc.analyze(
        MutationRequest(
            code=_CALC_SRC,
            test_code=(
                "def test_ok():\n    assert add(1, 2) == 3\n\n"
                "def test_fails():\n    assert add(5, 2) == 999\n\n"
                "def test_undefined():\n    assert yok_boyle_fonksiyon(1) == 1\n"
            ),
        )
    )
    assert (mixed.total_tests_count, mixed.compiled_tests_count, mixed.passed_tests_count) == (3, 2, 1)
    assert mixed.compilation_rate == 66.67 and mixed.test_pass_rate == 33.33
    assert mixed.total_mutants > 0  # mutasyon yalnızca geçen testle koşar

    broken = svc.analyze(
        MutationRequest(code=_CALC_SRC, test_code="def test_ok():\n    assert add(1, 2) == 3\n\ndef test_bad(:\n    pass\n")
    )
    assert (broken.total_tests_count, broken.compiled_tests_count) == (2, 1)
    assert broken.compilation_rate == 50.0

    unit = svc.analyze(
        MutationRequest(
            code=_CALC_SRC,
            test_code=(
                "import unittest\nfrom m import add\n\nclass T(unittest.TestCase):\n"
                "    def test_a(self):\n        self.assertEqual(add(3, 2), 1)\n"
                "    def test_b(self):\n        self.assertEqual(add(1, 2), 3)\n"
            ),
        )
    )
    assert unit.compilation_rate == 100.0 and unit.killed_mutants >= 1


def test_wb25_rl_multi_function_and_class_method_targets() -> None:
    """WB-33: Entry point verilmezse tüm fonksiyonlar ve sınıf metotları (ctor argümanlarıyla) test edilir."""
    rl = RLAgentService()
    two = (
        "def helper(a):\n    if a > 10:\n        return a * 2\n    return a\n\n"
        "def main_fn(a, b):\n    if helper(a) > b:\n        return 'x'\n    return 'y'\n"
    )
    resp = rl.generate_tests_and_coverage(RLCoverageRequest(code=two, episodes=30))
    assert resp.tested_targets == ["helper", "main_fn"]
    assert resp.cover_rate == 100.0 and resp.branch_cover_rate == 100.0
    assert {tc.target for tc in resp.test_cases} == {"helper", "main_fn"}

    single = rl.generate_tests_and_coverage(RLCoverageRequest(code=two, entry_point="helper", episodes=20))
    assert single.tested_targets == ["helper"] and single.cover_rate < 100.0

    missing = rl.generate_tests_and_coverage(RLCoverageRequest(code=two, entry_point="yok", episodes=20))
    assert missing.tested_targets == ["helper", "main_fn"] and any("bulunamadı" in w for w in missing.warnings)

    cls_code = (
        "class Stack:\n"
        "    def __init__(self, cap):\n        self.items = []\n        self.cap = cap\n"
        "    def push(self, x):\n"
        "        if len(self.items) >= self.cap:\n            return -1\n"
        "        self.items.append(x)\n        return len(self.items)\n"
        "    def is_empty(self):\n        return len(self.items) == 0\n"
        "    @staticmethod\n    def twice(n):\n"
        "        if n < 0:\n            raise ValueError('neg')\n        return n * 2\n"
    )
    cls_resp = rl.generate_tests_and_coverage(RLCoverageRequest(code=cls_code, episodes=45))
    assert cls_resp.tested_targets == ["Stack.push", "Stack.is_empty", "Stack.twice"]
    assert cls_resp.cover_rate == 100.0 and cls_resp.test_count >= 4
    assert ").push(" in cls_resp.pytest_suite_code and "Stack.twice(" in cls_resp.pytest_suite_code
    assert "pytest.raises(ValueError)" in cls_resp.pytest_suite_code
    # Üretilen paket yeniden koşturulduğunda tüm testler geçmeli
    assert cls_resp.coverage_report.tests_passed == cls_resp.coverage_report.tests_run == cls_resp.test_count


def test_wb26_rl_no_test_warning_and_opaque_return_smoke_oracle() -> None:
    """WB-34: Test üretilemeyen kodda uyarı verilir; repr'ı kurulamayan dönüşlerde hatalı assert üretilmez."""
    rl = RLAgentService()
    rec = rl.generate_tests_and_coverage(RLCoverageRequest(code="def f(n):\n    return f(n + 1)\n", episodes=8))
    assert rec.test_count == 0 and any("test üretilemedi" in w for w in rec.warnings)

    obj_code = (
        "class P:\n    def __init__(self, x):\n        self.x = x\n\n"
        "def make(x):\n    if x > 3:\n        return P(x)\n    return None\n"
    )
    obj = rl.generate_tests_and_coverage(RLCoverageRequest(code=obj_code, entry_point="make", episodes=25))
    assert "assert result is not None" in obj.pytest_suite_code
    assert obj.coverage_report.tests_failed == 0 and obj.coverage_report.tests_passed == obj.test_count


def test_wb27_us6_calibration_on_lite_only_and_real_dataset_provenance() -> None:
    """WB-35: Ödül ağırlıkları yalnızca TestGenEvalLite üzerinde seçilir ve RL ödülünü gerçekten etkiler."""
    from app.repositories.dataset_repository import DatasetRepository

    repo = DatasetRepository()
    lite_ids = {p.task_id for p in repo.list_problems("TestGenEvalLite")}
    full_ids = {p.task_id for p in repo.list_problems("TestGenEval")}
    assert len(lite_ids) >= 20 and len(full_ids) >= 50
    assert all("::" in tid and "__" in tid for tid in lite_ids | full_ids)  # gerçek SWE-bench instance kimlikleri
    lite_src = {p.full_code for p in repo.list_problems("TestGenEvalLite")}
    assert not lite_src & {p.full_code for p in repo.list_problems("TestGenEval")}  # veri sızıntısı yok

    res = client.post(
        "/api/story6/run-batch",
        json={"datasets": ["TestGenEvalLite", "TestGenEval"], "limit_per_dataset": 2, "include_mutation": False},
    )
    assert res.status_code == 200
    body = res.json()
    cal = body["calibration_params"]
    assert cal["calibrated"] is True and cal["calibration_dataset"] == "TestGenEvalLite"
    trials = body["calibration_trials"]
    assert len(trials) >= 5 and sum(1 for t in trials if t["selected"]) == 1
    chosen = next(t for t in trials if t["selected"])
    assert cal["reward_coverage_weight"] == chosen["reward_coverage_weight"]
    assert [s["dataset"] for s in body["summaries"]] == ["TestGenEvalLite", "TestGenEval"]
    assert "test_compilation_rate" in body["results"][0]

    skipped = client.post(
        "/api/story6/run-batch",
        json={"datasets": ["HumanEval"], "limit_per_dataset": 1, "include_mutation": False},
    ).json()
    assert skipped["calibration_params"]["calibrated"] is False and skipped["calibration_trials"] == []

    # Ağırlıklar ödül fonksiyonuna gerçekten giriyor: aynı tohumla farklı ağırlık -> farklı bölüm ödülü
    code = "def grade(s):\n    if s > 90:\n        return 'A'\n    if s > 50:\n        return 'B'\n    return 'C'\n"
    rl = RLAgentService()
    base = rl.generate_tests_and_coverage(RLCoverageRequest(code=code, episodes=10))
    heavy = rl.generate_tests_and_coverage(RLCoverageRequest(code=code, episodes=10, reward_coverage_weight=3.0))
    assert base.episode_history[0].total_reward != heavy.episode_history[0].total_reward


# ============================================================================
# WB-36..WB-37: Sandbox test çalıştırıcısının süreç içi (in-process) kapsamı
# ============================================================================

_WB36_SOURCE = (
    "class Hesap:\n"
    "    def __init__(self, bakiye):\n"
    "        self.bakiye = bakiye\n"
    "    def cek(self, tutar):\n"
    "        if tutar <= 0:\n"
    "            raise ValueError('tutar pozitif olmali')\n"
    "        if tutar > self.bakiye:\n"
    "            return False\n"
    "        self.bakiye -= tutar\n"
    "        return True\n"
    "    @staticmethod\n"
    "    def kur(tl):\n"
    "        return tl * 2\n"
    "\n"
    "def topla(a, b):\n"
    "    print('topla', a, b)\n"
    "    return a + b\n"
)

_WB36_TESTS = '''
import math
import unittest
import pytest
import banka
import banka as bnk
import paket.banka
from banka import topla, Hesap
from paket.banka import topla as ekle
from .banka import *

SABIT = 5


@pytest.fixture
def hesap():
    h = Hesap(100)
    yield h
    h.bakiye = 0


@pytest.fixture
def zengin(hesap):
    hesap.bakiye = 1000
    return hesap


def test_importlar():
    assert banka.topla(1, 2) == bnk.topla(1, 2) == ekle(1, 2) == paket.banka.topla(1, 2) == 3
    assert math.isclose(topla(0.1, 0.2), 0.3)


def test_fixture_zinciri(zengin, capsys, tmp_path, monkeypatch):
    assert zengin.cek(900) is True
    topla(1, 1)
    assert "topla 1 1" in capsys.readouterr().out
    (tmp_path / "a.txt").write_text("x")
    monkeypatch.setattr(Hesap, "kur", staticmethod(lambda tl: 7))
    assert Hesap.kur(1) == 7


@pytest.mark.parametrize("a,b,beklenen", [(1, 2, 3), pytest.param(2, 2, 4), (1, 1, 9)])
def test_parametreli(a, b, beklenen):
    assert topla(a, b) == beklenen


@pytest.mark.parametrize("n", [1, pytest.param(2)])
def test_tek_parametre(n):
    assert topla(n, 0) == n


@pytest.mark.skip(reason="atlanir")
def test_atlanan():
    assert False


@pytest.mark.skipif(True, reason="kosul")
def test_kosullu_atlanan():
    assert False


@pytest.mark.xfail
def test_beklenen_hata():
    assert topla(1, 1) == 3


def test_tanimsiz_isim():
    assert yok_boyle_bir_sey(1) == 1


def test_calisma_hatasi():
    Hesap(1).cek(0)


def test_bilinmeyen_fixture(olmayan_fixture):
    pass


def test_varsayilan_ve_yildiz(x=1, *args, **kwargs):
    assert x == 1


async def test_async():
    assert topla(2, 2) == 4


def test_pytest_skip_cagrisi():
    pytest.skip("calisirken atla")


class TestPytestSinifi:
    @classmethod
    def setup_class(cls):
        cls.ortak = 3

    def setup_method(self, method):
        self.h = Hesap(10)

    def teardown_method(self, method):
        self.h = None

    def test_cek(self):
        assert self.h.cek(self.ortak) is True

    @pytest.mark.parametrize("tutar", [20, 30])
    def test_yetersiz(self, tutar):
        assert self.h.cek(tutar) is False


class HesapUnittest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baslangic = 50

    def setUp(self):
        self.h = Hesap(self.baslangic)
        self.addCleanup(lambda: None)

    def tearDown(self):
        self.h = None

    def test_gecer(self):
        self.assertTrue(self.h.cek(10))

    def test_kalir(self):
        self.assertEqual(self.h.bakiye, 999)

    @unittest.skip("unittest skip")
    def test_atla(self):
        self.fail("calismamali")

    def test_skiptest(self):
        raise unittest.SkipTest("calisirken")

    def test_raises(self):
        with self.assertRaises(ValueError):
            self.h.cek(-1)


class BozukKurulum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("kurulum patladi")

    def test_a(self):
        pass


class TestKurucuHatasi:
    def __init__(self):
        raise RuntimeError("ornek olusmadi")

    def test_b(self):
        pass


class TestTeardownHatasi:
    def teardown_method(self):
        raise RuntimeError("temizlik patladi")

    def test_c(self):
        pass


class YardimciSinif:
    def test_gorunmemeli(self):
        raise AssertionError("Test* ile baslamayan sinif toplanmamali")
'''


def _wb_run_tests(code: str, test_code: str, **extra):
    task = {"mode": "run_tests", "code": code, "test_code": test_code}
    task.update(extra)
    return _execute_task_in_worker(task)


def test_wb36_inprocess_test_runner_formats_and_statuses() -> None:
    """WB-36: Mini test çalıştırıcı; import bağlama, fixture, parametrize, unittest ve durum sınıflandırması."""
    res = _wb_run_tests(_WB36_SOURCE, _WB36_TESTS)
    status = {r["name"]: r["status"] for r in res["test_results"]}

    assert set(res["rewritten_imports"]) == {"banka", "paket.banka", ".banka"}
    assert status["test_importlar"] == "passed"
    assert status["test_fixture_zinciri"] == "passed"
    assert [status[f"test_parametreli[{i}]"] for i in range(3)] == ["passed", "passed", "failed"]
    assert status["test_tek_parametre[0]"] == status["test_tek_parametre[1]"] == "passed"
    assert status["test_atlanan"] == status["test_kosullu_atlanan"] == status["test_pytest_skip_cagrisi"] == "skipped"
    assert status["test_beklenen_hata"] == "passed"
    assert status["test_tanimsiz_isim"] == status["test_bilinmeyen_fixture"] == "compile_error"
    assert status["test_calisma_hatasi"] == "error"
    assert status["test_varsayilan_ve_yildiz"] == status["test_async"] == "passed"
    assert status["TestPytestSinifi::test_cek"] == "passed"
    assert status["TestPytestSinifi::test_yetersiz[0]"] == status["TestPytestSinifi::test_yetersiz[1]"] == "passed"
    assert status["HesapUnittest::test_gecer"] == status["HesapUnittest::test_raises"] == "passed"
    assert status["HesapUnittest::test_kalir"] == "failed"
    assert status["HesapUnittest::test_atla"] == status["HesapUnittest::test_skiptest"] == "skipped"
    assert status["BozukKurulum::test_a"] == status["TestKurucuHatasi::test_b"] == "error"
    assert status["TestTeardownHatasi::test_c"] == "error"
    assert not any(name.startswith("YardimciSinif") for name in status)

    assert res["ok"] is False and res["exception_type"] == "AssertionError"
    assert res["tests_run"] == len(status) - res["tests_skipped"]
    assert res["tests_compile_errors"] == 2 and res["tests_failed"] == 2 and res["tests_skipped"] == 5
    assert res["tests_passed"] + res["tests_failed"] + res["tests_errors"] + res["tests_compile_errors"] == res["tests_run"]
    assert 9 in res["executed_lines"]  # Hesap.cek içindeki bakiye güncellemesi kapsandı

    # Seçimli koşum: yalnızca istenen kimlikler (fonksiyon, parametre ve sınıf metodu)
    wanted = ["test_importlar", "test_parametreli[1]", "HesapUnittest::test_gecer", "TestPytestSinifi::test_yetersiz[1]"]
    sel = _wb_run_tests(_WB36_SOURCE, _WB36_TESTS, select_tests=wanted)
    assert sorted(r["name"] for r in sel["test_results"]) == sorted(wanted)
    assert sel["ok"] is True and sel["exception_type"] is None


def test_wb37_inprocess_module_level_check_and_class_calls() -> None:
    """WB-37: Modül düzeyi/HumanEval check akışları, hata sınıflandırması ve sınıf metodu çağrı türleri."""
    src = "def f(x):\n    return x + 1\n\ndef g(x):\n    return x * 2\n"

    assert _wb_run_tests(src, "")["tests_run"] == 0
    assert _wb_run_tests(src, "   \n")["test_results"] == []

    plain = _wb_run_tests(src, "assert f(1) == 2\nassert g(2) == 4\n")
    assert [r["status"] for r in plain["test_results"]] == ["passed"] and plain["ok"] is True

    only_assign = _wb_run_tests(src, "import math\nx = f(1)\n'belge'\n")
    assert only_assign["test_results"] == []

    failing = _wb_run_tests(src, "assert f(1) == 99\n")
    assert failing["test_results"][0]["status"] == "failed" and failing["exception_type"] == "AssertionError"

    undefined = _wb_run_tests(src, "assert h(1) == 2\n")
    assert undefined["test_results"][0]["status"] == "compile_error" and undefined["exception_type"] == "TestError"

    # Kurulu olmayan modül kullanıcı modülü sayılır; kaynakta olmayan isim çağrılınca derlenmemiş sayılır
    user_mod = _wb_run_tests(src, "from hesap_modulum import f, olmayan\nassert f(1) == 2\nolmayan(1)\n")
    assert user_mod["rewritten_imports"] == ["hesap_modulum"]
    assert user_mod["test_results"][0]["status"] in ("compile_error", "error")
    real_lib = _wb_run_tests(src, "from math import olmayan_isim_xyz\n")
    assert real_lib["test_results"][0]["status"] == "compile_error"

    runtime = _wb_run_tests(src, "1 / 0\n")
    assert runtime["test_results"][0]["status"] == "error"

    skipped = _wb_run_tests(src, "import unittest\nraise unittest.SkipTest('hepsi')\n")
    assert skipped["test_results"][0]["status"] == "skipped" and skipped["tests_run"] == 0

    bad_syntax = _wb_run_tests(src, "def test_x(:\n    pass\n")
    assert bad_syntax["syntax_error"] and bad_syntax["test_results"][0]["status"] == "compile_error"

    # HumanEval biçimi: check(candidate); entry_point verilmezse son fonksiyon aday olur
    check_code = "def check(candidate):\n    assert candidate(2) == 3\n"
    assert _wb_run_tests(src, check_code, entry_point="f")["test_results"][0] == {"name": "check", "status": "passed", "message": ""}
    assert _wb_run_tests(src, check_code)["test_results"][0]["status"] == "failed"  # son fonksiyon g
    assert _wb_run_tests(src, check_code, entry_point="f", select_tests=["check"])["tests_passed"] == 1
    assert _wb_run_tests(src, check_code, entry_point="f", select_tests=["baska"])["test_results"] == []

    # Sınıf metodu çağrı türleri
    cls_src = (
        "class Sayac:\n"
        "    def __init__(self, bas, adim=1):\n"
        "        self.deger = bas\n"
        "        self.adim = adim\n"
        "    def artir(self, kez):\n"
        "        self.deger += self.adim * kez\n"
        "        return self.deger\n"
        "    @staticmethod\n"
        "    def kare(x):\n"
        "        return x * x\n"
        "    def __repr__(self):\n"
        "        raise RuntimeError('repr yok')\n"
        "    def kendim(self):\n"
        "        return self\n"
    )

    def call(entry, args, **extra):
        task = {"mode": "call_function", "code": cls_src, "entry_point": entry, "args": args}
        task.update(extra)
        return _execute_task_in_worker(task)

    inst = call("Sayac.artir", (10, 2, 3), call_kind="method", ctor_arity=2)
    assert inst["ok"] is True and inst["return_value_repr"] == "16"
    static = call("Sayac.kare", (4,), call_kind="static")
    assert static["ok"] is True and static["return_value_repr"] == "16"
    opaque = call("Sayac.kendim", (1,), call_kind="method", ctor_arity=1)
    assert opaque["ok"] is True and opaque["return_value_repr"] == "<unrepresentable>"
    assert call("Sayac.yok", (1,))["ok"] is False
    assert call("Olmayan.artir", (1,))["ok"] is False
    by_code = _execute_task_in_worker(
        {"mode": "call_function", "code": cls_src, "entry_point": "Sayac.kare", "args_code": "(Sayac.kare(2),)", "call_kind": "static"}
    )
    assert by_code["return_value_repr"] == "16"
