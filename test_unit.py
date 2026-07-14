from util import Util


class TestUnit:
    def __init__(self, raw_action_list):
        # each action is a dict as used in TestCase.json, e.g. {handle:, action:, ...}
        self.action_list = []
        for action in raw_action_list:
            if 'action_desc' in action:
                self.action_list.append(action)

    def add_test_action(self, action):
        self.action_list.append(action)

    def is_empty(self):
        return self.get_desc() == []

    def get_desc(self):
        desc_list = []
        for action in self.action_list:
            if 'action_desc' in action:
                desc_list.append(action['action_desc'])
        return desc_list

    def get_simplified_action_list(self):
        keys_to_remove = {
            'widget', 'screenshot_old_before_path', 'screenshot_old_after_path',
            'screenshot_new_before_path', 'screenshot_new_after_path',
            'xml_old_before_path', 'xml_old_after_path', 'xml_new_before_path', 'xml_new_after_path',
            'split_thought', 'split_reason'
        }

        simplified_action_list = []
        for action in self.action_list:
            new_action = {k: v for k, v in action.items() if k not in keys_to_remove}
            simplified_action_list.append(new_action)

        return simplified_action_list

    def get_len(self):
        return len(self.action_list)

    def get_old_tu_complete_widget_list(self):
        xml_path = self.action_list[-1]['xml_old_after_path']
        widget_list = Util.get_widget_list_from_xml(xml_path)
        return self.filter_widget(widget_list)

    def filter_widget(self, widget_list: list):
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
