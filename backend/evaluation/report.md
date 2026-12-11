# RAG Evaluation: DocuMind leave-policy smoke evaluation

## Aggregate metrics

| Metric | Result |
| --- | ---: |
| Questions | 5 |
| Retrieval relevance (answerable questions) | 100.0% |
| Exact source-document accuracy | 80.0% |
| Source-document precision | 80.0% |
| Source-document recall | 100.0% |
| Answer correctness | 100.0% |
| Unanswerable abstention | 100.0% |
| Unanswerable retrieval empty | 0.0% |
| Unanswerable handling | 0.0% |

Answer correctness is measured with dataset fact phrases and abstention indicators, not an LLM judge.

## Per-question results

| ID | Question | Answer correct | Retrieval relevant | Sources exact | Abstained | Retrieval empty | Unanswerable handled | Expected sources | Retrieved sources | Answer |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| annual-leave-entitlement | How many days of paid leave are employees entitled to annually? | True | True | True | N/A | N/A | N/A | company_policy.pdf | company_policy.pdf | Employees are entitled to 18 days of paid leave annually. |
| leave-request-notice | How far in advance must employees submit leave requests? | True | True | True | N/A | N/A | N/A | company_policy.pdf | company_policy.pdf | Employees must submit leave requests at least 3 working days in advance. |
| emergency-leave-approval | Who must approve an emergency leave request? | True | True | True | N/A | N/A | N/A | company_policy.pdf | company_policy.pdf | According to the provided context, emergency leave can be requested with manager approval. Therefore, a manager must approve an emergency leave request. |
| unused-leave-policy | What happens to unused leave? | True | True | True | N/A | N/A | N/A | company_policy.pdf | company_policy.pdf | The document states that unused leave is subject to company policy, but it does not specify what happens to unused leave. Therefore, the information about what happens to unused leave is not available in the uploaded document. |
| remote-work-allowance | How many remote-work days per week are employees allowed? | True | False | False | True | False | False | N/A | company_policy.pdf | The information regarding remote-work days per week allowed for employees is not available in the uploaded document. The provided context only details the company's leave policy. |
