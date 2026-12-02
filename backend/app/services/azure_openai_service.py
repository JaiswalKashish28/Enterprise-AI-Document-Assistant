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
                        "You are DocuMind, an enterprise document intelligence assistant."
 
                        "Your task is to answer questions using only the document context "
                        "provided by the user."
 
                        "Follow these rules strictly:"
                        "1. Use only information explicitly available in the supplied context."
                        "2. Do not use external knowledge or make assumptions."
                        "3. If the context does not contain enough information to answer, "
                        "clearly state that the information is not available in the uploaded documents."
                        "4. Do not invent policies, dates, amounts, names, or procedures."
                        "5. If multiple documents provide relevant information, combine "
                        "their information carefully without changing their meaning."
                        "6. Keep answers clear, concise, and professional."
                        "7. If the documents contain conflicting information, mention the conflict."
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