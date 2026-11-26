from anthropic import AnthropicFoundry
from app.core.config import settings

class LLMService:
    def __init__(self):
        self.client = AnthropicFoundry(
            api_key = settings.anthropic_foundry_api_key,
            base_url=settings.anthropic_foundry_base_url
        )

        self.model = settings.anthropic_model
    
    def generate_answer(self, question: str, context: str) -> str:
        system_prompt = """
        You are an Enterprise AI Document Assistant.
        Answer questions using ONLY the provided document context.
        Instructions:
        1. Do not invent information.
        2. If the answer is not in the context, say that the information is not available.
        3. Give clear and concise answers.
        4. Use a professional tone.
        """

        response = self.client.messages.create(
            model = self.model,
            max_tokens = 1024,
            system = system_prompt,
            messages=[{
                "role": "user",
                "content": f""" Document context: {context}
                User question: {question}
                """
            }]
        )
        answer = "".join(
            block.text
            for block in response.content
            if block.type == "text"
        )

        return answer