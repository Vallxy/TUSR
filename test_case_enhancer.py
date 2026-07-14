import json
import re
import sys
import time
from pathlib import Path

from loguru import logger
from omegaconf import OmegaConf

from llm import LLM
from prompt import construct_action_desc_prompt, construct_split_prompt, construct_widget_image_desc_prompt
from test_unit import TestUnit
from util import Util


class TestCaseEnhancer:
    def __init__(self, log_path, testcase_path):
        self.llm = LLM()
        self.log_path = log_path
        self.testcase_path = testcase_path
        # 1. with image desc
        self.testcase_enhanced_1_path = self.testcase_path.replace('.json', '_enhanced_1.json')
        # 2. with action intention
        self.testcase_enhanced_2_path = self.testcase_path.replace('.json', '_enhanced_2.json')
        # 3. with test unit split
        self.testcase_enhanced_3_path = self.testcase_path.replace('.json', '_enhanced_3.json')
        # 4. abandoned path
        self.testcase_enhanced_4_path = self.testcase_path.replace('.json', '_enhanced_4.json')
        # 5. with heuristic
        self.testcase_enhanced_5_path = self.testcase_path.replace('.json', '_enhanced_5.json')
        self.testcase_stepwise_path = self.testcase_path.replace('.json', '_stepwise.json')
        self.time_path = self.testcase_path.replace('TestCases.json', 'time.txt')
        self.token_path = self.testcase_path.replace('TestCases.json', 'token.txt')
        # initialize logger
        log_format = '<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>Line {line: >4} - {file: <20}:</cyan> <level>{message}</level>'
        logger.add(sys.stderr, format=log_format, colorize=True, backtrace=True, diagnose=True)
        logger.add('log/enhancer.log', format=log_format, colorize=False, backtrace=True, diagnose=True)

    def filter_label(self, s: str) -> str:
        s = s.replace('<|begin_of_box|>', '')
        s = s.replace('<|end_of_box|>', '')
        return s


    def handle_action_desc(self, response: str) -> str:
        """Handle the action description response in the format <description: xxx>.

        Args:
            response: The raw response text from the LLM model.

        Returns:
            The extracted action description.
        """
        response = self.filter_label(response)
        pattern = r'description:([^>]+)'
        match = re.search(pattern, response)
        if match:
            result = match.group(1).strip()
        else:
            result = ''
        if result[0] == '[' and result[-1] == ']':
            result = result[1:-1]
        return result

    def enhance_testcase_with_log(self):
        """Add interactive element info from the log file."""
        # only interactive
        index = 0
        log_widget_list = Util.get_widgets_from_log(self.log_path)
        print(log_widget_list)
        with open(self.testcase_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
        for testcase in testcase_list:
            for test_action in testcase:
                # enhance interactive action to add concrete widget information
                if 'click' in test_action['action']:
                    test_action['old_element'] = log_widget_list[index]
                    index += 1
                elif 'clear' in test_action['action']:
                    test_action['old_element'] = log_widget_list[index]
                    index += 1
                elif 'send' in test_action['action']:
                    test_action['old_element'] = log_widget_list[index]
                    index += 1
                elif 'TouchAction(driver)' in test_action['action']:
                    test_action['old_element'] = log_widget_list[index]
                    index += 1
        with open(self.testcase_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': testcase_list}, f)

    def enhance_testcase_with_action_intention(self, input_path, output_path):
        """2. Add action description to the test case."""
        logger.info(f'===============================================')
        logger.info('Start Action Intention Enhancement')
        start_time = time.time()
        with open(input_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
            for testcase in testcase_list:
                for test_action in testcase:
                    # skip
                    if 'webdriver.Remote' in test_action['handle']:
                        continue
                    if 'time.sleep' in test_action['handle']:
                        continue
                    if 'press_keycode(66)' in test_action['handle']:
                        test_action['action_desc'] = 'Press Enter'
                        continue
                    if 'press_keycode(4)' in test_action['handle']:
                        test_action['action_desc'] = 'Press Back'
                        continue
                    query_prompt = construct_action_desc_prompt(test_action)
                    response = self.llm.query(query_prompt)
                    action_desc = self.handle_action_desc(response)
                    test_action['action_desc'] = action_desc
                    print(f'action_desc: {action_desc}')
        end_time = time.time()
        time_cost = end_time - start_time
        with open(self.time_path, 'a', encoding='utf-8') as f:
            f.write('action_desc: ' + str(time_cost) + '\n')
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': testcase_list}, f)

    def enhance_testcase_with_test_unit(self, input_path, output_path):
        with open(input_path, 'r', encoding='utf-8') as json_file:
            testcase_list = json.load(json_file)['testcase_list']
        logger.info(f'===============================================')
        logger.info('Start Test Unit Split')
        # Round 1 split
        start_time = time.time()
        split_testcase_list = []  # [[TestUnit],[]]
        for testcase in testcase_list:
            split_test_unit_list = []
            tu = TestUnit([])
            for test_action in testcase:
                if 'webdriver.Remote' in test_action['handle']:
                    tu.add_test_action(test_action)
                elif 'time.sleep' in test_action['handle']:
                    tu.add_test_action(test_action)
                else:
                    split_thought, split_reason = self.judge_action(tu, test_action)
                    test_action['split_thought'] = split_thought
                    test_action['split_reason'] = split_reason
                    if split_thought.lower() == 'no':
                        split_test_unit_list.append(tu)
                        tu = TestUnit([])
                        tu.add_test_action(test_action)
                    elif split_thought.lower() == 'yes':
                        tu.add_test_action(test_action)
                    else:
                        logger.error(f'split_thought: {split_thought}, split_reason: {split_reason}')
                        raise ValueError(f'split_thought')
            split_test_unit_list.append(tu)
            split_testcase_list.append(split_test_unit_list)
        end_time = time.time()
        time_cost = end_time - start_time
        with open(self.time_path, 'a', encoding='utf-8') as f:
            f.writelines('tu_split: ' + str(time_cost))
        split_testcase_list = self.convert_to_json(split_testcase_list)
        with open(output_path, "w", encoding='utf-8') as json_file:
            json.dump({'testcase_list': split_testcase_list}, json_file)

    def clear_action_regeneration(self,input_path, output_path):
        with open(input_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
            for testcase in testcase_list:
                for tu_action_list in testcase:
                    for test_action in tu_action_list:
                        # skip
                        if not 'clear' in test_action['action']:
                            continue
                        original_desc = test_action['action_desc']
                        query_prompt = construct_action_desc_prompt(test_action)
                        response = self.llm.query_with_retry(query_prompt)
                        action_desc = self.handle_action_desc(response)
                        test_action['action_desc'] = action_desc
                        print(f'Original Action Desc: {original_desc}')
                        print(f'Updated Action Desc: {action_desc}')
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': testcase_list}, f)

    def enhance_testcase_with_image_enhance(self, input_path, output_path):
        """1. Add image description if the old_element is empty."""
        logger.info(f'===============================================')
        logger.info('Start Image Enhancement')
        start_time = time.time()
        with open(input_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
            for testcase in testcase_list:
                for test_action in testcase:
                    if 'old_element' in test_action:
                        old_element = test_action['old_element']
                        resource_id = old_element['resource-id']
                        content_desc = old_element['content-desc']
                        text = old_element['text']
                        if resource_id == '' and content_desc == '' and text == '':
                            query_prompt = construct_widget_image_desc_prompt(test_action)
                            response = self.llm.query(query_prompt)
                            image_desc = Util.handle_image_desc(response)
                            test_action['image_desc'] = image_desc
                            logger.info(f'image_desc: {image_desc}')
        end_time = time.time()
        time_cost = end_time - start_time
        with open(self.time_path, 'a', encoding='utf-8') as f:
            f.write('image_desc: ' + str(time_cost) + '\n')
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': testcase_list}, f)

    def recognize_testcase_with_empty_old_element(self):
        has_empty_old_element = False
        with open(self.testcase_enhanced_3_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
            for index, testcase in enumerate(testcase_list):
                for test_unit_action_list in testcase:
                    for action in test_unit_action_list:
                        if 'old_element' not in action:
                            continue
                        old_element = action['old_element']
                        resource_id = old_element['resource-id']
                        content_desc = old_element['content-desc']
                        text = old_element['text']
                        if resource_id == '' and content_desc == '' and text == '':
                            has_empty_old_element = True
                            action_index = Path(action['screenshot_old_before_path']).stem
                            simple_action = {'handle': action['handle'],
                                             'action': action['action'],
                                             'action_index': action_index,

                                             }
                            print(f'{simple_action} | Test Case {index+1}')
        return has_empty_old_element


    def is_navigation_action(self, last_action):
        navigation_list = ['more options', 'open navigation drawer', 'open menu']
        if 'old_element' in last_action and last_action['old_element']['content-desc'].lower() in navigation_list:
            return True
        return False

    def generate_stepwise_testcase(self, input_path, output_path):
        with open(input_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
        stepwise_testcase_list = []
        for testcase in testcase_list:
            new_testcase = []

            for tu_index, tu_action_list in enumerate(testcase):
                # 1. Filter unwanted actions
                tu_action_list = [
                    action for action in tu_action_list
                    if 'webdriver.Remote' not in action['handle'] and 'time.sleep' not in action['handle']
                ]
                new_testcase.extend([[action] for action in tu_action_list])
            stepwise_testcase_list.append(new_testcase)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': stepwise_testcase_list}, f)





    def enhance_testcase_with_heuristic(self, input_path, output_path):
        with open(input_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']

        enhanced_list = []

        for testcase in testcase_list:
            new_testcase = []

            for tu_index, tu_action_list in enumerate(testcase):
                tu_action_list = [
                    action for action in tu_action_list
                    if 'webdriver.Remote' not in action['handle'] and 'time.sleep' not in action['handle']
                ]
                for action in tu_action_list:
                    if 'press_keycode(66)' in action['handle']:
                        action['action_desc'] = 'Press Enter'
                    if 'press_keycode(4)' in action['handle']:
                        action['action_desc'] = 'Press Back'

                # 2. Handle navigation action at the end
                if tu_action_list and self.is_navigation_action(tu_action_list[-1]):
                    last_action = tu_action_list.pop()
                    if tu_index + 1 < len(testcase):
                        testcase[tu_index + 1] = [last_action] + testcase[tu_index + 1]


                new_testcase.append(tu_action_list)
            enhanced_list.append(new_testcase)

        for testcase_index, testcase in enumerate(enhanced_list):
            new_testcase = [tu for tu in testcase if tu]  # skip empty TUs
            enhanced_list[testcase_index] = new_testcase

        for testcase_index, testcase in enumerate(enhanced_list):
            new_testcase = []

            for tu_index, tu_action_list in enumerate(testcase):
                if not tu_action_list:
                    continue

                new_tu_list = []
                current_tu = [tu_action_list[0]]

                for action in tu_action_list[1:]:
                    if (self.is_navigation_action(action) != self.is_navigation_action(current_tu[-1])) and self.is_navigation_action(action):
                        new_tu_list.append(current_tu)
                        current_tu = [action]
                    else:
                        current_tu.append(action)

                new_tu_list.append(current_tu)
                new_testcase.extend(new_tu_list)

            enhanced_list[testcase_index] = new_testcase

        for testcase_index, testcase in enumerate(enhanced_list):
            new_testcase = []

            for tu_index, tu_action_list in enumerate(testcase):
                if not tu_action_list:
                    continue

                new_tu_list = []
                current_tu = [tu_action_list[0]]

                for action in tu_action_list[1:]:
                    if (self.is_input_event(action) != self.is_input_event(current_tu[-1])) or (self.is_input_event(action) and self.is_input_event(current_tu[-1])):
                        new_tu_list.append(current_tu)
                        current_tu = [action]
                    else:
                        current_tu.append(action)

                new_tu_list.append(current_tu)
                new_testcase.extend(new_tu_list)

            enhanced_list[testcase_index] = new_testcase


        for testcase_index, testcase in enumerate(enhanced_list):
            new_testcase = []
            for tu_index, tu_action_list in enumerate(testcase):
                confirm_action_list = self.get_confirm_action_list(tu_action_list)
                if confirm_action_list and tu_index!=0:
                    new_testcase[-1].extend(confirm_action_list)
                    temp_list = tu_action_list[len(confirm_action_list):]
                    if temp_list != []:
                        new_testcase.append(temp_list)
                else:
                    new_testcase.append(tu_action_list)
            enhanced_list[testcase_index] = new_testcase


        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': enhanced_list}, f)

    def is_confirm_action(self,action):
        ok_list = ['ok', 'done', 'save', 'yes','confirm']
        cancel_list = ['cancel', 'no']
        if 'old_element' not in action:
            return False
        old_element = action['old_element']
        content_desc = old_element['content-desc']
        text = old_element['text']
        if content_desc.lower() in ok_list or text.lower() in ok_list:
            return True
        if content_desc.lower() in cancel_list or text.lower() in cancel_list:
            return True
        return False

    def get_confirm_action_list(self, tu_action_list):
        confirm_action_list = []
        for index, action in enumerate(tu_action_list):
            if self.is_confirm_action(action) and index == len(confirm_action_list):
                confirm_action_list.append(action)
            else:
                break
        return confirm_action_list


    def is_input_event(self, action):
        return 'send_key' in action['action'] or 'clear' in action['action']

    def convert_to_json(self, split_testcase_list):
        split_testcase_list_json = []
        for split_testcase in split_testcase_list:
            split_testcase_json = []
            for test_unit in split_testcase:
                split_testcase_json.append(test_unit.action_list)
            split_testcase_list_json.append(split_testcase_json)
        return split_testcase_list_json

    def judge_action(self, tu: TestUnit, test_action) -> tuple[str, str]:
        if tu.is_empty():
            return 'Yes', ''
        query_prompt = construct_split_prompt(tu, test_action)
        response = self.llm.query(query_prompt)
        logger.debug(response)
        judge_response, judge_reason = self.analyze_judge_response(response)
        return judge_response, judge_reason

    def analyze_judge_response(self, response: str):
        response = Util.filter_label(response)
        answer_match = re.search(r'Answer:\s*[^\nR]+', response)
        answer_result = answer_match.group(0).strip() if answer_match else ""
        if answer_result != '':
            answer_result = answer_result.split(':')[-1].strip().replace('*','')
        else:
            if 'Yes' in response:
                answer_result = 'Yes'
            elif 'No' in response:
                answer_result = 'No'

        reason_match = re.search(r'Reason:\s*[^\n]+', response)
        reason_result = reason_match.group(0).strip() if reason_match else ""
        if reason_result != '':
            reason_result = reason_result.split(':')[-1].strip()
        return answer_result, reason_result


if __name__ == '__main__':
    app_name = 'A2DP'
    apps_config = OmegaConf.load('config/app.yaml')['App']
    app_config = apps_config[app_name]
    path = f'output/{app_name}'
    log_path = f'{path}/Original.log'
    testcase_path = f'{path}/TestCases.json'
    enhancer = TestCaseEnhancer(log_path, testcase_path)
    enhancer.enhance_testcase_with_image_enhance(enhancer.testcase_path,enhancer.testcase_enhanced_1_path)
    enhancer.enhance_testcase_with_action_intention(enhancer.testcase_enhanced_1_path,enhancer.testcase_enhanced_2_path)
    enhancer.enhance_testcase_with_test_unit(enhancer.testcase_enhanced_2_path, enhancer.testcase_enhanced_3_path)
    enhancer.enhance_testcase_with_heuristic(enhancer.testcase_enhanced_3_path, enhancer.testcase_enhanced_5_path)
    log_source_path = Path('./log/enhancer.log')
    log_dest_path = Path('./output') / app_name / 'enhancer.log'
    logger.remove()
    Util.move_and_clear_log(log_source_path, log_dest_path)

