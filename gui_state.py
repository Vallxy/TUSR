from util import Util


class GUIState:
    def __init__(self, screenshot_path, xml_path, driver):
        self.screenshot_path = screenshot_path
        self.same_screenshot_list = []
        self.xml_path = xml_path
        self.widget_list = []
        self.initialize_current_gui_state(driver)
        # distinguish be widget list, if two gui states have same widget list but different screenshot, they will still have the same id
        self.state_id = self.generate_state_id()
        self.experience = []

    def generate_state_id(self) -> str:
        """Generate the state ID.

        Returns:
            The state ID.

        """
        key_attrs = []
        for widget in self.widget_list:
            key_attrs.append((
                widget.get("resource-id", ""),
                widget.get("class", ""),
                widget.get("text", ""),
                widget.get("content-desc", ""),
                widget.get('bounds', '')
            ))
        return str(hash(tuple(key_attrs)))

    def initialize_current_gui_state(self,driver):
        """Initialize the current GUI state.

        Args:
            driver: The Appium driver.

        """

        # get XML and screenshot
        with open(self.xml_path, mode='w', encoding='utf-8') as f:
            f.write(driver.page_source)
        driver.get_screenshot_as_file(self.screenshot_path)

        # analyze the XML into a widget list with index
        widget_list = Util.get_widget_list_from_xml(self.xml_path)
        self.widget_list = self.filter_widget(widget_list)
        for index, widget in enumerate(self.widget_list):
            widget['index'] = index

    def filter_widget(self, widget_list:list):
        filtered_widget_list = []
        for index, widget in enumerate(widget_list):
            if 'class' in widget:
                if 'android.widget.RelativeLayout' in widget['class']:
                    continue
                if 'android.widget.LinearLayout' in widget['class']:
                    continue
                if widget['resource-id'] == 'android:id/icon' and widget['text'] == '' and widget['content-desc'] == '':
                    continue
                # if Util.is_empty_widget(widget) and 'android.view.View' in widget['class']:
                #     continue
            if 'bounds' in widget:
                if widget['bounds'] == '[0,0][0,0]':
                    continue
                elif widget['bounds'] == '':
                    continue

            filtered_widget_list.append(widget)
        return filtered_widget_list
