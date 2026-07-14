import base64
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from PIL import Image
from appium.webdriver import WebElement


class Util:

    @staticmethod
    def run_cmd(command):

        res = subprocess.run(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                             timeout=10)
        return res.stdout

    @staticmethod
    def get_current_fragment_name():
        raw_content = Util.run_cmd('adb -s emulator-5554 shell "dumpsys activity top | grep \'#[0-9]: \' | tail -n 1"')
        pattern = re.compile(r'\S+[{]')
        matcher = re.search(pattern, raw_content)
        if matcher is not None:
            return matcher.group()[:-1]
        return ''

    @staticmethod
    def get_current_package_and_activity() -> tuple[str, str]:
        raw_content = Util.run_cmd(
            'adb -s emulator-5554 shell dumpsys activity | findstr mFocusedActivity').strip().split(' ')[-2]
        package = raw_content.split('/')[0]
        activity = raw_content.split('/')[1]
        return package, activity

    @staticmethod
    def move_and_clear_log(source_path: Path, dest_path: Path) -> None:
        shutil.copy(source_path, dest_path)
        source_path.unlink()
        source_path.touch()

    @staticmethod
    def get_element_info(el: WebElement) -> dict[str, str]:
        resource_id = el.get_attribute('resource-id')
        if resource_id is None:
            resource_id = ''
        class_name = el.get_attribute('class')
        if class_name is None:
            class_name = ''
        content_desc = el.get_attribute('content-desc')
        if content_desc is None:
            content_desc = ''
        text = el.get_attribute('text')
        if text is None:
            text = ''
        bounds = el.get_attribute('bounds')
        if bounds is None:
            bounds = ''
        return {
            'resource-id': resource_id,
            'class': class_name,
            'content-desc': content_desc,
            'text': text,
            'bounds': bounds
        }

    @staticmethod
    def get_child_node_list(root, child_node_list):
        has_child = False
        for child in root:
            has_child = True
            Util.get_child_node_list(child, child_node_list)

        if not has_child:
            child_node_list.append(root)

    @staticmethod
    def get_parent_node_list(root, parent_node_list):
        has_child = False
        for child in root:
            has_child = True
            Util.get_parent_node_list(child, parent_node_list)
        if has_child:
            parent_node_list.append(root)

    @staticmethod
    def is_empty_widget(widget):
        if widget['resource-id'] == widget['text'] == widget['content-desc'] == '':
            return True
        return False

    @staticmethod
    def is_special_widget(widget):
        if widget['resource-id'] == 'android:id/icon' and widget['class'] == 'android.widget.ImageView':
            return True
        return False

    @staticmethod
    def get_widget_list_from_xml(xml_path: str) -> list[dict[str, str]]:
        """
        Get all the widgets from the xml file and repackage it into a simpler format.
        Args:
            xml_path: the path to the xml file

        Returns:
            widget_list: each widget is a dictionary, which contains the following keys:
                class, resource-id, content-desc, text, index
        """
        widget_list = []
        tree = ET.ElementTree(file=xml_path)
        root = tree.getroot()
        xml_node_list = []
        # parent_xml_node_list = []
        child_xml_node_list = []
        # Util.get_parent_node_list(root, parent_xml_node_list)
        Util.get_child_node_list(root, child_xml_node_list)
        xml_node_list.extend(child_xml_node_list)
        # xml_node_list.extend(parent_xml_node_list)
        node_attrib_list = ['class', 'resource-id', 'content-desc', 'text', 'bounds','image_desc']
        for xml_node in xml_node_list:
            widget = {}
            for node_attrib in node_attrib_list:
                if node_attrib in xml_node.attrib:
                    widget[node_attrib] = xml_node.attrib[node_attrib]
                else:
                    widget[node_attrib] = ''
            # if Util.is_empty_widget(widget):
            #     continue
            widget_list.append(widget)

        # add index into the list
        for index, widget in enumerate(widget_list):
            widget['index'] = index
        return widget_list

    @staticmethod
    def get_widgets_from_log(log_path: str) -> list:
        """
        Extract widgets from execution log file
        Args:
            log_path: path to the Original.log file

        Returns:
            list of unique widget dictionaries with keys:
            ['resource-id', 'class', 'content-desc', 'text']
        """
        widget_list = []

        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f:
                if "GUI element: " in line:
                    # Extract the dictionary string
                    widget_str = line.split("GUI element: ", 1)[1].strip()

                    # Convert string to dictionary
                    try:
                        widget = eval(widget_str)
                        # Convert to hashable type for uniqueness check
                        widget_tuple = (
                            widget.get('resource-id', ''),
                            widget.get('class', ''),
                            widget.get('content-desc', ''),
                            widget.get('text', '')
                        )
                        widget_list.append({
                            'resource-id': widget_tuple[0],
                            'class': widget_tuple[1],
                            'content-desc': widget_tuple[2],
                            'text': widget_tuple[3]
                        })
                    except Exception as e:
                        continue

        return widget_list


    @staticmethod
    def generate_desired_caps(app_config, env_config) -> dict:
        """ Generate the desired_caps for Appium from config file and the old test script.

        Args:
            app_config: app config for the specific app
            env_config: env.yaml

        Returns:
            desired_caps
        """
        if 'new_appPackage' in app_config:
            appPackage = app_config['new_appPackage']
        else:
            appPackage = app_config['appPackage']
        if 'new_appActivity' in app_config:
            appActivity = app_config['new_appActivity']
        else:
            appActivity = app_config['appActivity']
        desired_caps = {'appium-version': env_config['appium-version'],
                        'platformName': env_config['platformName'],
                        'platformVersion': env_config['platformVersion'],
                        'deviceName': env_config['deviceName'],
                        'automationName': env_config['automationName'],
                        'newCommandTimeout': env_config['newCommandTimeout'],
                        'appPackage': appPackage,
                        'appActivity': appActivity,
                        'noReset': app_config['noReset'],
                        'unicodeKeyboard': True,
                        'resetKeyboard': True,
                        'autoGrantPermissions': True
                        }
        return desired_caps

    @staticmethod
    def get_widget_image(bounds: dict, screenshot_image_path: str) -> str:
        """
        Get the image of the widget from the screenshot image.

        Args:
            bounds: Dictionary containing 'x', 'y', 'width'/'w', 'height'/'h' of the widget
            screenshot_image_path: Path to the screenshot image file

        Returns:
            Base64-encoded PNG string of the cropped widget image
        """
        # Open the screenshot image
        with Image.open(screenshot_image_path) as img:
            # Extract bounds (support both 'w'/'h' and 'width'/'height')
            x = bounds['x']
            y = bounds['y']
            w = bounds.get('w', bounds.get('width'))
            h = bounds.get('h', bounds.get('height'))

            if w is None or h is None:
                raise ValueError("Bounds must contain width ('w' or 'width') and height ('h' or 'height')")

            # Crop the image to the widget's bounding box
            left = x
            top = y
            right = x + w
            bottom = y + h

            cropped_img = img.crop((left, top, right, bottom))

            # Save the cropped image to a bytes buffer as PNG
            buffer = BytesIO()
            cropped_img.save(buffer, format="PNG")
            widget_image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

            return widget_image_base64

    @staticmethod
    def is_coordinate_format(s: str) -> bool:
        return bool(re.match(r'^\[\d+,\d+\]\[\d+,\d+\]$', s))

    @staticmethod
    def filter_label(s: str) -> str:
        s = s.replace('<|begin_of_box|>', '')
        s = s.replace('<|end_of_box|>', '')
        return s


    @staticmethod
    def handle_image_desc(response):
        response = Util.filter_label(response)
        image_desc_match = re.search(r'image_desc:\s*\{[^}]+}', response)
        image_desc = image_desc_match.group(0).strip() if image_desc_match else ""
        image_desc = image_desc.split('{')[1][:-1]
        return image_desc

    @staticmethod
    def clear_test_data(app_name:str):
        app_folder_path = Path(f'output/{app_name}')
        for testcase_folder_path in app_folder_path.glob('*'):
            if testcase_folder_path.is_dir() and testcase_folder_path.name.endswith('_'):
                for item in testcase_folder_path.glob('*'):
                    item.unlink()

        log_path = Path('log/TUSR.log')
        log_path.unlink()
        log_path.touch()

    @staticmethod
    def covert_widget_to_bounds(widget: dict) -> str:
        left_top_x = widget['x']
        left_top_y = widget['y']
        right_bottom_x = widget['x'] + widget['w']
        right_bottom_y = widget['y'] + widget['h']

        bounds = f'[{left_top_x},{left_top_y}][{right_bottom_x},{right_bottom_y}]'
        return bounds

    @staticmethod
    def add_bounds_to_old_element(app_name):
        testcase_json_path = f'output/{app_name}/TestCases_enhanced_3.json'
        with open(testcase_json_path, 'r', encoding='utf-8') as f:
            testcase_list = json.load(f)['testcase_list']
            for testcase in testcase_list:
                for tu_index, tu_action_list in enumerate(testcase):
                    for action in tu_action_list:
                        if 'old_widget' in action and 'old_element' in action:
                            action['old_element']['bounds'] = Util.covert_widget_to_bounds(action['old_widget'])
        with open(testcase_json_path, 'w', encoding='utf-8') as f:
            json.dump({'testcase_list': testcase_list}, f)


if __name__ == '__main__':
    Util.add_bounds_to_old_element('AnkiDroid')
