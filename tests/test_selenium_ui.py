"""[K2-8] Web Arayüzü Selenium E2E Otomasyon Testleri (5 Test Case).

Gerçek Uvicorn sunucusu üzerinde headless Edge (veya Chrome) tarayıcı ile
US-1, US-2, US-3/4, US-5 ve US-6 web akışlarını uçtan uca doğrular.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_server():
    """Testler boyunca arka planda gerçek Uvicorn FastAPI sunucusu çalıştırır."""
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(base_url, timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("Uvicorn test sunucusu başlatılamadı.")
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="module")
def driver():
    """Headless Edge veya Chrome WebDriver örneği oluşturur."""
    drv = None
    try:
        edge_opts = webdriver.EdgeOptions()
        edge_opts.add_argument("--headless=new")
        edge_opts.add_argument("--window-size=1440,900")
        edge_opts.add_argument("--disable-gpu")
        drv = webdriver.Edge(options=edge_opts)
    except WebDriverException:
        try:
            chrome_opts = webdriver.ChromeOptions()
            chrome_opts.add_argument("--headless=new")
            chrome_opts.add_argument("--window-size=1440,900")
            chrome_opts.add_argument("--disable-gpu")
            drv = webdriver.Chrome(options=chrome_opts)
        except WebDriverException as exc:
            pytest.skip(f"Headless Edge/Chrome sürücüsü başlatılamadı: {exc}")

    try:
        yield drv
    finally:
        if drv is not None:
            drv.quit()


def test_sel01_us1_humaneval_and_graph(live_server: str, driver) -> None:
    """SEL-01 (US-1): HumanEval 164 problem yüklenmeli ve CFG Graph sayaçları dolmalıdır."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 15)

    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#problemSelect option")) >= 10)
    options = driver.find_elements(By.CSS_SELECTOR, "#problemSelect option")
    assert len(options) == 164

    driver.find_element(By.ID, "buildGraphBtn").click()
    wait.until(lambda d: d.find_element(By.ID, "statNodes").text not in ("", "-"))

    assert int(driver.find_element(By.ID, "statNodes").text) > 0
    assert int(driver.find_element(By.ID, "statEdges").text) > 0
    assert int(driver.find_element(By.ID, "statComplexity").text) >= 1


def test_sel02_us2_code_metrics_cards_and_table(live_server: str, driver) -> None:
    """SEL-02 (US-2): Kod Metrikleri sekmesinde 24 metrik kartı ve fonksiyon tablosu oluşmalıdır."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 15)

    driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="story2"]').click()
    wait.until(EC.visibility_of_element_located((By.ID, "story2-panel")))
    wait.until(lambda d: "Metrik" in d.find_element(By.ID, "metricsCountBadge").text)

    cards = driver.find_elements(By.CSS_SELECTOR, "#metricsGrid .metric-card")
    assert len(cards) == 24
    rows = driver.find_elements(By.CSS_SELECTOR, "#functionsTableBody tr")
    assert len(rows) >= 1


def test_sel03_us3_4_rl_cover_rate_and_learning_curve(live_server: str, driver) -> None:
    """SEL-03 (US-3/4): RL ajanı Cover Rate, Test Sayısı, Satır Haritası ve SVG eğri üretmelidir."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 30)

    driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="story3"]').click()
    wait.until(EC.visibility_of_element_located((By.ID, "story3-panel")))

    ep_input = driver.find_element(By.ID, "rlEpisodes")
    ep_input.clear()
    ep_input.send_keys("15")

    driver.find_element(By.ID, "runRlBtn").click()
    wait.until(lambda d: d.find_element(By.ID, "rlLineCov").text.startswith("%"))

    assert driver.find_element(By.ID, "rlTestCount").text not in ("", "-")
    assert len(driver.find_elements(By.CSS_SELECTOR, "#coverageLinesView .cov-line")) > 0
    assert len(driver.find_elements(By.CSS_SELECTOR, "#rlCurveContainer svg")) == 1
    assert "def test_" in driver.find_element(By.ID, "rlPytestCode").text


def test_sel04_us5_mutation_score_and_table(live_server: str, driver) -> None:
    """SEL-04 (US-5): Mutasyon sekmesinde Mutation Score, Süre ve mutant tablosu dolmalıdır."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 30)

    driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="story5"]').click()
    wait.until(EC.visibility_of_element_located((By.ID, "story5-panel")))

    max_mut = driver.find_element(By.ID, "mutMaxMutants")
    max_mut.clear()
    max_mut.send_keys("5")

    driver.find_element(By.ID, "runMutationBtn").click()
    wait.until(lambda d: d.find_element(By.ID, "mutScore").text.startswith("%"))

    assert driver.find_element(By.ID, "mutCompRate").text.startswith("%")
    assert "ms" in driver.find_element(By.ID, "mutExecTime").text
    assert len(driver.find_elements(By.CSS_SELECTOR, "#mutantsTableBody tr")) >= 1


def test_sel05_us6_batch_datasets_unselected_and_run(live_server: str, driver) -> None:
    """SEL-05 (US-6): Veri setleri başlangıçta seçisiz gelmeli, seçilip toplu test tamamlanmalıdır."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 30)

    driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="story6"]').click()
    wait.until(EC.visibility_of_element_located((By.ID, "story6-panel")))
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".batch-ds-cb")) == 4)

    checkboxes = driver.find_elements(By.CSS_SELECTOR, ".batch-ds-cb")
    assert all(not cb.is_selected() for cb in checkboxes)

    checkboxes[0].click()  # TestGenEvalLite seç
    limit_input = driver.find_element(By.ID, "batchLimit")
    limit_input.clear()
    limit_input.send_keys("1")

    driver.find_element(By.ID, "runBatchBtn").click()
    wait.until(lambda d: d.find_element(By.ID, "exportCsvBtn").is_enabled())

    summary_rows = driver.find_elements(By.CSS_SELECTOR, "#batchSummaryBody tr")
    assert len(summary_rows) == 1
    assert driver.find_element(By.ID, "exportHtmlBtn").is_enabled()


def test_sel06_us3_manual_mode_real_test_file_with_imports(live_server: str, driver) -> None:
    """SEL-06 (US-3): Manuel modda import + unittest içeren gerçek test dosyası Cover Rate üretmelidir."""
    driver.get(live_server)
    wait = WebDriverWait(driver, 30)

    driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="story3"]').click()
    wait.until(EC.visibility_of_element_located((By.ID, "story3-panel")))

    source = "def add(a, b):\n    if a > b:\n        return a - b\n    return a + b\n"
    tests = (
        "import unittest\nfrom hesap import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_sub(self):\n        self.assertEqual(add(5, 2), 3)\n"
        "    def test_sum(self):\n        self.assertEqual(add(1, 2), 3)\n"
    )
    driver.execute_script(
        "document.getElementById('rlModeSelect').value = 'manual';"
        "document.getElementById('rlModeSelect').dispatchEvent(new Event('change'));"
        "document.getElementById('rlCodeEditor').value = arguments[0];"
        "document.getElementById('rlTestCodeEditor').value = arguments[1];",
        source,
        tests,
    )
    driver.find_element(By.ID, "runRlBtn").click()
    wait.until(lambda d: d.find_element(By.ID, "rlLineCov").text.startswith("%"))

    assert driver.find_element(By.ID, "rlLineCov").text == "%100"
    assert driver.find_element(By.ID, "rlTestCount").text == "2 / 2"
    notice = driver.find_element(By.ID, "rlNoticeBox").text
    assert "hesap" in notice and "AddTests::test_sub" in notice
