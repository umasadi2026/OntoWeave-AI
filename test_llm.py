from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# Step 1: Load our API credentials
load_dotenv(override=True)

# Step 2: Initialize the LLM
llm = ChatOpenAI(
    model="gpt-4.1-mini",
    temperature=0,
    max_tokens=150,
    max_retries=0
)

# Step 3: Define our prompt
prompt = """
You are an enterprise data architect.

Explain what a unified enterprise ontology is
in three simple sentences.
"""

# Step 4: Invoke the LLM
response = llm.invoke(prompt)

# Step 5: Display the response
print("\nLLM Response:")
print(response.content)

# Step 6: Display token consumption
print("\nToken Usage:")
print(response.usage_metadata)