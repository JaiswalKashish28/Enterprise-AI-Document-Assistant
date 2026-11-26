from openai import AzureOpenAI 
from app.core.config import settings

class AzureOpenAIService:
    def __init__(self):
        self.client = AzureOpenAI(
            azure_endpoint= settings.revin_insights_azure_openai_endpoint,
            api_key = settings.revin_insights_azure_openai_apikey,
            api_version= settings.revin_insights_azure_api_version
        )

    def generate_answer(self, question: str, context: str):
        response= self.client.chat.completions.create(
            model=settings.revin_insights_azure_api_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an enterprise document assistant."
                        "Answer using only the supplied context."
                        "If the answer is unavailable, say so."
                    )
                },
                {
                    "role": "user",
                    "content": f""" 
                    Context: {context}
                    Question: {question}"""
                }
            ]
            #temperature = 0.2
        )
        return response.choices[0].message.content