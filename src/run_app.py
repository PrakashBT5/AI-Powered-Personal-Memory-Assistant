import streamlit as st
import sys
import os

# Add the current directory to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Import the main application
from memory_assistant import main

if __name__ == "__main__":
    main()