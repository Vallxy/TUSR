import time
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
APPIUM_SERVER_URL = 'http://localhost:4723'


def parse_scalar(value: str):
    value = value.strip()
    if value in ('True', 'true'):
        return True
    if value in ('False', 'false'):
        return False
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    return value


def load_yaml(path: Path):
    try:
        from omegaconf import OmegaConf

        return OmegaConf.load(path)
    except ModuleNotFoundError:
        pass

    data = {}
    current_root = None
    current_section = None
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if not line.startswith(' ') and line.endswith(':'):
            current_root = line[:-1]
            data[current_root] = {}
            current_section = None
            continue
        if current_root is None:
            continue
        if line.startswith('  ') and not line.startswith('    ') and line.strip().endswith(':'):
            current_section = line.strip()[:-1]
            data[current_root][current_section] = {}
            continue
        if ':' not in line:
            continue
        stripped = line.strip()
        key, value = stripped.split(':', 1)
        target = data[current_root] if current_section is None else data[current_root][current_section]
        target[key.strip()] = parse_scalar(value)
    return data


def load_app_config(app_name: str):
    apps_config = load_yaml(ROOT_DIR / 'config' / 'app.yaml')['App']
    if app_name not in apps_config:
        raise KeyError(f'App "{app_name}" is not configured in config/app.yaml')
    return apps_config[app_name]


def build_caps(app_name: str, version: str) -> dict:
    app_config = load_app_config(app_name)
    env_config = load_yaml(ROOT_DIR / 'config' / 'env.yaml')['Appium']

    if version == 'new':
        app_package = app_config.get('new_appPackage', app_config['appPackage'])
        app_activity = app_config.get('new_appActivity', app_config['appActivity'])
        app_wait_activity = app_config.get('new_appWaitActivity', app_config.get('appWaitActivity', None))
    elif version == 'old':
        app_package = app_config.get('old_appPackage', app_config['appPackage'])
        app_activity = app_config.get('old_appActivity', app_config['appActivity'])
        app_wait_activity = app_config.get('old_appWaitActivity', app_config.get('appWaitActivity', None))
    else:
        raise ValueError(f'Unsupported app version: {version}')

    caps = {
        'appium-version': env_config['appium-version'],
        'platformName': env_config['platformName'],
        'platformVersion': env_config['platformVersion'],
        'deviceName': env_config['deviceName'],
        'automationName': env_config['automationName'],
        'newCommandTimeout': env_config['newCommandTimeout'],
        'appPackage': app_package,
        'appActivity': app_activity,
        'noReset': app_config['noReset'],
        'unicodeKeyboard': True,
        'resetKeyboard': True,
        'autoGrantPermissions': True,
    }
    if app_wait_activity:
        caps['appWaitActivity'] = app_wait_activity
    return caps


def connect_driver(app_name: str, version: str, implicit_wait: int = 20):
    from appium import webdriver
    from appium.options.android import UiAutomator2Options

    caps = build_caps(app_name, version)
    driver = webdriver.Remote(APPIUM_SERVER_URL, options=UiAutomator2Options().load_capabilities(caps))
    driver.implicitly_wait(implicit_wait)
    time.sleep(5)
    driver.activate_app(caps['appPackage'])
    time.sleep(5)
    return driver


def close_driver(driver, app_name: str, version: str) -> None:
    caps = build_caps(app_name, version)
    try:
        driver.terminate_app(caps['appPackage'])
        time.sleep(5)
    finally:
        driver.quit()


def long_press(driver, element, seconds: float = 3) -> None:
    from selenium.webdriver import ActionChains

    actions = ActionChains(driver)
    actions.w3c_actions.pointer_action.click_and_hold(element)
    actions.w3c_actions.pointer_action.pause(seconds)
    actions.w3c_actions.pointer_action.release()
    actions.perform()
