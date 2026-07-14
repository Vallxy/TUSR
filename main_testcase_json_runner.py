import argparse
import ast
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import timeit
from pathlib import Path
from typing import Any

try:
    from loguru import logger
except ModuleNotFoundError:
    class _FallbackLogger:
        def __init__(self):
            self._logger = logging.getLogger('main_testcase_json_runner')
            self._logger.setLevel(logging.INFO)

        def remove(self, *args, **kwargs):
            for handler in list(self._logger.handlers):
                self._logger.removeHandler(handler)
                handler.close()

        def add(self, sink, *args, **kwargs):
            if sink is sys.stderr:
                handler = logging.StreamHandler(sys.stderr)
            else:
                Path(sink).parent.mkdir(parents=True, exist_ok=True)
                handler = logging.FileHandler(sink, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(message)s'))
            self._logger.addHandler(handler)

        def info(self, message):
            self._logger.info(message)

        def warning(self, message):
            self._logger.warning(message)

        def exception(self, message):
            self._logger.exception(message)

    logger = _FallbackLogger()


LOG_FORMAT = (
    '<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | '
    '<cyan>Line {line: >4} - {file: <20}:</cyan> <level>{message}</level>'
)


def require_appium():
    try:
        from appium import webdriver
        from appium.options.android import UiAutomator2Options
        from appium.webdriver.common.appiumby import AppiumBy
        from appium.webdriver.common.touch_action import TouchAction
    except ModuleNotFoundError as e:
        raise RuntimeError(
            'Appium-Python-Client is required to execute JSON test cases. '
            'Activate the intended environment, for example: conda activate tusr.'
        ) from e
    return webdriver, UiAutomator2Options, AppiumBy, TouchAction


def load_omega_conf(path: str):
    try:
        from omegaconf import OmegaConf
    except ModuleNotFoundError as e:
        raise RuntimeError(
            'omegaconf is required to load project config files. '
            'Activate the intended environment, for example: conda activate tusr.'
        ) from e
    return OmegaConf.load(path)


def get_element_info(element) -> dict[str, str]:
    resource_id = element.get_attribute('resource-id') or ''
    class_name = element.get_attribute('class') or ''
    content_desc = element.get_attribute('content-desc') or ''
    text = element.get_attribute('text') or ''
    bounds = element.get_attribute('bounds') or ''
    return {
        'resource-id': resource_id,
        'class': class_name,
        'content-desc': content_desc,
        'text': text,
        'bounds': bounds,
    }


def move_and_clear_log(source_path: Path, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if source_path.exists():
        shutil.copy(source_path, dest_path)
        source_path.unlink()
    else:
        dest_path.touch()
        source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.touch()


class TestCaseJsonRunner:
    def __init__(self, app_name: str, input_path: Path, output_path: Path, version: str):
        self.app_name = app_name
        self.input_path = input_path
        self.output_path = output_path
        self.version = version
        self.app_folder_path = input_path.parent
        self.testcase_list: list[Any] = []

        apps_config = load_omega_conf('config/app.yaml')['App']
        if app_name not in apps_config:
            raise KeyError(f'App "{app_name}" is not configured in config/app.yaml')
        self.app_config = apps_config[app_name]
        self.env_config = load_omega_conf('config/env.yaml')['Appium']
        self.desired_caps = self.generate_desired_caps_for_version()
        self.device_name = str(self.env_config.get('deviceName', 'emulator-5554'))

    def generate_desired_caps_for_version(self) -> dict:
        if self.version == 'new':
            app_package = self.app_config.get('new_appPackage', self.app_config['appPackage'])
            app_activity = self.app_config.get('new_appActivity', self.app_config['appActivity'])
        else:
            app_package = self.app_config.get('old_appPackage', self.app_config['appPackage'])
            app_activity = self.app_config.get('old_appActivity', self.app_config['appActivity'])

        return {
            'appium-version': self.env_config['appium-version'],
            'platformName': self.env_config['platformName'],
            'platformVersion': self.env_config['platformVersion'],
            'deviceName': self.env_config['deviceName'],
            'automationName': self.env_config['automationName'],
            'newCommandTimeout': self.env_config['newCommandTimeout'],
            'appPackage': app_package,
            'appActivity': app_activity,
            'noReset': self.app_config['noReset'],
            'unicodeKeyboard': True,
            'resetKeyboard': True,
            'autoGrantPermissions': True,
        }

    def load(self) -> None:
        if not self.input_path.exists():
            raise FileNotFoundError(f'Test case JSON does not exist: {self.input_path}')
        with open(self.input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            self.testcase_list = data.get('testcase_list', [])
        elif isinstance(data, list):
            self.testcase_list = data
        else:
            raise ValueError('Input JSON must be either {"testcase_list": [...]} or a testcase list')
        if not isinstance(self.testcase_list, list):
            raise ValueError('testcase_list must be a list')

    def save(self) -> None:
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': self.testcase_list}, f, ensure_ascii=False, indent=2)

    def iter_actions(self, node):
        if isinstance(node, dict):
            yield node
            return
        if isinstance(node, list):
            for child in node:
                yield from self.iter_actions(child)

    def normalize_testcases(self) -> None:
        self.app_folder_path.mkdir(parents=True, exist_ok=True)
        for testcase_index, testcase in enumerate(self.testcase_list, start=1):
            action_index = 0
            for action in self.iter_actions(testcase):
                self.ensure_base_fields(action)
                if self.is_recordable_action(action):
                    action_index += 1
                    self.ensure_artifact_paths(action, testcase_index, action_index)
                else:
                    self.normalize_existing_artifact_paths(action)

    def ensure_base_fields(self, action: dict) -> None:
        action.setdefault('handle', '')
        action.setdefault('action', '')
        action.setdefault('widget', {})
        for path_key in self.artifact_path_keys():
            action.setdefault(path_key, '')

    def artifact_path_keys(self) -> list[str]:
        return [
            f'screenshot_{self.version}_before_path',
            f'screenshot_{self.version}_after_path',
            f'xml_{self.version}_before_path',
            f'xml_{self.version}_after_path',
        ]

    def is_sleep_action(self, action: dict) -> bool:
        return 'time.sleep' in action.get('handle', '') or 'time.sleep' in action.get('action', '')

    def is_connect_action(self, action: dict) -> bool:
        return 'webdriver.Remote' in action.get('handle', '') or 'webdriver.Remote' in action.get('action', '')

    def is_quit_action(self, action: dict) -> bool:
        return 'driver.quit' in action.get('handle', '') or 'driver.quit' in action.get('action', '')

    def is_recordable_action(self, action: dict) -> bool:
        if self.is_sleep_action(action) or self.is_connect_action(action) or self.is_quit_action(action):
            return False
        action_text = action.get('action', '')
        handle_text = action.get('handle', '')
        return bool(action_text or handle_text)

    def normalize_existing_artifact_paths(self, action: dict) -> None:
        for path_key in self.artifact_path_keys():
            if action.get(path_key):
                action[path_key] = self.normalize_path_value(action[path_key])
                Path(action[path_key]).parent.mkdir(parents=True, exist_ok=True)

    def ensure_artifact_paths(self, action: dict, testcase_index: int, action_index: int) -> None:
        old_or_new_folder = str(testcase_index) if self.version == 'old' else f'{testcase_index}_'
        folder_path = self.app_folder_path / old_or_new_folder
        defaults = {
            f'screenshot_{self.version}_before_path': folder_path / f'{action_index}_a.png',
            f'screenshot_{self.version}_after_path': folder_path / f'{action_index}_b.png',
            f'xml_{self.version}_before_path': folder_path / f'{action_index}_a.xml',
            f'xml_{self.version}_after_path': folder_path / f'{action_index}_b.xml',
        }
        for path_key, default_path in defaults.items():
            if action.get(path_key):
                action[path_key] = self.normalize_path_value(action[path_key])
            else:
                action[path_key] = str(default_path)
            Path(action[path_key]).parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize_path_value(path_value: str) -> str:
        return str(Path(str(path_value).replace('\\', os.sep)))

    def connect_device(self, existing_driver, test_index: int):
        webdriver, UiAutomator2Options, _, _ = require_appium()
        if existing_driver is not None:
            try:
                existing_driver.quit()
            except Exception as e:
                logger.warning(f'Failed to quit previous driver session: {e}')

        appium_server_url = 'http://localhost:4723'
        driver = webdriver.Remote(
            appium_server_url,
            options=UiAutomator2Options().load_capabilities(self.desired_caps),
        )
        time.sleep(15)
        if test_index != 0:
            try:
                driver.terminate_app(self.desired_caps['appPackage'])
                time.sleep(5)
            except Exception as e:
                logger.warning(f'Failed to terminate app once, retrying: {e}')
                driver.terminate_app(self.desired_caps['appPackage'])
        driver.activate_app(self.desired_caps['appPackage'])
        return driver

    def execute(self) -> list[Any]:
        logger.info(f'Start executing test cases from JSON on the {self.version} version')
        driver = None

        try:
            for test_index, testcase in enumerate(self.testcase_list):
                logger.info(f'=============Test Case {test_index + 1} start==============')
                action_index = 1
                for test_action in self.iter_actions(testcase):
                    if self.is_sleep_action(test_action):
                        sleep_time = self.parse_sleep_time(test_action)
                        logger.info(f'sleep {sleep_time}')
                        time.sleep(sleep_time)
                        continue

                    if self.is_connect_action(test_action):
                        driver = self.connect_device(driver, test_index)
                        continue

                    if self.is_quit_action(test_action):
                        if driver is not None:
                            driver.quit()
                            driver = None
                        logger.info('quit')
                        continue

                    if not self.is_recordable_action(test_action):
                        continue

                    if driver is None:
                        logger.info('No active driver session found; connecting automatically')
                        driver = self.connect_device(driver, test_index)

                    logger.info('---------------------------------------------')
                    logger.info(f'Test Action {action_index} start')
                    action_index += 1
                    self.capture_before(driver, test_action)

                    element = self.find_element_if_needed(driver, test_action)
                    if element is not None:
                        self.record_element_info(test_action, element)

                    self.perform_action(driver, test_action, element)
                    self.capture_after(driver, test_action)
                logger.info(f'=============Test Case {test_index + 1} end==============')
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception as e:
                    logger.warning(f'Failed to quit driver at shutdown: {e}')

        return self.testcase_list

    def capture_before(self, driver, test_action: dict) -> None:
        screenshot_path = test_action[f'screenshot_{self.version}_before_path']
        xml_path = test_action[f'xml_{self.version}_before_path']
        driver.get_screenshot_as_file(screenshot_path)
        with open(xml_path, mode='w', encoding='utf-8') as f:
            f.write(driver.page_source)
        test_action[f'activity_{self.version}_before'] = self.get_current_activity()

    def capture_after(self, driver, test_action: dict) -> None:
        screenshot_path = test_action[f'screenshot_{self.version}_after_path']
        xml_path = test_action[f'xml_{self.version}_after_path']
        driver.get_screenshot_as_file(screenshot_path)
        with open(xml_path, mode='w', encoding='utf-8') as f:
            f.write(driver.page_source)
        test_action[f'activity_{self.version}_after'] = self.get_current_activity()

    def get_current_activity(self) -> str:
        cmd = ['adb', '-s', self.device_name, 'shell', 'dumpsys', 'activity']
        try:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding='utf-8',
                timeout=10,
            )
        except Exception as e:
            logger.warning(f'Failed to query current activity: {e}')
            return ''

        for marker in ('mFocusedActivity', 'mResumedActivity', 'topResumedActivity'):
            for line in result.stdout.splitlines():
                if marker not in line:
                    continue
                match = re.search(r'([A-Za-z0-9_.]+)/([A-Za-z0-9_.$]+|\.[A-Za-z0-9_.$]+)', line)
                if not match:
                    continue
                package = match.group(1)
                activity = match.group(2)
                if activity.startswith('.'):
                    return f'{package}{activity}'
                return activity
        logger.warning('Could not parse current activity from adb output')
        return ''

    def find_element_if_needed(self, driver, test_action: dict):
        handle = test_action.get('handle', '').strip()
        if 'find_element' not in handle and 'find_elements' not in handle:
            return None
        element = self.find_element_from_handle(driver, handle)
        if element is None:
            raise ValueError(f'Unsupported element handle: {handle}')
        return element

    def find_element_from_handle(self, driver, handle: str):
        _, _, AppiumBy, _ = require_appium()
        legacy_methods = [
            ('id', AppiumBy.ID),
            ('accessibility_id', AppiumBy.ACCESSIBILITY_ID),
            ('class_name', AppiumBy.CLASS_NAME),
        ]
        for method_name, by in legacy_methods:
            multiple = self.match_legacy_find_elements(handle, method_name)
            if multiple:
                value, index = multiple
                return driver.find_elements(by=by, value=value)[index]

            single = self.match_legacy_find_element(handle, method_name)
            if single is not None:
                return driver.find_element(by=by, value=single)

        modern_methods = [
            ('ID', AppiumBy.ID),
            ('ACCESSIBILITY_ID', AppiumBy.ACCESSIBILITY_ID),
            ('CLASS_NAME', AppiumBy.CLASS_NAME),
        ]
        for method_name, by in modern_methods:
            multiple = self.match_modern_find_elements(handle, method_name)
            if multiple:
                value, index = multiple
                return driver.find_elements(by=by, value=value)[index]

            single = self.match_modern_find_element(handle, method_name)
            if single is not None:
                return driver.find_element(by=by, value=single)

        return None

    def match_legacy_find_elements(self, handle: str, method_name: str):
        pattern = rf'find_elements_by_{method_name}\((?P<value>.*?)\)\[(?P<index>\d+)\]'
        match = re.search(pattern, handle)
        if not match:
            return None
        return self.literal_string(match.group('value')), int(match.group('index'))

    def match_legacy_find_element(self, handle: str, method_name: str):
        pattern = rf'find_element_by_{method_name}\((?P<value>.*?)\)'
        match = re.search(pattern, handle)
        if not match:
            return None
        return self.literal_string(match.group('value'))

    def match_modern_find_elements(self, handle: str, method_name: str):
        pattern = (
            rf'find_elements\(\s*by\s*=\s*AppiumBy\.{method_name}\s*,\s*'
            rf'value\s*=\s*(?P<value>.*?)\s*\)\[(?P<index>\d+)\]'
        )
        match = re.search(pattern, handle)
        if not match:
            return None
        return self.literal_string(match.group('value')), int(match.group('index'))

    def match_modern_find_element(self, handle: str, method_name: str):
        pattern = (
            rf'find_element\(\s*by\s*=\s*AppiumBy\.{method_name}\s*,\s*'
            rf'value\s*=\s*(?P<value>.*?)\s*\)'
        )
        match = re.search(pattern, handle)
        if not match:
            return None
        return self.literal_string(match.group('value'))

    @staticmethod
    def literal_string(value: str) -> str:
        value = value.strip()
        try:
            parsed = ast.literal_eval(value)
        except Exception:
            parsed = value.strip('"\'')
        return str(parsed)

    def record_element_info(self, test_action: dict, element) -> None:
        location = element.location
        size = element.size
        widget = {
            'x': location['x'],
            'y': location['y'],
            'w': size['width'],
            'h': size['height'],
        }
        element_info = get_element_info(element)

        test_action[f'{self.version}_widget'] = widget
        test_action[f'{self.version}_element'] = element_info
        if self.version == 'old':
            test_action['old_widget'] = widget
            test_action['old_element'] = element_info

        logger.info(f'GUI element: {element_info}')

    def perform_action(self, driver, test_action: dict, element) -> None:
        action = test_action.get('action', '').strip()
        if not action:
            return

        if '.click()' in action:
            self.require_element(element, action)
            time.sleep(1)
            element.click()
            logger.info('click')
        elif '.clear()' in action:
            self.require_element(element, action)
            element.clear()
            logger.info('clear')
        elif '.send_keys' in action:
            self.require_element(element, action)
            time.sleep(1)
            input_value = self.parse_first_call_arg(action, 'send_keys')
            element.send_keys(input_value)
            test_action['keys'] = input_value
            try:
                test_action['keys'] = element.text
            except Exception:
                logger.warning('The EditText is no longer existed')
            logger.info(f'send keys: {test_action["keys"]}')
        elif 'TouchAction(driver)' in action:
            _, _, _, TouchAction = require_appium()
            self.require_element(element, action)
            wait_ms = self.parse_touch_action_wait(action)
            TouchAction(driver).long_press(element).wait(wait_ms).perform()
            logger.info('long press')
        elif 'driver.back()' in action:
            driver.back()
            logger.info('back')
        elif 'driver.press_keycode(' in action:
            key_code = int(self.parse_first_call_arg(action, 'driver.press_keycode'))
            driver.press_keycode(key_code)
            logger.info(f'press keycode {key_code}')
        elif 'driver.swipe(' in action:
            params = self.parse_call_args(action, 'driver.swipe')
            driver.swipe(*params)
            logger.info(f'swipe {params}')
        elif 'driver.tap(' in action:
            params = self.parse_call_args(action, 'driver.tap')
            driver.tap(*params)
            logger.info(f'tap {params}')
        else:
            raise ValueError(f'Unsupported action: {action}')

    @staticmethod
    def require_element(element, action: str) -> None:
        if element is None:
            raise ValueError(f'Action requires an element but no element was located: {action}')

    @staticmethod
    def parse_sleep_time(test_action: dict) -> float:
        text = test_action.get('handle', '') or test_action.get('action', '')
        match = re.search(r'time\.sleep\((?P<value>.*?)\)', text)
        if not match:
            return 0
        return float(ast.literal_eval(match.group('value').strip()))

    def parse_first_call_arg(self, text: str, call_name: str):
        args = self.parse_call_args(text, call_name)
        if not args:
            return ''
        return args[0]

    @staticmethod
    def parse_call_args(text: str, call_name: str) -> list:
        match = re.search(rf'{re.escape(call_name)}\((?P<args>.*)\)', text)
        if not match:
            return []
        args_text = match.group('args').strip()
        if args_text == '':
            return []
        try:
            parsed = ast.literal_eval(f'({args_text},)')
        except Exception:
            return [arg.strip() for arg in args_text.split(',')]
        return list(parsed)

    @staticmethod
    def parse_touch_action_wait(action: str) -> int:
        match = re.search(r'\.wait\((?P<value>\d+)\)', action)
        if not match:
            return 5000
        return int(match.group('value'))


def setup_logger() -> None:
    logger.remove()
    logger.add(sys.stderr, format=LOG_FORMAT, colorize=True, backtrace=True, diagnose=True)
    logger.add('log/IRES.log', format=LOG_FORMAT, colorize=False, backtrace=True, diagnose=True)


def run_pre_commands(app_config) -> None:
    for cmd in app_config.get('cmd_before', []):
        subprocess.call(cmd, shell=True)
        time.sleep(3)


def install_app(runner: TestCaseJsonRunner) -> None:
    apk_key = f'{runner.version}_apk_path'
    if apk_key not in runner.app_config:
        raise KeyError(f'Missing {apk_key} for app {runner.app_name}')
    package = runner.desired_caps['appPackage']
    apk_path = runner.app_config[apk_key]
    logger.info(f'Uninstall package: {package}')
    subprocess.call(['adb', 'uninstall', package])
    time.sleep(10)
    logger.info(f'Install APK: {apk_path}')
    subprocess.call(['adb', 'install', '-g', apk_path])
    time.sleep(10)


def run_pre_script(runner: TestCaseJsonRunner) -> None:
    pre_script_key = f'{runner.version}_pre_script'
    if pre_script_key not in runner.app_config:
        return
    pre_script = Path(runner.app_config[pre_script_key])
    if not pre_script.exists():
        raise FileNotFoundError(f'Pre-script does not exist for {runner.app_name} {runner.version}: {pre_script}')
    logger.info(f'Run pre-script: {pre_script}')
    try:
        subprocess.run([sys.executable, str(pre_script)], check=True)
    except subprocess.CalledProcessError as e:
        logger.exception(
            f'Pre-script failed for {runner.app_name} {runner.version}: {pre_script} '
            f'(return code {e.returncode})'
        )
        raise


def resolve_log_path(args: argparse.Namespace, input_path: Path, output_path: Path, version: str) -> Path:
    if args.log_path:
        return Path(args.log_path)
    if input_path.name != 'TestCases.json' or output_path.name != 'TestCases.json':
        return output_path.with_suffix('.log')
    log_dest_name = 'Original.log' if version == 'old' else 'NewExecution.log'
    return input_path.parent / log_dest_name


def move_execution_log(log_dest_path: Path) -> None:
    log_source_path = Path('./log/IRES.log')
    log_dest_path.parent.mkdir(parents=True, exist_ok=True)
    logger.remove()
    move_and_clear_log(log_source_path, log_dest_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Execute Appium test actions from TestCases JSON and enrich execution fields.',
    )
    parser.add_argument('--app-name', required=True, help='App name configured in config/app.yaml')
    parser.add_argument('--input-path', help='Input TestCases JSON path. Default: output/{app}/TestCases.json')
    parser.add_argument('--output-path', help='Output JSON path. Default: overwrite input path')
    parser.add_argument('--log-path', help='Execution log path. Default: Original.log for normal TestCases.json, otherwise <output>.log')
    parser.add_argument('--version', choices=['old', 'new'], default='old', help='Execution field prefix')
    parser.add_argument('--skip-install', action='store_true', help='Skip uninstall/install APK step')
    parser.add_argument('--skip-pre-script', action='store_true', help='Skip version pre-script step')
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_path = Path(args.input_path) if args.input_path else Path('output') / args.app_name / 'TestCases.json'
    output_path = Path(args.output_path) if args.output_path else input_path
    log_path = resolve_log_path(args, input_path, output_path, args.version)

    setup_logger()
    runner = TestCaseJsonRunner(args.app_name, input_path, output_path, args.version)
    logger.info('=====================================================')
    logger.info(f'APP: {runner.app_config["app_name"]}')
    logger.info(f'Input JSON: {input_path}')
    logger.info(f'Output JSON: {output_path}')
    logger.info(f'Execution log: {log_path}')
    logger.info(f'Execution version: {args.version}')

    run_pre_commands(runner.app_config)
    if not args.skip_install:
        install_app(runner)
    if not args.skip_pre_script:
        run_pre_script(runner)

    runner.load()
    runner.normalize_testcases()
    start_time = timeit.default_timer()
    try:
        runner.execute()
        end_time = timeit.default_timer()
        logger.info(f'JSON Execution Time: {end_time - start_time} seconds.')
    except Exception:
        end_time = timeit.default_timer()
        logger.exception(f'JSON execution failed after {end_time - start_time} seconds.')
        raise
    finally:
        runner.save()
        move_execution_log(log_path)


if __name__ == '__main__':
    main()
