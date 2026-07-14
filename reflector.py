import re

from memory import TUMemory
from prompt import construct_reflection_prompt
from util import Util


class Reflector:
    def __init__(self, llm):
        self.llm = llm

    def reflect(self, tu_memory: TUMemory) -> str:
        query_prompt = construct_reflection_prompt(tu_memory)
        response = self.llm.query(query_prompt)
        response = Util.filter_label(response)
        reflective_text = f'When repairing the test unit, you generated the following action list, which is wrong or incomplete. The reflection is as follows:\n{response}.'
        return reflective_text


