import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver import WebElement
from appium.webdriver.common.appiumby import AppiumBy
from loguru import logger
from omegaconf import OmegaConf
from selenium.webdriver import ActionChains

from gui_state import GUIState
from llm import LLM
from memory import TUMemory, AppMemory
from prompt import construct_tu_repair_prompt, construct_screen_widget_image_desc_prompt
from reflector import Reflector
from test_unit import TestUnit
from util import Util


class TestRepairer:
    def __init__(self, app_folder_path: str, desired_caps: dict, app_name: str):
        self.testcase_enhanced_3_path = app_folder_path + '/TestCases_enhanced_3.json'
        self.testcase_enhanced_4_path = app_folder_path + '/TestCases_enhanced_4.json'
        self.testcase_enhanced_5_path = app_folder_path + '/TestCases_enhanced_5.json'
        self.desired_caps = desired_caps
        self.app_name = app_name
        # e.g. output/A2DP
        self.app_folder_path = app_folder_path
        self.driver = None

        self.llm = LLM()
        self.reflector = Reflector(self.llm)
        self.tu_memory = TUMemory()
        self.app_memory = AppMemory()

        # load the configuration
        apps_config = OmegaConf.load('config/app.yaml')['App']
        self.app_config = apps_config[app_name]
        self.env_config = OmegaConf.load('config/env.yaml')['Appium']
        self.parameters_config = OmegaConf.load('config/parameters.yaml')['Parameters']
        logger.remove()
        log_format = '<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>Line {line: >4} - {file: <20}:</cyan> <level>{message}</level>'
        logger.add(sys.stderr, format=log_format, colorize=True, backtrace=True, diagnose=True)
        logger.add('log/TUSR.log', format=log_format, colorize=False, backtrace=True, diagnose=True)
        logger.info('=====================================================')
        logger.info('APP: {app_name}'.format(app_name=self.app_config['app_name']))
        self.desired_caps = Util.generate_desired_caps(self.app_config, self.env_config)

    def relaunch_device(self, driver: webdriver.Remote)-> webdriver.Remote:
        """Relaunch the device.

        Args:
            driver: The appium driver.

        Returns:
            driver
        """
        appium_server_url = 'http://localhost:4723'
        try:
            driver.terminate_app(self.desired_caps['appPackage'])
            time.sleep(5)
        except Exception as e:
            driver = webdriver.Remote(appium_server_url, options=UiAutomator2Options().load_capabilities(self.desired_caps))
            time.sleep(8)
            driver.terminate_app(self.desired_caps['appPackage'])
            print(e)
        driver.activate_app(self.desired_caps['appPackage'])
        driver.wait_activity(self.desired_caps['appActivity'], timeout=30)
        return driver

    def connect_device(self, test_index:int) -> webdriver.Remote:
        """Launch the app

        Args:
            test_index: The index of the test case.

        Returns:
            driver: The appium driver.
        """
        appium_server_url = 'http://localhost:4723'
        driver = webdriver.Remote(appium_server_url, options=UiAutomator2Options().load_capabilities(self.desired_caps))
        time.sleep(8)
        if test_index != 0:
            try:
                driver.terminate_app(self.desired_caps['appPackage'])
                time.sleep(5)
            except Exception as e:
                driver.terminate_app(self.desired_caps['appPackage'])
                print(e)
        driver.activate_app(self.desired_caps['appPackage'])
        driver.wait_activity(self.desired_caps['appActivity'], timeout=30)
        return driver

    def get_relevant_experience(self, current_gui_state: GUIState) -> str:
        """Get the relevant experience from the two-level memory.

        Args:
            current_gui_state:

        Returns:
            relevant_experience
        """
        tu_experience = self.tu_memory.get_tu_experience()
        app_experience = self.app_memory.get_app_experience(self.tu_memory.tu, current_gui_state)
        if tu_experience == '' and app_experience == '':
            return ''
        elif tu_experience != '' and app_experience == '':
            relevant_experience = f'{tu_experience}'
        elif tu_experience == '' and app_experience != '':
            relevant_experience = f'{app_experience}'
        else:
            relevant_experience = f'{tu_experience}\n{app_experience}'
        return relevant_experience

    def find_element(self, widget: dict, driver: webdriver.Remote) -> WebElement | None:
        """Find the Appium element from the give widget dict.

        Args:
            widget: The widget dict.
            driver: The appium driver.

        Returns:
            The Appium element.
        """
        el = None
        if widget == {}:
            return None
        widget_id = widget['resource-id'] if 'resource-id' in widget else ''
        widget_class = widget['class'] if 'class' in widget else ''
        text = widget['text'] if 'text' in widget else ''
        content_desc = widget['content-desc'] if 'content-desc' in widget else ''
        bounds = widget['bounds'] if 'bounds' in widget else ''

        if Util.is_coordinate_format(bounds):
            ui_selector = f'new UiSelector().className("{widget_class}")'
            el_list = driver.find_elements(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
            for el in el_list:
                if el.get_attribute('bounds') == bounds:
                    return el

        candidate_elements = {}
        if widget_id != '' and text != '':
            ui_selector = f'new UiSelector().resourceId("{widget_id}").text("{text}")'
            el = driver.find_element(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
            # set priority, the lower value, the higher priority
            candidate_elements[el] = 1

        elif widget_id != '':
            ui_selector = f'new UiSelector().resourceId("{widget_id}").className("{widget_class}")'
            el = driver.find_element(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
            candidate_elements[el] = 2

        elif widget_id == '':
            if text != '':
                ui_selector = f'new UiSelector().className("{widget_class}").text("{text}")'
                el = driver.find_element(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
                candidate_elements[el] = 3

            elif content_desc != '':
                ui_selector = f'new UiSelector().className("{widget_class}").description("{content_desc}")'
                el = driver.find_element(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
                candidate_elements[el] = 3

            elif widget_class != '':
                ui_selector = f'new UiSelector().className("{widget_class}")'
                el = driver.find_element(by=AppiumBy.ANDROID_UIAUTOMATOR, value=ui_selector)
                candidate_elements[el] = 4

        candidate_elements = sorted(candidate_elements.items(), key=lambda x: x[1], reverse=False)
        for candidate_element in candidate_elements:
            if candidate_element[0] is not None:
                el = candidate_element[0]
                break

        return el

    def execute_action(self, driver: webdriver.Remote, action: dict):
        """Execute the given action.

        Args:
            driver: The appium driver.
            action: The action dict.

        Returns:
            error_feedback: The error feedback.
            driver: The appium driver.
        """
        error_feedback = ''
        logger.info(f'Executing action {action}')
        event = action['event']
        input_value = action['input']
        widget = action['widget']
        action_desc = action['action_desc']
        package_before, _ = Util.get_current_package_and_activity()
        try:
            el = self.find_element(widget, driver)
        except Exception as e:
            logger.error(f'Failed to find element {widget}')
            return f'Failed to find element {widget}', driver
        error_feedback = ''
        try:
            # [click, long_click, back, clear, input, enter, swipe_right, swipe_left, scroll_up, scroll_down]
            match event:
                case 'click':
                    if el is None:
                        error_feedback = f'Executing "{action_desc}" failed since the chosen element does not exist.'
                    else:
                        el.click()
                case 'long_click':
                    if el is None:
                        error_feedback = f'Executing "{action_desc}" failed since the chosen element does not exist.'
                    else:
                        ac = ActionChains(driver)
                        ac.w3c_actions.pointer_action.click_and_hold(el)
                        ac.w3c_actions.pointer_action.pause(2)
                        ac.w3c_actions.pointer_action.release()
                        ac.perform()
                case 'back':
                    driver.back()
                case 'clear':
                    if el is None:
                        error_feedback = f'Executing "{action_desc}" failed since the chosen element does not exist.'
                    else:
                        el.clear()
                case 'input':
                    if el is None:
                        error_feedback = f'Executing "{action_desc}" failed since the chosen element does not exist.'
                    else:
                        el.send_keys(input_value)
                case 'enter':
                    driver.press_keycode(66)
                case 'swipe_right':
                    if el is None:
                        driver.swipe(200, 960, 800, 960, 500)
                    else:
                        rect = el.rect
                        start_x, start_y, end_x, end_y = rect['x'] + rect['width'] / 4, rect['y'] + rect['height'] / 2, \
                                                         rect['x'] + rect['width'] * 3 / 4, rect['y'] + rect[
                                                             'height'] / 2
                        driver.swipe(start_x, start_y, end_x, end_y, 500)
                case 'swipe_left':
                    if el is None:
                        driver.swipe(800, 960, 200, 960, 500)
                    else:
                        rect = el.rect
                        end_x, end_y, start_x, start_y = rect['x'] + rect['width'] * 3 / 4, rect['y'] + rect[
                            'height'] / 2, \
                                                         rect['x'] + rect['width'] / 4, rect['y'] + rect['height'] / 2
                        driver.swipe(start_x, start_y, end_x, end_y, 500)
                case 'scroll_up' | 'swipe_down':
                    driver.swipe(500, 400, 500, 1200, 500)
                case 'scroll_down' | 'swipe_up':
                    driver.swipe(500, 1000, 500, 200, 500)
                case _:
                    if event == '':
                        error_feedback = 'Do not generate empty event when the repair is not complete.'
                    else:
                        error_feedback = f'Unsupported event {event}. Please choose from [click, long_click, back, clear, input, enter, swipe_right, swipe_left, scroll_up, scroll_down]'
                    logger.error(error_feedback)
                    self.app_memory.add_to_knowledge_base(error_feedback)
        except Exception as e:
            error_feedback = self.generate_error_feedback_when_exception(event, widget)
            logger.error(error_feedback)
            return error_feedback, driver
        time.sleep(self.parameters_config['action_sleep_interval'])
        package_now, _ = Util.get_current_package_and_activity()
        if package_before != package_now:
            error_feedback = self.generate_error_feedback_after_execution(event)
        if error_feedback != '':
            logger.error(error_feedback)
        return error_feedback, driver

    def generate_error_feedback_after_execution(self, event: str) -> str:
        """Get error feedback after execution. Detect whether the back action will exit the app.

        Args:
            event: The event.

        Returns:
            error_feedback: The error feedback.
        """
        error_feedback = ''
        desired_package = self.desired_caps['appPackage']
        current_package, _ = Util.get_current_package_and_activity()
        if desired_package != current_package and event == 'back':
            error_feedback = 'Warning: Performing back action would exit the app.'
        return error_feedback

    def generate_error_feedback_when_exception(self, event: str, widget: dict) -> str:
        """Get error feedback when exception.

        Args:
            event:  The event.
            widget: The widget dict

        Returns:
            error_feedback: The error feedback stored in app-level memory
        """
        error_feedback = ''
        if event in ['scroll_down', 'scroll_up']:
            error_feedback = f'You cannot perform {event} on this GUI state'
        elif event in ['click', 'long_click', 'swipe_right', 'swipe_left', 'clear', 'input']:
            error_feedback = f'You cannot perform {event} on the {widget}'
        return error_feedback


    def initialize_gui_state(self,screenshot_path:str, xml_path:str, driver:webdriver.Remote) -> GUIState:
        """Initialize the GUI state, the attempt here is not retry mechanism, but to handle to Appium initialization problem

        Args:
            screenshot_path: The path to store the screenshot.
            xml_path:        The path to store the xml file
            driver:          The Appium driver

        Returns:
            gui_state: The GUI state.
        """
        max_attempts = 3
        gui_state = None
        attempt = 0
        while attempt < max_attempts:
            try:
                gui_state = GUIState(screenshot_path, xml_path, driver)
                break
            except Exception as e:
                attempt += 1
                logger.error(f'Failed to initialize GUI state (attempt {attempt}/{max_attempts}): {str(e)}')

                if attempt < max_attempts:
                    driver = self.relaunch_device(driver)
                else:
                    logger.critical(f'All {max_attempts} attempts failed to initialize GUI state')

        if not gui_state:
            raise RuntimeError('GUIState initialization failed after all attempts')
        return gui_state

    def repair_tu(self, driver:webdriver.Remote, test_unit_action_list:list, repair_action_index:int, repair_testcase_folder_path:str, tu_index: int,
                  testcase:dict) -> tuple[str, int]:
        """Repair TU.

        Args:
            driver:                      The Appium driver.
            test_unit_action_list:       The test unit action list.
            repair_action_index:         The repair action index for the whole testcase.
            repair_testcase_folder_path: The repair testcase folder path.
            tu_index:                    The tu index in the current testcase.
            testcase:                    The testcase dict.

        Returns:

        """
        self.tu_memory.reset_repair_action_list()
        self.tu_memory.reset_repair_action_desc_list()
        tu = TestUnit(test_unit_action_list)
        self.tu_memory.tu = tu
        tu_len = tu.get_len()
        logger.info(f'Original TU length: {tu_len}')
        logger.info(f'Original TU: {tu.get_desc()}')
        last_tu = None
        if len(testcase) != 1:
            if 1 <= tu_index < len(testcase):
                last_tu = TestUnit(testcase[tu_index - 1])
            next_tu = None
            if tu_index < len(testcase) - 1:
                next_tu = TestUnit(testcase[tu_index + 1])
        else:
            last_tu = None
            next_tu = None
        completeness = 'no'
        repair_action_number = 0
        screenshot_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_number + repair_action_index)}.png'
        xml_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_number + repair_action_index)}.xml'
        gui_state = self.initialize_gui_state(screenshot_path, xml_path, driver)
        self.add_image_desc_for_special_widget(gui_state)

        while repair_action_number < (tu_len * 3):
            # update tu memory
            self.tu_memory.add_gui_state(gui_state)

            experience = self.get_relevant_experience(gui_state)
            old_complete_widget_list = tu.get_old_tu_complete_widget_list()
            query_prompt = construct_tu_repair_prompt(tu, gui_state, self.tu_memory, experience,
                                                      old_complete_widget_list, last_tu, next_tu)
            response = self.llm.query_with_retry(query_prompt)
            response_dict = self.analyze_action_response(response)
            action = {'event': response_dict['event'], 'widget': response_dict['widget'],
                      'input': response_dict['input'], 'action_desc': response_dict['action_desc']}
            widget_index = response_dict['widget']
            action_desc = response_dict['action_desc']
            completeness = response_dict['completeness']
            if completeness == 'yes':
                break
            action['widget'] = self.get_widget_from_index(action, gui_state.widget_list)
            logger.debug(f'Original widget: {action["widget"]}')

            env_feedback, driver = self.execute_action(driver, action)
            if 'Failed to find element' in env_feedback:
                env_feedback = f'Widget indexed {widget_index} does not exist in the current screen. '

            repair_action_number += 1
            screenshot_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_number + repair_action_index)}.png'
            xml_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_number + repair_action_index)}.xml'
            gui_state_before = gui_state
            gui_state = self.initialize_gui_state(screenshot_path, xml_path, driver)

            self.add_image_desc_for_special_widget(gui_state)
            # update app memory
            self.app_memory.add_to_dtg(gui_state_before, gui_state, action, action_desc)
            if self.is_action_fail(env_feedback):
                logger.info(f'Add action fail experience {env_feedback}')
                gui_state.experience.append(env_feedback)
                continue

            self.tu_memory.add_action(action, action_desc)
            self.tu_memory.add_observation(response_dict['observation'])
            self.tu_memory.add_thought(response_dict['thought'])
        # update tu memory
        self.tu_memory.add_gui_state(gui_state)
        return completeness, repair_action_number

    def add_image_desc_for_special_widget(self, gui_state: GUIState) -> None:
        """Add image desc for special widget.

        Args:
            gui_state: The GUI state.

        Returns:

        """

        try:
            if self.app_memory.has_node(gui_state):
                gui_state.widget_list = self.app_memory.get_node(gui_state).widget_list
                return

            need_generate = False
            for widget in gui_state.widget_list:
                if Util.is_empty_widget(widget):
                    need_generate = True
                    break
                elif Util.is_special_widget(widget):
                    need_generate = True
                    break
            if not need_generate:
                return
            query_prompt = construct_screen_widget_image_desc_prompt(gui_state)
            response = self.llm.query(query_prompt)
            self.handle_screen_widget_image_desc(response, gui_state)
        except Exception as e:
            logger.error(f'Failed to add image desc for special widget.')

    def handle_screen_widget_image_desc(self, response: str, gui_state: GUIState) -> None:
        """Handle the screen widget image desc from the LLM response.

        Args:
            response:  The LLM response.
            gui_state: The GUI state.
        """
        if response == '[]':
            logger.warning('No image desc for current screen.')
            return
        logger.info(f'Generate image desc for current screen: {response}')
        logger.info(f'widget length: {len(gui_state.widget_list)}')
        response = response.strip()
        response = self.filter_label(response)
        if response[0] == '[' and response[-1] == ']':
            response = response[1:-1]
        widget_image_desc_list = response.split(',')
        for widget_image_desc in widget_image_desc_list:
            widget_index = widget_image_desc.split(':')[0].strip()
            if widget_index[0] == '<':
                widget_index = widget_index[1:]
            widget_index = int(widget_index)
            if widget_index >= len(gui_state.widget_list):
                continue
            widget_image_desc = widget_image_desc.split(':')[1].strip()
            if widget_image_desc[-1] == '>':
                widget_image_desc = widget_image_desc[:-1]
            gui_state.widget_list[widget_index]['image_desc'] = widget_image_desc

    def get_widget_from_index(self, action:dict, widget_list:list):
        """
        Get the widget from the widget list.

        Args:
            action:      The action.
            widget_list: The widget list.

        Returns:

        """
        widget_index = action['widget']
        if widget_index == '':
            return {}
        if widget_index != -1 and widget_index < len(widget_list):
            widget = widget_list[widget_index]
        else:
            widget = {}
        return widget

    def filter_label(self, s: str) -> str:
        """Filter the label generated by GLM-4.5V

        Args:
            s: original response string

        Returns:
            filtered response
        """
        s = s.replace('<|begin_of_box|>', '')
        s = s.replace('<|end_of_box|>', '')
        return s

    def filter_response(self, s: str) -> str:
        """Filter the response to correct the format

        Args:
            s: the original response string

        Returns:
            filtered response string
        """
        if s == '':
            return ''
        index = s.index(':')
        s = s[index + 1:].strip()
        if s[0] == '{' and s[-1] == '}':
            s = s[1:-1]
        if s == '':
            return ''
        # Widget:{16} (CANCEL button)
        if '{' in s and '}' in s and '(' in s and ')' in s:
            s = s.split('}')[0][1:]
        if s[0] == '"' and s[-1] == '"':
            s = s[1:-1]
        return s

    def analyze_action_response(self, action_response: str) -> dict:
        """Analyze the action response to extract the original TU, observation, thought, and completeness.

        Args:
            action_response: The action response.

        Returns:
            The action response dict.
        """
        action_response = self.filter_label(action_response)

        original_tu_match = re.search(r'Original TU:\s*[^\n]+', action_response)
        original_tu = original_tu_match.group(0).strip() if original_tu_match else ""
        original_tu = self.filter_response(original_tu)

        observation_match = re.search(r'Observation:\s*[^\n]+', action_response)
        observation = observation_match.group(0).strip() if observation_match else ""
        observation = self.filter_response(observation)

        thought_match = re.search(r'Thought:\s*\{[^}]+}', action_response)
        thought = thought_match.group(0).strip() if thought_match else ""
        thought = self.filter_response(thought)

        completeness_match = re.search(r'Completeness:\s*[^\n]+', action_response)
        completeness = completeness_match.group(0).strip() if completeness_match else ""
        completeness = self.filter_response(completeness)
        if completeness == 'no':
            event_match = re.search(r'Event:\s*[^\n]+', action_response)
            event = event_match.group(0).strip() if event_match else ""
            event = self.filter_response(event)

            widget_match = re.search(r'Widget:\s*[^\n]+', action_response)
            widget = widget_match.group(0).strip() if widget_match else ""
            widget = self.filter_response(widget)
            if widget != '':
                widget = int(widget)

            input_match = re.search(r'Input:\s*[^\n]+', action_response)
            input_value = input_match.group(0).strip() if input_match else ""
            input_value = self.filter_response(input_value)

            desc_match = re.search(r'Action_Description:\s*[^\n]+', action_response)
            action_desc = desc_match.group(0).strip() if desc_match else ""
            action_desc = self.filter_response(action_desc)
        else:
            event = ''
            widget = ''
            input_value = ''
            action_desc = ''
        logger.info('===================LLM Response======================')
        logger.info(f'Original TU: {original_tu}')
        logger.info(f'Observation: {observation}')
        logger.info(f'Thought: {thought}')
        logger.info(f'Completeness: {completeness}')
        logger.info(f'Event: {event}')
        logger.info(f'Widget: {widget}')
        logger.info(f'Input: {input_value}')
        logger.info(f'Action_Description: {action_desc}')
        logger.info('=====================================================')
        result = {
            'original_tu': original_tu,
            'observation': observation,
            'thought': thought,
            'completeness': completeness,
            'event': event,
            'widget': widget,
            'input': input_value,
            'action_desc': action_desc,
        }

        return result

    def is_action_fail(self, env_feedback: str) -> bool:
        """Judge whether the action fails.

        Args:
            env_feedback: The environment feedback.

        Returns:
            True if the action fails, False otherwise.
        """
        if env_feedback == '':
            return False
        return True

    def execute_action_list(self, driver:webdriver.Remote, repaired_action_list_testcase:list) -> None:
        """Execute the input action list.

        Args:
            driver:                          The Appium driver.
            repaired_action_list_testcase:   The repaired action list.

        """
        # These actions have been executed, so the widget field is dict not the widget index
        for action in repaired_action_list_testcase:
            _, driver = self.execute_action(driver, action)

    def rename_failed_repair_action_list(self, repair_testcase_folder_path, repair_action_number, retry_time, tu_index,
                                         repair_action_index):
        """Rename the failed repaired action list's xml and screenshots

        Args:
            repair_testcase_folder_path: The repair testcase folder path.
            repair_action_number:        The repair action number.
            retry_time:                  The time of the current retry.
            tu_index:                    The index of the current TU.
            repair_action_index:         The index of the current repair action.

        Returns:

        """
        for index in range(repair_action_number):
            screenshot_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_index + index)}.png'
            xml_path = f'{repair_testcase_folder_path}/tu-{tu_index}-{str(repair_action_index + index)}.xml'
            new_screenshot_path = screenshot_path.replace('.png', f'-retry_{retry_time}.png')
            new_xml_path = xml_path.replace('.xml', f'-retry_{retry_time}.xml')
            os.rename(screenshot_path, new_screenshot_path)
            os.rename(xml_path, new_xml_path)

    def is_app_launched(self):
        """Determine if the app is launched.

        Returns:
            True if the app is launched, False otherwise.

        """
        package, _ = Util.get_current_package_and_activity()
        valid_list = ['com.android.gallery3d', 'com.android.camera', 'org.chromium.webview_shell',
                      'com.android.contacts', 'com.android.documentsui']
        if package in valid_list:
            return True
        if package == self.desired_caps['appPackage']:
            return True
        return False

    def repair_testcase(self):
        """Repair all the testcase for one app."""

        with open(self.testcase_enhanced_5_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
        for index, testcase in enumerate(testcase_list):
            testcase_start_time = time.time()
            logger.info('\n')
            logger.info('***************************************************')
            logger.info(f'==============Repair Testcase {index}=============')
            driver = self.connect_device(index)
            # e.g. output/A2DP/1_
            repair_testcase_folder_path = f'{self.app_folder_path}/{str(index + 1)}_'
            shutil.rmtree(repair_testcase_folder_path, ignore_errors=True)
            os.makedirs(repair_testcase_folder_path)
            repair_action_index = 0
            # all the repaired test actions so far for this testcase
            repaired_action_list_testcase = []
            for tu_index, test_unit_action_list in enumerate(testcase):
                logger.info(f'============Repair Test Unit {tu_index}===========')
                if not self.is_app_launched():
                    logger.debug('App is not launched, launch it.')
                    driver.activate_app(self.desired_caps['appPackage'])
                    time.sleep(1)
                complete_thought, repair_action_number = self.repair_tu(driver, test_unit_action_list,
                                                                        repair_action_index,
                                                                        repair_testcase_folder_path, tu_index, testcase)
                if complete_thought == 'yes':
                    repair_action_index += repair_action_number
                    repaired_action_list_testcase.extend(self.tu_memory.repair_action_list)
                    self.app_memory.last_repaired_tu = TestUnit(self.tu_memory.repair_action_list)
                    logger.info('=====================================================')
                    logger.info('Test Unit Repair Succeed')
                    logger.info(f'Original Test Unit: {test_unit_action_list}')
                    test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if 'action_desc' in x]
                    logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                    logger.info(f'Repaired Test Unit: {self.tu_memory.repair_action_list}')
                    logger.info(f'Repaired Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                    logger.info('=====================================================')
                else:
                    # TU Fail Info ---> Reflector ---> TU Memory ---> Retry
                    retry_time = 0
                    while retry_time < self.parameters_config['max_repair_try']:

                        logger.info('=====================================================')
                        logger.info(f'Repair Failed. Start Reflection and Retry for Time: {retry_time}.')

                        reflective_text = self.reflector.reflect(self.tu_memory)
                        self.tu_memory.add_reflective_text(reflective_text)
                        logger.info(f'Reflected Test Unit: {reflective_text}')
                        # Relaunch the app, re-execute the repaired actions for this test case
                        driver = self.relaunch_device(driver)
                        # rename those failed screenshots
                        self.rename_failed_repair_action_list(repair_testcase_folder_path, repair_action_number,
                                                              retry_time, tu_index, repair_action_index)
                        logger.info(f'State restore by executing {repaired_action_list_testcase}')
                        self.execute_action_list(driver, repaired_action_list_testcase)
                        complete_thought, repair_action_number = self.repair_tu(driver, test_unit_action_list,
                                                                                repair_action_index,
                                                                                repair_testcase_folder_path,
                                                                                tu_index, testcase)
                        if complete_thought == 'yes':
                            logger.info('=====================================================')
                            logger.info(f'Repair Succeed after Reflection and Retry for Time: {retry_time}.')
                            logger.info(f'Original Test Unit: {test_unit_action_list}')
                            test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if
                                                          'action_desc' in x]
                            logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                            logger.info(f'Repaired Test Unit: {self.tu_memory.repair_action_list}')
                            logger.info(f'Repaired Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                            logger.info('=====================================================')
                            break
                        retry_time += 1
                    repair_action_index += repair_action_number
                    if complete_thought == 'no':
                        logger.info('=====================================================')
                        logger.info(f'Repair Failed.')
                        logger.info(f'Original Test Unit: {test_unit_action_list}')
                        test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if
                                                      'action_desc' in x]
                        logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                        logger.info(f'Failed Repaired Test Unit: {self.tu_memory.repair_action_list}')
                        logger.info(f'Failed Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                        logger.info('=====================================================')
            driver.quit()
            time.sleep(1)
            testcase_end_time = time.time()
            testcase_time = testcase_end_time - testcase_start_time
            logger.info(f'Testcase {index} repair time: {testcase_time}')


    def repair_testcase_by_index(self, testcase_index):
        """Repair the testcase by index.

        Args:
            testcase_index: The index of the testcase.

        """
        with open(self.testcase_enhanced_5_path, 'r', encoding='utf-8') as f:
            testcase_start_time = time.time()
            testcase = json.load(f)['testcase_list'][testcase_index]
            logger.info('\n')
            logger.info('***************************************************')
            logger.info(f'==============Repair Testcase {testcase_index}=============')
            driver = self.connect_device(testcase_index)
            # e.g. output/A2DP/1_
            repair_testcase_folder_path = f'{self.app_folder_path}/{str(testcase_index + 1)}_'
            shutil.rmtree(repair_testcase_folder_path, ignore_errors=True)
            os.makedirs(repair_testcase_folder_path)
            repair_action_index = 0
            # all the repaired test actions so far for this testcase
            repaired_action_list_testcase = []
            for tu_index, test_unit_action_list in enumerate(testcase):
                logger.info(f'============Repair Test Unit {tu_index}===========')
                if not self.is_app_launched():
                    logger.debug('App is not launched, launch it.')
                    driver.activate_app(self.desired_caps['appPackage'])
                    driver.wait_activity(self.desired_caps['appActivity'], timeout=30)
                complete_thought, repair_action_number = self.repair_tu(driver, test_unit_action_list,
                                                                        repair_action_index,
                                                                        repair_testcase_folder_path, tu_index, testcase)
                if complete_thought == 'yes':
                    repair_action_index += repair_action_number
                    repaired_action_list_testcase.extend(self.tu_memory.repair_action_list)
                    self.app_memory.last_repaired_tu = TestUnit(self.tu_memory.repair_action_list)
                    logger.info('=====================================================')
                    logger.info('Test Unit Repair Succeed')
                    logger.info(f'Original Test Unit: {test_unit_action_list}')
                    test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if 'action_desc' in x]
                    logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                    logger.info(f'Repaired Test Unit: {self.tu_memory.repair_action_list}')
                    logger.info(f'Repaired Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                    logger.info('=====================================================')
                else:
                    # TU Fail Info ---> Reflector ---> TU Memory ---> Retry
                    retry_time = 0
                    while retry_time < self.parameters_config['max_repair_try']:

                        logger.info('=====================================================')
                        logger.info(f'Repair Failed. Start Reflection and Retry for Time: {retry_time}.')

                        reflective_text = self.reflector.reflect(self.tu_memory)
                        self.tu_memory.add_reflective_text(reflective_text)
                        logger.info(f'Reflected Test Unit: {reflective_text}')
                        # Relaunch the app, re-execute the repaired actions for this test case
                        driver = self.relaunch_device(driver)
                        # rename those failed screenshots
                        self.rename_failed_repair_action_list(repair_testcase_folder_path, repair_action_number,
                                                              retry_time, tu_index, repair_action_index)
                        logger.info(f'State restore by executing {repaired_action_list_testcase}')
                        self.execute_action_list(driver, repaired_action_list_testcase)
                        complete_thought, repair_action_number = self.repair_tu(driver, test_unit_action_list,
                                                                                repair_action_index,
                                                                                repair_testcase_folder_path,
                                                                                tu_index, testcase)
                        if complete_thought == 'yes':
                            repair_action_index += repair_action_number
                            logger.info('=====================================================')
                            logger.info(f'Repair Succeed after Reflection and Retry for Time: {retry_time}.')
                            logger.info(f'Original Test Unit: {test_unit_action_list}')
                            test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if
                                                          'action_desc' in x]
                            logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                            logger.info(f'Repaired Test Unit: {self.tu_memory.repair_action_list}')
                            logger.info(f'Repaired Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                            logger.info('=====================================================')
                            break
                        retry_time += 1
                    repair_action_index += repair_action_number
                    if complete_thought == 'no':
                        logger.info('=====================================================')
                        logger.info(f'Repair Failed.')
                        logger.info(f'Original Test Unit: {test_unit_action_list}')
                        test_unit_action_desc_list = [x['action_desc'] for x in test_unit_action_list if
                                                      'action_desc' in x]
                        logger.info(f'Original Test Unit Description: {test_unit_action_desc_list}')
                        logger.info(f'Failed Repaired Test Unit: {self.tu_memory.repair_action_list}')
                        logger.info(f'Failed Test Unit Description: {self.tu_memory.repair_action_desc_list}')
                        logger.info('=====================================================')
            driver.quit()
            time.sleep(1)
            testcase_end_time = time.time()
            testcase_time = testcase_end_time - testcase_start_time
            logger.info(f'Testcase {testcase_index} repair time: {testcase_time}')


if __name__ == '__main__':
    app_name = 'A2DP'
    app_folder_path = f'output/{app_name}'
    apps_config = OmegaConf.load('config/app.yaml')['App']
    app_config = apps_config[app_name]
    env_config = OmegaConf.load('config/env.yaml')['Appium']
    desired_caps = Util.generate_desired_caps(app_config, env_config)
    # uninstall the old app and re-install the old app with all the permissions
    if 'new_appPackage' in app_config:
        subprocess.call(['adb', '-s', 'emulator-5554', 'uninstall', app_config['new_appPackage']], shell=True)
    else:
        subprocess.call(['adb', '-s', 'emulator-5554', 'uninstall', app_config['appPackage']], shell=True)
    time.sleep(10)
    subprocess.call(['adb', '-s', 'emulator-5554', 'install', '-g', app_config['new_apk_path']], shell=True)
    time.sleep(10)
    test_repairer = TestRepairer(app_folder_path, desired_caps, app_name)
    start_time = time.time()
    test_repairer.repair_testcase()
    end_time = time.time()
    time_cost = end_time - start_time
    logger.info(f'Repair Time Cost: {time_cost}')
    log_source_path = Path('./log/TUSR.log')
    log_dest_path = Path('./output') / app_name / 'TUSR.log'
    logger.remove()
    Util.move_and_clear_log(log_source_path, log_dest_path)


