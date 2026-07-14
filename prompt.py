import base64

from gui_state import GUIState
from memory import TUMemory
from test_unit import TestUnit
from util import Util

ROLE_PROMPT = f'You are an expert in Android test script repair.'


def encode_image(image_path: str) -> str:
    """
    Encode the image to base64 string referred from OpenAI documentation
    Args:
        image_path: the path to the image

    Returns:
        base64 string
    """
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


def handle_event(event: str) -> str:
    action_type = event.split('.')[1]
    event = action_type.replace('()', '')
    return event



def construct_split_prompt(tu: TestUnit, test_action: dict):

    screenshot_old_before_path = test_action['screenshot_old_before_path']
    screenshot_old_after_path = test_action['screenshot_old_after_path']
    screenshot_old_before_image = encode_image(screenshot_old_before_path)
    screenshot_old_after_image = encode_image(screenshot_old_after_path)
    event = handle_event(test_action['action'])
    action_desc = test_action['action_desc']
    tu_desc = tu.get_desc()

    image_prompt = f'Above are the screenshots before and after executing a testing action on an Android app. '
    action_prompt = f'The test intention of the current test action is "{action_desc}". It has been successfully executed. '
    event_prompt = f'The event of the test action is {event}. '
    if 'old_element' in test_action:
        widget = test_action['old_element']
        widget_prompt = f'The interacted widget is {widget}. '
    else:
        widget_prompt = ''
    current_test_unit_prompt = f'The test unit has already done contains: {tu_desc}. '
    test_unit_definition_prompt = f'A test unit is the smallest and independent unit of a test case. It consists of a focused sequence of test actions designed to test a single, specific functionality or behavior. Each test unit is atomic and cannot be meaningfully subdivided into smaller test units while still retaining its purpose. All its test actions cooperate to achieve a singular testing objective. '
    task_prompt = f'Determine whether the test action belongs to the given test unit. '
    answer_prompt = f'If you think the test action belongs to the given test unit, return Yes. Otherwise, return No. You should give the reason of your decision. '
    format_prompt = (f'Your answer should be strictly in the format:\n'
                     f'Answer: Yes/No\n'
                     f'Reason: []\n')
    example_1_prompt = (f'Example 1:\n'
                        f'Answer: Yes\n'
                        f'Reason: Since the previous actions navigates the menu and the current action is click the specific option. This indicates the current test action belongs to the given test unit\n')
    example_2_prompt = (f'Example 2:\n'
                        f'Answer: No\n'
                        f'Reason: Since the previous action has clicked the submit button and no further confirmation is needed. The current screen is navigated to a new screen, indicating the completion of the previous test unit\n')

    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {'url':f"data:image/png;base64,{screenshot_old_before_image}"}},
                {'type': 'image_url', 'image_url': {'url':f"data:image/png;base64,{screenshot_old_after_image}"}},
                {'type': 'text',
                 'text': f'{image_prompt}{action_prompt}{event_prompt}{widget_prompt}{current_test_unit_prompt}{test_unit_definition_prompt}{task_prompt}{answer_prompt}{format_prompt}{example_1_prompt}{example_2_prompt}'},
            ]
        }
    ]

    print(query_input)
    return query_input

def construct_screen_widget_image_desc_prompt(gui_state:GUIState) -> list:
    screenshot_image = encode_image(gui_state.screenshot_path)
    empty_widget_index_list = []
    for index, widget in enumerate(gui_state.widget_list):
        if Util.is_empty_widget(widget):
            empty_widget_index_list.append(index)
    image_prompt = f'Above is the screenshot of the current GUI screen of an Android app.'
    widget_prompt = f'There are some widgets with empty attributes. The indices of these widgets are {empty_widget_index_list} and the widget list is {gui_state.widget_list}. '
    task_prompt = f'Generate descriptions for these widgets in natural language. '
    format_prompt = f'Your answer should be in the format of a list [<index: description>]. '
    example_prompt = f'Example Output: [<0:Star>, <1:Search>, <2:Bookmark>]'
    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {"url": f"data:image/png;base64,{screenshot_image}"}},
                {'type': 'text',
                 'text': f'{image_prompt}{widget_prompt}{task_prompt}{format_prompt}{example_prompt}'},
            ]
        }
    ]

    return query_input


def construct_widget_image_desc_prompt(test_action:dict) -> list:
    screenshot_old_before_path = test_action['screenshot_old_before_path']
    screenshot_old_after_path = test_action['screenshot_old_after_path']
    screenshot_old_before_image = encode_image(screenshot_old_before_path)
    screenshot_old_after_image = encode_image(screenshot_old_after_path)
    event = handle_event(test_action['action'])
    widget_image = Util.get_widget_image(test_action['old_widget'],screenshot_old_before_path)
    image_prompt = (f'Above are three images:\n'
              f'1. An image of a GUI widget from an Android app.\n'
              f'2. The screenshot before interacting with the widget\n'
              f'3. The screenshot after interacting with the widget\n')
    event_prompt = f'The event performed on the widget is {event}. '
    task_prompt = 'Your task is to describe the semantic meaning of the widget based on the image of the widget and the observed effect between the before and after screenshots. '
    hint_prompt = (
        "CRITICAL RULES:\n"
        "- If an action navigates into a menu and multiple child options exist "
        " then each menu entry + selected option must form its own independent test unit.\n"
        "- Do not merge multiple child options into a single test unit, even if they belong to the same menu.\n"
    )

    format_prompt = ('Your answer should be in the format:\n'
                     'image_desc: {}\n'
                     'reason: {}')
    example_prompt = ('For example:\n'
                      'image_desc: {Star}\n'
                      'reason: {The widget displays a star-shaped icon, commonly associated with favorite. '
                      'After tapping, a new screen titled Favorites appears, indicating this button leads to starred items.}')

    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {'url':f"data:image/png;base64,{widget_image}"}},
                {'type': 'image_url', 'image_url': {'url':f"data:image/png;base64,{screenshot_old_before_image}"}},
                {'type': 'image_url', 'image_url': {'url':f"data:image/png;base64,{screenshot_old_after_image}"}},
                {'type': 'text',
                 'text': f'{image_prompt}{event_prompt}{task_prompt}{hint_prompt}{format_prompt}{example_prompt}'},
            ]
        }
    ]

    return query_input



def construct_action_desc_prompt(test_action: dict) -> list:
    screenshot_old_before_path = test_action['screenshot_old_before_path']
    screenshot_old_after_path = test_action['screenshot_old_after_path']
    screenshot_old_before_image = encode_image(screenshot_old_before_path)
    screenshot_old_after_image = encode_image(screenshot_old_after_path)
    event = handle_event(test_action['action'])

    # Basic context
    image_prompt = "Above are the screenshots before and after executing a testing action on an Android app."

    # Task instruction: explicitly preserve event types
    task_prompt = (
        "Describe the test action in natural language, preserving the exact event type. "
        "Use 'click', 'long_click', 'input', 'enter', 'clear', 'swipe_right', 'swipe_left', "
        "'scroll_up', 'scroll_down', 'back' literally if that is the event. "
        "Do NOT generalize the event to another type."
    )

    event_prompt = f"The event of the test action is [{event}]. "

    # Widget description
    if 'old_element' in test_action:
        if 'image_desc' in test_action:
            image_desc = test_action['image_desc']
            widget_prompt = f"The description of the widget is {image_desc}."
        else:
            widget = test_action['old_element']
            widget_prompt = f"The interacted widget is {widget}."
    else:
        widget_prompt = ''

    # Instruction for answer format
    answer_prompt = "Just return the description of the test action in the format: <description: []>. Here are the examples: "

    # Diverse examples covering common and uncommon events
    example1_prompt = "<description: Click the Login button on the login page> "
    example2_prompt = "<description: Input 123456 to the password EditText> "
    example3_prompt = "<description: Press back> "
    example4_prompt = "<description: Clear the text from the username EditText> "
    example5_prompt = "<description: Scroll down the list to reveal more items> "
    example6_prompt = "<description: Swipe left on the image carousel>"

    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {'url': f"data:image/png;base64,{screenshot_old_before_image}"}},
                {'type': 'image_url', 'image_url': {'url': f"data:image/png;base64,{screenshot_old_after_image}"}},
                {'type': 'text',
                 'text': f"{image_prompt}\n{task_prompt}\n{event_prompt}\n{widget_prompt}\n{answer_prompt}\n"
                         f"{example1_prompt}\n{example2_prompt}\n{example3_prompt}\n"
                         f"{example4_prompt}\n{example5_prompt}\n{example6_prompt}"}
            ]
        }
    ]

    return query_input


def construct_tu_repair_prompt(tu: TestUnit, gui_state: GUIState, tu_memory: TUMemory, experience: str, old_complete_widget_list,last_tu, next_tu) -> list:
    screenshot_image = encode_image(gui_state.screenshot_path)
    package, activity = Util.get_current_package_and_activity()
    tu_desc = tu.get_desc()
    last_observation = tu_memory.get_last_observation()
    last_thought = tu_memory.get_last_thought()

    image_prompt = f'Above is the screenshot of the current screen for Android app {package} (new version). '
    app_prompt = f'The current activity is {activity}. '
    task_overview_prompt = 'You are given a test unit (TU) designed for an older app version. The app has been updated, so the test unit may not function correctly. Your task is to execute it by generating the next necessary action (if required) to achieve the original test intention on the new version. The app is already launched. A test unit can be positive or negative. Do not treat it as a simple GUI task, an incorrect interaction sequence can be a valid test unit. '
    test_unit_definition_prompt = f'A TU is the smallest and independent unit of a test case. It consists of a focused sequence of test actions designed to test a single, specific functionality or behavior. Each test unit is atomic and cannot be meaningfully subdivided into smaller test units while still retaining its purpose. All its test actions cooperate to achieve a singular testing objective. '
    original_tu_prompt = f'The CURRENT original TU for the old version app is {tu.get_simplified_action_list()}. '
    repair_history_prompt = f'Actions already executed for the current TU: {tu_memory.repair_action_desc_list}. '
    last_prompt =f'Your thought for generating the last action: {last_thought}. '
    if last_tu is not None:
        last_tu_prompt = f'The last old TU: {last_tu.get_simplified_action_list()}. '
    else:
        last_tu_prompt = f'Current TU is the first TU. '
    if next_tu is not None:
        next_tu_prompt = f'The next old TU: {next_tu.get_simplified_action_list()}. '
    else:
        next_tu_prompt = f'Current TU is the last TU. '
    if last_tu is None and next_tu is None:
        last_tu_prompt = ''
        next_tu_prompt = ''
    last_tu_prompt = ''
    next_tu_prompt = ''
    task_prompt = 'Perform these steps in order: '
    observe_prompt = '1. Observe the current screen to know what is on the screen. '
    # analyze_prompt = '2. Compare executed actions against the original test unit to determine: (a) which original actions are fulfilled, (b) which remain unfulfilled. '
    analyze_prompt =  (
    '2. Compare the executed actions against the original test unit. '
    'Determine whether the overall test intention of the current TU is fulfilled. '
    'If not, specify what remains unfulfilled. '
)
    completeness_prompt = f'3. Set completeness=yes if the overall intention of the original test unit is fully fulfilled AND at least one action has been executed. Otherwise set completeness=no. The final gui state of the original TU contains: {old_complete_widget_list}. You can refer to it. '

    think_prompt = '4. Determine the NEXT SINGLE action needed to fulfill the test unit if necessary (if completeness=no). '
    event_prompt = f'Available events: [click, long_click, back, clear, input, enter, scroll_up, scroll_down]. '
    widget_prompt = f'Specify widget index ONLY for widget-dependent events. Use index from: {gui_state.widget_list}. For non-widget events, use widget=-1. '
    if experience != '':
        experience_prompt = f'Previous failure experience: {experience}. '
    else:
        experience_prompt = ''

    hint_prompt = (
        "CRITICAL RULES: "
        "- A TU is atomic. All repair and execution must stay INSIDE the CURRENT TU; do NOT include actions from the next TU. "
        "- Prioritize fulfilling the test intention over replicating GUI sequences or previous actions. "
        "- Treat the test unit as a functional test, not just a GUI task. Execute intended actions even if the GUI responds incorrectly or unexpectedly, as such behavior may indicate a bug. Do not skip actions just because the GUI appears correct. "
        "- Mark completeness=yes and stop if the TU's overall intention has been achieved; do NOT propose further actions. "
        "- Skip redundant navigation when the target widget or function is already accessible. "
        "- Avoid replaying obsolete, moved, or unrelated actions. "
        "- If a target widget or function is unavailable, explore the GUI logically (scroll, open menus, navigate, back) to locate it or find a minimal alternative action. "
        "- Always repair minimally: preserve the TU’s non-navigation intentions without expanding into unrelated or next-TU behavior. "
        "- Only generate confirmation actions if explicit double confirmation is required. "
        "- Use the back event when necessary to close menus or return to the previous screen."
        "- If there are multiple options/checkboxes in the original TU, you must try to click every one in order, NOT just the last one. "
        "- If there is scroll/swipe in the original TU, it indicates an appropriate scroll can be helpful."
    )
    format_prompt = ('Format your answer EXACTLY as:'
                     'Original TU:{Original TU action descriptions}\n'
                     'Observation:{what is on the current screen and what has been done}\n'
                     'Thought:{whether the original intention is fulfilled and why; if not, what to do next and why}\n'
                     'Completeness:{yes/no}\n'
                     'Event:{}\n'
                     'Widget:{}\n'
                     'Input:{}\n'
                     'Action_Description:{}\n ')
    example_prompt = 'Valid output examples:\n'
    example_1_prompt = (
        'Original TU:{Click the Login button to navigate to the Login functionality, Input test@email.com to the Email field, Input 123456 to the Password field, Click the Login button to perform login}\n'
        'Observation:{The executed actions and the current screen show that the necessary fields are filled in.}\n'
        'Thought:{Since the input fields are filled in, only performing the login functionality in the original TU is not fulfilled. Since the Login Button is visible now, I can just click on it.}\n'
        'Completeness:{no}\n'
        'Event:{click}\n'
        'Widget:{3}\n'
        'Input:{}\n'
        'Action_Description:{Click the Login button to perform login}')
    example_2_prompt = (
        'Original TU:{Click the More Options button, Click the A button}\n'
        'Observation:{The current screen shows the A button is already visible.}\n'
        'Thought:{Since the A button is visible, the initial navigation action is unnecessary. I can directly click the A button to fulfill the TU.}\n'
        'Completeness:{no}\n'
        'Event:{click}\n'
        'Widget:{0}\n'
        'Input:{}\n'
        'Action_Description:{Click the A button}'
    )
    example_3_prompt = (
        'Original TU:{Click the Settings Button}\n'
        'Observation:{The current screen has no settings button, but has a More options button and a sidebar button.}\n'
        'Thought:{Since the settings button is not visible, I need to click on the other buttons to navigate to other screens. I need to click on the sidebar button because I have tried the More options button but still cannot find the Settings button according to the experience.}\n'
        'Completeness:{no}\n'
        'Event:{click}\n'
        'Widget:{2}\n'
        'Input:{}\n'
        'Action_Description:{Click the Navigation Drawer Button to expand the sidebar menu}')
    example_4_prompt = (
        'Original TU:{Click the More Options button, Click the Settings Button}\n'
        'Observation:{Detailed settings options are already visible on the current screen. }\n'
        'Thought:{The action history shows that the Settings button is clicked and there are already detailed settings visible. The intended functionality of the TU is already satisfied, so no further actions are required.}\n'
        'Completeness:{yes}\n'
        'Event:{}\n'
        'Widget:{}\n'
        'Input:{}\n'
        'Action_Description:{}'
    )
    example_5_prompt = (
        'Original TU:{Click the CheckBox A}\n'
        'Observation:{CheckBox A is not currently visible, but other checkboxes are on screen.}\n'
        'Thought:{Since CheckBox A is missing, I should explore the current screen by scrolling to locate it.}\n'
        'Completeness:{no}\n'
        'Event:{scroll_down}\n'
        'Widget:{}\n'
        'Input:{}\n'
        'Action_Description:{Scroll down the page to find CheckBox A}'
    )
    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {"url": f"data:image/png;base64,{screenshot_image}"}},
                {'type': 'text',
                 'text': f'{image_prompt}{app_prompt}{task_overview_prompt}{test_unit_definition_prompt}{original_tu_prompt}{last_tu_prompt}{next_tu_prompt}{repair_history_prompt}{task_prompt}{last_prompt}{observe_prompt}{analyze_prompt}{completeness_prompt}{think_prompt}{event_prompt}{widget_prompt}{experience_prompt}{hint_prompt}{format_prompt}{example_prompt}{example_1_prompt}{example_2_prompt}{example_3_prompt}{example_4_prompt}{example_5_prompt}'},
            ]
        }
    ]

    return query_input


def construct_reflection_prompt(tu_memory: TUMemory) -> list:
    last_screen_image = encode_image(tu_memory.gui_state_list[-1].screenshot_path)

    task_prompt = (
        f'You are repairing a test case on an older version of the app on the updated app. '
    )

    original_tu_prompt = f'The original test unit is: {tu_memory.tu.get_desc()}. '

    context_prompt = (
        f'The above screenshot shows the GUI state after executing the repair action list: {tu_memory.repair_action_desc_list}. '
        f'This repair failed to correctly achieve the original test unit’s intention. Analyze why.'
    )

    reflect_prompt = (
        "Reflect on this failure and answer exactly as follows:\n"
        "1. FAILURE ANALYSIS\n"
        "- Identify which action(s) in the repair action list caused the failure.\n"
        "- Provide evidence supporting this (you may refer to the screenshot and compare the original test unit with the executed actions).\n"
        "2. ACTIONABLE GUIDELINES\n"
        "- Suggest minimal modifications to the repair action list to correctly fulfill the original test unit, preserving as much as possible.\n"
        "- Explain why these modifications are likely to succeed."
    )

    format_prompt = (
        "Restrict your answer to concise but complete text (around 200-250 words), strictly in the format:\n"
        "FAILURE ANALYSIS:{...}\n"
        "ACTIONABLE GUIDELINES:{...}\n"
    )

    example_prompt = (
        "Example response:\n"
        "FAILURE ANALYSIS:{Action 2 [Click Button A] failed because the widget was not visible; "
        "the repair skipped a necessary scroll.}\n"
        "ACTIONABLE GUIDELINES:{Add a scroll down action before clicking Button A; "
        "this ensures the button is visible and subsequent actions succeed.}"
    )

    query_input = [
        {
            'role': 'system',
            'content': f'{ROLE_PROMPT}'
        },
        {
            'role': 'user',
            'content': [
                {'type': 'image_url', 'image_url': {"url": f"data:image/png;base64,{last_screen_image}"}},
                {'type': 'text',
                 'text': f'{task_prompt}{original_tu_prompt}{context_prompt}{reflect_prompt}{format_prompt}{example_prompt}'}
            ]
        }
    ]

    return query_input