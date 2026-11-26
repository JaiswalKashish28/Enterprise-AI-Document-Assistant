from app.services.llm_service import LLMService

llm = LLMService()

context = """
COMPANY LEAVE POLICY
1. Employees are entitled to 18 days of paid leave annually.
2. Employees must submit leave requests at least 3 working days in advance.
3. Emergency leave requires manager approval.
"""

question = "How many paid leaves can employees take?"

answer = llm.generate_answer(question=question, context= context)

print("\nCLAUDE RESPONSE")
print(answer)