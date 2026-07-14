import chromadb
import networkx as nx
from chromadb.utils import embedding_functions
from loguru import logger

from gui_state import GUIState
from test_unit import TestUnit


class TUMemory:
    def __init__(self):
        # The original test unit
        self.tu = None
        self.repair_action_list = []
        self.repair_action_desc_list = []
        # gui_1 --- action_1 --- gui_2
        self.gui_state_list = []
        # tu-level reflective text, produced when tu is failed to be repaired (exceed step limit)
        self.reflective_text_list = []
        self.thought_list = []
        self.observation_list = []

    def reset_repair_action_list(self):
        self.repair_action_list = []

    def reset_repair_action_desc_list(self):
        self.repair_action_desc_list = []

    def add_action(self, action: dict, action_desc: str) -> None:
        self.repair_action_list.append(action)
        self.repair_action_desc_list.append(action_desc)

    def add_reflective_text(self, reflective_text: str):
        self.reflective_text_list.append(reflective_text)

    def add_gui_state(self, gui_state: GUIState):
        self.gui_state_list.append(gui_state)

    def get_tu_experience(self):
        tu_experience = ','.join(self.reflective_text_list)
        if tu_experience != '':
            tu_experience = f'Reflections: {tu_experience}'
        else:
            tu_experience = ''
        return tu_experience

    def add_observation(self, observation: str):
        self.observation_list.append(observation)

    def add_thought(self, thought: str):
        self.thought_list.append(thought)

    def get_last_observation(self):
        if len(self.observation_list) == 0:
            return ''
        return self.observation_list[-1]

    def get_last_thought(self):
        if len(self.thought_list) == 0:
            return ''
        return self.thought_list[-1]

class AppMemory:
    def __init__(self):
        self.dtg = nx.DiGraph()
        self.state_id_to_node = {}
        # self.init_chroma()
        self.last_repaired_tu = None
        self.common_knowledge_base = set()

    def get_last_repaired_tu(self):
        if self.last_repaired_tu is None:
            return None
        return self.last_repaired_tu

    def add_to_dtg(self, src: GUIState, dest: GUIState, action: dict, action_desc: str):
        """Add a transition to the transition graph

        Args:
            src:         source gui state
            dest:        destination gui state
            action:      contain event, widget and input
            action_desc: the description of the action
        """
        src_node = self.get_or_add_node(src)
        dest_node = self.get_or_add_node(dest)

        if not self.dtg.has_edge(src_node, dest_node) and src_node != dest_node:
            self.dtg.add_edge(src_node, dest_node, action=action, action_desc=action_desc)

        # self.index_gui_state_into_chroma(src_node)
        # self.index_gui_state_into_chroma(dest_node)

        logger.debug(f'Node number {self.dtg.number_of_nodes()}')
        logger.debug(f'Edge number {self.dtg.number_of_edges()}')

    def has_node(self, gui_state:GUIState) -> bool:
        return gui_state.state_id in self.state_id_to_node.keys()

    def get_node(self, gui_state:GUIState) -> GUIState:
        return self.state_id_to_node[gui_state.state_id]

    def add_to_knowledge_base(self,knowledge:str):
        self.common_knowledge_base.add(knowledge)

    def get_or_add_node(self, gui_state: GUIState) -> GUIState:
        """Get or add the gui_state to the gui_state collection

        Args:
            gui_state: the gui_state to add

        Returns:
            the gui_state added to/get from the collection
        """
        if gui_state.state_id in self.state_id_to_node.keys():
            gui_state.same_screenshot_list.append(gui_state.screenshot_path)
            return self.state_id_to_node[gui_state.state_id]

        self.dtg.add_node(gui_state)
        self.state_id_to_node[gui_state.state_id] = gui_state
        return gui_state

    def get_app_experience(self, tu: TestUnit, current_gui_state: GUIState) -> str:
        """Get the app experience from the Transition Graph and the common knowledge base

        Args:
            tu:                  the original test unit to be repaired
            current_gui_state:   the current gui_state of the updated app

        Returns:
            The experience stands for the path that may navigate the app from the current state to the final state
        """
        knowledge_str = ','.join(self.common_knowledge_base)
        common_knowledge_experience = f'Common Knowledge: {knowledge_str}'
        gui_state_experience = ','.join(current_gui_state.experience)
        gui_state_experience = f'On the current GUI state: {gui_state_experience}'
        if knowledge_str == '' and gui_state_experience == '':
            app_experience = ''
        elif knowledge_str == '' and gui_state_experience != '':
            app_experience = f'{gui_state_experience}'
        elif knowledge_str != '' and gui_state_experience == '':
            app_experience = f'{common_knowledge_experience}'
        else:
            app_experience = f'{common_knowledge_experience}\n{gui_state_experience}'
        logger.info(f"App experience: {app_experience}")
        return app_experience

    def find_path(self, current_gui_state: GUIState, target_gui_state: GUIState) -> list:
        """Find the path from the current gui_state to the target gui_state

        Returns:
            the path from the current gui_state to the target gui_state.
            1. If there is no path, return []
            2. If the current and the target states are the same, return []
            3. The valid path contains the action list. e.g. [{action,action_desc},...]
        """

        if current_gui_state not in self.dtg.nodes:
            logger.warning("Current state not in DTG")
            return []

        if target_gui_state not in self.dtg.nodes:
            logger.warning("Target state not in DTG")
            return []

        if current_gui_state == target_gui_state:
            logger.warning('Same state, no path needed')
            return []
        try:
            node_path = nx.shortest_path(self.dtg, source=current_gui_state, target=target_gui_state)
            logger.debug(f'Node path found: {node_path}')
            return self.convert_path_to_actions(node_path)
        except nx.NetworkXNoPath:
            logger.info("No path found between states")
            return []
        except Exception as e:
            logger.error(f"Path finding error: {str(e)}")
            return []

    def convert_path_to_actions(self, node_path: list):
        """Convert the path from node to action and action description

        Args:
            node_path: the list of nodes

        Returns:
            the list of actions and action descriptions, e.g. [{action,action_desc},...]

        """
        path = []
        for i in range(len(node_path) - 1):
            src, dest = node_path[i], node_path[i + 1]
            edge_data = self.dtg.get_edge_data(src, dest)
            if edge_data:
                path.append((edge_data["action"], edge_data["action_desc"]))
        return path
