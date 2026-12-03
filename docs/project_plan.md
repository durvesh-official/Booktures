# Booktures — Project Plan

## 1. Project Overview

Booktures is an AI-powered immersive reading application that generates context-aware illustrations for PDF books.

## 2. Problem Statement

Existing text-to-image systems generate illustrations independently, resulting in inconsistent characters, locations and visual continuity across story pages.

## 3. Objective

Develop an end-to-end AI application that extracts PDF content, understands narrative context, generates relevant illustrations and displays them alongside the original book pages.

## 4. MVP Features

- PDF upload
- Page-wise text extraction
- Text preprocessing
- LLM-based scene understanding
- Previous-page/s context
- Visual prompt generation
- Hosted AI image generation
- Side-by-side reading interface
- Page navigation
- Basic error handling

## 5. Technology Stack

- Language: Python
- Version control: Git and GitHub
- PDF processing: PyMuPDF
- NLP: Hosted LLM API
- Image generation: Hosted diffusion model API
- Validation: Pydantic
- Image processing: Pillow
- Backend: FastAPI
- Frontend: Streamlit
- Database: SQLite
- Testing: Pytest
- Deployment: Docker and cloud hosting

Exact AI models and providers will be selected through experiments and availability checks.

## 6. Architecture

Modular monolith with three logical layers:

- Controller Layer
- Business Logic Layer
- Data Access Layer

## 7. Core Modules

- PDF Processor
- Text Cleaner
- Context Manager
- Scene Analyzer
- Prompt Builder
- Image Generator
- Storage
- Backend
- Frontend

## 8. Data Flow

PDF Upload → Text Extraction → Preprocessing → Context Retrieval → Scene Analysis → Prompt Generation → Image Generation → Storage → Reader Interface

## 9. Initial Constraints

- English-language fiction books
- Digitally generated PDFs
- One illustration per narrative page
- No custom model training
- Cloud-based image generation
- Five-page sample PDF for initial testing
- No authentication required for local MVP

## 10. Success Criteria

- Correct page-wise text extraction
- Relevant illustrations for narrative pages
- No future-page context leakage
- Correct page-to-image mapping
- Functional reading interface
- Reliable error handling

## 11. Future Improvements

- Long-term character and location memory
- Visual reference conditioning
- Illustration caching
- RAG-based chatbot
- Multiple art styles
- Scene-based generation
- Audio narration

## 12. Development Principles

- Build the MVP first.
- Use modular programming.
- Reuse existing libraries.
- Develop independent vertical data flows.
- Hide complexity behind simple interfaces.
- Understand all implemented code.
- Test and evaluate each module.
- Develop advanced features incrementally.
- Maintain meaningful Git commits.
- Document technical decisions and results.
