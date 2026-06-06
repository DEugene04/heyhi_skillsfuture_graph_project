"""
This module acts as the centralized gateway for interacting with Large Language 
Models (LLMs) via the Groq API. It abstracts away the client initialization, 
environment variable validation, and raw payload structuring into a clean, 
reusable function call.
"""
from __future__ import annotations

import os

from groq import Groq

# The function that calls Groq model
def call_llm(messages: list[dict], temperature: float = 0.0) -> str:
    api_key = os.getenv("GROQ_API_KEY") 
    # Presence check
    if not api_key:
        raise RuntimeError("GROQ API KEY is not set")
    
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    client = Groq(api_key=api_key)
    # Call Groq's API call and define the parameters
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature
    )
    # Return only the text
    return response.choices[0].message.content