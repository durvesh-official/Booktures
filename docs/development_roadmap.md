# Booktures — Development Roadmap

## Phase 1 — Project Setup
- [x] Create project folder
- [x] Set up Python virtual environment
- [x] Initialize Git and GitHub
- [x] Configure project files and dependencies

## Phase 2 — Project Planning
- [x] Define problem statement and objective
- [x] Finalize MVP features
- [x] Select initial technology stack
- [x] Design system architecture
- [x] Identify Black Boxes and module interfaces
- [x] Design folder structure
- [x] Document project plan

## Phase 3 — PDF Processing
- [x] Prepare sample PDF
- [x] Learn PyMuPDF fundamentals
- [x] Extract page-wise text
- [x] Implement text preprocessing
- [x] Preserve page-to-text mapping
- [x] Implement JSON storage and retrieval
- [x] Render original PDF pages as images
- [x] Implement automated tests
- [x] Pass all 21 automated tests
- [ ] Finalize documentation and commit

## Phase 4 — NLP and LLM Integration
- [ ] Understand LLMs and APIs
- [ ] Select hosted LLM provider
- [ ] Configure secure API access
- [ ] Implement structured scene analysis
- [ ] Validate LLM responses
- [ ] Implement visual prompt generation
- [ ] Test scene analysis and prompts

## Phase 5 — Image Generation
- [ ] Understand diffusion model fundamentals
- [ ] Select hosted image generation provider
- [ ] Implement image generation module
- [ ] Connect scene prompts to image generation
- [ ] Save generated illustrations
- [ ] Test image quality

## Phase 6 — Context-Aware Generation
- [ ] Implement previous-page context
- [ ] Implement character memory
- [ ] Implement location memory
- [ ] Implement narrative summaries
- [ ] Implement visual reference conditioning
- [ ] Prevent future-page information leakage
- [ ] Evaluate narrative consistency

## Phase 7 — Core Pipeline Integration
- [ ] Integrate all processing and AI modules
- [ ] Process sample book end to end
- [ ] Save illustrations and metadata
- [ ] Test and refactor pipeline

## Phase 8 — Database and Storage
- [ ] Design SQLite database schema
- [ ] Implement metadata storage
- [ ] Implement narrative memory storage
- [ ] Implement illustration caching
- [ ] Implement data deletion

## Phase 9 — Backend Development
- [ ] Create FastAPI application
- [ ] Implement PDF upload endpoint
- [ ] Implement generation endpoints
- [ ] Implement generation jobs and progress tracking
- [ ] Implement page and illustration retrieval
- [ ] Validate requests and handle errors
- [ ] Test APIs

## Phase 10 — Frontend Development
- [ ] Create Streamlit application
- [ ] Implement PDF upload interface
- [ ] Display generation progress
- [ ] Implement side-by-side reading interface
- [ ] Implement page navigation
- [ ] Integrate frontend and backend

## Phase 11 — AI Evaluation
- [ ] Prepare evaluation dataset
- [ ] Establish baseline generation approaches
- [ ] Evaluate contextual generation
- [ ] Evaluate visual consistency
- [ ] Measure inference latency and cost
- [ ] Document experimental results

## Phase 12 — Testing and Optimization
- [ ] Expand automated test coverage
- [ ] Test edge cases
- [ ] Implement retry mechanisms
- [ ] Improve performance
- [ ] Secure application and API keys
- [ ] Refactor code

## Phase 13 — Deployment
- [ ] Finalize dependencies
- [ ] Containerize using Docker
- [ ] Select hosting providers
- [ ] Deploy application
- [ ] Configure automated testing and CI/CD
- [ ] Implement basic monitoring

## Phase 14 — Documentation and Placement Preparation
- [ ] Finalize README
- [ ] Update architecture documentation
- [ ] Document evaluation results and limitations
- [ ] Record demonstration video
- [ ] Prepare resume bullet points
- [ ] Prepare technical interview questions

## Phase 15 — Optional DLC Features
- [ ] Embeddings and vector search
- [ ] Spoiler-safe RAG chatbot
- [ ] Multiple illustration styles
- [ ] Illustration regeneration
- [ ] Scene-based generation
- [ ] Audio narration
- [ ] Advanced frontend
- [ ] Authentication and personal bookshelf