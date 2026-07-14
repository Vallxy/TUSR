import openai
from loguru import logger
from omegaconf import OmegaConf


class LLM:
    def __init__(self):
        self.llm_config = OmegaConf.load('config/llm.yaml')['Openai']
        self.client = openai.OpenAI(
            api_key=self.llm_config['api-key'],
            # base_url=self.llm_config['base_url'],
        )
        self.model = self.llm_config['model']

    def query(self, messages: list) -> str:
        """Query the LLM model with the given messages.

        Args:
            messages: A list of dictionaries, each representing a message with 'role' and 'content' keys.

        Returns:
            The response text from the LLM model.
        """
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            # temperature=self.llm_config['temperature']
        )
        response_text = response.choices[0].message.content.strip()
        usage = response.usage
        input_tokens = usage.prompt_tokens
        output_tokens = usage.completion_tokens
        total_tokens = usage.total_tokens
        logger.info(f'input_tokens: {input_tokens}, output_tokens: {output_tokens}, total_tokens: {total_tokens}')
        print(response_text)
        return response_text

    def query_with_retry(self, messages: list) -> str:
        """Query the LLM model with the given messages with retries.

        Args:
            messages: A list of dictionaries, each representing a message with 'role' and 'content' keys.

        Returns:
            The response text from the LLM model.
        """
        retry_sentinel = ['i\'m sorry']
        need_retry = True
        response_text = ''
        while need_retry:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                # temperature=self.llm_config['temperature']
            )
            response_text = response.choices[0].message.content.strip()
            need_retry = False
            for sentinel in retry_sentinel:
                if sentinel in response_text.lower():
                    need_retry = True
            usage = response.usage
            input_tokens = usage.prompt_tokens
            output_tokens = usage.completion_tokens
            total_tokens = usage.total_tokens
            if input_tokens == 0 or output_tokens == 0:
                need_retry = True
            logger.info(f'input_tokens: {input_tokens}, output_tokens: {output_tokens}, total_tokens: {total_tokens}')
            print(response_text)
        return response_text
