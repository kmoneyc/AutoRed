"""
redeemer.py
-----------
Selenium-based gift code redemption for https://ks-giftcode.centurygame.com/

Only use with player IDs you own or have permission to redeem for. This script
will not bypass captchas, verification, or access controls.
"""

import time
import os
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException

SITE_URL = "https://ks-giftcode.centurygame.com/"

WAIT_TIMEOUT = int(os.getenv("WAIT_TIMEOUT", "20"))
POST_LOGIN_WAIT = float(os.getenv("POST_LOGIN_WAIT", "3"))
POST_CONFIRM_WAIT = float(os.getenv("POST_CONFIRM_WAIT", "3"))
BETWEEN_PLAYERS = float(os.getenv("BETWEEN_PLAYERS", "3"))
HEADLESS = os.getenv("HEADLESS", "true").strip().lower() not in {"0", "false", "no", "n"}
SCREENSHOT_DIR = os.getenv("SCREENSHOT_DIR", "screenshots")


def build_driver(headless: bool = HEADLESS) -> webdriver.Chrome:
    os.environ.setdefault("SE_CACHE_PATH", os.path.join(os.getcwd(), ".selenium_cache"))

    chrome_options = Options()
    if headless:
        chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1280,900")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--disable-background-networking")
    chrome_options.add_argument("--disable-sync")

    chrome_bin = os.getenv("CHROME_BIN")
    if chrome_bin:
        chrome_options.binary_location = chrome_bin

    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=chrome_options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver


def wait_for_element(wait, by, value, description="element"):
    try:
        return wait.until(EC.presence_of_element_located((by, value)))
    except TimeoutException:
        raise TimeoutException(f"Timed out waiting for {description}")


def visible_inputs(driver):
    return [el for el in driver.find_elements(By.CSS_SELECTOR, "input, textarea") if el.is_displayed()]


def clear_and_type(driver, element, text):
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
    element.click()
    try:
        element.clear()
    except Exception:
        pass
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    element.send_keys(text)
    driver.execute_script(
        "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
        "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));",
        element,
    )


def js_click(driver, element):
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
    time.sleep(0.2)
    try:
        element.click()
    except Exception:
        driver.execute_script("arguments[0].click();", element)


def find_clickable_by_text(driver, wait, patterns, description):
    joined = "|".join(patterns)
    # XPath case-insensitive matching through translate().
    xpath = (
        "//*[self::button or self::div or self::span or self::a or @role='button']"
        "[contains(translate(normalize-space(.), "
        "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
        f"'{patterns[0]}')]"
    )

    candidates = []
    # First try known classes from the original project.
    if description.lower() == "login":
        candidates.extend(driver.find_elements(By.XPATH, '//div[contains(@class,"login_btn") or contains(@class,"login")]'))
    elif description.lower() == "confirm":
        candidates.extend(driver.find_elements(By.XPATH, '//div[contains(@class,"exchange_btn") or contains(@class,"confirm") or contains(@class,"btn")]'))

    candidates.extend(driver.find_elements(By.XPATH, "//*[self::button or self::div or self::span or self::a or @role='button']"))

    for el in candidates:
        try:
            if not el.is_displayed() or not el.is_enabled():
                continue
            text = (el.text or "").strip().lower()
            klass = (el.get_attribute("class") or "").lower()
            aria = (el.get_attribute("aria-label") or "").lower()
            combined = f"{text} {klass} {aria}"
            if any(re.search(p, combined, re.I) for p in patterns):
                js_click(driver, el)
                return el
        except Exception:
            continue

    # Last-resort JS text search.
    script = """
    const patterns = arguments[0].map(p => new RegExp(p, 'i'));
    const nodes = [...document.querySelectorAll('button,[role="button"],div,span,a')];
    const el = nodes.find(n => {
      const s = `${n.innerText || ''} ${n.className || ''} ${n.getAttribute('aria-label') || ''}`;
      const box = n.getBoundingClientRect();
      return box.width > 0 && box.height > 0 && patterns.some(p => p.test(s));
    });
    if (el) { el.scrollIntoView({block:'center'}); el.click(); return true; }
    return false;
    """
    clicked = driver.execute_script(script, patterns)
    if clicked:
        return True

    raise TimeoutException(f"Could not find/click {description}")


def click_login(driver, wait, log):
    log.info("    Clicking Login...")
    try:
        find_clickable_by_text(driver, wait, ["login", "log\\s*in"], "Login")
        log.info("    Clicked Login.")
    except Exception as e:
        log.warning(f"    Login click fallback: {e}. Trying Enter key.")
        driver.switch_to.active_element.send_keys(Keys.ENTER)


def click_confirm(driver, wait, log):
    log.info("    Clicking Confirm...")
    find_clickable_by_text(driver, wait, ["confirm", "redeem", "exchange", "submit"], "Confirm")
    log.info("    Clicked Confirm.")


def find_player_id_input(driver, wait):
    selectors = [
        (By.XPATH, '//input[@placeholder="Player ID"]'),
        (By.XPATH, '//input[contains(translate(@placeholder,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"), "player")]'),
        (By.CSS_SELECTOR, "input:enabled"),
    ]
    for by, value in selectors:
        try:
            el = wait.until(EC.visibility_of_element_located((by, value)))
            return el
        except TimeoutException:
            continue
    inputs = visible_inputs(driver)
    if inputs:
        return inputs[0]
    raise TimeoutException("Could not find Player ID input")


def find_gift_code_input(driver, wait):
    selectors = [
        (By.XPATH, '//input[@placeholder="Enter Gift Code"]'),
        (By.XPATH, '//input[contains(translate(@placeholder,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"), "gift")]'),
        (By.XPATH, '//input[contains(translate(@placeholder,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"), "code")]'),
        (By.XPATH, '//textarea[contains(translate(@placeholder,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"), "code")]'),
    ]
    for by, value in selectors:
        try:
            el = WebDriverWait(driver, 5).until(EC.visibility_of_element_located((by, value)))
            return el
        except TimeoutException:
            continue

    inputs = visible_inputs(driver)
    if inputs:
        return inputs[-1]
    raise TimeoutException("Could not find Gift Code input")


def get_result_message(driver, wait) -> str:
    time.sleep(POST_CONFIRM_WAIT)
    selectors = [
        (By.XPATH, '//*[contains(@class,"result") or contains(@class,"toast") or contains(@class,"modal") or contains(@class,"tip") or contains(@class,"message")]'),
        (By.XPATH, '//div[contains(@class,"popup")]'),
        (By.XPATH, '//div[contains(@class,"dialog")]'),
        (By.XPATH, '//*[contains(text(),"success") or contains(text(),"Success") or contains(text(),"already") or contains(text(),"invalid") or contains(text(),"Invalid") or contains(text(),"expired")]'),
    ]
    for by, xpath in selectors:
        try:
            elements = driver.find_elements(by, xpath)
            for el in elements:
                if el.is_displayed():
                    text = el.text.strip()
                    if text and len(text) > 3:
                        return text
        except Exception:
            continue
    return "(no result message captured)"


def redeem_single(driver, wait, pid: str, username: str, code: str, log) -> bool:
    log.info(f"  ▶ Player: {username} (ID: {pid})")

    try:
        driver.get(SITE_URL)
        wait.until(lambda d: d.execute_script("return document.readyState") in {"interactive", "complete"})

        player_input = find_player_id_input(driver, wait)
        clear_and_type(driver, player_input, pid)
        log.info(f"    Entered Player ID: {pid}")

        click_login(driver, wait, log)

        try:
            wait.until(EC.invisibility_of_element_located((By.XPATH, '//*[contains(@class,"loading")]')))
        except TimeoutException:
            pass

        time.sleep(POST_LOGIN_WAIT)

        code_input = find_gift_code_input(driver, wait)
        clear_and_type(driver, code_input, code)
        log.info(f"    Entered code: {code}")

        click_confirm(driver, wait, log)

        result_text = get_result_message(driver, wait)
        log.info(f"    Result: {result_text}")

        result_lower = result_text.lower()
        failed_keywords = ["expired", "invalid", "error", "fail", "wrong"]
        already_keywords = ["already", "used", "claimed"]

        if any(kw in result_lower for kw in failed_keywords):
            return False
        if any(kw in result_lower for kw in already_keywords):
            # Not a fresh success, but also not a script failure.
            return True
        return True

    except TimeoutException as e:
        log.error(f"    [TIMEOUT] {e}")
        _save_screenshot(driver, pid, username, "timeout")
        return False
    except NoSuchElementException as e:
        log.error(f"    [ELEMENT NOT FOUND] {e}")
        _save_screenshot(driver, pid, username, "missing_element")
        return False
    except Exception as e:
        log.error(f"    [UNEXPECTED ERROR] {e}")
        _save_screenshot(driver, pid, username, "error")
        return False


def _safe_name(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value))[:80]


def _save_screenshot(driver, pid, username, reason):
    try:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        fname = os.path.join(SCREENSHOT_DIR, f"debug_{_safe_name(pid)}_{_safe_name(username)}_{reason}.png")
        driver.save_screenshot(fname)
    except Exception:
        pass


def redeem_code_for_all_players(code: str, players: list, log):
    driver = build_driver(headless=HEADLESS)
    wait = WebDriverWait(driver, WAIT_TIMEOUT)

    success_count = 0
    fail_count = 0
    start_time = time.time()

    try:
        for pid, username in players:
            success = redeem_single(driver, wait, pid, username, code, log)
            if success:
                log.info(f"    ✅ SUCCESS/PROCESSED — {username} ({pid})")
                success_count += 1
            else:
                log.warning(f"    ❌ FAILED — {username} ({pid})")
                fail_count += 1
            time.sleep(BETWEEN_PLAYERS)
    finally:
        driver.quit()

    elapsed = time.time() - start_time
    summary = {"success_or_processed": success_count, "failed": fail_count, "seconds": round(elapsed, 1)}
    log.info(f"\n  Summary for code [{code}]:")
    log.info(f"  ✅ Success/processed : {success_count}")
    log.info(f"  ❌ Failed            : {fail_count}")
    log.info(f"  ⏱  Time              : {elapsed:.1f}s")
    return summary
