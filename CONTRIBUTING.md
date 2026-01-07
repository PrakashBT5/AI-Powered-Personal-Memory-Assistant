# Contributing to AI-Powered Personal Memory Assistant

Thank you for your interest in contributing! This document provides guidelines for contributing to the project.

## Getting Started

1. Fork the repository
2. Clone your fork: `git clone https://github.com/yourusername/AISE_Personal_Assistant.git`
3. Create a virtual environment: `python -m venv venv`
4. Activate the environment: `venv\Scripts\activate` (Windows) or `source venv/bin/activate` (Unix)
5. Install dependencies: `pip install -r requirements.txt`

## Development Setup

1. Install development dependencies:
   ```bash
   pip install -r requirements.txt
   pip install pytest black flake8
   ```

2. Run tests:
   ```bash
   pytest tests/
   ```

3. Run the application:
   ```bash
   python run_app.py
   ```

## Code Style

- Follow PEP 8 guidelines
- Use Black for code formatting: `black src/`
- Use meaningful variable and function names
- Add docstrings to functions and classes

## Submitting Changes

1. Create a feature branch: `git checkout -b feature-name`
2. Make your changes
3. Add tests for new functionality
4. Run tests and ensure they pass
5. Commit your changes: `git commit -m "Description of changes"`
6. Push to your fork: `git push origin feature-name`
7. Create a Pull Request

## Pull Request Guidelines

- Provide a clear description of the changes
- Reference any related issues
- Ensure all tests pass
- Update documentation if necessary

## Reporting Issues

- Use the issue templates provided
- Include steps to reproduce the problem
- Provide system information (OS, Python version, etc.)

## Questions?

Feel free to open an issue for questions or discussions about the project.