from app.services.azure_openai_service import AzureOpenAIService

service = AzureOpenAIService()
answer = service.generate_answer(
    question="What is artificial intelligence?",
    context="Artificial intelligence enables machines to perform tasks that normally require human intelligence."
)
print("\nAZURE OPENAI RESPONSE:")
print(answer)